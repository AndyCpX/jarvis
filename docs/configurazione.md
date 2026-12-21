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
- `CASA_MCP_URL`: URL del server MCP di Home Assistant (server `casa`), con il suo segreto nel percorso. Obbligatoria per il server `casa`: non è più scritta in `config/extensions.json`, così l'immagine non contiene il segreto.
- `EMAIL_GATEWAY_MCP_URL`: URL MCP del gateway email. Predefinita `http://127.0.0.1:8080/mcp`.
- `EMAIL_GATEWAY_TOKEN`: Bearer per il gateway email, uguale a `GATEWAY_TOKEN` del gateway.
- `EMAIL_GATEWAY_URL` e `EMAIL_CONFERMA_SECRET`: per le conferme degli invii (`/invio-*`), uguale a `GATEWAY_CONFERMA_SECRET`.
- `HA_URL` e `HA_TOKEN`: vecchia configurazione di Home Assistant, non più usata dal server `casa`.
- `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`: token del bot e chat del proprietario. Servono alle notifiche e al canale Telegram.
- `TELEGRAM_WEBHOOK_SECRET` e `TELEGRAM_WEBHOOK_URL`: segreto e URL HTTPS del webhook Telegram. Il canale è attivo solo se ci sono tutte e tre le variabili. Vedi [canale Telegram](telegram.md).
- `VOCE_TOKEN`: token per l'endpoint voce. Senza di esso l'endpoint rifiuta ogni connessione.

Le chiavi si impostano come variabili d'ambiente, non nei file del progetto.
