"""Gestione timezone Europe/Rome (CET/CEST) e guard per cron UTC di GitHub Actions."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any, Dict, Tuple

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore
    ZoneInfoNotFoundError = Exception  # type: ignore

WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAY_LABELS_IT = [
    "Lunedì",
    "Martedì",
    "Mercoledì",
    "Giovedì",
    "Venerdì",
    "Sabato",
    "Domenica",
]


def _last_sunday_of_month(year: int, month: int) -> date:
    """Restituisce l'ultima domenica del mese (regola UE per passaggio CET/CEST)."""
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    last_day = next_month - timedelta(days=1)
    # weekday(): Monday=0 ... Sunday=6
    offset = (last_day.weekday() + 1) % 7
    return last_day - timedelta(days=offset)


class _FallbackEuropeRome(tzinfo):
    """Implementazione stdlib conforme alle regole UE per Europe/Rome (CET/CEST).

    Usata automaticamente su Windows quando il pacchetto opzionale `tzdata` non è installato.
    Passaggio a CEST (+02:00): ultima domenica di marzo alle 01:00 UTC (02:00 -> 03:00 locali).
    Ritorno a CET (+01:00): ultima domenica di ottobre alle 01:00 UTC (03:00 -> 02:00 locali).
    """

    def _is_dst(self, dt: datetime | None) -> bool:
        if dt is None:
            return False
        year = dt.year
        # Calcoliamo le soglie in ora standard CET (+1h rispetto a 01:00 UTC => 02:00 CET)
        dst_start = datetime(
            year, 3, _last_sunday_of_month(year, 3).day, 2, 0, 0
        )
        dst_end = datetime(
            year, 10, _last_sunday_of_month(year, 10).day, 2, 0, 0
        )
        naive = dt.replace(tzinfo=None)
        if dt.tzinfo is self:
            # Con dt espresso in ora locale, l'ambiguità dell'ora 02:00-03:00 di ottobre è risolta con fold
            if dst_start <= naive < dst_end:
                return True
            if naive >= dst_end and naive < dst_end + timedelta(hours=1):
                return dt.fold == 0
            return False
        return dst_start <= naive < dst_end

    def utcoffset(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=2 if self._is_dst(dt) else 1)

    def dst(self, dt: datetime | None) -> timedelta:
        return timedelta(hours=1 if self._is_dst(dt) else 0)

    def tzname(self, dt: datetime | None) -> str:
        return "CEST" if self._is_dst(dt) else "CET"

    def fromutc(self, dt: datetime) -> datetime:
        """Converte un datetime UTC (con tzinfo=self) nell'ora locale corretta."""
        if dt.tzinfo is not self:
            raise ValueError("fromutc: dt.tzinfo is not self")
        utc_naive = dt.replace(tzinfo=None)
        year = utc_naive.year
        dst_start_utc = datetime(
            year, 3, _last_sunday_of_month(year, 3).day, 1, 0, 0
        )
        dst_end_utc = datetime(
            year, 10, _last_sunday_of_month(year, 10).day, 1, 0, 0
        )
        if dst_start_utc <= utc_naive < dst_end_utc:
            return (utc_naive + timedelta(hours=2)).replace(tzinfo=self, fold=0)
        # Durante l'ora ripetuta (01:00-02:00 UTC di fine ottobre) siamo già in CET con fold=1
        fold = 1 if dst_end_utc <= utc_naive < dst_end_utc + timedelta(hours=1) else 0
        return (utc_naive + timedelta(hours=1)).replace(tzinfo=self, fold=fold)


_FALLBACK_ROME = _FallbackEuropeRome()


def get_rome_tz() -> tzinfo:
    """Restituisce ZoneInfo('Europe/Rome') se disponibile, altrimenti il fallback deterministico."""
    if ZoneInfo is not None:
        try:
            return ZoneInfo("Europe/Rome")
        except ZoneInfoNotFoundError:
            pass
    return _FALLBACK_ROME


def now_rome() -> datetime:
    """Restituisce l'istante corrente nel fuso orario Europe/Rome."""
    return datetime.now(timezone.utc).astimezone(get_rome_tz())


def to_rome(dt: datetime) -> datetime:
    """Converte un datetime aware (o naive assunto UTC) in Europe/Rome."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(get_rome_tz())


def weekday_key(dt: datetime) -> str:
    return WEEKDAY_KEYS[dt.weekday()]


def format_date_it(d: date) -> str:
    return f"{WEEKDAY_LABELS_IT[d.weekday()]} {d.strftime('%d/%m/%Y')}"


def should_run_now(
    mode: str, schedule_cfg: Dict[str, Any], now_dt: datetime | None = None
) -> Tuple[bool, str]:
    """Verifica se lo scheduler deve procedere per `mode` nell'ora locale Europe/Rome.

    Permette di usare il doppio cron UTC su GitHub Actions (es. 04:xx e 05:xx UTC)
    garantendo esattamente una sola esecuzione nell'ora locale italiana sia in CET sia in CEST.
    """
    current = to_rome(now_dt) if now_dt is not None else now_rome()
    day = weekday_key(current)
    hour = current.hour

    if mode in ("morning", "morning_alert_only"):
        allowed_days = [d.lower() for d in schedule_cfg.get("morning_days", ["wed", "thu"])]
        target_hour = int(schedule_cfg.get("morning_hour", 6))
        if day not in allowed_days:
            return False, f"Giorno locale '{day}' non incluso in morning_days={allowed_days}."
        if hour != target_hour:
            return (
                False,
                f"Ora locale Europe/Rome {current.strftime('%H:%M')} diversa da morning_hour={target_hour:02d}.",
            )
        return True, f"Finestra mattutina valida ({day} {current.strftime('%H:%M')} Europe/Rome)."

    if mode == "evening_strikes":
        allowed_days = [
            d.lower() for d in schedule_cfg.get("evening_strike_days", ["tue", "wed"])
        ]
        target_hour = int(schedule_cfg.get("evening_strike_hour", 19))
        if day not in allowed_days:
            return (
                False,
                f"Giorno locale '{day}' non incluso in evening_strike_days={allowed_days}.",
            )
        if hour != target_hour:
            return (
                False,
                f"Ora locale Europe/Rome {current.strftime('%H:%M')} diversa da evening_strike_hour={target_hour:02d}.",
            )
        return True, f"Finestra serale scioperi valida ({day} {current.strftime('%H:%M')} Europe/Rome)."

    return True, f"Modalità '{mode}' non vincolata a finestra oraria."
