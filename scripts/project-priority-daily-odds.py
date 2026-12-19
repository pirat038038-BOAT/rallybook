"""Project authorized stored observations to today's/tomorrow's four sports only.
Run after MoviOdds import. Never performs HTTP or changes fixtures/results.
Tennis uses its own fixture sidecar and the Daily reader's exact join.
"""
import argparse
import copy
import datetime as dt
import json
from pathlib import Path
import runpy
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
BRIDGE=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
VOLLEY=runpy.run_path(str(ROOT/'scripts/sync-volleyball-daily-odds.py'))
VOLLEY_FRESH=runpy.run_path(str(ROOT/'scripts/volleyball-column-audit.py'))['fresh_pair']
SPORTS=BRIDGE['SPORTS']
BKK=ZoneInfo('Asia/Bangkok')
PRICE_FIELDS={'prices','priceInfo','priceQuotes','priceCheck','doubleChanceQuote','asianHandicapQuote','goalsTotalQuote','goalsParityQuote'}
BOARD_REPORT='sports-daily/priority-odds-health.json'

def recorded(row,sport,now):
    quote=row.get('priceInfo') or {}
    if not isinstance(quote,dict):return False
    prices=row.get('prices') or []
    sides=quote.get('sides') or []
    t=BRIDGE['R']['instant'](quote.get('checkedAt'))
    if quote.get('identityVerified') is False or quote.get('market')!='match_winner' or not t or t>now or len(prices)!=2 or len(sides)!=2 or not all(isinstance(v,dict) for v in sides):return False
    if prices!=[v.get('price') for v in sides] or not all(BRIDGE['valid_price'](v) for v in prices):return False
    return sport!='football' or BRIDGE['valid_price'](quote.get('draw'))

def project(board,archive,sport,day,now):
    if board.get('sport')!=sport or board.get('date')!=day or not isinstance(board.get('matches'),list) or any(not isinstance(row,dict) or row.get('date')!=day for row in board['matches']):
        raise ValueError('Board scope does not match publication date')
    if archive is not None and (archive.get('sport')!=sport or archive.get('date')!=day or not isinstance(archive.get('records'),list)):
        raise ValueError('Archive scope does not match publication date')
    old=board['matches']; new=copy.deepcopy(board)
    volley={}
    if sport=='volleyball':
        # Use only the specialized volleyball verifier for both pre-match
        # and in-play evidence; the generic bridge is intentionally bypassed.
        eligible=lambda rows:[r for r in rows if r.get('status')=='scheduled' and
                               (kick:=BRIDGE['R']['instant'](r.get('start'))) and kick>now]
        before=eligible(old)
        if archive is not None:volley=VOLLEY['apply'](new,archive,now)
        bridge={'eligibleScheduled':len(before),'completeRecentBefore':sum(VOLLEY_FRESH(r,now) for r in before),
                'completeRecentAfter':sum(VOLLEY_FRESH(r,now) for r in eligible(new['matches']))}
    else:
        bridge=BRIDGE['bridge'](new,archive,sport,day,now)
    fixed=lambda r:{k:v for k,v in r.items() if k not in PRICE_FIELDS}
    if [fixed(r) for r in new['matches']]!=[fixed(r) for r in old]:
        raise ValueError('Price projection attempted to change non-price data')
    changed=sum(a!=b for a,b in zip(old,new['matches']))
    if changed:new['archiveOddsBridgedAt']=now.isoformat()
    counts={'storedRows':len(old),'archiveAvailable':archive is not None,'changedRows':changed,
            'storedCompleteBefore':sum(recorded(r,sport,now) for r in old),
            'storedCompleteAfter':sum(recorded(r,sport,now) for r in new['matches']),
            'eligibleScheduled':bridge['eligibleScheduled'],'recentScheduledBefore':bridge['completeRecentBefore'],
            'recentScheduledAfter':bridge['completeRecentAfter']}
    if sport=='football':
        counts['footballMarkets']={k:{'before':sum(bool(r.get(k)) for r in old),
                                     'after':sum(bool(r.get(k)) for r in new['matches'])}
                                  for k in ('doubleChanceQuote','asianHandicapQuote','goalsTotalQuote','goalsParityQuote')}
    if volley:counts['verifiedVolleyballPairs']=volley['activeWithArchivePair']
    return new,counts

