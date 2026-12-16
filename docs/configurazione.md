---
type: Configuration
title: Configurazione
description: Provider, modelli, agenti e variabili d'ambiente.
tags: [configurazione, modelli]
---

# Configurazione

## File `config/agents.json`

Il file descrive tre livelli:

- **providers**: tipo e nome della variabile d'ambiente con la chiave (`api_key_env`). Il file non contiene mai la chiave.
- **modelli**: alias stabili che puntano a un provider e a un nome di modello.
- **agenti**: l'agente predefinito e il modello che usa.

Un errore nel file (provider mancante, modello non definito, agente predefinito assente) impedisce l'avvio con un messaggio chiaro.

## Variabili d'ambiente

- `OLLAMA_API_KEY`: chiave per Ollama Cloud.
- `GOOGLE_API_KEY`: chiave per i modelli Gemini.
- `HUB_MODEL`: override manuale del modello, per esempio `ollama/gpt-oss:120b`.
- `HUB_TZ`: fuso orario, predefinito `Europe/Rome`.
- `HA_URL` e `HA_TOKEN`: Home Assistant.
- `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`: notifiche opzionali.
- `VOCE_TOKEN`: token per l'endpoint voce. Senza di esso l'endpoint rifiuta ogni connessione.

Le chiavi si impostano come variabili d'ambiente, non nei file del progetto.
