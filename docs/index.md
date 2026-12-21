---
okf_version: "0.3"
title: Jarvis
description: "Documentazione dell'assistente personale Jarvis, costruito con Google ADK: architettura, configurazione, voce, interfacce e pianificazioni."
---

# Jarvis: documentazione

Assistente personale costruito con Google ADK. Questa cartella è un *Knowledge Bundle* in formato OKF v0.3: ogni file è un concetto con frontmatter YAML.

## Concetti

- [Architettura](architettura.md): i componenti e come collaborano.
- [Configurazione](configurazione.md): provider, modelli, agente e variabili d'ambiente.
- [Agente e memoria](agente-e-memoria.md): istruzioni, memoria, feedback e proposte da approvare.
- [Pianificazioni](pianificazioni.md): job salvati e eseguiti dallo scheduler.
- [Interfaccia AG-UI](interfaccia-agui.md): endpoint `/agui` e app Flutter.
- [Voce con ESP32](voce-esp32.md): endpoint `/voce` e piano per la scheda con "Hi,ESP".
- [Canale Telegram](telegram.md): webhook su `main_api`, allowlist del proprietario, tunnel Cloudflare in sviluppo.
- [Avatar dinamico](avatar.md): decisioni su stati, espressioni e definizione ridefinibile dell'avatar nell'app Flutter.
- [Contatto proattivo e miglioramento](contatto-e-miglioramento.md): come l'agente contatta l'utente e propone miglioramenti che l'utente approva.
- [Esecuzione di codice (proposta)](esecuzione-codice.md): opzioni di isolamento e regole di approvazione per far eseguire codice all'agente. Non implementato.

- [Piani dagli spunti Hermes](piani-hermes.md): piani validati e stato di ogni modifica.
- [Spunti da Hermes Agent](hermes-agent.md): analisi di un agente con ciclo di apprendimento e cosa copiare, con priorità.

Cronologia delle modifiche: [log](log.md).
