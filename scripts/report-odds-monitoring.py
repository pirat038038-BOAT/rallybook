"""Read-only quota and hourly health monitoring from existing local archives.
Never calls a provider, never publishes raw probe responses or credentials.
UTC reservation budgets are not provider-reported remaining quota.
"""
import datetime as dt
import json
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

def quota_row(name, ledger, stamp, mode, day_cap, month_cap=None):
    daily, monthly = count_slots(ledger, stamp, mode)
    return {'name':name, 'reservedUtcDay':daily, 'reservedUtcMonth':monthly,
            'internalDailyCap':day_cap, 'internalMonthlyCap':month_cap,
            'remainingInternalDay':max(0, day_cap-daily) if daily is not None else None,
            'remainingInternalMonth':max(0, month_cap-monthly) if month_cap is not None and monthly is not None else None,
            'status':'ledger_available' if daily is not None else 'ledger_unavailable'}

def safe_count(value):
    return value if type(value) is int and value >= 0 else None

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
            markets[market] = {'recorded':recorded,'fresh':fresh,'namedFresh':named}
        sports[sport] = {'matches':total,'markets':markets}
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
    quotas = [quota_row('MoviOdds',load(data/'free-odds-quota.json'),stamp,'movi',120,4000),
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
    existing = load(out) or {}
    points = retain(existing,point,stamp)
    result = {'schema':1,'generatedAt':stamp.isoformat(),'dateUtc':stamp.astimezone(UTC).date().isoformat(),
              'retentionDays':31,'quotas':quotas,'points':points,
              'note':'Reserved slots only, not actual provider usage or remaining quota. Hourly observations only; missing points are not backfilled. Fresh counts use existing 60-minute audit, denominator includes all fixtures, not only live matches.'}
    save(out,result)
    print('Odds monitoring: '+str(len(points))+' retained hourly observations; zero provider calls',flush=True)
    return result

if __name__ == '__main__':
    build()
