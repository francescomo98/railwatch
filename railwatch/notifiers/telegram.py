"""Client Telegram Bot API (stdlib pura, split automatico messaggi lunghi)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import List

MAX_TELEGRAM_CHARS = 4000


def _split_message(text: str, limit: int = MAX_TELEGRAM_CHARS) -> List[str]:
    if len(text) <= limit:
        return [text]
    chunks: List[str] = []
    remaining = text
    while len(remaining) > limit:
        cut = remaining.rfind("\n", 0, limit)
        if cut <= 0:
            cut = limit
        chunks.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip()
    if remaining:
        chunks.append(remaining)
    return chunks


def send_telegram_message(
    bot_token: str,
    chat_id: str,
    html_text: str,
    timeout: float = 15.0,
) -> None:
    if not bot_token or not chat_id:
        raise ValueError("TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID devono essere impostati.")

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    for chunk in _split_message(html_text):
        payload = json.dumps(
            {
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                if not body.get("ok"):
                    raise RuntimeError(f"Telegram API ha rifiutato il messaggio: {body}")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Errore HTTP Telegram ({exc.code}): {detail}") from exc


def fetch_latest_chat_id(bot_token: str, timeout: float = 15.0) -> str:
    """Interroga getUpdates per ricavare il chat_id dall'ultimo messaggio inviato al bot."""
    if not bot_token:
        raise ValueError("TELEGRAM_BOT_TOKEN mancante nel file .env.")
    url = f"https://api.telegram.org/bot{bot_token}/getUpdates"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if not body.get("ok"):
        raise RuntimeError(f"Telegram getUpdates ha risposto con errore: {body}")
    results = body.get("result") or []
    for upd in reversed(results):
        msg = upd.get("message") or upd.get("edited_message") or upd.get("channel_post")
        if msg and isinstance(msg.get("chat"), dict) and "id" in msg["chat"]:
            return str(msg["chat"]["id"])
    raise RuntimeError(
        "Nessun messaggio trovato. Apri la chat del tuo bot su Telegram, premi Avvia (/start) o scrivi 'ciao', poi riprova."
    )


def send_test_telegram(bot_token: str, chat_id: str) -> None:
    msg = (
        "✅ <b>RailWatch collegato correttamente!</b>\n"
        "Riceverai qui:\n"
        "• Mercoledì e Giovedì ~06:10: riepilogo Verona PN → Padova (<code>REG 3483</code> 06:54)\n"
        "• Mercoledì e Giovedì ~06:30: alert di sicurezza prima di uscire (solo se problemi)\n"
        "• Martedì e Mercoledì ~19:30: promemoria scioperi del giorno dopo (solo se presenti)"
    )
    send_telegram_message(bot_token, chat_id, msg)
