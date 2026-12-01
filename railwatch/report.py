"""Aggregatore principale: interroga le fonti in parallelo e produce il RailReport."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional, Tuple, TypeVar

from railwatch.models import (
    RailReport,
    RfiItem,
    RouteSnapshot,
    SourceStatus,
    StrikeItem,
)
from railwatch.sources.mit_strikes import MIT_STRIKES_WEB_URL, fetch_mit_strikes
from railwatch.sources.rfi import fetch_rfi_alerts
from railwatch.sources.viaggiatreno import build_route_snapshot, fetch_departures
from railwatch.tz import format_date_it, now_rome, to_rome

T = TypeVar("T")


def _timed_call(name: str, fn: Callable[[], T]) -> Tuple[Optional[T], SourceStatus]:
    t0 = time.perf_counter()
    try:
        result = fn()
        elapsed = int((time.perf_counter() - t0) * 1000)
        count = len(result) if isinstance(result, list) else 1
        return result, SourceStatus(name=name, ok=True, latency_ms=elapsed, items_count=count)
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return None, SourceStatus(
            name=name,
            ok=False,
            latency_ms=elapsed,
            error=str(exc),
            items_count=0,
        )


def _error_route_snapshot(route_cfg: Dict[str, Any], error_msg: str) -> RouteSnapshot:
    return RouteSnapshot(
        route_id=str(route_cfg.get("id", "route")),
        name=str(route_cfg.get("name", "Tratta")),
        origin_station_id=str(route_cfg.get("origin_station_id", "")),
        origin_station_name=str(route_cfg.get("origin_station_name", "")),
        target_station_id=str(route_cfg.get("target_station_id", "")),
        target_station_name=str(route_cfg.get("target_station_name", "")),
        target_departure_time=str(route_cfg.get("target_departure_time") or ""),
        target_train_numbers=[int(n) for n in route_cfg.get("target_train_numbers", [])],
        delay_warn_min=int(route_cfg.get("delay_warn_min", 5)),
        delay_alert_min=int(route_cfg.get("delay_alert_min", 15)),
        status="ERROR",
        error=error_msg,
    )


def evaluate_report(
    cfg: Dict[str, Any],
    outbound: RouteSnapshot,
    return_route: Optional[RouteSnapshot],
    rfi_items: List[RfiItem],
    strike_items: List[StrikeItem],
    sources: List[SourceStatus],
    generated_dt: datetime,
) -> RailReport:
    """Calcola stato semaforico, flag di alert mattutino/serale e struttura finale."""
    rfi_corridor = [it for it in rfi_items if it.is_corridor_relevant]
    rfi_region = list(rfi_items)

    strikes_today = [s for s in strike_items if s.timing == "ACTIVE_TODAY"]
    strikes_tomorrow = [s for s in strike_items if s.timing == "STARTS_TOMORROW"]
    strikes_upcoming = [s for s in strike_items if s.timing == "UPCOMING"]

    alert_reasons: List[str] = []

    # 1. Errori su fonti principali (Andata, RFI, MIT) -> segnala sempre
    for src in sources:
        if src.name in ("viaggiatreno_outbound", "rfi", "mit_strikes") and not src.ok:
            alert_reasons.append(f"Fonte {src.name} non raggiungibile")

    # 2. Stato tratta andata (ritardi >= soglia o soppressioni)
    if outbound.status == "ERROR":
        if "Fonte viaggiatreno_outbound non raggiungibile" not in alert_reasons:
            alert_reasons.append("Tabellone partenze Verona Porta Nuova non disponibile")
    else:
        if outbound.cancelled_count > 0:
            alert_reasons.append(
                f"{outbound.cancelled_count} treno/i soppresso o con variazione sulla tratta"
            )
        if outbound.delayed_count > 0:
            alert_reasons.append(
                f"{outbound.delayed_count} treno/i in ritardo ≥ {outbound.delay_warn_min} min (max +{outbound.max_delay_min} min)"
            )

    # 3. Anomalie RFI attive (updates non risolti) sulla direttrice
    active_corridor_updates = [
        it
        for it in rfi_corridor
        if it.feed_type == "update" and it.severity in ("CRITICAL", "WARNING")
    ]
    if active_corridor_updates:
        crit_n = sum(1 for it in active_corridor_updates if it.severity == "CRITICAL")
        if crit_n > 0:
            alert_reasons.append(
                f"{crit_n} anomalia/e RFI critica/e attiva/e sulla direttrice"
            )
        else:
            alert_reasons.append(
                f"{len(active_corridor_updates)} rallentamento/i RFI attivo/i sulla direttrice"
            )

    # 4. Scioperi attivi oggi
    if strikes_today:
        alert_reasons.append(
            f"{len(strikes_today)} sciopero/i ferroviario/generale in corso oggi"
        )

    # Calcolo semaforo globale
    has_source_error = any(
        (not s.ok) for s in sources if s.name in ("viaggiatreno_outbound", "rfi", "mit_strikes")
    )
    has_critical_rfi = any(it.severity == "CRITICAL" for it in active_corridor_updates)

    if (
        outbound.status in ("ALERT", "ERROR")
        or has_critical_rfi
        or bool(strikes_today)
        or has_source_error
    ):
        overall_status = "ALERT"
    elif (
        outbound.status == "WARN"
        or bool(active_corridor_updates)
        or bool(strikes_tomorrow)
        or bool(strikes_upcoming)
    ):
        overall_status = "WARN"
    else:
        overall_status = "OK"

    notif_cfg = cfg.get("notifications", {})
    github_repo = str(notif_cfg.get("github_repo") or "").strip().strip("/")
    dashboard_url = str(notif_cfg.get("dashboard_url") or "").strip()

    links: Dict[str, str] = {
        "viaggiatreno": "http://www.viaggiatreno.it/infomobilita/index.jsp",
        "rfi": "https://www.rfi.it/it/news-e-media/infomobilita.html",
        "mit_strikes": MIT_STRIKES_WEB_URL,
    }
    if dashboard_url:
        links["dashboard"] = dashboard_url
    if github_repo:
        links["github_actions"] = f"https://github.com/{github_repo}/actions"

    return RailReport(
        generated_at=generated_dt.isoformat(),
        generated_at_label=f"{format_date_it(generated_dt.date())} ore {generated_dt.strftime('%H:%M')}",
        profile_name=str(cfg.get("profile_name", "RailWatch")),
        overall_status=overall_status,
        has_morning_alert=len(alert_reasons) > 0,
        alert_reasons=alert_reasons,
        has_tomorrow_strike=len(strikes_tomorrow) > 0,
        outbound=outbound,
        return_route=return_route,
        rfi_corridor_alerts=rfi_corridor,
        rfi_region_alerts=rfi_region,
        strikes_today=strikes_today,
        strikes_tomorrow=strikes_tomorrow,
        strikes_upcoming=strikes_upcoming,
        sources=sources,
        links=links,
    )


def generate_report(
    cfg: Dict[str, Any],
    reference_dt: Optional[datetime] = None,
    include_return: bool = True,
) -> RailReport:
    """Interroga dal vivo ViaggiaTreno, RFI e MIT in parallelo e genera il report completo."""
    gen_dt = to_rome(reference_dt) if reference_dt else now_rome()
    out_cfg = cfg["outbound_route"]
    ret_cfg = cfg.get("return_route") if include_return else None
    rfi_cfg = cfg.get("rfi", {})
    strikes_cfg = cfg.get("strikes", {})

    with ThreadPoolExecutor(max_workers=4) as pool:
        fut_out = pool.submit(
            _timed_call,
            "viaggiatreno_outbound",
            lambda: fetch_departures(out_cfg["origin_station_id"], gen_dt),
        )
        fut_ret = (
            pool.submit(
                _timed_call,
                "viaggiatreno_return",
                lambda: fetch_departures(ret_cfg["origin_station_id"], gen_dt),
            )
            if ret_cfg
            else None
        )
        fut_rfi = pool.submit(
            _timed_call,
            "rfi",
            lambda: fetch_rfi_alerts(rfi_cfg, reference_dt=gen_dt),
        )
        fut_mit = pool.submit(
            _timed_call,
            "mit_strikes",
            lambda: fetch_mit_strikes(strikes_cfg, reference_dt=gen_dt),
        )

        raw_out, src_out = fut_out.result()
        raw_ret, src_ret = fut_ret.result() if fut_ret else (None, None)
        rfi_items, src_rfi = fut_rfi.result()
        strike_items, src_mit = fut_mit.result()

    sources: List[SourceStatus] = [src_out]
    if src_ret is not None:
        sources.append(src_ret)
    sources.extend([src_rfi, src_mit])

    if raw_out is not None:
        outbound_snap = build_route_snapshot(out_cfg, raw_out)
    else:
        outbound_snap = _error_route_snapshot(out_cfg, src_out.error or "Errore sconosciuto")

    return_snap: Optional[RouteSnapshot] = None
    if ret_cfg is not None:
        if raw_ret is not None:
            return_snap = build_route_snapshot(ret_cfg, raw_ret)
        else:
            return_snap = _error_route_snapshot(
                ret_cfg, (src_ret.error if src_ret else None) or "Errore sconosciuto"
            )

    return evaluate_report(
        cfg=cfg,
        outbound=outbound_snap,
        return_route=return_snap,
        rfi_items=rfi_items or [],
        strike_items=strike_items or [],
        sources=sources,
        generated_dt=gen_dt,
    )


def save_report(report: RailReport, output_path: Path | str) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path
