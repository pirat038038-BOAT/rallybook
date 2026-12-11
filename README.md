# Rallybook Odds & Profit Studio — Standalone Offline v1.0

This branch is an isolated working tree of the 20-module Studio from PR #559, source commit `43b8fe5e85a7a0dd8e3f6b6cbe31d9316ac2d624`. It is **not** a private repository: the parent GitHub repository is public. No private records, original workbook, credentials, sports dataset or other Rallybook application is included. Branch history still references the original repository. Do not merge this standalone tree into main.

## Windows — first install (internet needed only for download / Python installation)

Install Python 3.10+ for Windows, then download this branch's ZIP via GitHub Code > Download ZIP (select `standalone/odds-profit-studio` first), extract, and double-click `START_WINDOWS.bat`. Or use Git:

```bat
git clone --depth 1 --single-branch --branch standalone/odds-profit-studio https://github.com/pirat038038-BOAT/rallybook.git Rallybook-Odds-Profit-Studio
cd Rallybook-Odds-Profit-Studio
START_WINDOWS.bat
```

Open `http://127.0.0.1:8789/` in a modern Edge/Chrome browser. Do not open HTML as a file. Keep terminal open. No npm, pip packages, provider API, remote login or other module required at runtime. Disconnect internet after installing Python and the files. Same host, port and browser profile are necessary for previous IndexedDB data. Save/export before closing; in-memory data is not automatically permanent.

## Storage and data (local only)

* Export encrypted private backup from module 13 to a private folder on your computer. Save/load IndexedDB snapshots explicitly; optional session-only backup exists. Export forecast evaluation JSON separately and encrypted forecast plan archive separately; not all data is covered by a single backup. Existing browser data from other origins must be exported from the old Studio and imported here. Never commit personal files or passphrases to GitHub.
* For historical fixture/odds features, the local service reads files you manually copy into `%LOCALAPPDATA%\RallybookOddsProfitStudio\archive` (on Linux/macOS default `~/.local/share/RallybookOddsProfitStudio/archive`). The server prints the actual path. Structure: `daily/dates/YYYY-MM-DD.json.gz` (tennis), `sports-daily/<sport>/YYYY-MM-DD.json.gz` (others), `odds-history/<sport>/YYYY-MM-DD.json.gz` or `odds-history/<sport>/YYYY-MM-DD.parts/` (manifest and parts). Compatible JSON bytes in .json.gz names are also accepted where original readers permit. Fixture Source labels describe original provenance, not live connectivity. Without local files, the picker shows missing data; manual records still work. Auto mode only rereads local files while its page is active. No network refresh or actual wagering service.
* No SQLite or local server login is implemented. The server is loopback-only and read-only; browser state is profile/origin bound, not a tamper-proof or multi-user database. Portable encrypted exports are recommended for migration.
* Forecast and risk outputs are conditional simulations, not guaranteed profits or verified future predictions.

## Update source (internet required)

For Git clone users: close Studio, export backups, run `git pull --ff-only` on this branch, restart. No user data is stored in the source folder by the application. ZIP users can download the branch again and replace only program files. Existing local archive and browser profile remain separate.

## Source and QA

All 20 web modules and 15-sheet Excel 2024 export are preserved; original implementation history: `docs/odds-profit-studio.md`. That document describes the prior integrated branch, not an active dependency in this edition. Runtime HTML points only to local assets and local archive endpoints; the original archive reader is vendored and stripped to the required get() function. The original test suite is copied. CI also checks local-server boundaries. Run `python -m unittest discover -s tests -p "test_*.py"` and `node tests/odds-profit-regression.cjs`; browser CI uses Playwright. Native Excel and Windows acceptance still require real-machine testing. No production deployment is included.
