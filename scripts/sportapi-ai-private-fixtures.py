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
LIFECYCLE = runpy.run_path(str(ROOT / "scripts/api-lifecycle.py"))
PROBE = runpy.run_path(str(ROOT / "scripts/sportapi-ai-connection-check.py"))
LEDGER = ROOT / "data/sportapi-ai-quota.json"
REPORT = ROOT / "data/sportapi-ai-fixture-health.json"
CACHE = ROOT / "data/sportapi-ai-fixtures.json"
RESULTS = ROOT / "data/sportapi-ai-result-history.json"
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

def refresh_observed_form():
    """Rebuild private analysis from the existing archive, no provider call."""
    try:
        subprocess.run([sys.executable,str(ROOT/"scripts/sportapi-ai-observed-form.py")],
                       cwd=ROOT,check=True,timeout=25)
    except (subprocess.TimeoutExpired,subprocess.CalledProcessError):
        print("SportAPI.ai observed form regeneration failed safely",flush=True)

def reserve():
    TICKET.unlink(missing_ok=True)
    # Recover already observed results before deciding whether a new API call
    # is allowed. The original checkedAt is preserved and no quota is consumed.
    if enabled():
        history=read(RESULTS,{"days":{}})
        seeded=seed_result_history(history,read(CACHE,{}),read(REPORT,{}),now())
        if seeded:
            prune_results(history,now())
            save(RESULTS,history)
            print("SportAPI.ai result history seeded from verified cache:",seeded,flush=True)
        refresh_observed_form()
    if not enabled():
        print("SportAPI.ai reservation skipped: disabled or key unavailable", flush=True)
        return
    t = now()
    if not LIFECYCLE["request_allowed"]("sportapi_ai",os.environ,t):
        print("SportAPI.ai reservation deferred by lifecycle",flush=True)
        return
    count, reason = reserve_remote(ROOT, t)
    print("SportAPI.ai reservation:", reason, flush=True)
    if count and hour(now()) == hour(t):
        save(TICKET, {"hour": hour(t), "count": count, "run": os.environ.get("GITHUB_RUN_ID"),
                      "attempt": os.environ.get("GITHUB_RUN_ATTEMPT")})

def quota_ok(q):
    return (q.get("dailyLimit") == 1000 and q.get("monthlyLimit") == 7000 and
            q.get("dailyRemaining", -1) > 20 and q.get("monthlyRemaining", -1) > 100)
def historical_gap(day, history, stamp, excluded, min_offset=1, max_offset=14):
    """Rotate recent missing dates first; revisit partial evidence after 24 hours."""
    source_today=stamp.astimezone(ZoneInfo("Europe/Berlin")).date()
    choices=[]
    for offset in range(max(1,min_offset),min(89,max_offset)+1):
        date=(source_today-dt.timedelta(days=offset)).isoformat()
        if date in excluded:continue
        doc=history.get("days",{}).get(date,{})
        observed=doc.get("checkedAt")
        try:
            checked=dt.datetime.fromisoformat(observed)
            finalized=(checked.utcoffset() is not None and checked<=stamp
                       and checked.astimezone(ZoneInfo("Europe/Berlin")).date()>dt.date.fromisoformat(date))
            age=(stamp-checked).total_seconds() if finalized else None
        except (ValueError,TypeError):
            finalized=False
            age=None
        if not finalized:
            choices.append((0,offset,offset,date))
        elif age>=86400 and (doc.get("rejected",0)>0 or doc.get("unresolved",0)>0):
            choices.append((1,-age,offset,date))
    return min(choices)[-1] if choices else None

