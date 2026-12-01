"""Connettore e parser RSS per l'Osservatorio Scioperi del MIT (scioperi.mit.gov.it)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import html
import re
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET

from railwatch.models import StrikeItem
from railwatch.sources.http_client import fetch_text
from railwatch.tz import now_rome, to_rome

MIT_STRIKES_RSS_URL = "https://scioperi.mit.gov.it/mit2/public/scioperi/rss"
MIT_STRIKES_WEB_URL = "https://scioperi.mit.gov.it/mit2/public/scioperi"

_RAIL_KEYWORDS = (
    "ferroviari",
    "treni",
    "rfi",
    "trenitalia",
    "gruppo fs",
    "ferrovie",
    "italo",
    "ntv",
    "trenord",
    "infrastrutture ferroviarie",
)
_NON_RAIL_ONLY_SECTORS = ("aereo", "marittimo", "autostrade", "taxi", "ncc")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def _parse_it_date(val: str) -> Optional[date]:
    match = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", val or "")
    if not match:
        return None
    d, m, y = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _parse_description_fields(desc: str) -> Dict[str, str]:
    """Estrae i campi chiave-valore separati da <br/> nella description del feed MIT."""
    fields: Dict[str, str] = {}
    parts = re.split(r"<br\s*/?>", desc or "", flags=re.IGNORECASE)
    for part in parts:
        cleaned = _clean(re.sub(r"<[^>]+>", "", part))
        if ":" in cleaned:
            k, v = cleaned.split(":", 1)
            fields[k.strip().lower()] = v.strip()
    return fields


def _parse_title_fields(title: str) -> Dict[str, str]:
    """Estrae i campi dal formato standard `<title>` del MIT."""
    fields: Dict[str, str] = {}
    # Esempio: Data inizio: 04/12/2026 - Settore: Generale - Rilevanza: Nazionale - Regione: Italia - Provincia: Tutte
    for seg in (title or "").split(" - "):
        if ":" in seg:
            k, v = seg.split(":", 1)
            fields[k.strip().lower()] = _clean(v)
    return fields


def _is_rail_relevant(sector: str, modality: str, category: str, unions: str) -> bool:
    sec = sector.lower()
    blob = f"{sector} {modality} {category} {unions}".lower()

    if "ferroviari" in sec:
        return True
    if any(k in blob for k in _RAIL_KEYWORDS):
        return True
    # Sciopero "Generale" o "Plurisettoriale": incluso se non espressamente limitato ad altri settori
    if "generale" in sec or "plurisettor" in sec:
        mentions_only_other = any(o in sec for o in _NON_RAIL_ONLY_SECTORS)
        if not mentions_only_other:
            return True
    return False


def _is_geo_relevant(relevance: str, region: str, configured_regions: List[str]) -> bool:
    rel = relevance.lower()
    reg = region.lower()
    if "nazionale" in rel or "italia" in reg or "tutte" in reg or not reg:
        return True
    if not configured_regions:
        return True
    return any(r.lower() in reg for r in configured_regions)


def _detect_evening_before_start(modality: str, start_d: date) -> bool:
    """Rileva il classico inizio sciopero ferroviario alle 21:00 del giorno precedente."""
    low = modality.lower()
    prev_day = start_d - timedelta(days=1)
    # Pattern es. "dalle 21.00 del 3/12" oppure "dalle 21:00 del 03/12"
    prev_patterns = [
        f"{prev_day.day}/{prev_day.month}",
        f"{prev_day.day:02d}/{prev_day.month:02d}",
        f"{prev_day.day}/{prev_day.month:02d}",
        f"{prev_day.day:02d}/{prev_day.month}",
    ]
    if re.search(r"21[.:]00", low):
        if any(p in low for p in prev_patterns) or "giorno precedente" in low or "sera precedente" in low:
            return True
        # Nel settore ferroviario "dalle 21.00 alle 21.00" (24h) inizia quasi sempre alle 21 del giorno prima
        if re.search(r"21[.:]00.{0,20}21[.:]00", low):
            return True
    return False


def parse_mit_strikes_rss(
    xml_text: str,
    strikes_cfg: Dict[str, Any],
    reference_dt: datetime | None = None,
) -> List[StrikeItem]:
    """Analizza il feed RSS del MIT restituendo gli scioperi ferroviari/generali pertinenti."""
    now_dt = to_rome(reference_dt) if reference_dt else now_rome()
    today = now_dt.date()
    tomorrow = today + timedelta(days=1)
    lookahead_days = int(strikes_cfg.get("lookahead_days", 7))
    horizon = today + timedelta(days=lookahead_days)
    configured_regions = [str(r).strip() for r in strikes_cfg.get("regions", ["Veneto"])]

    root = ET.fromstring(xml_text)
    results: List[StrikeItem] = []

    for item_el in root.findall(".//item"):
        title = _clean(item_el.findtext("title") or "")
        desc = item_el.findtext("description") or ""
        link = _clean(item_el.findtext("link") or "") or MIT_STRIKES_WEB_URL

        t_fields = _parse_title_fields(title)
        d_fields = _parse_description_fields(desc)

        start_d = _parse_it_date(
            d_fields.get("data inizio") or t_fields.get("data inizio") or title
        )
        if start_d is None:
            continue
        end_d = _parse_it_date(d_fields.get("data fine", "")) or start_d

        sector = d_fields.get("settore") or t_fields.get("settore") or ""
        relevance = d_fields.get("rilevanza") or t_fields.get("rilevanza") or ""
        region = d_fields.get("regione") or t_fields.get("regione") or ""
        province = d_fields.get("provincia") or t_fields.get("provincia") or ""
        modality = d_fields.get("modalità") or d_fields.get("modalita") or ""
        unions = d_fields.get("sindacati") or ""
        category = d_fields.get("categoria interessata") or ""

        if not _is_rail_relevant(sector, modality, category, unions):
            continue
        if not _is_geo_relevant(relevance, region, configured_regions):
            continue

        # Scarta scioperi già terminati o oltre la finestra di lookahead
        if end_d < today or start_d > horizon:
            continue

        starts_evening_before = _detect_evening_before_start(modality, start_d)

        if start_d <= today <= end_d:
            timing = "ACTIVE_TODAY"
        elif start_d == tomorrow:
            timing = "STARTS_TOMORROW"
        else:
            timing = "UPCOMING"

        results.append(
            StrikeItem(
                title=title,
                start_date=start_d.isoformat(),
                end_date=end_d.isoformat(),
                sector=sector or "Non specificato",
                relevance=relevance or "Non specificata",
                region=region or "Italia",
                province=province or "Tutte",
                modality=modality or "Modalità non specificate",
                unions=unions or "Non specificati",
                category=category or "Non specificata",
                timing=timing,
                starts_evening_before=starts_evening_before,
                link=link,
            )
        )

    timing_rank = {"ACTIVE_TODAY": 0, "STARTS_TOMORROW": 1, "UPCOMING": 2}
    results.sort(key=lambda s: (timing_rank.get(s.timing, 9), s.start_date, s.sector))
    return results


def fetch_mit_strikes(
    strikes_cfg: Dict[str, Any],
    reference_dt: datetime | None = None,
    timeout: float = 15.0,
) -> List[StrikeItem]:
    """Scarica e analizza il feed RSS ufficiale MIT Scioperi."""
    xml_text = fetch_text(MIT_STRIKES_RSS_URL, timeout=timeout, retries=1)
    return parse_mit_strikes_rss(xml_text, strikes_cfg, reference_dt)
