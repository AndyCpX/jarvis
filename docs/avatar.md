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
- Fatto: scelta di Rive per la prima versione. CLI Rive 1.15.0 installato da `releases.rive.app` (installer ufficiale, SHA-256 verificato). Progetto creato in `avatar/jarvis-base/` con `rive create`: la scena è vuota e la verifica passa, ma non è ancora stato generato un file `.riv` perché serve l'accesso all'account Rive (`rive login`).
- Fatto: widget Flutter in chat (`AvatarPanel` in `lib/avatar_widget.dart` di JarvisApp), con il `.riv` copiato negli asset e il pacchetto `rive` 0.14.11. L'analisi statica passa. Libreria nativa `rive_native` 0.1.11 installata con lo script ufficiale del pacchetto (download autorizzato da `rive-flutter-artifacts.rive.app`). Test di unità e analisi statica passano. Il widget dell'avatar è disattivabile con `JarvisApp(mostraAvatar: false)`, usato nei test perché il renderer Rive non si avvia nel test environment. Build Windows debug riuscita (`build\windows\x64\runner\Debug\jarvis_app.exe`). Richiede la modalità sviluppatore di Windows e il Dart incluso in Flutter nel PATH (`C:\src\flutter\bin\cache\dart-sdk\bin`). Verifica visiva: l'astronauta si carica nel riquadro in cima alla chat dell'app debug. Da migliorare: il riquadro usa lo sfondo scuro dell'artboard, con bordi netti, e la dimensione è fissa a 160 px.
- Da fare, in ordine:
  1. Modello di stato e mappatura degli eventi nell'app.
  2. Avatar di base in Rive e `avatar.json` di esempio. Primo prototipo: astronauta disegnato a mano con forme semplici (`avatar/jarvis-base/scene.rml`), con un'animazione di galleggiamento in loop. Nessun crediti di `rive illustrate` consumati. File generato con `rive . --publish`: `avatar/jarvis-base/build/jarvis-base.riv` (15 KB), senza script da firmare. Il file ha il filigrana "Rive splash" del piano attuale, da rimuovere con un piano a pagamento.
  3. Parametri continui e micro-animazioni in idle.
  4. Caricamento della definizione dal backend con `STATE_SNAPSHOT`.
  5. Bocca legata al livello audio, quando ci sarà la voce (vedi [voce con ESP32](voce-esp32.md)).

## Contratto con l'app: view model e stati

Il file `avatar/jarvis-base/scene.rml` espone un view model chiamato `Jarvis` con una proprietà numerica `stato`. L'app scrive il valore, e la state machine sceglie l'animazione. Si usa il view model e non gli input della state machine, perché Rive segnala gli input (`StateMachineNumber`) come deprecati.

| `stato` | Animazione | Effetto |
|---|---|---|
| `0` | `Idle` | galleggia lentamente |
| `1` | `Pensiero` | dondola la testa |
| `2` | `Parla` | pulsazione del corpo |
| `3` | `Lavoro` | scossa rapida |
| `4` | `Ascolto` | leggero avvicinamento |
| `5` | `Attesa` | inclinazione fissa |
| `6` | `Errore` | scossa più ampia |

Le transizioni durano 200 ms. Il percorso del dato in `rive --data` è `stato`, senza il nome del view model.

Verifica: `rive . --verify` passa senza errori, e gli screenshot con `--data=stato=N` mostrano lo stato corrispondente (`idle` dritto, `attesa` inclinato).

Gli stati sono ancora provvisori: l'animazione è semplice e va rifinita con il design definitivo.

### Lato Flutter

- `lib/avatar_state.dart`: enum `AvatarState`, codici numerici e funzione `statoDaEvento` (pura, testabile).
- `lib/avatar_controller.dart`: `AvatarController` scrive `stato` nel view model quando il file è caricato, e ritarda `idle` di 600 ms dopo `RUN_FINISHED`.
- `lib/avatar_widget.dart`: `AvatarRive` usa `DataBind.auto()` e collega il controller in `onLoaded`.

Mapping eventi AG-UI:

| Evento | Stato |
|---|---|
| invio messaggio | `pensiero` |
| `RUN_STARTED` | `pensiero` |
| `TEXT_MESSAGE_START` | `parla` |
| `TOOL_CALL_START` | `lavoro` |
| `TOOL_CALL_END` | `pensiero` |
| `RUN_ERROR` | `errore` |
| `RUN_FINISHED` | `idle`, dopo 600 ms |

Test: `test/avatar_state_test.dart` (mapping e codici). Non verifica il renderer Rive, che nel test environment non si avvia.

## Domande aperte

- Quale tecnologia di animazione usare: `CustomPainter` (nessuna dipendenza), Lottie o Rive (macchine a stati, asset da creare).
- Chi crea l'avatar iniziale: disegno nostro, o un asset con licenza chiara.
- Quanta personalità mostrare: un avatar neutro che segue il testo, o uno con reazioni proprie.
