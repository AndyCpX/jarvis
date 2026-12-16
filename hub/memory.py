"""Identità e memoria: file del workspace nel prompt, più due tool di memoria."""
import datetime as dt
import pathlib

from google.adk.agents.readonly_context import ReadonlyContext

from .scritture import LOCK_FILE, controlla_nota, scrivi_atomico

BOOT_FILES = ["IDENTITY.md", "SOUL.md", "USER.md", "AGENTS.md", "TOOLS.md", "MEMORY.md"]
MAX_CHARS = 8000

RUNTIME_RULES = (
    "Regole di sistema:\n"
    "- Capability locali: per usarne una subito chiama run_capability(nome, argomenti_json). Non serve attivarla.\n"
    "- Gestione: list_capabilities, enable_capability, disable_capability, reload_capabilities.\n"
    "- Pianificazioni: schedule_create, schedule_list, schedule_delete, schedule_run_now.\n"
    "- Skill: usa gli strumenti skill per elencarle e caricarle prima di seguirle.\n"
    "- Non dichiarare di ricordare ciò che non compare nei file o in memory_search.\n"
    "- Se l'utente ti corregge o esprime una preferenza, chiama registra_feedback con le sue parole.\n"
    "- Per un fatto stabile su di lui, usa proponi_modifica: non scrivere direttamente in USER.md o MEMORY.md.\n"
    "- In proponi_modifica scrivi un fatto durevole in una frase, senza date, episodi o citazioni.\n"
    "- Se un tool risponde 'in_attesa_di_approvazione', l'azione non è ancora eseguita: dillo all'utente.\n"
    "- Quando esegui un task già pianificato, svolgilo e non creare nuove pianificazioni.\n"
    "- Quando riporti dati da un tool, usa i valori esatti del risultato: non reinterpretare né cambiare le cifre. "
    "Se un campo manca o è zero, riportalo così com'è (es. probabilità di pioggia 0 %, non 100 %).\n"
    "- Per il meteo, dopo il tool rispondi con una sola frase breve: temperature e pioggia sono già mostrate "
    "all'utente in una card, non ripeterli in elenco."
)


def make_instruction(root: pathlib.Path):
    ws = root / "workspace"

    def instruction(ctx: ReadonlyContext) -> str:
        parts = []
        for name in BOOT_FILES:
            p = ws / name
            if p.exists():
                parts.append(f'<file name="{name}">\n{p.read_text(encoding="utf-8")[:MAX_CHARS]}\n</file>')
        today = dt.date.today()
        for day in (today, today - dt.timedelta(days=1)):
            p = ws / "memory" / f"{day.isoformat()}.md"
            if p.exists():
                parts.append(f'<file name="memory/{p.name}">\n{p.read_text(encoding="utf-8")[:MAX_CHARS]}\n</file>')
        parts.append(RUNTIME_RULES)
        return "\n\n".join(parts)

    return instruction


def make_memory_tools(root: pathlib.Path) -> list:
    ws = root / "workspace"

    def memory_append(text: str) -> dict:
        """Salva nel log di oggi un fatto utile da ricordare (preferenze, decisioni, scadenze)."""
        motivi = controlla_nota(text)
        if motivi:
            return {"error": "nota non salvata: " + "; ".join(motivi)}
        now = dt.datetime.now()
        p = ws / "memory" / f"{now:%Y-%m-%d}.md"
        with LOCK_FILE:
            attuale = p.read_text(encoding="utf-8") if p.exists() else ""
            scrivi_atomico(p, attuale + f"- {now:%H:%M} {text}\n")
        return {"ok": True, "file": p.name}

    def memory_search(query: str) -> dict:
        """Cerca un testo in MEMORY.md e nei log giornalieri."""
        q = query.lower()
        hits = []
        for p in [ws / "MEMORY.md", *sorted((ws / "memory").glob("*.md"))]:
            if not p.exists():
                continue
            for line in p.read_text(encoding="utf-8").splitlines():
                if q in line.lower():
                    hits.append({"file": p.name, "riga": line})
        return {"risultati": hits[:20]}

    return [memory_append, memory_search]
