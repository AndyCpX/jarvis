"""Endpoint AG-UI: espone l'agente Hub a un'interfaccia (es. app Flutter) via SSE.

Il contratto di trasporto è quello di ag_ui_adk (versione bloccata in requirements.txt).
Nessuna logica di business qui: il Hub resta la fonte di verità.
"""
from fastapi import FastAPI
from google.adk.agents import BaseAgent

from ag_ui_adk import ADKAgent, add_adk_fastapi_endpoint

APP_NAME = "jarvis"
USER_ID = "me"  # utente singolo per ora; l'autenticazione arriva nella fase 4


def build_agui_app(agent: BaseAgent, lifespan=None) -> FastAPI:
    """Crea l'app FastAPI con l'endpoint AG-UI su POST /agui."""
    adk = ADKAgent(adk_agent=agent, app_name=APP_NAME, user_id=USER_ID)
    app = FastAPI(title="Jarvis AG-UI", lifespan=lifespan)
    add_adk_fastapi_endpoint(app, adk, path="/agui")
    return app
