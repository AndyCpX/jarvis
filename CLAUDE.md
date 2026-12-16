# Jarvis: istruzioni per l'assistente

## Contesto

Jarvis è un assistente personale costruito con Google ADK (Python). Il cuore è `hub/runtime.py`, che assembla agente, tool dinamici, skill, scheduler, memoria e feedback. Gli accessi esterni sono:

- chat da terminale: `main.py`
- endpoint AG-UI per l'app Flutter: `main_api.py` e `hub/agui.py`
- endpoint voce per l'ESP32: `hub/voce.py` (in sviluppo)

L'app Flutter è nel progetto separato `C:\Projects\AI\JarvisApp`, con un proprio repository git.

## Prima di modificare: leggi la documentazione

La documentazione è in `docs/`, nel formato Open Knowledge Format v0.3 (OKF). Prima di cambiare codice o configurazione:

1. Leggi `docs/index.md` per trovare il concetto pertinente.
2. Leggi il concetto pertinente, per esempio `docs/architettura.md`, `docs/configurazione.md`, `docs/voce-esp32.md`.
3. Se la modifica tocca un'area non descritta, individua il file del codice e leggilo prima di scrivere.

## Dopo ogni modifica: aggiorna la documentazione

Ogni modifica a codice, configurazione o comportamento richiede un aggiornamento di `docs/`, nello stesso lavoro:

- aggiorna il concetto interessato, o creane uno nuovo se l'area non è coperta;
- aggiungi una voce in cima a `docs/log.md` con la data (formato `YYYY-MM-DD`), una frase sulla modifica e il commit, se esiste;
- aggiorna il link in `docs/index.md` se hai creato un concetto nuovo.

## Regole OKF da rispettare

- Ogni concetto (file `.md` diverso da `index.md` e `log.md`) ha un frontmatter YAML con `type` obbligatorio.
- Il `index.md` della radice ha `okf_version: "0.3"`, `title` e `description`. Gli `index.md` delle sottocartelle non hanno frontmatter.
- `log.md` non ha frontmatter, e le voci vanno dalla più recente alla più vecchia.
- Le descrizioni con i due punti vanno tra virgolette, altrimenti YAML le rifiuta.
- I link tra file sono relativi e devono puntare a file esistenti.

Prima di chiudere un lavoro che ha toccato `docs/`, verifica struttura e link con un controllo locale, per esempio lo script Python usato finora.

## Sicurezza e segreti

- Non scrivere mai chiavi, token o password in file del progetto, nella documentazione o nei log.
- Le chiavi sono variabili d'ambiente: `OLLAMA_API_KEY`, `GOOGLE_API_KEY`, `HA_TOKEN`, `TELEGRAM_BOT_TOKEN`, `VOCE_TOKEN`.
- `config/agents.json` contiene solo i nomi delle variabili, mai i valori.
- Non committare `.env`, `logs/` o `data/`: sono esclusi dal `.gitignore`.

## Git

- Non creare commit senza richiesta esplicita dell'utente.
- Quando il commit è richiesto, includi nel messaggio la riga `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
- Il commit della documentazione va nello stesso commit della modifica che descrive.

## Test

Prima di considerare chiuso un lavoro sul codice, esegui i test offline:

```
python tests/test_offline.py
python tests/test_agui.py
python tests/test_voce.py
```

I test non richiedono chiavi, rete o la scheda ESP32.

## Stile

- Risposte e documentazione in italiano.
- Riferimenti a file come link markdown, per esempio `[hub/runtime.py](hub/runtime.py)`.
