"""Test del canale Telegram con un Hub finto e un client finto: nessuna rete, nessun token.

Esecuzione: python tests/test_telegram.py
"""
import asyncio
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from hub import telegram as tg  # noqa: E402

PROPRIETARIO = "111"
SEGRETO = "segreto_di_prova-1"
TOKEN = "123456:TOKEN-FINTO"


class HubFinto:
    def __init__(self, risposta="ok", errore=False):
        self.domande = []   # (session_id, testo)
        self.comandi = []
        self.risposta = risposta
        self.errore = errore

    async def ask(self, session_id, text):
        self.domande.append((session_id, text))
        if self.errore:
            raise RuntimeError("guasto di prova")
        return self.risposta

    async def comando(self, testo):
        self.comandi.append(testo)
        return "comando eseguito" if testo.startswith("/pendenti") else None


class ClienteFinto:
    def __init__(self):
        self.inviati = []      # (chat_id, testo)
        self.scrittura = 0
        self.webhook = None

    async def invia(self, chat_id, testo):
        self.inviati.append((chat_id, testo))

    async def scrivendo(self, chat_id):
        self.scrittura += 1

    async def imposta_webhook(self, url, segreto):
        self.webhook = (url, segreto)


def _canale(hub=None, cliente=None):
    return tg.CanaleTelegram(hub or HubFinto(), cliente or ClienteFinto(), PROPRIETARIO, SEGRETO)


def _esegui(canale, *aggiornamenti):
    """Riceve gli aggiornamenti dentro un event loop e attende l'elaborazione in background."""
    async def run():
        for u in aggiornamenti:
            canale.accetta(u)
        while canale._attivi:
            await asyncio.gather(*list(canale._attivi))
    asyncio.run(run())


def _update(uid, testo=None, chat=PROPRIETARIO, messaggio=True):
    msg = {"chat": {"id": int(chat)}, "from": {"id": int(chat)}}
    if testo is not None:
        msg["text"] = testo
    if not messaggio:
        return {"update_id": uid, "edited_message": msg}
    return {"update_id": uid, "message": msg}


def _app(canale):
    app = FastAPI()
    app.include_router(tg.crea_router(canale))
    return TestClient(app)


def test_dividi():
    assert tg.dividi("breve") == ["breve"]
    assert tg.dividi("x" * 4000) == ["x" * 4000]
    testo = ("riga\n" * 1000).strip()
    parti = tg.dividi(testo, limite=100)
    assert all(len(p) <= 100 for p in parti)
    assert "".join(p.replace("\n", "") for p in parti) == testo.replace("\n", "")
    print("  dividi: blocchi entro il limite, ritorni a capo preferiti: OK")


def test_webhook_verifica_segreto():
    canale = _canale()
    client = _app(canale)
    corpo = _update(1, "ciao")
    assert client.post(tg.PERCORSO, json=corpo).status_code == 403
    assert client.post(tg.PERCORSO, json=corpo,
                       headers={tg.HEADER_SEGRETO: "sbagliato"}).status_code == 403
    assert client.post(tg.PERCORSO, content=b"{non json",
                       headers={tg.HEADER_SEGRETO: SEGRETO}).status_code == 400
    ok = client.post(tg.PERCORSO, json=corpo, headers={tg.HEADER_SEGRETO: SEGRETO})
    assert ok.status_code == 200
    print("  webhook: senza o con segreto errato 403, JSON non valido 400, segreto giusto 200: OK")


def test_proprietario_riceve_risposta():
    hub, cliente = HubFinto(risposta="Buongiorno"), ClienteFinto()
    canale = _canale(hub, cliente)
    _esegui(canale, _update(10, "che ore sono"))
    assert hub.domande == [(f"telegram:{PROPRIETARIO}", "che ore sono")]
    assert cliente.inviati == [(PROPRIETARIO, "Buongiorno")]
    print("  proprietario: sessione telegram:<chat>, risposta nella stessa chat: OK")


