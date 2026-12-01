"""Bounded private SportAPI.ai fixture staging; no canonical or dist writes."""
import datetime as dt
import json
import os
import pathlib
import runpy
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROBE = runpy.run_path(str(ROOT / "scripts/sportapi-ai-connection-check.py"))
LEDGER = ROOT / "data/sportapi-ai-quota.json"
REPORT = ROOT / "data/sportapi-ai-fixture-health.json"
CACHE = ROOT / "data/sportapi-ai-fixtures.json"
TICKET = pathlib.Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "rallybook-sportapi-ai-ticket.json"
UTC = dt.timezone.utc
TZ = ZoneInfo("Asia/Bangkok")
DAY_CAP, MONTH_CAP, HOUR_CAP = 120, 3600, 4
TABLES = ROOT / "data/sportapi-ai-standings.json"
TABLE = runpy.run_path(str(ROOT / "scripts/sportapi-ai-standings-check.py"))
def now():
    return dt.datetime.now(UTC)
def hour(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H")
def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default
def save(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(path)
def enabled():
    return (os.environ.get("GITHUB_ACTIONS") == "true" and
            os.environ.get("GITHUB_REF") == "refs/heads/main" and
            os.environ.get("SPORTAPI_AI_PRIVATE_COLLECTION_ENABLED") == "yes" and
            os.environ.get("SPORTAPI_AI_FREE_KEY", "").startswith("sk_live_"))
def plan_slots(ledger, t):
    key = hour(t)
    slots = ledger.setdefault("slots", {})
    if key in slots:
        return 0
    day, month = key[:10], key[:7]
    used_day = sum(v for k,v in slots.items() if k.startswith(day))
    used_month = sum(v for k,v in slots.items() if k.startswith(month))
    count = min(HOUR_CAP, max(0, DAY_CAP-used_day), max(0, MONTH_CAP-used_month))
    if count:
        slots[key] = count
    return count
def reserve_remote(root, stamp, clock=now):
    """Commit only the quota ledger on the current remote tip, not the dirty refresh tree.

    A non-fast-forward race is safe to reconsider only after fetching the new
    ledger. Never force push or assume a failed/ambiguous push was successful.
    """
    ledger_path = "data/sportapi-ai-quota.json"
    report_path = "data/sportapi-ai-fixture-health.json"
    def git(*args, env=None, input=None, check=True):
        return subprocess.run(["git", *args], cwd=root, env=env, input=input,
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              check=check, timeout=25)
    def remote_json(base, path, default):
        exists = git("ls-tree", base, "--", path).stdout.strip()
        if not exists:
            return default
        return json.loads(git("show", base+":"+path).stdout)
    for attempt in range(3):
        if hour(clock()) != hour(stamp):
            return 0, "hour_changed"
        git("fetch", "--no-tags", "origin", "refs/heads/main")
        base = git("rev-parse", "FETCH_HEAD").stdout.strip()
        prior = remote_json(base, report_path, {})
        if clock().timestamp() < prior.get("blockedUntil", 0):
            return 0, "provider_cooldown"
        ledger = remote_json(base, ledger_path, {"slots": {}})
        if hour(stamp) in ledger.get("slots", {}):
            return 0, "hour_already_reserved"
        count = plan_slots(ledger, stamp)
        if not count:
            return 0, "local_quota_ceiling"
        with tempfile.TemporaryDirectory(prefix="sportapi-ledger-") as temp:
            env = {**os.environ, "GIT_INDEX_FILE": str(pathlib.Path(temp)/"index"),
                   "GIT_AUTHOR_NAME": "rallybook-hourly-bot",
                   "GIT_AUTHOR_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com",
                   "GIT_COMMITTER_NAME": "rallybook-hourly-bot",
                   "GIT_COMMITTER_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}
            git("read-tree", base, env=env)
            raw = json.dumps(ledger, ensure_ascii=False, separators=(",", ":"))+"\n"
            blob = git("hash-object", "-w", "--stdin", input=raw, env=env).stdout.strip()
            git("update-index", "--add", "--cacheinfo", "100644,"+blob+","+ledger_path, env=env)
            tree = git("write-tree", env=env).stdout.strip()
            commit = git("commit-tree", tree, "-p", base, "-m", "Reserve SportAPI.ai free fixture quota", env=env).stdout.strip()
        if hour(clock()) != hour(stamp):
            return 0, "hour_changed"
        result = git("push", "origin", commit+":refs/heads/main", check=False)
        if result.returncode == 0:
            return count, "reserved"
        # A normal fast-forward rejection can be retried against the newest
        # ledger. Auth, transport and ambiguous failures must not grant a ticket.
        if not any(x in result.stderr for x in ("(fetch first)", "(non-fast-forward)", "cannot lock ref")):
            return 0, "push_unverified"
    return 0, "concurrent_main_updates"

def reserve():
    TICKET.unlink(missing_ok=True)
    if not enabled():
        print("SportAPI.ai reservation skipped: disabled or key unavailable", flush=True)
        return
    t = now()
    count, reason = reserve_remote(ROOT, t)
    print("SportAPI.ai reservation:", reason, flush=True)
    if count and hour(now()) == hour(t):
        save(TICKET, {"hour": hour(t), "count": count, "run": os.environ.get("GITHUB_RUN_ID"),
                      "attempt": os.environ.get("GITHUB_RUN_ATTEMPT")})

def quota_ok(q):
    return (q.get("dailyLimit") == 1000 and q.get("monthlyLimit") == 7000 and
            q.get("dailyRemaining", -1) > 20 and q.get("monthlyRemaining", -1) > 100)
def planned_dates(day, cache, stamp):
    """Always prioritize today; select at most one stale future source date."""
    current = PROBE["source_dates_for_bangkok"](day)
    base = dt.date.fromisoformat(day)
    future = sorted({d for offset in range(1, 8)
                     for d in PROBE["source_dates_for_bangkok"]((base + dt.timedelta(days=offset)).isoformat())}
                    - set(current))
    choices = []
    for date in future:
        raw = cache.get("days", {}).get(date, {}).get("checkedAt")
        try:
            t = dt.datetime.fromisoformat(raw)
            age = (stamp - t).total_seconds() if t.utcoffset() is not None else -1
        except (ValueError, TypeError):
            age = -1
        if age < 0 or age >= 21600:
            choices.append((0 if age < 0 else 1, -max(age, 0), date))
    return current + ([min(choices)[2]] if choices else [])

def pick_standings(cache, tables, stamp, day):
    """Rotate observed league IDs only; avoid group/cup/friendly labels."""
    allowed = {"Spanish La Liga", "Spanish La Liga 2", "Italian Serie A", "Italian Serie B",
               "Portuguese Primeira Liga", "Danish Superligaen", "Norwegian Eliteserien",
               "Polish Ekstraklasa", "Turkish Super Lig", "Ecuadorian LigaPro"}
    counts = {}
    names = {}
    for doc in cache.get("days", {}).values():
        for r in doc.get("matches", []):
            lid = r.get("sourceLeagueId")
            if type(lid) is not int or lid <= 0 or r.get("competition") not in allowed:
                continue
            if r.get("status") not in ("scheduled","live") or not day <= r.get("date","") <= (dt.date.fromisoformat(day)+dt.timedelta(days=7)).isoformat():
                continue
            names.setdefault(lid,set()).add(r["competition"])
            counts[lid] = counts.get(lid,0)+1
    choices = []
    for lid,count in counts.items():
        if len(names[lid]) != 1:
            continue
        prior = tables.get("attempts",{}).get(str(lid),{})
        try:
            last = dt.datetime.fromisoformat(prior.get("checkedAt",""))
            age = (stamp-last).total_seconds()
        except (ValueError,TypeError):
            age = float("inf")
        cooldown = 604800 if prior.get("status")=="unsupported_table_scope" else 86400
        if age >= cooldown:
            choices.append((0 if not prior else 1,-count,-age,lid))
    return min(choices)[-1] if choices else None

def collect_standings(cache, tables, report, ticket, token, day):
    if report.get("blockedUntil") or report["requests"] >= ticket["count"] or hour(now()) != ticket["hour"]:
        return
    if report.get("currentWindowStatus") != "ok" or not quota_ok(report.get("quota",{})):
        return
    lid = pick_standings(cache,tables,now(),day)
    if lid is None:
        return
    report["requests"] += 1
    entry = {"leagueId":lid,"checkedAt":now().isoformat(),"status":"reserved"}
    report["standings"] = entry
    tables.setdefault("attempts",{})[str(lid)] = entry
    save(TABLES,tables)
    save(REPORT,report)
    try:
        req = urllib.request.Request("https://sportapi.ai/api/standings/"+str(lid),
              headers={"X-Api-Key":token,"Accept":"application/json","User-Agent":"Rallybook/1.0"})
        with urllib.request.build_opener(PROBE["NoRedirect"]()).open(req,timeout=15) as response:
            q=PROBE["rate_limits"](response.headers);raw=response.read(4000001)
        report["quota"]=q
        if not quota_ok(q):
            report["blockedUntil"]=int(now().timestamp())+86400
            report["stopReason"]="quota_or_plan_unverified"
        if len(raw)>4000000:raise ValueError("oversize")
        table=TABLE["normalize_table"](json.loads(raw),lid)
        entry.update(status=table["status"],received=table["received"],valid=len(table["rows"]),season=table["season"])
        ranks=[r["rank"] for r in table["rows"]]
        if table["status"]=="ok" and len(ranks)==table["received"] and len(ranks)>=2 and ranks==list(range(1,len(ranks)+1)):
            tables.setdefault("tables",{})[str(lid)]={**table,"checkedAt":entry["checkedAt"]}
        elif table["status"]=="ok":
            entry["status"]="partial_table"
    except urllib.error.HTTPError as e:
        entry.update(status="http_error",httpStatus=e.code)
        if e.code in (401,403,429):
            report["blockedUntil"]=int(now().timestamp())+max(86400,PROBE["rate_limits"](e.headers or {}).get("retryAfterSeconds",0))
    except (OSError,ValueError,TypeError,KeyError):
        entry["status"]="invalid_or_unavailable"
    save(TABLES,tables)
    save(REPORT,report)

def collect():
    if not enabled() or not TICKET.exists():
        return
    ticket = read(TICKET, {})
    TICKET.unlink()  # A consumed reservation cannot be reused.
    t = now()
    if (ticket.get("hour") != hour(t) or ticket.get("run") != os.environ.get("GITHUB_RUN_ID") or
            ticket.get("attempt") != os.environ.get("GITHUB_RUN_ATTEMPT")):
        return
    day = t.astimezone(TZ).date().isoformat()
    cache = read(CACHE, {"days": {}})
    today_dates = PROBE["source_dates_for_bangkok"](day)
    dates = planned_dates(day, cache, t)
    report = {"provider": "SportAPI.ai", "checkedAt": t.isoformat(), "bangkokDate": day,
              "reserved": ticket["count"], "requests": 0, "dates": {}, "status": "partial",
              "currentSourceDates": today_dates, "plannedSourceDates": dates}
    token = os.environ["SPORTAPI_AI_FREE_KEY"]
    for date in dates[:ticket["count"]]:
        if hour(now()) != ticket["hour"]:
            break
        report["requests"] += 1
        report["dates"][date] = {"status": "reserved"}
        save(REPORT, report)
        try:
            req = urllib.request.Request("https://sportapi.ai/api/fixtures/date/" + date,
                        headers={"X-Api-Key": token, "Accept": "application/json", "User-Agent": "Rallybook/1.0"})
            with urllib.request.build_opener(PROBE["NoRedirect"]()).open(req, timeout=15) as response:
                q = PROBE["rate_limits"](response.headers)
                raw = response.read(4000001)
            report["quota"] = q
            if len(raw) > 4000000:
                raise ValueError("oversize")
            payload = json.loads(raw)
            stats = PROBE["summarize"](payload, date)
            rows = PROBE["normalize_fixtures"](payload, date)
            if stats["received"] and not rows:
                raise ValueError("schema mismatch")
            # Keep only normalized source rows in the private repository, never dist.
            cache["days"][date] = {"checkedAt": now().isoformat(), "matches": rows}
            report["dates"][date] = {"status": "ok", **stats}
            if not quota_ok(q):
                report["blockedUntil"] = int(now().timestamp()) + 86400
                report["stopReason"] = "quota_or_plan_unverified"
                break
        except urllib.error.HTTPError as e:
            report["dates"][date] = {"status": "http_error", "httpStatus": e.code}
            if e.code in (401, 403, 429):
                q = PROBE["rate_limits"](e.headers or {})
                report["blockedUntil"] = int(now().timestamp()) + max(86400, q.get("retryAfterSeconds", 0))
            break
        except (OSError, ValueError, TypeError, KeyError):
            report["dates"][date] = {"status": "invalid_or_unavailable"}
            break
    # Preserve recent valid snapshots after transient errors, not unlimited history.
    cutoff = (t.astimezone(ZoneInfo("Europe/Berlin")).date() - dt.timedelta(days=3)).isoformat()
    cache["days"] = {k:v for k,v in cache["days"].items() if k >= cutoff}
    report["currentWindowStatus"] = "ok" if all(report["dates"].get(d, {}).get("status") == "ok" for d in today_dates) else "partial"
    if all(report["dates"].get(d, {}).get("status") == "ok" for d in dates):
        report["status"] = "ok"
    save(CACHE, cache)
    save(REPORT, report)
    collect_standings(cache,read(TABLES,{}),report,ticket,token,day)
    print("SportAPI.ai private fixture report", json.dumps(report, ensure_ascii=False), flush=True)
if __name__ == "__main__":
    if sys.argv[1:] == ["--reserve"]:
        reserve()
    elif sys.argv[1:] == ["--collect"]:
        collect()
    else:
        raise SystemExit("Specify --reserve or --collect")
