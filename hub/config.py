"""Configurazione: percorsi, modello, fuso orario, sorgenti estensioni."""
import json, os, pathlib
from dataclasses import dataclass
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    root: pathlib.Path
    model: str
    tz: str
    extensions: dict[str, Any]
    data_dir: pathlib.Path
    logs_dir: pathlib.Path
    ollama_base: str
    api_key_env: str = "OLLAMA_API_KEY"  # nome della variabile con la chiave (mai la chiave)


def load_settings() -> Settings:
    from .agents_config import resolve_agent  # import locale: evita cicli

    ext = json.loads((ROOT / "config" / "extensions.json").read_text(encoding="utf-8"))
    agent = resolve_agent(ROOT)  # modello e provider dell'agente predefinito
    return Settings(
        root=ROOT,
        # HUB_MODEL, se presente, vince sul file; altrimenti il modello dell'agente in config/agents.json
        model=os.getenv("HUB_MODEL") or agent.model_string,
        tz=os.getenv("HUB_TZ", "Europe/Rome"),
        extensions=ext,
        data_dir=ROOT / "data",
        logs_dir=ROOT / "logs",
        ollama_base=os.getenv("OLLAMA_API_BASE") or agent.base_url,
        api_key_env=agent.api_key_env,
    )


def make_model(s: Settings):
    """Ritorna il modello per LlmAgent: stringa per Gemini, LiteLlm per Ollama."""
    if s.model.startswith("ollama/"):
        from google.adk.models.lite_llm import LiteLlm
        name = s.model.split("/", 1)[1]
        # ollama_chat usa l'endpoint /api/chat; la chiave arriva dalla variabile indicata in agents.json
        return LiteLlm(model=f"ollama_chat/{name}", api_base=s.ollama_base,
                       api_key=os.getenv(s.api_key_env))
    return s.model
