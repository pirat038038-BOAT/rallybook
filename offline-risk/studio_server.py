"""Offline-only Financial Management & Risk Studio. No outbound data providers."""
import argparse
import json
import re
import sqlite3
import subprocess
import tempfile
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from store import ROOT, MAX, NAMES, Store, Conflict, encode, local_dir, node_runtime, parse
from workspace_ui import render

HOST, PORT = "127.0.0.1", 8769
DIST = ROOT.parent / "dist"
SOURCE = frozenset(json.loads((ROOT/"assets.json").read_text())) - {"runtime-data.js"}
TOOLS = {"studio.css","studio.js","guard.js","guard.css","persist.css","persist.js","csv.js","csv.css"}
JSON = "application/json"
TYPES = {".css":"text/css", ".js":"text/javascript", ".html":"text/html", ".json":JSON}
WRITE = re.compile(r"/local/(" + "|".join(NAMES) + r")")
READ = re.compile(WRITE.pattern + r"(/previous)?")
POLICY = ("default-src 'none'; connect-src 'self'; script-src 'self' 'unsafe-inline'; "
          "style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; "
          "form-action 'none'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send(self, status, content=b"", mime=JSON, backup=False):
        if isinstance(content,str):
            content = content.encode()
        self.send_response(status)
        self.send_header("Content-Type",mime if backup else mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy",POLICY)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("Referrer-Policy","same-origin")
        if backup:
            self.send_header("Content-Disposition",'attachment; filename="studio65-backup.sqlite3"')
        self.end_headers()
        self.wfile.write(content)

    def allowed(self,private):
        host = f"{HOST}:{self.server.server_port}"
        if self.headers.get_all("Host") != [host] or self.client_address[0]!=HOST:
            return False
        if not private:
            return True
        return (self.headers.get_all("Origin") in (None,["http://"+host])
                and self.headers.get("Sec-Fetch-Site") in (None,"none","same-origin"))

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self.allowed(path.startswith("/local/")):
            return self.send(403)
        if path in ("/favicon.ico","/favicon.svg"):
            return self.send(204)
        try:
            register = READ.fullmatch(path)
            if register:
                return self.send(200,encode(self.server.store.read(register[1],bool(register[2]))))
            if path == "/local/log":
                return self.send(200,encode(self.server.store.audit()))
            if path == "/local/backup":
                with tempfile.TemporaryDirectory() as temp:
                    data=self.server.store.backup(Path(temp)/"backup.sqlite3")
                return self.send(200,data,"application/octet-stream",True)
            name = path[1:] or "dashboard.html"
            if name in TOOLS:
                src=ROOT/name
            elif name in SOURCE or name=="dashboard.html":
                src=DIST/name
            else:
                return self.send(404)
            if name.endswith(".html"):
                text = "" if name=="dashboard.html" else src.read_text(encoding="utf-8")
                return self.send(200,render(name,text,self.server.suite),"text/html")
            return self.send(200,src.read_bytes(),TYPES[src.suffix])
        except LookupError:
            self.send(404)
        except (ValueError, OSError, sqlite3.Error):
            self.send(503)

    def do_PUT(self):
        if not self.allowed(True) or self.headers.get_all("Origin") != [f"http://{HOST}:{self.server.server_port}"]:
            return self.send(403)
        register = WRITE.fullmatch(self.path)
        if not register:
            return self.send(404)
        if self.headers.get_content_type()!=JSON:
            return self.send(415)
        if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length",[]))!=1:
            return self.send(400)
        try:
            size=int(self.headers["Content-Length"])
            if not 0<size<=MAX:
                return self.send(413)
            data=self.rfile.read(size)
            if len(data)!=size:
                return self.send(400)
            result = self.server.store.write(register[1],parse(data))
            return self.send(200,encode(result))
        except Conflict:
            self.send(409)
        except (ValueError, TypeError, RecursionError, OverflowError):
            self.send(400)
        except (OSError,sqlite3.Error,subprocess.SubprocessError):
            self.send(503)


def create(port,folder,suite=False):
    if not node_runtime():
        raise RuntimeError("Node.js 22+ required. Extract the complete Windows package.")
    for name in SOURCE | TOOLS:
        asset=(ROOT if name in TOOLS else DIST)/name
        if asset.is_symlink() or not asset.is_file():
            raise RuntimeError("Missing offline asset: "+name)
    server=ThreadingHTTPServer((HOST,port),Handler)
    try:
        server.store=Store(folder)
        server.suite=suite
        return server
    except Exception:
        server.server_close()
        raise


def main(serve_local=None):
    cli=argparse.ArgumentParser()
    cli.add_argument("--no-browser",action="store_true")
    args=cli.parse_args([] if serve_local else None)
    with create(PORT,local_dir(),bool(serve_local)) as server:
        if serve_local:
            return serve_local(server)
        url=f"http://{HOST}:{PORT}/dashboard.html"
        print("Rallybook Financial Management & Risk Studio V6.5",url,flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    main()
