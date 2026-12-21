---
type: Interface
title: Canale Telegram
description: Il proprietario scrive al bot Telegram e riceve le risposte dell'agente, via webhook su main_api, con tunnel Cloudflare in sviluppo.
tags: [telegram, webhook, cloudflare, interfaccia]
---

# Canale Telegram

Il canale permette di parlare con Jarvis da Telegram. Un solo chat è autorizzato: il proprietario, indicato da `TELEGRAM_CHAT_ID`. Ogni altro messaggio viene ignorato.

Implementazione: [hub/telegram.py](../hub/telegram.py). Test offline: [tests/test_telegram.py](../tests/test_telegram.py).

## Come arrivano i messaggi

Telegram chiama il webhook `POST /telegram/webhook` di `main_api` su HTTPS, con l'header `X-Telegram-Bot-Api-Secret-Token`.

1. Senza il segreto giusto la richiesta riceve 403, senza elaborazione.
2. Un JSON non valido riceve 400.
3. Un aggiornamento già visto (stesso `update_id`) viene ignorato.
4. Un messaggio di chat diversa dal proprietario viene ignorato: nessuna risposta, solo una riga nel log senza id né contenuto.
5. Il webhook risponde 200 subito e l'elaborazione va in background. Telegram ritenta gli aggiornamenti che non ricevono 200 in tempo, quindi un turno lento non deve bloccare la risposta.

Elaborazione:

- messaggio senza testo (foto, vocale): risposta "Per ora accetto solo messaggi di testo.";
- testo che inizia con `/`: prima `hub.comando()` (approvazioni, pendenti, impegni, skill, invii email). Se non è un comando, va al modello;
- altro testo: `hub.ask("telegram:<chat_id>", testo)`, con una sessione per chat;
- un turno alla volta per chat, tramite un lock;
- finché il turno è in corso, il bot mostra "sta scrivendo";
- risposte oltre 4000 caratteri vengono divise in più messaggi, preferendo i ritorni a capo;
- il testo è inviato senza formattazione Markdown, per evitare errori di parsing di Telegram;
- un errore dell'agente produce un messaggio generico e una voce nel log di debug.

## Variabili d'ambiente

- `TELEGRAM_BOT_TOKEN`: token del bot. Mai nei file.
- `TELEGRAM_CHAT_ID`: id del chat autorizzato. Serve anche alle notifiche di `hub/notify.py`.
- `TELEGRAM_WEBHOOK_SECRET`: segreto del webhook, solo lettere, cifre, `_` e `-`, da 1 a 256 caratteri. Esempio di generazione: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
- `TELEGRAM_WEBHOOK_URL`: URL pubblico completo, per esempio `https://<host-webhook>/telegram/webhook`. Deve iniziare con `https://`.

Se `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` o `TELEGRAM_WEBHOOK_SECRET` mancano, il canale è spento e Jarvis parte normalmente. Un segreto con caratteri non ammessi blocca l'avvio con un errore esplicito.

All'avvio di `main_api`, il webhook viene registrato con `setWebhook` (URL, segreto, solo aggiornamenti `message`). Se la registrazione fallisce, Jarvis continua a funzionare e il motivo viene stampato senza il token.

## Esposizione

Solo il percorso `/telegram/webhook` deve essere raggiungibile da Internet. Tutto il resto di Jarvis (`/agui`, `/voce`, dashboard) resta privato.

### Sviluppo: tunnel Cloudflare

Il PC di casa non ha un indirizzo pubblico. Si usa `cloudflared` con un tunnel con nome. Il binario è in `C:\Tools\cloudflared\cloudflared.exe`, fuori dal progetto. Versione installata: 2026.12.2.

Configurazione del tunnel, in `%USERPROFILE%\.cloudflared\config.yml` (fuori dal progetto, nessun segreto nel repository):

```yaml
tunnel: <ID-del-tunnel>
credentials-file: C:\Users\andyc\.cloudflared\<ID-del-tunnel>.json
ingress:
  - hostname: <host-webhook>
    path: ^/telegram/webhook$
    service: http://127.0.0.1:8000
  - service: http_status:404
```

La regola per percorso fa sì che il tunnel inoltri a Jarvis solo il webhook. Ogni altra richiesta riceve 404 già dal tunnel.

Passi una tantum, da fare dal terminale dell'utente perché il login apre il browser:

```
cloudflared tunnel login
cloudflared tunnel create jarvis-telegram
cloudflared tunnel route dns jarvis-telegram <host-webhook>
```

Avvio in sviluppo, in due terminali:

```
python -m uvicorn main_api:app --host 127.0.0.1 --port 8000
cloudflared tunnel run jarvis-telegram
```

### Produzione: cluster

Da fare con il deploy nel cluster. Serve un `HTTPRoute` sul Gateway `public` con path match su `/telegram/webhook` e nient'altro, con certificato cert-manager. Il Gateway è condiviso: la modifica va confermata. Vedi [Kubernetes](kubernetes.md).

## Sicurezza

- Il segreto del webhook e l'allowlist per `chat_id` sono due controlli indipendenti. Un messaggio deve superarli entrambi.
- Il token del bot compare nell'URL delle chiamate API: il client registra solo lo stato HTTP o il tipo di errore, mai l'URL.
- Le approvazioni (`/approva`, `/invio-accetta`) arrivano anche da Telegram. Chi controlla il telefono del proprietario può approvare: è una scelta esplicita.
- I messaggi passano dai server Telegram. Non sono cifrati end-to-end nelle chat bot.
- Il bot accetta solo testo nella prima versione: vocali e foto non vengono scaricati né elaborati.

## Limiti noti

- Lo stato dei turni e la cronologia ADK sono in memoria: un riavvio li azzera. Le conversazioni restano in `conversazioni.db`.
- Il canale esiste solo mentre `main_api` gira. `main.py` (terminale e daemon) non gestisce il webhook.
- Con più repliche il lock per chat non è condiviso: oggi Jarvis gira con una sola replica.
- Non ancora provato con un bot reale e un tunnel reale: serve l'avvio manuale.
