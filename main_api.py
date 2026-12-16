"""Server HTTP con endpoint AG-UI per le interfacce (app Flutter, ecc.).

  python -m uvicorn main_api:app --host 127.0.0.1 --port 8000

Ascolta solo in locale di default. Non esporre la porta in rete senza autenticazione (fase 4).
"""
from contextlib import asynccontextmanager

from hub.agui import build_agui_app
from hub.config import load_settings
from hub.runtime import Hub
from hub.trace import Trace


@asynccontextmanager
async def lifespan(app):
    # avvia catalogo e scheduler una volta, insieme al server
    await app.state.hub.start()
    yield


_settings = load_settings()
_hub = Hub(_settings, Trace(_settings.logs_dir, "api"))

app = build_agui_app(_hub.agent, lifespan=lifespan)
app.state.hub = _hub
