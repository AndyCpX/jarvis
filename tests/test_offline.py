"""Test senza LLM né rete: catalogo, ricaricamento, scheduler, approvazioni, capability."""
import asyncio, json, pathlib, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from google.adk.tools.function_tool import FunctionTool  # noqa: E402

from hub.capabilities import make_capability_tools  # noqa: E402
from hub.catalog import Catalog  # noqa: E402
from hub.dynamic import ApprovalQueue, DynamicToolset, active_for, gated, set_active  # noqa: E402
from hub.scheduler import Scheduler, make_schedule_tools  # noqa: E402


class Ctx:
    def __init__(self, state=None, sid="t"):
        self.state = state if state is not None else {}
        self.session = type("S", (), {"id": sid})()


async def test_catalog_real():
    cat = Catalog(ROOT)
    assert await cat.refresh(), "il primo refresh deve caricare"
    assert {"get_weather_today", "ha_set_light_area", "ha_turn_off_area"} <= set(cat.python), cat.errors
    assert not await cat.refresh(), "senza modifiche non deve ricaricare"
    names = {s.frontmatter.name for s in cat.skills()}
    assert {"pianificazioni", "preferenze-luci"} <= names, names
    print("  catalogo e skill reali: OK", sorted(names))


async def test_hot_reload():
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        (root / "config").mkdir(); (root / "tools").mkdir()
        (root / "config" / "extensions.json").write_text(json.dumps(
            {"tool_dirs": ["tools"], "skill_dirs": [], "mcp_servers": {}}), encoding="utf-8")
        (root / "tools" / "a.py").write_text(
            "def uno() -> int:\n    '''Primo tool.'''\n    return 1\nTOOLS=[uno]\n", encoding="utf-8")
        cat = Catalog(root)
        await cat.refresh()
        assert set(cat.python) == {"uno"}
        (root / "tools" / "b.py").write_text(
            "def due() -> int:\n    '''Secondo tool.'''\n    return 2\nTOOLS=[due]\n", encoding="utf-8")
        assert await cat.refresh(), "un nuovo file deve far ricaricare"
        assert set(cat.python) == {"uno", "due"}
        print("  ricaricamento a caldo: OK")


async def test_scheduler(cat):
    out = []

    async def notify(t):
        out.append(t)

    async def fake_agent(prompt, sid):
        return f"risposta a: {prompt}"

    with tempfile.TemporaryDirectory() as d:
        store = pathlib.Path(d) / "s.json"
        s = Scheduler(store, "Europe/Rome", cat, fake_agent, notify)
        s.start()
        t = {f.__name__: f for f in make_schedule_tools(s)}

        ok = t["schedule_create"](nome="meteo", orario="8:00", giorni=["mon", "fri"], tipo="agente",
                                  contenuto="Riepilogo meteo di Milano", args_json="{}")
        assert ok.get("ok") and ok["orario"] == "08:00" and ok["giorni"] == "mon,fri", ok
        assert "error" in t["schedule_create"](nome="x", orario="25:00", giorni=[], tipo="agente",
                                               contenuto="c", args_json="{}")
        assert "error" in t["schedule_create"](nome="x", orario="08:00", giorni=["lunedi"], tipo="agente",
                                               contenuto="c", args_json="{}")
        assert "error" in t["schedule_create"](nome="x", orario="08:00", giorni=[], tipo="tool",
                                               contenuto="non_esiste", args_json="{}")
        assert s.sched.get_job(ok["id"]) is not None

        # esecuzione immediata: deve notificare la risposta dell'agente
        r = await t["schedule_run_now"](id=ok["id"])
        assert r["ok"] and out and "risposta a" in out[-1], out

        # persistenza: un nuovo scheduler ricarica il file
        s2 = Scheduler(store, "Europe/Rome", cat, fake_agent, notify)
        s2.start()
        assert s2.sched.get_job(ok["id"]) is not None, "la pianificazione deve sopravvivere al riavvio"

        assert t["schedule_delete"](id=ok["id"]).get("ok")
        assert s.sched.get_job(ok["id"]) is None
        s.sched.shutdown(wait=False)
        s2.sched.shutdown(wait=False)
    print("  scheduler: creazione, validazione, esecuzione, persistenza, eliminazione: OK")