def scope(now):
    today=now.astimezone(BKK).date()
    return [(today+dt.timedelta(days=i)).isoformat() for i in (0,1)]

def run(dist,now,dry_run=False):
    days=scope(now);report={'checkedAt':now.isoformat(),'scope':'committed_fixture_rows_only','dates':days,'sports':{}}
    for sport in SPORTS:
        report['sports'][sport]={}
        for day in days:
            p=dist/'sports-daily'/sport/(day+'.json.gz')
            a=dist/'odds-history'/sport/(day+'.json.gz')
            try:
                doc=BRIDGE['read'](p)
                if doc is None:
                    report['sports'][sport][day]={'state':'board_not_available'};continue
                board,stats=project(doc,BRIDGE['read'](a),sport,day,now)
                report['sports'][sport][day]={'state':'checked' if stats['storedRows'] else 'no_rows_to_measure',**stats}
                if stats['changedRows'] and not dry_run:BRIDGE['save'](p,board)
            except (OSError,EOFError,ValueError,TypeError,AttributeError,KeyError):
                # One broken shard cannot block today's other sports or replace the last board.
                report['sports'][sport][day]={'state':'invalid_data_retained'}
    if not dry_run:
        path=dist/BOARD_REPORT;tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')))
        tmp.replace(path)
    return report

def self_test():
    instant=dt.datetime.fromisoformat('2026-12-20T17:15:00+00:00')
    assert scope(instant)==['2026-12-21','2026-12-22']
    day=scope(instant)[0];stamp=instant.isoformat()
    for sport in SPORTS:
        board={'sport':sport,'date':day,'matches':[]}
        arc={'sport':sport,'date':day,'records':[]}
        new,stats=project(board,arc,sport,day,instant)
        assert stats['storedRows']==stats['changedRows']==0 and new==board
        try:project(board,{**arc,'date':'2026-12-20'},sport,day,instant)
        except ValueError:pass
        else:raise AssertionError('cross-day archive admitted')
    r=dict(id='nba-123',a='Alpha',b='Beta',aId='1',bId='2',competition='NBA',provider='ESPN',
           status='scheduled',date=day,start='2026-12-21T12:30:00+00:00',score=[None,None])
    legs=[dict(matchId=r['id'],a='Alpha',b='Beta',provider='MoviOdds',phase='source_display',stage='prematch',period='match',unit='winner',market='moneyline',line='',source='https://moviodds.com/odds?sport=basketball',selection=k,price=v,bookmaker='bet365',checkedAt=stamp,observationBasis='market_polled_at',sourceMatchId='555') for k,v in (('A',1.5),('B',2.6))]
    board={'sport':'basketball','date':day,'matches':[r]};archive={'sport':'basketball','date':day,'records':legs}
    after,stats=project(board,archive,'basketball',day,instant)
    assert stats['storedCompleteBefore']==0 and stats['storedCompleteAfter']==1 and after['matches'][0]['prices']==[1.5,2.6]
    assert after['matches'][0]['score']==r['score'] and 'prices' not in r
    _,wrong=project(board,{**archive,'records':[legs[0],{**legs[1],'b':'Other'}]},'basketball',day,instant)
    assert wrong['storedCompleteAfter']==0
    print('PASS four-sport date scope, exact ordered A/B archive bridge, zero-row and score retention')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--dry-run',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test()
    else:print(json.dumps(run(ROOT/'dist',dt.datetime.now(dt.timezone.utc),a.dry_run),ensure_ascii=False))
