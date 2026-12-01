"""Formattazione compatta in HTML (Telegram/Email) dei report RailWatch."""

from __future__ import annotations

from datetime import date
import html
from typing import List, Optional, Tuple

from railwatch.models import RailReport, RfiItem, StrikeItem, TrainInfo
from railwatch.tz import format_date_it

_STATUS_BADGE = {
    "OK": "🟢 REGOLARE",
    "WARN": "🟡 ATTENZIONE",
    "ALERT": "🔴 CRITICITÀ",
}

_TRAIN_ICON = {
    "ON_TIME": "🟢",
    "SCHEDULED": "⚪",
    "DELAYED": "🟡",
    "SEVERE_DELAY": "🔴",
    "CANCELLED": "⛔",
}

_RFI_ICON = {
    "CRITICAL": "🔴",
    "WARNING": "🟡",
    "INFO": "ℹ️",
    "RESOLVED": "✅",
}


def _esc(text: str) -> str:
    return html.escape(str(text or ""), quote=False)


def _fmt_train_line(t: TrainInfo, highlight: bool = False) -> str:
    icon = _TRAIN_ICON.get(t.status, "⚪")
    plat = t.platform_actual or t.platform_planned
    plat_txt = f" · bin. {_esc(plat)}" if plat else ""
    cat_num = f"{_esc(t.category)} {t.train_number}".strip()
    core = f"{icon} <code>{_esc(t.scheduled_departure)}</code> {cat_num} → {_esc(t.destination)} · <b>{_esc(t.status_label)}</b>{plat_txt}"
    if highlight:
        return f"👉 <b>TUO TRENO:</b> {core}"
    return f"• {core}"


def _fmt_iso_date(iso_date: str) -> str:
    try:
        return format_date_it(date.fromisoformat(iso_date))
    except ValueError:
        return iso_date


def _fmt_strike_block(s: StrikeItem) -> str:
    lines = [
        f"• <b>{_esc(_fmt_iso_date(s.start_date))}</b> — {_esc(s.sector)} ({_esc(s.relevance)}, {_esc(s.region)})"
    ]
    if s.starts_evening_before:
        lines.append("  ⏰ <b>Attenzione:</b> inizio previsto già dalle <b>21:00 della sera precedente</b>")
    if s.modality:
        mod = s.modality if len(s.modality) <= 180 else s.modality[:177] + "..."
        lines.append(f"  Modalità: {_esc(mod)}")
    if s.unions and s.unions != "Non specificati":
        unions = s.unions if len(s.unions) <= 120 else s.unions[:117] + "..."
        lines.append(f"  Sindacati: {_esc(unions)}")
    return "\n".join(lines)


def _fmt_rfi_line(it: RfiItem) -> str:
    icon = _RFI_ICON.get(it.severity, "ℹ️")
    tag = "LIVE" if it.feed_type == "update" else "AVVISO"
    title = it.title if len(it.title) <= 170 else it.title[:167] + "..."
    return f"• {icon} <b>[{tag}]</b> {_esc(title)}"


def format_telegram_message(
    report: RailReport,
    mode: str,
    evening_notify_only_if_strike: bool = True,
) -> Optional[str]:
    """Restituisce il messaggio Telegram in HTML oppure None se non va inviato."""
    if mode == "morning_alert_only" and not report.has_morning_alert:
        return None

    if mode == "evening_strikes":
        if not report.has_tomorrow_strike and evening_notify_only_if_strike:
            return None
        return _format_evening_strikes(report)

    return _format_morning(report, is_safety_check=(mode == "morning_alert_only"))


