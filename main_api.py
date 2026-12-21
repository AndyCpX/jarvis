"""Server HTTP con endpoint AG-UI per le interfacce (app Flutter, ecc.) e webhook Telegram.

  python -m uvicorn main_api:app --host 127.0.0.1 --port 8000

Ascolta solo in locale di default. In sviluppo il tunnel Cloudflare inoltra a questa porta
solo POST /telegram/webhook (vedi docs/telegram.md). Non esporre la porta in rete senza autenticazione (fase 4).
"""
from contextlib import asynccontextmanager

from hub import telegram
from hub.agui import build_agui_app
from hub.config import load_settings
from hub.runtime import Hub
from hub.trace import Trace


@asynccontextmanager
async def lifespan(app):
    # avvia catalogo e scheduler una volta, insieme al server
    await app.state.hub.start()
    if app.state.telegram is not None:
        await telegram.registra_da_ambiente(app.state.telegram)
    yield


_settings = load_settings()
_trace = Trace(_settings.logs_dir, "api")
_hub = Hub(_settings, _trace)

app = build_agui_app(_hub.agent, lifespan=lifespan)
app.state.hub = _hub
app.state.telegram = telegram.da_ambiente(_hub, _trace)  # None se Telegram non è configurato
if app.state.telegram is not None:
    app.include_router(telegram.crea_router(app.state.telegram))
