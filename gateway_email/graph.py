"""Adattatore Microsoft Graph in sola lettura, con OAuth delegato (device code).

Endpoint usati (documentati da Microsoft, non verificati contro un account reale
in questo passo):
- login: https://login.microsoftonline.com/{tenant}/oauth2/v2.0/devicecode e /token
- posta: https://graph.microsoft.com/v1.0/me/...

Il refresh token ruotato da Microsoft viene riscritto nel file di stato del profilo.
I token non vengono mai scritti in log o risposte.
"""
import asyncio
import json
import os
import pathlib
import re
import time
import urllib.parse

import httpx

LOGIN = "https://login.microsoftonline.com"
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPE = "Mail.Read offline_access"             # modalità read
SCOPE_INVIO = "Mail.ReadWrite Mail.Send offline_access"  # modalità send: bozze e invio confermato
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"
ID_MESSAGGIO_RE = re.compile(r"^[A-Za-z0-9_\-=]{1,300}$")


class ErroreAuth(Exception):
    """Errore di autenticazione o di login. Il messaggio non contiene token."""


class ArchivioToken:
    """Un file JSON per profilo, con scrittura atomica."""

    def __init__(self, cartella: pathlib.Path):
        self.cartella = pathlib.Path(cartella)

    def _file(self, profilo: str) -> pathlib.Path:
        return self.cartella / f"{profilo}.json"

    def leggi(self, profilo: str) -> dict | None:
        f = self._file(profilo)
        if not f.exists():
            return None
        return json.loads(f.read_text(encoding="utf-8"))

    def salva(self, profilo: str, dati: dict) -> None:
        self.cartella.mkdir(parents=True, exist_ok=True)
        f = self._file(profilo)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(dati), encoding="utf-8")
        os.replace(tmp, f)


async def device_code_avvia(http: httpx.AsyncClient, tenant: str, client_id: str,
                            scope: str = SCOPE) -> dict:
    """Primo passo: restituisce user_code e verification_uri da mostrare all'utente."""
    r = await http.post(
        f"{LOGIN}/{tenant}/oauth2/v2.0/devicecode",
        data={"client_id": client_id, "scope": scope},
    )
    if r.status_code != 200:
        raise ErroreAuth(f"device code non avviato (HTTP {r.status_code})")
    return r.json()


async def device_code_attendi(
    http: httpx.AsyncClient,
    tenant: str,
    client_id: str,
    avvio: dict,
    pausa=asyncio.sleep,
) -> dict:
    """Secondo passo: interroga il token endpoint finché l'utente non conferma."""
    intervallo = int(avvio.get("interval", 5))
    scadenza = time.monotonic() + int(avvio.get("expires_in", 900))
    while time.monotonic() < scadenza:
        await pausa(intervallo)
        r = await http.post(
            f"{LOGIN}/{tenant}/oauth2/v2.0/token",
            data={
                "grant_type": DEVICE_GRANT,
                "client_id": client_id,
                "device_code": avvio["device_code"],
            },
        )
        dati = r.json()
        if r.status_code == 200:
            return dati
        errore = dati.get("error", "")
        if errore == "authorization_pending":
            continue
        if errore == "slow_down":
            intervallo += 5
            continue
        raise ErroreAuth(f"login non completato: {errore or r.status_code}")
    raise ErroreAuth("codice di accesso scaduto")


