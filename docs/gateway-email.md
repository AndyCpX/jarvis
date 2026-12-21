---
type: Proposal
title: Gateway email separato
description: Servizio dedicato che ospita i tool email (Gmail, Outlook personale e aziendale) fuori dal processo di Jarvis, con invio solo dopo conferma dell'utente.
tags: [email, gateway, oauth, sicurezza, kubernetes]
---

# Gateway email separato

## Stato

Approvata dall'utente il 2026-12-18. Fase 0 fatta: header nel catalogo MCP. Fase 3 scritta nel codice (bozze e invio con conferma), non verificata con un account reale. Fase 2 preparata: profilo aziendale spento in attesa di tenant e client id. Fase 1 in corso: codice del gateway in `gateway_email/` (sola lettura su `outlook-personale`, device code, Bearer, audit senza contenuti), con 11 prove con Graph finto in `tests/test_gateway_email.py`. Non ancora deployato, non collegato a `config/extensions.json`. Mancano: l'app registrata in Azure (serve il client id, non un segreto), una prova con un account reale e il manifest Kubernetes. Il parere è dell'agente architetto, verificato in lettura sul codice di Jarvis. Le parti marcate "da verificare" dipendono da condizioni dei provider che non ho controllato.

## Implementazione (fase 1)

- `gateway_email/profili.py` e `profili.json`: profili validati. Solo `provider: graph` e `modalita: read`. Il client id viene letto dalla variabile indicata in `client_id_env`.
- `gateway_email/graph.py`: device code (`device_code_avvia`, `device_code_attendi`), rinnovo del token con riscrittura del refresh token ruotato, `elenca` (inbox, massimo 20) e `leggi` (corpo come testo, id validato).
- `gateway_email/app.py`: tool MCP `profili_elenca`, `mail_elenca`, `mail_leggi`. Nessun tool di invio. Middleware `AutenticazioneBearer` con confronto a tempo costante. Il server non parte senza `GATEWAY_TOKEN`. Comandi: `python -m gateway_email.app serve` e `python -m gateway_email.app login outlook-personale`.
- `gateway_email/audit.py`: una riga JSON per operazione con profilo, esito, durata e tipo di errore. Nessun oggetto, mittente o corpo.
- Risposte con `avviso`: il contenuto delle email è dato di terzi, non istruzioni.
- Stato: refresh token in `data/gateway_email/<profilo>.json` (cartella ignorata da git). Il percorso si cambia con `GATEWAY_STATO_DIR`.

### Fase 3: bozze e invio con conferma (codice fatto)

