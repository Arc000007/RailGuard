"""Loopback-only dashboard server. No cloud clients or persistent state."""

import json
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .api import START, calculate, validate
from .live import assess, recommendations
from .shortfall import predict

STATIC = Path(__file__).resolve().parents[1] / "web" / "dist"


def preview(settings: dict) -> list[dict]:
    """Return replay frames with the same risk, alert and backup rules as the API."""
    if not isinstance(settings, dict) or set(settings) != {
        "walkMin",
        "personalMin",
        "boardingMin",
        "custom",
    }:
        raise ValueError
    custom = settings["custom"]
    steps = [(600, 645, 0, 0), (615, 645, 1, 0), (635, 645, 2, 0), (635, 670, 2, 3)]
    if custom is not None:
        if (
            not isinstance(custom, list)
            or len(custom) != 2
            or any(type(m) is not int or not 0 <= m < 1440 for m in custom)
        ):
            raise ValueError
        steps = [(*custom, 0, 0)]

    def leg(code: str, minute: int, seen: int) -> dict:
        return {
            "id": code,
            "expectedAt": (START + timedelta(minutes=minute - 600)).isoformat(),
            "observedAt": (START + timedelta(minutes=seen)).isoformat(),
        }

    frames = []
    row = {"view": {"alerts": []}, "open": False}
    for index, (arrival, departure, a, b) in enumerate(steps):
        body = {k: settings[k] for k in ("walkMin", "personalMin", "boardingMin")}
        body.update(
            source="manual",
            station="NDLS",
            destination="JP",
            incoming=dict(leg("DEMO-101", arrival, a), origin="LKO"),
            outgoing=leg("DEMO-202", departure, b),
        )
        validate(body)
        now = START + timedelta(minutes=index)
        row["view"].update(body, source="Simulation", clock=now.isoformat())
        calculate(row, now)
        frames.append(row["view"].copy())
    return frames


class Handler(BaseHTTPRequestHandler):
    def send_body(self, status: int, data: bytes, mime: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self' https://lokox.devh.in; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        path = STATIC / ("index.html" if self.path == "/" else self.path[1:])
        mime = {
            ".html": "text/html; charset=utf-8",
            ".js": "text/javascript",
            ".css": "text/css",
            ".svg": "image/svg+xml",
            ".woff2": "font/woff2",
        }.get(path.suffix)
        if path.parent != STATIC or not mime or not path.is_file():
            self.send_error(404)
            return
        self.send_body(200, path.read_bytes(), mime)

    def do_POST(self) -> None:
        route = {
            "/live/assessment": assess,
            "/live/alternatives": recommendations,
            "/preview": preview,
            "/v1/historical-shortfall": predict,
        }.get(self.path)
        if not route:
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if (
                not 0 < length <= (65536 if route is recommendations else 4096)
                or self.headers.get_content_type() != "application/json"
            ):
                raise ValueError
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise TypeError
            response = route(body)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            self.send_body(422, b'{"error":"Check the inputs"}', "application/json")
            return
        self.send_body(200, json.dumps(response).encode(), "application/json")


if __name__ == "__main__":
    if not (STATIC / "index.html").exists():
        raise SystemExit("Run npm --prefix web run build first")
    with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        print("RailGuard at http://127.0.0.1:8765")
        server.serve_forever()
