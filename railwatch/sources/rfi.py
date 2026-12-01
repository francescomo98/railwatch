"""Connettore e parser RSS per RFI Infomobilità (aggiornamenti live e avvisi programmati)."""

from __future__ import annotations

from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
import html
import re
from typing import Any, Dict, List, Tuple
import xml.etree.ElementTree as ET

from railwatch.models import RfiItem
from railwatch.sources.http_client import fetch_text
from railwatch.tz import now_rome, to_rome

RFI_UPDATES_URL = "https://www.rfi.it/it/news-e-media/infomobilita.rss.updates.xml"
RFI_NOTICES_URL = "https://www.rfi.it/it/news-e-media/infomobilita.rss.notices.xml"

_RESOLVED_PATTERNS = [
    "tornata regolare",
    "circolazione regolare",
    "ripristinata",
    "conclusi gli interventi",
    "regolare dopo",
]
_CRITICAL_PATTERNS = [
    "sospesa",
    "interrotta",
    "bloccata",
    "guasto",
    "investimento",
    "incidente",
    "cancellazion",
    "soppress",
    "inconveniente tecnico",
    "accertamenti",
]
_WARNING_PATTERNS = [
    "rallentata",
    "rallentament",
    "ritard",
    "graduale ripresa",
    "riprogrammazion",
    "deviazion",
    "limitazion",
    "modifiche alla circolazione",
    "lavori di potenziamento",
]

# Coppie di città che indicano esplicitamente il corridoio principale Verona-Vicenza-Padova-Venezia
_PRIMARY_CORRIDOR_CITIES = ("verona", "vicenza", "padova", "venezia")
_EXPLICIT_CORRIDOR_PHRASES = (
    "verona - venezia",
    "verona – venezia",
    "milano - venezia",
    "milano – venezia",
    "verona - padova",
    "verona – padova",
    "verona - vicenza",
    "verona – vicenza",
    "vicenza - padova",
    "vicenza – padova",
    "padova - venezia",
    "padova – venezia",
)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def _extract_region(item_el: ET.Element) -> str:
    for child in item_el:
        if child.tag == "region" or child.tag.endswith("}region"):
            return _normalize(child.text or "")
    return ""


def _classify_severity(title: str, feed_type: str) -> str:
    low = title.lower()
    if any(p in low for p in _RESOLVED_PATTERNS):
        return "RESOLVED"
    if any(p in low for p in _CRITICAL_PATTERNS):
        return "CRITICAL"
    if any(p in low for p in _WARNING_PATTERNS):
        return "WARNING"
    return "INFO" if feed_type == "notice" else "WARNING"


def evaluate_corridor_relevance(
    title: str,
    region: str,
    corridor_keywords: List[str],
    excluded_branch_keywords: List[str],
) -> Tuple[bool, str]:
    """Determina se un avviso RFI riguarda la direttrice Verona-Vicenza-Padova-Venezia.

    Restituisce (is_relevant, reason).
    """
    low = title.lower()

    # 1. Se cita esplicitamente la direttrice principale (es. "Verona - Venezia", "Milano - Venezia")
    for phrase in _EXPLICIT_CORRIDOR_PHRASES:
        if phrase in low:
            return True, f"Direttrice principale ({phrase})"

    # 2. Se cita esplicitamente un ramo secondario escluso (es. "Padova - Calalzo", "Belluno", "Verona - Brennero")
    matched_excluded = [kw for kw in excluded_branch_keywords if kw.lower() in low]
    if matched_excluded:
        # Eccezione: se cita almeno 2 città del corridoio primario (es. "Verona" E "Padova" oltre a un ramo)
        primary_hits = [c for c in _PRIMARY_CORRIDOR_CITIES if c in low]
        if len(primary_hits) >= 2:
            return True, f"Coinvolge più nodi direttrice ({', '.join(primary_hits)})"
        return False, f"Linea secondaria esclusa ({matched_excluded[0]})"

    # 3. Match su parole chiave corridoio / AV
    matched_corridor = [kw for kw in corridor_keywords if kw.lower() in low]
    if matched_corridor:
        return True, f"Parola chiave ({matched_corridor[0]})"

    # 4. Avvisi regionali generali senza indicazione di linea specifica (es. "Circolazione in Veneto: sciopero...")
    if "linea " not in low and region:
        return True, f"Avviso generale regione {region}"

    return False, "Altra linea regionale"


