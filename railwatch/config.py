"""Caricamento e salvataggio sicuro di config.json e file .env locale."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "web" / "data" / "latest_report.json"


def load_dotenv(env_path: Path | None = None) -> None:
    """Carica variabili da `.env` se presente (senza sovrascrivere env già impostate)."""
    path = env_path or (PROJECT_ROOT / ".env")
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_config(path: Path | str | None = None) -> Dict[str, Any]:
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not cfg_path.is_file():
        example = PROJECT_ROOT / "config.example.json"
        if example.is_file():
            cfg_path = example
        else:
            raise FileNotFoundError(f"File di configurazione non trovato: {cfg_path}")
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def save_config(data: Dict[str, Any], path: Path | str | None = None) -> Path:
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    cfg_path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return cfg_path
