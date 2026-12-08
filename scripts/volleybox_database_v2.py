"""Volleybox public transfer preview and independent volleyball database schema.

Only use the documented transfers API for display. No scraping, no automatic
historical retention of Volleybox records. Other imports require rights.
"""
import json
import math
from email.utils import parsedate_to_datetime
import sqlite3
import time
from urllib.parse import urlencode
from urllib.error import HTTPError
from urllib.request import Request, HTTPRedirectHandler, build_opener

SOURCE = "https://volleybox.net/api/v1/transfers"
CACHE_SECONDS = 300
MAX_BYTES = 1024 * 1024
ACCESS_COOLDOWN_SECONDS = 300

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def urlopen(req, timeout):
    return build_opener(NoRedirect()).open(req, timeout=timeout)

SCHEMA = """
CREATE TABLE IF NOT EXISTS vb2_sources (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  source_url TEXT NOT NULL,
  import_permission TEXT NOT NULL CHECK(import_permission IN
    ('display_only','licensed','owned','open_license')),
  permission_note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vb2_teams (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  country TEXT,
  gender TEXT NOT NULL CHECK(gender IN ('M','W')),
  discipline TEXT NOT NULL CHECK(discipline IN ('indoor','beach')),
  kind TEXT NOT NULL CHECK(kind IN ('club','national','other'))
);
CREATE TABLE IF NOT EXISTS vb2_people (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('player','coach','staff')),
  nationality TEXT,
  position TEXT
);
CREATE TABLE IF NOT EXISTS vb2_competitions (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  country TEXT,
  gender TEXT NOT NULL CHECK(gender IN ('M','W')),
  discipline TEXT NOT NULL CHECK(discipline IN ('indoor','beach')),
  level TEXT
);
CREATE TABLE IF NOT EXISTS vb2_seasons (
  id INTEGER PRIMARY KEY,
  competition_id INTEGER NOT NULL REFERENCES vb2_competitions(id),
  label TEXT NOT NULL,
  UNIQUE(competition_id,label)
);
CREATE TABLE IF NOT EXISTS vb2_rosters (
  season_id INTEGER NOT NULL REFERENCES vb2_seasons(id),
  team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
  person_id INTEGER NOT NULL REFERENCES vb2_people(id),
  source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
  observed_at TEXT NOT NULL,
  PRIMARY KEY(season_id,team_id,person_id)
);
CREATE TABLE IF NOT EXISTS vb2_matches (
  id INTEGER PRIMARY KEY,
  season_id INTEGER NOT NULL REFERENCES vb2_seasons(id),
  home_id INTEGER NOT NULL REFERENCES vb2_teams(id),
  away_id INTEGER NOT NULL REFERENCES vb2_teams(id),
  start_utc TEXT,
  status TEXT NOT NULL CHECK(status IN
    ('scheduled','live','completed','postponed','cancelled','unknown')),
  home_sets INTEGER CHECK(home_sets >= 0),
  away_sets INTEGER CHECK(away_sets >= 0),
  CHECK(home_id != away_id),
  CHECK((home_sets IS NULL) = (away_sets IS NULL))
);
CREATE TABLE IF NOT EXISTS vb2_set_scores (
  match_id INTEGER NOT NULL REFERENCES vb2_matches(id),
  set_no INTEGER NOT NULL CHECK(set_no BETWEEN 1 AND 5),
  home_points INTEGER NOT NULL CHECK(home_points >= 0),
  away_points INTEGER NOT NULL CHECK(away_points >= 0),
  PRIMARY KEY(match_id,set_no)
);
CREATE TABLE IF NOT EXISTS vb2_transfers (
  id INTEGER PRIMARY KEY,
  person_id INTEGER NOT NULL REFERENCES vb2_people(id),
  from_team_id INTEGER REFERENCES vb2_teams(id),
  to_team_id INTEGER REFERENCES vb2_teams(id),
  season_label TEXT,
  announced_on TEXT,
  status TEXT NOT NULL CHECK(status IN ('reported','confirmed','cancelled')),
  CHECK(from_team_id IS NOT NULL OR to_team_id IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS vb2_rankings (
  id INTEGER PRIMARY KEY,
  team_id INTEGER NOT NULL REFERENCES vb2_teams(id),
  source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
  ranking_type TEXT NOT NULL,
  as_of TEXT NOT NULL,
  rank INTEGER NOT NULL CHECK(rank > 0),
  points REAL,
  UNIQUE(team_id,source_id,ranking_type,as_of)
);
CREATE TABLE IF NOT EXISTS vb2_source_records (
  source_id INTEGER NOT NULL REFERENCES vb2_sources(id),
  entity_type TEXT NOT NULL,
  external_id TEXT NOT NULL,
  canonical_id INTEGER NOT NULL,
  source_url TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  PRIMARY KEY(source_id,entity_type,external_id)
);
CREATE INDEX IF NOT EXISTS vb2_matches_start ON vb2_matches(start_utc,season_id);
CREATE INDEX IF NOT EXISTS vb2_rosters_person ON vb2_rosters(person_id);
CREATE INDEX IF NOT EXISTS vb2_transfers_person ON vb2_transfers(person_id,announced_on);
"""

