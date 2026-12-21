"""Conferma degli invii email: Jarvis parla con le rotte di conferma del gateway email.

I comandi `/invio-pendenti`, `/invio-accetta <id> <prefisso>`, `/invio-rifiuta <id>` sono
eseguiti da Hub.comando, prima del modello, come gli altri comandi di approvazione.
L'anteprima arriva dal gateway (il contenuto salvato lì), non dalla risposta del modello.

Variabili: EMAIL_GATEWAY_URL (default http://127.0.0.1:8080) e EMAIL_CONFERMA_SECRET,
che deve coincidere con GATEWAY_CONFERMA_SECRET del gateway. Il segreto non è il Bearer MCP.
"""
import os

import httpx


class InvioEmail:
    def __init__(self, base_url: str | None = None, segreto: str | None = None,
                 http: httpx.AsyncClient | None = None):
        self.base = (base_url or os.environ.get("EMAIL_GATEWAY_URL", "http://127.0.0.1:8080")).rstrip("/")
        self.segreto = segreto if segreto is not None else os.environ.get("EMAIL_CONFERMA_SECRET", "")
        self._http = http

    async def _chiama(self, metodo: str, percorso: str, corpo: dict | None = None) -> dict:
        if not self.segreto:
            return {"errore": "conferma email non configurata (EMAIL_CONFERMA_SECRET)"}
        client = self._http or httpx.AsyncClient(timeout=15)
        try:
            r = await client.request(metodo, f"{self.base}{percorso}", json=corpo,
                                     headers={"X-Conferma-Secret": self.segreto})
            dati = r.json() if r.content else {}
        except (httpx.HTTPError, ValueError):
            return {"errore": "gateway email non raggiungibile o risposta non valida"}
        finally:
            if self._http is None:
                await client.aclose()
        if r.status_code >= 400 and "errore" not in dati:
            dati["errore"] = f"gateway email: HTTP {r.status_code}"
        return dati

    async def pendenti(self) -> str:
        dati = await self._chiama("GET", "/v1/invii/pendenti")
        if "errore" in dati:
            return dati["errore"]
        richieste = dati.get("richieste", [])
        if not richieste:
            return "nessun invio in attesa"
        blocchi = []
        for r in richieste:
            blocchi.append(
                f"- id {r['id']} (profilo {r['profilo']}, scade tra {r['scade_tra_secondi']} s)\n"
                f"  a: {', '.join(r['a'])}\n"
                + (f"  cc: {', '.join(r['cc'])}\n" if r["cc"] else "")
                + f"  oggetto: {r['oggetto']}\n"
                f"  corpo:\n{r['corpo']}\n"
                f"  per inviare: /invio-accetta {r['id']} {r['prefisso_conferma']}"
            )
        return "\n\n".join(blocchi)

    async def accetta(self, rid: str, prefisso: str) -> str:
        dati = await self._chiama("POST", f"/v1/invii/{rid}/approva", {"prefisso": prefisso})
        if "errore" in dati:
            return f"invio {rid} non eseguito: {dati['errore']}"
        return f"invio {rid} inviato"

    async def rifiuta(self, rid: str) -> str:
        dati = await self._chiama("POST", f"/v1/invii/{rid}/rifiuta")
        if "errore" in dati:
            return f"rifiuto {rid} non eseguito: {dati['errore']}"
        return f"invio {rid} rifiutato, nessun messaggio inviato"
