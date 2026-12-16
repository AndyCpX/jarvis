---
type: Proposal
title: Esecuzione di codice generato dall'agente
description: Proposta per permettere a Jarvis di scrivere ed eseguire codice per completare un'azione, con isolamento e approvazione dell'utente.
tags: [esecuzione, sicurezza, tool, proposta]
---

# Esecuzione di codice generato dall'agente

## Stato

In sviluppo sul branch `feature/esecuzione-codice` del progetto Jarvis. Fasi 1, 2 e 3 completate:
- fase 1: decisioni registrate;
- fase 2: `hub/sandbox.py` e `tests/test_sandbox.py`, 7 prove superate, incluse quelle reali con Docker;
- fase 3: `hub/esecuzione.py` e `tests/test_esecuzione.py`, 6 prove superate con runner finto. Le richieste passano dalla coda di approvazione esistente (`hub/dynamic.py`).

Fase 4 completata: `esegui_codice` è registrato in `hub/runtime.py`, con il permesso di sessione; `/revoca` funziona nel terminale. Test end-to-end con il modello dall'agente non ancora eseguito (richiede `OLLAMA_API_KEY` nel terminale). Revisione dopo la prova con l'agente reale (vedi sezione «Architettura v2»): permesso per sessione con scadenza, anteprima del codice, file in ingresso, registro delle esecuzioni, banco di valutazione con 5 compiti. L'interfaccia Flutter per approvare con un pulsante non è ancora fatta. Oggi Jarvis non scrive né esegue codice: usa solo tool scritti da noi, skill, server MCP e capability predefinite (vedi [architettura](architettura.md)).

Ambiente verificato: Docker CLI 29.9.2 installato, ma il motore non risponde (Docker Desktop non avviato). Python 3.11 disponibile.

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

## Decisioni (fase 1)

- Docker Desktop accettato come runtime di isolamento. Motore verificato attivo (Linux, versione 29.9.2).
- Immagine `python:3.12-slim`, con tag fisso. L'aggiornamento è manuale.
- Limiti del container come da piano: memoria 256 MB, 1 CPU, 64 processi, timeout 20 secondi, output massimo 8 KB.
- Approvazione solo da terminale nella v1; l'app Flutter arriva nella fase 6.

## Piano di sviluppo

### Architettura della v1

