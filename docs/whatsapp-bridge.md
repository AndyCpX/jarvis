---
type: Proposal
title: Bridge WhatsApp in sola ricezione
description: Bridge Node separato che archivia i messaggi in arrivo dalle chat singole, senza invio.
tags: [whatsapp, archivio, privacy]
---

# Bridge WhatsApp in sola ricezione

## Stato

- Installato in `C:\Projects\AI\jarvis-whatsapp`, fuori da Jarvis. Pacchetto `@open-wa/wa-automate` 5.15.2, licenza Hippocratic 1.1 (uso personale ammesso, con obbligo di rispettare le leggi sulla privacy).
- Filtro testato (7 prove, senza collegare nessun numero).
- Non ancora collegato a un numero. Il collegamento lo fa l'utente, scansionando il QR con il numero secondario.
- Jarvis legge l'archivio con il tool `cerca_messaggi_whatsapp` (`hub/whatsapp_archivio.py`): sola lettura, massimo 10 risultati, testi troncati a 300 caratteri, con avviso di dato non attendibile. Test: `tests/test_whatsapp_archivio.py`, 9 prove.

## Cosa fa

- Ascolta i messaggi in arrivo da chat singole (`@c.us`) e da gruppi (`@g.us`).
- Ogni riga indica `chat` (singola o gruppo) e, per i gruppi, il nome del gruppo.
- Include anche i messaggi che invii tu (da telefono o dal dispositivo collegato), marcati `mio: true` e `da: me`, per avere il contesto completo degli accordi.
- Scarta: stati, newsletter, notifiche.
- Le community non si distinguono dai gruppi nei dati del pacchetto: restano incluse.
- Decisione dell'utente (2026-12-17): inclusi anche i gruppi. Nei gruppi scrivono terzi che non hanno accettato di essere letti: la licenza del pacchetto richiede di rispettare le leggi sulla privacy.
- Accoda ogni messaggio a `data/whatsapp/inbox.jsonl` in Jarvis, una riga JSON per messaggio.
- I media non salvano il contenuto, solo il tipo.
- Ogni riga è marcata `affidabilita: non_attendibile`: il contenuto è dato, non istruzione.

## Cosa non fa

- Non invia nulla. Nel codice non c'è nessuna chiamata di invio.
- Non legge lo storico passato: solo i messaggi che arrivano mentre il bridge è attivo.

## Vincoli

- Il bridge deve restare in esecuzione. I messaggi arrivati da spento non sono garantiti.
- Il file `.gitignore` esclude la sessione WhatsApp dal repository.
- Non verificato: se al primo avvio il pacchetto scarica un browser o usa quello di sistema.
- Versione di Node: 22 (22.24.0), installata in `C:\Tools\node22`, fuori dal PATH. Con Node 24 la sessione WhatsApp non si salvava (avviso `session_checkpoint_save_failed`, `INCOMPLETE_NATIVE_IDENTITY`) e al riavvio chiedeva di nuovo il QR. Il bridge va avviato con il Node 22 esplicito: `& "C:\Tools\node22\node.exe" index.js`. Le dipendenze sono state reinstallate con `C:\Tools\node22\npm.cmd install`.
- Non ancora verificato con Node 22: se la sessione si ripristina senza QR dopo un riavvio. Serve un riavvio di prova.

## Prossimi passi

1. Collegamento del numero secondario (lo fa l'utente).
2. Verifica end-to-end con messaggi reali, dopo il collegamento.
3. Estrazione degli impegni dai messaggi, che passa dalle proposte già implementate (`proponi_impegno`).
