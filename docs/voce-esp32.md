---
type: Plan
title: Voce con ESP32
description: Endpoint /voce sul PC e piano per la scheda ESP32-S3 con la parola "Hi,ESP".
tags: [voce, esp32, esp-sr]
---

# Voce con ESP32

## Scelte

- Scheda: Waveshare ESP32-S3-AUDIO-Board (8 MB di PSRAM, doppio microfono, altoparlante).
- Parola di attivazione: `Hi,ESP`, riconosciuta sulla scheda con ESP-SR (modello `wn9_hiesp`). "Jarvis" richiede un modello personalizzato, non ancora disponibile.
- Riconoscimento vocale e sintesi sul PC, per non far uscire l'audio di casa.

## Protocollo

Il dispositivo apre una connessione WebSocket verso `/voce?token=...`.

1. Testo JSON `{"type": "inizio", "sample_rate": 16000}`.
2. Binari PCM 16 kHz, 16 bit, mono.
3. Testo JSON `{"type": "fine"}`.
4. Dal PC: `trascritto`, `risposta`, audio PCM a blocchi, `fine_risposta`. In caso di problema: `errore`.

La specifica completa è in `hub/voce.py`.

## Client: app Flutter

L'app Flutter può usare lo stesso endpoint `/voce` dell'ESP32, come secondo client. Il protocollo è identico: l'app apre la WebSocket con il token, invia l'audio della frase e riceve testo e audio della risposta.

Per farlo l'app ha bisogno di tre componenti, che oggi non esistono:

- **Registrazione dal microfono**: un pacchetto Flutter che produce PCM 16 kHz, 16 bit, mono.
- **Riproduzione dell'audio di risposta**: un pacchetto che riproduce il PCM ricevuto a blocchi.
- **Pulsante o gesto per parlare**: per avviare e chiudere la frase.

La chat di testo resta com'è: il client vocale è un'alternativa, non una sostituzione.

Il token non va scritto nell'app. Va inserito dall'utente e conservato in modo sicuro sul dispositivo.

## Stato

- Fatto: endpoint, autenticazione con `VOCE_TOKEN`, test offline con componenti di prova.
- Da fare: riconoscimento vocale reale (per esempio Whisper locale), sintesi reale (per esempio Piper), collegamento all'agente, montaggio in `main_api.py`, firmware per la scheda.
- Servono approvazioni per i download dei modelli e per l'installazione di ESP-IDF.
