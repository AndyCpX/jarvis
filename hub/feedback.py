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

from .scritture import LOCK_FILE, controlla_nota, scrivi_atomico

TIPI = {"correzione", "preferenza", "approvazione", "rifiuto"}
MODIFIABILI = {"USER.md", "MEMORY.md"}
# Caratteri massimi per file (come Hermes). Sovrascrivibili in config/memoria.json.
LIMITI_DEFAULT = {"USER.md": 1375, "MEMORY.md": 2200}


def carica_limiti(root: pathlib.Path) -> dict[str, int]:
    f = root / "config" / "memoria.json"
    limiti = dict(LIMITI_DEFAULT)
    if f.exists():
        limiti.update({k: int(v) for k, v in json.loads(f.read_text(encoding="utf-8")).items() if k in MODIFIABILI})
    return limiti


def _norm(testo: str) -> str:
    return " ".join(testo.lower().split())


def _gia_nel_file(percorso: pathlib.Path, testo: str) -> bool:
    """True se una riga del file, normalizzata, coincide con il testo proposto."""
    if not percorso.exists():
        return False
    voce = _norm(testo.lstrip("- ").strip())
    return any(_norm(r.lstrip("- ").strip()) == voce for r in percorso.read_text(encoding="utf-8").splitlines())


class Feedback:
    def __init__(self, data_dir: pathlib.Path, workspace: pathlib.Path, limiti: dict[str, int] | None = None):
        self.data_dir = data_dir
        self.ws = workspace
        self.limiti = limiti or dict(LIMITI_DEFAULT)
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
    def _sforamento(self, file: str, testo: str, attuale: str | None = None) -> str | None:
        """Messaggio di errore se aggiungere testo supererebbe il limite del file, altrimenti None."""
        if attuale is None:
            path = self.ws / file
            attuale = path.read_text(encoding="utf-8") if path.exists() else ""
        riga = f"\n- {testo} (aggiunto {dt.date.today().isoformat()})\n"
        totale = len(attuale) + len(riga)
        limite = self.limiti[file]
        if totale > limite:
            return f"{file} sarebbe di {totale} caratteri, il limite è {limite}"
        return None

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
        motivi = controlla_nota(testo.strip())
        if motivi:
            return {"error": "nota non accettabile: " + "; ".join(motivi),
                    "suggerimento": "scrivi un fatto durevole in una frase, senza date, episodi o citazioni"}
        testo = testo.strip()
        if _gia_nel_file(self.ws / file, testo):
            return {"error": f"già presente in {file}", "nota": "non serve proporlo di nuovo"}
        items = self._load()
        gia = next((x for x in items if x["stato"] == "in_attesa" and x["file"] == file
                    and x["testo"] == testo), None)
        if gia is not None:  # stessa proposta già in coda: niente duplicati
            return {"ok": True, "id": gia["id"], "stato": "in_attesa", "nota": "già in attesa di conferma"}
        sforamento = self._sforamento(file, testo)
        if sforamento:
            return {"error": sforamento, "nota": "consolida il file: sostituisci o rimuovi voci prima di proporre"}
        p = {"id": uuid.uuid4().hex[:6], "file": file, "testo": testo, "motivo": motivo,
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
        motivi = controlla_nota(p["testo"])
        if motivi:
            return f"proposta {pid} non applicata: " + "; ".join(motivi)
        path = self.ws / p["file"]
        with LOCK_FILE:  # lettura e scrittura come un'unica operazione
            testo_attuale = path.read_text(encoding="utf-8") if path.exists() else ""
            riga = f"\n- {p['testo']} (aggiunto {dt.date.today().isoformat()})\n"
            sforamento = self._sforamento(p["file"], p["testo"], testo_attuale)
            if sforamento:
                return f"proposta {pid} non applicata: {sforamento}"
            scrivi_atomico(path, testo_attuale + riga)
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
