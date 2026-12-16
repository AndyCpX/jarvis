"""Toolset dinamici: capability attive per sessione, approvazioni, skill ricaricabili."""
import inspect, uuid

from google.adk.tools.base_toolset import BaseToolset
from google.adk.tools.function_tool import FunctionTool
from google.adk.tools.skill_toolset import SkillToolset

# Capability attive per id di sessione. In memoria di processo, non nello stato ADK:
# una scrittura di stato fatta da un tool non è visibile ai get_tools dello stesso turno
# (verificato con gpt-oss:120b: enable_capability ok, ma il tool restava assente).
_ACTIVE: dict[str, set[str]] = {}


def session_key(ctx) -> str | None:
    try:
        return ctx.session.id
    except AttributeError:
        return None


def active_for(ctx) -> set[str]:
    key = session_key(ctx)
    return set(_ACTIVE.get(key, set())) if key else set()


def set_active(ctx, names) -> None:
    key = session_key(ctx)
    if key:
        _ACTIVE[key] = set(names)


def active_snapshot() -> dict[str, list[str]]:
    """Copia leggibile di tutte le attivazioni, per il trace di debug."""
    return {k: sorted(v) for k, v in _ACTIVE.items()}


async def _maybe_await(x):
    return await x if inspect.isawaitable(x) else x


class ApprovalQueue:
    """Azioni in attesa. Si eseguono solo quando l'utente le approva dal canale di chat,
    mai tramite un tool che il modello può chiamare."""

    def __init__(self):
        self.pending: dict[str, dict] = {}

    def add(self, tool: str, fn, kwargs: dict) -> str:
        pid = uuid.uuid4().hex[:6]
        self.pending[pid] = {"tool": tool, "fn": fn, "kwargs": kwargs}
        return pid

    def summary(self) -> list[dict]:
        return [{"id": k, "tool": v["tool"], "argomenti": v["kwargs"]} for k, v in self.pending.items()]

    async def approve(self, pid: str) -> str:
        item = self.pending.pop(pid, None)
        if item is None:
            return f"nessuna richiesta con id {pid}"
        res = await _maybe_await(item["fn"](**item["kwargs"]))
        return f"eseguito {item['tool']}: {res}"

    def annulla(self, pid: str) -> str:
        """Scarta una richiesta senza eseguirla."""
        if self.pending.pop(pid, None) is None:
            return f"nessuna richiesta con id {pid}"
        return f"richiesta {pid} annullata"


def gated(name: str, fn, approvals: ApprovalQueue):
    """Se fn ha requires_approval=True, restituisce un wrapper che mette in coda invece di eseguire."""
    if not getattr(fn, "requires_approval", False):
        return fn

    async def wrapper(**kwargs):
        pid = approvals.add(name, fn, kwargs)
        return {"stato": "in_attesa_di_approvazione", "id": pid,
                "messaggio": f"Serve l'approvazione dell'utente: /approva {pid}"}

    wrapper.__name__ = name
    wrapper.__doc__ = fn.__doc__
    wrapper.__signature__ = inspect.signature(fn)  # ADK legge lo schema da qui
    return wrapper


class DynamicToolset(BaseToolset):
    """Ad ogni richiamo del modello: ricarica il catalogo se serve, poi espone
    i tool Python e MCP attivi per questa sessione."""

    def __init__(self, catalog, approvals: ApprovalQueue):
        # ADK elenca i tool di un toolset una volta per invocazione. Qui i tool cambiano
        # durante il turno (enable_capability), quindi va riletto a ogni richiesta.
        super().__init__(disable_invocation_cache=True)
        self.catalog = catalog
        self.approvals = approvals

    async def get_tools(self, readonly_context=None):
        await self.catalog.refresh()
        active = active_for(readonly_context)
        tools = []
        for name in active:
            fn = self.catalog.python.get(name)
            if fn is not None:
                tools.append(FunctionTool(func=gated(name, fn, self.approvals)))
        for t in await self.catalog.mcp_tools(readonly_context):
            if t.name in active:
                tools.append(t)
        return tools


class SkillsDynamic(BaseToolset):
    """Wrapper su SkillToolset di ADK: lo ricostruisce quando le skill cambiano su disco."""

    def __init__(self, catalog):
        super().__init__()
        self.catalog = catalog
        self._inner: SkillToolset | None = None
        self._sig = None

    def _signature(self) -> tuple:
        paths = []
        for d in self.catalog._skill_roots():
            paths += sorted(d.glob("*/SKILL.md")) if d.exists() else []
        return tuple((str(p), p.stat().st_mtime) for p in paths)

    async def _sync(self) -> None:
        await self.catalog.refresh()
        sig = self._signature()
        if sig != self._sig:
            skills = self.catalog.skills()
            self._inner = SkillToolset(skills=skills) if skills else None
            self._sig = sig

    async def get_tools(self, readonly_context=None):
        await self._sync()
        if self._inner is None:
            return []
        return await _maybe_await(self._inner.get_tools(readonly_context))

    async def process_llm_request(self, *, tool_context, llm_request):
        if self._inner is not None:
            await _maybe_await(self._inner.process_llm_request(
                tool_context=tool_context, llm_request=llm_request))
