"""Test della conferma email lato Jarvis (hub/invio_email.py), con gateway finto.

Esecuzione: python tests/test_invio_email.py
"""
import asyncio
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from hub.invio_email import InvioEmail  # noqa: E402


def _gateway_finto(richieste=None, stato_approva=200, risposta_approva=None):
    chiamate = []
    richieste = richieste if richieste is not None else [{
        "id": "abc123", "profilo": "outlook-personale", "a": ["amico@example.com"], "cc": [],
        "oggetto": "Ciao", "corpo": "Ci vediamo domani", "prefisso_conferma": "1234abcd",
        "scade_tra_secondi": 540,
    }]

    def gestore(req: httpx.Request) -> httpx.Response:
        chiamate.append((req.method, req.url.path, req.headers.get("x-conferma-secret"),
                         req.content.decode() if req.content else ""))
        if req.method == "GET" and req.url.path == "/v1/invii/pendenti":
            return httpx.Response(200, json={"richieste": richieste})
        if req.method == "POST" and req.url.path.endswith("/approva"):
            return httpx.Response(stato_approva, json=risposta_approva or {"stato": "inviata"})
        if req.method == "POST" and req.url.path.endswith("/rifiuta"):
            return httpx.Response(200, json={"stato": "rifiutata"})
        return httpx.Response(404)

    return httpx.AsyncClient(transport=httpx.MockTransport(gestore)), chiamate


def test_pendenti_mostra_anteprima_e_comando():
    http, _ = _gateway_finto()
    inv = InvioEmail(base_url="http://gw", segreto="s3greto", http=http)
    testo = asyncio.run(inv.pendenti())
    assert "Ci vediamo domani" in testo and "amico@example.com" in testo
    assert "/invio-accetta abc123 1234abcd" in testo


def test_pendenti_vuoti():
    http, _ = _gateway_finto(richieste=[])
    inv = InvioEmail(base_url="http://gw", segreto="s3greto", http=http)
    assert asyncio.run(inv.pendenti()) == "nessun invio in attesa"


def test_accetta_invia_prefisso_con_segreto_di_conferma():
    http, chiamate = _gateway_finto()
    inv = InvioEmail(base_url="http://gw", segreto="s3greto", http=http)
    testo = asyncio.run(inv.accetta("abc123", "1234abcd"))
    assert "inviato" in testo
    approva = [c for c in chiamate if c[1].endswith("/approva")][0]
    assert approva[2] == "s3greto", "deve usare il segreto di conferma"
    assert "1234abcd" in approva[3]


def test_accetta_riporta_errore_del_gateway():
    http, _ = _gateway_finto(stato_approva=409, risposta_approva={"errore": "richiesta scaduta"})
    inv = InvioEmail(base_url="http://gw", segreto="s3greto", http=http)
    testo = asyncio.run(inv.accetta("abc123", "1234abcd"))
    assert "non eseguito" in testo and "scaduta" in testo


def test_senza_segreto_non_chiama_il_gateway():
    http, chiamate = _gateway_finto()
    inv = InvioEmail(base_url="http://gw", segreto="", http=http)
    testo = asyncio.run(inv.accetta("abc123", "1234abcd"))
    assert "EMAIL_CONFERMA_SECRET" in testo
    assert not chiamate


def test_gateway_non_raggiungibile():
    def guasto(req):
        raise httpx.ConnectError("nessuna connessione")
    http = httpx.AsyncClient(transport=httpx.MockTransport(guasto))
    inv = InvioEmail(base_url="http://gw", segreto="s3greto", http=http)
    assert "non raggiungibile" in asyncio.run(inv.pendenti())


if __name__ == "__main__":
    prove = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for p in prove:
        p()
        print(f"ok  {p.__name__}")
    print(f"PASS: {len(prove)} prove")
