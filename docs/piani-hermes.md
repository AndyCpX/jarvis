---
type: Proposal
title: Piani di implementazione dagli spunti Hermes
description: Piani dettagliati per ricerca nelle conversazioni, scritture sicure, limite di memoria, regole di scrittura, proposte di skill e canale RPC.
tags: [piano, memoria, skill, ricerca, sicurezza]
---

# Piani di implementazione dagli spunti Hermes

Questo documento traduce gli spunti di [Hermes Agent](hermes-agent.md) in piani eseguibili. Ogni piano dice cosa cambia, dove, come si verifica e cosa resta fuori. I piani vanno validati prima dello sviluppo.

Principio generale: nessuna modifica deve aumentare ciò che il modello può fare senza la conferma dell'utente. Le scritture restano nel workspace, le proposte restano in coda finché l'utente non le accetta.

## Piano 1: ricerca nelle conversazioni (FTS5)

**Obiettivo**: poter chiedere "ne avevamo parlato?" e ricevere i messaggi passati, anche dall'app Flutter.

**Cosa cambia**
- Nuovo modulo `hub/conversazioni.py` con una classe `Conversazioni` che apre `data/conversazioni.db` (SQLite).
- Tabella `messaggi(id, sessione, t, ruolo, testo)` e tabella virtuale FTS5 `messaggi_fts` con tokenizer `unicode61 remove_diacritics 2`, collegata con `content=messaggi`. Il trigger di inserimento mantiene l'indice.
- Cattura dei turni: due callback su `LlmAgent` in `hub/runtime.py`.
  - `before_model_callback` (già esistente, `_comando_callback`): salva il messaggio dell'utente, solo quando è un testo nuovo e non una risposta a un tool.
  - `after_model_callback`: salva la risposta finale del modello, cioè quella senza chiamate a tool.
  Entrambi coprono sia la chat da terminale sia l'app Flutter, perché passano dallo stesso agente.
- Tool `cerca_conversazioni(testo, limite=5)`: ritorna sessione, data, ruolo e frammento (massimo 300 caratteri per risultato).

**Sicurezza della query**: l'input dell'utente non va passato direttamente a `MATCH`. Ogni parola viene messa tra virgolette e le virgolette interne vengono raddoppiate. Una query vuota o solo di simboli restituisce nessun risultato.

**Verifica**
- Test di inserimento e ricerca con accenti (`perché` trova `perche`).
- Test che `"` e `*` nella query non producano errori SQL.
- Test che l'output sia limitato a `limite` e a 300 caratteri per frammento.
- Test end-to-end: due turni in sessioni diverse, ricerca che trova entrambi con la sessione giusta.

**Fuori dal piano**: ricerca semantica, riassunti con il modello, cancellazione automatica. Il database cresce; una regola di conservazione è un passo successivo.

**Rischi**: il database contiene tutto ciò che l'utente dice. Va nella cartella dati, non in quella del workspace, e non va mai esposto via API.

## Piano 2: scritture atomiche e controllo del contenuto

**Obiettivo**: nessuna scrittura lascia un file a metà, e nessuna nota sospetta entra nei file di identità.

**Cosa cambia**
- Nuovo modulo `hub/scritture.py` con:
  - `scrivi_atomico(path, testo)`: scrive in un file temporaneo nella stessa cartella e poi sostituisce l'originale con `os.replace`.
  - `controlla_nota(testo) -> list[str]`: segnala testi che contengono istruzioni dirette al modello (per esempio "ignora le istruzioni precedenti", "sei ora", "nuove regole di sistema"), caratteri invisibili Unicode, blocchi molto lunghi.
- `Feedback.accetta` (`hub/feedback.py`) usa `scrivi_atomico` e rifiuta le note che non passano `controlla_nota`. Anche `memory_append` (`hub/memory.py`) usa la stessa funzione.

