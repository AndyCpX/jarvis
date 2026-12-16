"""Configurazione di provider, modelli e agenti da config/agents.json.

Il file contiene solo i NOMI delle variabili d'ambiente con le chiavi, mai le chiavi.
Ordine di precedenza per il modello dell'agente predefinito:
  1. HUB_MODEL (override manuale, es. 'ollama/gpt-oss:120b' o 'gemini-2.5-flash')
  2. il modello dell'agente predefinito in config/agents.json
"""
import json
import pathlib
from dataclasses import dataclass


class ConfigError(Exception):
    """Configurazione non valida: il programma non deve partire."""


@dataclass
class AgentSpec:
    nome: str
    modello_alias: str
    provider: str
    tipo: str            # 'ollama' | 'google'
    nome_modello: str    # es. 'gpt-oss:120b'
    base_url: str        # solo per ollama
    api_key_env: str

    @property
    def model_string(self) -> str:
        """Forma usata da Settings.model: 'ollama/<nome>' oppure nome Gemini."""
        return f"ollama/{self.nome_modello}" if self.tipo == "ollama" else self.nome_modello


def _err(msg: str) -> ConfigError:
    return ConfigError(f"config/agents.json: {msg}")


def load_agents_file(root: pathlib.Path) -> dict:
    path = root / "config" / "agents.json"
    if not path.exists():
        raise _err(f"file mancante ({path.name})")
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise _err(f"JSON non valido: {e}") from e

    providers = cfg.get("providers") or {}
    modelli = cfg.get("modelli") or {}
    agenti = cfg.get("agenti") or {}

    for pname, p in providers.items():
        if p.get("tipo") not in {"ollama", "google"}:
            raise _err(f"provider '{pname}': tipo deve essere 'ollama' o 'google'")
        if not p.get("api_key_env"):
            raise _err(f"provider '{pname}': manca api_key_env (nome della variabile, non la chiave)")
    for alias, m in modelli.items():
        if m.get("provider") not in providers:
            raise _err(f"modello '{alias}': provider '{m.get('provider')}' non definito")
        if not m.get("nome"):
            raise _err(f"modello '{alias}': manca 'nome'")
    for nome, a in agenti.items():
        if a.get("modello") not in modelli:
            raise _err(f"agente '{nome}': modello '{a.get('modello')}' non definito")
    pred = cfg.get("agente_predefinito")
    if pred not in agenti:
        raise _err(f"agente_predefinito '{pred}' non presente in 'agenti'")
    return cfg


def resolve_agent(root: pathlib.Path, nome: str | None = None) -> AgentSpec:
    cfg = load_agents_file(root)
    nome = nome or cfg["agente_predefinito"]
    a = cfg["agenti"][nome]
    m = cfg["modelli"][a["modello"]]
    p = cfg["providers"][m["provider"]]
    return AgentSpec(
        nome=nome,
        modello_alias=a["modello"],
        provider=m["provider"],
        tipo=p["tipo"],
        nome_modello=m["nome"],
        base_url=p.get("base_url", "https://ollama.com"),
        api_key_env=p["api_key_env"],
    )
