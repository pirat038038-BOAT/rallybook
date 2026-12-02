"""Private free-plan connection test. Never publish response bodies or key fragments."""
import json
import os
import sys
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

URL = "https://api.volleyballapi.com/v1/usage"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def nonnegative(v):
    return type(v) is int and 0 <= v <= 10**9

def safe_report(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        return {"status": "invalid_response"}
    d = payload["data"]
    limits, calls = d.get("limits"), d.get("calls")
    if not isinstance(limits, dict) or not isinstance(calls, dict):
        return {"status": "invalid_response"}
    plan = d.get("plan")
    if plan not in ("Free", "Free key", "Live", "Archive", "Complete"):
        return {"status": "unknown_plan"}
    period = limits.get("quota_period")
    quota = limits.get("quota")
    daily, monthly = calls.get("today"), calls.get("this_month")
    rate = limits.get("per_minute")
    if period not in ("day", "month") or not all(nonnegative(v) for v in (quota, daily, monthly, rate)) or quota < 1 or rate < 1:
        return {"status": "invalid_response"}
    used = daily if period == "day" else monthly
    free = plan in ("Free", "Free key") and period == "day" and quota == 50
    return {"status": "free_key_verified" if free else "not_verified_free_plan",
            "plan": plan, "quotaPeriod": period, "quota": quota, "used": used,
            "remaining": max(0, quota-used), "perMinute": rate,
            "liveIncluded": d.get("live") is True,
            "pointsIncluded": d.get("points") is True,
            "playersIncluded": d.get("players") is True}

def probe(token, opener=None):
    if not token:
        return {"status": "missing_secret"}
    try:
        request = Request(URL, headers={"Authorization": "Bearer "+token, "Accept": "application/json"})
        with (opener or build_opener(NoRedirect())).open(request, timeout=12) as res:
            raw = res.read(65537)
            if len(raw) > 65536:
                return {"status": "response_too_large"}
            return safe_report(json.loads(raw))
    except HTTPError as e:
        return {"status": {401:"unauthorized",403:"forbidden",429:"rate_limited"}.get(e.code,"http_error"), "httpStatus":int(e.code)}
    except (URLError, OSError, TimeoutError):
        return {"status":"connection_failed"}
    except (TypeError, ValueError):
        return {"status":"invalid_response"}

def private_main_context(env):
    """Read the runner event's repository visibility; unknown is not private."""
    if (env.get("GITHUB_ACTIONS")!="true" or env.get("GITHUB_REF")!="refs/heads/main"
            or env.get("GITHUB_REPOSITORY")!="pirat038038-BOAT/rallybook"):
        return False
    path=env.get("GITHUB_EVENT_PATH")
    if not path:return False
    try:
        with Path(path).open("rb") as fh:
            raw=fh.read(2_000_001)
        if len(raw)>2_000_000:return False
        event=json.loads(raw)
    except (OSError,ValueError,TypeError):return False
    repo=event.get("repository") if isinstance(event,dict) else None
    return (isinstance(repo,dict) and repo.get("full_name")==env["GITHUB_REPOSITORY"]
            and repo.get("private") is True and repo.get("visibility") in (None,"private"))

def main():
    # Connection summaries include account-specific quota; never run publicly.
    if not private_main_context(os.environ) or os.environ.get("GITHUB_EVENT_NAME")!="workflow_dispatch":
        print("Connection test restricted to manual private main branch runs.")
        return 1
    result = probe(os.environ.get("VOLLEYBALLAPI_FREE_KEY"))
    summary = json.dumps(result, ensure_ascii=True, indent=2)
    print(summary)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path,"a",encoding="utf-8") as f:
            f.write("### VolleyballAPI connection (usage only)\n\n```json\n"+summary+"\n```\n")
    return 0 if result["status"]=="free_key_verified" else 1

if __name__=="__main__":
    sys.exit(main())
