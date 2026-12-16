"""Tool per gestire le capability dall'agente: elencare, eseguire, attivare, disattivare, ricaricare."""
import inspect, json

from google.adk.tools.tool_context import ToolContext

from .dynamic import ApprovalQueue, active_for, gated, set_active


def make_capability_tools(catalog, approvals: ApprovalQueue | None = None) -> list:
    approvals = approvals or ApprovalQueue()

    async def list_capabilities() -> dict:
        """Elenca i tool disponibili (locali e MCP) con la loro descrizione."""
        return {"disponibili": await catalog.describe(), "errori": catalog.errors}

    async def run_capability(nome: str, argomenti_json: str = "{}") -> dict:
        """Esegue subito una capability locale del catalogo per nome, senza doverla attivare prima.
        argomenti_json: argomenti della capability come oggetto JSON, es. '{"city": "Milano"}'.
        Se la capability richiede approvazione, risponde 'in_attesa_di_approvazione'."""
        fn = catalog.python.get(nome)
        if fn is None:
            return {"error": f"capability locale sconosciuta: {nome}", "disponibili": sorted(catalog.python)}
        try:
            args = json.loads(argomenti_json or "{}")
        except json.JSONDecodeError:
            return {"error": "argomenti_json non è JSON valido"}
        if not isinstance(args, dict):
            return {"error": "argomenti_json deve essere un oggetto JSON"}
        try:
            res = gated(nome, fn, approvals)(**args)
            if inspect.isawaitable(res):
                res = await res
        except TypeError as e:
            return {"error": f"argomenti non validi per {nome}: {e}", "firma": str(inspect.signature(fn))}
        return res if isinstance(res, dict) else {"risultato": res}

    async def enable_capability(name: str, tool_context: ToolContext) -> dict:
        """Attiva una capability per questa conversazione: diventa un tool richiamabile direttamente."""
        known = {d["nome"] for d in await catalog.describe()}
        if name not in known:
            return {"error": f"capability sconosciuta: {name}", "disponibili": sorted(known)}
        active = active_for(tool_context) | {name}
        set_active(tool_context, active)
        return {"ok": True, "attive": sorted(active), "nota": "disponibile dalla prossima richiesta al modello"}

    def disable_capability(name: str, tool_context: ToolContext) -> dict:
        """Disattiva una capability per questa conversazione."""
        active = active_for(tool_context) - {name}
        set_active(tool_context, active)
        return {"ok": True, "attive": sorted(active)}

    async def reload_capabilities() -> dict:
        """Rilegge le cartelle dei tool, i server MCP e le skill dopo una modifica."""
        changed = await catalog.refresh()
        return {"ricaricato": changed, "errori": catalog.errors}

    return [list_capabilities, run_capability, enable_capability, disable_capability, reload_capabilities]
