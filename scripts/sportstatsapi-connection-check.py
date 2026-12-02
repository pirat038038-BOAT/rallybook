"""Bounded, authenticated SportStatsAPI volleyball capability check.

Official contract: https://sportstatsapi.com/docs/api/volleyball-matches/
No raw data, credential, payment, publication, or automatic retry.
"""
import datetime as dt
import json
import os
import sys
import runpy
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler

BASE = "https://api.sportstatsapi.com/api/v1/volleyball/matches"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def header_count(headers, name, maximum=10**9):
    value = headers.get(name)
    if not isinstance(value, str) or not value.isascii() or not value.isdigit() or len(value) > 10:
        return None
    n = int(value)
    return n if n <= maximum else None

def free_daily_limit(now):
    # Terms sections 7 and 15: shared 100/day through 2026, 30/day
    # from 2027-01-01. Use actual request time, never the fixture date.
    return 30 if now.astimezone(dt.timezone.utc).date() >= dt.date(2027,1,1) else 100

def safe_report(payload, headers, now=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    limit = header_count(headers, "X-Quota-Limit")
    remaining = header_count(headers, "X-Quota-Remaining")
    rate = header_count(headers, "X-RateLimit-Limit")
    delay = header_count(headers, "X-Data-Delay")
    age = header_count(headers, "Age")
    if limit != free_daily_limit(now) or rate != 5 or remaining is None or remaining > limit:
        return {"status": "free_plan_not_verified"}
    if not isinstance(payload, dict) or payload.get("success") is not True or not isinstance(payload.get("data"), list):
        return {"status": "invalid_response"}
    rows = payload["data"]
    if len(rows) > 100 or any(not isinstance(r, dict) for r in rows):
        return {"status": "invalid_response"}
    meta = payload.get("meta")
    if not isinstance(meta, dict):
        return {"status": "invalid_response"}
    audit=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-volleyball-audit.py")))
    def team_ok(team):
        return isinstance(team,dict) and (audit["identifier"](team.get("id")) is not None or audit["public_code"](team.get("code"),"t") is not None) and isinstance(team.get("name"),str) and bool(team["name"].strip())
    def valid_start(r):
        try:
            t = dt.datetime.fromisoformat(r["start_at"].replace("Z", "+00:00"))
            return t.tzinfo is not None
        except (ValueError, KeyError, TypeError, AttributeError):
            return False
    return {
        "status": "free_key_verified",
        "quotaDaily": limit,
        "quotaSharedAcrossSports": True,
        "liveIncludedByFreeTerms": now.astimezone(dt.timezone.utc).date()<dt.date(2027,1,1),
        "remainingToday": remaining,
        "requestsPerMinute": rate,
        "dataDelaySeconds": delay,
        "responseAgeSeconds": age,
        "returnedMatches": len(rows),
        "withTeamIdentifiers": sum(team_ok(r.get("home_team")) and team_ok(r.get("away_team")) for r in rows),
        "withCompleteFixtureIdentity": sum(audit["fixture_ids"](r) is not None for r in rows),
        "withCodeFixtureIdentity": sum(bool(ids and isinstance(ids[0],str)) for r in rows for ids in [audit["fixture_ids"](r)]),
        "withStartTime": sum(valid_start(r) for r in rows),
        "withSetScoreObjects": sum(isinstance(r.get("set_scores"), dict) and bool(r["set_scores"]) for r in rows),
        "hasMore": meta.get("has_more") is True,
        "hasMoreExplicit": meta.get("has_more") if type(meta.get("has_more")) is bool else None,
        "pageCompletenessVerified": complete_source_page(payload)
    }

def source_credits(meta):
    # Preserve upstream licence notices; refuse malformed source metadata.
    sources=meta.get("sources")
    if not isinstance(sources,list) or not sources:return None
    credits=[]
    for s in sources:
        if not isinstance(s,dict):return None
        if not all(isinstance(s.get(k),str) and 0<len(s[k].strip())<=1000 for k in ("name","licence","attribution")):return None
        credits.append({k:s[k] for k in ("name","licence","attribution")})
    return credits

def complete_source_page(payload):
    meta=payload.get("meta")
    rows=payload.get("data")
    if not isinstance(meta,dict) or not isinstance(rows,list) or meta.get("warnings") or meta.get("next_cursor"):return False
    if "offset" in meta and (type(meta["offset"]) is not int or meta["offset"]!=0):return False
    if "total" in meta and (type(meta["total"]) is not int or meta["total"]!=len(rows)):return False
    if meta.get("has_more") is False:return True
    # Offset-paginated endpoints may omit has_more (cursor lists use it).
    return "has_more" not in meta and type(meta.get("offset")) is int and meta["offset"]==0 and type(meta.get("total")) is int and meta["total"]==len(rows) and type(meta.get("limit")) is int and len(rows)<=meta["limit"]<=100

def recovery_preview(payload,local,day,audit,now):
    meta=payload["meta"]
    credits=source_credits(meta)
    if credits is None:return None,"source_licences_unverified"
    if not complete_source_page(payload):return None,"incomplete_or_warned_source_page"
    cells=[]
    counts=audit["compare"](payload["data"],local,day,preview=cells)
    league_reviews=[]
    audit["league_label_review"](payload["data"],local,day,preview=league_reviews)
    return {"schemaVersion":2,"leagueIdentityReviews":league_reviews,"purpose":"personal_review_only_not_imported","credit":"Data: SportStatsAPI","creditUrl":"https://sportstatsapi.com","sourceCredits":credits,"checkedAt":now.isoformat(),"dateUtc":day,"matchesWithPotentialRecovery":counts["potentialFinalSetRecovery"],"proposedMissingCells":cells},"ready"

def probe(token, day, opener=None, local=None, now=None, private_preview=None):
    if not isinstance(token, str) or not token.strip():
        return {"status": "missing_secret", "requests": 0}
    now=now or dt.datetime.now(dt.timezone.utc)
    try:
        date=dt.date.fromisoformat(day)
        day=date.isoformat()
    except (TypeError, ValueError):
        return {"status": "invalid_date", "requests": 0}
    if free_daily_limit(now)==30 and abs((date-now.astimezone(dt.timezone.utc).date()).days)>3:
        return {"status":"outside_free_date_window","requests":0}
    try:
        req = Request(BASE+"?"+urlencode({"date":day,"limit":100}), headers={"Authorization":"Bearer "+token.strip(),"Accept":"application/json"})
        with (opener or build_opener(NoRedirect())).open(req, timeout=15) as res:
            body = res.read(2000001)
            if len(body) > 2000000:
                return {"status":"response_too_large","requests":1}
            payload=json.loads(body)
            report={"requests":1, **safe_report(payload, res.headers, now)}
            if report["status"]=="free_key_verified" and local is not None:
                audit=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-volleyball-audit.py")))
                report["coverageDiagnostic"]=audit["compare"](payload["data"],local,day)
                report["identitySchemaDiagnostic"]=audit["identity_schema"](payload["data"])
                report["matchingObstacleDiagnostic"]=audit["matching_obstacles"](payload["data"],local,day)
                report["leagueLabelReviewDiagnostic"]=audit["league_label_review"](payload["data"],local,day)
                report["coverageDiagnostic"]["sourcePageComplete"]=complete_source_page(payload)
                if private_preview is not None:
                    proposed,status=recovery_preview(payload,local,day,audit,now)
                    report["privatePreviewStatus"]=status
                    if proposed is not None:
                        private_preview.update(proposed)
                        report["proposedMissingCells"]=len(proposed["proposedMissingCells"])
                        report["leagueIdentityReviewCount"]=len(proposed["leagueIdentityReviews"])
            return report
    except HTTPError as e:
        out = {"status":{401:"unauthorized",402:"payment_required_stop",403:"forbidden",429:"rate_limited"}.get(e.code,"http_error"),"httpStatus":e.code,"requests":1}
        if e.code == 429 and e.headers:
            out["retryAfterSeconds"] = header_count(e.headers, "Retry-After")
        return out
    except (URLError, OSError, TimeoutError):
        return {"status":"connection_failed","requests":1}
    except (ValueError, TypeError):
        return {"status":"invalid_response","requests":1}

def main():
    if (os.environ.get("GITHUB_ACTIONS"),os.environ.get("GITHUB_REF"),os.environ.get("GITHUB_REPOSITORY")) != ("true","refs/heads/main","pirat038038-BOAT/rallybook") or os.environ.get("GITHUB_EVENT_NAME") not in ("workflow_dispatch","schedule") or os.environ.get("SPORTSTATSAPI_REPOSITORY_PRIVATE")!="true":
        print("Trusted private main branch only.")
        return 1
    now=dt.datetime.now(dt.timezone.utc)
    day=now.date().isoformat()
    audit=runpy.run_path(str(Path(__file__).with_name("sportstatsapi-volleyball-audit.py")))
    try:local=audit["read_local"](day)
    except (OSError,ValueError,TypeError):local=None
    requested=os.environ.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and os.environ.get("SPORTSTATSAPI_PREVIEW")=="true"
    preview={} if requested else None
    result = probe(os.environ.get("SPORTSTATSAPI_FREE_KEY"),day,local=local,now=now,private_preview=preview)
    if requested and preview:
        # Runner-local file only; upload to private Actions, never dist/ or git.
        target=Path(os.environ["RUNNER_TEMP"])/"sportstatsapi-set-review.json"
        target.write_text(json.dumps(preview,ensure_ascii=False,indent=2),encoding="utf-8")
        result["privatePreviewCreated"]=True
    result["comparisonDateUtc"]=day
    if local is None:result["localComparison"]="unavailable"
    body = json.dumps(result, indent=2, ensure_ascii=True)
    print(body)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path,"a",encoding="utf-8") as f:
            f.write("### SportStatsAPI volleyball capability check (one request)\n\n```json\n"+body+"\n```\n")
    return 0 if result["status"]=="free_key_verified" else 1

if __name__=="__main__":
    sys.exit(main())
