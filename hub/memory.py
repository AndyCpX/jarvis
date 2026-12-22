"""Identità e memoria: file del workspace nel prompt, più due tool di memoria.

Come Hermes (tools/memory_tool.py):
- snapshot congelato per sessione: i file di memoria entrano nel prompt alla prima chiamata
  della sessione. Le modifiche su disco valgono dalla sessione successiva, così il prefisso
  del prompt resta stabile e la cache del modello non si invalida.
- voci duplicate rimosse; righe con istruzioni rivolte al modello sostituite da un segnaposto
  nel prompt. Il file su disco non viene toccato.
- il log del giorno ha un limite: oltre il limite memory_append risponde con un errore esplicito.
"""
import datetime as dt
import logging
import pathlib

from google.adk.agents.readonly_context import ReadonlyContext

from .feedback import carica_limiti
from .memoria_indice import IndiceMemoria
from .scritture import LOCK_FILE, controlla_contenuto, controlla_nota, scrivi_atomico

log = logging.getLogger(__name__)

BOOT_FILES = ["IDENTITY.md", "SOUL.md", "USER.md", "AGENTS.md", "TOOLS.md", "MEMORY.md"]
MAX_CHARS = 8000
LIMITE_LOG_GIORNO = 2200  # caratteri per il log di un giorno, come memory_char_limit di Hermes
MAX_GIORNI_RECENTI = 14   # massimo giorni che memoria_recente può leggere
MAX_RIGHE_RECENTI = 200   # massimo righe restituite da memoria_recente
MAX_SNAPSHOT = 50         # sessioni con lo snapshot in memoria; le più vecchie vengono scartate

RUNTIME_RULES = (
    "Regole di sistema:\n"
    "- Capability locali: per usarne una subito chiama run_capability(nome, argomenti_json). Non serve attivarla.\n"
    "- Gestione: list_capabilities, enable_capability, disable_capability, reload_capabilities.\n"
    "- Pianificazioni: schedule_create, schedule_list, schedule_delete, schedule_run_now.\n"
    "- Skill: usa gli strumenti skill per elencarle e caricarle prima di seguirle.\n"
    "- Non dichiarare di ricordare ciò che non compare nei file o in memory_search.\n"
    "- Se l'utente ti corregge o esprime una preferenza, chiama registra_feedback con le sue parole.\n"
    "- Per un fatto stabile su di lui, usa proponi_modifica: non scrivere direttamente in USER.md o MEMORY.md.\n"
    "- Instradamento: preferenze e dati sulla persona vanno in USER.md; fatti su ambiente, strumenti, "
    "percorsi e configurazioni vanno in MEMORY.md. Un fatto va in un solo file.\n"
    "- Proponi una modifica solo se il fatto emerge da un messaggio dell'utente o da un risultato di tool. "
    "Non dedurre tratti, ruolo o umore dal tono o dall'argomento.\n"
    "- In proponi_modifica scrivi un fatto durevole in una frase, senza date, episodi o citazioni.\n"
    "- Se un tool risponde 'in_attesa_di_approvazione', l'azione non è ancora eseguita: dillo all'utente.\n"
    "- Quando esegui un task già pianificato, svolgilo e non creare nuove pianificazioni.\n"
    "- Quando riporti dati da un tool, usa i valori esatti del risultato: non reinterpretare né cambiare le cifre. "
    "Se un campo manca o è zero, riportalo così com'è (es. probabilità di pioggia 0 %, non 100 %).\n"
    "- Per il meteo, dopo il tool rispondi con una sola frase breve: temperature e pioggia sono già mostrate "
    "all'utente in una card, non ripeterli in elenco."
)


def voci_per_prompt(testo: str, nome: str) -> str:
    """Testo di un file di memoria pronto per il prompt: righe vuote e duplicate tolte,
    righe con istruzioni al modello sostituite da un segnaposto. Il file non cambia."""
    viste: set[str] = set()
    out: list[str] = []
    for riga in testo.splitlines():
        if not riga.strip() or riga in viste:
            continue
        viste.add(riga)
        if controlla_contenuto(riga):
            out.append(f"- [BLOCCATO: riga di {nome} con istruzioni al modello, esclusa dal prompt; rimuovila dal file]")
        else:
            out.append(riga)
    return "\n".join(out)