def parse_rfi_feed(
    xml_text: str,
    feed_type: str,
    rfi_cfg: Dict[str, Any],
    reference_dt: datetime | None = None,
) -> List[RfiItem]:
    """Analizza un feed RSS RFI e filtra gli avvisi per regione e finestra temporale."""
    now_dt = to_rome(reference_dt) if reference_dt else now_rome()
    regions_lower = {r.strip().lower() for r in rfi_cfg.get("regions", ["Veneto"])}
    corridor_keywords = [str(k) for k in rfi_cfg.get("corridor_keywords", [])]
    excluded_branch = [str(k) for k in rfi_cfg.get("excluded_branch_keywords", [])]
    max_age_hours = float(rfi_cfg.get("updates_max_age_hours", 24))
    notice_max_age_days = float(rfi_cfg.get("notices_max_age_days", 14))

    root = ET.fromstring(xml_text)
    results: List[RfiItem] = []

    for item_el in root.findall(".//item"):
        title = _normalize(item_el.findtext("title") or "")
        link = _normalize(item_el.findtext("link") or "")
        pub_raw = _normalize(item_el.findtext("pubDate") or "")
        region = _extract_region(item_el)

        if not title:
            continue

        pub_dt: datetime | None = None
        if pub_raw:
            try:
                pub_dt = to_rome(parsedate_to_datetime(pub_raw))
            except (TypeError, ValueError):
                pub_dt = None

        # Filtro temporale
        if pub_dt is not None:
            age = now_dt - pub_dt
            if feed_type == "update" and age > timedelta(hours=max_age_hours):
                continue
            if feed_type == "notice" and age > timedelta(days=notice_max_age_days):
                continue

        # Filtro regionale (accetta la regione configurata oppure avvisi nazionali che citano il corridoio)
        reg_low = region.lower()
        is_target_region = (not regions_lower) or (reg_low in regions_lower)
        is_national = reg_low in ("", "nazionale", "italia")
        is_corridor, reason = evaluate_corridor_relevance(
            title=title,
            region=region,
            corridor_keywords=corridor_keywords,
            excluded_branch_keywords=excluded_branch,
        )

        if not is_target_region:
            if is_national and is_corridor:
                pass  # Avviso nazionale pertinente al corridoio
            else:
                continue

        severity = _classify_severity(title, feed_type)
        results.append(
            RfiItem(
                title=title,
                link=link or "https://www.rfi.it/it/news-e-media/infomobilita.html",
                published_at=pub_dt.isoformat() if pub_dt else "",
                region=region or "Nazionale",
                feed_type=feed_type,
                severity=severity,
                is_corridor_relevant=is_corridor,
                matched_reason=reason,
            )
        )

    return results


def fetch_rfi_alerts(
    rfi_cfg: Dict[str, Any],
    reference_dt: datetime | None = None,
    timeout: float = 15.0,
) -> List[RfiItem]:
    """Scarica aggiornamenti live e avvisi programmati RFI e li unisce deduplicandoli."""
    updates_xml = fetch_text(RFI_UPDATES_URL, timeout=timeout, retries=1)
    notices_xml = fetch_text(RFI_NOTICES_URL, timeout=timeout, retries=1)

    items = parse_rfi_feed(updates_xml, "update", rfi_cfg, reference_dt)
    items.extend(parse_rfi_feed(notices_xml, "notice", rfi_cfg, reference_dt))

    # Deduplicazione per (title, feed_type) e ordinamento: più recenti prima
    seen = set()
    unique: List[RfiItem] = []
    for it in items:
        key = (it.title.lower(), it.feed_type)
        if key not in seen:
            seen.add(key)
            unique.append(it)

    severity_rank = {"CRITICAL": 0, "WARNING": 1, "INFO": 2, "RESOLVED": 3}
    unique.sort(
        key=lambda x: (
            0 if x.feed_type == "update" else 1,
            severity_rank.get(x.severity, 9),
            x.published_at,
        )
    )
    # Per elementi con stessa priorità vogliamo il più recente in alto
    unique.sort(key=lambda x: x.published_at or "", reverse=True)
    unique.sort(key=lambda x: (0 if x.feed_type == "update" else 1, severity_rank.get(x.severity, 9)))
    return unique
