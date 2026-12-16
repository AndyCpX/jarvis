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

## Regole

- I job sono salvati in `data/schedules.json` e sopravvivono ai riavvii.
- I job scattano solo se il programma è in esecuzione.
- Le notifiche vanno su Telegram se configurato, altrimenti in console.
- Nella verifica end-to-end (`scripts/verifica_pianificazione.py`) il job di prova viene eliminato a fine test.
