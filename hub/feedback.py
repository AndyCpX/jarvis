"""Feedback e proposte di modifica.

- registra_feedback: salva correzioni, preferenze, approvazioni e rifiuti in data/feedback.jsonl
- proponi_modifica: mette in coda una modifica a USER.md o MEMORY.md; NON la applica
- /accetta, /rifiuta (comandi di chat): solo l'utente decide, mai il modello

I file di identità (SOUL.md, IDENTITY.md, AGENTS.md, TOOLS.md) non sono modificabili da proposte.
"""
import datetime as dt
import json
import pathlib
import uuid

TIPI = {"correzione", "preferenza", "approvazione", "rifiuto"}
MODIFIABILI = {"USER.md", "MEMORY.md"}


class Feedback:
    def __init__(self, data_dir: pathlib.Path, workspace: pathlib.Path):
        self.data_dir = data_dir
        self.ws = workspace
        self.feedback_file = data_dir / "feedback.jsonl"
        self.prop_file = data_dir / "proposte.json"

    # ---- feedback ----
    def registra(self, tipo: str, contesto: str, commento: str) -> dict:
        if tipo not in TIPI:
            return {"error": f"tipo non valido, usa uno tra {sorted(TIPI)}"}
        rec = {"t": dt.datetime.now().isoformat(timespec="seconds"), "tipo": tipo,
               "contesto": contesto, "commento": commento}
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with self.feedback_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return {"ok": True}

    # ---- proposte ----
    def _load(self) -> list[dict]:
        return json.loads(self.prop_file.read_text(encoding="utf-8")) if self.prop_file.exists() else []

    def _save(self, items: list[dict]) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.prop_file.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

    def proponi(self, file: str, testo: str, motivo: str) -> dict:
        if file not in MODIFIABILI:
            return {"error": f"file non modificabile tramite proposte: {file}", "ammessi": sorted(MODIFIABILI)}
        if not testo.strip():
            return {"error": "testo vuoto"}
        items = self._load()
        p = {"id": uuid.uuid4().hex[:6], "file": file, "testo": testo.strip(), "motivo": motivo,
             "stato": "in_attesa", "creata": dt.datetime.now().isoformat(timespec="minutes")}
        items.append(p)
        self._save(items)
        return {"ok": True, "id": p["id"], "stato": "in_attesa", "nota": "serve la conferma dell'utente con /accetta"}

    def pendenti(self) -> list[dict]:
        return [p for p in self._load() if p["stato"] == "in_attesa"]

    def accetta(self, pid: str) -> str:
        items = self._load()
        p = next((x for x in items if x["id"] == pid and x["stato"] == "in_attesa"), None)
        if p is None:
            return f"nessuna proposta in attesa con id {pid}"
        path = self.ws / p["file"]
        with path.open("a", encoding="utf-8") as f:
            f.write(f"\n- {p['testo']} (aggiunto {dt.date.today().isoformat()})\n")
        p["stato"] = "accettata"
        self._save(items)
        return f"applicata a {p['file']}: {p['testo']}"

    def rifiuta(self, pid: str) -> str:
        items = self._load()
        p = next((x for x in items if x["id"] == pid and x["stato"] == "in_attesa"), None)
        if p is None:
            return f"nessuna proposta in attesa con id {pid}"
        p["stato"] = "rifiutata"
        self._save(items)
        return f"proposta {pid} rifiutata"


def make_feedback_tools(fb: Feedback) -> list:
    def registra_feedback(tipo: str, contesto: str, commento: str) -> dict:
        """Registra un segnale dall'utente: tipo tra correzione, preferenza, approvazione, rifiuto.
        contesto: cosa stava facendo l'agente. commento: la correzione o preferenza espressa dall'utente, con parole sue."""
        return fb.registra(tipo, contesto, commento)

    def proponi_modifica(file: str, testo: str, motivo: str) -> dict:
        """Propone di aggiungere una nota a USER.md o MEMORY.md. Non viene applicata
        finché l'utente non la accetta. motivo: perché la proponi, in una frase."""
        return fb.proponi(file, testo, motivo)

    return [registra_feedback, proponi_modifica]
