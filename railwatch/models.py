"""Modelli dati tipizzati per RailWatch con serializzazione JSON deterministica."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class SourceStatus:
    name: str
    ok: bool
    latency_ms: int = 0
    error: Optional[str] = None
    items_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TrainInfo:
    train_number: int
    category: str
    destination: str
    scheduled_departure: str
    delay_min: Optional[int]  # None se non ancora partito / dato non disponibile
    platform_planned: str
    platform_actual: str
    status: str  # SCHEDULED | ON_TIME | DELAYED | SEVERE_DELAY | CANCELLED
    origin_station_id: str
    is_target: bool = False
    running: bool = False
    not_departed: bool = False
    provvedimento: int = 0
    status_label: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RouteSnapshot:
    route_id: str
    name: str
    origin_station_id: str
    origin_station_name: str
    target_station_id: str
    target_station_name: str
    target_departure_time: str
    target_train_numbers: List[int]
    delay_warn_min: int
    delay_alert_min: int
    status: str  # OK | WARN | ALERT | ERROR
    target_train: Optional[TrainInfo] = None
    preceding_trains: List[TrainInfo] = field(default_factory=list)
    following_trains: List[TrainInfo] = field(default_factory=list)
    corridor_trains: List[TrainInfo] = field(default_factory=list)
    delayed_count: int = 0
    cancelled_count: int = 0
    max_delay_min: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RfiItem:
    title: str
    link: str
    published_at: str  # ISO 8601 in Europe/Rome
    region: str
    feed_type: str  # update | notice
    severity: str  # CRITICAL | WARNING | RESOLVED | INFO
    is_corridor_relevant: bool
    matched_reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class StrikeItem:
    title: str
    start_date: str  # YYYY-MM-DD
    end_date: str  # YYYY-MM-DD
    sector: str
    relevance: str
    region: str
    province: str
    modality: str
    unions: str
    category: str
    timing: str  # ACTIVE_TODAY | STARTS_TOMORROW | UPCOMING
    starts_evening_before: bool = False
    link: str = "https://scioperi.mit.gov.it/mit2/public/scioperi"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RailReport:
    generated_at: str  # ISO 8601 Europe/Rome
    generated_at_label: str
    profile_name: str
    overall_status: str  # OK | WARN | ALERT
    has_morning_alert: bool
    alert_reasons: List[str]
    has_tomorrow_strike: bool
    outbound: RouteSnapshot
    return_route: Optional[RouteSnapshot]
    rfi_corridor_alerts: List[RfiItem]
    rfi_region_alerts: List[RfiItem]
    strikes_today: List[StrikeItem]
    strikes_tomorrow: List[StrikeItem]
    strikes_upcoming: List[StrikeItem]
    sources: List[SourceStatus]
    links: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