def planned_dates(day, cache, stamp, history=None):
    """Prioritize today's two source dates; rotate one future or historical slot."""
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
    # Reserve at most one of every four UTC hourly windows for recent history.
    # Other hours prioritize future coverage. If no future refresh is needed,
    # use the spare slot for an observed-history gap.
    if history is not None and (stamp.astimezone(UTC).hour%4==0 or not choices):
        # One designated historical window each UTC day explores days 15–90
        # (89 previous source dates plus today). Other historical windows
        # continue to prioritize the recent 14 days.
        if stamp.astimezone(UTC).hour==0:
            older=historical_gap(day,history,stamp,set(current),15,89)
            if older:return current+[older]
        gap=historical_gap(day,history,stamp,set(current))
        if gap:return current+[gap]
        older=historical_gap(day,history,stamp,set(current),15,89)
        if older:return current+[older]
    # Far-future collection uses only spare slots, or a designated daily
    # rotation once all near-future source dates have been observed.
    # Keep the existing seven-day priority and four-request hourly ceiling.
    if history is not None:
        near_observed=all(age is not None and 0<=age<=43200 for date in future
                          for age in [age_seconds(cache.get("days",{}).get(date,{}).get("checkedAt"),stamp)])
        if near_observed and (not choices or stamp.astimezone(UTC).hour==11):
            extra=sorted({d for offset in range(8,15)
                       for d in PROBE["source_dates_for_bangkok"]((base+dt.timedelta(days=offset)).isoformat())}
                       -set(current)-set(future))
            far=[]
            for date in extra:
                age=age_seconds(cache.get("days",{}).get(date,{}).get("checkedAt"),stamp)
                if age is None or age<0 or age>=86400:
                    far.append((0 if age is None or age<0 else 1,-max(age or 0,0),date))
            if far:return current+[min(far)[2]]
    return current + ([min(choices)[2]] if choices else [])

# Exact ID/label pairs observed in the normalized football fixture cache.
# Grouped competitions, cups, and friendlies remain outside this reviewed list.
REVIEWED_LEAGUES = {
    1:"Spanish La Liga",68102:"Spanish La Liga 2",3:"Italian Serie A",
    68104:"Italian Serie B",13:"Portuguese Primeira Liga",19:"Danish Superligaen",
    11:"Norwegian Eliteserien",12:"Polish Ekstraklasa",16:"Turkish Super Lig",
    68097:"Ecuadorian LigaPro",68109:"Honduran Liga Nacional",64:"Indian Super League",
    65:"Liga MX",68101:"Russian Premier League",14:"Serbian Super Liga",
    17:"Ukraine Premier League",68100:"Bolivian División Profesional",
    54:"League One",55:"League Two",81:"Northern Irish Premiership",
    24:"Premier League",68:"Scottish Championship",68094:"Colombian Primera A",
    7:"Czech First League",66:"Nigerian Premier League",
    68098:"Paraguayan Primera División",88:"Scottish Premiership",
}

def age_seconds(raw, stamp):
    try:
        return (stamp-dt.datetime.fromisoformat(raw)).total_seconds()
    except (ValueError,TypeError):
        return None

def pick_standings(cache, tables, stamp, day):
    """Use fresh, unambiguous league IDs; prioritize current-day missing tables."""
    horizon=(dt.date.fromisoformat(day)+dt.timedelta(days=7)).isoformat()
    counts={}
    labels={}
    seen=set()
    for doc in cache.get("days",{}).values():
        age=age_seconds(doc.get("checkedAt"),stamp)
        if age is None or not 0<=age<=43200:continue
        for r in doc.get("matches",[]):
            lid=r.get("sourceLeagueId")
            if type(lid) is not int or lid not in REVIEWED_LEAGUES:continue
            labels.setdefault(lid,set()).add(r.get("competition"))
            if r.get("status") not in ("scheduled","live") or not day<=r.get("date","")<=horizon:continue
            if r.get("id") and r["id"] in seen:continue
            if r.get("id"):seen.add(r["id"])
            g=counts.setdefault(lid,[0,0])
            g[0]+=int(r["date"]==day)
            g[1]+=1
    choices=[]
    for lid,(today_count,count) in counts.items():
        if labels[lid]!={REVIEWED_LEAGUES[lid]}:continue
        prior=tables.get("attempts",{}).get(str(lid),{})
        age=age_seconds(prior.get("checkedAt"),stamp)
        if age is None:age=float("inf")
        cooldown=604800 if prior.get("status")=="unsupported_table_scope" else 86400 if prior.get("status")=="ok" else 21600
        if age<cooldown:continue
        existing=tables.get("tables",{}).get(str(lid),{})
        table_age=age_seconds(existing.get("checkedAt"),stamp)
        fresh=table_age is not None and 0<=table_age<=86400 and existing.get("status")=="ok"
        choices.append((0 if today_count else 1,1 if fresh else 0,-today_count,-count,-age,lid))
    return min(choices)[-1] if choices else None

