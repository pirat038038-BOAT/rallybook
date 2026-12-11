"""Standalone, read-only local HTTP service. Python 3.10+, stdlib only."""
import argparse
import os
import re
import shutil
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
HOST = "127.0.0.1"
PORT = 8789
DATA = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "RallybookOddsProfitStudio" / "archive"
ASSETS = {"odds-profit-studio.html", "rallybook-systems.html", "runtime-data.js",
          "odds-profit-core.js", "odds-profit-import.js", "excel-export.js", "hub-core.js"}
SPORT = r"(?:football|tennis|basketball|volleyball|badminton)"
DATE = r"\d{4}-\d{2}-\d{2}"
ARCHIVE = re.compile(rf"(?:daily/dates/{DATE}\.json\.gz|sports-daily/{SPORT}/{DATE}\.json\.gz|odds-history/{SPORT}/{DATE}\.json\.gz|odds-history/{SPORT}/{DATE}\.parts/(?:manifest\.json|part-\d{{6}}-[a-f0-9]{{64}}\.json))")
MAX_ARCHIVE = 128 * 1024 * 1024

def make_handler(data_root):
    data_root = Path(data_root).resolve()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass  # no personal filenames or requests in logs
        def do_GET(self):
            self.serve(False)
        def do_HEAD(self):
            self.serve(True)
        def serve(self, head):
            # Only explicit loopback Host; no directory listing, writes or proxy.
            if self.headers.get("Host") != f"{HOST}:{self.server.server_port}":
                self.send_error(403)
                return
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.send_error(403)
                return
            p = urlsplit(self.path).path
            key = p.removeprefix("/api/data/") if p.startswith("/api/data/") else p.removeprefix("/")
            if p == "/":
                key = "odds-profit-studio.html"
            if key in ASSETS:
                root = DIST.resolve()
                target = (root / key).resolve()
                mime = "text/html; charset=utf-8" if key.endswith(".html") else "application/javascript; charset=utf-8"
            elif p.startswith("/api/data/") and ARCHIVE.fullmatch(key):
                root = data_root
                target = (root / key).resolve()
                # gzip data is intentionally served as bytes without Content-Encoding.
                mime = "application/json" if key.endswith(".json") else "application/octet-stream"
            else:
                self.send_error(404)
                return
            if not target.is_relative_to(root) or not target.is_file():
                self.send_error(404)
                return
            try:
                with target.open("rb") as stream:
                    size = os.fstat(stream.fileno()).st_size
                    if size > MAX_ARCHIVE:
                        self.send_error(413)
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", mime)
                    self.send_header("Content-Length", str(size))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.end_headers()
                    if not head:
                        shutil.copyfileobj(stream, self.wfile)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except OSError:
                self.close_connection = True
    return Handler

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--no-browser", action="store_true")
    args = p.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    for sub in ("daily/dates", "sports-daily", "odds-history"):
        (DATA / sub).mkdir(parents=True, exist_ok=True)
    try:
        server = ThreadingHTTPServer((HOST, PORT), make_handler(DATA))
    except OSError as e:
        print(f"Cannot start local server on port {PORT}: {e}", file=sys.stderr)
        print("Close the other program on this port; do not change port if you need existing browser snapshots.", file=sys.stderr)
        return 1
    url = f"http://{HOST}:{PORT}/"
    print("Odds & Profit Studio (offline):", url, flush=True)
    print("Local read-only archive:", DATA, flush=True)
    print("Close with Ctrl+C. Save/export work in Studio before closing.", flush=True)
    if not args.no_browser:
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0

if __name__ == "__main__":
    sys.exit(main())
