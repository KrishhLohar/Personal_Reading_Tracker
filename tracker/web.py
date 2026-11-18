"""Loopback HTTP adapter. The tracker is a single-user local application."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3

from .store import TrackerError

STATIC = Path(__file__).with_name("static")
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.css": ("app.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}
MUTATIONS = {
    ("POST", "/api/books"): ("save_book", {"title", "author", "pages", "status"}, {"tag_ids"}),
    ("PUT", "/api/books"): ("save_book", {"title", "author", "pages", "status"}, {"tag_ids"}),
    ("POST", "/api/tags"): ("save_tag", {"name"}, set()),
    ("PUT", "/api/tags"): ("save_tag", {"name"}, set()),
    ("POST", "/api/sessions"): ("log", {"book_id", "date", "pages"}, set()),
}


def make_server(store, port=8765):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def log_message(self, format, *args):
            # Journal text and request bodies are never written to logs.
            return

        def send(self, status, content, mime):
            self.send_response(status)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; object-src 'none'; base-uri 'none'; "
                             "frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(content)

        def json(self, status, data):
            self.send(status, json.dumps(data).encode(), "application/json")

        def dispatch(self):
            host = f"127.0.0.1:{self.server.server_port}"
            try:
                if self.headers.get_all("Host") != [host]:
                    raise TrackerError("Use the local URL printed by the tracker.", "forbidden")
                if self.command == "GET":
                    if self.path in ASSETS:
                        asset, mime = ASSETS[self.path]
                        self.send(200, (STATIC / asset).read_bytes(), mime)
                    elif self.path == "/api/journal":
                        self.json(200, store.snapshot())
                    else:
                        raise TrackerError("This page does not exist.", "not_found")
                    return
                if self.headers.get_all("Origin") != [f"http://{host}"]:
                    raise TrackerError("Open the tracker locally before making changes.", "forbidden")
                self.mutate()
            except TrackerError as error:
                status = {
                    "not_found": 404, "forbidden": 403, "conflict": 409, "too_large": 413, "media_type": 415,
                }.get(error.code, 400)
                self.json(status, {"error": {"code": error.code, "message": str(error)}})
            except (sqlite3.Error, OSError) as error:
                if isinstance(error, (BrokenPipeError, ConnectionResetError, TimeoutError)):
                    return
                self.json(503, {"error": {"code": "unavailable",
                                         "message": "Journal unavailable. Check file access or retry shortly."}})

        def mutate(self):
            path = self.path
            match = re.fullmatch(r"(/api/(?:books|tags))/([1-9][0-9]{0,18})", path)
            if self.command == "PUT":
                if not match:
                    raise TrackerError("This entry does not exist.", "not_found")
                path = match[1]
            route = MUTATIONS.get((self.command, path))
            if route is None:
                raise TrackerError("This action does not exist.", "not_found")
            if self.headers.get_content_type() != "application/json":
                raise TrackerError("Send an application/json request.", "media_type")
            lengths = self.headers.get_all("Content-Length") or []
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
                raise TrackerError("Send a valid request body length.")
            length = int(lengths[0])
            if length > 16384:
                raise TrackerError("This request exceeds 16 KiB.", "too_large")
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, ValueError, RecursionError):
                raise TrackerError("Send a valid JSON object.") from None
            operation, required, optional = route
            if not isinstance(body, dict) or not required <= body.keys() <= required | optional:
                raise TrackerError("Send the fields documented for this action.")
            if self.command == "PUT":
                body["book_id" if path == "/api/books" else "tag_id"] = int(match[2])
            self.json(200 if self.command == "PUT" else 201, getattr(store, operation)(**body))

        do_GET = do_POST = do_PUT = dispatch

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
