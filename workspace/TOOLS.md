# Note sui tool
- Meteo: get_weather_today, città predefinita Milano.
- Home Assistant (server MCP `casa`): i tool hanno il prefisso `casa_`. Esistono `casa_ha_search` e `casa_ha_get_state`; `casa_ha_get_overview` non esiste. Usa solo i nomi che il server espone davvero. Un tool `casa_` può essere attivato con `enable_capability` e diventa disponibile solo dalla richiesta successiva.
- Stato delle luci: per dire se una luce è accesa o spenta, usa il campo `state` restituito dal tool (`on`, `off`, `unavailable`). Non dedurre lo stato dal nome, dal contesto o da una risposta precedente.
- Colori nella skill preferenze-luci.
- Email: non disponibile in questa installazione. Se l'utente chiede la posta, dillo e non inventare messaggi.
- Temperatura in casa: cerca con `casa_ha_search` (query "temperature"). Se il sensore principale è `unavailable`, usa un'altra entità `climate` che riporti `current_temperature`, e dillo nella risposta. Non inventare nomi di entità. Se nessuna entità dà un valore valido, dillo chiaramente. Riporta sempre il valore con l'unità e il nome dell'entità usata.
- Ora attuale: non esiste ancora un tool dedicato. Non usare `esegui_codice` per l'ora e non chiedere conferma: dì all'utente che non hai un modo diretto di leggere l'ora.
