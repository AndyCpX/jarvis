"""Test dell'endpoint /voce con componenti di prova: nessun modello, nessuna rete, nessuna scheda.

Esecuzione: python tests/test_voce.py
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from hub.voce import build_voice_router  # noqa: E402

TOKEN = "segreto-di-prova"


class SttFinto:
    def __init__(self):
        self.ricevuti = 0

    def trascrivi(self, pcm: bytes, sample_rate: int) -> str:
        self.ricevuti = len(pcm)
        return "che tempo fa a Milano"


class TtsFinto:
    def sintetizza(self, testo: str) -> bytes:
        return b"\x01\x00" * 10000  # 20000 byte di audio di prova


class AgenteFinto:
    async def chiedi(self, testo: str, session_id: str) -> str:
        self.sessione = session_id
        return f"Risposta a: {testo}"


def client_con(stt, tts, agente, token=TOKEN) -> TestClient:
    app = FastAPI()
    app.include_router(build_voice_router(stt, tts, agente, token))
    return TestClient(app)


def frase(client: TestClient, url: str, audio: bytes) -> list:
    eventi = []
    with client.websocket_connect(url) as ws:
        ws.send_text(json.dumps({"type": "inizio", "sample_rate": 16000}))
        for i in range(0, len(audio), 1600):
            ws.send_bytes(audio[i:i + 1600])
        ws.send_text(json.dumps({"type": "fine"}))
        while True:
            msg = ws.receive()
            if msg.get("bytes"):
                eventi.append(("audio", len(msg["bytes"])))
            elif msg.get("text"):
                dati = json.loads(msg["text"])
                eventi.append(dati)
                if dati["type"] in ("fine_risposta", "errore"):
                    break
    return eventi


def test_frase_completa() -> None:
    stt, agente = SttFinto(), AgenteFinto()
    client = client_con(stt, TtsFinto(), agente)
    ev = frase(client, f"/voce?token={TOKEN}&sessione=casa", b"\x00\x01" * 8000)
    assert ev[0]["type"] == "trascritto" and ev[0]["testo"] == "che tempo fa a Milano", ev[0]
    assert ev[1]["type"] == "risposta" and ev[1]["testo"].startswith("Risposta a:"), ev[1]
    audio_bytes = sum(e[1] for e in ev if isinstance(e, tuple))
    assert audio_bytes == 20000, audio_bytes
    assert ev[-1]["type"] == "fine_risposta"
    assert agente.sessione == "casa", agente.sessione
    print("  voce: frase -> trascrizione -> risposta -> audio -> fine: OK")


def test_token_errato_rifiutato() -> None:
    client = client_con(SttFinto(), TtsFinto(), AgenteFinto())
    try:
        with client.websocket_connect("/voce?token=sbagliato") as ws:
            ws.receive()
        raise AssertionError("doveva essere rifiutato")
    except WebSocketDisconnect as e:
        assert e.code == 1008, e.code
    print("  voce: token errato rifiutato: OK")


def test_senza_token_configurato_tutto_rifiutato() -> None:
    client = client_con(SttFinto(), TtsFinto(), AgenteFinto(), token=None)
    try:
        with client.websocket_connect("/voce?token=qualsiasi") as ws:
            ws.receive()
        raise AssertionError("doveva essere rifiutato")
    except WebSocketDisconnect as e:
        assert e.code == 1008, e.code
    print("  voce: senza VOCE_TOKEN l'endpoint rifiuta tutto: OK")


def test_frase_vuota() -> None:
    client = client_con(SttFinto(), TtsFinto(), AgenteFinto())
    ev = frase(client, f"/voce?token={TOKEN}", b"")
    assert ev[0]["type"] == "errore", ev
    print("  voce: frase vuota segnalata come errore: OK")


if __name__ == "__main__":
    test_frase_completa()
    test_token_errato_rifiutato()
    test_senza_token_configurato_tutto_rifiutato()
    test_frase_vuota()
    print("Test voce passati.")
