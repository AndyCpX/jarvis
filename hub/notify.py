"""Canale di notifica: Telegram se configurato, altrimenti console."""
import os

from .telegram import ClienteTelegram, dividi


async def notify(text: str) -> None:
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print(f"\n[notifica] {text}")
        return
    async with ClienteTelegram(token) as cliente:
        for parte in dividi(text):
            await cliente.invia(chat, parte)
