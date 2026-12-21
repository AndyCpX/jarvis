"""Audit append-only delle operazioni del gateway.

Registra metadati, mai contenuti: niente oggetto, corpo, mittenti, indirizzi, token.
"""
import json
import pathlib
import threading
import time
from datetime import datetime, timezone

_LOCK = threading.Lock()


class Audit:
    def __init__(self, file: pathlib.Path):
        self.file = pathlib.Path(file)

    def scrivi(self, profilo: str, operazione: str, esito: str,
               durata_ms: int = 0, tipo_errore: str = "") -> None:
        riga = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "profilo": profilo,
            "operazione": operazione,
            "esito": esito,
            "durata_ms": durata_ms,
            "tipo_errore": tipo_errore,
        }
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK, self.file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")


class Cronometro:
    """Millisecondi trascorsi dentro il blocco `with`; `ms` è valido anche durante il blocco."""

    def __enter__(self):
        self.inizio = time.monotonic()
        return self

    @property
    def ms(self) -> int:
        return int((time.monotonic() - self.inizio) * 1000)

    def __exit__(self, *a):
        return False
