"""Client HTTP leggero basato su urllib.request con timeout e retry controllato."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def fetch_text(
    url: str,
    timeout: float = 15.0,
    retries: int = 1,
    headers: Optional[Dict[str, str]] = None,
) -> str:
    req_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        req_headers.update(headers)

    last_exc: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=req_headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                charset = resp.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(0.8)
            else:
                raise RuntimeError(f"Errore HTTP su {url}: {exc}") from exc
    raise RuntimeError(f"Errore HTTP su {url}: {last_exc}")


def fetch_json(
    url: str,
    timeout: float = 15.0,
    retries: int = 1,
    headers: Optional[Dict[str, str]] = None,
) -> Any:
    text = fetch_text(url, timeout=timeout, retries=retries, headers=headers)
    if not text.strip():
        return []
    return json.loads(text)
