"""Smoke test dal vivo: prompt reali verso il modello configurato, con raccolta dati di debug.

Uso (PowerShell, dalla cartella agent_hub):
  $env:HUB_MODEL="ollama/<nome-modello-cloud>"; $env:OLLAMA_API_KEY="<chiave>"
  python scripts/smoke_test.py            # tutti i prompt
  python scripts/smoke_test.py --only 3   # solo il prompt numero 3

Produce in logs/smoke-<data>/:
  report.md     riepilogo: esito, tempi, tool chiamati, risposte, errori
  trace.jsonl   tutti gli eventi ADK e le eccezioni, con traceback
  ollama.json   risposta di raggiungibilità dell'endpoint (solo se Ollama)
"""
import asyncio, datetime as dt, json, os, pathlib, sys, time, traceback

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from hub.config import load_settings  # noqa: E402
from hub.runtime import Hub  # noqa: E402
from hub.trace import Trace  # noqa: E402

PROMPTS = [
    ("modello risponde", "Rispondi solo con la parola OK."),
    ("capability elencate", "Quali capability hai disponibili? Elencale in breve."),
    ("attivazione e tool meteo", "Attiva il tool meteo e dimmi che tempo fa oggi a Milano, in due righe."),
    ("skill elencate", "Quali skill conosci? Elencale in breve."),
    ("pianificazioni lette", "Quali pianificazioni ho? Rispondi con l'elenco, senza crearne di nuove."),
]
TIMEOUT_S = 180


