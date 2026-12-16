"""Scheduler integrato: pianificazioni persistenti su file, sempre disponibili come tool.

Ogni pianificazione ha un tipo:
- 'agente': l'agente esegue l'istruzione salvata e la risposta viene notificata
- 'tool':   un tool del catalogo viene chiamato direttamente con args (nessun LLM)
"""
import inspect, json, pathlib, re, uuid, datetime as dt
from typing import Awaitable, Callable

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


class Scheduler:
    def __init__(self, store: pathlib.Path, tz: str, catalog,
                 run_agent: Callable[[str, str], Awaitable[str]],
                 notify: Callable[[str], Awaitable[None]]):
        self.store = store
        self.tz = tz
        self.catalog = catalog
        self.run_agent = run_agent
        self.notify = notify
        self.sched = AsyncIOScheduler(timezone=tz)

    # ---- persistenza ----
    def _load(self) -> list[dict]:
        return json.loads(self.store.read_text(encoding="utf-8")) if self.store.exists() else []

    def _save(self, items: list[dict]) -> None:
        self.store.parent.mkdir(parents=True, exist_ok=True)
        self.store.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- pianificazione ----
    def start(self) -> None:
        for job in self._load():
            self._register(job)
        self.sched.start()

    def _register(self, job: dict) -> None:
        h, m = (int(x) for x in job["orario"].split(":"))
        self.sched.add_job(
            self._run,
            CronTrigger(day_of_week=job["giorni"], hour=h, minute=m, timezone=self.tz),
            args=[job["id"]],
            id=job["id"],
            replace_existing=True,
            misfire_grace_time=1800,
            coalesce=True,
        )

    async def _execute(self, job: dict) -> str:
        if job["tipo"] == "agente":
            return await self.run_agent(job["contenuto"], f"job-{job['id']}-{uuid.uuid4().hex[:6]}")
        fn = self.catalog.python.get(job["contenuto"])
        if fn is None:
            raise ValueError(f"tool non trovato: {job['contenuto']}")
        res = fn(**job.get("args", {}))
        if inspect.isawaitable(res):
            res = await res
        return str(res)

    async def _run(self, job_id: str) -> None:
        job = next((j for j in self._load() if j["id"] == job_id), None)
        if job is None:
            return
        try:
            text = await self._execute(job)
        except Exception as e:
            text = f"errore: {e}"
        await self.notify(f"[{job['nome']}] {text}")

    # ---- operazioni (usate dai tool) ----
    def create(self, nome: str, orario: str, giorni: list[str], tipo: str,
               contenuto: str, args: dict) -> dict:
        m = TIME_RE.match(orario.strip())
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            return {"error": "orario non valido, usa HH:MM in formato 24 ore"}
        giorni = [d.lower().strip() for d in giorni] or DAYS
        if not set(giorni) <= set(DAYS):
            return {"error": f"giorni non validi: {giorni}", "validi": DAYS}
        if tipo not in ("agente", "tool"):
            return {"error": "tipo deve essere 'agente' o 'tool'"}
        if tipo == "tool" and contenuto not in self.catalog.python:
            return {"error": f"tool non trovato nel catalogo: {contenuto}",
                    "disponibili": sorted(self.catalog.python)}
        job = {
            "id": uuid.uuid4().hex[:8],
            "nome": nome,
            "orario": f"{int(m.group(1)):02d}:{m.group(2)}",
            "giorni": ",".join(giorni),
            "tipo": tipo,
            "contenuto": contenuto,
            "args": args,
            "creata": dt.datetime.now().isoformat(timespec="minutes"),
        }
        items = self._load()
        items.append(job)
        self._save(items)
        self._register(job)
        return {"ok": True, "id": job["id"], "orario": job["orario"], "giorni": job["giorni"]}

    def list_jobs(self) -> dict:
        return {"pianificazioni": self._load()}

    def delete(self, job_id: str) -> dict:
        items = self._load()
        rest = [j for j in items if j["id"] != job_id]
        if len(rest) == len(items):
            return {"error": f"nessuna pianificazione con id {job_id}"}
        self._save(rest)
        if self.sched.get_job(job_id):
            self.sched.remove_job(job_id)
        return {"ok": True, "eliminata": job_id}

    async def run_now(self, job_id: str) -> dict:
        job = next((j for j in self._load() if j["id"] == job_id), None)
        if job is None:
            return {"error": f"nessuna pianificazione con id {job_id}"}
        try:
            text = await self._execute(job)
        except Exception as e:
            text = f"errore: {e}"
        await self.notify(f"[{job['nome']}] {text}")
        return {"ok": True, "esito": text}


def make_schedule_tools(s: Scheduler) -> list:
    """Tool dello scheduler: sempre attivi per l'agente."""

    def schedule_create(nome: str, orario: str, giorni: list[str], tipo: str,
                        contenuto: str, args_json: str = "{}") -> dict:
        """Crea una pianificazione ricorrente.
        nome: etichetta breve. orario: HH:MM in 24 ore, ora locale.
        giorni: tra mon,tue,wed,thu,fri,sat,sun; lista vuota = tutti i giorni.
        tipo 'agente': contenuto è l'istruzione che l'agente eseguirà; la risposta viene inviata all'utente.
        tipo 'tool': contenuto è il nome di un tool del catalogo; args_json sono i suoi argomenti in JSON, eseguiti senza LLM.
        """
        try:
            args = json.loads(args_json or "{}")
        except json.JSONDecodeError:
            return {"error": "args_json non è JSON valido"}
        if not isinstance(args, dict):
            return {"error": "args_json deve essere un oggetto JSON"}
        return s.create(nome, orario, giorni, tipo, contenuto, args)

    def schedule_list() -> dict:
        """Elenca tutte le pianificazioni attive."""
        return s.list_jobs()

    def schedule_delete(id: str) -> dict:
        """Elimina una pianificazione tramite il suo id."""
        return s.delete(id)

    async def schedule_run_now(id: str) -> dict:
        """Esegue subito una pianificazione, per verificarla."""
        return await s.run_now(id)

    return [schedule_create, schedule_list, schedule_delete, schedule_run_now]
