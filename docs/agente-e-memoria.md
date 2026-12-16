---
type: Concept
title: Agente e memoria
description: Istruzioni, memoria, feedback e proposte che richiedono approvazione.
tags: [agente, memoria, feedback]
---

# Agente e memoria

## Istruzioni

L'istruzione di sistema è composta dai file del workspace (`workspace/`: identità, anima, utente, agenti, strumenti, memoria) e da regole fisse in `hub/memory.py`. Le regole fissano comportamenti come la risposta breve sul meteo e la riproduzione fedele dei dati dei tool.

## Memoria

- `memory_append` e `memory_search` lavorano sul log del giorno.
- `USER.md` e `MEMORY.md` contengono fatti stabili su di te.

## Feedback e proposte

- `registra_feedback` salva correzioni, preferenze e rifiuti in `data/feedback.jsonl`.
- `proponi_modifica` crea una proposta per `USER.md` o `MEMORY.md`. Non scrive nulla.
- Solo tu decidi: `/proposte` le elenca, `/accetta <id>` le applica, `/rifiuta <id>` le scarta.
- I file di identità (`SOUL.md`, `IDENTITY.md`, `AGENTS.md`, `TOOLS.md`) non sono modificabili tramite proposte.

Il progetto non usa un database vettoriale: la ricerca avviene per parole chiave finché le voci restano poche.
