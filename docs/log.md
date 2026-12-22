# Cronologia

- 2026-12-21: consolidamento della memoria come proposte. `memoria_recente` (sola lettura, 7 giorni di default, massimo 14 giorni e 200 righe) in `hub/memory.py`. `hub/consolidamento.py` contiene l'istruzione per un compito pianificato di tipo agente, che propone fatti stabili con `proponi_modifica`: nessuna scrittura diretta, approvazione con `/accetta`. `hub/feedback.py`: una proposta identica già in coda non viene duplicata, e una voce già presente nel file viene rifiutata. Test: `tests/test_consolidamento.py` 4 prove, passano. `tests/test_memoria.py` aggiornato alla nuova firma di `make_memory_tools`. Il compito pianificato non è ancora creato. Nessun commit.

- 2026-12-21: `memory_search` usa un indice FTS5 (`hub/memoria_indice.py`, `data/memoria_indice.db`) su `MEMORY.md` e sui log giornalieri. Ricerca per parole con prefisso ("temperat" trova "temperatura"), query mai interpretata come sintassi FTS5, aggiornamento incrementale a ogni ricerca. `hub/memory.py` e `hub/runtime.py` collegano l'indice. Test: `tests/test_memoria_indice.py` 4 prove, passano. Nessun commit. Dettagli in `docs/agente-e-memoria.md`.

- 2026-12-21: canale Telegram con webhook su `main_api`: `hub/telegram.py` (verifica del segreto, allowlist sul proprietario, risposta 200 immediata con elaborazione in background, deduplica per `update_id`, un turno per chat, divisione dei messaggi lunghi). `hub/notify.py` usa lo stesso client. Registrazione del webhook all'avvio di `main_api`. Tunnel Cloudflare in sviluppo (`cloudflared` 2026.12.2 in `C:\Tools\cloudflared`, fuori dal progetto), con regola per il solo percorso `/telegram/webhook`. Test: `tests/test_telegram.py` 11 prove, passano insieme a `test_offline`, `test_agui`, `test_voce`, `test_comandi`. Non ancora provato con un bot e un tunnel reali. Nessun commit. Dettagli in `docs/telegram.md`.