def record_rank_history(tables, table, checked):
    """Retain the earliest and latest genuine observations per Bangkok day.
    Preserve the old latest-only schema for existing consumers.
    """
    day=dt.datetime.fromisoformat(checked).astimezone(TZ).date().isoformat()
    league_key=str(table["leagueId"]);season_key=table["season"]
    history=tables.setdefault("rankHistory",{})
    series=history.setdefault(league_key,{}).setdefault(season_key,{})
    first_history=tables.setdefault("rankHistoryFirst",{})
    first=first_history.setdefault(league_key,{}).setdefault(season_key,{})
    hourly_history=tables.setdefault("rankHistoryHourly",{})
    hourly=hourly_history.setdefault(league_key,{}).setdefault(season_key,{}).setdefault(day,{})
    observation={"checkedAt":checked,"ranks":{str(r["teamId"]):r["rank"] for r in table["rows"]}}
    # Seed only from the original retained observation, never invent an earlier time.
    prior=series.get(day)
    for candidate in (prior,observation):
        if not isinstance(candidate,dict) or not isinstance(candidate.get("checkedAt"),str):continue
        if day not in first or candidate["checkedAt"]<first[day]["checkedAt"]:
            first[day]=candidate
    if series.get(day,{}).get("checkedAt","")<=checked:
        series[day]=observation
    # Keep one observation per UTC hour, using its actual timestamp.
    # Preserve conflicts at the same instant instead of silently overwriting.
    def stamp(value):
        return dt.datetime.fromisoformat(value).astimezone(dt.timezone.utc)
    for candidate in (prior,observation):
        if not isinstance(candidate,dict) or not isinstance(candidate.get("checkedAt"),str):continue
        at=stamp(candidate["checkedAt"])
        key=at.strftime("%Y-%m-%dT%H")
        saved=hourly.get(key)
        if saved is None or at<stamp(saved["checkedAt"]):
            hourly[key]=candidate
        elif at==stamp(saved["checkedAt"]) and candidate.get("ranks")!=saved.get("ranks"):
            hourly[key]={**saved,"conflicting":True}
    cutoff=(dt.date.fromisoformat(day)-dt.timedelta(days=89)).isoformat()
    for archive in (history,first_history,hourly_history):
        for league,seasons in list(archive.items()):
            for season,dates in list(seasons.items()):
                seasons[season]={d:v for d,v in dates.items() if d>=cutoff}
                if not seasons[season]:del seasons[season]
            if not seasons:del archive[league]


def standings_skip_reason(report,ticket,stamp):
    if report.get("stopReason")=="lifecycle_policy":return "lifecycle_policy"
    if report.get("blockedUntil"):return "provider_cooldown"
    if report["requests"]>=ticket["count"]:return "reservation_exhausted"
    if hour(stamp)!=ticket["hour"]:return "reservation_expired"
    if report.get("currentWindowStatus")!="ok":return "current_fixture_window_partial"
    if not quota_ok(report.get("quota",{})):return "quota_unverified"
    return None

def collect_standings(cache, tables, report, ticket, token, day):
    reason=standings_skip_reason(report,ticket,now())
    if reason:
        report["standingsSkipReason"]=reason
        save(REPORT,report)
        return
    lid = pick_standings(cache,tables,now(),day)
    if lid is None:
        report["standingsSkipReason"]="no_eligible_league_or_cooldown"
        save(REPORT,report)
        return
    if not LIFECYCLE["request_allowed"]("sportapi_ai",os.environ,now()):
        report["standingsSkipReason"]="lifecycle_policy"
        save(REPORT,report)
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

def record_result_day(history, source_date, rows, stats, stamp):
    """Replace only an actually observed source-day result snapshot.
    Keep final-score observations separate from current fixtures and canonical results.
    """
    dates=history.setdefault("days",{})
    prior=dates.get(source_date,{})
    age=age_seconds(prior.get("checkedAt"),stamp)
    if age is not None and age<0:return
    counts={}
    for r in rows:
        mid=r.get("id")
        if isinstance(mid,str):counts[mid]=counts.get(mid,0)+1
    finals=[]
    for r in rows:
        mid=r.get("id")
        score=r.get("score")
        if (not isinstance(mid,str) or counts.get(mid)!=1 or r.get("provider")!="SportAPI.ai"
            or r.get("sourceDate")!=source_date or r.get("status")!="completed"
            or r.get("sourceStatus") not in ("FT","AET","PENS")
            or not isinstance(score,list) or len(score)!=2
            or not all(type(x) is int and 0<=x<=100 for x in score)):
            continue
        start=age_seconds(r.get("start"),stamp)
        if start is None or start<0:continue
        finals.append(r)
    # A source response can be partly valid. Preserve the evidence of
    # unresolved rows without treating an empty or partial day as complete.
    unresolved=sum(r.get("status") in ("scheduled","live","suspended") or
                   (r.get("status")=="completed" and r not in finals) for r in rows)
    dates[source_date]={"checkedAt":stamp.isoformat(),"received":stats["received"],
                        "valid":stats["valid"],"rejected":stats["rejected"],
                        "unresolved":unresolved,"matches":finals}
    history["provider"]="SportAPI.ai"
    history["scope"]="observed source-day snapshots; incomplete historical coverage; no canonical merge"

