---
type: Concept
title: Spunti da Hermes Agent
description: Analisi di Hermes Agent (Nous Research) e spunti utili per Jarvis, con priorità.
tags: [analisi, memoria, skill, approvazione, esecuzione-codice, ricerca]
---

# Spunti da Hermes Agent

Hermes Agent è un agente personale open source (licenza MIT, Python) di Nous Research. Il suo tratto distintivo è un **ciclo di apprendimento**: salva memoria, crea e migliora skill dopo i compiti, cerca nelle conversazioni passate. Questa pagina riassume cosa ne abbiamo ricavato per Jarvis.

Fonte: README e documentazione ufficiale del progetto, letti a dicembre 2026. Il sorgente non è stato ancora analizzato: le affermazioni sono quelle della documentazione. Il comportamento reale va verificato nel codice prima di copiare un'idea.

## Cosa fa Hermes, in breve

- **Memoria a due file**: `MEMORY.md` (note dell'agente, 2.200 caratteri) e `USER.md` (profilo dell'utente, 1.375 caratteri). Sono iniettati nel prompt come snapshot fisso a inizio sessione, per non invalidare la cache del modello.
- **Skill create dall'agente**: procedure riutilizzabili in `SKILL.md`, scritte con uno strumento dedicato dopo compiti non banali.
- **Ricerca nelle conversazioni**: tutte le sessioni sono in SQLite con indice FTS5. La ricerca non chiama il modello.
- **Esecuzione di codice con chiamate di tool**: lo script può chiamare gli strumenti dell'agente via RPC. Al modello torna solo ciò che lo script stampa.
- **Approvazioni**: comandi pericolosi e script interi passano da conferma. Esiste una blocklist sempre attiva e uno storico delle approvazioni da cui derivare regole.
- **Canali e scheduler**: terminale, Telegram, Discord e altri, con cron integrato. Non è la nostra priorità.

## Spunti per Jarvis

Ogni spunto ha: cosa fa Hermes, cosa cambierebbe per Jarvis, sforzo stimato.

### 1. Ricerca nelle conversazioni passate (priorità alta, sforzo basso)

Hermes cerca con FTS5 tra tutti i messaggi passati e restituisce i messaggi veri, senza riassunto. Jarvis oggi conosce solo ciò che sta in `MEMORY.md` e nei log di debug, che non sono pensati per la ricerca.

**Per Jarvis**: salvare ogni turno in SQLite (`data/conversazioni.db`) con tabella FTS5, e un tool `cerca_conversazioni(testo)`. Risolve la domanda "ne avevamo parlato?" senza ingrandire la memoria fissa.

### 2. Skill create dall'agente, con approvazione (priorità alta, sforzo medio)

Dopo un compito riuscito, l'agente salva il procedimento come skill. Le scritture passano da una coda di approvazione: `/skills pending`, `/skills approve <id>`, `/skills reject <id>`. Di default l'agente scrive liberamente, e l'approvazione è un'opzione.

**Per Jarvis**: è la generalizzazione di quanto già facciamo per l'esecuzione di codice e per le proposte di memoria. Le proposte esistono in `hub/feedback.py`, quindi il meccanismo è in gran parte pronto. Mancano lo strumento che crea la skill e il formato di lettura.

**Attenzione**: il rischio è che l'agente impari cose sbagliate. Per questo l'approvazione dovrebbe essere attiva di default, almeno all'inizio.

### 3. Regola di scrittura: lezioni, non log (priorità media, sforzo basso)

Hermes chiede che le skill contengano regole generali con il loro "perché", senza date, numeri di incidente o citazioni di chat. Una trappola è una regola più una frase di spiegazione del meccanismo, scritta una sola volta vicino al passo che riguarda.

**Per Jarvis**: vale anche per i nostri `docs/` e per le memorie. Va messa nelle istruzioni di scrittura, e nel tool di memoria come criterio di rifiuto.

### 4. Blocklist fissa (priorità media, sforzo basso)

Alcuni comandi sono rifiutati in ogni modalità, anche con "yolo" attivo: cancellazioni di massa, fork bomb, scrittura diretta su dischi.

**Per Jarvis**: operazioni che nessun permesso di sessione deve sbloccare, per esempio la cancellazione di cartelle di sistema o la modifica del file di sicurezza. Va implementata come controllo nel codice, non nelle istruzioni del modello.

### 5. Limite di chiamate per esecuzione (priorità media, sforzo basso)

Hermes consente al massimo 50 chiamate di tool in un singolo script, e un timeout di 5 minuti. Il nostro limite è solo sulla durata.

**Per Jarvis**: aggiungere un tetto alle chiamate di tool per esecuzione, quando arriverà la chiamata di tool dall'interno dello script (punto 8).

### 6. Memoria con limite e consolidamento (priorità media, sforzo medio)

La memoria non si riduce da sola: quando supera il limite, lo strumento restituisce un errore e l'agente deve consolidare prima di riprovare. Nessuna voce viene persa in silenzio.

