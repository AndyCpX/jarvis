"""Bozze e invio con conferma dell'utente (fase 3 di docs/gateway-email.md).

Flusso:
1. `prepara` (tool MCP, lo chiama il modello): crea una bozza nel provider e una
   richiesta pendente con scadenza. Non invia nulla. Il modello riceve solo l'id.
2. `pendenti` (HTTP con segreto di conferma, lo chiama Jarvis su comando dell'utente):
   restituisce destinatari, oggetto e corpo come sono stati salvati dal gateway,
   più il prefisso dell'hash da digitare per confermare.
3. `approva` (HTTP con segreto di conferma): verifica scadenza, prefisso, hash del
   contenuto salvato, poi invia la bozza. Lo stato passa a "inviata" e non si torna indietro:
   una richiesta si approva una sola volta.
4. `rifiuta`: chiude la richiesta senza inviare.

Il modello non ha nessun tool che invia. Il contenuto arriva dal modello, quindi
l'anteprima per l'utente deve venire dal gateway, non dalla risposta del modello.
"""
import asyncio
import hashlib
import json
import re
import time
import uuid

from .audit import Audit, Cronometro
from .graph import ErroreAuth

SCADENZA_SECONDI = 600
MAX_DESTINATARI = 20
MAX_OGGETTO = 300
MAX_CORPO = 20000
PREFISSO_MIN = 8
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")


def hash_invio(a: list[str], cc: list[str], oggetto: str, corpo: str) -> str:
    """SHA-256 canonico di destinatari, oggetto e corpo."""
    dati = {"a": sorted(a), "cc": sorted(cc), "oggetto": oggetto, "corpo": corpo}
    testo = json.dumps(dati, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def _valida(a: list[str], cc: list[str], oggetto: str, corpo: str) -> None:
    if not a:
        raise ValueError("serve almeno un destinatario")
    if len(a) + len(cc) > MAX_DESTINATARI:
        raise ValueError(f"massimo {MAX_DESTINATARI} destinatari")
    for indirizzo in list(a) + list(cc):
        if not EMAIL_RE.match(indirizzo):
            raise ValueError("indirizzo email non valido")
    if not oggetto.strip() or len(oggetto) > MAX_OGGETTO:
        raise ValueError("oggetto mancante o troppo lungo")
    if not corpo.strip() or len(corpo) > MAX_CORPO:
        raise ValueError("corpo mancante o troppo lungo")


class Invii:
    def __init__(self, profili: dict, fabbrica_mail, audit: Audit, clock=time.time):
        self.profili = profili
        self.fabbrica = fabbrica_mail      # callable(profilo) -> GraphMail
        self.audit = audit
        self.clock = clock
        self._richieste: dict[str, dict] = {}
        self._lock = asyncio.Lock()

    def _registra(self, profilo, operazione, esito, ms=0, tipo=""):
        self.audit.scrivi(profilo, operazione, esito, ms, tipo)

    async def prepara(self, profilo: str, a: list[str], cc: list[str],
                      oggetto: str, corpo: str) -> dict:
        p = self.profili.get(profilo)
        if p is None:
            raise ValueError(f"profilo sconosciuto: {profilo}")
        if p["modalita"] != "send":
            raise ValueError(f"profilo {profilo}: invio non abilitato")
        a, cc = list(a or []), list(cc or [])
        _valida(a, cc, oggetto, corpo)
        with Cronometro() as c:
            bozza_id = await self.fabbrica(profilo).crea_bozza(a, cc, oggetto, corpo)
        rid = uuid.uuid4().hex[:12]
        self._richieste[rid] = {
            "id": rid, "profilo": profilo, "a": a, "cc": cc,
            "oggetto": oggetto, "corpo": corpo,
            "hash": hash_invio(a, cc, oggetto, corpo),
            "bozza_id": bozza_id,
            "scadenza": self.clock() + SCADENZA_SECONDI,
            "stato": "in_attesa",
        }
        self._registra(profilo, "prepara", "ok", c.ms)
        return {"id": rid, "stato": "in_attesa", "scade_tra_secondi": SCADENZA_SECONDI,
                "nota": "Bozza creata. Non è stata inviata: serve la conferma dell'utente."}

    def _scadi_se_serve(self, r: dict) -> None:
        if r["stato"] == "in_attesa" and self.clock() > r["scadenza"]:
            r["stato"] = "scaduta"

    def pendenti(self) -> list[dict]:
        out = []
        for r in self._richieste.values():
            self._scadi_se_serve(r)
            if r["stato"] == "in_attesa":
                out.append({
                    "id": r["id"], "profilo": r["profilo"], "a": r["a"], "cc": r["cc"],
                    "oggetto": r["oggetto"], "corpo": r["corpo"],
                    "prefisso_conferma": r["hash"][:PREFISSO_MIN],
                    "scade_tra_secondi": max(0, int(r["scadenza"] - self.clock())),
                })
        return out

    async def approva(self, rid: str, prefisso: str) -> dict:
        async with self._lock:
            r = self._richieste.get(rid)
            if r is None or r["stato"] != "in_attesa":
                return {"errore": "nessuna richiesta in attesa con questo id"}
            self._scadi_se_serve(r)
            if r["stato"] == "scaduta":
                self._registra(r["profilo"], "approva", "errore", 0, "scaduta")
                return {"errore": "richiesta scaduta: preparala di nuovo"}
            if len(prefisso or "") < PREFISSO_MIN or not r["hash"].startswith(prefisso.lower()):
                self._registra(r["profilo"], "approva", "errore", 0, "conferma_errata")
                return {"errore": "prefisso di conferma non corrispondente"}
            # Il contenuto salvato deve ancora dare l'hash registrato alla creazione.
            if hash_invio(r["a"], r["cc"], r["oggetto"], r["corpo"]) != r["hash"]:
                r["stato"] = "bloccata"
                self._registra(r["profilo"], "approva", "errore", 0, "hash_non_corrisponde")
                return {"errore": "contenuto alterato: richiesta bloccata"}
            r["stato"] = "in_invio"  # passa a "inviata" o "errore" sotto: non si rispedisce
        with Cronometro() as c:
            try:
                await self.fabbrica(r["profilo"]).invia_bozza(r["bozza_id"])
            except Exception as e:
                r["stato"] = "errore"
                tipo = "auth" if isinstance(e, ErroreAuth) else "altro"
                self._registra(r["profilo"], "approva", "errore", c.ms, tipo)
                return {"errore": "invio non riuscito, nessun messaggio inviato"}
        r["stato"] = "inviata"
        self._registra(r["profilo"], "approva", "ok", c.ms)
        return {"stato": "inviata"}

    async def rifiuta(self, rid: str) -> dict:
        async with self._lock:
            r = self._richieste.get(rid)
            if r is None or r["stato"] != "in_attesa":
                return {"errore": "nessuna richiesta in attesa con questo id"}
            r["stato"] = "rifiutata"
            self._registra(r["profilo"], "rifiuta", "ok")
            return {"stato": "rifiutata"}