def test_altra_chat_ignorata():
    hub, cliente = HubFinto(), ClienteFinto()
    canale = _canale(hub, cliente)
    _esegui(canale, _update(11, "ciao", chat="999"))
    assert hub.domande == [] and cliente.inviati == []
    print("  chat non autorizzata: nessuna elaborazione, nessuna risposta: OK")


def test_deduplica_update():
    hub = HubFinto()
    canale = _canale(hub)
    _esegui(canale, _update(12, "una volta"), _update(12, "una volta"))
    assert len(hub.domande) == 1
    print("  deduplica per update_id: elaborato una sola volta: OK")


def test_comando_passa_dall_hub():
    hub, cliente = HubFinto(), ClienteFinto()
    canale = _canale(hub, cliente)
    _esegui(canale, _update(13, "/pendenti"))
    assert hub.comandi == ["/pendenti"] and hub.domande == []
    assert cliente.inviati == [(PROPRIETARIO, "comando eseguito")]
    print("  comando /pendenti: gestito dall'hub, senza chiamare il modello: OK")


def test_messaggio_non_testo_e_aggiornamento_senza_messaggio():
    hub, cliente = HubFinto(), ClienteFinto()
    canale = _canale(hub, cliente)
    # nessun testo, per esempio una foto; poi un aggiornamento che non è un messaggio
    _esegui(canale, _update(14), _update(15, messaggio=False))
    assert hub.domande == []
    assert cliente.inviati == [(PROPRIETARIO, tg.MESSAGGIO_NON_TESTO)]
    print("  foto senza testo: risposta cortese; aggiornamento non messaggio: ignorato: OK")


def test_errore_dell_agente_non_si_propaga():
    cliente = ClienteFinto()
    canale = _canale(HubFinto(errore=True), cliente)
    _esegui(canale, _update(16, "prova"))
    assert cliente.inviati == [(PROPRIETARIO, tg.MESSAGGIO_ERRORE)]
    print("  errore dell'agente: messaggio generico all'utente: OK")


def test_risposta_lunga_in_piu_messaggi():
    cliente = ClienteFinto()
    canale = _canale(HubFinto(risposta="a" * 9000), cliente)
    _esegui(canale, _update(17, "lungo"))
    assert len(cliente.inviati) == 3
    assert all(len(t) <= tg.LIMITE_TESTO for _, t in cliente.inviati)
    print("  risposta da 9000 caratteri: tre messaggi entro il limite: OK")


def test_cliente_non_espone_il_token():
    def risposta(request):
        return httpx.Response(500)

    async def run():
        http = httpx.AsyncClient(transport=httpx.MockTransport(risposta))
        cliente = tg.ClienteTelegram(TOKEN, http=http)
        try:
            await cliente.invia(PROPRIETARIO, "ciao")
        except RuntimeError as e:
            return str(e)
        finally:
            await http.aclose()
        raise AssertionError("doveva fallire")

    messaggio = asyncio.run(run())
    assert TOKEN not in messaggio and "HTTP 500" in messaggio
    print("  errore del client: stato HTTP senza token nel messaggio: OK")


def test_configurazione_da_ambiente():
    import os
    salvate = {k: os.environ.pop(k, None) for k in
               ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_WEBHOOK_SECRET")}
    try:
        assert tg.da_ambiente(HubFinto()) is None
        os.environ.update(TELEGRAM_BOT_TOKEN=TOKEN, TELEGRAM_CHAT_ID=PROPRIETARIO,
                          TELEGRAM_WEBHOOK_SECRET="non valido con spazi")
        try:
            tg.da_ambiente(HubFinto())
            raise AssertionError("segreto non valido doveva essere rifiutato")
        except ValueError:
            pass
        os.environ["TELEGRAM_WEBHOOK_SECRET"] = SEGRETO
        assert tg.da_ambiente(HubFinto()) is not None
    finally:
        for k in salvate:
            os.environ.pop(k, None)
        for k, v in salvate.items():
            if v is not None:
                os.environ[k] = v
    print("  configurazione: assente = disattivo, segreto non valido = errore esplicito: OK")


if __name__ == "__main__":
    for nome, funzione in list(globals().items()):
        if nome.startswith("test_") and callable(funzione):
            funzione()
    print("Test Telegram passati.")
