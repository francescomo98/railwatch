"""Filtro calendario reale: festività italiane, patrono locale e periodi di lezione."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from railwatch.tz import now_rome, to_rome


def easter_sunday(year: int) -> date:
    """Calcola la Domenica di Pasqua nel calendario gregoriano (Meeus/Jones/Butcher)."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l_val = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_val) // 451
    month = (h + l_val - 7 * m + 114) // 31
    day = ((h + l_val - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def italian_national_holidays(year: int) -> Dict[date, str]:
    """Restituisce la mappa {data: nome} delle festività nazionali italiane per l'anno dato."""
    easter = easter_sunday(year)
    easter_monday = easter + timedelta(days=1)
    return {
        date(year, 1, 1): "Capodanno",
        date(year, 1, 6): "Epifania",
        easter: "Pasqua",
        easter_monday: "Lunedì dell'Angelo (Pasquetta)",
        date(year, 4, 25): "Festa della Liberazione",
        date(year, 5, 1): "Festa dei Lavoratori",
        date(year, 6, 2): "Festa della Repubblica",
        date(year, 8, 15): "Ferragosto",
        date(year, 11, 1): "Ognissanti",
        date(year, 12, 8): "Immacolata Concezione",
        date(year, 12, 25): "Natale",
        date(year, 12, 26): "Santo Stefano",
    }


def _parse_iso_date(value: str) -> date:
    return date.fromisoformat(value.strip())


def _match_single_date(target: date, entries: List[Any]) -> Optional[str]:
    for item in entries:
        if isinstance(item, str):
            if _parse_iso_date(item) == target:
                return item.strip()
        elif isinstance(item, dict) and item.get("date"):
            if _parse_iso_date(str(item["date"])) == target:
                return str(item.get("name") or item["date"])
    return None


def _match_date_range(target: date, ranges: List[Dict[str, Any]]) -> Optional[str]:
    for item in ranges:
        if not isinstance(item, dict):
            continue
        start_raw = item.get("start")
        end_raw = item.get("end")
        if not start_raw or not end_raw:
            continue
        start = _parse_iso_date(str(start_raw))
        end = _parse_iso_date(str(end_raw))
        if start <= target <= end:
            return str(item.get("name") or f"{start.isoformat()}..{end.isoformat()}")
    return None


def _match_recurring_holiday(target: date, recurring: List[Dict[str, Any]]) -> Optional[str]:
    for item in recurring:
        if not isinstance(item, dict):
            continue
        month = int(item.get("month", 0))
        day = int(item.get("day", 0))
        if target.month == month and target.day == day:
            return str(item.get("name") or f"{day:02d}/{month:02d}")
    return None


def is_travel_day(target_date: date, calendar_cfg: Dict[str, Any]) -> Tuple[bool, str]:
    """Valuta se `target_date` è un giorno di viaggio/lezione attivo secondo `calendar_cfg`.

    Ordine di priorità:
    1. Se `enabled` è False -> attivo.
    2. `extra_active_dates` -> attivo (forza un singolo giorno, es. appello d'esame).
    3. `skip_dates` -> saltato.
    4. `skip_ranges` -> saltato (es. vacanze natalizie/pasquali).
    5. Festività nazionali italiane (se `skip_italian_holidays=true`) -> saltato.
    6. `recurring_holidays` (es. Patrono di Padova 13 giugno) -> saltato.
    7. `active_periods` (se configurati, deve ricadere in almeno un semestre attivo).
    """
    if not calendar_cfg or not calendar_cfg.get("enabled", True):
        return True, f"Filtro calendario disabilitato ({target_date.isoformat()})."

    extra_match = _match_single_date(target_date, calendar_cfg.get("extra_active_dates", []))
    if extra_match is not None:
        return True, f"Giorno forzato attivo ({extra_match}, {target_date.isoformat()})."

    skip_match = _match_single_date(target_date, calendar_cfg.get("skip_dates", []))
    if skip_match is not None:
        return False, f"Giorno escluso in skip_dates: {skip_match} ({target_date.isoformat()})."

    skip_range = _match_date_range(target_date, calendar_cfg.get("skip_ranges", []))
    if skip_range is not None:
        return False, f"Periodo di sospensione: {skip_range} ({target_date.isoformat()})."

    if calendar_cfg.get("skip_italian_holidays", True):
        holidays = italian_national_holidays(target_date.year)
        if target_date in holidays:
            return (
                False,
                f"Festività nazionale italiana: {holidays[target_date]} ({target_date.isoformat()}).",
            )

    rec_match = _match_recurring_holiday(target_date, calendar_cfg.get("recurring_holidays", []))
    if rec_match is not None:
        return False, f"Festività ricorrente: {rec_match} ({target_date.isoformat()})."

    active_periods = calendar_cfg.get("active_periods", [])
    if active_periods:
        period_match = _match_date_range(target_date, active_periods)
        if period_match is None:
            return (
                False,
                f"Data {target_date.isoformat()} fuori dai periodi di lezione attivi.",
            )
        return True, f"Giorno di lezione attivo ({period_match}, {target_date.isoformat()})."

    return True, f"Giorno attivo ({target_date.isoformat()})."


def should_run_for_calendar(
    mode: str,
    calendar_cfg: Dict[str, Any],
    now_dt: datetime | None = None,
) -> Tuple[bool, str]:
    """Verifica il filtro calendario rispetto alla modalità (`morning` -> oggi, `evening_strikes` -> domani)."""
    current = to_rome(now_dt) if now_dt is not None else now_rome()

    if mode in ("morning", "morning_alert_only"):
        target = current.date()
        ok, reason = is_travel_day(target, calendar_cfg)
        return ok, f"[oggi {target.isoformat()}] {reason}"

    if mode == "evening_strikes":
        target = current.date() + timedelta(days=1)
        ok, reason = is_travel_day(target, calendar_cfg)
        return ok, f"[domani {target.isoformat()}] {reason}"

    return True, f"Modalità '{mode}' non soggetta a filtro calendario."
