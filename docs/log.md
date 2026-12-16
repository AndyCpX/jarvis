# Cronologia

- 2026-12-16: spunti Hermes sviluppati: ricerca conversazioni FTS5 (`hub/conversazioni.py`), scritture atomiche con lock e controllo (`hub/scritture.py`), limiti di memoria in `config/memoria.json`, regola per le note, proposte di skill approvate (`hub/skill_proposte.py`). Piano 6 (canale RPC) solo progettato. Test: conversazioni 7, scritture 12, skill 8.

- 2026-12-16: nuovo concetto `docs/hermes-agent.md`: analisi di Hermes Agent dalla documentazione (non dal sorgente), con 8 spunti per Jarvis e priorità. Analisi del codice aggiunta: FTS5 con due indici, skill con scrittura atomica e ripristino, blocklist come parser shell, canale RPC con token.

- 2026-12-16: esecuzione di codice, architettura v2: permesso per sessione con scadenza e anteprima, file in ingresso copiati, registro JSONL, `scripts/banco_codice.py` con 5 compiti (riferimento 5/5 nella sandbox reale). Test: `tests/test_esecuzione.py` 11 prove, `tests/test_comandi.py` 5 prove. Da fare: misura con il modello e pulsante di approvazione nell'app Flutter.

- 2026-12-16: esecuzione di codice, prova con l'agente reale: `/approva` nella chat dell'app era testo per il modello, che inventava nuovi id. Ora i comandi di approvazione (`/approva`, `/annulla`, `/pendenti`, `/revoca`) sono intercettati prima del modello in `hub/runtime.py`, quindi valgono in chat e in app. Prova: `tests/test_comandi.py` (5 prove).

- 2026-12-16: esecuzione di codice, fase 4: `esegui_codice` registrato nell'agente (`hub/runtime.py`), `/revoca` attivo. Verificati: schema del tool, blocco senza approvazione, test. Da fare: test dell'agente reale con il modello.

- 2026-12-16: esecuzione di codice, permesso di sessione: approvazione una volta, poi fino a 5 esecuzioni senza coda; `/revoca` nel terminale. `hub/esecuzione.py` riscritto, 7 prove con runner finto, verifica end-to-end con Docker. Il permesso è per processo, da legare alla sessione prima dell'app Flutter.

- 2026-12-16: `scripts/test_codice_csv.py`, test di scrittura di codice: il modello deve scrivere uno script che somma un CSV e impagina il risultato. Banco verificato con uno script di riferimento (6/6). Test con il modello gpt-oss:120b eseguito: 6/6 controlli superati (report in `logs/test-codice-csv/20261216-203937/`). Una sola esecuzione, con temperatura 0: non ancora una misura statistica.

- 2026-12-16: esecuzione di codice, fase 3 sul branch `feature/esecuzione-codice`: `hub/esecuzione.py` con tool marcato `requires_approval`, coda di approvazione esistente, comando `/annulla` nel terminale, `tests/test_esecuzione.py` (6 prove, runner finto).

- 2026-12-16: esecuzione di codice, fasi 1 e 2 sul branch `feature/esecuzione-codice`: decisioni registrate, `hub/sandbox.py` con container isolato e `tests/test_sandbox.py` (7 prove, incluse quelle con Docker). Immagine `python:3.12-slim` scaricata.

- 2026-12-16: branch `feature/esecuzione-codice` creato; piano di sviluppo dell'esecuzione di codice in `docs/esecuzione-codice.md` (fasi, parametri del container, test, rischi). Nessun codice ancora scritto.

- 2026-12-16: `docs/esecuzione-codice.md` come proposta: opzioni di isolamento, regole di approvazione e fasi di attuazione. Non implementato.

- 2026-12-16: `docs/contatto-e-miglioramento.md` con i modi di contattare l'utente, i tre livelli di miglioramento con approvazione e le lacune di valutazione.

- 2026-12-16: controller dell'avatar in Flutter (`AvatarController`, mapping `statoDaEvento` da eventi AG-UI). Analisi e 8 test passano; build Windows riuscita.

- 2026-12-16: state machine dell'avatar in Rive con view model `Jarvis.stato` e sette stati (`idle`, `pensiero`, `parla`, `lavoro`, `ascolto`, `attesa`, `errore`). Verifica con screenshot per ogni stato.

- 2026-12-16: widget dell'avatar Rive in chat nell'app Flutter (`AvatarPanel`, pacchetto `rive` 0.14.11). Analisi statica e test di unità passati. Libreria nativa `rive_native` installata. Build Windows debug riuscita dopo l'attivazione della modalità sviluppatore.

- 2026-12-16: primo prototipo dell'avatar astronauta in Rive (forme a mano, animazione di galleggiamento). Verifica senza errori, screenshot in `avatar/jarvis-base/build/`. Generato `jarvis-base.riv` con `rive . --publish` (con filigrana del piano attuale).

- 2026-12-16: installato il CLI Rive 1.15.0 e creato il progetto `avatar/jarvis-base/`, verificato senza file `.riv` (in attesa di accesso all'account Rive).

- 2026-12-16: `docs/avatar.md` con le decisioni sull'avatar dinamico, simpatico e ridefinibile (nessuna modifica al codice).
- 2026-12-16: `docs/voce-esp32.md` con la sezione sul client vocale nell'app Flutter.
- 2026-12-16: `CLAUDE.md` con contesto, regole di aggiornamento della documentazione, sicurezza e test.
- 2026-12-16: documentazione in formato OKF v0.3.
- 2026-12-16: endpoint voce `/voce` con componenti sostituibili e test offline (non ancora committato).
- 2026-12-16: regola per la risposta breve sul meteo (commit `da4ab77`).
- 2026-12-16: endpoint AG-UI `/agui`, server `main_api.py`, regola sui valori dei tool (commit `7e24f0a`).
- 2026-12-16: configurazione provider e modelli da `config/agents.json` (commit `eea24ff`).
