"""Server HTTP locale stdlib per modalità live della Dashboard RailWatch."""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import urllib.parse
import webbrowser
from typing import Any, Dict

from railwatch.config import (
    DEFAULT_CONFIG_PATH,
    DEFAULT_OUTPUT_PATH,
    PROJECT_ROOT,
    load_config,
    load_dotenv,
    save_config,
)
from railwatch.report import generate_report, save_report
from railwatch.sources.viaggiatreno import search_stations

WEB_DIR = PROJECT_ROOT / "web"


def make_handler(config_path: Path, output_path: Path):
    class RailWatchHandler(SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(WEB_DIR), **kwargs)

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/health":
                self._send_json({"ok": True, "mode": "local"})
                return

            if parsed.path == "/api/config":
                try:
                    cfg = load_config(config_path)
                    self._send_json(cfg)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if parsed.path == "/api/report":
                try:
                    cfg = load_config(config_path)
                    report = generate_report(cfg)
                    save_report(report, output_path)
                    self._send_json(report.to_dict())
                except Exception as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if parsed.path == "/api/stations":
                qs = urllib.parse.parse_qs(parsed.query)
                query = (qs.get("q") or [""])[0].strip()
                try:
                    stations = search_stations(query)
                    self._send_json({"stations": stations})
                except Exception as exc:
                    self._send_json(
                        {"error": str(exc), "stations": []},
                        HTTPStatus.BAD_GATEWAY,
                    )
                return

            super().do_GET()

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/config":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 200_000:
                        self._send_json(
                            {"error": "Payload configurazione non valido."},
                            HTTPStatus.BAD_REQUEST,
                        )
                        return
                    body = self.rfile.read(length).decode("utf-8")
                    new_cfg: Dict[str, Any] = json.loads(body)
                    if "outbound_route" not in new_cfg:
                        self._send_json(
                            {"error": "Campo obbligatorio 'outbound_route' mancante."},
                            HTTPStatus.BAD_REQUEST,
                        )
                        return
                    save_config(new_cfg, config_path)
                    self._send_json({"ok": True, "config": new_cfg})
                except Exception as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            self._send_json({"error": "Endpoint non trovato"}, HTTPStatus.NOT_FOUND)

        def log_message(self, format: str, *args: Any) -> None:
            sys.stdout.write(f"[RailWatch HTTP] {self.address_string()} - {format % args}\n")

    return RailWatchHandler


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Avvia la Dashboard RailWatch locale.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--open", action="store_true", help="Apri automaticamente nel browser.")
    args = parser.parse_args()

    handler_cls = make_handler(args.config, args.output)
    server = ThreadingHTTPServer((args.host, args.port), handler_cls)
    url = f"http://{args.host}:{args.port}"
    print(f"RailWatch Dashboard attiva su {url} (CTRL+C per uscire)")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer fermato.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
