"""Proposte di impegni: l'agente propone un promemoria con data e ora, l'utente lo conferma.

- proponi_impegno: valida e mette in coda una proposta in data/impegni/<id>.json
- Hub.comando gestisce /impegni-pendenti, /impegno-accetta <id>, /impegno-rifiuta <id>
- accettare crea una pianificazione una tantum nello scheduler (tipo 'agente').
  Nessun impegno viene programmato senza la conferma dell'utente.

Il testo dell'impegno finisce nel prompt dell'agente al momento dello scatto:
per questo passa gli stessi controlli delle note di memoria (lunghezza e istruzioni nascoste).
"""
import datetime as dt
import json
import pathlib
import uuid
from zoneinfo import ZoneInfo

from .scheduler import TIME_RE, Scheduler
from .scritture import LOCK_FILE, controlla_nota, scrivi_atomico

MAX_FONTE = 200


def valida_impegno(testo: str, data: str, orario: str, tz: str) -> list[str]:
    errori = []
    if not (testo or "").strip():
        errori.append("testo mancante")
    else:
        errori += controlla_nota(testo)
    try:
        d = dt.date.fromisoformat(data or "")
    except ValueError:
        return errori + ["data non valida, usa AAAA-MM-GG"]
    m = TIME_RE.match((orario or "").strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return errori + ["orario non valido, usa HH:MM in formato 24 ore"]
    quando = dt.datetime.combine(d, dt.time(int(m.group(1)), int(m.group(2))), ZoneInfo(tz))
    if quando <= dt.datetime.now(ZoneInfo(tz)):
        errori.append("l'impegno è nel passato")
    return errori


class Impegni:
    def __init__(self, data_dir: pathlib.Path, scheduler: Scheduler):
        self.dir = data_dir / "impegni"
        self.scheduler = scheduler

    def _file(self, pid: str) -> pathlib.Path:
        return self.dir / f"{pid}.json"

    def _leggi(self, pid: str) -> dict | None:
        f = self._file(pid)
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None

    def proponi(self, testo: str, data: str, orario: str, fonte: str = "") -> dict:
        testo = (testo or "").strip()
        errori = valida_impegno(testo, data, orario, self.scheduler.tz)
        if errori:
            return {"error": "impegno non valido: " + "; ".join(errori)}
        pid = uuid.uuid4().hex[:8]
        rec = {"id": pid, "testo": testo, "data": data, "orario": orario.strip(),
               "fonte": (fonte or "").strip()[:MAX_FONTE], "stato": "in_attesa",
               "creata": dt.datetime.now().isoformat(timespec="minutes")}
        self.dir.mkdir(parents=True, exist_ok=True)
        scrivi_atomico(self._file(pid), json.dumps(rec, ensure_ascii=False, indent=2))
        return {"ok": True, "id": pid, "nota": "serve la conferma dell'utente con /impegno-accetta"}

    def pendenti(self) -> list[dict]:
        if not self.dir.exists():
            return []
        out = []
        for f in sorted(self.dir.glob("*.json")):
            r = json.loads(f.read_text(encoding="utf-8"))
            if r["stato"] == "in_attesa":
                out.append(r)
        return out

    def accetta(self, pid: str) -> str:
        with LOCK_FILE:
            r = self._leggi(pid)
            if r is None or r["stato"] != "in_attesa":
                return f"nessun impegno in attesa con id {pid}"
            # ricontrollo alla conferma: nel frattempo la data potrebbe essere passata
            errori = valida_impegno(r["testo"], r["data"], r["orario"], self.scheduler.tz)
            if errori:
                return f"impegno {pid} non programmato: " + "; ".join(errori)
            istruzione = (f"Promemoria di un impegno preso dall'utente: {r['testo']}. "
                           "Ricordaglielo in una frase breve, in italiano.")
            esito = self.scheduler.create(
                nome=f"impegno: {r['testo'][:40]}", orario=r["orario"], giorni=[],
                tipo="agente", contenuto=istruzione, args={}, data=r["data"])
            if "error" in esito:
                return f"impegno {pid} non programmato: {esito['error']}"
            r["stato"] = "accettato"
            r["pianificazione"] = esito["id"]
            scrivi_atomico(self._file(pid), json.dumps(r, ensure_ascii=False, indent=2))
        return f"impegno programmato per {r['data']} alle {r['orario']} (id {esito['id']})"

    def rifiuta(self, pid: str) -> str:
        with LOCK_FILE:
            r = self._leggi(pid)
            if r is None or r["stato"] != "in_attesa":
                return f"nessun impegno in attesa con id {pid}"
            r["stato"] = "rifiutato"
            scrivi_atomico(self._file(pid), json.dumps(r, ensure_ascii=False, indent=2))
        return f"impegno {pid} rifiutato"


def make_impegni_tools(imp: Impegni) -> list:
    def proponi_impegno(testo: str, data: str, orario: str, fonte: str = "") -> dict:
        """Propone un impegno da ricordare a una data precisa. Non viene programmato finché
        l'utente non lo conferma. testo: l'impegno in una frase, senza citazioni.
        data: AAAA-MM-GG. orario: HH:MM in 24 ore. fonte: da quale messaggio o conversazione deriva."""
        return imp.proponi(testo, data, orario, fonte)

    return [proponi_impegno]
