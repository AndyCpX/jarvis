"""Verifica end-to-end di una pianificazione reale.

Crea un job che scatta fra N minuti (default 2), attende che parta, controlla la notifica
prodotta, poi lo elimina. Non usa il modello per il tipo 'tool' (default).

Uso:
  python scripts/verifica_pianificazione.py              # tool get_weather_today, scatta fra 2 min
  python scripts/verifica_pianificazione.py --minuti 1   # scatta fra 1 minuto
  python scripts/verifica_pianificazione.py --agente     # job di tipo 'agente' (richiede il modello)

Produce logs/verifica-<data>/report.md e trace.jsonl.
"""
import asyncio, datetime as dt, json, pathlib, sys
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub.config import load_settings  # noqa: E402
from hub.runtime import Hub  # noqa: E402
from hub.trace import Trace  # noqa: E402

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def arg(name: str, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


async def main() -> int:
    minuti = arg("--minuti", 2)
    agente = "--agente" in sys.argv
    settings = load_settings()
    tz = ZoneInfo(settings.tz)

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = settings.logs_dir / f"verifica-{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    trace = Trace(out_dir, "trace")
    trace.path = out_dir / "trace.jsonl"
    trace.snapshot_env(settings)

    hub = Hub(settings, trace)
    await hub.start()

    # cattura le notifiche al posto del canale reale
    notifications: list[tuple[dt.datetime, str]] = []
    fired = asyncio.Event()

    async def capture(text: str) -> None:
        notifications.append((dt.datetime.now(tz), text))
        fired.set()

    hub.scheduler.notify = capture

    # orario di scatto: adesso + N minuti, arrotondato al minuto
    now = dt.datetime.now(tz)
    target = (now + dt.timedelta(minutes=minuti)).replace(second=0, microsecond=0)
    if target.date() != now.date():
        print("Troppo vicino alla mezzanotte: riprova più tardi.")
        return 2
    giorno = DAYS[target.weekday()]
    orario = f"{target:%H:%M}"

    if agente:
        tipo, contenuto, args = "agente", "Riepilogo meteo di oggi per Milano in una riga.", {}
    else:
        tipo, contenuto, args = "tool", "get_weather_today", {"city": "Milano"}

    crea = hub.scheduler.create("verifica", orario, [giorno], tipo, contenuto, args)
    trace.log("verifica_creata", esito=crea, target=target.isoformat())
    print(f"Creata pianificazione {crea} - scatto previsto alle {orario} ({giorno}), ora {now:%H:%M:%S}")
    if "error" in crea:
        return 1

    # il file deve contenere il job (persistenza)
    persistito = any(j["id"] == crea["id"] for j in hub.scheduler._load())
    attesa_s = (target - now).total_seconds() + 90
    print(f"In attesa fino a {attesa_s:.0f}s...")
    try:
        await asyncio.wait_for(fired.wait(), timeout=attesa_s)
        esito_scatto = True
    except asyncio.TimeoutError:
        esito_scatto = False

    elimina = hub.scheduler.delete(crea["id"])
    ancora_nel_file = any(j["id"] == crea["id"] for j in hub.scheduler._load())

    lines = [
        f"# Verifica pianificazione {dt.datetime.now(tz):%Y-%m-%d %H:%M:%S}",
        "",
        f"- Tipo: `{tipo}`, contenuto: `{contenuto}`, argomenti: `{args}`",
        f"- Orario previsto: {orario} ({giorno}), tz {settings.tz}",
        f"- Persistita su file alla creazione: {'sì' if persistito else 'NO'}",
        f"- Scattata entro il timeout: {'sì' if esito_scatto else 'NO'}",
        f"- Eliminata: {'sì' if elimina.get('ok') else 'NO'}, ancora nel file: {'sì' if ancora_nel_file else 'no'}",
        "",
    ]
    if notifications:
        ora, testo = notifications[0]
        ritardo = (ora - target).total_seconds()
        lines += [f"- Notifica alle {ora:%H:%M:%S} (ritardo dallo scatto: {ritardo:.1f}s)", "",
                  "## Notifica", "", "```", testo, "```"]
    ok = esito_scatto and persistito and not ancora_nel_file and bool(notifications) \
        and "errore" not in (notifications[0][1] if notifications else "errore")
    lines += ["", f"**Esito: {'OK' if ok else 'FALLITO'}**"]
    (out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")

    print("\n".join(lines[2:]))
    print(f"\nReport: {out_dir / 'report.md'}")
    hub.scheduler.sched.shutdown(wait=False)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
