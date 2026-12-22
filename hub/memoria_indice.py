"""Indice FTS5 della memoria su file: MEMORY.md e i log giornalieri in workspace/memory/.

- cerca(testo, limite): trova le righe che contengono le parole indicate, anche come prefisso
  ("temperat" trova "temperatura"). La query è sempre trattata come parole tra virgolette,
  mai come sintassi FTS5.
- Aggiornamento incrementale: a ogni ricerca confronta la data di modifica dei file e
  reindicizza solo quelli cambiati; rimuove quelli cancellati.
- L'indice è un cache: si può cancellare, si ricostruisce dai file. Il database vive in data/.
"""
import pathlib
import re
import sqlite3
import threading
from contextlib import closing

MAX_LIMITE = 20


def _query_sicura(testo: str) -> str | None:
    """Parole tra virgolette, ciascuna come prefisso, unite con AND. None se vuota."""
    parole = re.findall(r"\w+", testo or "")
    if not parole:
        return None
    return " ".join('"' + p.replace('"', '""') + '"*' for p in parole)


class IndiceMemoria:
    def __init__(self, db_path, ws: pathlib.Path):
        self.db_path = str(db_path)
        self.ws = ws
        self._lock = threading.Lock()
        self._crea_schema()

    def _connessione(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path, check_same_thread=False)

    def _crea_schema(self) -> None:
        pathlib.Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._lock, closing(self._connessione()) as con, con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS file_stato (
                    file TEXT PRIMARY KEY,
                    mtime REAL NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS righe_fts USING fts5(
                    testo, file UNINDEXED, numero UNINDEXED,
                    tokenize='unicode61 remove_diacritics 2'
                );
            """)

    def _file_indicizzabili(self) -> dict[str, pathlib.Path]:
        """Nome logico -> percorso: MEMORY.md e i log giornalieri."""
        file: dict[str, pathlib.Path] = {}
        memoria = self.ws / "MEMORY.md"
        if memoria.exists():
            file["MEMORY.md"] = memoria
        cartella = self.ws / "memory"
        if cartella.exists():
            for p in sorted(cartella.glob("*.md")):
                file[p.name] = p
        return file

    def aggiorna(self) -> None:
        """Reindicizza i file cambiati, rimuove quelli spariti."""
        with self._lock, closing(self._connessione()) as con, con:
            presenti = self._file_indicizzabili()
            indicizzati = {r[0]: r[1] for r in con.execute("SELECT file, mtime FROM file_stato")}
            for nome in set(indicizzati) - set(presenti):
                con.execute("DELETE FROM righe_fts WHERE file = ?", (nome,))
                con.execute("DELETE FROM file_stato WHERE file = ?", (nome,))
            for nome, p in presenti.items():
                mtime = p.stat().st_mtime
                if indicizzati.get(nome) == mtime:
                    continue
                con.execute("DELETE FROM righe_fts WHERE file = ?", (nome,))
                testo = p.read_text(encoding="utf-8")
                for numero, riga in enumerate(testo.splitlines(), start=1):
                    if riga.strip():
                        con.execute("INSERT INTO righe_fts (testo, file, numero) VALUES (?, ?, ?)",
                                    (riga, nome, numero))
                con.execute("INSERT OR REPLACE INTO file_stato (file, mtime) VALUES (?, ?)", (nome, mtime))

    def cerca(self, testo: str, limite: int = 20) -> list[dict]:
        query = _query_sicura(testo)
        if query is None:
            return []
        limite = max(1, min(int(limite), MAX_LIMITE))
        self.aggiorna()
        with self._lock, closing(self._connessione()) as con, con:
            righe = con.execute(
                """SELECT file, numero, testo FROM righe_fts
                   WHERE righe_fts MATCH ? ORDER BY bm25(righe_fts) LIMIT ?""",
                (query, limite)).fetchall()
        return [{"file": f, "riga": f"{t}"} for f, _n, t in righe]
