"""Procedura guidata locale per salvare .env, ricavare chat_id e testare Telegram."""

from __future__ import annotations

from pathlib import Path
import sys

from railwatch.config import PROJECT_ROOT
from railwatch.notifiers.telegram import fetch_latest_chat_id, send_test_telegram


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    print("=== RailWatch — Configurazione Guidata Telegram ===\n")
    print("1) Assicurati di aver aperto la chat del tuo bot su Telegram e premuto AVVIA (/start).")
    token = input("2) Incolla qui il token di @BotFather e premi Invio: ").strip()

    if not token or ":" not in token:
        print("\nERRORE: token non valido (deve avere il formato 123456789:AA...).")
        return 1

    print("\nRicerca automatica del TELEGRAM_CHAT_ID in corso...")
    try:
        chat_id = fetch_latest_chat_id(token)
    except Exception as exc:
        print(f"\nERRORE: {exc}")
        print("Apri la chat del bot su Telegram, invia '/start' o 'ciao', poi rilancia setup_telegram.bat.")
        return 1

    env_path: Path = PROJECT_ROOT / ".env"
    env_path.write_text(
        "# Generato da setup_telegram.py (NON committare su GitHub!)\n"
        f"TELEGRAM_BOT_TOKEN={token}\n"
        f"TELEGRAM_CHAT_ID={chat_id}\n",
        encoding="utf-8",
    )
    print(f"OK: salvato {env_path} (TELEGRAM_CHAT_ID={chat_id})")

    print("Invio messaggio di test su Telegram...")
    send_test_telegram(token, chat_id)
    print("\n✅ Fatto! Controlla Telegram: dovresti aver appena ricevuto il messaggio di conferma di RailWatch.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
