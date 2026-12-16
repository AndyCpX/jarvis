# Cronologia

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
