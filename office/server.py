"""Tiny web server: serves the dashboard (office/static) and one streaming API."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from . import config, workflow

STATIC = Path(__file__).parent / "static"
FILES = {  # only these files can be requested
    "/": ("index.html", "text/html"),
    "/static/style.css": ("style.css", "text/css"),
    "/static/app.js": ("app.js", "text/javascript"),
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, data, ctype, status=200):
        if isinstance(data, str):
            data = data.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/config":
            team = [{"id": k, "name": n, "head": h} for k, (n, h, _) in config.SPECIALISTS.items()]
            return self._send(json.dumps({"departments": config.DEPARTMENTS, "specialists": team}), "application/json")
        if self.path in FILES:
            name, ctype = FILES[self.path]
            return self._send((STATIC / name).read_bytes(), ctype)
        self._send("Not found", "text/plain", 404)

    def do_POST(self):
        """Run the office chain, sending one JSON line per event so the page updates live."""
        if self.path != "/api/run":
            return self._send("Not found", "text/plain", 404)
        lock = Lock()  # departments run in parallel threads

        def emit(event):
            with lock:
                self.wfile.write((json.dumps(event) + "\n").encode())
                self.wfile.flush()

        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            objective = str(body.get("objective", "")).strip()[:300]
            workflow.build_office(emit).invoke({"objective": objective})
        except Exception as e:
            msg = str(e)
            if "429" in msg:
                msg = ("Groq's free daily limit is used up. Try again later or set OFFICE_MODEL to another model."
                       if "per day" in msg else "Groq free limit reached. Wait a minute and run again.")
            emit({"error": msg})

    def log_message(self, fmt, *args):  # keep the console quiet
        pass


def serve():
    from .agents import get_llm
    get_llm()  # fail early with a clear message if the API key is missing
    print(f"Open http://localhost:{config.PORT}")
    ThreadingHTTPServer((config.HOST, config.PORT), Handler).serve_forever()
