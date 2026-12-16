---
type: Concept
title: Contatto proattivo e miglioramento controllato
description: Come l'agente contatta l'utente quando serve e come propone miglioramenti che l'utente approva.
tags: [notifiche, feedback, proposte, approvazione, valutazione]
---

# Contatto proattivo e miglioramento controllato

Questo concetto descrive come Jarvis può avviare un contatto con l'utente, e come può migliorare nel tempo senza cambiare da solo le proprie regole. Il modello generale è quello degli agenti personali che lavorano in background. Il funzionamento interno di prodotti esterni non è stato verificato: qui si descrive solo il disegno che adottiamo.

## Tre modi per contattare l'utente

- **Canale esterno con notifica**: il messaggio parte su un canale che l'utente tiene aperto. Stato attuale: `hub/notify.py` invia su Telegram, con fallback in console.
- **Scheduler e condizioni**: l'agente agisce a un'ora fissata o quando una condizione è vera. Stato attuale: lo scheduler esegue job tool o agente (vedi [pianificazioni](pianificazioni.md)). I trigger condizionali sono da fare.
- **Coda persistente**: ciò che l'agente deve dire viene salvato e mostrato al prossimo contatto, anche se il programma era spento. Stato attuale: le proposte in attesa sono già salvate in `data/proposte.json`. Non esiste una coda generale.

## Regole per il contatto

- **Soglia di importanza**: non ogni risultato merita un messaggio. Un avviso urgente va subito, una proposta o un riepilogo può aspettare il prossimo contatto.
- **Canale per urgenza**: l'urgenza sceglie il canale, non l'agente.
- **Nessun contatto ripetuto**: lo stesso avviso non viene inviato più volte finché l'utente non ha risposto.

## Tre livelli di miglioramento

Il miglioramento tocca tre cose diverse, con regole diverse:

1. **Memoria e preferenze**: fatti e correzioni dell'utente. L'agente le registra con `registra_feedback`, in `data/feedback.jsonl`. Non richiede approvazione, perché sono dati, non regole.
2. **Proposte di modifica**: cambi a `USER.md` o `MEMORY.md`. L'agente le crea con `proponi_modifica`, ma non le applica. Solo l'utente le accetta con `/accetta <id>` o le rifiuta con `/rifiuta <id>`.
3. **Identità e regole fisse**: `SOUL.md`, `IDENTITY.md`, `AGENTS.md`, `TOOLS.md`. Non sono modificabili tramite proposte. Un cambio di questi file richiede una decisione esplicita e una modifica al repository.

Il principio: l'agente può imparare dai dati, ma non può cambiare da solo le regole con cui opera.

## Valutazione

Il miglioramento ha bisogno di sapere se una risposta è andata bene. Oggi il giudizio è solo esplicito: la correzione dell'utente. Mancano:

- un criterio automatico, per esempio un controllo dei valori dei tool nella risposta, come già fa la regola sui valori esatti;
- un registro dei casi in cui l'utente non ha corretto nulla ma la risposta era sbagliata.

Senza una valutazione, il ciclo di miglioramento resta limitato alle correzioni manuali.

## Stato di attuazione

- Fatto: notifiche Telegram e console, scheduler, feedback, proposte con approvazione dal terminale.
- Da fare, in ordine:
  1. Coda unica delle notifiche e delle proposte, con priorità.
  2. Gestione delle proposte nell'app Flutter, con accetta e rifiuta.
  3. Trigger condizionali nello scheduler.
  4. Valutazione automatica dei casi più semplici.

## Domande aperte

- Quali eventi meritano un contatto proattivo: solo i job programmati, o anche i cambiamenti dei dispositivi di casa?
- Dopo quanto tempo una proposta non risposta scade?
- Chi decide la soglia di importanza: una regola fissa, o una preferenza dell'utente?

## Collegamenti

- [Agente e memoria](agente-e-memoria.md): feedback e proposte nel dettaglio.
- [Pianificazioni](pianificazioni.md): job e notifiche programmate.
