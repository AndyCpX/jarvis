---
type: Interface
title: Interfaccia AG-UI
description: Endpoint /agui e app Flutter Windows.
tags: [agui, flutter, sse]
---

# Interfaccia AG-UI

## Endpoint

`POST /agui` riceve un `RunAgentInput` e risponde con eventi SSE del protocollo AG-UI, generati dall'adattatore `ag_ui_adk` (versione bloccata in `requirements.txt`).

Eventi usati dall'app:

- `TEXT_MESSAGE_START`, `TEXT_MESSAGE_CONTENT`: testo in streaming.
- `TOOL_CALL_START`, `TOOL_CALL_ARGS`, `TOOL_CALL_RESULT`: chiamate ai tool e risultati.
- `RUN_ERROR`: errori.

Avvio del server, da cartella `Jarvis`:

```
python -m uvicorn main_api:app --host 127.0.0.1 --port 8000
```

Il server ascolta solo in locale. Non va esposto in rete senza autenticazione.

## App Flutter

Il progetto è in `JarvisApp` (repository separato). Usa il pacchetto `ag_ui` per Dart.

- Mostra la conversazione con il testo in streaming.
- Mostra una card meteo quando riceve il risultato di `get_weather_today`, anche se il tool è chiamato tramite `run_capability`.
- Il testo del modello dopo una card compare solo se aggiunge informazioni che la card non mostra.
- Le chiamate ai tool non compaiono in chat.

Build di debug: `flutter build windows --debug`.
