---
type: Proposal
title: Jarvis su Kubernetes in casa
description: Piano per ospitare Jarvis e il servizio email su un cluster domestico raggiungibile da Internet, con le decisioni ancora aperte.
tags: [kubernetes, deploy, sicurezza, email, oauth]
---

# Jarvis su Kubernetes in casa

## Stato

Manifest scritti in un repository separato, `jarvis-deploy` (`C:\Projects\AI\jarvis-deploy`), con kustomize e Application Argo CD. Validati con `kubectl kustomize`, non ancora applicati al cluster.

- Immagine: `Dockerfile` e `.dockerignore` in questo repository. Una sola immagine per Jarvis e per il gateway email, con comandi diversi. Nessun segreto nell'immagine: `config/extensions.json` legge `CASA_MCP_URL` e `EMAIL_GATEWAY_MCP_URL` dall'ambiente.
- Build locale riuscito (`docker build -t jarvis:locale .`, Docker Desktop 4.98). Verificato nel container: utente 10001, nessun segreto nell'immagine, `main_api` importa, gateway risponde 401 senza Bearer e 200 con il segreto di conferma, seme di `workspace/` copiato senza sovrascrivere. Il workflow `immagine.yml` non è ancora provato su GitHub.
- Per l'immagine serve `google-adk[extensions]` (LiteLLM per Ollama). Senza, l'import di `hub/config.py` fallisce: ora è in `requirements.txt`, con ADK fissato a 2.16.1.
- Nel pod l'esecuzione di codice non funziona: `hub/sandbox.py` richiede Docker sul host.
- Il gateway email è una sola replica con strategia `Recreate` e accetta traffico solo da Jarvis (NetworkPolicy).

Il piano sotto resta valido per le decisioni ancora aperte.

Decisioni già prese:

- Il cluster è **in casa**, con accesso alla LAN. Home Assistant (`192.168.1.13`) è raggiungibile direttamente.
- Il cluster è **raggiungibile da Internet**. Il flusso OAuth per le caselle email avviene sul cluster, con un URL di callback pubblico.
- Il dominio pubblico esiste ed è gestito dall'utente. Il documento usa `<dominio>` come segnaposto. Oltre al callback OAuth, il webhook Telegram è un secondo percorso pubblico, solo `/telegram/webhook`: vedi [canale Telegram](telegram.md).

## Cluster esistente (verificato in lettura, 2026-12-21)

Cluster MicroK8s con Argo CD, cert-manager, External Secrets, OpenBao ed Envoy Gateway. Il progetto `memoriamo` già in uso segue un modello che Jarvis riprende:

- **Segreti**: `memoriamo` li sincronizza da OpenBao con External Secrets. Per Jarvis si è scelto di crearli a mano con `kubectl` (decisione del 2026-12-21), senza External Secrets.
- **Esposizione**: Gateway `public` in `gateway-system` (Envoy Gateway), un listener HTTPS per hostname, certificati cert-manager con `letsencrypt-prod`, e `HTTPRoute` per ogni applicazione.
- **Storage**: classe `microk8s-hostpath` (predefinita), `WaitForFirstConsumer`, reclaim `Delete`. Un PVC cancellato porta via i dati: serve un backup di `jarvis-state` e `gateway-email-data`.
- **GitOps**: Application Argo CD per ogni applicazione. Lo stato attuale: `gateway` è `OutOfSync` e `Degraded`, alcune app `memoriamo-*` sono `OutOfSync`. Non vanno toccate da questo lavoro.

Il cluster ha anche altri namespace (`agente-ai`, `openclaw`, `kagent`, `home-assistant`). Non fanno parte di Jarvis.

## Cosa manca per ospitare tutto

| Punto | Stato | Decisione o azione |
|---|---|---|
| Segreti | Creati a mano con `kubectl`, istruzioni nel README di `jarvis-deploy` | Nessuna azione su OpenBao. Per cambiare un valore si ricrea il Secret e si riavvia il pod. |
| Immagine | Build locale riuscita, workflow GHCR non provato | Pacchetto pubblico su GHCR oppure `imagePullSecret`. |
| Esecuzione di codice | Disattivata di fatto: nel pod non c'è Docker | Decidere: lasciarla spenta, o usare Job di Kubernetes in una fase successiva. |
| Accesso a Jarvis (AG-UI) | Nessuna autenticazione | Nessun ingress pubblico finché non c'è l'autenticazione (fase 4). Accesso dalla VPN o con port-forward. |
| Callback OAuth Microsoft/Gmail | Da fare con la fase 4 | Un hostname, un listener HTTPS sul Gateway `public`, certificato cert-manager, `HTTPRoute` solo per `/oauth/callback`. Modifica al Gateway condiviso: serve conferma. |
| Bridge WhatsApp | Gira ancora sul PC, con QR | Decidere: lasciarlo sul PC, oppure un Deployment con volume e log accessibile per il QR. |
| Home Assistant (`CASA_MCP_URL`) | URL con IP LAN | Verificare che i pod raggiungano l'IP dopo il deploy. |
| Backup | Non previsto | Backup dei volumi `jarvis-state` e `gateway-email-data`. |
| Argo CD | Application da creare | Creare l'Application `jarvis` (o aggiungerla al `root`) dopo conferma. |

## Vincoli emersi dal codice