async def test_approval_and_toolset(cat):
    appr = ApprovalQueue()
    wrapped = gated("ha_turn_off_area", cat.python["ha_turn_off_area"], appr)
    res = await wrapped(area="sala")
    assert res["stato"] == "in_attesa_di_approvazione", res
    assert appr.summary()[0]["tool"] == "ha_turn_off_area"
    appr.pending.clear()  # non eseguiamo la chiamata reale a Home Assistant

    ts = DynamicToolset(cat, appr)
    assert not ts.use_invocation_cache, "il toolset dinamico deve essere riletto a ogni richiesta"
    assert await ts.get_tools(Ctx({})) == [], "nessuna capability attiva: nessun tool"
    ctx = Ctx(sid="a")
    set_active(ctx, ["get_weather_today", "ha_turn_off_area"])
    tools = await ts.get_tools(ctx)
    assert len(tools) == 2 and all(isinstance(t, FunctionTool) for t in tools), tools
    print("  approvazioni e toolset per sessione: OK")


async def test_capabilities(cat):
    caps = {f.__name__: f for f in make_capability_tools(cat)}
    ctx = Ctx({})
    r = await caps["enable_capability"](name="get_weather_today", tool_context=ctx)
    assert r.get("ok") and active_for(ctx) == {"get_weather_today"}, r
    r = await caps["enable_capability"](name="inesistente", tool_context=ctx)
    assert "error" in r
    r = caps["disable_capability"](name="get_weather_today", tool_context=ctx)
    assert active_for(ctx) == set()
    print("  capability attiva/disattiva: OK")


class RichCtx(Ctx):
    """Contesto con gli attributi che McpToolset legge da ReadonlyContext."""
    invocation_id = "test"
    agent_name = "hub"
    user_id = "me"
    session = None
    run_config = None
    user_content = None
    custom_metadata: dict = {}

    def is_aborted(self):
        return False

    def get_credential(self, *a, **k):
        return None


async def test_mcp_dynamic():
    """Server MCP reale via stdio: aggiunto a runtime, attivato, poi rimosso dalla configurazione."""
    server = ROOT / "tests" / "fixtures" / "mcp_demo_server.py"
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        (root / "config").mkdir(); (root / "tools").mkdir()
        cfg = {"tool_dirs": ["tools"], "skill_dirs": [], "mcp_servers": {
            "demo": {"transport": "stdio", "command": sys.executable, "args": [str(server)]}}}
        (root / "config" / "extensions.json").write_text(json.dumps(cfg), encoding="utf-8")
        cat = Catalog(root)
        await cat.refresh()
        names = [x["nome"] for x in await cat.describe() if x["fonte"] == "mcp"]
        assert names == ["demo_add"], (names, cat.errors)

        ts = DynamicToolset(cat, ApprovalQueue())
        ctx = RichCtx(sid="m")
        set_active(ctx, ["demo_add"])
        tools = await ts.get_tools(ctx)
        assert [t.name for t in tools] == ["demo_add"], (tools, cat.errors)
        assert await ts.get_tools(RichCtx({})) == [], "non attivo: non deve comparire"

        cfg["mcp_servers"] = {}  # rimozione a caldo
        (root / "config" / "extensions.json").write_text(json.dumps(cfg), encoding="utf-8")
        assert await cat.refresh()
        assert cat.mcp == {}, "il server rimosso deve essere chiuso"
    print("  MCP stdio: discovery, attivazione, rimozione a caldo: OK")


def test_wmo_descriptions():
    from tools.meteo import descrizione_wmo
    assert descrizione_wmo(45) == "nebbia"
    assert descrizione_wmo(0) == "cielo sereno"
    assert "sconosciuta" in descrizione_wmo(999)
    print("  codici WMO in italiano: OK")