def seed_result_history(history,cache,report,stamp):
    """Recover missing archival dates from matching successful cache evidence.

    Do not overwrite history or refresh its timestamps. A cache without matching
    receipt statistics is not evidence of a complete source-day observation.
    """
    if report.get("provider")!="SportAPI.ai":return 0
    observed_run=age_seconds(report.get("checkedAt"),stamp)
    if observed_run is None or observed_run<0:return 0
    source_day=stamp.astimezone(ZoneInfo("Europe/Berlin")).date()
    lower=(source_day-dt.timedelta(days=89)).isoformat()
    upper=source_day.isoformat()
    seeded=0
    for date,doc in cache.get("days",{}).items():
        if not lower<=date<=upper or date in history.get("days",{}):continue
        receipt=report.get("dates",{}).get(date,{})
        if receipt.get("status")!="ok":continue
        raw=doc.get("checkedAt")
        age=age_seconds(raw,stamp)
        if age is None or not 0<=age<=observed_run or observed_run-age>120:continue
        rows=doc.get("matches")
        if not isinstance(rows,list) or not all(isinstance(r,dict) and r.get("provider")=="SportAPI.ai" and r.get("sourceDate")==date for r in rows):continue
        if not all(type(receipt.get(k)) is int and receipt[k]>=0 for k in ("received","valid","rejected")):continue
        if receipt["valid"]!=len(rows) or receipt["received"]!=receipt["valid"]+receipt["rejected"]:continue
        checked=dt.datetime.fromisoformat(raw)
        if date>checked.astimezone(ZoneInfo("Europe/Berlin")).date().isoformat():continue
        record_result_day(history,date,rows,receipt,checked)
        history["days"][date]["origin"]="verified_fixture_cache"
        seeded+=1
    return seeded

def prune_results(history,stamp):
    day=stamp.astimezone(ZoneInfo("Europe/Berlin")).date()
    lo=(day-dt.timedelta(days=89)).isoformat()
    hi=day.isoformat()
    history["days"]={k:v for k,v in history.get("days",{}).items() if lo<=k<=hi}
    ids={}
    for d in history["days"].values():
        for r in d.get("matches",[]):
            mid=r.get("id")
            ids[mid]=ids.get(mid,0)+1
    return {"sourceDays":len(history["days"]),
            "daysWithRejectedRows":sum(v.get("rejected",0)>0 for v in history["days"].values()),
            "daysWithUnresolvedRows":sum(v.get("unresolved",0)>0 for v in history["days"].values()),
            "uniqueFinalMatches":sum(n==1 for n in ids.values()),
            "ambiguousIds":sum(n>1 for n in ids.values()),
            "scope":"observed final scores only, not complete league history"}

def future_coverage(cache,stamp):
    """Private source-window evidence for Bangkok days 1–14; no invented counts."""
    today=stamp.astimezone(TZ).date()
    days={}
    for offset in range(1,15):
        day=(today+dt.timedelta(days=offset)).isoformat()
        required=PROBE["source_dates_for_bangkok"](day)
        fresh=[]
        for date in required:
            doc=cache.get("days",{}).get(date,{})
            age=age_seconds(doc.get("checkedAt"),stamp)
            if age is not None and 0<=age<=(43200 if offset<=7 else 86400) and isinstance(doc.get("matches"),list):
                fresh.append(date)
        days[day]={"sourceDatesExpected":len(required),"sourceDatesFresh":len(fresh),
                   "window":"complete" if len(fresh)==len(required) else "partial" if fresh else "unavailable"}
    return {"horizonDays":14,"scope":"private source date freshness, not complete world football coverage",
            "days":days}

