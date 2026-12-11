#!/usr/bin/env python3
"""Build and launch an isolated offline Betting Studio using Python 3.8+."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

HOST = "127.0.0.1"
PORT = 8768
ORIGIN = f"http://{HOST}:{PORT}"
PAGE = "betting-studio.html"
UI = "betting-studio-ui.js"
ASSETS = (PAGE,) + tuple("betting-studio-" + n + ".js" for n in (
    "core", "xlsx", "dropdowns", "archive", "reports", "finance", "vault", "import", "ui"))
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: blob:; connect-src 'none'; object-src 'none'; "
       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
LAUNCH = '@echo off\r\ncd /d "%~dp0"\r\npy -3 betting-studio-offline.py\r\nif errorlevel 1 pause\r\n'
GUIDE = """Rallybook Betting Studio - standalone offline edition
Python 3.8+ and Edge/Chrome are required; install them once while online.
Double-click START_BETTING_STUDIO.cmd. Keep the console open.
Use http://127.0.0.1:8768/betting-studio.html in the same normal browser profile.
Create/unlock the encrypted local vault. Check Saved before closing.
Use the vault's encrypted .rbvault export and choose Backups in the download
dialog (or move the downloaded file there). Restore with the original passphrase.
The browser vault is NOT a file in Backups until you export it.
Keep encrypted copies elsewhere. Clearing browser data can erase the vault.
Never upload private backups or real workbooks to GitHub.
Plain CSV/JSON exports are not encrypted. Do not store actual credentials.
Save & Lock before stopping the server with Ctrl+C.
This edition blocks external and local feed requests. Import CSV/XLSX manually.
No other Rallybook module is installed or accessible from this launcher.
Port 8768 is a new origin: an older 8767 vault is NOT migrated automatically.
Export an encrypted backup from the old edition and restore it in the new one.
For an update install into a NEW folder, keep port 8768 and the same browser
profile. Make an encrypted backup first. No existing files are overwritten.
"""

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def source_root():
    return Path(__file__).resolve().parent.parent / "dist"

def check_assets(root, installed=False):
    root = root.resolve()
    for name in ASSETS:
        p = root / name
        if p.is_symlink() or not p.is_file() or p.stat().st_size == 0:
            raise ValueError(f"Missing/invalid application file: {name}")
    html = (root / PAGE).read_text(encoding="utf-8")
    scripts = re.findall(r'<script\b[^>]*\bsrc=["\x27]([^"\x27]+)', html, re.I)
    if len(scripts) != len(ASSETS)-1 or set(scripts) != set(ASSETS[1:]):
        raise ValueError("Application dependency list changed; review offline allowlist.")
    if installed:
        manifest = json.loads((root.parent / "app-manifest.json").read_text(encoding="utf-8"))
        if manifest != {name: digest(root / name) for name in ASSETS}:
            raise ValueError("Application files differ from installation manifest.")
    return root

def offline_html(html):
    pattern = r'<header>.*?</header>'
    if len(re.findall(pattern, html, re.S)) != 1:
        raise ValueError("Unexpected header; review standalone navigation.")
    html = re.sub(pattern, '<header><strong>RALLYBOOK BETTING STUDIO · OFFLINE / STANDALONE</strong></header>', html, count=1, flags=re.S)
    notice = ('<section class="notice"><strong>Standalone Offline · แยกอิสระ</strong>'
              '<p>นำเข้า CSV/XLSX ด้วยตนเองเท่านั้น การเชื่อมต่อข้อมูลจากระบบอื่นถูกปิด '
              'สร้างคลังเข้ารหัสและตรวจ Saved ก่อนปิดหน้า ส่งออก .rbvault ไปยังโฟลเดอร์ Backups '
              'เพื่อเก็บสำเนาในคอมพิวเตอร์ของคุณ ข้อมูลไม่ถูกส่งไป GitHub</p></section>')
    return html.replace('<main>', '<main>'+notice, 1)

def offline_ui(js):
    # Keep all existing local schemas, reports and archive tools. Hard-disable
    # the shared-source adapter before any URL is constructed.
    sig = 'async function sourceRead(sport,date,source,archive=false){'
    if js.count(sig) != 1:
        raise ValueError("Source adapter changed; review isolation before packaging.")
    # Insert a guard without removing the original implementation, so upstream
    # revisions are not silently rewritten with a fragile function-body parser.
    js = js.replace(sig, sig+'throw new Error("Standalone Offline: use manual CSV/XLSX import; source connection disabled.");', 1)
    return js.replace("http://127.0.0.1:8767/", ORIGIN+"/")

def install(root, destination):
    root = check_assets(root)
    dest = Path(destination).expanduser().resolve()
    if dest.exists():
        raise ValueError("Destination already exists. Choose a new folder; no files overwritten.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".rallybook-install-", dir=str(dest.parent)))
    try:
        app = stage / "app"
        app.mkdir()
        for name in ASSETS:
            shutil.copyfile(root / name, app / name)
        (app / PAGE).write_text(offline_html((app / PAGE).read_text(encoding="utf-8")), encoding="utf-8")
        (app / UI).write_text(offline_ui((app / UI).read_text(encoding="utf-8")), encoding="utf-8")
        shutil.copyfile(Path(__file__).resolve(), stage / "betting-studio-offline.py")
        (stage / "START_BETTING_STUDIO.cmd").write_bytes(LAUNCH.encode("ascii"))
        (stage / "README_OFFLINE.txt").write_text(GUIDE, encoding="utf-8")
        (stage / "Backups").mkdir()
        (stage / "app-manifest.json").write_text(json.dumps(
            {name: digest(app / name) for name in ASSETS}, indent=2), encoding="utf-8")
        check_assets(app, installed=True)
        if dest.exists():
            raise ValueError("Destination appeared during install; stopped.")
        stage.rename(dest)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return dest

def make_handler(root, expected_host):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, status, body=b"", mime="text/plain; charset=utf-8", head=False):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            if not head:
                self.wfile.write(body)

        def read_asset(self, head=False):
            if self.headers.get_all("Host") != [expected_host]:
                return self.respond(403, b"Invalid Host", head=head)
            name = PAGE if self.path == "/" else self.path[1:]
            if not self.path.startswith("/") or name not in ASSETS:
                return self.respond(404, b"Not found", head=head)
            try:
                p = root / name
                if p.is_symlink():
                    raise OSError("Symlink")
                body = p.read_bytes()
            except OSError:
                return self.respond(404, b"Not found", head=head)
            mime = "text/html; charset=utf-8" if name == PAGE else "text/javascript; charset=utf-8"
            self.respond(200, body, mime, head=head)

        def do_GET(self):
            self.read_asset()

        def do_HEAD(self):
            self.read_asset(head=True)

        def do_POST(self):
            self.respond(405, b"Read-only server")

        do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_POST
    return Handler

def serve(root, open_browser=True):
    root = check_assets(root, installed=True)
    with ThreadingHTTPServer((HOST, PORT), make_handler(root, f"{HOST}:{PORT}")) as server:
        print("Rallybook Betting Studio - offline mode")
        print(ORIGIN + "/" + PAGE, flush=True)
        print("Save & Lock before Ctrl+C. External feeds disabled.", flush=True)
        if open_browser:
            webbrowser.open(ORIGIN + "/" + PAGE)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

def self_test(root):
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "Studio"
        install(root, dest)
        app = check_assets(dest / "app", installed=True)
        assert set(p.name for p in app.iterdir()) == set(ASSETS)
        assert (dest / "Backups").is_dir()
        assert "rallybook-systems.html" not in (app / PAGE).read_text(encoding="utf-8")
        assert 'href="index.html"' not in (app / PAGE).read_text(encoding="utf-8")
        assert 'throw new Error("Standalone Offline:' in (app / UI).read_text(encoding="utf-8")
        try:
            install(root, dest)
        except ValueError:
            pass
        else:
            raise AssertionError("Existing destination accepted")
        server = ThreadingHTTPServer((HOST, 0), BaseHTTPRequestHandler)
        port = server.server_port
        server.RequestHandlerClass = make_handler(app, f"{HOST}:{port}")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://{HOST}:{port}"
        def request(path, status, method="GET", headers=None):
            req = Request(base+path, method=method, headers=headers or {})
            try:
                res = urlopen(req, timeout=5)
            except HTTPError as exc:
                res = exc
            with res:
                assert res.status == status, (path,res.status,status)
                return res.read(), res.headers
        try:
            body, headers = request("/", 200)
            assert body == (app / PAGE).read_bytes()
            assert "connect-src 'none'" in headers["Content-Security-Policy"]
            for name in ASSETS:
                assert request("/"+name, 200)[0] == (app / name).read_bytes()
            assert request("/"+PAGE, 200, "HEAD")[0] == b""
            for path in ("/Backups/private.rbvault", "/app-manifest.json", "/../README_OFFLINE.txt",
                         "/rallybook-systems.html", "/index.html", "/api/data/fixtures.json",
                         "/%2e%2e/README_OFFLINE.txt", "/"):
                if path != "/":
                    request(path, 404)
            request("/", 403, headers={"Host":"example.org"})
            request("/", 405, "POST")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
        (app / UI).write_text("tampered", encoding="utf-8")
        try:
            check_assets(app, installed=True)
        except ValueError:
            pass
        else:
            raise AssertionError("Tampered installation accepted")
    print("Offline install, isolation, HTTP allowlist and integrity checks passed.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install", metavar="FOLDER")
    mode.add_argument("--self-test", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        if args.install:
            print("Installed:", install(source_root(), args.install))
        elif args.self_test:
            self_test(source_root())
        else:
            serve(Path(__file__).resolve().parent / "app", not args.no_browser)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Stopped: {exc}\n")

if __name__ == "__main__":
    main()