def _blocco_boot(root: pathlib.Path) -> str:
    ws = root / "workspace"
    limiti = carica_limiti(root)
    parts = []
    for name in BOOT_FILES:
        p = ws / name
        if not p.exists():
            continue
        testo = p.read_text(encoding="utf-8")
        if name in limiti:
            if len(testo) > limiti[name]:
                log.warning("%s supera il limite di %d caratteri (%d): le voci restano nel prompt", name, limiti[name], len(testo))
            testo = voci_per_prompt(testo, name)
        parts.append(f'<file name="{name}">\n{testo[:MAX_CHARS]}\n</file>')
    today = dt.date.today()
    for day in (today, today - dt.timedelta(days=1)):
        p = ws / "memory" / f"{day.isoformat()}.md"
        if p.exists():
            testo = voci_per_prompt(p.read_text(encoding="utf-8"), f"memory/{p.name}")
            parts.append(f'<file name="memory/{p.name}">\n{testo[:MAX_CHARS]}\n</file>')
    return "\n\n".join(parts)


def make_instruction(root: pathlib.Path):
    snapshot: dict[str, str] = {}  # chiave: id della sessione; valore: blocco fissato alla prima chiamata

    def instruction(ctx: ReadonlyContext) -> str:
        chiave = getattr(getattr(ctx, "session", None), "id", None) or "default"
        if chiave not in snapshot:
            if len(snapshot) >= MAX_SNAPSHOT:
                snapshot.pop(next(iter(snapshot)))
            snapshot[chiave] = _blocco_boot(root)
        return snapshot[chiave] + "\n\n" + RUNTIME_RULES

    return instruction


def make_memory_tools(root: pathlib.Path, indice_db: pathlib.Path | None = None) -> list:
    ws = root / "workspace"
    indice = IndiceMemoria(indice_db or root / "data" / "memoria_indice.db", ws)

    def memory_append(text: str) -> dict:
        """Salva nel log di oggi un fatto utile da ricordare (preferenze, decisioni, scadenze)."""
        motivi = controlla_nota(text)
        if motivi:
            return {"error": "nota non salvata: " + "; ".join(motivi)}
        now = dt.datetime.now()
        p = ws / "memory" / f"{now:%Y-%m-%d}.md"
        riga = f"- {now:%H:%M} {text}\n"
        with LOCK_FILE:
            attuale = p.read_text(encoding="utf-8") if p.exists() else ""
            if len(attuale) + len(riga) > LIMITE_LOG_GIORNO:
                return {"error": f"log di oggi pieno: {len(attuale)} caratteri, limite {LIMITE_LOG_GIORNO}. "
                                 "Scrivi una nota più breve o consolida il log."}
            scrivi_atomico(p, attuale + riga)
        return {"ok": True, "file": p.name}

    def memory_search(query: str) -> dict:
        """Cerca parole in MEMORY.md e nei log giornalieri. Trova anche le forme che iniziano
        con le parole indicate (es. 'temperat' trova 'temperatura')."""
        hits = indice.cerca(query)
        if not hits:
            return {"risultati": [], "nota": "nessuna riga trovata"}
        return {"risultati": hits}

    def memoria_recente(giorni: int = 7) -> dict:
        """Legge le note degli ultimi giorni dai log della memoria, in sola lettura.
        Usalo per il consolidamento: proponi solo fatti stabili che emergono da queste note."""
        giorni = max(1, min(int(giorni), MAX_GIORNI_RECENTI))
        oggi = dt.date.today()
        note: dict[str, list[str]] = {}
        righe_totali = 0
        for n in range(giorni):
            giorno = oggi - dt.timedelta(days=n)
            p = ws / "memory" / f"{giorno:%Y-%m-%d}.md"
            if not p.exists():
                continue
            righe = [r for r in p.read_text(encoding="utf-8").splitlines() if r.strip()]
            righe = righe[: max(0, MAX_RIGHE_RECENTI - righe_totali)]
            if righe:
                note[p.stem] = righe
                righe_totali += len(righe)
            if righe_totali >= MAX_RIGHE_RECENTI:
                break
        return {"note": note, "righe": righe_totali}

    return [memory_append, memory_search, memoria_recente]
