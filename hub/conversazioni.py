"""Memoria delle conversazioni: ogni messaggio in SQLite con indice FTS5, cercabile dall'agente.

- registra(sessione, ruolo, testo): salva un messaggio (ruolo: user o assistant)
- cerca(testo, limite): trova messaggi passati; la query è sempre trattata come parole
  tra virgolette, mai come sintassi FTS5
- make_conversazioni_tools: il tool cerca_conversazioni per l'agente

Il database vive in data/ e non va mai esposto via API.
"""
import datetime as dt
import re
import sqlite3
import threading
from contextlib import closing

MAX_FRAMMENTO = 300
MAX_LIMITE = 10


def _query_sicura(testo: str) -> str | None:
    """Trasforma il testo in una query FTS5 di parole tra virgolette (AND). None se vuota."""
    parole = re.findall(r"\w+", testo or "")
    if not parole:
        return None
    return " ".join('"' + p.replace('"', '""') + '"' for p in parole)


class Conversazioni:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        self._lock = threading.Lock()
        self._crea_schema()

    def _connessione(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path, check_same_thread=False)
        con.row_factory = sqlite3.Row
        return con

    def _crea_schema(self) -> None:
        with self._lock, closing(self._connessione()) as con, con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS messaggi (
                    id INTEGER PRIMARY KEY,
                    sessione TEXT NOT NULL,
                    t TEXT NOT NULL,
                    ruolo TEXT NOT NULL,
                    testo TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS messaggi_fts USING fts5(
                    testo, content='messaggi', content_rowid='id',
                    tokenize='unicode61 remove_diacritics 2'
                );
                CREATE TRIGGER IF NOT EXISTS messaggi_ai AFTER INSERT ON messaggi BEGIN
                    INSERT INTO messaggi_fts(rowid, testo) VALUES (new.id, new.testo);
                END;
                CREATE TRIGGER IF NOT EXISTS messaggi_ad AFTER DELETE ON messaggi BEGIN
                    INSERT INTO messaggi_fts(messaggi_fts, rowid, testo) VALUES ('delete', old.id, old.testo);
                END;
            """)

    def registra(self, sessione: str, ruolo: str, testo: str) -> None:
        testo = (testo or "").strip()
        if not testo:
            return
        with self._lock, closing(self._connessione()) as con, con:
            con.execute("INSERT INTO messaggi (sessione, t, ruolo, testo) VALUES (?, ?, ?, ?)",
                        (sessione, dt.datetime.now().isoformat(timespec="seconds"), ruolo, testo))

    def cerca(self, testo: str, limite: int = 5) -> list[dict]:
        query = _query_sicura(testo)
        if query is None:
            return []
        limite = max(1, min(int(limite), MAX_LIMITE))
        with self._lock, closing(self._connessione()) as con, con:
            righe = con.execute(
                """SELECT m.sessione, m.t, m.ruolo, m.testo
                   FROM messaggi_fts f JOIN messaggi m ON m.id = f.rowid
                   WHERE messaggi_fts MATCH ?
                   ORDER BY bm25(messaggi_fts) LIMIT ?""",
                (query, limite)).fetchall()
        return [{"sessione": r["sessione"], "data": r["t"], "ruolo": r["ruolo"],
                 "frammento": r["testo"][:MAX_FRAMMENTO]} for r in righe]


def make_conversazioni_tools(conv: Conversazioni) -> list:
    def cerca_conversazioni(testo: str, limite: int = 5) -> dict:
        """Cerca nelle conversazioni passate messaggi che contengono le parole indicate.
        Usalo quando l'utente chiede se se ne è già parlato o cosa era stato detto.
        testo: le parole da cercare. limite: quanti risultati (massimo 10)."""
        risultati = conv.cerca(testo, limite)
        if not risultati:
            return {"risultati": [], "nota": "nessun messaggio trovato"}
        return {"risultati": risultati}

    return [cerca_conversazioni]
