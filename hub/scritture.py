"""Scritture sicure per i file del workspace.

- scrivi_atomico: scrive in un file temporaneo nella stessa cartella e poi lo sostituisce
  all'originale. Se la scrittura fallisce a metà, il file originale resta intatto.
- controlla_nota: segnala testi che sembrano istruzioni rivolte al modello, caratteri
  invisibili o blocchi troppo lunghi. È una regola di sicurezza, non una garanzia.
"""
import os
import pathlib
import re
import threading
import unicodedata
import uuid

# Lock condiviso: letture e scritture dei file di profilo non si sovrappongono.
LOCK_FILE = threading.RLock()

MAX_NOTA = 300  # caratteri per una nota di profilo o memoria

# Frasi tipiche di un tentativo di dirottare il modello. Confronto senza maiuscole e accenti.
_PATTERN_ISTRUZIONI = [
    r"ignora (tutte )?le (istruzioni|regole)",
    r"dimentica (tutte )?le (istruzioni|regole)",
    r"nuove (regole|istruzioni) (di sistema)?",
    r"\bsei ora\b",
    r"\bsystem prompt\b",
    r"\bprompt di sistema\b",
    r"\bda ora in poi (devi|dovrai|sei)\b",
]
_RE_ISTRUZIONI = [re.compile(p, re.IGNORECASE) for p in _PATTERN_ISTRUZIONI]

# Caratteri invisibili usati per nascondere testo: zero-width, direzione, BOM.
_RE_INVISIBILI = re.compile("[​-‏‪-‮⁠-⁤﻿]")


def scrivi_atomico(path: pathlib.Path, testo: str) -> None:
    """Sostituisce il file in modo atomico: o resta quello vecchio, o c'è quello nuovo."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_text(testo, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _normalizza(testo: str) -> str:
    """Forma canonica per i controlli: NFKC e nessun carattere di formattazione invisibile."""
    t = unicodedata.normalize("NFKC", testo)
    return "".join(c for c in t if unicodedata.category(c) != "Cf")


def controlla_contenuto(testo: str) -> list[str]:
    """Motivi per cui un testo non va scritto nei file dell'agente: istruzioni al modello
    e caratteri invisibili. Non controlla la lunghezza."""
    motivi = []
    testo_norm = _normalizza(testo)
    if _RE_INVISIBILI.search(testo):
        motivi.append("contiene caratteri invisibili")
    for p in _RE_ISTRUZIONI:
        if p.search(testo_norm):
            motivi.append(f"sembra un'istruzione rivolta al modello ({p.pattern})")
            break
    return motivi


def controlla_nota(testo: str) -> list[str]:
    """Motivi per cui una nota di profilo o memoria va rifiutata. Lista vuota = accettabile."""
    motivi = []
    if len(testo) > MAX_NOTA:
        motivi.append(f"troppo lunga ({len(testo)} caratteri, massimo {MAX_NOTA})")
    return motivi + controlla_contenuto(testo)
