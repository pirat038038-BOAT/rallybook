"""Read-only quota and hourly health monitoring from existing local archives.
Never calls a provider, never publishes raw probe responses or credentials.
UTC reservation budgets are not provider-reported remaining quota.
"""
import datetime as dt
import json
import os
import pathlib
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
UTC = dt.timezone.utc
TZ = ZoneInfo('Asia/Bangkok')
SPORTS = ('football', 'tennis', 'basketball', 'volleyball', 'badminton')
MARKETS = ('1x2', 'doubleChance', 'moneyline', 'handicap', 'totals', 'setHandicap', 'gameHandicap', 'correctScore', 'oddEven')

def load(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None

def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')) + '\n')
    tmp.replace(path)

def count_slots(ledger, stamp, mode):
    if not isinstance(ledger, dict) or not isinstance(ledger.get('slots'), dict):
        return None, None
    day, month = stamp.astimezone(UTC).strftime('%Y-%m-%d'), stamp.astimezone(UTC).strftime('%Y-%m')
    daily = monthly = 0
    for key, value in ledger['slots'].items():
        try:
            parsed = dt.datetime.strptime(key, '%Y-%m-%dT%H').replace(tzinfo=UTC)
        except (ValueError, TypeError):
            return None, None
        if parsed > stamp:
            continue
        if mode == 'movi':
            if not isinstance(value, list) or any(v not in SPORTS for v in value) or len(set(value)) != len(value):
                return None, None
            count = len(value)
        else:
            if type(value) is not int or not 0 <= value <= 3:
                return None, None
            count = value
        if key.startswith(day): daily += count
        if key.startswith(month): monthly += count
    return daily, monthly

def movi_monitor_ledger(data, stamp):
    # An isolated reservation may already be on remote main while the refresh
    # worktree intentionally retains its previous ledger until final rebase.
    local = load(data/'free-odds-quota.json')
    run = os.environ.get('GITHUB_RUN_ID')
    attempt = os.environ.get('GITHUB_RUN_ATTEMPT')
    if not run or not attempt:
        return local
    path = pathlib.Path(os.environ.get('RUNNER_TEMP','/tmp'))/'rallybook-free-odds-ticket-ledger.json'
    if not path.exists():
        return local
    snapshot = load(path)
    if snapshot is None:
        return None
    if snapshot.get('run') != run or snapshot.get('attempt') != attempt:
        return local
    ledger = snapshot.get('ledger')
    if count_slots(ledger,stamp,'movi')[0] is None:
        return None
    # Never report a snapshot that loses a previously recorded reservation.
    if count_slots(local,stamp,'movi')[0] is None or any(ledger['slots'].get(k)!=v for k,v in local['slots'].items()):
        return None
    return ledger

def movi_latest_failure(report, stamp):
    # Preserve historical efficiency observations but identify a newer failure
    # explicitly. Never expose exception messages, URLs or credentials.
    if not isinstance(report,dict):
        return None
    at=attempt_time({'attemptedAt':report.get('latestSkippedAt')},stamp)
    previous=attempt_time(report,stamp)
    if at is None or (previous is not None and at<=previous):
        return None
    reason=report.get('latestSkipReason')
    if reason not in ('collector_CalledProcessError','collector_TimeoutExpired'):
        return None
    stage=report.get('latestFailureStage')
    stage=stage if stage in ('reserve','collect') else None
    code=report.get('latestFailureExitCode')
    code=code if type(code) is int and -255<=code<=255 else None
    category=('stale_main_or_policy_changed' if stage=='reserve' and code==75 else
              'reservation_push_unconfirmed' if stage=='reserve' and code==76 else 'collector_failure')
    return {'provider':'MoviOdds','observedAt':at.isoformat(),'stage':stage,'exitCode':code,
            'category':category,'ageMinutes':round((stamp-at).total_seconds()/60,2)}

def quota_row(name, ledger, stamp, mode, day_cap, month_cap=None):
    daily, monthly = count_slots(ledger, stamp, mode)
    return {'name':name, 'reservedUtcDay':daily, 'reservedUtcMonth':monthly,
            'internalDailyCap':day_cap, 'internalMonthlyCap':month_cap,
            'remainingInternalDay':max(0, day_cap-daily) if daily is not None else None,
            'remainingInternalMonth':max(0, month_cap-monthly) if month_cap is not None and monthly is not None else None,
            'status':'ledger_available' if daily is not None else 'ledger_unavailable'}

def safe_count(value):
    return value if type(value) is int and value >= 0 else None

def attempt_time(value, stamp):
    if not isinstance(value, dict):
        return None
    try:
        at = dt.datetime.fromisoformat(value['attemptedAt'].replace('Z', '+00:00'))
        return at if at.tzinfo is not None and at <= stamp else None
    except (KeyError, ValueError, TypeError, AttributeError):
        return None

def efficiency_reports(movi, football, stamp):
    """Latest observed collector report, not a lifetime sum or unique matches.
    Only whitelisted aggregate counters from approved imports are public.
    A private API-Football probe never contributes usage or result counts.
    """
    out = []
    at = attempt_time(movi, stamp)
    if at and movi.get('status') == 'attempted' and movi.get('enabled') is True:
        for sport in SPORTS:
            r = (movi.get('sports') or {}).get(sport)
            if not isinstance(r, dict):
                continue
            ok = r.get('status') == 'ok'
            row = {'provider':'MoviOdds','sport':sport,'observedAt':at.isoformat(),
                   'status':'ok' if ok else 'failed','requests':1,
                   'sourceMatches':safe_count(r.get('sourceMatches')) if ok else None,
                   'matched':safe_count(r.get('matched')) if ok else None,
                   'newRecords':safe_count(r.get('newRecords')) if ok else None,
                   'unmatched':safe_count(r.get('unmatched')) if ok else None,
                   'supplementalMatches':safe_count(r.get('supplementalMatches')) if ok else None,
                   'httpStatus':safe_count(r.get('httpStatus')) if not ok else None,
                   'basis':'board_match_occurrences'}
            if not ok:
                stage = r.get('stage')
                row['failureStage'] = stage if stage in ('download','decode','json','schema_or_import','request') else None
            out.append(row)
    at = attempt_time(football, stamp)
    if at and football.get('mode') == 'approved_supplement':
        ok = football.get('status') == 'ok'
        c = football.get('counts') if isinstance(football.get('counts'), dict) else {}
        # The collector may have imported some pages before stopping; those
        # partial counts are not available in the existing report.
        status = football.get('status')
        out.append({'provider':'API-Football','sport':'football','observedAt':at.isoformat(),
                    'status':status if status in ('ok','stopped','failed') else 'unknown',
                    'requests':safe_count(football.get('requests')),
                    'sourceMatches':safe_count(c.get('sourceFixtures')) if ok else None,
                    'matched':safe_count(c.get('matched')) if ok else None,
                    'newRecords':safe_count(c.get('newRecords',0)) if ok else None,
                    'unmatched':safe_count(c.get('unmatched',0)) if ok else None,
                    'supplementalMatches':None,'httpStatus':None,'basis':'page_match_occurrences'})
    for r in out:
        n, matched, new = r['requests'], r['matched'], r['newRecords']
        r['matchedPerRequest'] = round(matched/n, 2) if n and matched is not None else None
        r['newRecordsPerRequest'] = round(new/n, 2) if n and new is not None else None
    return out

def inplay_snapshot(raw):
    if not isinstance(raw,dict): return None
    n=safe_count(raw.get('freshLiveFixtureMatches'))
    available=raw.get('archivePresent') is True
    covered=safe_count(raw.get('freshLiveFixturesWithInplayOdds')) if available else None
    if n is None or covered is not None and covered>n: covered=None
    return {'archivePresent':available,'freshLiveFixtureMatches':n,'freshLiveFixturesWithInplayOdds':covered}

def recovery_snapshot(report,stamp):
    # Only the same-hour, explicitly measured aggregate is published. No source URLs or errors.
    if not isinstance(report,dict): return None
    at=attempt_time({'attemptedAt':report.get('recoveryMeasuredAt')},stamp)
    if at is None or (stamp-at).total_seconds()>3600 or at.astimezone(TZ).date()!=stamp.astimezone(TZ).date(): return None
    raw=report.get('activeWinnerRecovery')
    if not isinstance(raw,dict): return None
    fields=('comparableMatches','missingBefore','staleBefore','missingAfter','staleAfter','missingToFresh','staleToFresh','freshToGap')
    sports={}
    for sport in SPORTS:
        v=raw.get(sport)
        if not isinstance(v,dict): continue
        r={k:safe_count(v.get(k)) for k in fields}
        if any(x is None for x in r.values()): continue
        n=r['comparableMatches']
        if r['missingBefore']+r['staleBefore']>n or r['missingAfter']+r['staleAfter']>n or r['missingToFresh']>r['missingBefore'] or r['staleToFresh']>r['staleBefore'] or r['freshToGap']>n-r['missingBefore']-r['staleBefore'] or r['missingToFresh']+r['staleToFresh']>n-r['missingAfter']-r['staleAfter']: continue
        sports[sport]=r
    return {'observedAt':at.isoformat(),'sports':sports} if sports else None

def primary_status_snapshot(raw, market, total, complete):
    # Retain historical partitions only when they reconcile to the strict headline.
    if not isinstance(raw,dict) or raw.get('market')!=market or total is None or complete is None: return None
    states=('scheduled','live','completed','retired','walkover','cancelled','postponed','unconfirmed','unknown','conflicting')
    groups=raw.get('byStatus')
    if not isinstance(groups,dict) or any(k not in states for k in groups): return None
    def counts(row):
        if not isinstance(row,dict): return None
        n=safe_count(row.get('matches')); c=safe_count(row.get('completeFreshMatches'))
        if n is None or c is None or c>n: return None
        return {'matches':n,'completeFreshMatches':c,'coveragePct':round(100*c/n,2) if n else None}
    all_rows=counts(raw.get('allFixtures')); active=counts(raw.get('activeFixtures'))
    rows={k:counts(v) for k,v in groups.items()}
    if all_rows is None or active is None or any(v is None for v in rows.values()): return None
    if all_rows['matches']!=total or all_rows['completeFreshMatches']!=complete: return None
    for key in ('matches','completeFreshMatches'):
        if sum(v[key] for v in rows.values())!=all_rows[key]: return None
        if sum(rows.get(k,{}).get(key,0) for k in ('scheduled','live'))!=active[key]: return None
    return {'market':market,'allFixtures':all_rows,'activeFixtures':active,'byStatus':rows}

def collector_freshness(rows,stamp):
    # An old attempt remains historical evidence, not a fresh provider result.
    result=[]
    for row in rows:
        at=attempt_time({'attemptedAt':row.get('observedAt')},stamp)
        if at is None: continue
        age=(stamp-at).total_seconds()/60
        result.append({**row,'ageMinutes':round(age,2),'attemptFreshness':'recent' if age<=60 else 'stale'})
    return result

def snapshot(health, quotas, stamp):
    # An audit is a dated observation; do not create a point for a stale file.
    if not isinstance(health, dict) or health.get('date') != stamp.astimezone(TZ).date().isoformat():
        return None
    try:
        observed = dt.datetime.fromisoformat(health['generatedAt'].replace('Z', '+00:00'))
        if observed.tzinfo is None or not 0 <= (stamp-observed).total_seconds() <= 1800:
            return None
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
    sports = {}
    for sport in SPORTS:
        raw = (health.get('sports') or {}).get(sport, {})
        total = safe_count(raw.get('matches'))
        markets = {}
        for market in MARKETS:
            m = (raw.get('markets') or {}).get(market, {})
            fresh = safe_count(m.get('matchesWithFreshPrices'))
            recorded = safe_count(m.get('matchesWithRecordedPrices'))
            named = safe_count(m.get('matchesWithFreshNamedBookmaker'))
            # Old health schema reports 0 if input files are absent. Check the
            # files in build() and mark those sports unknown before snapshot().
            if total is None or any(v is not None and v > total for v in (fresh, recorded, named)):
                fresh = recorded = named = None
            complete = safe_count(m.get('matchesWithCompleteFreshPrices'))
            # Complete prices are a subset of fresh named-bookmaker prices.
            # Missing, legacy or inconsistent evidence must not become zero.
            if market == 'correctScore' or total is None or fresh is None or named is None or complete is None or complete > min(total,fresh,named):
                complete = None
            pct = round(100*complete/total,2) if complete is not None and total else None
            markets[market] = {'recorded':recorded,'fresh':fresh,'namedFresh':named,
                               'completeFresh':complete,'completeFreshCoveragePct':pct,
                               'completeFreshCoverageStatus':'not_measured' if pct is None else 'meets_target' if pct >= 80 else 'below_target'}
        sports[sport] = {'matches':total,'markets':markets}
        primary='1x2' if sport=='football' else 'moneyline'
        status=primary_status_snapshot(raw.get('primaryCoverageAudit'),primary,total,markets[primary]['completeFresh'])
        if status is not None:
            sports[sport]['primaryCoverageAudit']=status
            # Only emit the new project goal for a verified new-schema point.
            # Recompute from validated partitions, do not trust provided percentages.
            raw_goal=raw.get('primaryCoverageGoal')
            target=90 if sport=='tennis' else 80
            if isinstance(raw_goal,dict) and raw_goal.get('targetPct')==target and raw_goal.get('market')==primary and raw_goal.get('fixturePresent') is True and raw_goal.get('archivePresent') is True:
                def goal(r):
                    n=r['matches']; c=r['completeFreshMatches']
                    required=(n*target+99)//100 if n else None
                    return {**r,'requiredFreshMatches':required,'shortfallMatches':max(0,required-c) if required is not None else None,
                            'status':'not_measured' if required is None else 'meets_target' if c>=required else 'below_target'}
                sports[sport]['primaryCoverageGoal']={'targetPct':target,'market':primary,'allFixtures':goal(status['allFixtures']),
                    'activeFixtures':goal(status['activeFixtures']),'byStatus':{k:goal(v) for k,v in status['byStatus'].items()}}
        ip=inplay_snapshot(raw.get('inplay'))
        if ip is not None: sports[sport]['inplay']=ip
    return {'observedAt':observed.isoformat(),'recordedAt':stamp.isoformat(),'sports':sports,'quotas':quotas}

def retain(existing, point, stamp):
    cutoff = stamp - dt.timedelta(days=31)
    points = {}
    for p in [*(existing.get('points', []) if isinstance(existing, dict) and isinstance(existing.get('points'), list) else []), point]:
        if not isinstance(p, dict): continue
        try:
            at = dt.datetime.fromisoformat(p['observedAt'])
            if at.tzinfo is None or not cutoff <= at <= stamp: continue
        except (KeyError, TypeError, ValueError): continue
        key = at.astimezone(UTC).strftime('%Y-%m-%dT%H')
        if key not in points or at > dt.datetime.fromisoformat(points[key]['observedAt']):
            points[key] = p
    return [points[k] for k in sorted(points)][-744:]

def build(root=ROOT, stamp=None):
    stamp = stamp or dt.datetime.now(UTC)
    d = root/'dist'; data = root/'data'; out = d/'odds-history'/'monitoring.json'
    quotas = [quota_row('MoviOdds',movi_monitor_ledger(data,stamp),stamp,'movi',120,4000),
              quota_row('API-Football',load(data/'api-football-quota.json'),stamp,'football',90)]
    health = load(d/'odds-history'/'update-health.json')
    date = stamp.astimezone(TZ).date().isoformat()
    if health and isinstance(health.get('sports'),dict):
        for sport in SPORTS:
            fixture = d/('daily/dates' if sport=='tennis' else 'sports-daily/'+sport)/(date+'.json.gz')
            archive = d/'odds-history'/sport/(date+'.json.gz')
            if not fixture.is_file() or not archive.is_file():
                health['sports'][sport] = {}
    point = snapshot(health, quotas, stamp)
    if point is not None:
        recovery=recovery_snapshot(load(d/'sports-daily'/'fallback-odds-health.json'),stamp)
        if recovery is not None: point['fallbackRecovery']=recovery
    existing = load(out) or {}
    points = retain(existing,point,stamp)
    movi=load(data/'free-odds-last-attempt.json')
    result = {'schema':1,'generatedAt':stamp.isoformat(),'dateUtc':stamp.astimezone(UTC).date().isoformat(),
              'retentionDays':31,'quotas':quotas,'points':points,
              'efficiency':collector_freshness(efficiency_reports(movi,load(data/'api-football-last-attempt.json'),stamp),stamp),
              'note':'Reserved slots only, not actual provider usage or remaining quota. Hourly observations only; missing points are not backfilled. Fresh counts use existing 60-minute audit, denominator includes all fixtures, not only live matches. Complete fresh counts require comparable complete selections; missing legacy evidence is unknown and never backfilled.'}
    failure=movi_latest_failure(movi,stamp)
    if failure is not None:result['latestCollectorFailure']=failure
    save(out,result)
    # The basketball report is private runtime health; never copy the raw
    # supplemental collector report or recovered field receipts into dist.
    if os.environ.get('API_BASKETBALL_FREE_AND_PUBLICATION_APPROVED')=='yes':
        import runpy
        try:
            runpy.run_path(str(ROOT/'scripts/report-basketball-recovery-health.py'))['build'](root,stamp)
        except (OSError,ValueError,KeyError,TypeError):
            print('::warning title=Basketball recovery health::monitor_failed',flush=True)
    print('Odds monitoring: '+str(len(points))+' retained hourly observations; zero provider calls',flush=True)
    return result

if __name__ == '__main__':
    build()