**Verifica**
- Test: se la scrittura fallisce a metà (simulata con un'eccezione), il file originale resta intatto e il temporaneo viene rimosso.
- Test: ogni pattern di `controlla_nota` ha un caso che lo attiva e un caso innocuo che non lo attiva.
- Test: `accetta` con una nota sospetta non modifica il file e lascia la proposta in attesa.

**Fuori dal piano**: confronto con una baseline come fa Hermes. Da valutare dopo aver visto quante note vengono segnalate in pratica.

**Nota sui falsi positivi**: il controllo è una regola di sicurezza, non una garanzia. Un testo legittimo che contiene una frase segnalata viene rifiutato; l'utente può riformularlo.

## Piano 3: limite di caratteri per memoria e profilo

**Obiettivo**: `USER.md` e `MEMORY.md` non crescono senza controllo, e chi propone una modifica sa subito se c'è spazio.

**Cosa cambia**
- Limiti configurabili in `config/memoria.json` (nuovo file): `memory_char_limit` (default 2.200) e `user_char_limit` (default 1.375), come in Hermes.
- `Feedback.proponi` controlla che il testo entri nel limite del file, tenendo conto di quanto c'è già. Se non entra, restituisce un errore esplicito che chiede di consolidare, senza creare la proposta.
- `Feedback.accetta` ricontrolla il limite al momento dell'accettazione, perché nel frattempo il file può essere cambiato.
- Il tool `proponi_modifica` restituisce l'errore al modello, che deve riformulare o proporre una sostituzione.

**Verifica**
- Test: proposta che entra nel limite viene creata.
- Test: proposta che supera il limite viene rifiutata con messaggio che contiene "consolida".
- Test: accettazione ricontrolla il limite dopo una modifica nel frattempo.

**Fuori dal piano**: la sostituzione automatica di voci. Per ora la consolidazione la fa l'utente o l'agente con una nuova proposta.

**Decisione da validare**: i valori di Hermes sono pensati per modelli piccoli. Con `gpt-oss:120b` potremmo alzarli. Proposta: partire con i valori di Hermes e alzarli solo se l'utente li trova troppo stretti.

## Piano 4: regola "lezioni, non log"

**Obiettivo**: la memoria contiene fatti durevoli scritti in una frase, senza date, episodi o citazioni.

**Cosa cambia**
- Una riga nelle regole di sistema (`RUNTIME_RULES` in `hub/memory.py`): quando si propone una modifica a `USER.md` o `MEMORY.md`, scrivere un fatto durevole in una frase, senza date, episodi o citazioni.
- `Feedback.proponi` rifiuta testi di più di 300 caratteri, con il messaggio "scrivi un fatto durevole in una frase".

**Verifica**
- Test: le regole di sistema contengono la riga.
- Test: testo di oltre 300 caratteri rifiutato; testo breve accettato.

**Fuori dal piano**: il controllo automatico del contenuto come fa il giudice di Hermes. La regola è affidata al modello e al limite di lunghezza.

## Piano 5: proposte di skill approvate dall'utente

**Obiettivo**: dopo un compito riuscito, l'agente può proporre una procedura riutilizzabile; la scrive solo dopo conferma.

**Cosa cambia**
- Tool `proponi_skill(nome, descrizione, contenuto)` in un nuovo modulo `hub/skill_proposte.py`. Il contenuto è un `SKILL.md` completo.
- Le proposte vanno in `data/skill_proposte/<id>.md`, con stato in attesa.
- Validazione prima di proporre: nome in minuscole e trattini, massimo 64 caratteri; descrizione presente e massimo 1.024 caratteri; contenuto non oltre 100.000 caratteri; frontmatter con `name` e `description` coerenti con i valori dichiarati; `controlla_nota` (Piano 2) sul contenuto.
- Comandi di chat: `/skill-pendenti`, `/skill-accetta <id>`, `/skill-rifiuta <id>`. Nomi separati da `/accetta`, che riguarda le note di profilo.
- Accettazione: scrittura atomica in `workspace/skills/<nome>/SKILL.md`, a condizione che la cartella non esista già. Se esiste, la proposta resta in attesa con l'errore.
- `workspace/skills` va aggiunta a `skill_dirs` nel catalogo, così le skill approvate sono caricate dal sistema esistente.

**Verifica**
- Test di validazione: nome non valido, descrizione mancante, contenuto troppo lungo, frontmatter incoerente.
- Test: proposta valida in attesa; accettazione crea la cartella; accettazione di un nome già esistente non sovrascrive.
- Test: la skill accettata compare in `catalog.skills()`.

**Fuori dal piano**: aggiornamento di skill esistenti e cancellazione. Solo creazione per ora.

**Rischi**: una skill approvata è istruzione per il modello. Per questo il contenuto passa lo stesso controllo delle note, e l'approvazione è sempre manuale.

## Piano 6: tetto di chiamate e token per il canale RPC

**Stato**: progettato, non implementato.

**Motivo**: richiede che lo script possa chiamare i tool di Jarvis. Questo significa un socket montato nel container, che oggi non c'è. Il container è senza rete; un socket Unix montato è una nuova superficie d'attacco, da valutare prima.

**Prerequisiti**
- Misure del banco di valutazione con il modello: se gli script riescono già a portare a termine i compiti senza chiamate di tool, il beneficio è minore.
- Decisione sul canale: socket Unix montato in sola scrittura, oppure file di richiesta e risposta in una cartella montata.

**Progetto, da validare**
- Un token casuale per ogni esecuzione, passato come variabile d'ambiente del container, confrontato in tempo costante.
- Limite di 50 chiamate per esecuzione, applicato dal lato hub.
- Solo i tool su una lista consentita; `esegui_codice` non può chiamare se stesso.
- Ogni chiamata registrata nel registro delle esecuzioni.


## Stato e validazione

Validazione: un architetto (agente di progettazione) ha letto i piani e il codice. Verdetti: piani 1–4 approvati con modifiche, piano 5 e piano 6 da rivedere. Le correzioni sono applicate nel codice o nel piano come indicato sotto.

| Piano | Verdetto | Stato | Correzioni applicate |
|---|---|---|---|
| 1 Ricerca conversazioni | con modifiche | sviluppato, 7 prove | Il messaggio dell'utente si salva in `before_agent_callback` (una volta per turno), non in `before_model_callback` che si ripete con i tool. Il canale AG-UI passa dall'agente, quindi è coperto. Esclusi i comandi `/`. Connessioni SQLite chiuse ad ogni uso. |
| 2 Scritture atomiche | con modifiche | sviluppato, 12 prove (con piano 3–4) | Lock condiviso `LOCK_FILE` attorno a lettura e scrittura in `accetta` e `memory_append`. Normalizzazione NFKC e rimozione dei caratteri invisibili prima dei controlli. `memory_append` restituisce errore se la nota è rifiutata. |
| 3 Limiti memoria | con modifiche | sviluppato | Limiti in `config/memoria.json` (default 1.375 e 2.200). Il calcolo include la riga che `accetta` scrive. Nell'accettazione il limite si ricontrolla. Resta fuori: `memory/AAAA-MM-GG.md`, che non ha limite. |
| 4 Regola lezioni | con modifiche | sviluppato | Il suffisso `(aggiunto AAAA-MM-GG)` lo aggiunge il codice: la regola vale per il testo del modello, non per il file. Il test verifica il testo della regola, non il comportamento del modello. |
| 5 Skill approvate | da rivedere | sviluppato, 8 prove | Comandi in `Hub.comando` (`/skill-pendenti`, `/skill-accetta`, `/skill-rifiuta`), così arrivano anche all'app. Frontmatter generato dal codice. Nome validato con regex. Limite 8.000 caratteri. Cartella creata con `exist_ok=False`. Collisione controllata anche sulle skill di sistema. Destinazione `skills/` (già in `skill_dirs`) invece di `workspace/skills`. |
| 6 Canale RPC | da rivedere | solo progetto | Non implementato. Le richieste dello script dovranno passare da `gated()` e dall'attivazione per sessione. Socket Unix sostituito da un canale a file. Token `hmac.compare_digest` valido per una sola esecuzione. Limite di 50 chiamate. Da decidere dopo le misure del banco. |

Punti aperti dal verdetto, non ancora risolti:
- Il piano 2 non prevede la scansione per regole più ampie (sinonimi, lingue diverse): i controlli restano un filtro, non una garanzia.
- Il piano 5 non gestisce l'aggiornamento o la cancellazione di skill: solo la creazione.
- L'app Flutter non può ancora accettare le note di profilo (`/accetta` esiste solo nel terminale). I comandi delle skill sono in `Hub.comando`, quindi funzionano anche da app.

## Ordine di sviluppo

1. Piano 2 (scritture atomiche e controllo): è la base per i piani 3 e 5.
2. Piano 3 (limite di memoria) e Piano 4 (regola): sono piccoli e si appoggiano al Piano 2.
3. Piano 1 (ricerca nelle conversazioni): è indipendente e più grande.
4. Piano 5 (skill): dipende dal Piano 2.
5. Piano 6: rimandato, con le decisioni sopra.