**Per Jarvis**: oggi la memoria non ha limite. Un tetto con errore esplicito proteggerebbe il prompt da crescita incontrollata.

### 7. Approvazioni derivate dallo storico (priorità media, sforzo medio)

`hermes approvals suggest` legge le decisioni passate e propone regole di allowlist. Chi approva sempre lo stesso tipo di operazione riceve la proposta di una regola permanente, invece di continuare a confermare.

**Per Jarvis**: il registro delle esecuzioni (`logs/esecuzioni.jsonl`) contiene già le decisioni. Serve un comando che proponga regole, da approvare a sua volta.

### 8. Chiamata di tool dentro lo script (priorità alta, sforzo alto)

Lo script usa `from hermes_tools import web_search`. Ogni chiamata viaggia su un socket verso il processo principale, passa dalle stesse regole dei tool normali, e solo l'output finale torna al modello. Il risultato è un passo solo per compiti in più fasi.

**Per Jarvis**: utile per il banco di valutazione e per compiti come "leggi, filtra, scrivi", ma richiede un canale tra container e hub. Il container non ha rete, quindi il canale andrebbe su un socket montato. Non è una modifica piccola, e va progettata insieme alla sicurezza.

## Cosa non copiare

- **Esecuzione sull'host.** Lo script gira sulla macchina con un filtro sulle variabili d'ambiente. Il nostro container senza rete è più sicuro. Hermes lo ammette nella sua documentazione: le chiamate a `subprocess` e `os` non passano dalle regole di approvazione dei comandi.
- **Stato persistente tra chiamate.** Il kernel Python che conserva variabili tra turni rende i risultati meno riproducibili. Restiamo con esecuzioni senza stato.
- **Più canali e subagenti.** Non sono necessari adesso.

## Ordine proposto

| # | Spunto | Priorità | Sforzo |
|---|---|---|---|
| 1 | Ricerca nelle conversazioni (FTS5) | alta | basso |
| 2 | Skill create dall'agente con approvazione | alta | medio |
| 8 | Chiamata di tool dentro lo script | alta | alto |
| 4 | Blocklist fissa | media | basso |
| 5 | Limite di chiamate per esecuzione | media | basso |
| 3 | Regola "lezioni, non log" | media | basso |
| 6 | Memoria con limite | media | medio |
| 7 | Approvazioni derivate dallo storico | media | medio |

## Analisi del codice

Analisi del sorgente (repository clonato a dicembre 2026, senza test eseguiti). Le affermazioni sono verificate nel codice, salvo dove indicato.

### Ricerca nelle conversazioni (punto 1)

- Il database è SQLite con **due indici FTS5**: uno a parole e uno trigram (`persistence/sqlite/_schema_ddl.py`). Il trigram permette di cercare sottostringhe e parole composte.
- Il testo della query è ripulito con `_sanitize_fts5_query` e, se non trova nulla, si riprova con una query rilassata (`_or_relaxed_query`), in `persistence/sqlite/conversation/search.py`.
- Il ranking usa `bm25` (`evals/compaction/runner.py` mostra lo stesso schema).
- Lo strumento `session_search` (`tools/session_search_tool.py`, 1.209 righe) non restituisce i messaggi grezzi: li raggruppa per lignaggio di sessione, esclude i riassunti di compattazione e le ricerche ricorsive, e limita la dimensione dei contenuti. Ha tre modalità: scoperta, scorrimento e navigazione.

Lezione: la parte difficile non è l'indice, ma evitare che i risultati si ripetano o contengano output di tool sensibili. Per Jarvis conviene partire da FTS5 con indice a parole, aggiungendo il trigram solo se serve.

### Skill create dall'agente (punto 2)

- Il tool `skill_manage` (`tools/skill_manager_tool.py`) valida il nome, la categoria, il frontmatter, la descrizione (massimo 1.024 caratteri) e la dimensione (massimo 100.000 caratteri per `SKILL.md`, 1 MiB per file di supporto).
- La scrittura è **atomica**, poi viene eseguita una scansione di sicurezza (`_security_scan_skill`). Se la scansione blocca, il file originale viene ripristinato. Il codice dice esplicitamente: `atomic_write_text(target, original, ...)` in caso di errore.
- La scansione usa pattern regex (`tools/skills_guard.py`, `THREAT_PATTERNS`) e confronta con una **baseline**: vengono segnalati solo i problemi introdotti dalla modifica, non quelli già presenti.
- Il gate di approvazione (`skills.write_approval`) mette la modifica in una cartella di attesa e la applica solo dopo conferma. Il dettaglio è nella documentazione; non ho verificato il file di implementazione.

Lezione: la scrittura atomica con ripristino e il confronto con la baseline sono due dettagli che fanno la differenza. Li copierei.

### Blocklist (punto 4)

