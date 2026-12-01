"""Bounded private SportAPI.ai fixture staging; no canonical or dist writes."""
import datetime as dt
import json
import os
import pathlib
import runpy
import subprocess
import sys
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
def reserve():
    TICKET.unlink(missing_ok=True)
    if not enabled():
        print('SportAPI.ai reservation skipped: collector disabled or key unavailable',flush=True)
        return
    t = now()
    prior = read(REPORT, {})
    if t.timestamp() < prior.get("blockedUntil", 0):
        print("SportAPI.ai reservation skipped: provider cooldown",flush=True)
        return
    ledger = read(LEDGER, {"slots": {}})
    count = plan_slots(ledger, t)
    if not count:
        reason = "hour already reserved" if hour(t) in ledger.get("slots",{}) else "local quota ceiling"
        print("SportAPI.ai reservation skipped: "+reason,flush=True)
        return
    save(LEDGER, ledger)
    # Fail closed: no provider access unless reservation is pushed to main.
    def git(*args):
        subprocess.run(["git", *args], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    git("config", "user.name", "rallybook-hourly-bot")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    git("add", str(LEDGER.relative_to(ROOT)))
    git("commit", "--only", "-m", "Reserve SportAPI.ai free fixture quota", str(LEDGER.relative_to(ROOT)))
    git("push", "origin", "HEAD:main")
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

# Exact provider league ID/label pairs observed in the validated fixture cache.
# Grouped tables, cups and friendlies remain excluded; table schema is revalidated.
REVIEWED_LEAGUES = {
    1:"Spanish La Liga", 68102:"Spanish La Liga 2", 3:"Italian Serie A",
    68104:"Italian Serie B", 13:"Portuguese Primeira Liga", 19:"Danish Superligaen",
    11:"Norwegian Eliteserien", 12:"Polish Ekstraklasa", 16:"Turkish Super Lig",
    68097:"Ecuadorian LigaPro", 68109:"Honduran Liga Nacional", 64:"Indian Super League",
    65:"Liga MX", 68101:"Russian Premier League", 14:"Serbian Super Liga",
    17:"Ukraine Premier League", 68100:"Bolivian División Profesional",
    54:"League One", 55:"League Two", 81:"Northern Irish Premiership",
    24:"Premier League", 68:"Scottish Championship", 68094:"Colombian Primera A",
    7:"Czech First League", 66:"Nigerian Premier League",
    68098:"Paraguayan Primera División", 88:"Scottish Premiership",
}

def pick_standings(cache, tables, stamp, day):
    """Prefer today's missing tables, then near-future matches; exact observed pairs."""
    counts = {}
    names = {}
    horizon=(dt.date.fromisoformat(day)+dt.timedelta(days=7)).isoformat()
    for doc in cache.get("days", {}).values():
        try:
            age=(stamp-dt.datetime.fromisoformat(doc.get("checkedAt",""))).total_seconds()
        except (ValueError,TypeError):
            continue
        if not 0<=age<=43200:continue
        for r in doc.get("matches", []):
            lid = r.get("sourceLeagueId")
            if type(lid) is not int or lid not in REVIEWED_LEAGUES:continue
            if r.get("status") not in ("scheduled","live") or not day <= r.get("date","") <= horizon:continue
            names.setdefault(lid,set()).add(r.get("competition"))
            g=counts.setdefault(lid,[0,0])
            g[0]+=int(r["date"]==day);g[1]+=1
    choices = []
    for lid,(today_count,count) in counts.items():
        if names[lid] != {REVIEWED_LEAGUES[lid]}:continue
        prior = tables.get("attempts",{}).get(str(lid),{})
        try:
            last = dt.datetime.fromisoformat(prior.get("checkedAt",""))
            age = (stamp-last).total_seconds()
        except (ValueError,TypeError):
            age = float("inf")
        cooldown = 604800 if prior.get("status")=="unsupported_table_scope" else 86400 if prior.get("status")=="ok" else 21600
        if age >= cooldown:
            choices.append((0 if today_count else 1,0 if str(lid) not in tables.get("tables",{}) else 1,-today_count,-count,-age,lid))
    return min(choices)[-1] if choices else None

def record_rank_history(tables, table, checked):
    """One observed daily rank snapshot per league and season, no backfilling."""
    day=dt.datetime.fromisoformat(checked).astimezone(TZ).date().isoformat()
    key=str(table["leagueId"])
    seasons=tables.setdefault("rankHistory",{}).setdefault(key,{})
    series=seasons.setdefault(table["season"],{})
    prior=series.get(day,{})
    if prior.get("checkedAt","")<=checked:
        series[day]={"checkedAt":checked,"ranks":{str(r["teamId"]):r["rank"] for r in table["rows"]}}
    cutoff=(dt.date.fromisoformat(day)-dt.timedelta(days=89)).isoformat()
    for season in list(seasons):
        seasons[season]={d:v for d,v in seasons[season].items() if d>=cutoff}
        if not seasons[season]:del seasons[season]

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
            record_rank_history(tables,table,entry["checkedAt"])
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
        print("SportAPI.ai collection skipped: no active reservation",flush=True)
        return
    ticket = read(TICKET, {})
    TICKET.unlink()  # A consumed reservation cannot be reused.
    t = now()
    if (ticket.get("hour") != hour(t) or ticket.get("run") != os.environ.get("GITHUB_RUN_ID") or
            ticket.get("attempt") != os.environ.get("GITHUB_RUN_ATTEMPT")):
        print("SportAPI.ai collection skipped: expired or mismatched reservation",flush=True)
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