async def check_endpoint(settings, out_dir: pathlib.Path, trace: Trace) -> None:
    """Se il modello è Ollama: verifica raggiungibilità e nomi dei modelli disponibili (senza chiave in output)."""
    if not settings.model.startswith("ollama/"):
        return
    key = os.getenv("OLLAMA_API_KEY")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with httpx.AsyncClient(timeout=15) as http:
            r = await http.get(f"{settings.ollama_base}/api/tags", headers=headers)
        body = r.json() if "json" in r.headers.get("content-type", "") else r.text[:300]
        models = [m.get("name") for m in body.get("models", [])] if isinstance(body, dict) else []
        info = {"status": r.status_code, "modelli": models[:50]}
    except Exception as e:
        info = {"errore": str(e), "tipo": type(e).__name__}
    (out_dir / "ollama.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    trace.log("endpoint_check", **info)


def _has_tool_ok(name: str):
    return lambda ok, reply: any(n == name for n, _ in ok)


CHECKS = {  # criterio di successo per caso, sulle risposte dei tool riuscite
    2: _has_tool_ok("list_capabilities"),
    # il meteo è riuscito se una risposta riuscita contiene la temperatura massima
    3: lambda ok, reply: any('"t_max"' in txt or "t_max" in txt for _, txt in ok),
    4: _has_tool_ok("list_skills"),
    5: _has_tool_ok("schedule_list"),
}


def successful_responses(events: list[dict]) -> list[tuple[str, str]]:
    """(nome tool, testo risposta) per le risposte senza errore."""
    out = []
    for ev in events:
        for part in (ev.get("content", {}) or {}).get("parts", []) or []:
            fr = part.get("function_response")
            if not fr:
                continue
            resp = fr.get("response", {}) or {}
            text = json.dumps(resp, ensure_ascii=False)
            if isinstance(resp, dict) and resp.get("error"):
                continue
            if "no tool with that name" in text.lower():
                continue
            out.append((fr.get("name"), text))
    return out


def tools_called(events: list[dict]) -> list[str]:
    names = []
    for ev in events:
        for part in (ev.get("content", {}) or {}).get("parts", []) or []:
            fc = part.get("function_call")
            if fc:
                names.append(fc.get("name"))
    return names


def tool_error_responses(events: list[dict]) -> list[str]:
    """Nomi dei tool la cui risposta contiene un errore (ADK o funzione)."""
    bad = []
    for ev in events:
        for part in (ev.get("content", {}) or {}).get("parts", []) or []:
            fr = part.get("function_response")
            if not fr:
                continue
            resp = fr.get("response", {}) or {}
            text = json.dumps(resp, ensure_ascii=False).lower()
            # chiave 'error' esatta (non 'errori') oppure messaggi di errore generati da ADK
            if (isinstance(resp, dict) and resp.get("error")) or "no tool with that name" in text \
                    or "not found" in text:
                bad.append(fr.get("name"))
    return bad


async def run_case(hub: Hub, trace: Trace, idx: int, label: str, prompt: str) -> dict:
    sid = f"smoke-{idx}"
    t0 = time.time()
    before = len(trace.path.read_text(encoding="utf-8").splitlines()) if trace.path.exists() else 0
    try:
        reply = await asyncio.wait_for(hub.ask(sid, prompt), TIMEOUT_S)
        status, error = "OK", None
    except asyncio.TimeoutError:
        reply, status, error = "", "TIMEOUT", f"nessuna risposta entro {TIMEOUT_S}s"
    except Exception as e:
        reply, status = "", "ERRORE"
        error = f"{type(e).__name__}: {e}"
        trace.exception(f"case {idx}", e)
    # eventi di questo caso (dal trace)
    lines = trace.path.read_text(encoding="utf-8").splitlines()[before:]
    events = [json.loads(l)["event"] for l in lines if '"kind": "adk_event"' in l]
    called = tools_called(events)
    tool_errors = tool_error_responses(events)
    # esito reale: non basta che non ci siano eccezioni, serve che i tool attesi siano chiamati
    # e che nessun tool abbia restituito un errore
    # il caso riesce se il risultato atteso compare tra le risposte dei tool riuscite.
    # Un errore intermedio recuperato dal modello non fa fallire il caso.
    successes = successful_responses(events)
    if status == "OK":
        check = CHECKS.get(idx, lambda ok, reply: bool(reply.strip()))
        if not check(successes, reply):
            status = "FALLITO"
            error = f"verifica non superata; tool riusciti: {sorted({n for n, _ in successes})}"
    return {
        "n": idx, "nome": label, "prompt": prompt, "esito": status,
        "secondi": round(time.time() - t0, 1), "tool": called,
        "risposta": reply, "errore": error, "eventi": len(events),
        "intermedi": tool_errors,
    }


def write_report(out_dir: pathlib.Path, settings, results: list[dict]) -> None:
    lines = [
        f"# Smoke test {dt.datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        f"- Modello: `{settings.model}`",
        f"- Endpoint Ollama: `{settings.ollama_base}`" if settings.model.startswith("ollama/") else "",
        f"- Chiave Ollama presente: {bool(os.getenv('OLLAMA_API_KEY'))}",
        f"- Chiave Google presente: {bool(os.getenv('GOOGLE_API_KEY'))}",
        "",
        "| # | caso | esito | secondi | tool chiamati | eventi |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['n']} | {r['nome']} | {r['esito']} | {r['secondi']} | "
                     f"{', '.join(r['tool']) or '-'} | {r['eventi']} |")
    lines += ["", "## Dettagli"]
    for r in results:
        lines += [f"### {r['n']}. {r['nome']}", f"**Prompt:** {r['prompt']}", ""]
        lines += [f"**Risposta:**", "", r["risposta"] or "(vuota)", ""]
        if r["errore"]:
            lines += [f"**Errore:** `{r['errore']}`", ""]
        if r.get("intermedi"):
            lines += [f"**Errori intermedi dei tool (vedi trace):** {r['intermedi']}", ""]
    (out_dir / "report.md").write_text("\n".join(l for l in lines if l is not None), encoding="utf-8")


async def main() -> None:
    only = int(sys.argv[sys.argv.index("--only") + 1]) if "--only" in sys.argv else None
    settings = load_settings()
    is_ollama = settings.model.startswith("ollama/")
    needed = "OLLAMA_API_KEY" if is_ollama else "GOOGLE_API_KEY"
    if not os.getenv(needed):
        print(f"Chiave mancante: imposta {needed} nella stessa finestra PowerShell, "
              f"e HUB_MODEL={settings.model} (Ollama) oppure il modello Gemini.")
        return

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = settings.logs_dir / f"smoke-{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    trace = Trace(out_dir, "trace")
    trace.path = out_dir / "trace.jsonl"
    trace.snapshot_env(settings)

    await check_endpoint(settings, out_dir, trace)
    hub = Hub(settings, trace)
    await hub.start()

    results = []
    for i, (label, prompt) in enumerate(PROMPTS, 1):
        if only and i != only:
            continue
        print(f"[{i}/{len(PROMPTS)}] {label} ...", flush=True)
        results.append(await run_case(hub, trace, i, label, prompt))
        print(f"    -> {results[-1]['esito']} in {results[-1]['secondi']}s, tool: {results[-1]['tool']}")

    write_report(out_dir, settings, results)
    print(f"\nReport: {out_dir / 'report.md'}")
    print(f"Trace:  {out_dir / 'trace.jsonl'}")


if __name__ == "__main__":
    asyncio.run(main())