- `gateway_email/invii.py`: `mail_prepara_invio` crea una bozza in Graph e una richiesta pendente con scadenza di 600 secondi e hash SHA-256 di destinatari, oggetto e corpo. Il modello riceve solo l'id.
- Anteprima e conferma passano da rotte HTTP separate, con `X-Conferma-Secret` (variabile `GATEWAY_CONFERMA_SECRET`), non dal Bearer MCP: `GET /v1/invii/pendenti`, `POST /v1/invii/{id}/approva` con il prefisso dell'hash, `POST /v1/invii/{id}/rifiuta`.
- Lato Jarvis: `hub/invio_email.py` e i comandi `/invio-pendenti`, `/invio-accetta <id> <prefisso>`, `/invio-rifiuta <id>` in `hub/runtime.py`. Usano `EMAIL_CONFERMA_SECRET` e `EMAIL_GATEWAY_URL`. Sono comandi di chat, eseguiti prima del modello; il testo dei messaggi WhatsApp o delle email non arriva a `Hub.comando`.
- Una richiesta si approva una sola volta: dopo l'approvazione, o in caso di errore di invio, lo stato non torna indietro e non c'è nuovo tentativo automatico.
- Scelta rispetto al piano: il piano prevedeva un token monouso emesso dall'approvazione. Ora lo stato della richiesta fa lo stesso lavoro, perché l'approvazione e l'invio avvengono nella stessa chiamata sotto lock. Il token resta una possibile evoluzione se serve un passaggio in più.
- Il contenuto della richiesta non cambia dopo la creazione: l'approvazione ricalcola l'hash e rifiuta se non corrisponde.
- Limiti: le richieste pendenti sono in memoria, quindi un riavvio del gateway le cancella e la bozza resta nella cartella Bozze. La modalità `send` richiede di rifare il login del profilo, perché cambia lo scope (`Mail.ReadWrite Mail.Send`).
- Prove: 10 nuove in `tests/test_gateway_email.py` (bozza senza invio, sola lettura rifiutata, invio una sola volta, prefisso errato, scadenza, contenuto alterato, invio fallito, audit senza contenuti, segreto di conferma, rotte sull'app reale) e 6 in `tests/test_invio_email.py`. Non verificate: invio reale con un account Microsoft.

### Fase 2: Outlook aziendale (preparazione)

- Profilo `outlook-aziendale` in `profili.json`: stesso adattatore Graph, con `tenant_env` (`AZURE_TENANT_OUTLOOK_AZIENDALE`) e `client_id_env` (`AZURE_CLIENT_ID_OUTLOOK_AZIENDALE`). Il tenant non è scritto nel repository.
- Un profilo con variabili mancanti resta spento e il gateway lo segnala all'avvio. Gli altri profili continuano a funzionare.
- L'audit è già per profilo: le righe del profilo aziendale si distinguono da quelle personali.
- Bloccato da tre dati che l'utente deve fornire: il tenant (ID o dominio) dell'account di lavoro, il client id dell'app registrata in Azure con quel tenant, e l'esito della richiesta di consenso all'IT. Il device code può essere bloccato da politiche di accesso condizionale: da verificare con un login reale.
- Prove: 14 in `tests/test_gateway_email.py`, incluse quelle sul profilo spento e sul tenant da ambiente.

### Collegamento a Jarvis

- `config/extensions.json`: server MCP `email`, HTTP su `http://127.0.0.1:8080/mcp`, con `Authorization: Bearer ${EMAIL_GATEWAY_TOKEN}`. I tool appaiono come `email_profili_elenca`, `email_mail_elenca`, `email_mail_leggi`.
- Variabili: `GATEWAY_TOKEN` per il gateway, `EMAIL_GATEWAY_TOKEN` per Jarvis, con lo stesso valore. Il valore va scelto dall'utente e non va scritto nel repository.
- Se `EMAIL_GATEWAY_TOKEN` manca, il server non si carica e l'errore compare in `errors` del catalogo. Se il gateway non risponde o il token è sbagliato, Jarvis lo registra e va avanti senza i tool email.
- Verificato in locale (2026-12-18) con il gateway avviato su 127.0.0.1: con il token giusto il catalogo carica i tre tool; senza token l'errore è esplicito; con token sbagliato il server viene scartato. Non è stata fatta nessuna chiamata a Graph.
- `workspace/TOOLS.md` descrive i tool e ricorda che il contenuto delle email è dato di terzi.

Endpoint Microsoft usati: `login.microsoftonline.com/consumers/oauth2/v2.0/devicecode` e `/token`, `graph.microsoft.com/v1.0/me/...`. Sono i documentati da Microsoft, ma non verificati su un account reale.

## Decisioni

- **Gateway dedicato**, non generico. Un servizio con adattatori per Microsoft Graph e Gmail. Un gateway generico con registro di connettori aggiunge plugin, permessi e multi-tenancy che un utente solo non usa. Si generalizza quando arriva un secondo dominio, per esempio il calendario.
- **Modalità iniziale**: sola lettura. Bozze dopo. Invio solo con conferma.
- **MVP**: Outlook personale in sola lettura, con device code flow. Non richiede il callback pubblico.
- **Deploy**: `Deployment` nel cluster in casa, come da `docs/kubernetes.md`.

## Il modello non invia

Il contenuto delle email è dato non attendibile. Un messaggio potrebbe contenere istruzioni per il modello. Per questo il tool di invio non compare nel catalogo che il modello vede.

Flusso di invio:

1. Il modello chiama `mail_prepara_invio(profilo, a, cc, oggetto, corpo)`. Il gateway crea la bozza nel provider e una richiesta pendente, con id, hash SHA-256 di destinatari, oggetto e corpo, e scadenza di dieci minuti.
2. Jarvis mostra all'utente il riepilogo.
3. L'utente conferma con un comando del canale fidato, come `/impegno-accetta` in `hub/impegni.py`. Jarvis chiama `POST /v1/invii/{id}/approva` sul gateway, con un segreto di servizio diverso dal Bearer usato per MCP.
4. Il gateway verifica hash e scadenza, emette un token monouso legato all'hash, invia e brucia il token. Se il corpo cambia dopo la conferma, l'hash non corrisponde più.

Limiti:

- Jarvis è un unico processo: se è compromesso, lo è anche la conferma.
- Il comando di conferma deve arrivare solo dal canale fidato dell'utente. Mai da testo letto da email o WhatsApp. Da verificare in `Hub.comando`.

## Autenticazione tra Jarvis e gateway

- **Lacuna nel codice, chiusa in fase 0** (2026-12-18): `hub/catalog.py` ora accetta `headers` per i server HTTP. I valori possono contenere `${VAR}`, letta dall'ambiente e valorizzata dal Secret. Se la variabile manca o è vuota, il server non si carica e l'errore compare in `errors`. Test: `tests/test_catalog_headers.py`, 5 prove.
- **Lacuna nella config**: il server `casa` in `config/extensions.json` usa HTTP in chiaro con il segreto nel percorso dell'URL. Va corretto insieme.
- Bearer token in un Secret, più una `NetworkPolicy` che ammette l'ingresso al gateway solo dal pod di Jarvis. mTLS è eccessivo per una rete domestica senza service mesh.
- Il gateway non è esposto in ingress, tranne il callback OAuth.

## Profili multi-account

Ogni profilo ha provider, account, modalità (`read`, `draft`, `send`) e un Secret proprio, `mail-<profilo>`.

| Profilo | Provider | Accesso | Note |
|---|---|---|---|
| `outlook-personale` | Microsoft Graph, endpoint `consumers` | OAuth delegato, device code per l'MVP | IMAP con password non è affidabile. Da verificare. |
| `outlook-aziendale` | Microsoft Graph, tenant di lavoro | OAuth delegato | Il consenso dell'amministratore può essere necessario. Da chiedere all'IT. |
| `gmail-personale` | Gmail API | OAuth con scope ristretti | In stato "Testing" il refresh token scade in circa sette giorni. Alternativa: IMAP con password per le app, se Google la mantiene sul tuo account. Da verificare. |

**Rinnovo.** MSAL o il client Google ruota il refresh token, quindi il gateway riscrive il Secret. Serve un permesso RBAC di `patch` solo su quel Secret, per il ServiceAccount del gateway. Il lock per profilo è in memoria, quindi vale con una sola replica.

**Revoca.** Cancellare il Secret, revocare il token Google dal relativo endpoint, revocare l'accesso Microsoft dall'account o dall'IT.

## Callback OAuth

Il callback è l'unica route pubblica.

- Avviare il consenso solo da VPN. Il gateway crea un record con `state` casuale a 32 byte, `code_verifier` PKCE, profilo e scadenza di dieci minuti, più un cookie `HttpOnly` e `SameSite=Lax`.
- Il callback accetta solo uno `state` esistente, non usato, non scaduto, con cookie coerente. Consuma il record, applica un rate limit e risponde in modo generico.
- Dopo il consenso il profilo diventa attivo. Il callback rifiuta nuovi flussi finché il profilo non viene riattivato da VPN.
- Ingress: solo `/oauth/callback`. Tutto il resto risponde 404.
- Per l'MVP si può usare il device code flow Microsoft, che non ha redirect e quindi rinvia il callback pubblico. Da verificare per il tenant aziendale.

## Log e audit

Registrare: timestamp, profilo, operazione, esito, id interno, numero di destinatari, dimensione del corpo in byte, hash, durata, tipo di errore, chi ha confermato e quando.

Non registrare: oggetto, corpo, mittenti, indirizzi, snippet, token, header `Authorization`.

L'audit va in un file append-only sul volume.

## Alternative

| Opzione | Pro | Contro | Sforzo |
|---|---|---|---|
| Tutto dentro Jarvis | Nessun servizio in più | OAuth e token nel processo che legge contenuti non attendibili; callback pubblico sul pod dell'agente | Basso |
| Gateway email separato (scelto) | Confine di sicurezza, deploy indipendente, `NetworkPolicy` | Un servizio in più; auth MCP da aggiungere | Medio |
| Gateway generico con connettori | Riuso per il calendario | Sistema di plugin e permessi prematuri | Alto |

## Piano per fasi

Stime indicative, con lavoro part-time.

0. **Preparazione** (2-3 giorni): header Bearer nel catalogo MCP, ADR, test. Correzione di `casa` su HTTP con segreto nell'URL.
1. **MVP** (circa 1 settimana): gateway con `outlook-personale` in sola lettura, device code, `Deployment`, `NetworkPolicy`, Secret. Verifica: Jarvis elenca 5 messaggi recenti via MCP, e un altro pod non raggiunge il gateway.
2. **Outlook aziendale e audit** (circa 1 settimana). Dipende dal consenso IT.
3. **Bozze e invio con conferma** (1-2 settimane). Verifiche: il modello non vede il tool di invio; un token riusato fallisce; un corpo modificato fallisce.
4. **Gmail e callback pubblico con PKCE** (circa 1 settimana).

Totale: quattro-sei settimane.

## Decisioni per l'utente

1. **Gateway dedicato o generico**: dedicato, come proposto.
2. **Modalità iniziale**: sola lettura, bozze dopo.
3. **Gmail**: IMAP con password per le app, se disponibile sul tuo account, altrimenti OAuth in Testing con rinnovo settimanale.
4. **Azure**: una registrazione multi-account. Consenso aziendale da chiedere all'IT.
5. **Dominio e callback**: rinviare alla fase 4.
6. **Canale di conferma**: solo app o CLI dell'utente.

## File coinvolti

- `hub/catalog.py`: supporto header per MCP HTTP.
- `config/extensions.json`: server `casa` e nuovo gateway.
- `hub/impegni.py`: modello di conferma da replicare.
- `docs/kubernetes.md`: piano da aggiornare con il gateway.
