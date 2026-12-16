"""Comandi di approvazione intercettati prima del modello (funziona in chat e in app).

Non chiama il modello: il comando risponde dal callback prima della richiesta a Ollama.
Esecuzione: python tests/test_comandi.py
"""
import asyncio
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub.config import load_settings  # noqa: E402
from hub.runtime import Hub  # noqa: E402


def _hub():
    return Hub(load_settings())


def _ask(h, testo):
    return asyncio.run(h.ask("test-comandi", testo))


def test_pendenti_vuoto():
    assert _ask(_hub(), "/pendenti") == "nessuna azione in attesa"


def test_approva_esegue_la_richiesta_in_coda():
    h = _hub()
    chiamate = []

    async def fake(codice):
        chiamate.append(codice)
        return {"esito": "ok"}

    pid = h.approvals.add("esegui_codice", fake, {"codice": "print(1)"})
    risposta = _ask(h, f"/approva {pid}")
    assert chiamate == ["print(1)"], "il codice gira una volta sola, dopo l'approvazione"
    assert "ok" in risposta, risposta
    assert h.approvals.pending == {}


def test_annulla_non_esegue():
    h = _hub()
    chiamate = []

    async def fake(codice):
        chiamate.append(codice)

    pid = h.approvals.add("esegui_codice", fake, {"codice": "x"})
    assert "annullata" in _ask(h, f"/annulla {pid}")
    assert "nessuna richiesta" in _ask(h, f"/approva {pid}")
    assert chiamate == []


def test_revoca_e_uso():
    h = _hub()
    assert _ask(h, "/revoca") == "nessun permesso attivo"
    assert _ask(h, "/approva") == "uso: /approva <id>"


def test_testo_normale_arriva_al_modello():
    # Un messaggio che non è un comando non deve essere risolto dal callback.
    h = _hub()
    assert asyncio.run(h._comando_callback(None, _richiesta("ciao"))) is None


def _richiesta(testo):
    from google.genai import types

    class R:
        contents = [types.Content(role="user", parts=[types.Part(text=testo)])]

    return R()


if __name__ == "__main__":
    prove = [v for k, v in list(globals().items()) if k.startswith("test_")]
    for p in prove:
        p()
        print(f"ok  {p.__name__}")
    print(f"PASS: {len(prove)} prove")
