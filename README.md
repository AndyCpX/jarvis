# agent_hub

Agente ADK con capability caricabili a caldo: tool Python, server MCP, skill e uno scheduler integrato.

## Avvio

```powershell
python -m pip install -r requirements.txt
$env:GOOGLE_API_KEY="<la tua chiave>"
$env:HA_TOKEN="<token Home Assistant>"          # solo se usi le luci
python main.py            # chat nel terminale
python main.py --daemon   # solo scheduler e ricaricamento
python tests/test_offline.py   # test senza LLM né rete
```

## Struttura

| Cartella / file | Ruolo |
|---|---|
| `config/extensions.json` | Sorgenti dinamiche: cartelle tool, cartelle skill, server MCP, intervallo di ricaricamento |
| `tools/*.py` | Tool Python: ogni file espone una lista `TOOLS` |
| `skills/*/SKILL.md` | Skill esterne (formato ADK) |
| `hub/builtin_skills/` | Skill di sistema (pianificazioni), sempre presenti |
| `workspace/` | Identità e memoria: letti nelle istruzioni dell'agente |
| `data/schedules.json` | Pianificazioni persistenti (creato automaticamente) |

## Come funziona la dinamicità

- **Tool e skill** vengono ricaricati prima di ogni richiesta al modello, se un file è cambiato. Non serve riavviare.
- **Capability attivabili**: i tool delle cartelle e dei server MCP compaiono nel catalogo. Il modello li attiva con `enable_capability` per la conversazione, poi li usa. I tool dello scheduler, della memoria e della gestione capability sono sempre attivi.
- **Scheduler**: il modello crea pianificazioni con `schedule_create`. Il tipo `agente` riesegue un'istruzione con l'LLM; il tipo `tool` chiama un tool direttamente, senza LLM.
- **Approvazioni**: un tool con `requires_approval = True` non viene eseguito. Il modello riceve `in_attesa_di_approvazione`, e l'esecuzione avviene solo quando scrivi `/approva <id>` in chat.

## Aggiungere un tool

Crea `tools/mio_tool.py`:

```python
def saluta(nome: str) -> dict:
    """Restituisce un saluto personalizzato."""
    return {"messaggio": f"Ciao {nome}"}

TOOLS = [saluta]
```

Il tool compare nel catalogo entro 30 secondi, oppure subito con `reload_capabilities`.

## Aggiungere un server MCP

In `config/extensions.json`:

```json
"mcp_servers": {
  "files": {
    "transport": "stdio",
    "command": "npx",
    "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:\\Users\\andyc\\Documents"],
    "tool_filter": ["read_file", "list_directory"]
  },
  "remoto": {"transport": "http", "url": "https://mcp.example.com/mcp"}
}
```

I tool diventano `files_read_file`, `files_list_directory` e così via. Il prefisso è il nome del server, così server diversi non si scontrano.

## Aggiungere una skill

Crea `skills/nome-skill/SKILL.md`, con frontmatter `name` e `description` e le istruzioni in markdown. Il nome della cartella deve corrispondere a `name`.

## Esempi di pianificazione in chat

```
tu> ogni mattina alle 8 mandami il meteo di Milano
tu> ogni sera alle 19 luci sala blu profondo, solo lun-ven
tu> quali pianificazioni ho?
```

## Limiti noti

- La chat con il modello non è stata testata end-to-end: serve `GOOGLE_API_KEY`. Sono testati offline il catalogo, il ricaricamento, lo scheduler, le approvazioni, le capability e la connessione MCP.
- Le sessioni sono in memoria: la conversazione si perde al riavvio. Le pianificazioni restano nel file.
- Le notifiche vanno in console se Telegram non è configurato.
- Il processo deve essere in esecuzione perché le pianificazioni partano. Per funzionamento continuo serve un deploy.
- I file in `tools/` vengono eseguiti: usa solo cartelle che controlli.
