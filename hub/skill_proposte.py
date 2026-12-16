"""Proposte di skill: l'agente propone una procedura, l'utente la approva con un comando.

- proponi_skill: valida e mette in coda una proposta in data/skill_proposte/<uuid>.json
- Hub.comando gestisce /skill-pendenti, /skill-accetta <id>, /skill-rifiuta <id>
- accettare scrive skills/<nome>/SKILL.md (cartella già letta dal catalogo) con frontmatter
  generato dal codice, non dal modello. Non sovrascrive mai una skill esistente.

Il modello non controlla mai il frontmatter: name e description sono quelli validati qui.
"""
import json
import pathlib
import re
import uuid
from datetime import datetime

from .scritture import LOCK_FILE, controlla_contenuto, scrivi_atomico

NOME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_NOME = 64
MAX_DESCRIZIONE = 1024
MAX_CONTENUTO = 8000  # le skill finiscono nel prompt: stesso ordine di MAX_CHARS
RISERVATI = {"con", "prn", "aux", "nul", "com1", "lpt1"}  # nomi riservati su Windows


def valida_proposta(nome: str, descrizione: str, contenuto: str) -> list[str]:
    errori = []
    if not NOME_RE.match(nome or "") or len(nome) > MAX_NOME:
        errori.append("nome non valido: solo minuscole, cifre e trattini, massimo 64 caratteri")
    elif nome in RISERVATI:
        errori.append("nome riservato")
    if not (descrizione or "").strip():
        errori.append("descrizione mancante")
    elif len(descrizione) > MAX_DESCRIZIONE:
        errori.append(f"descrizione troppo lunga (massimo {MAX_DESCRIZIONE})")
    if not (contenuto or "").strip():
        errori.append("contenuto mancante")
    elif len(contenuto) > MAX_CONTENUTO:
        errori.append(f"contenuto troppo lungo ({len(contenuto)} caratteri, massimo {MAX_CONTENUTO})")
    else:
        errori += controlla_contenuto(contenuto + " " + (descrizione or ""))
    return errori


class SkillProposte:
    def __init__(self, data_dir: pathlib.Path, skills_dir: pathlib.Path, builtin_dir: pathlib.Path):
        self.dir = data_dir / "skill_proposte"
        self.skills_dir = skills_dir          # dove vanno le skill approvate (già in skill_dirs)
        self.builtin_dir = builtin_dir        # skill di sistema: collisione controllata anche qui

    def _file(self, pid: str) -> pathlib.Path:
        return self.dir / f"{pid}.json"

    def _leggi(self, pid: str) -> dict | None:
        f = self._file(pid)
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None

    def proponi(self, nome: str, descrizione: str, contenuto: str) -> dict:
        errori = valida_proposta(nome, descrizione, contenuto)
        if errori:
            return {"error": "proposta non valida: " + "; ".join(errori)}
        if self._esiste(nome):
            return {"error": f"esiste già una skill chiamata {nome}"}
        pid = uuid.uuid4().hex[:8]
        rec = {"id": pid, "nome": nome, "descrizione": descrizione.strip(),
               "contenuto": contenuto.strip(), "stato": "in_attesa",
               "creata": datetime.now().isoformat(timespec="minutes")}
        self.dir.mkdir(parents=True, exist_ok=True)
        scrivi_atomico(self._file(pid), json.dumps(rec, ensure_ascii=False, indent=2))
        return {"ok": True, "id": pid, "nota": "serve la conferma dell'utente con /skill-accetta"}

    def pendenti(self) -> list[dict]:
        if not self.dir.exists():
            return []
        out = []
        for f in sorted(self.dir.glob("*.json")):
            r = json.loads(f.read_text(encoding="utf-8"))
            if r["stato"] == "in_attesa":
                out.append(r)
        return out

    def _esiste(self, nome: str) -> bool:
        return (self.skills_dir / nome).exists() or (self.builtin_dir / nome).exists()

    def accetta(self, pid: str) -> str:
        with LOCK_FILE:
            r = self._leggi(pid)
            if r is None or r["stato"] != "in_attesa":
                return f"nessuna proposta in attesa con id {pid}"
            errori = valida_proposta(r["nome"], r["descrizione"], r["contenuto"])
            if errori:
                return f"proposta {pid} non applicata: " + "; ".join(errori)
            cartella = self.skills_dir / r["nome"]
            if self._esiste(r["nome"]):
                return f"proposta {pid} non applicata: esiste già una skill {r['nome']}"
            cartella.mkdir(parents=True, exist_ok=False)  # mai sovrascrivere
            testo = (f"---\nname: {r['nome']}\ndescription: {json.dumps(r['descrizione'], ensure_ascii=False)}\n"
                     f"---\n\n{r['contenuto']}\n")
            scrivi_atomico(cartella / "SKILL.md", testo)
            r["stato"] = "accettata"
            scrivi_atomico(self._file(pid), json.dumps(r, ensure_ascii=False, indent=2))
        return f"skill {r['nome']} creata in {cartella}"

    def rifiuta(self, pid: str) -> str:
        with LOCK_FILE:
            r = self._leggi(pid)
            if r is None or r["stato"] != "in_attesa":
                return f"nessuna proposta in attesa con id {pid}"
            r["stato"] = "rifiutata"
            scrivi_atomico(self._file(pid), json.dumps(r, ensure_ascii=False, indent=2))
        return f"proposta {pid} rifiutata"


def make_skill_tools(sp: SkillProposte) -> list:
    def proponi_skill(nome: str, descrizione: str, contenuto: str) -> dict:
        """Propone una procedura riutilizzabile dopo un compito riuscito. Non viene attivata
        finché l'utente non la accetta. nome: minuscole e trattini (es. 'riassunto-email').
        descrizione: a cosa serve, in una frase. contenuto: istruzioni in markdown, senza frontmatter."""
        return sp.proponi(nome, descrizione, contenuto)

    return [proponi_skill]