def initialize(conn: sqlite3.Connection) -> None:
    """Add isolated tables without modifying existing Rallybook tables."""
    if conn.in_transaction:
        raise ValueError("Initialize outside an existing transaction")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("BEGIN;\n" + SCHEMA + "\nCOMMIT;")

def access_cooldown(headers, now_wall=None):
    """Honor server Retry-After without reducing the local minimum."""
    value = headers.get("Retry-After") if headers is not None else None
    if not isinstance(value, str) or not value.strip() or len(value)>128:
        return ACCESS_COOLDOWN_SECONDS
    value = value.strip()
    try:
        if value.isascii() and value.isdecimal():
            delay = int(value)
        else:
            stamp = parsedate_to_datetime(value)
            if stamp.tzinfo is None:
                return ACCESS_COOLDOWN_SECONDS
            delay = math.ceil(stamp.timestamp() - (time.time() if now_wall is None else now_wall))
        return max(ACCESS_COOLDOWN_SECONDS, delay)
    except (ValueError, TypeError, OverflowError):
        return ACCESS_COOLDOWN_SECONDS

class TransferPreview:
    """Process-local five-minute cache; response shape intentionally unverified."""
    def __init__(self, timeout=15):
        self.timeout = timeout
        self._cache = {}
        self._blocked_until = 0
        self._last_access_code = None

    def health(self):
        """Aggregate process-local health; no transfer payload or query identifiers."""
        now = time.monotonic()
        remaining = max(0, math.ceil(self._blocked_until - now))
        return {"status": "cooldown" if remaining else "available_to_try",
                "retryAfterSeconds": remaining,
                "lastAccessErrorCode": self._last_access_code,
                "freshCacheEntries": sum(now-v[0] < CACHE_SECONDS for v in self._cache.values()),
                "scope": "process_local_not_provider_availability"}

    def fetch(self, gender, limit=20, leagues=()):
        if gender not in ("M", "W"):
            raise ValueError("gender must be M or W")
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("limit must be an integer from 1 to 20")
        leagues = tuple(leagues)
        if any(type(i) is not int or i <= 0 for i in leagues):
            raise ValueError("league IDs must be positive integers")
        if len(leagues) > 50:
            raise ValueError("maximum 50 league IDs per request")
        key = (gender, limit, tuple(sorted(set(leagues))))
        now = time.monotonic()
        self._cache = {k:v for k,v in self._cache.items() if now-v[0] < CACHE_SECONDS}
        if key in self._cache:
            return json.loads(self._cache[key][1])
        if now < self._blocked_until:
            raise ValueError("Volleybox access temporarily deferred after denial or redirect")
        params = {"gender": gender, "limit": limit}
        if key[2]:
            params["leagues"] = ",".join(map(str,key[2]))
        req = Request(SOURCE + "?" + urlencode(params),
                      headers={"Accept": "application/json", "User-Agent": "Rallybook/VolleyboxTransferPreview"})
        try:
            with urlopen(req, timeout=self.timeout) as response:
                if response.status != 200:
                    raise ValueError("Unexpected HTTP status")
                if response.headers.get_content_type() != "application/json":
                    raise ValueError("Expected JSON response")
                raw = response.read(MAX_BYTES + 1)
        except HTTPError as exc:
            if exc.code in (401, 403, 429) or 300 <= exc.code < 400:
                self._blocked_until = time.monotonic() + access_cooldown(exc.headers)
                self._last_access_code = exc.code
            raise
        if len(raw) > MAX_BYTES:
            raise ValueError("Response too large")
        payload = json.loads(raw)
        if not isinstance(payload, (list, dict)):
            raise ValueError("Unexpected JSON root")
        if len(self._cache) >= 64:
            self._cache.pop(min(self._cache, key=lambda k: self._cache[k][0]))
        self._cache[key] = (time.monotonic(), raw)
        return payload
