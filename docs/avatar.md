---
type: Decision
title: Avatar dinamico, simpatico e ridefinibile
description: Decisioni e modello per l'avatar dell'app Flutter, con stati, espressioni e definizione tramite file di configurazione.
tags: [avatar, flutter, design, personalita]
---

# Avatar dinamico, simpatico e ridefinibile

L'avatar è il volto di Jarvis nell'app Flutter. Mostra lo stato dell'agente e rende la conversazione più naturale. Lo stile di riferimento è quello degli avatar animati con stati (per esempio Muse.ai), ma le caratteristiche specifiche di quel prodotto non sono state verificate.

## Decisioni

- **D1. Lo stato viene dal backend.** Il backend è la fonte di verità: l'app deduce lo stato dagli eventi AG-UI (vedi [interfaccia AG-UI](interfaccia-agui.md)) e riceve dal backend gli stati che non può dedurre, come `attesa` per le approvazioni.
- **D2. L'avatar è definito dai dati, non dal codice.** Aspetto, animazioni e personalità stanno in file che si possono cambiare senza ricompilare l'app.
- **D3. La personalità è separata dall'aspetto.** Il carattere (tono, umorismo, reazioni) sta nei file del workspace (`IDENTITY.md`, `SOUL.md`), mentre l'aspetto sta nella definizione dell'avatar. Si possono combinare liberamente.
- **D4. Le espressioni sono parametri continui, non solo stati discreti.** Gli stati scelgono l'animazione di base, i parametri ne modulano l'intensità.
- **D5. Niente modelli di terze parti non verificati.** Gli asset iniziali sono creati da noi o sono di licenza chiara e documentata nel progetto.
- **D6. L'avatar è facoltativo.** La chat funziona anche senza avatar, e l'utente può nasconderlo.

## Dinamico: come reagisce

- **Stati** (vedi D1): `idle`, `ascolto`, `pensiero`, `lavoro`, `parla`, `attesa`, `errore`.
- **Parametri continui**, modulati dallo stato e dal contesto:
  - `attenzione`: quanto l'avatar guarda l'utente o lo schermo.
  - `energia`: velocità e ampiezza dei movimenti.
  - `serenità`: colore dell'espressione, più calda o più neutra.
- **Contesto**: l'orario cambia il tono (energia più bassa di sera), il meteo può influenzare l'espressione (sorriso se il tempo è bello), un errore ripetuto porta a un'espressione più scusante.
- **Micro-animazioni in idle**: battito di ciglia a intervalli casuali, piccolo movimento della testa, sguardo che si sposta. Evitano l'effetto immagine ferma.
- **Transizioni**: cambi di stato con interpolazione, mai scatti.

## Simpatico: come lo rendiamo tale

- **Coerenza**: un solo personaggio riconoscibile, con poche espressioni curate, meglio di molte mediocri.
- **Reazioni piccole e frequenti**: un sorriso alla risposta, uno sguardo dubbioso davanti a una domanda ambigua, un gesto di sorpresa quando una pianificazione viene creata.
- **Umorismo nelle situazioni minori**: nei messaggi di errore lieve l'avatar può sembrare sorpreso invece che allarmato. Le battute restano nel testo, decise dalla personalità.
- **Nessuna animazione che blocca**: l'avatar non ritarda mai la risposta, e l'utente può ignorarlo.
- **Suono opzionale**: piccoli segnali sonori solo se attivati, disattivati di default.

## Ridefinibile: come l'utente lo cambia

La definizione dell'avatar vive in una cartella dedicata, per esempio `avatar/<nome>/`, con:

- `avatar.json`: metadati e mappatura, cioè quale animazione corrisponde a ogni stato e a ogni parametro, più i colori di base.
- `asset/`: immagini, file Rive o sequenze Lottie.
- `README.md`: istruzioni per creare un nuovo avatar.

Il backend legge la definizione scelta da `config/avatar.json` (campo `attivo`) e la invia all'app all'avvio, così il cambio non richiede di ricompilare l'app. Esempio di mappatura:

```json
{
  "nome": "jarvis-base",
  "colori": { "sfondo": "#1e293b", "accento": "#6366f1" },
  "stati": {
    "idle": { "animazione": "respiro", "parametri": { "energia": 0.4 } },
    "parla": { "animazione": "bocca", "parametri": { "energia": 0.8 } },
    "errore": { "animazione": "sorpresa", "parametri": { "serenita": 0.3 } }
  }
}
```

Se un avatar non definisce uno stato, si usa quello di base: un avatar parziale resta sempre utilizzabile.

## Stato di attuazione

- Fatto: nulla nell'app. Questo documento fissa le decisioni.
- Da fare, in ordine:
  1. Modello di stato e mappatura degli eventi nell'app.
  2. Avatar di base con forme semplici e `avatar.json` di esempio.
  3. Parametri continui e micro-animazioni in idle.
  4. Caricamento della definizione dal backend con `STATE_SNAPSHOT`.
  5. Bocca legata al livello audio, quando ci sarà la voce (vedi [voce con ESP32](voce-esp32.md)).

## Domande aperte

- Quale tecnologia di animazione usare: `CustomPainter` (nessuna dipendenza), Lottie o Rive (macchine a stati, asset da creare).
- Chi crea l'avatar iniziale: disegno nostro, o un asset con licenza chiara.
- Quanta personalità mostrare: un avatar neutro che segue il testo, o uno con reazioni proprie.