def _format_morning(report: RailReport, is_safety_check: bool) -> str:
    badge = _STATUS_BADGE.get(report.overall_status, "⚪ STATO")
    if is_safety_check:
        header = f"🚨 <b>RailWatch — Check Pre-Partenza (06:30)</b>\n{badge}"
    else:
        header = f"🚆 <b>RailWatch — Riepilogo Mattutino</b>\n{badge}"

    parts: List[str] = [
        header,
        f"<i>{_esc(report.outbound.name)}</i>",
        f"🕒 {_esc(report.generated_at_label)}",
    ]

    if report.alert_reasons:
        reasons_txt = "\n".join(f"• {_esc(r)}" for r in report.alert_reasons)
        parts.append(f"\n⚠️ <b>Segnalazioni attive:</b>\n{reasons_txt}")

    # Sezione treni compatta
    out = report.outbound
    train_lines: List[str] = []
    if out.status == "ERROR":
        train_lines.append(f"⛔ ViaggiaTreno non raggiungibile: <code>{_esc(out.error or '')}</code>")
    else:
        if out.target_train is not None:
            train_lines.append(_fmt_train_line(out.target_train, highlight=True))
        elif out.target_departure_time:
            nums = ", ".join(str(n) for n in out.target_train_numbers)
            train_lines.append(
                f"ℹ️ Treno target (<code>{_esc(out.target_departure_time)}</code>"
                + (f" · n. {nums}" if nums else "")
                + ") non presente nella finestra partenze corrente."
            )

        if out.preceding_trains:
            train_lines.append("<i>Termometro linea (precedenti):</i>")
            for t in out.preceding_trains:
                train_lines.append(_fmt_train_line(t))

        if out.following_trains:
            label = (
                "<i>Alternativa successiva:</i>"
                if out.target_train is not None
                else "<i>Prossime partenze sulla direttrice:</i>"
            )
            train_lines.append(label)
            for t in out.following_trains:
                train_lines.append(_fmt_train_line(t))

        if not train_lines:
            train_lines.append("Nessuna partenza rilevata nella finestra oraria corrente.")

    parts.append("\n🚉 <b>Treni Verona PN → Padova</b>\n" + "\n".join(train_lines))

    # Sezione RFI direttrice
    rfi_src = next((s for s in report.sources if s.name == "rfi"), None)
    if rfi_src and not rfi_src.ok:
        parts.append(
            f"\n📡 <b>RFI Infomobilità</b>\n⛔ Fonte RFI non raggiungibile: <code>{_esc(rfi_src.error or '')}</code>"
        )
    else:
        corridor_active = [
            it for it in report.rfi_corridor_alerts if it.severity != "RESOLVED"
        ]
        corridor_resolved = [
            it for it in report.rfi_corridor_alerts if it.severity == "RESOLVED"
        ]
        rfi_lines: List[str] = []
        for it in corridor_active[:4]:
            rfi_lines.append(_fmt_rfi_line(it))
        if not rfi_lines and corridor_resolved:
            rfi_lines.append(_fmt_rfi_line(corridor_resolved[0]))
        if not rfi_lines:
            rfi_lines.append("✅ Nessuna anomalia attiva sulla direttrice Verona–Vicenza–Padova–Venezia.")
        parts.append("\n📡 <b>RFI Infomobilità (Direttrice)</b>\n" + "\n".join(rfi_lines))

    # Sezione Scioperi MIT
    mit_src = next((s for s in report.sources if s.name == "mit_strikes"), None)
    if mit_src and not mit_src.ok:
        parts.append(
            f"\n📢 <b>Scioperi MIT</b>\n⛔ Portale MIT non raggiungibile: <code>{_esc(mit_src.error or '')}</code>"
        )
    else:
        strike_lines: List[str] = []
        if report.strikes_today:
            strike_lines.append("🔴 <b>IN CORSO OGGI:</b>")
            strike_lines.extend(_fmt_strike_block(s) for s in report.strikes_today)
        if report.strikes_tomorrow:
            strike_lines.append("🟠 <b>DOMANI:</b>")
            strike_lines.extend(_fmt_strike_block(s) for s in report.strikes_tomorrow)
        if report.strikes_upcoming:
            strike_lines.append("🟡 <b>Prossimi 7 giorni:</b>")
            strike_lines.extend(_fmt_strike_block(s) for s in report.strikes_upcoming[:3])
        if not strike_lines:
            strike_lines.append("✅ Nessuno sciopero ferroviario nei prossimi 7 giorni.")
        parts.append("\n📢 <b>Scioperi (MIT)</b>\n" + "\n".join(strike_lines))

    # Link rapidi
    link_bits: List[str] = []
    if report.links.get("dashboard"):
        link_bits.append(f'<a href="{_esc(report.links["dashboard"])}">Dashboard</a>')
    link_bits.append(f'<a href="{_esc(report.links["viaggiatreno"])}">ViaggiaTreno</a>')
    link_bits.append(f'<a href="{_esc(report.links["rfi"])}">RFI</a>')
    link_bits.append(f'<a href="{_esc(report.links["mit_strikes"])}">MIT Scioperi</a>')
    parts.append("\n🔗 " + " · ".join(link_bits))

    return "\n".join(parts)


def _format_evening_strikes(report: RailReport) -> str:
    parts: List[str] = [
        "📢 <b>RailWatch — Promemoria Sciopero per Domani</b>",
        f"<i>{_esc(report.outbound.name)}</i>",
        f"🕒 {_esc(report.generated_at_label)}",
    ]

    if report.strikes_tomorrow:
        starts_tonight = any(s.starts_evening_before for s in report.strikes_tomorrow)
        if starts_tonight:
            parts.append(
                "\n🚨 <b>Attenzione:</b> lo sciopero ferroviario di domani inizia già <b>questa sera alle 21:00</b>!"
            )
        else:
            parts.append("\n⚠️ <b>Sciopero previsto per domani:</b>")
        parts.extend(_fmt_strike_block(s) for s in report.strikes_tomorrow)
    else:
        parts.append("\n✅ Nessuno sciopero ferroviario previsto per domani.")

    link_bits = [f'<a href="{_esc(report.links["mit_strikes"])}">Portale MIT Scioperi</a>']
    if report.links.get("dashboard"):
        link_bits.insert(0, f'<a href="{_esc(report.links["dashboard"])}">Dashboard</a>')
    parts.append("\n🔗 " + " · ".join(link_bits))
    return "\n".join(parts)


def format_email_subject_and_html(
    report: RailReport,
    mode: str,
    evening_notify_only_if_strike: bool = True,
) -> Optional[Tuple[str, str]]:
    """Prepara oggetto e corpo HTML per eventuale invio SMTP opzionale."""
    tg_html = format_telegram_message(report, mode, evening_notify_only_if_strike)
    if tg_html is None:
        return None
    badge = _STATUS_BADGE.get(report.overall_status, report.overall_status)
    if mode == "evening_strikes":
        subject = f"[RailWatch] Promemoria Sciopero Ferroviario per domani — {report.generated_at_label}"
    elif mode == "morning_alert_only":
        subject = f"[RailWatch] ALERT 06:30 {badge} — {report.outbound.name}"
    else:
        subject = f"[RailWatch] {badge} — {report.outbound.name}"
    html_body = (
        "<html><body style='font-family:Segoe UI,Arial,sans-serif;line-height:1.5;color:#111'>"
        + tg_html.replace("\n", "<br/>")
        + "</body></html>"
    )
    return subject, html_body
