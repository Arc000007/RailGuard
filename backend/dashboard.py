"""Loopback-only dashboard server. No cloud clients or persistent state."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .inference import ROUTES, handler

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
        if key not in ROUTES:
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
            reply = handler({"routeKey": key, "body": raw}, None)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            self.send_body(422, b'{"error":"Check the inputs"}', "application/json")
            return
        self.send_body(reply["statusCode"], reply["body"].encode(), "application/json")


if __name__ == "__main__":
    if not (STATIC / "index.html").exists():
        raise SystemExit("Run npm --prefix web run build first")
    with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        print("RailGuard at http://127.0.0.1:8765")
        server.serve_forever()
