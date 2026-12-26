"""Create a source distribution without the sports gateway or any local data."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
import argparse
import re
from workspace_ui import directory, offline_links
from studio_server import DIST, ROOT, SOURCE, TOOLS

FILES = TOOLS | {
    "assets.json", "store.py", "studio_server.py", "workspace_ui.py", "validate.cjs",
    "START_OFFLINE.bat", "README-TH.md", "package_offline.py",
    "tests/finance.cjs", "tests/guard.cjs", "tests/test_server.py",
    "tests/browser.py", "tests/storage_browser.py"
}


def sources():
    for name in sorted(SOURCE):
        if not re.fullmatch(r"[a-z0-9-]+\.(html|js|json)", name):
            raise ValueError("Invalid package entry")
        path = DIST / name
        if path.is_symlink():
            raise ValueError("Unexpected linked asset")
        if name == "rallybook-systems.html":
            raw = ('<!doctype html><html lang="th"><head><meta charset="utf-8">'
                   '<title>Rallybook Studio Offline</title></head><body>' +
                   directory() + '</body></html>').encode()
        elif name.endswith(".html"):
            raw = offline_links(path.read_text(encoding="utf-8")).encode()
        else:
            raw = path.read_bytes()
        yield "dist/" + name, raw
    for name in sorted(FILES):
        path = ROOT / name
        if path.is_symlink():
            raise ValueError("Unexpected linked source")
        raw = path.read_bytes()
        if name.endswith(".bat"):
            raw = raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        yield "offline-risk/" + name, raw


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--node-win64", type=Path, help="Trusted extracted Node.js x64 folder with LICENSE")
    args = cli.parse_args()
    items = dict(sources())
    items["Start.bat"] = b'@echo off\r\ncall "%~dp0offline-risk\\START_OFFLINE.bat"\r\n'
    items["README-TH.md"] = items["offline-risk/README-TH.md"]
    if args.node_win64:
        for name in ("node.exe", "LICENSE"):
            items["offline-risk/runtime/" + name] = (args.node_win64 / name).read_bytes()
    with ZipFile(args.output, "x", ZIP_DEFLATED) as z:
        for name, data in items.items():
            z.writestr("Financial-Risk-Studio/" + name, data)


if __name__ == "__main__":
    main()
