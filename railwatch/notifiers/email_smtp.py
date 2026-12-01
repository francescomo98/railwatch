"""Client SMTP opzionale (disattivato di default, abilitabile in config.json)."""

from __future__ import annotations

from email.message import EmailMessage
import smtplib


def send_email_smtp(
    host: str,
    port: int,
    user: str,
    password: str,
    to_addr: str,
    subject: str,
    html_body: str,
    from_addr: str = "",
) -> None:
    if not host or not user or not password or not to_addr:
        raise ValueError("Parametri SMTP incompleti (SMTP_HOST, SMTP_USER, SMTP_PASS, EMAIL_TO).")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr or user
    msg["To"] = to_addr
    msg.set_content("Visualizza questa email con un client HTML per il report RailWatch.")
    msg.add_alternative(html_body, subtype="html")

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=15) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls()
            server.login(user, password)
            server.send_message(msg)
