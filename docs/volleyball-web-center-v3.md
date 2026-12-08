# Volleyball Database Web Center V3.0

Local preview only; requires Python 3.10+ and an existing SQLite database with
all V2 migrations applied. No external dependencies or provider requests.

Initialize a separate empty development database (do not point at production):

    PYTHONPATH=scripts python -c "import sqlite3; from volleyball_refresh_v2 import migrate; from volleyball_ranking_center_v2 import migrate as rank; from volleyball_player_statistics_v2 import migrate as stats; c=sqlite3.connect('volleyball-preview.sqlite'); migrate(c); rank(c); stats(c); c.close()"

Run:

    python scripts/volleyball_web_center_v3.py volleyball-preview.sqlite

Open http://127.0.0.1:8765 on the same machine. Empty tables are expected until
authorized records are imported; the preview does not seed fabricated results.

Features: Thai navigation, searchable paginated database views, team/player/
competition/season/match detail, source-specific player statistics, ranking
leaderboards and local quality monitoring. Browse match date filters use UTC;
season calendar uses Bangkok dates. Numeric ID links open details. No chart,
authentication or production routing included.

SQLite connection is read-only, server binds only to loopback, strings are
HTML-escaped, and responses use a restrictive content security policy. Do not
expose this development server to the internet. Production integration needs
the existing application's authentication, route, authorization and resource
limits. The preview has no automatic refresh schedule or live provider adapter.
