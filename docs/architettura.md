---
type: Architecture
title: Architettura di Jarvis
description: Componenti principali e come collaborano.
tags: [architettura, adk, agui]
---

# Architettura

Jarvis è un agente costruito con Google ADK. Il cuore è lo `Hub` in `hub/runtime.py`, che crea l'agente e gli fornisce i tool.

## Componenti

- **Hub** (`hub/runtime.py`): costruisce l'agente, il runner e lo scheduler.
- **Catalogo** (`hub/catalog.py`): carica tool, skill e server MCP dalle cartelle configurate in `config/extensions.json`, e li ricarica a caldo.
- **Capability** (`hub/capabilities.py`): tool locali che l'agente attiva o esegue su richiesta.
- **Scheduler** (`hub/scheduler.py`): pianificazioni salvate in `data/schedules.json`.
- **Memoria** (`hub/memory.py`): file del workspace nel prompt, più i tool di memoria.
- **Feedback** (`hub/feedback.py`): correzioni e proposte di modifica da approvare.
- **Configurazione** (`hub/agents_config.py`): provider, modelli e agenti da `config/agents.json`.

## Interfacce

- **Chat da terminale** (`main.py`): interazione diretta, con comandi come `/proposte`.
- **AG-UI** (`main_api.py`, `hub/agui.py`): endpoint `POST /agui` per l'app Flutter. Vedi [interfaccia AG-UI](interfaccia-agui.md).
- **Voce** (`hub/voce.py`): endpoint WebSocket `/voce` per l'ESP32. Vedi [voce con ESP32](voce-esp32.md).
- **Telegram** (`hub/telegram.py`): webhook `POST /telegram/webhook` su `main_api`, con allowlist sul proprietario. In sviluppo passa da un tunnel Cloudflare. Vedi [canale Telegram](telegram.md).

## Modelli

Il modello predefinito è `ollama/gpt-oss:120b`, letto da `config/agents.json`. La variabile `HUB_MODEL` può sovrascriverlo. Vedi [configurazione](configurazione.md).
