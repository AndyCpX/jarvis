---
type: Concept
title: Pianificazioni
description: Job salvati e eseguiti dallo scheduler.
tags: [scheduler, pianificazioni]
---

# Pianificazioni

Lo scheduler (`hub/scheduler.py`) esegue job a un orario fissato in certi giorni della settimana, nel fuso orario configurato.

## Tipi di job

- **tool**: chiama direttamente un tool, senza il modello. Esempio: il meteo di Milano ogni mattina.
- **agente**: fa eseguire un compito all'agente, che può usare i tool.

## Ricorrenti e una tantum

- **Ricorrente** (default): orario `HH:MM` nei giorni scelti, ogni settimana.
- **Una tantum**: `schedule_create` con `data` in formato `AAAA-MM-GG`. Scatta una sola volta a quella data e ora, poi esce dall'elenco. Una data o un orario nel passato vengono rifiutati.
- Se Jarvis era spento e il job è in ritardo di oltre 30 minuti, al riavvio viene segnato come `scaduta` e non scatta.

## Impegni proposti dall'agente

Un impegno con data (es. un appuntamento) passa dalla proposta, come le skill:

1. L'agente chiama `proponi_impegno` con testo, data, orario e fonte. Non programma nulla.
2. `/impegni-pendenti` elenca le proposte in attesa.
3. `/impegno-accetta <id>` crea la pianificazione una tantum (tipo `agente`, con l'istruzione di ricordare l'impegno). Prima di crearla ricontrolla data e testo.
4. `/impegno-rifiuta <id>` scarta la proposta.

Il testo dell'impegno passa gli stessi controlli delle note di memoria (lunghezza massima e istruzioni nascoste), perché finisce nel prompt dell'agente allo scatto. Implementazione: `hub/impegni.py`, test in `tests/test_impegni.py`.

## Regole

- I job sono salvati in `data/schedules.json` e sopravvivono ai riavvii.
- I job scattano solo se il programma è in esecuzione.
- Le notifiche vanno su Telegram se configurato, altrimenti in console.
- Nella verifica end-to-end (`scripts/verifica_pianificazione.py`) il job di prova viene eliminato a fine test.