- La blocklist non è solo una lista di espressioni regolari. È un **analizzatore di comandi shell** (`approval/detection/`): tokenizza, gestisce quoting, here-document, wrapper come `sudo` e `env`, ANSI-C e sostituzioni. Ci sono moduli dedicati per `git`, `curl | sh`, AppleScript e Windows.
- È applicata **prima** della modalità yolo e prima dell'allowlist (`approval/floors.py`). Il codice lo dichiara nel modulo: i blocchi incondizionati non si aggirano con le modalità.
- Ha una suite di test ampia (`tests/approval/test_hardline_*.py`, più di dieci file), che copre proprio le elusioni.

Lezione: se la blocklist resta regex, è facile da aggirare. Hermes l'ha resa un parser, con test sulle elusioni. Per Jarvis la stessa cosa va fatta solo per le operazioni che davvero devono essere bloccate, perché un parser completo è costoso da mantenere.

### Esecuzione di codice con chiamate di tool (punto 8)

- Il canale è un socket Unix (o TCP) in `tools/code_execution_rpc.py`. Ogni richiesta deve portare un **token casuale** (`secrets.token_*`), confrontato con `secrets.compare_digest`. Senza token il server fallisce chiuso.
- Il token è passato al figlio tramite la variabile `HERMES_RPC_TOKEN`. Il figlio riceve un ambiente ripulito da `tools/code_execution_env.py`: le variabili con `KEY`, `TOKEN`, `SECRET`, `PASSWORD`, `AUTH`, `COOKIE` e altre vengono eliminate. Solo un elenco di prefissi sicuri passa (`PATH`, `HOME`, `LANG`, ...).
- Le directory di scambio sono create con `umask 077` e permessi 700, per evitare che un altro utente le legga.
- Il limite di chiamate di tool per esecuzione è applicato nel server RPC.
- Il codice viene eseguito **sull'host**, non in un container. Questo è il punto in cui il nostro approccio è più forte: Jarvis non ha accesso all'host dal codice generato, Hermes sì (con le limitazioni descritte).

Lezione: il canale RPC di Hermes è un buon modello per il punto 8 di Jarvis: token per richiesta, ambiente ripulito, limite di chiamate. Il socket andrebbe montato nel container.

### Memoria (punto 6)

Verificato nel sorgente (`tools/memory_tool.py`, `tools/memory_tool_store.py`, `agent/background_review.py`, copia locale letta il 2026-12-18):

- **Snapshot congelato**: `load_from_disk()` costruisce il blocco di prompt una volta per sessione. Le scritture vanno su disco ma non cambiano il prompt in corso. Motivo dichiarato: mantenere la cache del prefisso.
- **Limite**: 2.200 caratteri per `MEMORY.md` e 1.375 per `USER.md`, configurabili (`memory_char_limit`, `user_char_limit`). Una scrittura che supera il limite restituisce un errore; un file già oltre il limite (modificato a mano) viene solo segnalato nel log, senza troncare.
- **Voci**: separate dal delimitatore `\n§\n`. Al caricamento, le voci con pattern di injection sono sostituite nel solo snapshot da un segnaposto `[BLOCKED: …]`.
- **Revisione in background**: il prompt di revisione separa i fatti. Preferenze e dati sulla persona vanno in `USER.md`, fatti sull'ambiente in `MEMORY.md`, un fatto in un solo file. Si salvano solo fatti ancorati a un messaggio o a un risultato di tool.
- Non verificato: il comportamento predefinito del gate di scrittura (`_gate_or_stage`).

**Stato in Jarvis (2026-12-18)**: implementato in `hub/memory.py`, con test in `tests/test_memoria.py` (4 prove).
- Snapshot per sessione: il blocco dei file di memoria si fissa alla prima chiamata della sessione. Le proposte accettate con `/accetta` valgono dalla sessione successiva.
- Duplicati tolti e righe con istruzioni sostituite da `[BLOCCATO: …]` nel prompt. Il file non cambia.
- Log del giorno (`memory_append`): limite di 2.200 caratteri, errore esplicito oltre il limite.
- Limiti di `MEMORY.md` e `USER.md`: già applicati alle proposte in `hub/feedback.py`. Ora anche il caricamento segnala il superamento.
- Regole di instradamento e di fondatezza nelle `RUNTIME_RULES`.
- Differenza voluta: Jarvis non ha il gate di scrittura né la revisione in background. Le scritture restano nelle proposte approvate dall'utente.

## Da fare, in ordine

1. Prototipo di ricerca FTS5 sulle conversazioni di Jarvis, con test su messaggi reali del log.
2. Scrittura atomica con ripristino e confronto con la baseline per le proposte di skill e memoria.
3. Tetto di chiamate per esecuzione e token per il canale RPC, quando si progetta il punto 8.
4. Limite di caratteri per la memoria, con errore esplicito: fatto (vedi "Memoria (punto 6)").

Le scelte di sicurezza restano nostre: esecuzione in container senza rete, approvazione per sessione, file in lettura copiati. Non copiamo l'esecuzione sull'host.