class GraphMail:
    """Lettura posta di un profilo. Le chiamate HTTP passano da `http`, iniettato nei test."""

    def __init__(self, http: httpx.AsyncClient, profilo: str, tenant: str,
                 client_id: str, archivio: ArchivioToken, scope: str = SCOPE):
        self.http = http
        self.profilo = profilo
        self.tenant = tenant
        self.client_id = client_id
        self.archivio = archivio
        self.scope = scope
        self._access = None
        self._scade = 0.0

    async def _token_accesso(self) -> str:
        if self._access and time.monotonic() < self._scade - 60:
            return self._access
        stato = self.archivio.leggi(self.profilo)
        if not stato or not stato.get("refresh_token"):
            raise ErroreAuth(f"profilo {self.profilo}: login non eseguito")
        r = await self.http.post(
            f"{LOGIN}/{self.tenant}/oauth2/v2.0/token",
            data={
                "grant_type": "refresh_token",
                "client_id": self.client_id,
                "refresh_token": stato["refresh_token"],
                "scope": self.scope,
            },
        )
        if r.status_code != 200:
            raise ErroreAuth(f"profilo {self.profilo}: rinnovo fallito (HTTP {r.status_code})")
        dati = r.json()
        # Microsoft può ruotare il refresh token: va riscritto, altrimenti il prossimo rinnovo fallisce.
        nuovo = dati.get("refresh_token", stato["refresh_token"])
        self.archivio.salva(self.profilo, {"refresh_token": nuovo})
        self._access = dati["access_token"]
        self._scade = time.monotonic() + int(dati.get("expires_in", 3600))
        return self._access

    async def _get(self, percorso: str, params: dict | None = None, extra=None) -> dict:
        headers = {"Authorization": f"Bearer {await self._token_accesso()}"}
        if extra:
            headers.update(extra)
        r = await self.http.get(f"{GRAPH}{percorso}", params=params, headers=headers)
        if r.status_code != 200:
            raise ErroreAuth(f"Graph HTTP {r.status_code}")
        return r.json()

    async def crea_bozza(self, a: list[str], cc: list[str], oggetto: str, corpo: str) -> str:
        """Crea una bozza nella cartella Bozze. Non invia nulla. Restituisce l'id Graph."""
        if self.scope != SCOPE_INVIO:
            raise ErroreAuth(f"profilo {self.profilo}: modalità sola lettura")
        headers = {"Authorization": f"Bearer {await self._token_accesso()}"}
        corpo_json = {
            "subject": oggetto,
            "body": {"contentType": "Text", "content": corpo},
            "toRecipients": [{"emailAddress": {"address": x}} for x in a],
            "ccRecipients": [{"emailAddress": {"address": x}} for x in cc],
        }
        r = await self.http.post(f"{GRAPH}/me/messages", json=corpo_json, headers=headers)
        if r.status_code not in (200, 201):
            raise ErroreAuth(f"Graph HTTP {r.status_code} creando la bozza")
        return r.json()["id"]

    async def invia_bozza(self, id_bozza: str) -> None:
        """Invia una bozza già creata. Chiamare solo dopo la conferma dell'utente."""
        if self.scope != SCOPE_INVIO:
            raise ErroreAuth(f"profilo {self.profilo}: modalità sola lettura")
        if not ID_MESSAGGIO_RE.match(id_bozza):
            raise ValueError("id bozza non valido")
        headers = {"Authorization": f"Bearer {await self._token_accesso()}"}
        percorso = f"{GRAPH}/me/messages/{urllib.parse.quote(id_bozza, safe='')}/send"
        r = await self.http.post(percorso, headers=headers)
        if r.status_code not in (200, 202, 204):
            raise ErroreAuth(f"Graph HTTP {r.status_code} inviando la bozza")

    async def elenca(self, limite: int = 5) -> list[dict]:
        limite = max(1, min(int(limite), 20))
        dati = await self._get(
            "/me/mailFolders/inbox/messages",
            params={
                "$top": str(limite),
                "$select": "id,subject,from,receivedDateTime,isRead",
                "$orderby": "receivedDateTime desc",
            },
        )
        return [_riassumi(m) for m in dati.get("value", [])]

    async def leggi(self, id_messaggio: str) -> dict:
        if not ID_MESSAGGIO_RE.match(id_messaggio):
            raise ValueError("id messaggio non valido")
        dati = await self._get(
            f"/me/messages/{urllib.parse.quote(id_messaggio, safe='')}",
            params={"$select": "id,subject,from,toRecipients,receivedDateTime,body"},
            extra={"Prefer": 'outlook.body-content-type="text"'},
        )
        riga = _riassumi(dati)
        riga["corpo"] = (dati.get("body") or {}).get("content", "")
        return riga


def _riassumi(m: dict) -> dict:
    mittente = ((m.get("from") or {}).get("emailAddress") or {}).get("address", "")
    return {
        "id": m.get("id", ""),
        "oggetto": m.get("subject", ""),
        "mittente": mittente,
        "ricevuto": m.get("receivedDateTime", ""),
        "letto": bool(m.get("isRead", False)),
    }
