"""Canale Telegram: il proprietario scrive al bot, l'agente risponde.

Telegram invia gli aggiornamenti a POST /telegram/webhook (montato su main_api).
Ogni richiesta deve avere l'header X-Telegram-Bot-Api-Secret-Token uguale a
TELEGRAM_WEBHOOK_SECRET, altrimenti 403. Il webhook risponde 200 subito e l'elaborazione
va in background: Telegram ritenta gli aggiornamenti che non ricevono 200 in tempo.

Variabili d'ambiente:
  TELEGRAM_BOT_TOKEN      token del bot (mai nei file)
  TELEGRAM_CHAT_ID        unico chat autorizzato: il proprietario
  TELEGRAM_WEBHOOK_URL    URL pubblico HTTPS, es. https://<host>/telegram/webhook
  TELEGRAM_WEBHOOK_SECRET segreto del webhook, solo A-Z a-z 0-9 _ - (1-256 caratteri)
"""
from __future__ import annotations

import asyncio
import hmac
import os
import re
from collections import OrderedDict
from typing import Any, Protocol

import httpx
from fastapi import APIRouter, Request, Response

API = "https://api.telegram.org"
PERCORSO = "/telegram/webhook"
HEADER_SEGRETO = "X-Telegram-Bot-Api-Secret-Token"
LIMITE_TESTO = 4000          # Telegram accetta fino a 4096 caratteri per messaggio
INTERVALLO_SCRIVENDO = 4     # secondi tra due "sta scrivendo" (l'effetto dura circa 5 s)
MEMORIA_UPDATE = 1000        # quanti update_id ricordare per la deduplica
MESSAGGIO_NON_TESTO = "Per ora accetto solo messaggi di testo."
MESSAGGIO_ERRORE = "Non sono riuscito a rispondere. Dettagli nel log."
MESSAGGIO_VUOTO = "(nessuna risposta)"
_SEGRETO_VALIDO = re.compile(r"^[A-Za-z0-9_-]{1,256}$")


def dividi(testo: str, limite: int = LIMITE_TESTO) -> list[str]:
    """Spezza il testo in blocchi di al più `limite` caratteri, preferendo i ritorni a capo."""
    parti: list[str] = []
    resto = testo
    while len(resto) > limite:
        taglio = resto.rfind("\n", 0, limite)
        if taglio <= 0:
            taglio = limite
        parti.append(resto[:taglio])
        resto = resto[taglio:].lstrip("\n")
    if resto:
        parti.append(resto)
    return parti


class ClienteTelegram:
    """Chiamate alla Bot API. Il token è nell'URL: gli errori riportano solo il tipo, mai l'URL."""

    def __init__(self, token: str, http: httpx.AsyncClient | None = None):
        self._base = f"{API}/bot{token}/"
        self._http = http or httpx.AsyncClient(timeout=10)

    async def __aenter__(self) -> "ClienteTelegram":
        return self

    async def __aexit__(self, *exc) -> None:
        await self._http.aclose()

    async def _chiama(self, metodo: str, **dati: Any) -> dict:
        try:
            r = await self._http.post(self._base + metodo, json=dati)
        except httpx.HTTPError as e:
            raise RuntimeError(f"Telegram {metodo}: {type(e).__name__}") from None
        if r.status_code != 200:
            raise RuntimeError(f"Telegram {metodo}: HTTP {r.status_code}")
        return r.json()

    async def invia(self, chat_id: str, testo: str) -> None:
        await self._chiama("sendMessage", chat_id=chat_id, text=testo)

    async def scrivendo(self, chat_id: str) -> None:
        await self._chiama("sendChatAction", chat_id=chat_id, action="typing")

    async def imposta_webhook(self, url: str, segreto: str) -> None:
        await self._chiama("setWebhook", url=url, secret_token=segreto,
                           allowed_updates=["message"])


class Agente(Protocol):
    async def ask(self, session_id: str, text: str) -> str: ...
    async def comando(self, testo: str) -> str | None: ...


