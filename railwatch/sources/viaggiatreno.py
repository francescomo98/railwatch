"""Connettore HTTPS per le API REST di ViaggiaTreno (partenze, stazioni, ritardi)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import urllib.parse

from railwatch.models import RouteSnapshot, TrainInfo
from railwatch.sources.http_client import fetch_json

BASE_URL = "https://www.viaggiatreno.it/infomobilita/resteasy/viaggiatreno"

_EN_WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_EN_MONTHS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def format_viaggiatreno_date(dt: datetime) -> str:
    """Formatta la data nel formato JS GMT atteso da ViaggiaTreno (locale-indipendente)."""
    utc_dt = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    wd = _EN_WEEKDAYS[utc_dt.weekday()]
    mo = _EN_MONTHS[utc_dt.month - 1]
    return f"{wd} {mo} {utc_dt.day:02d} {utc_dt.year:04d} {utc_dt.hour:02d}:{utc_dt.minute:02d}:{utc_dt.second:02d} GMT+0000"


def search_stations(query: str, timeout: float = 10.0) -> List[Dict[str, Any]]:
    """Cerca stazioni ViaggiaTreno per nome e restituisce id (es. S02430) e nome."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []
    encoded = urllib.parse.quote(cleaned)
    url = f"{BASE_URL}/cercaStazione/{encoded}"
    data = fetch_json(url, timeout=timeout, retries=1)
    if not isinstance(data, list):
        return []
    return [
        {
            "id": str(item.get("id", "")),
            "name": str(item.get("nomeLungo") or item.get("nomeBreve") or ""),
            "short_name": str(item.get("nomeBreve") or ""),
        }
        for item in data
        if item.get("id")
    ]


def fetch_departures(
    station_id: str, when_dt: datetime, timeout: float = 15.0
) -> List[Dict[str, Any]]:
    """Scarica il tabellone partenze JSON per una stazione ViaggiaTreno."""
    dt_str = urllib.parse.quote(format_viaggiatreno_date(when_dt))
    url = f"{BASE_URL}/partenze/{urllib.parse.quote(station_id)}/{dt_str}"
    data = fetch_json(url, timeout=timeout, retries=1)
    if not isinstance(data, list):
        return []
    return data


def _hhmm_to_minutes(hhmm: str) -> Optional[int]:
    if not hhmm or ":" not in hhmm:
        return None
    parts = hhmm.strip().split(":")
    try:
        return int(parts[0]) * 60 + int(parts[1])
    except (ValueError, IndexError):
        return None


def parse_train_entry(
    raw: Dict[str, Any],
    target_train_numbers: List[int],
    target_departure_time: str,
    delay_warn_min: int,
    delay_alert_min: int,
) -> TrainInfo:
    """Converte un record JSON di ViaggiaTreno in TrainInfo classificato."""
    try:
        train_num = int(raw.get("numeroTreno", 0))
    except (TypeError, ValueError):
        train_num = 0

    category = str(raw.get("categoria") or "").strip() or "TRENO"
    destination = str(raw.get("destinazione") or "").strip()
    scheduled = str(raw.get("compOrarioPartenza") or "").strip()

    raw_delay = raw.get("ritardo")
    delay_min: Optional[int]
    if raw_delay is None or raw_delay == "":
        delay_min = None
    else:
        try:
            delay_min = int(raw_delay)
        except (TypeError, ValueError):
            delay_min = None

    platform_planned = str(raw.get("binarioProgrammatoPartenzaDescrizione") or "").strip()
    platform_actual = str(raw.get("binarioEffettivoPartenzaDescrizione") or "").strip()

    try:
        provvedimento = int(raw.get("provvedimento") or 0)
    except (TypeError, ValueError):
        provvedimento = 0

    running = bool(raw.get("circolante", False))
    not_departed = bool(raw.get("nonPartito", False))
    origin_station_id = str(raw.get("codOrigine") or "").strip()

    is_target = (train_num in target_train_numbers) or (
        bool(target_departure_time) and scheduled == target_departure_time
    )

    if provvedimento == 1:
        status = "CANCELLED"
        status_label = "Soppresso"
    elif provvedimento in (2, 3):
        status = "CANCELLED"
        status_label = "Variazione / Limitato"
    elif delay_min is None:
        status = "SCHEDULED"
        status_label = "Programmato"
    elif delay_min >= delay_alert_min:
        status = "SEVERE_DELAY"
        status_label = f"+{delay_min} min (critico)"
    elif delay_min >= delay_warn_min:
        status = "DELAYED"
        status_label = f"+{delay_min} min"
    elif delay_min > 0:
        status = "ON_TIME"
        status_label = f"+{delay_min} min (lieve)"
    else:
        status = "ON_TIME"
        status_label = "In orario"

    return TrainInfo(
        train_number=train_num,
        category=category,
        destination=destination,
        scheduled_departure=scheduled,
        delay_min=delay_min,
        platform_planned=platform_planned,
        platform_actual=platform_actual,
        status=status,
        origin_station_id=origin_station_id,
        is_target=is_target,
        running=running,
        not_departed=not_departed,
        provvedimento=provvedimento,
        status_label=status_label,
    )


