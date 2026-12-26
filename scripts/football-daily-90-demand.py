"""Per-column 90% recovery demand for daily football; offline, no provider calls."""
import argparse
import datetime as dt
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
G = runpy.run_path(str(ROOT / 'football_v11/daily_gate.py'))
A = G['A']
P = runpy.run_path(str(ROOT / 'scripts/football-v100-column-priorities.py'))

# Display headers can contain several independent data fields. Never average
# their coverage into a passing column. AI has no validated audit yet.
DISPLAY = {
    'date_time': ('date', 'time'),
    'league_tournament': ('competition',),
    'category': ('gender', 'discipline'),
    'team_A': ('a',), 'team_B': ('b',),
    'status_result': ('status', 'winner'), 'score': ('score',),
    **{f'{key}{side}': (f'{key}{side}',)
       for side in ('A', 'B')
       for key in ('rank', 'previousRank', 'wins', 'draws', 'losses')},
    'price_A': ('priceA',), 'price_X': ('priceX',), 'price_B': ('priceB',),
    'double_chance': ('doubleChanceQuote',),
    'asian_handicap': ('asianHandicapQuote',),
    'over_under': ('goalsTotalQuote',),
    'ai_analysis': ('aiAnalysis',),
    'details_source': ('source',),
}

def route(column):
    if column.startswith(('price', 'doubleChance', 'asianHandicap', 'goalsTotal')):
        return 'verified_odds_archive_then_authorized_market_feed'
    if column.startswith(('previousRank', 'history', 'h2h', 'archiveForm')):
        return 'bound_historical_archive'
    if column.startswith(('rank', 'points', 'wins', 'draws', 'losses', 'played', 'goalsFor', 'goalsAgainst', 'goalDifference')):
        return 'native_league_season_table_then_verified_crosswalk'
    if column in ('score', 'winner', 'verifiedFirstHalf', 'verifiedSecondHalf', 'status'):
        return 'native_fixture_result_refresh'
    return 'native_fixture_or_competition_metadata'

def demand(audit):
    out = {}
    for k, c in audit['columns'].items():
        n, a = c['eligible'], c['available']
        goal = max(90, G['target'](k))
        required = (n * goal + 99) // 100
        out[k] = dict(c, targetPct=goal, minimumRequired=required,
                      missingToTarget=max(0, required-a),
                      state='not_applicable' if not n else 'met' if a >= required else 'below_target')
    return out

def report(rows, forms, day, now):
    audit = A['measure'](rows, forms, day, now)
    fields = demand(audit)
    gaps = P['report'](rows, forms, day, now)['gaps']
    queue = []
    for g in gaps:
        col = g['column']
        deficit = fields[col]['missingToTarget']
        if deficit:
            queue.append(dict(g, globalMissingToTarget=deficit,
                              candidateCells=min(deficit, g['missing']), route=route(col)))
    queue.sort(key=lambda g: (-g['candidateCells'], -g['globalMissingToTarget'],
                              g['column'], g['country'], g['competition'], g['gender']))
    display = {}
    for name, keys in DISPLAY.items():
        parts = {k: fields.get(k) for k in keys}
        measured = [v for v in parts.values() if v and v['eligible']]
        if name == 'ai_analysis':
            state = 'unmeasured'
        elif not measured:
            state = 'no_eligible_rows' if audit['evaluatedRows'] else 'no_data'
        elif any(v['state'] == 'below_target' for v in measured):
            state = 'below_target'
        else:
            state = 'measured_components_met'
        display[name] = dict(state=state, components=parts)
    return dict(date=day, checkedAt=now.isoformat(), inputRows=audit['inputRows'],
                evaluatedRows=audit['evaluatedRows'], excluded=audit['excluded'],
                minimumTargetPct=90, fields=fields, displayColumns=display,
                belowTargetColumns=sum(v['state']=='below_target' for v in fields.values()),
                recoveryQueue=queue, networkRequests=0, canonicalWrites=0,
                basis='Stored audit components, not browser rendering or joint cell completeness. '
                      'Queue candidates overlap across columns and are not guaranteed recoverable. '
                      'AI and missing eligibility are not passes. Fresh odds are separate from stored odds.')

def collect(now):
    days = []
    for offset in range(8):
        day = (now.astimezone(A['TZ']).date()+dt.timedelta(days=offset)).isoformat()
        base = ROOT/'dist'
        board_path = base/'sports-daily/football'/(day+'.json.gz')
        form_path = base/'sports-detail/football/form'/(day+'.json.gz')
        try:
            board = A['read'](board_path)
            if board.get('sport') != 'football' or board.get('date') != day:
                raise ValueError('board identity mismatch')
            forms = A['read'](form_path).get('matches', {}) if form_path.exists() else {}
            item = report(board['matches'], forms, day, now)
            item.update(formFilePresent=form_path.exists(), sourceAttemptedAt=board.get('attemptedAt'))
        except (OSError, ValueError, TypeError, KeyError, EOFError, AttributeError):
            item = dict(date=day, state='snapshot_unavailable_or_invalid')
        days.append(item)
    return dict(checkedAt=now.isoformat(), days=days, networkRequests=0, canonicalWrites=0)

def self_test():
    now = dt.datetime(2026,12,16,0,tzinfo=dt.timezone.utc)
    day = '2026-12-16'
    rows = [dict(id=str(i), date=day, status='scheduled', country='Test',
                 competition='Test League', gender='men', discipline='teams',
                 a='A', b='B', aId='a', bId='b',
                 start='2026-12-16T12:00:00+07:00', time='12:00',
                 standings=[{'rank':1},{'rank':2}] if i<8 else [])
            for i in range(10)]
    result = report(rows, {}, day, now)
    assert result['fields']['rankA']['coveragePct']==80
    assert result['fields']['rankA']['missingToTarget']==1
    assert result['fields']['date']['targetPct']==100
    assert result['displayColumns']['score']['state']=='no_eligible_rows'
    assert result['displayColumns']['ai_analysis']['state']=='unmeasured'
    assert any(q['column']=='rankA' and q['candidateCells']==1 for q in result['recoveryQueue'])
    assert report([],{},day,now)['displayColumns']['rankA']['state']=='no_data'
    assert demand({'columns':{'rankA':{'eligible':11,'available':9}}})['rankA']['minimumRequired']==10
    print('Football 90% demand self-test passed')

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--self-test',action='store_true')
    args=p.parse_args()
    if args.self_test:
        self_test()
    else:
        print(json.dumps(collect(dt.datetime.now(A['TZ'])),ensure_ascii=False,indent=2))
