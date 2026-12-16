"""Esecuzione di codice su richiesta, con permesso di sessione.

Regole:
- senza permesso, ogni chiamata del modello va in coda (ApprovalQueue) e non gira nulla;
- l'utente approva la richiesta con /approva <id> nel terminale: il codice gira e, da quel
  momento, la sessione ha un permesso per al massimo LIMITE esecuzioni in tutto;
- finiti i tentativi, o con /revoca, la chiamata successiva torna in coda;
- ogni esecuzione usa una cartella di lavoro nuova, dentro cartella_base (vedi hub/sandbox.py).

Il permesso è per processo: con più conversazioni contemporanee va legato alla sessione
ADK prima di esporre il tool all'app Flutter (vedi docs/esecuzione-codice.md).
"""
import asyncio
import pathlib
import uuid

from .dynamic import ApprovalQueue
from .sandbox import Sandbox

LIMITE_TENTATIVI = 5  # esecuzioni consentite per ogni approvazione


class Esecuzioni:
    def __init__(self, sandbox: Sandbox, cartella_base: pathlib.Path,
                 approvals: ApprovalQueue, limite: int = LIMITE_TENTATIVI):
        self.sandbox = sandbox
        self.cartella_base = cartella_base
        self.approvals = approvals
        self.limite = limite
        self.tentativi_rimasti = 0  # 0 = nessun permesso attivo

    async def _esegui(self, codice: str) -> dict:
        cartella = self.cartella_base / uuid.uuid4().hex[:8]
        # Il container è bloccante: va in un thread per non fermare la chat.
        return await asyncio.to_thread(self.sandbox.esegui, cartella, codice)

    async def _approvata(self, codice: str, descrizione: str = "") -> dict:
        """Chiamata dalla coda quando l'utente approva: concede il permesso e subito esegue."""
        self.tentativi_rimasti = self.limite - 1
        res = await self._esegui(codice)
        res["permesso"] = f"permesso attivo: {self.tentativi_rimasti} tentativi rimasti"
        return res

    async def esegui_codice(self, codice: str, descrizione: str = "") -> dict:
        """Esegue uno script Python in un container isolato senza rete, con limiti di tempo
        e memoria. Serve l'approvazione dell'utente la prima volta nella sessione.
        codice: il sorgente Python completo. descrizione: a cosa serve, in una frase."""
        if self.tentativi_rimasti > 0:
            self.tentativi_rimasti -= 1
            res = await self._esegui(codice)
            res["permesso"] = f"tentativi rimasti: {self.tentativi_rimasti}"
            return res
        pid = self.approvals.add("esegui_codice", self._approvata,
                                 {"codice": codice, "descrizione": descrizione})
        return {"stato": "in_attesa_di_approvazione", "id": pid,
                "messaggio": f"Serve l'approvazione dell'utente: /approva {pid}. "
                             f"Dopo l'approvazione sono consentiti fino a {self.limite} tentativi."}

    def revoca(self) -> str:
        """Annulla il permesso: le esecuzioni successive tornano in coda."""
        era_attivo = self.tentativi_rimasti > 0
        self.tentativi_rimasti = 0
        return "permesso di esecuzione revocato" if era_attivo else "nessun permesso attivo"


def make_esecuzione(sandbox: Sandbox, cartella_base: pathlib.Path,
                    approvals: ApprovalQueue, limite: int = LIMITE_TENTATIVI) -> Esecuzioni:
    """Crea il gestore; il suo metodo esegui_codice è il tool da registrare nell'harness."""
    return Esecuzioni(sandbox, cartella_base, approvals, limite)
