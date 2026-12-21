---
type: Concept
title: Agente e memoria
description: Istruzioni, memoria, feedback e proposte che richiedono approvazione.
tags: [agente, memoria, feedback]
---

# Agente e memoria

## Istruzioni

Per i collegamenti con il passato, `workspace/AGENTS.md` dice all'agente di cercare prima con `cerca_conversazioni` e `memory_search`, e di citare la fonte. La ricerca è per parole chiave: un collegamento che non compare nei risultati non va fatto.

L'istruzione di sistema è composta dai file del workspace (`workspace/`: identità, anima, utente, agenti, strumenti, memoria) e da regole fisse in `hub/memory.py`. Le regole fissano comportamenti come la risposta breve sul meteo e la riproduzione fedele dei dati dei tool.

## Memoria

- `memory_append` scrive nel log del giorno (`workspace/memory/AAAA-MM-GG.md`), con limite di 2.200 caratteri: oltre, risponde con un errore. `memory_search` cerca in `MEMORY.md` e in tutti i log.
- `USER.md` e `MEMORY.md` contengono fatti stabili su di te. Entrano nel prompt come snapshot fissato alla prima chiamata della sessione: le modifiche valgono dalla sessione successiva.
- Nel prompt, le righe duplicate sono tolte e le righe con istruzioni al modello sono sostituite da `[BLOCCATO: …]`. Il file su disco non cambia.
- Regole di instradamento: preferenze e dati sulla persona in `USER.md`, fatti sull'ambiente in `MEMORY.md`. Le proposte si fanno solo per fatti emersi dalla conversazione.

## Feedback e proposte

- `registra_feedback` salva correzioni, preferenze e rifiuti in `data/feedback.jsonl`.
- `proponi_modifica` crea una proposta per `USER.md` o `MEMORY.md`. Non scrive nulla.
- Solo tu decidi: `/proposte` le elenca, `/accetta <id>` le applica, `/rifiuta <id>` le scarta.
- I file di identità (`SOUL.md`, `IDENTITY.md`, `AGENTS.md`, `TOOLS.md`) non sono modificabili tramite proposte.

Il progetto non usa un database vettoriale: la ricerca avviene per parole chiave finché le voci restano poche.
