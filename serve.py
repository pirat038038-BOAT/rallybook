"""Local-only static server. Python 3.10+; no pip packages."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser
import sys
from threading import Timer
ROOT = Path(__file__).resolve().parent / "dist"
PORT = 8768
URL = f"http://127.0.0.1:{PORT}/score-simulation.html"
class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)
    def list_directory(self, path):
        self.send_error(404)
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        super().end_headers()
if __name__ == "__main__":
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
