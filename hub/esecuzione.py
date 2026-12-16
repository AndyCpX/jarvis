"""Esecuzione di codice su richiesta, con permesso per sessione.

Regole:
- la prima chiamata di una sessione va in coda (ApprovalQueue) con anteprima del codice;
- /approva <id> concede alla sessione un permesso per al massimo `limite` esecuzioni,
  valido per `ttl_s` secondi, e subito esegue la richiesta approvata;
- finiti i tentativi o scaduto il tempo, la chiamata successiva torna in coda;
- /revoca annulla i permessi di tutte le sessioni;
- i file in input_dir vengono copiati nella cartella di lavoro di ogni esecuzione;
- ogni esecuzione è registrata in log_path (JSON Lines), con codice ed esito.

Il permesso è per id di sessione ADK, quindi due conversazioni non condividono approvazioni.
"""
import asyncio
import json
import pathlib
import time
import uuid
from datetime import datetime

from .dynamic import ApprovalQueue
from .sandbox import Sandbox

LIMITE_TENTATIVI = 5      # esecuzioni consentite per ogni approvazione
TTL_PERMESSO_S = 30 * 60  # durata del permesso
ANTEPRIMA_RIGHE = 15


def anteprima(codice: str, righe: int = ANTEPRIMA_RIGHE) -> str:
    """Le prime righe del codice, perché chi approva veda cosa sta autorizzando."""
    elenco = codice.splitlines()
    testo = "\n".join(elenco[:righe])
    if len(elenco) > righe:
        testo += f"\n... (+{len(elenco) - righe} righe)"
    return testo


class Esecuzioni:
    def __init__(self, sandbox: Sandbox, cartella_base: pathlib.Path,
                 approvals: ApprovalQueue, input_dir: pathlib.Path,
                 log_path: pathlib.Path, limite: int = LIMITE_TENTATIVI,
                 ttl_s: float = TTL_PERMESSO_S, clock=time.monotonic):
        self.sandbox = sandbox
        self.cartella_base = cartella_base
        self.approvals = approvals
        self.input_dir = input_dir
        self.log_path = log_path
        self.limite = limite
        self.ttl_s = ttl_s
        self.clock = clock
        self.permessi: dict[str, dict] = {}  # id sessione -> {"rimasti", "scade"}

    # --- permesso -----------------------------------------------------------

    @staticmethod
    def _sessione(ctx) -> str:
        try:
            return ctx.session.id
        except AttributeError:
            return "default"

    def _permesso_valido(self, sid: str) -> dict | None:
        p = self.permessi.get(sid)
        if p and p["rimasti"] > 0 and self.clock() < p["scade"]:
            return p
        self.permessi.pop(sid, None)
        return None

    # --- esecuzione ---------------------------------------------------------

    async def _esegui(self, codice: str, descrizione: str, sid: str) -> dict:
        run = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
        cartella = self.cartella_base / run
        res = await asyncio.to_thread(self.sandbox.esegui, cartella, codice,
                                      input_dir=self.input_dir)
        res["cartella"] = run
        self._registra(run, sid, descrizione, codice, res)
        return res

    async def _approvata(self, codice: str, descrizione: str = "", sid: str = "default") -> dict:
        """Chiamata dalla coda quando l'utente approva: concede il permesso ed esegue."""
        self.permessi[sid] = {"rimasti": self.limite - 1, "scade": self.clock() + self.ttl_s}
        res = await self._esegui(codice, descrizione, sid)
        res["permesso"] = f"permesso attivo: {self.limite - 1} tentativi rimasti, per 30 minuti"
        return res

    async def esegui_codice(self, codice: str, descrizione: str = "", tool_context=None) -> dict:
        """Esegue uno script Python in un container isolato senza rete, con limiti di tempo
        e memoria. Quando l'utente chiede di eseguire codice, chiama questo tool direttamente:
        non chiedere conferma nel testo, il sistema gestisce l'approvazione. Se il risultato
        dice in_attesa_di_approvazione, riferisci all'utente il messaggio e non inventare id.
        I file elencati da elenca_input sono disponibili nella cartella corrente, con quei nomi.
        Salva i risultati nella cartella corrente: file_prodotti li elenca.
        codice: il sorgente Python completo. descrizione: a cosa serve, in una frase."""
        sid = self._sessione(tool_context)
        p = self._permesso_valido(sid)
        if p:
            p["rimasti"] -= 1
            res = await self._esegui(codice, descrizione, sid)
            res["permesso"] = f"tentativi rimasti: {p['rimasti']}"
            return res
        pid = self.approvals.add("esegui_codice", self._approvata,
                                 {"codice": codice, "descrizione": descrizione, "sid": sid})
        return {"stato": "in_attesa_di_approvazione", "id": pid,
                "messaggio": f"Serve l'approvazione dell'utente: /approva {pid}. "
                             f"Dopo l'approvazione sono consentiti fino a {self.limite} tentativi "
                             f"in 30 minuti.",
                "anteprima": anteprima(codice)}

    def elenca_input(self) -> dict:
        """Nomi dei file disponibili per lo script, nella cartella di ingresso."""
        self.input_dir.mkdir(parents=True, exist_ok=True)
        nomi = sorted(f.name for f in self.input_dir.iterdir() if f.is_file())
        return {"file": nomi}

    def revoca(self) -> str:
        """Annulla i permessi di tutte le sessioni."""
        era_attivo = bool(self.permessi)
        self.permessi.clear()
        return "permessi di esecuzione revocati" if era_attivo else "nessun permesso attivo"

    # --- registro -----------------------------------------------------------

    def _registra(self, run: str, sid: str, descrizione: str, codice: str, res: dict) -> None:
        riga = {
            "t": datetime.now().isoformat(timespec="seconds"),
            "esecuzione": run,
            "sessione": sid,
            "descrizione": descrizione,
            "esito": res.get("esito"),
            "exit_code": res.get("exit_code"),
            "durata_s": res.get("durata_s"),
            "file_prodotti": res.get("file_prodotti", []),
            "codice": codice,
        }
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(riga, ensure_ascii=False) + "\n")


def make_esecuzione(sandbox: Sandbox, cartella_base: pathlib.Path, approvals: ApprovalQueue,
                    input_dir: pathlib.Path, log_path: pathlib.Path,
                    limite: int = LIMITE_TENTATIVI, ttl_s: float = TTL_PERMESSO_S,
                    clock=time.monotonic) -> Esecuzioni:
    """Crea il gestore. I suoi metodi esegui_codice ed elenca_input sono i tool dell'agente."""
    return Esecuzioni(sandbox, cartella_base, approvals, input_dir, log_path,
                      limite, ttl_s, clock)
