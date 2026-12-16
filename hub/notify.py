"""Canale di notifica: Telegram se configurato, altrimenti console."""
import os

import httpx


async def notify(text: str) -> None:
    text = text[:4000]  # limite Telegram
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print(f"\n[notifica] {text}")
        return
    async with httpx.AsyncClient(timeout=10) as http:
        r = await http.post(f"https://api.telegram.org/bot{token}/sendMessage",
                            json={"chat_id": chat, "text": text})
        r.raise_for_status()