def historical_coverage(history,stamp):
    """Count observed source dates, not a claim of complete league results."""
    today=stamp.astimezone(ZoneInfo("Europe/Berlin")).date()
    groups={}
    for lo,hi in ((1,14),(15,30),(31,60),(61,89)):
        counts={"expectedSourceDays":hi-lo+1,"observedSourceDays":0,
                "afterDayObserved":0,"partialEvidenceDays":0}
        for offset in range(lo,hi+1):
            date=(today-dt.timedelta(days=offset)).isoformat()
            doc=history.get("days",{}).get(date,{})
            raw=doc.get("checkedAt")
            age=age_seconds(raw,stamp)
            if age is None or age<0 or not isinstance(doc.get("matches"),list):continue
            counts["observedSourceDays"]+=1
            checked=dt.datetime.fromisoformat(raw)
            if checked.astimezone(ZoneInfo("Europe/Berlin")).date()>dt.date.fromisoformat(date):
                counts["afterDayObserved"]+=1
            if doc.get("rejected",0)>0 or doc.get("unresolved",0)>0:
                counts["partialEvidenceDays"]+=1
        counts["missingSourceDays"]=counts["expectedSourceDays"]-counts["observedSourceDays"]
        groups[f"{lo}-{hi}"]=counts
    return {"retentionSourceDays":90,"previousSourceDays":89,"groups":groups,
            "scope":"observed source dates only; after-day observation does not prove complete results"}

def checkpoint_fixtures(cache,history,report,stamp):
    """Persist successful fixture observations before the next optional request.

    A later timeout must not erase a validated date. Freshness remains the
    actual observation time, and an unfinished report remains partial.
    """
    cutoff=(stamp.astimezone(ZoneInfo("Europe/Berlin")).date()-dt.timedelta(days=3)).isoformat()
    cache["days"]={k:v for k,v in cache.get("days",{}).items() if k>=cutoff}
    report["currentWindowStatus"]="ok" if all(
        report["dates"].get(d,{}).get("status")=="ok" for d in report["currentSourceDates"]) else "partial"
    report["status"]="ok" if all(
        report["dates"].get(d,{}).get("status")=="ok" for d in report["plannedSourceDates"]) else "partial"
    report["resultHistory"]=prune_results(history,stamp)
    report["futureCoverage"]=future_coverage(cache,stamp)
    report["historicalCoverage"]=historical_coverage(history,stamp)
    save(CACHE,cache)
    save(RESULTS,history)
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
        print("SportAPI.ai collection skipped: reservation expired or run mismatch",flush=True)
        return
    day = t.astimezone(TZ).date().isoformat()
    cache = read(CACHE, {"days": {}})
    history = read(RESULTS, {"days": {}})
    today_dates = PROBE["source_dates_for_bangkok"](day)
    dates = planned_dates(day, cache, t, history)
    report = {"provider": "SportAPI.ai", "checkedAt": t.isoformat(), "bangkokDate": day,
              "reserved": ticket["count"], "requests": 0, "dates": {}, "status": "partial",
              "currentSourceDates": today_dates, "plannedSourceDates": dates,
              "optionalDatePurpose": ("historical_revisit" if len(dates)>len(today_dates)
                 and dates[-1]<min(today_dates) else "future_refresh" if len(dates)>len(today_dates) else "none")}
    token = os.environ["SPORTAPI_AI_FREE_KEY"]
    for date in dates[:ticket["count"]]:
        if hour(now()) != ticket["hour"]:
            report["stopReason"]="reservation_expired"
            break
        if not LIFECYCLE["request_allowed"]("sportapi_ai",os.environ,now()):
            report["stopReason"]="lifecycle_policy"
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
            observed=now()
            cache["days"][date] = {"checkedAt": observed.isoformat(), "matches": rows}
            # Future dates never enter the historical result store.
            if date<=observed.astimezone(ZoneInfo("Europe/Berlin")).date().isoformat():
                record_result_day(history,date,rows,stats,observed)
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
        finally:
            # Save each verified date, and the exact failure state if the next
            # source response fails. Never mark unattempted dates successful.
            checkpoint_fixtures(cache,history,report,now())
    checkpoint_fixtures(cache,history,report,now())
    # Standings use the reserved fourth slot before any offline analysis.
    collect_standings(cache,read(TABLES,{}),report,ticket,token,day)
    refresh_observed_form()
    print("SportAPI.ai private fixture report", json.dumps(report, ensure_ascii=False), flush=True)
if __name__ == "__main__":
    if sys.argv[1:] == ["--reserve"]:
        reserve()
    elif sys.argv[1:] == ["--collect"]:
        collect()
    else:
        raise SystemExit("Specify --reserve or --collect")
