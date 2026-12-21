"""Catalogo dinamico.

- tool Python: funzioni nella lista TOOLS di ogni file in tool_dirs
- server MCP: definiti in config/extensions.json, connessione lazy
- skill: cartelle con SKILL.md (ADK), dalla cartella builtin e da skill_dirs

refresh() rilegge la configurazione e ricarica solo se un file è cambiato.
"""
import importlib.util, json, os, pathlib, re
from collections.abc import Mapping
from typing import Callable

from mcp import StdioServerParameters
from google.adk.tools.mcp_tool.mcp_toolset import (
    McpToolset, StdioConnectionParams, StreamableHTTPConnectionParams,
)
from google.adk.skills import load_skills_from_dir

BUILTIN_SKILLS = pathlib.Path(__file__).parent / "builtin_skills"


def _first_line(fn: Callable) -> str:
    return ((fn.__doc__ or "").strip().splitlines() or [""])[0]


# ${VAR} oppure ${VAR:-valore di default}: il default vale se la variabile manca o è vuota.
_RE_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def risolvi_valore(valore: str, campo: str, ambiente: Mapping[str, str]) -> str:
    """Sostituisce i ${VAR} con i valori dell'ambiente. Errore esplicito se manca una variabile
    senza default: mai il segnaposto né un valore vuoto."""
    def _sost(m: re.Match) -> str:
        var, default = m.group(1), m.group(2)
        if ambiente.get(var):
            return ambiente[var]
        if default is not None:
            return default
        raise ValueError(f"variabile d'ambiente non impostata: {var} ({campo})")
    return _RE_VAR.sub(_sost, str(valore))



def risolvi_header(headers: dict[str, str], ambiente: Mapping[str, str] | None = None) -> dict[str, str]:
    """Header per un server MCP HTTP. I valori possono contenere ${VAR}: la variabile viene
    letta dall'ambiente. Se manca, errore esplicito: mai un header vuoto né il segnaposto."""
    amb = os.environ if ambiente is None else ambiente
    return {nome: risolvi_valore(valore, f"header {nome}", amb) for nome, valore in headers.items()}


def _make_mcp(name: str, c: dict) -> McpToolset:
    if c["transport"] == "stdio":
        params = StdioConnectionParams(
            server_params=StdioServerParameters(
                command=c["command"], args=c.get("args", []), env=c.get("env")),
            timeout=c.get("timeout", 10),
        )
    elif c["transport"] == "http":
        headers = risolvi_header(c.get("headers", {}))
        url = risolvi_valore(c["url"], "campo url", os.environ)
        params = StreamableHTTPConnectionParams(url=url, headers=headers or None)
    else:
        raise ValueError(f"transport non supportato: {c['transport']}")
    # Il prefisso evita collisioni tra server che espongono lo stesso nome.
    # ADK unisce prefisso e nome con '_': il server 'demo' espone 'demo_add'.
    return McpToolset(connection_params=params,
                      tool_filter=c.get("tool_filter"),
                      tool_name_prefix=name)


class Catalog:
    def __init__(self, root: pathlib.Path):
        self.root = root
        self.cfg_path = root / "config" / "extensions.json"
        self.cfg: dict = {}
        self.python: dict[str, Callable] = {}
        self.source: dict[str, str] = {}
        self.mcp: dict[str, McpToolset] = {}
        self.errors: list[str] = []
        self._mcp_cfg: dict = {}
        self._sig: tuple | None = None

    def _skill_roots(self) -> list[pathlib.Path]:
        return [BUILTIN_SKILLS] + [self.root / s for s in self.cfg.get("skill_dirs", [])]

    def _signature(self) -> tuple:
        paths = [self.cfg_path]
        for d in self.cfg.get("tool_dirs", []):
            paths += sorted((self.root / d).glob("*.py"))
        for d in self._skill_roots():
            paths += sorted(d.glob("*/SKILL.md"))
        return tuple((str(p), p.stat().st_mtime) for p in paths if p.exists())

    async def refresh(self) -> bool:
        """Ricarica se qualcosa è cambiato. Ritorna True se ha ricaricato."""
        self.cfg = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        sig = self._signature()
        if sig == self._sig:
            return False
        self._load_python()
        await self._sync_mcp()
        self._sig = sig
        return True

    def _load_python(self) -> None:
        self.python.clear()
        self.source.clear()
        self.errors = []
        for d in self.cfg.get("tool_dirs", []):
            for path in sorted((self.root / d).glob("*.py")):
                try:
                    spec = importlib.util.spec_from_file_location(f"hub_tool_{path.stem}", path)
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)  # esegue codice: usa solo cartelle fidate
                    for fn in getattr(mod, "TOOLS", []):
                        self.python[fn.__name__] = fn
                        self.source[fn.__name__] = path.name
                except Exception as e:
                    self.errors.append(f"{path.name}: {e}")

    async def _sync_mcp(self) -> None:
        wanted = self.cfg.get("mcp_servers", {})
        # chiude i server rimossi o modificati
        for name in list(self.mcp):
            if wanted.get(name) != self._mcp_cfg.get(name):
                try:
                    await self.mcp.pop(name).close()
                except Exception as e:
                    self.errors.append(f"chiusura mcp {name}: {e}")
        # crea quelli nuovi
        for name, c in wanted.items():
            if name not in self.mcp:
                try:
                    self.mcp[name] = _make_mcp(name, c)
                except Exception as e:
                    self.errors.append(f"mcp {name}: {e}")
        self._mcp_cfg = dict(wanted)

    async def mcp_tools(self, ctx=None) -> list:
        out = []
        for name, ts in self.mcp.items():
            try:
                # get_tools_with_prefix applica tool_name_prefix ai nomi (get_tools no)
                out.extend(await ts.get_tools_with_prefix(ctx))
            except Exception as e:
                self.errors.append(f"mcp {name}: {e}")
        return out

    def skills(self) -> list:
        out = []
        for d in self._skill_roots():
            if d.exists():
                try:
                    out += load_skills_from_dir(d)
                except Exception as e:
                    self.errors.append(f"skill {d.name}: {e}")
        return out

    async def describe(self) -> list[dict]:
        items = [{"nome": n, "fonte": self.source[n], "descrizione": _first_line(fn)}
                 for n, fn in self.python.items()]
        for t in await self.mcp_tools(None):
            items.append({"nome": t.name, "fonte": "mcp", "descrizione": (t.description or "")[:200]})
        return items