class CanaleTelegram:
    def __init__(self, hub: Agente, cliente: ClienteTelegram, chat_proprietario: str,
                 segreto: str, trace: Any = None):
        self._hub = hub
        self._cliente = cliente
        self._proprietario = str(chat_proprietario)
        self._segreto = segreto
        self._trace = trace
        self._lock: dict[str, asyncio.Lock] = {}
        self._visti: OrderedDict[int, None] = OrderedDict()
        self._attivi: set[asyncio.Task] = set()

    def segreto_valido(self, ricevuto: str | None) -> bool:
        return ricevuto is not None and hmac.compare_digest(ricevuto.encode(), self._segreto.encode())

    def _gia_visto(self, update_id: int) -> bool:
        if update_id in self._visti:
            return True
        self._visti[update_id] = None
        if len(self._visti) > MEMORIA_UPDATE:
            self._visti.popitem(last=False)
        return False

    def accetta(self, update: dict) -> None:
        """Riceve un aggiornamento già autenticato: filtra e avvia l'elaborazione in background."""
        uid = update.get("update_id")
        if isinstance(uid, int) and self._gia_visto(uid):
            return
        msg = update.get("message")
        if not isinstance(msg, dict):
            return  # aggiornamenti senza messaggio (modifiche, callback): non gestiti
        chat_id = str((msg.get("chat") or {}).get("id", ""))
        if chat_id != self._proprietario:
            self._log("telegram_ignorato", motivo="chat non autorizzata")
            return
        task = asyncio.create_task(self._elabora(chat_id, msg))
        self._attivi.add(task)
        task.add_done_callback(self._attivi.discard)

    async def _elabora(self, chat_id: str, msg: dict) -> None:
        lock = self._lock.setdefault(chat_id, asyncio.Lock())
        async with lock:  # un turno alla volta per chat
            testo = msg.get("text")
            if not isinstance(testo, str) or not testo.strip():
                await self._invia(chat_id, MESSAGGIO_NON_TESTO)
                return
            scrive = asyncio.create_task(self._mantieni_scrivendo(chat_id))
            try:
                risposta = await self._risposta(chat_id, testo)
            except Exception as e:
                self._log_eccezione("telegram", e)
                risposta = MESSAGGIO_ERRORE
            finally:
                scrive.cancel()
            await self._invia(chat_id, risposta.strip() or MESSAGGIO_VUOTO)

    async def _risposta(self, chat_id: str, testo: str) -> str:
        if testo.lstrip().startswith("/"):
            risposta = await self._hub.comando(testo)
            if risposta is not None:
                return risposta
        return await self._hub.ask(f"telegram:{chat_id}", testo)

    async def _mantieni_scrivendo(self, chat_id: str) -> None:
        while True:
            try:
                await self._cliente.scrivendo(chat_id)
            except Exception:
                pass  # l'indicatore è solo cosmetico
            await asyncio.sleep(INTERVALLO_SCRIVENDO)

    async def _invia(self, chat_id: str, testo: str) -> None:
        for parte in dividi(testo):
            try:
                await self._cliente.invia(chat_id, parte)
            except Exception as e:
                self._log_eccezione("telegram invio", e)
                return

    async def registra_webhook(self, url: str) -> None:
        await self._cliente.imposta_webhook(url, self._segreto)

    def _log(self, kind: str, **dati: Any) -> None:
        if self._trace:
            self._trace.log(kind, **dati)

    def _log_eccezione(self, dove: str, e: BaseException) -> None:
        if self._trace:
            self._trace.exception(dove, e)
        else:
            print(f"[{dove}] {type(e).__name__}")


def crea_router(canale: CanaleTelegram) -> APIRouter:
    router = APIRouter()

    @router.post(PERCORSO)
    async def webhook(request: Request) -> Response:
        if not canale.segreto_valido(request.headers.get(HEADER_SEGRETO)):
            return Response(status_code=403)
        try:
            update = await request.json()
        except ValueError:
            return Response(status_code=400)
        if isinstance(update, dict):
            canale.accetta(update)
        return Response(status_code=200)

    return router


def da_ambiente(hub: Agente, trace: Any = None) -> CanaleTelegram | None:
    """Crea il canale se le variabili ci sono; None se Telegram non è configurato."""
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat = os.getenv("TELEGRAM_CHAT_ID")
    segreto = os.getenv("TELEGRAM_WEBHOOK_SECRET")
    if not (token and chat and segreto):
        return None
    if not _SEGRETO_VALIDO.match(segreto):
        raise ValueError("TELEGRAM_WEBHOOK_SECRET: solo A-Z a-z 0-9 _ - , 1-256 caratteri")
    return CanaleTelegram(hub, ClienteTelegram(token), chat, segreto, trace)


async def registra_da_ambiente(canale: CanaleTelegram) -> None:
    """All'avvio: registra il webhook. Un errore non blocca Jarvis: viene segnalato."""
    url = os.getenv("TELEGRAM_WEBHOOK_URL", "").strip()
    if not url.startswith("https://"):
        print("[telegram] TELEGRAM_WEBHOOK_URL mancante o non HTTPS: webhook non registrato")
        return
    try:
        await canale.registra_webhook(url)
        print("[telegram] webhook registrato")
    except Exception as e:
        print(f"[telegram] registrazione webhook fallita: {e}")
