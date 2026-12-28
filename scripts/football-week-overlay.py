"""Fill only verified football overlay metadata. Never link or reprice a fixture."""
import argparse
import datetime as dt
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path
import re
import zlib
from zoneinfo import ZoneInfo

BANGKOK = ZoneInfo("Asia/Bangkok")
SOURCE = "https://moviodds.com/odds?sport=soccer"
ROOT = Path(__file__).resolve().parents[1]
# Full native competition names, not substring/country guesses. Do not infer
# men's leagues from a missing women's marker or infer a country for Congo.
LEAGUES = {
    "Albania": ("Super Cup",),
    "Algeria": ("Division 1", "U20 League", "U20 Cup"),
    "Bahrain": ("Premier League",),
    "Bangladesh": ("Premier League",),
    "Belgium": ("First Division A",),
    "Benin": ("Ligue 1",),
    "Burkina Faso": ("League 2",),
    "Cambodia": ("League 2", "Premier League"),
    "Cameroon": ("Elite One",),
    "Congo": ("Ligue 1",),
    "Costa Rica": ("Primera Division",),
    "Egypt": ("Division 1", "Second Division B"),
    "England": ("Northern Premier League", "Isthmian Division One North", "Isthmian Division One South", "Isthmian Premier Division", "Northern League Div One", "National League South",
                "National League North", "Southern Premier League Central", "Southern Premier League South"),
    "Ethiopia": ("Higher League", "Premier League", "Higher League Women", "Premier League Women"),
    "Gambia": ("GFA League",),
    "Ghana": ("Division 1", "Premier League"),
    "Greece": ("Gamma Ethniki",),
    "Hong Kong": ("U22 League",),
    "India": ("League Women",),
    "Indonesia": ("Super League", "Liga 1 Women"),
    "Iraq": ("Stars League",),
    "Israel": ("Liga Alef North", "Liga Alef South", "Premier League", "Cup", "Youth League", "Liga Bet North", "Liga Bet South"),
    "Italy": ("Serie D", "Campionato Primavera 2", "Eccellenza"),
    "Ivory Coast": ("Ligue 2", "Premier Division"),
    "Jamaica": ("Premier League",),
    "Japan": ("FA Cup",),
    "Jordan": ("League", "Shield Cup", "League Women"),
    "Malawi": ("League Women",),
    "Malaysia": ("Liga A2 Amateur",),
    "Maldives": ("Premier League",),
    "Mali": ("Premiere Division", "League Women"),
    "Mauritania": ("Division 1",),
    "Mexico": ("Liga TDP",),
    "Morocco": ("GNF 1", "GNF 2", "League Women"),
    "Myanmar": ("League Women",),
    "Nigeria": ("Premier League",),
    "Niger": ("Cup",),
    "Northern Ireland": ("Championship", "Premier"),
    "Oman": ("Sultans Cup",),
    "Portugal": ("Segunda Liga", "Campeonato Nacional", "U19 League"),
    "Qatar": ("Stars Cup",),
    "Rwanda": ("National League",),
    "Saudi Arabia": ("Division 2",),
    "Scotland": ("Highland League", "League One", "League Two"),
    "Senegal": ("Premier League", "Ligue 2"),
    "Sierra Leone": ("Premier League",),
    "Spain": ("Youth League",),
    "Taiwan": ("Mulan League Women",),
    "Thailand": ("Premier League", "Division 2", "Division 3 Cup"),
    "Togo": ("Premier Division",),
    "Trinidad & Tobago": ("Premier League",),
    "Tunisia": ("League 1", "League 2"),
    "Türkiye": ("U19 League",),
    "UAE": ("Division 1", "Pro League", "Reserve League"),
    "Uganda": ("Premier League",),
    "Wales": ("Championship South",),
    "Zambia": ("Super League",),
}
COUNTRY = {"UAE": "United Arab Emirates", "Türkiye": "Turkey",
           "Trinidad & Tobago": "Trinidad and Tobago", "Congo": None}
REVIEWED = {f"{name} {suffix}": COUNTRY.get(name, name)
            for name, leagues in LEAGUES.items() for suffix in leagues}
REVIEWED["Baller League UK - 30 mins play"] = None


