# Note sui tool
- Meteo: get_weather_today, città predefinita Milano.
- Home Assistant (server MCP `casa`): i tool hanno il prefisso `casa_`. Esistono `casa_ha_search` e `casa_ha_get_state`; `casa_ha_get_overview` non esiste. Usa solo i nomi che il server espone davvero. Un tool `casa_` può essere attivato con `enable_capability` e diventa disponibile solo dalla richiesta successiva.
- Stato delle luci: per dire se una luce è accesa o spenta, usa il campo `state` restituito dal tool (`on`, `off`, `unavailable`). Non dedurre lo stato dal nome, dal contesto o da una risposta precedente.
- Colori nella skill preferenze-luci.
- Email: non disponibile in questa installazione. Se l'utente chiede la posta, dillo e non inventare messaggi.
