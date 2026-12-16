"""Entrypoint.

  python main.py            chat nel terminale (scheduler e reload attivi)
  python main.py --daemon   solo scheduler e reload, senza chat

Comandi in chat: /approva <id>  /pendenti  /errori  /pianificazioni  exit
"""
import asyncio, sys

from hub.config import load_settings
from hub.runtime import Hub
from hub.trace import Trace


async def chat(hub: Hub) -> None:
    print("Scrivi un messaggio, oppure /approva <id>, /annulla <id>, /pendenti, /errori, /pianificazioni, exit.")
    while True:
        text = (await asyncio.to_thread(input, "tu> ")).strip()
        if not text:
            continue
        if text in {"exit", "quit"}:
            break
        if text.startswith("/approva"):
            parts = text.split(maxsplit=1)
            print(await hub.approvals.approve(parts[1]) if len(parts) == 2 else "uso: /approva <id>")
        elif text == "/pendenti":
            print(hub.approvals.summary() or "nessuna azione in attesa")
        elif text == "/revoca":
            print(hub.esecuzioni.revoca())
        elif text.startswith("/annulla"):
            parts = text.split(maxsplit=1)
            print(hub.approvals.annulla(parts[1]) if len(parts) == 2 else "uso: /annulla <id>")
        elif text == "/errori":
            print(hub.catalog.errors or "nessun errore")
        elif text == "/pianificazioni":
            print(hub.scheduler.list_jobs())
        elif text == "/proposte":
            print(hub.feedback.pendenti() or "nessuna proposta in attesa")
        elif text.startswith("/accetta") or text.startswith("/rifiuta"):
            parts = text.split(maxsplit=1)
            if len(parts) != 2:
                print("uso: /accetta <id> oppure /rifiuta <id>")
            elif parts[0] == "/accetta":
                print(hub.feedback.accetta(parts[1]))
            else:
                print(hub.feedback.rifiuta(parts[1]))
        else:
            print("agente>", await hub.ask("chat", text))


async def reload_loop(hub: Hub, every: int) -> None:
    while True:
        try:
            if await hub.catalog.refresh():
                print("\n[estensioni ricaricate]")
        except Exception as e:
            print(f"\n[errore ricaricamento] {e}")
        await asyncio.sleep(every)


async def main() -> None:
    settings = load_settings()
    trace = Trace(settings.logs_dir, "chat")
    trace.snapshot_env(settings)
    print(f"Log di debug: {trace.path}")
    hub = Hub(settings, trace)
    await hub.start()
    asyncio.create_task(reload_loop(hub, settings.extensions.get("reload_seconds", 30)))
    if "--daemon" in sys.argv:
        print("Hub attivo in modalità daemon. Ctrl+C per uscire.")
        await asyncio.Event().wait()
    else:
        await chat(hub)


if __name__ == "__main__":
    asyncio.run(main())
