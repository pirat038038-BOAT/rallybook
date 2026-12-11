# Rallybook Score Simulation — Standalone Offline V1.1 RC
Isolated source snapshot from PR #557, commit 09732748de05077258796c281f29b1d2a662a331. Original 22 sections retained; local match archive replaces shared sports archive access. No finance/betting studio/sports module or remote API required. Source-only branch staging; not a private repository yet. Do not merge this tree into main.

## Windows
1. Download this branch ZIP or copy the standalone repository after migration. Extract to a normal folder.
2. Install Python 3.10+ once (while online); use current Edge or Chrome.
3. Double-click START_OFFLINE.bat; browser opens http://127.0.0.1:8768/score-simulation.html. Keep terminal open; Ctrl+C stops server.
4. Internet is not required after installation. No pip dependencies. Use same browser profile and exact origin/port each time.
5. Use Library Save, Formula Template Save, Score Real History Save, and Private Backup to save files to computer; local match archive separately exports JSON. Current unsaved edits can be lost on reload. Do not use incognito or clear site data without backups.
6. Local storage and IndexedDB are not encrypted. Encrypted backup covers original five collections, not local match archive. Export local archive separately; JSON not encrypted. Do not commit personal data.

## Match archive
Manual entry or import a JSON array. Example `[{"sport":"football","date":"2026-12-02","id":"example-1","a":"Example A","b":"Example B","competition":"Example","status":"completed","score":"1:0","provider":"Manual record"}]`. Max 5000, 5 MiB input. Import replaces archive after confirmation. IDs unique within sport/date. No live feed or actual-result verification. Tennis archive is mapped to legacy internal format; source is local, not TennisExplorer. Original scope and settlement limitations remain.

## Tests
`node tests/score-simulation.cjs` (Node 22). Browser test requires Playwright + Chromium, install separately while online. Tests are not required for offline use. This extraction has not yet been verified on the user's Windows PC; live database remains browser-based; explicit SQLite snapshots added, automatic saving not implemented. No prediction or financial guarantee.

## SQLite disk snapshots (V1.1)
Open Storage & Backup > SQLite Save / Restore. Click Save to SQLite after saving desired libraries and histories. Windows file: %LOCALAPPDATA%/RallybookScoreSimulation/score-simulation.sqlite3; other OS: ~/.local/share/RallybookScoreSimulation. Six collections saved including local matches. Latest ten revisions retained; UI restores only latest, after preview and confirmation. Unsaved form edits and IndexedDB search projection excluded. SQLite is unencrypted; protect your Windows account and keep encrypted backup separately. No upload or sync. Use the provided Python launcher, not file://. Python test: python -m unittest test_workspace_db.py.