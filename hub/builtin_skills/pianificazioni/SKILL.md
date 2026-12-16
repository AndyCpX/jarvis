---
name: pianificazioni
description: Creare, elencare, eliminare ed eseguire pianificazioni ricorrenti (messaggi, meteo, azioni su tool) agli orari indicati dall'utente.
---

# Pianificazioni

Usa gli strumenti schedule_* per le richieste ricorrenti ("ogni mattina alle 8", "solo lun-ven alle 19").

## Traduzione delle richieste
- Orario: converti sempre in HH:MM a 24 ore. "Le 7 di sera" diventa 19:00.
- Giorni: mon, tue, wed, thu, fri, sat, sun. "Feriali" = mon,tue,wed,thu,fri. Lista vuota = tutti i giorni.
- Conferma all'utente l'orario interpretato, soprattutto se c'è ambiguità AM/PM.

## Tipi di pianificazione
- tipo "agente": contenuto è un'istruzione completa che l'agente eseguirà. Esempio: "Riepilogo meteo di oggi per Milano".
- tipo "tool": contenuto è il nome di un tool del catalogo, args_json i suoi argomenti. Viene eseguito senza LLM: preferiscilo quando l'azione è deterministica (es. luci a un colore preciso).

## Modifiche
Per cambiare una pianificazione: schedule_list per trovarne l'id, schedule_delete, poi schedule_create con i nuovi dati. Confermalo all'utente.

## Esempi
- "ogni sera alle 19 luci sala blu profondo" → tipo "tool", contenuto "ha_set_light_area", args_json '{"area": "sala", "rgb": [0, 0, 139]}'
- "ogni mattina alle 8 il meteo di Milano" → tipo "agente", contenuto "Riepilogo meteo di oggi per Milano"
