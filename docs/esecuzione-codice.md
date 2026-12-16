---
type: Proposal
title: Esecuzione di codice generato dall'agente
description: Proposta per permettere a Jarvis di scrivere ed eseguire codice per completare un'azione, con isolamento e approvazione dell'utente.
tags: [esecuzione, sicurezza, tool, proposta]
---

# Esecuzione di codice generato dall'agente

## Stato

Proposta, non implementata. Oggi Jarvis non scrive né esegue codice: usa solo tool scritti da noi, skill, server MCP e capability predefinite (vedi [architettura](architettura.md)).

## Problema

Alcune richieste non sono coperte da un tool: per esempio elaborare un file CSV, fare un calcolo articolato o trasformare dati di un'API. Un tool dedicato per ogni caso non scala. Un tool che esegue codice generato dal modello permette di coprire questi casi, ma apre rischi che vanno governati.

## Opzioni di isolamento

| Opzione | Vantaggi | Limiti |
|---|---|---|
| Processo Python separato in una cartella di lavoro dedicata | Semplice, nessuna dipendenza esterna | Accesso al filesystem e alla rete dell'utente se non limitato |
| Container (Docker) senza rete e con volume dedicato | Isolamento forte, risorse limitabili | Richiede Docker, più complesso su Windows |
| Sandbox di sistema (per esempio job object di Windows) | Limiti di risorse nativi | Specifico della piattaforma, più difficile da testare |
| Servizio esterno di esecuzione | Nessuna esecuzione sul PC | Dati dell'utente inviati a terzi: da escludere di default |

Raccomandazione iniziale: container senza rete, con una cartella di lavoro montata e solo lettura per il resto. Da valutare se Docker è accettabile sul PC di sviluppo.

## Regole di sicurezza proposte

- **Approvazione per ogni esecuzione**: il codice viene mostrato all'utente, che lo approva o lo rifiuta. Nessuna esecuzione automatica nella prima versione.
- **Nessun segreto nell'ambiente**: il processo non riceve chiavi API, token o variabili d'ambiente dell'utente.
- **Nessuna rete**: l'eventuale accesso a internet va concesso per singola richiesta, con approvazione.
- **Limiti**: tempo massimo, memoria, numero di file prodotti.
- **Output controllato**: il risultato torna all'agente come testo, con dimensione massima. I file prodotti restano nella cartella di lavoro e non vengono inviati automaticamente.
- **Registro**: ogni codice eseguito e il suo esito vanno in un log, per poterlo rivedere.

## Interazione con l'harness

Il tool sarebbe un nuovo punto dell'harness (il codice che esegue il ciclo di tool attorno al modello, descritto in [architettura](architettura.md)) e seguirebbe le stesse regole dei tool esistenti: registrazione, chiamata dal modello, risultato come testo. L'approvazione si aggancia al flusso di conferma dell'app, in modo simile a `/approva` previsto per le azioni sensibili.

## Fasi proposte

1. Tool di sola lettura: il modello scrive codice, l'utente lo approva, il codice gira in container senza rete su una cartella di prova. Nessun accesso ai dati dell'utente.
2. Accesso a una cartella di lavoro scelta dall'utente, con approvazione per ogni file letto o scritto.
3. Eventuale rete, con approvazione per richiesta.

Ogni fase richiede una verifica dei test di sicurezza prima di passare alla successiva.

## Domande aperte

- Docker è accettabile sul PC di sviluppo, o si preferisce un'alternativa?
- Chi approva: solo il terminale, o anche l'app Flutter con la visualizzazione del codice?
- Quali linguaggi sono ammessi nella prima fase? Proposta: solo Python.

## Collegamenti

- [Architettura](architettura.md): componenti attuali e tool predefiniti.
- [Contatto proattivo e miglioramento](contatto-e-miglioramento.md): stesso principio di approvazione per le modifiche.
