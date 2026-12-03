"""Entrypoint CLI di RailWatch per esecuzioni manuali e GitHub Actions."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional

from railwatch.calendar_guard import should_run_for_calendar
from railwatch.config import DEFAULT_OUTPUT_PATH, load_config, load_dotenv
from railwatch.notifiers.email_smtp import send_email_smtp
from railwatch.notifiers.formatter import (
    format_email_subject_and_html,
    format_telegram_message,
)
from railwatch.notifiers.telegram import (
    fetch_latest_chat_id,
    send_telegram_message,
    send_test_telegram,
)
from railwatch.report import generate_report, save_report
from railwatch.tz import should_run_now


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="railwatch",
        description="Monitoraggio ferroviario Verona PN <-> Padova (ViaggiaTreno, RFI, MIT).",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Percorso al file config.json (default: ./config.json).",
    )
    parser.add_argument(
        "--mode",
        choices=["morning", "morning_alert_only", "evening_strikes", "snapshot"],
        default="morning",
        help="Modalità di esecuzione e notifica.",
    )
    parser.add_argument(
        "--respect-schedule",
        action="store_true",
        help="Salta l'esecuzione se l'ora locale Europe/Rome è fuori dalla finestra pianificata.",
    )
    parser.add_argument(
        "--respect-calendar",
        action="store_true",
        help="Salta l'esecuzione se il giorno di riferimento è festivo, in pausa o fuori periodo lezioni.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Genera il report e stampa l'anteprima della notifica senza inviarla.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Percorso JSON dello snapshot per la dashboard web.",
    )
    parser.add_argument(
        "--get-chat-id",
        action="store_true",
        help="Ricava il TELEGRAM_CHAT_ID dall'ultimo messaggio inviato al bot.",
    )
    parser.add_argument(
        "--test-telegram",
        action="store_true",
        help="Invia un messaggio di prova su Telegram per verificare le credenziali.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    # Su Windows assicura output UTF-8 pulito per emoji/simboli
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    load_dotenv()
    args = build_parser().parse_args(argv)

    if args.get_chat_id:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = fetch_latest_chat_id(token)
        print(f"TELEGRAM_CHAT_ID trovato: {chat_id}")
        return 0

    if args.test_telegram:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        send_test_telegram(token, chat_id)
        print("Messaggio di test Telegram inviato con successo.")
        return 0

    cfg = load_config(args.config)

    if args.respect_schedule:
        ok, reason = should_run_now(args.mode, cfg.get("schedule", {}))
        print(f"[Schedule Guard] {reason}")
        if not ok:
            return 0

    if args.respect_calendar:
        ok, reason = should_run_for_calendar(args.mode, cfg.get("calendar", {}))
        print(f"[Calendar Guard] {reason}")
        if not ok:
            return 0

    print(f"[RailWatch] Generazione report (mode={args.mode})...")
    report = generate_report(cfg)
    saved_path = save_report(report, args.output)
    print(f"[RailWatch] Snapshot salvato in {saved_path} | Stato: {report.overall_status}")

    if args.mode == "snapshot":
        return 0

    notif_cfg = cfg.get("notifications", {})
    evening_only = bool(cfg.get("schedule", {}).get("evening_notify_only_if_strike", True))
    tg_message = format_telegram_message(
        report, mode=args.mode, evening_notify_only_if_strike=evening_only
    )

    if tg_message is None:
        print(f"[RailWatch] Nessuna notifica necessaria per mode='{args.mode}' (silenzioso).")
        return 0

    if args.dry_run:
        print("\n--- ANTEPRIMA NOTIFICA (DRY-RUN) ---")
        print(tg_message)
        print("--- FINE ANTEPRIMA ---\n")
        return 0

    sent_any = False

    if notif_cfg.get("telegram_enabled", True):
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        if not token or not chat_id:
            print(
                "[RailWatch] ERRORE: telegram_enabled=true ma TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID mancanti.",
                file=sys.stderr,
            )
            return 2
        send_telegram_message(token, chat_id, tg_message)
        print("[RailWatch] Notifica Telegram inviata.")
        sent_any = True

    if notif_cfg.get("email_enabled", False):
        email_payload = format_email_subject_and_html(
            report, mode=args.mode, evening_notify_only_if_strike=evening_only
        )
        if email_payload:
            subject, html_body = email_payload
            send_email_smtp(
                host=os.environ.get("SMTP_HOST", ""),
                port=int(os.environ.get("SMTP_PORT", "587")),
                user=os.environ.get("SMTP_USER", ""),
                password=os.environ.get("SMTP_PASS", ""),
                to_addr=os.environ.get("EMAIL_TO", ""),
                from_addr=os.environ.get("EMAIL_FROM", ""),
                subject=subject,
                html_body=html_body,
            )
            print("[RailWatch] Notifica Email SMTP inviata.")
            sent_any = True

    if not sent_any:
        print("[RailWatch] Nessun canale di notifica abilitato in config.json.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
