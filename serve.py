"""Local-only static server. Python 3.10+; no pip packages."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser
import sys
import json
from workspace_db import Store, Conflict, MAX_BYTES, data_dir
from threading import Timer
ROOT = Path(__file__).resolve().parent / "dist"
PORT = 8768
URL = f"http://127.0.0.1:{PORT}/score-simulation.html"
ORIGIN = f"http://127.0.0.1:{PORT}"
STORE = None
class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)
    def trusted(self):
        return self.headers.get("Host") == f"127.0.0.1:{PORT}" and self.headers.get("Origin") in (None, ORIGIN)
    def reply(self, status, payload):
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if not self.trusted():
            self.send_error(403)
            return
        if self.path == "/local-db":
            if self.headers.get("X-Score-Local") != "1":
                self.send_error(403)
                return
            try:
                self.reply(200, STORE.latest())
            except (OSError, ValueError):
                self.reply(500, {"error":"Cannot read verified disk snapshot"})
            return
        super().do_GET()
    def do_POST(self):
        if self.path != "/local-db" or not self.trusted() or self.headers.get("Origin") != ORIGIN or self.headers.get("X-Score-Local") != "1" or self.headers.get("Content-Type") != "application/json":
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BYTES:
                raise ValueError("Invalid request size")
            req = json.loads(self.rfile.read(length))
            if not isinstance(req, dict):
                raise ValueError("Invalid request")
            self.reply(200, STORE.save(req.get("stores"), req.get("expected")))
        except Conflict as e:
            self.reply(409, {"error":str(e)})
        except (ValueError, TypeError, RecursionError) as e:
            self.reply(400, {"error":str(e)})
        except Exception:
            self.reply(500, {"error":"Cannot save disk snapshot"})
    def list_directory(self, path):
        self.send_error(404)
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        super().end_headers()
if __name__ == "__main__":
    STORE = Store(data_dir())
    print("Local database:", STORE.path, flush=True)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as e:
        sys.exit(f"Cannot start local server: {e}. Close existing server or check port {PORT}.")
    print("Score Simulation offline:", URL, flush=True)
    print("Keep this window open. Ctrl+C to stop. Use same browser profile and URL.", flush=True)
    if "--no-browser" not in sys.argv:
        Timer(0.5, lambda: webbrowser.open(URL)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