def build_route_snapshot(
    route_cfg: Dict[str, Any], raw_departures: List[Dict[str, Any]]
) -> RouteSnapshot:
    """Costruisce lo snapshot della tratta con treno target, termometro linea e alternative."""
    dest_filters = [
        f.strip().upper()
        for f in route_cfg.get("destination_filters", [])
        if str(f).strip()
    ]
    target_nums = [int(n) for n in route_cfg.get("target_train_numbers", [])]
    target_time = str(route_cfg.get("target_departure_time") or "").strip()
    warn_min = int(route_cfg.get("delay_warn_min", 5))
    alert_min = int(route_cfg.get("delay_alert_min", 15))
    prec_count = int(route_cfg.get("preceding_trains_count", 2))
    foll_count = int(route_cfg.get("following_trains_count", 1))

    corridor_trains: List[TrainInfo] = []
    for raw in raw_departures:
        train = parse_train_entry(
            raw=raw,
            target_train_numbers=target_nums,
            target_departure_time=target_time,
            delay_warn_min=warn_min,
            delay_alert_min=alert_min,
        )
        dest_up = train.destination.upper()
        matches_filter = (
            train.is_target
            or not dest_filters
            or any(f in dest_up for f in dest_filters)
        )
        if matches_filter:
            corridor_trains.append(train)

    # Ordiniamo per orario programmato
    corridor_trains.sort(
        key=lambda t: (_hhmm_to_minutes(t.scheduled_departure) or 9999, t.train_number)
    )

    target_train: Optional[TrainInfo] = next(
        (t for t in corridor_trains if t.train_number in target_nums), None
    )
    if target_train is None and target_time:
        target_train = next(
            (t for t in corridor_trains if t.scheduled_departure == target_time), None
        )

    preceding_trains: List[TrainInfo] = []
    following_trains: List[TrainInfo] = []

    if target_train is not None:
        idx = corridor_trains.index(target_train)
        preceding_trains = corridor_trains[max(0, idx - prec_count) : idx]
        following_trains = corridor_trains[idx + 1 : idx + 1 + foll_count]
    elif target_time and corridor_trains:
        target_mins = _hhmm_to_minutes(target_time)
        if target_mins is not None:
            before = [
                t
                for t in corridor_trains
                if (_hhmm_to_minutes(t.scheduled_departure) or 9999) < target_mins
            ]
            after = [
                t
                for t in corridor_trains
                if (_hhmm_to_minutes(t.scheduled_departure) or -1) > target_mins
            ]
            preceding_trains = before[-prec_count:] if prec_count > 0 else []
            following_trains = after[:foll_count] if foll_count > 0 else []
    else:
        # Nessun treno target configurato (es. tratta ritorno generica): primi treni disponibili
        following_trains = corridor_trains[: prec_count + foll_count]

    # Valutiamo i treni rilevanti per il semaforo: target + adiacenti (o tutti i primi se senza target)
    monitored_subset: List[TrainInfo] = []
    if target_train is not None:
        monitored_subset.append(target_train)
    monitored_subset.extend(preceding_trains)
    monitored_subset.extend(following_trains)
    if not monitored_subset:
        monitored_subset = corridor_trains[:5]

    delayed_count = sum(
        1 for t in monitored_subset if t.status in ("DELAYED", "SEVERE_DELAY")
    )
    cancelled_count = sum(1 for t in monitored_subset if t.status == "CANCELLED")
    delays = [t.delay_min for t in monitored_subset if t.delay_min is not None]
    max_delay = max(delays) if delays else 0

    if cancelled_count > 0 or max_delay >= alert_min:
        route_status = "ALERT"
    elif delayed_count > 0:
        route_status = "WARN"
    else:
        route_status = "OK"

    return RouteSnapshot(
        route_id=str(route_cfg.get("id", "route")),
        name=str(route_cfg.get("name", "Tratta")),
        origin_station_id=str(route_cfg.get("origin_station_id", "")),
        origin_station_name=str(route_cfg.get("origin_station_name", "")),
        target_station_id=str(route_cfg.get("target_station_id", "")),
        target_station_name=str(route_cfg.get("target_station_name", "")),
        target_departure_time=target_time,
        target_train_numbers=target_nums,
        delay_warn_min=warn_min,
        delay_alert_min=alert_min,
        status=route_status,
        target_train=target_train,
        preceding_trains=preceding_trains,
        following_trains=following_trains,
        corridor_trains=corridor_trains,
        delayed_count=delayed_count,
        cancelled_count=cancelled_count,
        max_delay_min=max_delay,
    )