- 2026-12-21: `workspace/TOOLS.md`: istruzioni per temperatura in casa (sensore `unavailable`: usa un'entità `climate` con `current_temperature`, senza inventare nomi) e per l'ora (niente `esegui_codice`, nessuna conferma; il tool dedicato `ora_corrente` non esiste ancora). Nessun commit.

- 2026-12-21: `config/extensions.json`: rimosso il server MCP `email`. Il gateway email non è ancora deployato, quindi ogni sessione MCP falliva con `Error on session runner task` (`google/adk/tools/mcp_tool/session_context.py`). Il server `casa` non cambia. Per riattivare la posta: ripristinare la voce quando il gateway è nel cluster.

- 2026-12-21: `workspace/TOOLS.md`: chiarito che `casa_ha_get_state` esiste, mentre `casa_ha_get_overview` no. Il modello inventa nomi di tool e i log mostrano `Tool ... not found` e `Error on session runner task`. I tool `casa_` diventano disponibili dopo `enable_capability`, dalla richiesta successiva. Copia aggiornata anche nel pod. Nessun commit.

- 2026-12-21: nel repository `jarvis-deploy` (branch `feature/kubernetes-hosting`) i segreti si creano a mano con `kubectl`, come deciso dall'utente. Rimossi i manifest External Secrets e il ServiceAccount `eso-reader`; `docs/kubernetes.md` aggiornato. Nessun commit.

- 2026-12-21: branch `feature/kubernetes-hosting` (Jarvis) e branch omonimo in `jarvis-deploy`, nessun commit. Verificato in sola lettura il cluster MicroK8s: External Secrets + OpenBao, cert-manager, Gateway Envoy `public`, Argo CD. Nel repository di deploy i segreti passano da External Secrets (`SecretStore` `secrets`, `ExternalSecret` per `jarvis-secrets` e `gateway-email-secrets`), come in `memoriamo`. Elencati in `docs/kubernetes.md` i punti ancora aperti (accesso, esecuzione di codice, bridge WhatsApp, backup, Argo CD).

- 2026-12-21: `workspace/AGENTS.md`: regola per riepiloghi e risposte che dipendono dalla storia. L'agente cerca con `cerca_conversazioni` e `memory_search` prima di collegare un fatto a una preferenza, cita la fonte e non inventa collegamenti. Descritta in `docs/agente-e-memoria.md`. Nessun test codice: è un file di istruzioni.

- 2026-12-18: immagine Docker costruita in locale (`jarvis:locale`, Docker Desktop). Trovato e corretto: `requirements.txt` non aveva `google-adk[extensions]`, senza il quale l'import di LiteLLM fallisce nel container; ora ADK è fissato a 2.16.1. Verifiche nel container: utente 10001, nessun segreto nell'immagine, `main_api` importa, gateway con Bearer e segreto di conferma, seme del workspace senza sovrascritture. Il workflow su GitHub non è ancora provato.

- 2026-12-18: deploy su Kubernetes con Argo CD. Nel repository Jarvis: `Dockerfile` e `.dockerignore` (un'immagine per Jarvis e gateway email), workflow `.github/workflows/immagine.yml` (tag sha su GHCR). `config/extensions.json`: URL del server `casa` ora da `CASA_MCP_URL` (il segreto non finisce nell'immagine); URL del gateway da `EMAIL_GATEWAY_MCP_URL` con default locale. `hub/catalog.py`: `${VAR:-default}` per URL e header. Nuovo repository `C:\Projects\AI\jarvis-deploy`: base kustomize, overlay `home`, Application Argo CD, README con segreti e bootstrap. Validato con `kubectl kustomize`. Non costruito e non applicato al cluster: il daemon Docker non era attivo. Il server `casa` locale richiede ora `CASA_MCP_URL` nell'ambiente.

- 2026-12-18: gateway email, fase 3 (codice): `mail_prepara_invio` crea solo bozze; invio solo con conferma dell'utente via `/invio-accetta <id> <prefisso>` (rotte HTTP con segreto proprio, richiesta monouso, scadenza 10 minuti, hash che blocca il contenuto alterato). Jarvis: `hub/invio_email.py` e comandi `/invio-*` in `hub/runtime.py`. Prove: gateway 24, invio Jarvis 6, comandi e offline passano. Non verificato con un account Microsoft reale. Dettagli in `docs/gateway-email.md`.

- 2026-12-18: gateway email, fase 2 (preparazione): profilo `outlook-aziendale` con tenant da `AZURE_TENANT_OUTLOOK_AZIENDALE`; i profili con variabili mancanti restano spenti senza bloccare gli altri. Test: `tests/test_gateway_email.py` 14 prove. Bloccata dal tenant di lavoro, dal client id Azure e dal consenso IT, non ancora ricevuti.

- 2026-12-18: gateway email, fase 1 (parte di codice): `gateway_email/` con profilo `outlook-personale` in sola lettura, device code, token Graph con refresh ruotato, tool MCP `profili_elenca`, `mail_elenca`, `mail_leggi`, Bearer obbligatorio, audit senza contenuti. Test: `tests/test_gateway_email.py` 11 prove con Graph finto. Non deployato e non collegato a `config/extensions.json`: mancano client id Azure e prova con account reale. Dettagli in `docs/gateway-email.md`.
- 2026-12-18: gateway email collegato a Jarvis come server MCP `email` in `config/extensions.json`, con Bearer da `EMAIL_GATEWAY_TOKEN`. `workspace/TOOLS.md` aggiornato. Verificato in locale: con token giusto i tool si caricano, senza token o con token sbagliato il server viene scartato senza bloccare Jarvis. Il server `casa` non è cambiato.

- 2026-12-18: gateway email, fase 0: `hub/catalog.py` accetta `headers` per i server MCP HTTP, con `${VAR}` letta dall'ambiente; variabile mancante = errore esplicito. Piano approvato in `docs/gateway-email.md`. Test: `tests/test_catalog_headers.py` 5 prove, tutte le suite passano. Il server `casa` non è stato cambiato: serve prima decidere come portarlo su header senza mostrare il segreto in chat.

- 2026-12-18: proposta di progetto per Kubernetes in casa (`docs/kubernetes.md`): stato su volume con una sola replica, credenziali in Secret, esecuzione di codice da decidere, callback OAuth pubblico e resto dietro VPN. Nessun manifest scritto. Decisioni aperte: esecuzione di codice, Gmail, accesso esterno, dominio, backup.

- 2026-12-18: memoria in stile Hermes (letto il sorgente in locale): snapshot fissato per sessione, duplicati tolti, righe con istruzioni bloccate nel prompt senza toccare il file, limite di 2.200 caratteri per il log del giorno con errore esplicito, regole di instradamento e di fondatezza. Placeholder di `MEMORY.md` corretto: il consolidamento non esisteva. Test: `tests/test_memoria.py` 4 prove, tutte le suite passano. Dettagli in `docs/hermes-agent.md`.

- 2026-12-17: bridge WhatsApp su Node 22.24.0 (`C:\Tools\node22`, fuori dal PATH), al posto di Node 24. Motivo: con Node 24 la sessione non si salvava (`session_checkpoint_save_failed`, `INCOMPLETE_NATIVE_IDENTITY`) e il QR tornava a ogni riavvio. Dipendenze reinstallate, filtro 9 prove passate. Da verificare: riavvio con sessione ripristinata senza QR. Vedi `docs/whatsapp-bridge.md`.

- 2026-12-17: bridge WhatsApp incluso anche i messaggi inviati dall'utente (`mio: true`, `da: me`), singoli e di gruppo, per avere il contesto degli accordi. Filtro: 9 prove, tutte passate.

- 2026-12-17: bridge WhatsApp esteso ai gruppi su richiesta dell'utente (non alle community, che il pacchetto non distingue). Ogni riga indica chat singola o gruppo, con il nome del gruppo. Tool `cerca_messaggi_whatsapp` mostra il gruppo. Test: filtro 8 prove, archivio 9 prove.

- 2026-12-17: tool `cerca_messaggi_whatsapp` in Jarvis (`hub/whatsapp_archivio.py`): sola lettura sull'archivio del bridge, risultati limitati e marcati come dati di terzi. Test: `tests/test_whatsapp_archivio.py` 9 prove. Suite impegni, comandi, offline, proposte e scritture passano.

- 2026-12-17: bridge WhatsApp in sola ricezione in `C:\Projects\AI\jarvis-whatsapp` (fuori da Jarvis): `@open-wa/wa-automate` 5.15.2, solo chat singole, archivio JSONL in `data/whatsapp/inbox.jsonl`, nessuna funzione di invio. Filtro testato con 7 prove. Non collegato a un numero. Vedi `docs/whatsapp-bridge.md`.

- 2026-12-17: pianificazioni una tantum (`data` AAAA-MM-GG, `DateTrigger`, uscita dall'elenco dopo lo scatto, stato `scaduta` al riavvio oltre 30 minuti) e proposte di impegni (`hub/impegni.py`, `proponi_impegno`, `/impegni-pendenti`, `/impegno-accetta`, `/impegno-rifiuta`). Nessun impegno viene programmato senza conferma. Test: `tests/test_impegni.py` 10 prove; tutte le suite di test passano. Non ancora: archivio dei messaggi, estrazione da WhatsApp, embedding.

- 2026-12-17: server MCP Home Assistant collegato come `casa` in `config/extensions.json` (tool `casa_ha_search`, `casa_ha_call_service`). Il prefisso del nome del server si somma a quello del tool: per questo il nome è `casa`, non `ha`. Regola sullo stato in `workspace/TOOLS.md`.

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
