"""Voce: endpoint WebSocket /voce per l'ESP32-S3 (wake word 'Hi,ESP' sul dispositivo).

Protocollo (il dispositivo parla per primo):
  dispositivo -> PC  testo JSON  {"type": "inizio", "sample_rate": 16000}
  dispositivo -> PC  binari      PCM 16 kHz, 16 bit, mono (frame da qualunque dimensione)
  dispositivo -> PC  testo JSON  {"type": "fine"}          (fine della frase, silenzio rilevato)
  PC -> dispositivo  testo JSON  {"type": "trascritto", "testo": "..."}
  PC -> dispositivo  testo JSON  {"type": "risposta", "testo": "..."}
  PC -> dispositivo  binari      PCM 16 kHz, 16 bit, mono della risposta (a blocchi)
  PC -> dispositivo  testo JSON  {"type": "fine_risposta"}
  In caso di problema: {"type": "errore", "messaggio": "..."}

Autenticazione: il dispositivo passa ?token=... nella query; il token è letto dalla variabile
d'ambiente VOCE_TOKEN. Senza token configurato l'endpoint rifiuta tutte le connessioni.

Riconoscimento vocale, sintesi e agente sono componenti sostituibili (vedi i Protocol sotto).
"""
import asyncio
import json
import os
from typing import Protocol

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

SAMPLE_RATE = 16000
BYTES_PER_SECOND = SAMPLE_RATE * 2  # 16 bit mono
MAX_SECONDI = 30                    # oltre questa durata la frase viene scartata
BLOCCO_AUDIO = 4096                 # dimensione dei blocchi audio di risposta


class Stt(Protocol):
    def trascrivi(self, pcm: bytes, sample_rate: int) -> str: ...


class Tts(Protocol):
    def sintetizza(self, testo: str) -> bytes: ...  # PCM 16 kHz, 16 bit, mono


class Agente(Protocol):
    async def chiedi(self, testo: str, session_id: str) -> str: ...


def build_voice_router(stt: Stt, tts: Tts, agente: Agente, token: str | None) -> APIRouter:
    router = APIRouter()

    @router.websocket("/voce")
    async def voce(ws: WebSocket) -> None:
        if not token or ws.query_params.get("token") != token:
            await ws.close(code=1008)  # policy violation: token mancante o errato
            return
        await ws.accept()
        sessione = ws.query_params.get("sessione", "voce")
        buffer = bytearray()
        sample_rate = SAMPLE_RATE
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes"):
                    buffer.extend(msg["bytes"])
                    if len(buffer) > MAX_SECONDI * BYTES_PER_SECOND:
                        buffer.clear()
                        await _errore(ws, "frase troppo lunga, scartata")
                elif msg.get("text"):
                    dati = json.loads(msg["text"])
                    if dati.get("type") == "inizio":
                        sample_rate = int(dati.get("sample_rate", SAMPLE_RATE))
                        buffer.clear()
                    elif dati.get("type") == "fine":
                        audio = bytes(buffer)
                        buffer.clear()
                        await _risposta_vocale(ws, audio, sample_rate, stt, tts, agente, sessione)
        except WebSocketDisconnect:
            pass
        except Exception as e:  # il dispositivo deve sapere che qualcosa è andato storto
            await _errore(ws, f"errore interno: {e}")

    return router


async def _risposta_vocale(ws, audio, sample_rate, stt, tts, agente, sessione) -> None:
    if not audio:
        await _errore(ws, "nessun audio ricevuto")
        return
    testo = await asyncio.to_thread(stt.trascrivi, audio, sample_rate)
    await ws.send_text(json.dumps({"type": "trascritto", "testo": testo}, ensure_ascii=False))
    if not testo.strip():
        await ws.send_text(json.dumps({"type": "fine_risposta"}))
        return
    risposta = await agente.chiedi(testo, session_id=sessione)
    await ws.send_text(json.dumps({"type": "risposta", "testo": risposta}, ensure_ascii=False))
    pcm = await asyncio.to_thread(tts.sintetizza, risposta)
    for i in range(0, len(pcm), BLOCCO_AUDIO):
        await ws.send_bytes(pcm[i:i + BLOCCO_AUDIO])
    await ws.send_text(json.dumps({"type": "fine_risposta"}))


async def _errore(ws: WebSocket, messaggio: str) -> None:
    await ws.send_text(json.dumps({"type": "errore", "messaggio": messaggio}, ensure_ascii=False))


def token_da_ambiente() -> str | None:
    return os.getenv("VOCE_TOKEN") or None