def test_agents_config():
    import os, shutil
    from hub.agents_config import resolve_agent, ConfigError
    from hub.config import ROOT, load_settings

    a = resolve_agent(ROOT)
    assert a.nome == "jarvis" and a.model_string == "ollama/gpt-oss:120b"
    os.environ["HUB_MODEL"] = "gemini-2.5-flash"
    try:
        assert load_settings().model == "gemini-2.5-flash", "HUB_MODEL deve vincere sul file"
    finally:
        del os.environ["HUB_MODEL"]

    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d); (root / "config").mkdir()
        casi = {
            "provider con tipo errato": {"providers": {"x": {"tipo": "boh", "api_key_env": "K"}},
                                         "modelli": {}, "agenti": {}, "agente_predefinito": "a"},
            "modello senza provider": {"providers": {}, "modelli": {"m": {"provider": "no", "nome": "n"}},
                                       "agenti": {}, "agente_predefinito": "a"},
            "agente predefinito mancante": {"providers": {"g": {"tipo": "google", "api_key_env": "K"}},
                                            "modelli": {"m": {"provider": "g", "nome": "n"}},
                                            "agenti": {"a": {"modello": "m"}}, "agente_predefinito": "zz"},
        }
        for nome_caso, cfg in casi.items():
            (root / "config" / "agents.json").write_text(json.dumps(cfg), encoding="utf-8")
            try:
                resolve_agent(root)
                raise AssertionError(f"doveva fallire: {nome_caso}")
            except ConfigError:
                pass
    print("  config agenti: default, override e validazione: OK")


def test_feedback():
    from hub.feedback import Feedback
    with tempfile.TemporaryDirectory() as d:
        base = pathlib.Path(d)
        ws = base / "workspace"; ws.mkdir()
        (ws / "USER.md").write_text("# Utente\n", encoding="utf-8")
        (ws / "SOUL.md").write_text("# Personalità\n", encoding="utf-8")
        fb = Feedback(base / "data", ws)

        assert fb.registra("correzione", "risposta lunga", "troppo lunga, preferisco 3 righe")["ok"]
        assert "error" in fb.registra("tipo_strano", "x", "y")
        lines = (base / "data" / "feedback.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(lines) == 1 and json.loads(lines[0])["tipo"] == "correzione"

        r = fb.proponi("USER.md", "Preferisce risposte brevi (max 3 righe)", "corretto più volte")
        assert r["stato"] == "in_attesa"
        pid = r["id"]
        assert "error" in fb.proponi("SOUL.md", "sii più formale", "test"), "SOUL.md non modificabile"
        assert "Preferisce" not in (ws / "USER.md").read_text(encoding="utf-8"), "nessuna scrittura prima dell'accettazione"

        assert "applicata" in fb.accetta(pid)
        assert "Preferisce risposte brevi" in (ws / "USER.md").read_text(encoding="utf-8")
        assert "nessuna proposta" in fb.accetta(pid), "accettata una volta, non di nuovo"

        r2 = fb.proponi("MEMORY.md", "Dato da scartare", "test")
        assert "rifiutata" in fb.rifiuta(r2["id"])
        assert fb.pendenti() == []
    print("  feedback e proposte con approvazione: OK")


async def test_run_capability(cat):
    caps = {f.__name__: f for f in make_capability_tools(cat)}
    r = await caps["run_capability"](nome="non_esiste")
    assert "error" in r, r
    r = await caps["run_capability"](nome="get_weather_today", argomenti_json="non json")
    assert "error" in r, r
    r = await caps["run_capability"](nome="get_weather_today", argomenti_json='{"citta": "x"}')
    assert "error" in r and "firma" in r, r  # argomento sbagliato: errore chiaro, nessuna chiamata
    r = await caps["run_capability"](nome="ha_turn_off_area", argomenti_json='{"area": "sala"}')
    assert r.get("stato") == "in_attesa_di_approvazione", r  # approvazione rispettata
    print("  run_capability: errori chiari e approvazioni rispettate: OK")


async def main():
    cat = Catalog(ROOT)
    await cat.refresh()
    print("Test offline agent_hub")
    await test_catalog_real()
    await test_hot_reload()
    await test_scheduler(cat)
    await test_approval_and_toolset(cat)
    await test_capabilities(cat)
    await test_run_capability(cat)
    test_wmo_descriptions()
    test_feedback()
    test_agents_config()
    await test_mcp_dynamic()
    print("Tutti i test sono passati.")


if __name__ == "__main__":
    asyncio.run(main())
