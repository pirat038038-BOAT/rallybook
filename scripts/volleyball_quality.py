"""Explain fixture coverage gaps without counting historical quotes as current."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

TH = timezone(timedelta(hours=7))

def stamp(value):
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Timezone required')
    return dt

def diagnostics(fixtures, current, eligible_pairs, now):
    """Inputs: validated current quotes and phase-aware, fresh complete pairs."""
    if now.tzinfo is None:
        raise ValueError('Timezone-aware clock required')
    covered = {p['match_id'] for p in eligible_pairs}
    quotes = defaultdict(list)
    for q in current:
        if q['market'] == 'match_winner':
            quotes[q['match_id']].append(q)
    buckets = defaultdict(lambda: {'eligible': 0, 'covered': 0})
    issues = []
    seen = set()
    for m in fixtures:
        mid = m['id']
        if mid in seen or m.get('status') not in ('scheduled', 'live'):
            continue
        seen.add(mid)
        day = stamp(m['start_at']).astimezone(TH).date().isoformat()
        discipline = m.get('discipline', 'indoor')
        key = (day, discipline, str(m.get('source') or 'Unknown'),
               str(m.get('country') or 'Unknown'), str(m.get('league_id') or 'Unknown'))
        bucket = buckets[key]
        bucket['eligible'] += 1
        if mid in covered:
            bucket['covered'] += 1
            continue
        allowed = ('live',) if m['status'] == 'live' else ('prematch', 'unknown')
        available = quotes[mid]
        phased = [q for q in available if q['phase'] in allowed]
        fresh = [q for q in phased if 0 <= (now - stamp(q['observed_at'])).total_seconds() <= 3600]
        reason = ('no_quotes' if not available else 'wrong_phase' if not phased else
                  'stale_quotes' if not fresh else 'no_complete_pair')
        issues.append(dict(match_id=mid, date=day, discipline=discipline,
                           source=key[2], country=key[3], league_id=key[4],
                           league_name=m.get('league_name') or key[4],
                           team_a=m.get('home_name') or m.get('home_id'),
                           team_b=m.get('away_name') or m.get('away_id'),
                           reason=reason))
    breakdown = []
    for key, b in sorted(buckets.items()):
        n, k = b['eligible'], b['covered']
        breakdown.append(dict(zip(('date','discipline','source','country','league_id'), key),
                              **b, coverage_pct=100*k/n, target_met=5*k>=4*n))
    return {'breakdown': breakdown, 'issues': issues}