1. **Stato su disco, una sola replica.** Jarvis scrive in `data/`: `conversazioni.db` (SQLite), i JSON di feedback, proposte, pianificazioni e impegni, l'archivio WhatsApp, i log di esecuzione. Il lock di `hub/scritture.py` è in memoria, quindi non vale tra processi. Lo scheduler APScheduler (`hub/scheduler.py`) girerebbe una volta per replica. Quindi: `StatefulSet` con **una sola replica** e volume persistente.
2. **Credenziali.** Il Credential Manager di Windows non esiste nel cluster. Chiavi API, token OAuth e credenziali IMAP vanno in **Kubernetes Secret**, con cifratura a riposo dell'etcd attiva. La chiave Ollama incollata in chat in precedenza va revocata e rigenerata.
3. **Esecuzione di codice.** `hub/sandbox.py` chiama `docker run` sull'host. Nel cluster non va montato il socket Docker. Vedi le decisioni aperte.
4. **Percorsi e shell.** Il codice assume percorsi Windows in alcuni punti e script PowerShell per l'avvio. L'immagine deve essere Linux, con percorsi da variabili d'ambiente.

## Architettura proposta

| Componente | Tipo Kubernetes | Note |
|---|---|---|
| Jarvis (agente, API, scheduler) | `StatefulSet`, 1 replica | Volume persistente per `data/` e `workspace/`. Log su stdout. |
| Servizio email (MCP HTTP) | `Deployment`, 1 replica | Espone solo lettura e ricerca per default. Token nel Secret. |
| Callback OAuth | route `/callback` del servizio email | Unico percorso pubblico, vedi sotto. |
| Bridge WhatsApp | `StatefulSet` separato, 1 replica | Volume per la sessione, altrimenti QR a ogni riavvio. Rinviato. |
| Ingress | cert-manager, TLS | Solo i percorsi necessari. |

Jarvis parla al servizio email via MCP HTTP, già supportato da `hub/catalog.py`. Il servizio gira in un pod separato, quindi un eventuale problema sulle caselle non tocca l'agente.

## Esposizione su Internet

Il cluster è raggiungibile da Internet, quindi il perimetro va ridotto al minimo:

- **Pubblico**: solo `https://<dominio>/callback` del servizio email. Serve per il ritorno OAuth.
- **Non pubblico**: Jarvis, l'API dell'app Flutter, Home Assistant, il bridge WhatsApp. Accesso solo da VPN (es. Tailscale o WireGuard) oppure con autenticazione forte davanti all'ingress.
- Il servizio email non deve esporre la sua interfaccia MCP su Internet. Il callback è l'unico percorso aperto.

## Flusso OAuth per le caselle

1. L'utente apre dalla VPN o dall'amministrazione una pagina del servizio email che avvia il consenso.
2. Il servizio genera `state` casuale e PKCE, e li lega alla sessione dell'utente.
3. Il provider (Microsoft o Google) riporta a `https://<dominio>/callback` con il codice.
4. Il servizio verifica `state`, scambia il codice con i token e li salva nel Secret del profilo.
5. Il percorso `/callback` viene disattivato dopo il consenso, o limitato ai nuovi profili.

Requisiti da registrare:

- **Azure (Outlook personale e aziendale)**: app con redirect URI `https://<dominio>/callback`. Per l'aziendale, consenso dell'amministratore del tenant, da chiedere all'IT. Da verificare.
- **Google (Gmail)**: progetto Google Cloud con lo stesso redirect URI. Con l'app in stato "Testing" il refresh token scade dopo circa sette giorni. La pubblicazione richiede la verifica per gli scope Gmail ristretti. Alternativa: IMAP con password per le app, se Google la mantiene disponibile sul tuo account. Da verificare.

## Decisioni aperte

1. **Esecuzione di codice sul cluster.** Opzioni:
   - *Disattivata* nella prima versione. È la più semplice e la più sicura. Consigliata.
   - *Job Kubernetes per ogni esecuzione*: senza rete, utente non root, risorse limitate, file di input e output in un volume dedicato. Richiede RBAC per creare Job. Per una fase successiva.
2. **Gmail**: OAuth con rinnovo ogni sette giorni, oppure IMAP con password per le app. Da decidere dopo aver verificato la disponibilità delle password per le app.
3. **Accesso esterno dell'app Flutter**: VPN (consigliata) oppure ingress autenticato.
4. **Dominio**: da configurare dall'utente. Il callback dipende da questa scelta.
5. **Backup di `data/`**: frequenza e destinazione. Il volume contiene conversazioni, impegni e proposte.

## Fasi

0. **Containerizzazione**: immagine Linux non root, percorsi da variabili d'ambiente, log su stdout, test eseguiti nel container.
1. **Jarvis sul cluster**: StatefulSet con una replica, volume, Secret, ingress interno o VPN. Verifica che lo scheduler parta una sola volta.
2. **Servizio email**: Deployment con MCP HTTP, lettura e ricerca per Microsoft Graph e per Gmail (IMAP o OAuth), callback con `state` e PKCE.
3. **Esecuzione di codice**: decisione 1.
4. **WhatsApp**: sessione su volume persistente, dopo la verifica del problema di salvataggio della sessione.

## Rischi

- Un cluster domestico su Internet è un bersaglio. Il perimetro ridotto e la VPN sono le difese principali.
- Un solo nodo significa che un guasto ferma Jarvis. Accettabile per uso personale.
- La cifratura del Secret dipende dalla configurazione dell'etcd. Va verificata.
- Le API Microsoft e Google cambiano nel tempo. Le scadenze dei token vanno monitorate.
