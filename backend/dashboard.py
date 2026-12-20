"""Loopback-only dashboard server. Optional local watches and SAM proxy."""

import json
import os
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from . import watch
from .inference import ROUTES, handler

WATCHES = None
STATIC = Path(__file__).resolve().parents[1] / "web" / "dist"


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
        key = "POST " + self.path
        if (
            self.headers.get("Host") not in {"127.0.0.1:8765", "localhost:8765"}
            or self.headers.get("Sec-Fetch-Site", "same-origin") == "cross-site"
        ):
            self.send_error(403)
            return
        if key not in ROUTES and key != "POST /watch":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if (
                not 0 < length <= 65536
                or self.headers.get_content_type() != "application/json"
            ):
                raise ValueError
            raw = self.rfile.read(length).decode()
            if key == "POST /watch":
                if WATCHES is None:
                    self.send_body(503, b"{}", "application/json")
                    return
                from pymongo.errors import PyMongoError

                try:
                    data = watch.handle(WATCHES, json.loads(raw), datetime.now(UTC))
                except PyMongoError:
                    self.send_body(503, b"{}", "application/json")
                    return
                self.send_body(200, json.dumps(data).encode(), "application/json")
                return
            mode = os.getenv("RAILGUARD_SAM")
            simulation = key == "POST /winter/simulate"
            if mode == "1" or (mode == "winter" and simulation):
                try:
                    req = Request(
                        "http://127.0.0.1:3000" + self.path,
                        raw.encode(),
                        {"Content-Type": "application/json"},
                    )
                    with urlopen(req, timeout=22) as response:
                        data = response.read()
                        if simulation:
                            data = json.dumps(
                                {
                                    **json.loads(data),
                                    "runtime": "AWS SAM · Local Lambda",
                                }
                            ).encode()
                        self.send_body(response.status, data, "application/json")
                        return
                except HTTPError as exc:
                    self.send_body(exc.code, b"{}", "application/json")
                    return
                except OSError:
                    if mode == "1":
                        self.send_body(503, b"{}", "application/json")
                        return
            reply = handler({"routeKey": key, "body": raw}, None)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            self.send_body(422, b'{"error":"Check the inputs"}', "application/json")
            return
        self.send_body(reply["statusCode"], reply["body"].encode(), "application/json")


if __name__ == "__main__":
    if not (STATIC / "index.html").exists():
        raise SystemExit("Run npm --prefix web run build first")
    if os.getenv("RAILGUARD_WATCH") == "1":
        WATCHES = watch.start()
    with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        print("RailGuard at http://127.0.0.1:8765")
        server.serve_forever()