def instant(value):
    try:
        t = dt.datetime.fromisoformat(value)
        return t if t.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def recover(row, day, now):
    league = row.get("competition")
    sid = row.get("sourceMatchId")
    if (row.get("provider") != "MoviOdds" or row.get("supplemental") is not True
            or row.get("source") != SOURCE or row.get("date") != day
            or not isinstance(league, str) or league not in REVIEWED
            or not isinstance(sid, str) or not re.fullmatch(r"[1-9]\d{0,29}", sid)
            or row.get("sourceConflicts") or row.get("conflict") or row.get("identityVerified") is False
            or row.get("kickoffConfirmed", True) is not True or row.get("alsoReportedBy")):
        return {}
    start, checked = instant(row.get("start")), instant(row.get("checkedAt"))
    if not start or not checked or checked > now:
        return {}
    local = start.astimezone(BANGKOK)
    if local.date().isoformat() != day or local.strftime("%H:%M") != row.get("time"):
        return {}
    a, b = row.get("a"), row.get("b")
    if not all(isinstance(v, str) and v.strip() and v.lower().strip() not in
               {"tba", "tbd", "unknown", "bye", "qualifier", "winner", "n/a", "-"}
               for v in (a, b)) or a.strip().casefold() == b.strip().casefold():
        return {}
    # Same immutable identity convention as free-odds-supplement.supplemental_id.
    signature = dict(home=a, away=b, league=league, kickoffUtc=row["start"])
    encoded = json.dumps(signature, sort_keys=True, ensure_ascii=False).encode()
    expected = f"mo-football-{sid}-{hashlib.sha256(encoded).hexdigest()[:16]}"
    if row.get("sourceSignature") != signature or row.get("id") != expected:
        return {}
    values = {"discipline": "teams", "country": REVIEWED[league]}
    if league.endswith(" Women") and all(name.endswith(" (W)") for name in (a, b)):
        values["gender"] = "women"
    if (any(row.get(k) and v and row[k] != v for k, v in values.items())
            or values["country"] and row.get("countryBasis") not in (None, "", "league")
            or not isinstance(row.get("fieldEvidence", {}), dict)):
        return {}
    evidence = row.get("fieldEvidence", {})
    updates = {k: v for k, v in values.items() if v and not row.get(k) and k not in evidence}
    if updates:
        if "country" in updates:
            row["countryBasis"] = "league"
        row.update(updates)
        row["fieldEvidence"] = {**evidence, **{
            k: dict(provider="MoviOdds", source=SOURCE, sourceMatchId=sid, checkedAt=row["checkedAt"],
                    basis="reviewed_exact_league_and_both_team_markers" if k == "gender"
                    else "reviewed_exact_football_league", category=league) for k in updates}}
    return updates


def enrich(doc, day, now):
    if (not isinstance(doc, dict) or doc.get("sport") != "football" or doc.get("date") != day
            or doc.get("supplementalOnly") is not True or not isinstance(doc.get("matches"), list)
            or any(not isinstance(r, dict) for r in doc["matches"])):
        raise ValueError("invalid football overlay")
    counts = Counter(str(r.get("sourceMatchId")) for r in doc["matches"])
    gains = Counter()
    for row in doc["matches"]:
        if counts[str(row.get("sourceMatchId"))] == 1:
            gains.update(recover(row, day, now).keys())
    return dict(gains)


def run(folder, now, write=False):
    report = {}
    for offset in range(8):
        day = (now.astimezone(BANGKOK).date() + dt.timedelta(days=offset)).isoformat()
        path = folder / (day + ".json.gz")
        if not path.exists():
            report[day] = {"state": "not_published"}
            continue
        try:
            doc = json.loads(gzip.decompress(path.read_bytes()))
            gains = enrich(doc, day, now)
            if gains and write:
                buf = gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode(), mtime=0)
                if len(buf) > 5 * 1024 * 1024:
                    raise ValueError("oversize")
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(buf)
                tmp.replace(path)
            report[day] = {"state": "checked", "rows": len(doc["matches"]), "gains": gains}
        except (ValueError, EOFError, gzip.BadGzipFile, zlib.error, OverflowError) as error:
            report[day] = {"state": "retained_invalid", "error": type(error).__name__}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(ROOT / "dist/moviodds-daily/football", dt.datetime.now(BANGKOK), args.write)))
