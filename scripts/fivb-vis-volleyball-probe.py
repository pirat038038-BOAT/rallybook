"""One-request FIVB VIS public-data capability probe; no publication.
Docs: https://www.fivb.org/VisSDK/VisWebService/GetVolleyMatchList.html
An application identifier is required by VIS documentation, even for guest data.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from zoneinfo import ZoneInfo

ENDPOINT = "https://www.fivb.org/Vis2009/XmlRequest.asmx"
MAX_BYTES = 2_000_000
TH = ZoneInfo("Asia/Bangkok")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def build_query(day):
    day = dt.date.fromisoformat(day)
    root = ET.Element("Request", Type="GetVolleyMatchList",
                      Fields="No NoTournament NoTeamA NoTeamB DateTimeUtc ScheduleInfo Status Format MatchPointsA MatchPointsB DeletedDT CountryCode NbSets " +
                             " ".join(f"PointsTeam{side}Set{i}" for i in range(1,8) for side in ("A","B")))
    # Source date filter may use venue-local dates. Include adjacent dates in
    # one bounded request; count only confirmed timestamps on the Bangkok day.
    ET.SubElement(root, "Filter", FirstDate=(day-dt.timedelta(days=1)).isoformat(),
                  LastDate=(day+dt.timedelta(days=1)).isoformat())
    for name in ("TeamA", "TeamB", "Tournament"):
        fields = "Code Name Gender CountryCode Season" if name == "Tournament" else "Code Name"
        ET.SubElement(root, "Relation", Name=name, Fields=fields)
    return urlencode({"Request": ET.tostring(root, encoding="unicode")}).encode("ascii")

def positive(value):
    return isinstance(value, str) and re.fullmatch(r"[1-9][0-9]{0,9}", value) is not None

def utc_time(value):
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(dt.timezone.utc) if parsed.tzinfo is not None else None
    except (ValueError, AttributeError, TypeError, OverflowError):
        return None

def status_group(value):
    # FIVB VolleyMatchStatus: 1–4 preparation, 5–23 play/interval,
    # 24 finished, 25–27 official/corrected/closed. Unknown stays unknown.
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{1,2}",value):
        return "unknown"
    n=int(value)
    if 1<=n<=4:return "scheduled"
    if 5<=n<=23:return "live"
    if 24<=n<=27:return "finished"
    return "unknown"

def analyze(raw, day):
    day = dt.date.fromisoformat(day).isoformat()
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise ValueError("invalid response size")
    # Only UTF-8 XML and no DTD/entities. Reject non-XML/HTML/error envelopes.
    doc = raw.decode("utf-8-sig")
    if "\x00" in doc or re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", doc, re.I):
        raise ValueError("unsafe XML")
    root = ET.fromstring(doc)
    if root.tag != "VolleyballMatches":
        raise ValueError("unexpected response")
    rows = list(root)
    reported = root.get("NbItems")
    if not isinstance(reported, str) or not re.fullmatch(r"[0-9]{1,7}", reported) or int(reported) != len(rows):
        raise ValueError("inconsistent row count")
    if any(row.tag != "VolleyballMatch" for row in rows):
        raise ValueError("unexpected row element")
    ids = Counter(row.get("No") for row in rows)
    out = Counter(returnedRows=len(rows), validIdentityRows=0, duplicateIdRows=0,
                  invalidIdentityRows=0, bangkokDayRows=0, adjacentOrOtherDayRows=0,
                  matchPointFieldsPresent=0, statusFieldsPresent=0, setPointPairsPresentRows=0,
                  incompleteSetPointRows=0, genderFieldsPresent=0, countryFieldsPresent=0,
                  seasonFieldsPresent=0, targetDayScheduledRows=0, targetDayLiveRows=0,
                  targetDayFinishedRows=0, targetDayUnknownStatusRows=0,
                  targetDayFinishedWithSetPairs=0)
    for row in rows:
        mid = row.get("No")
        if not positive(mid):
            out["invalidIdentityRows"] += 1
            continue
        if ids[mid] != 1:
            out["duplicateIdRows"] += 1
            continue
        t = utc_time(row.get("DateTimeUtc"))
        teams = [row.findall(name) for name in ("TeamA", "TeamB")]
        tournament = row.findall("Tournament")
        if not t or (row.get("DeletedDT") or "").strip() or not positive(row.get("NoTournament")) or len(tournament) != 1 or any(len(team) != 1 for team in teams):
            out["invalidIdentityRows"] += 1
            continue
        a, b = (team[0] for team in teams)
        league = tournament[0]
        if (not all(positive(x.get("No")) and (x.get("Name") or "").strip() for x in (a,b,league))
                or a.get("No") == b.get("No") or league.get("No") != row.get("NoTournament")
                or any(row.get(k) not in (None, "", team.get("No")) for k,team in (("NoTeamA",a),("NoTeamB",b)))):
            out["invalidIdentityRows"] += 1
            continue
        out["validIdentityRows"] += 1
        target=t.astimezone(TH).date().isoformat() == day
        out["bangkokDayRows" if target else "adjacentOrOtherDayRows"] += 1
        group=status_group(row.get("Status"))
        if target:
            out[{"scheduled":"targetDayScheduledRows","live":"targetDayLiveRows",
                 "finished":"targetDayFinishedRows","unknown":"targetDayUnknownStatusRows"}[group]] += 1
        if all(re.fullmatch(r"[0-9]{1,3}", row.get(k) or "") for k in ("MatchPointsA","MatchPointsB")):
            out["matchPointFieldsPresent"] += 1
        pairs = 0
        incomplete = False
        for i in range(1,8):
            x,y = (row.get(f"PointsTeam{side}Set{i}") for side in ("A","B"))
            if x in (None,"") and y in (None,""):
                continue
            if all(re.fullmatch(r"[0-9]{1,3}", v or "") for v in (x,y)):
                pairs += 1
            else:
                incomplete = True
        if pairs: out["setPointPairsPresentRows"] += 1
        if incomplete: out["incompleteSetPointRows"] += 1
        if target and group=="finished" and pairs and not incomplete:
            out["targetDayFinishedWithSetPairs"] += 1
        if (league.get("Gender") or "").strip(): out["genderFieldsPresent"] += 1
        if re.fullmatch(r"[A-Z]{3}", row.get("CountryCode") or league.get("CountryCode") or ""): out["countryFieldsPresent"] += 1
        if (league.get("Season") or "").strip(): out["seasonFieldsPresent"] += 1
        if (row.get("Status") or "").strip():
            out["statusFieldsPresent"] += 1
    return {"status":"response_validated", "queryDate":day, "sourceDateWindowDays":3, **dict(out),
            "publication":False, "coverageProven":False, "finalScoreVerified":False, "requests":1}

def trusted_context(env):
    return (env.get("GITHUB_ACTIONS") == "true"
            and env.get("GITHUB_REPOSITORY") == "pirat038038-BOAT/rallybook"
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and env.get("FIVB_PRIVATE_REPO") == "true")

def probe(day, env):
    if not trusted_context(env):
        return {"status":"untrusted_context","requests":0}
    app = env.get("FIVB_VIS_APP_ID", "").strip()
    if not app or len(app) > 256 or any(ord(c) < 33 or ord(c) > 126 for c in app):
        return {"status":"application_identifier_required","requests":0}
    if env.get("FIVB_VIS_PROBE_APPROVED") != "true":
        return {"status":"probe_not_approved","requests":0}
    req = Request(ENDPOINT, data=build_query(day), headers={
        "Accept":"application/xml", "Content-Type":"application/x-www-form-urlencoded",
        "X-FIVB-App-ID":app}, method="POST")
    try:
        with build_opener(NoRedirect()).open(req, timeout=15) as response:
            if response.status == 204:
                return {"status":"no_content","requests":1}
            if response.status != 200:
                return {"status":"unexpected_http_status","requests":1}
            return analyze(response.read(MAX_BYTES+1), day)
    except HTTPError as err:
        return {"status":"http_error","httpStatus":err.code,"requests":1}
    except (OSError, ValueError, ET.ParseError):
        return {"status":"network_or_schema_error","requests":1}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=dt.datetime.now(TH).date().isoformat())
    args = parser.parse_args()
    try:
        day = dt.date.fromisoformat(args.date)
        today = dt.datetime.now(TH).date()
        if not today-dt.timedelta(days=1) <= day <= today+dt.timedelta(days=1):
            raise ValueError("outside probe window")
    except ValueError:
        print(json.dumps({"status":"invalid_probe_date","requests":0}))
        return 1
    report = probe(day.isoformat(), os.environ)
    print(json.dumps(report, sort_keys=True))
    if report["status"] not in ("response_validated","no_content","application_identifier_required","probe_not_approved"):
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