- **`hub/esecuzione.py`**: gestisce le richieste in attesa. Ogni richiesta ha un id, il codice, una descrizione e lo stato (`in_attesa`, `approvata`, `rifiutata`, `eseguita`). Lo stato è in `data/esecuzioni.json`, sullo stesso schema di `hub/feedback.py`.
- **`hub/sandbox.py`**: costruisce il comando Docker ed esegue lo script con timeout. Il comando è una funzione pura, così i suoi parametri si testano senza Docker.
- **`tools/esecuzione.py`**: tool `propone_esecuzione(codice, descrizione)`, che crea la richiesta in attesa e non esegue nulla. L'agente non può eseguire direttamente.
- **Approvazione per sessione**: la prima chiamata di una sessione va in coda (`ApprovalQueue`, in `hub/dynamic.py`). Con `/approva <id>` l'utente concede un permesso per al massimo 5 esecuzioni (`LIMITE_TENTATIVI`). Le esecuzioni successive, finché il permesso dura, girano senza coda. Quando i tentativi finiscono, la chiamata successiva torna in coda. Nel terminale: `/pendenti` mostra il codice in attesa, `/approva <id>` concede il permesso ed esegue, `/revoca` annulla il permesso, `/annulla <id>` scarta una richiesta. `/rifiuta` resta riservato alle proposte di memoria.
- **Limite noto**: il permesso è per processo, non per sessione. Con più conversazioni contemporanee (per esempio l'app Flutter) va legato alla sessione ADK prima di esporre il tool.
- **Registro**: ogni esecuzione viene scritta in `logs/esecuzioni.jsonl` con codice, esito e durata.

Il tool entra nell'harness come gli altri tool registrati in `hub/runtime.py` (vedi [architettura](architettura.md)).

### Parametri del container

- immagine fissa, con versione: `python:3.12-slim`;
- `--network none`, `--read-only`, `--tmpfs /tmp`;
- `--memory 256m`, `--cpus 1`, `--pids-limit 64`;
- `--env` vuoto: nessuna variabile dell'host;
- cartella di lavoro montata in `/work`, scrivibile, unica parte visibile dal container;
- timeout di 20 secondi, poi `docker kill`;
- output catturato e troncato a 8 KB.

### Fasi e criteri di accettazione

1. **Decisioni**: Docker Desktop accettato, immagine e limiti confermati, approvazione solo da terminale nella v1. Criterio: decisioni annotate in questo documento.
2. **Sandbox**: `hub/sandbox.py` con test del comando generato (contiene `--network none`, nessun `--env`, limiti presenti). Criterio: test passano senza Docker; un test di integrazione con Docker attivo esegue `print(2+2)` e restituisce `4`.
3. **Richieste e approvazione**: `hub/esecuzione.py` e comandi di terminale. Criterio: una richiesta non approvata non viene mai eseguita, verificato con un test che usa un runner finto.
4. **Tool**: `propone_esecuzione` registrato nell'harness. Criterio: l'agente crea una richiesta e la risposta indica l'id, senza eseguire.
5. **Registro e limiti**: log in `logs/esecuzioni.jsonl`, timeout e troncamento. Criterio: un codice che non termina viene fermato entro 20 secondi e registrato come `timeout`.
6. **App Flutter**: visualizzazione del codice e pulsanti approva/rifiuta, con l'esito nella chat. Solo dopo che le fasi 1–5 sono verificate.

### Test previsti

- unitari: stati delle richieste, comando Docker, troncamento dell'output, timeout con runner finto;
- integrazione (con Docker attivo): codice che stampa un risultato, codice che tenta la rete (deve fallire), codice che legge una variabile d'ambiente dell'host (deve risultare assente), codice che non termina (deve essere fermato).

### Rischi

- Docker Desktop su Windows richiede WSL2 e risorse: va verificato che il PC lo supporti.
- Un'immagine non aggiornata può avere vulnerabilità: la versione va aggiornata a mano.
- L'approvazione dal terminale è sicura, ma lenta: l'app Flutter va prioritizzata se l'uso diventa frequente.

## Test di scrittura di codice

`scripts/test_codice_csv.py` misura se il modello sa scrivere uno script che porta a termine un compito reale. Genera un CSV di 12 vendite con totale noto, chiede lo script al modello (stesso modello e endpoint dell'agente), lo esegue nella sandbox e verifica sei cose: esito, file `risultato.csv` con la riga TOTALE, totale corretto, tutti i prodotti stampati, riga TOTALE stampata, importi allineati a destra.

Il banco è stato verificato con uno script di riferimento scritto a mano: 6 controlli su 6 superati. Il test con il modello richiede `OLLAMA_API_KEY` nel terminale da cui si lancia lo script. Il report va in `logs/test-codice-csv/<data-ora>/`.

## Architettura v2

Decisioni dopo la prova con l'agente reale. Il problema era che `/approva` nella chat dell'app arrivava al modello come testo: il modello non poteva approvare e inventava id. Le scelte:

- **Comandi intercettati prima del modello**: `/approva`, `/annulla`, `/pendenti`, `/revoca` sono eseguiti dall'hub in un callback prima della chiamata al modello (`hub/runtime.py`). Valgono nel terminale e nell'app.
- **Permesso per sessione**: legato all'id di sessione ADK, valido per 5 esecuzioni e 30 minuti. Due conversazioni non condividono approvazioni. `/revoca` annulla tutti i permessi.
- **Anteprima**: la richiesta in attesa mostra descrizione e prime 15 righe del codice, così chi approva vede cosa autorizza.
- **File in ingresso**: i file in `data/esecuzioni/input/` vengono copiati nella cartella di lavoro di ogni esecuzione. L'originale non viene mai montato né modificato. Il tool `elenca_input` dice al modello quali file ci sono. I file creati dallo script sono in `file_prodotti` e restano in `data/esecuzioni/<esecuzione>/`.
- **Registro**: ogni esecuzione è scritta in `logs/esecuzioni.jsonl` (sessione, descrizione, esito, durata, file prodotti, codice).
- **Banco di valutazione**: `scripts/banco_codice.py` con 5 compiti (somma CSV, filtro CSV, conteggio parole, date, JSON con dati sporchi). Ogni compito ha controlli separati. `--verifica-banco` controlla i compiti con soluzioni di riferimento (5/5 passano nella sandbox reale). La misura con il modello si fa con `python scripts/banco_codice.py --ripetizioni 5`.

Non fatto: l'approvazione con pulsante nell'app Flutter. AG-UI può supportare una richiesta di conferma all'interfaccia, ma non l'ho verificato con il nostro server, e richiede lavoro nel progetto Flutter.

## Domande aperte

- Docker è accettabile sul PC di sviluppo, o si preferisce un'alternativa?
- Chi approva: solo il terminale, o anche l'app Flutter con la visualizzazione del codice?
- Quali linguaggi sono ammessi nella prima fase? Proposta: solo Python.

## Collegamenti

- [Architettura](architettura.md): componenti attuali e tool predefiniti.
- [Contatto proattivo e miglioramento](contatto-e-miglioramento.md): stesso principio di approvazione per le modifiche.
