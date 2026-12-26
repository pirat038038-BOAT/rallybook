"""Project stored odds through Bangkok tomorrow, or through day +7 for football and basketball.
Run after MoviOdds import. Never performs HTTP or changes fixtures/results.
Tennis uses its own fixture sidecar and the Daily reader's exact join.
"""
import argparse
import copy
import datetime as dt
import json
from pathlib import Path
import runpy
import zlib
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
MOVI=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
BASKET=MOVI['BASKET_MARKETS']
SPORT_CONTEXT=runpy.run_path(str(ROOT/'scripts/sports-context.py'))
BRIDGE=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
VOLLEY=runpy.run_path(str(ROOT/'scripts/sync-volleyball-daily-odds.py'))
VOLLEY_FRESH=runpy.run_path(str(ROOT/'scripts/volleyball-column-audit.py'))['fresh_pair']
SPORTS=BRIDGE['SPORTS']
BKK=ZoneInfo('Asia/Bangkok')
PRICE_FIELDS={'prices','priceInfo','priceQuotes','priceCheck','doubleChanceQuote','asianHandicapQuote','goalsTotalQuote','goalsParityQuote'}
BOARD_REPORT='sports-daily/priority-odds-health.json'

def scope(now,sport=None):
    today=now.astimezone(BKK).date()
    return [(today+dt.timedelta(days=i)).isoformat() for i in range(8 if sport in ('football','basketball') else 2)]

def recorded(row,sport,now):
    quote=row.get('priceInfo') or {}
    if not isinstance(quote,dict):return False
    prices=row.get('prices') or []
    sides=quote.get('sides') or []
    t=BRIDGE['R']['instant'](quote.get('checkedAt'))
    if quote.get('identityVerified') is False or quote.get('market')!='match_winner' or not t or t>now or len(prices)!=2 or len(sides)!=2 or not all(isinstance(v,dict) for v in sides):return False
    if prices!=[v.get('price') for v in sides] or not all(BRIDGE['valid_price'](v) for v in prices):return False
    return sport!='football' or BRIDGE['valid_price'](quote.get('draw'))

def project(board,archive,sport,day,now,catalog=None):
    if board.get('sport')!=sport or board.get('date')!=day or not isinstance(board.get('matches'),list) or any(not isinstance(row,dict) or row.get('date')!=day for row in board['matches']):
        raise ValueError('Board scope does not match publication date')
    if archive is not None and (archive.get('sport')!=sport or archive.get('date')!=day or not isinstance(archive.get('records'),list)):
        raise ValueError('Archive scope does not match publication date')
    old=board['matches']; new=copy.deepcopy(board)
    volley={}
    replayed=live=0
    if sport=='basketball' and archive:
        original=len(archive['records'])
        archive=BASKET['replay'](old,archive,catalog,now,MOVI)
        replayed=len(archive['records'])-original
        live=BASKET['live_pairs'](new['matches'],archive,now,SPORT_CONTEXT)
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
    if sport=='football' and day>scope(now)[-1]:
        # The shared bridge also projects legacy lines without fixture proof.
        # Beyond tomorrow accept only its verified selections, leaving prior
        # cells intact if the archive is incomplete or unavailable.
        for before,after in zip(old,new['matches']):
            for field,_ in BRIDGE['FOOTBALL_MARKETS'].values():
                candidate=after.get(field)
                if candidate==before.get(field) or (candidate and candidate.get('identityVerified') is True):continue
                if field in before:after[field]=before[field]
                else:after.pop(field,None)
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
    if sport=='basketball':
        counts.update(relinkedMarketLegs=replayed,livePairsUpdated=live)
    if volley:counts['verifiedVolleyballPairs']=volley['activeWithArchivePair']
    return new,counts

def run(dist,now,dry_run=False):
    # Keep dates as the common window for existing four-sport readers.
    report={'checkedAt':now.isoformat(),'scope':'committed_fixture_rows_only',
            'dates':scope(now),'footballDates':scope(now,'football'),
            'basketballDates':scope(now,'basketball'),'sports':{}}
    try:
        catalog=MOVI['read'](dist.parent/'data/moviodds-mapping/basketball.json',{})
    except (OSError,TypeError,ValueError):
        catalog={}
    for sport in SPORTS:
        report['sports'][sport]={}
        for day in scope(now,sport):
            p=dist/'sports-daily'/sport/(day+'.json.gz')
            a=dist/'odds-history'/sport/(day+'.json.gz')
            try:
                doc=BRIDGE['read'](p)
                if doc is None:
                    report['sports'][sport][day]={'state':'board_not_available'};continue
                board,stats=project(doc,BRIDGE['read'](a),sport,day,now,catalog)
                report['sports'][sport][day]={'state':'checked' if stats['storedRows'] else 'no_rows_to_measure',**stats}
                if stats['changedRows'] and not dry_run:BRIDGE['save'](p,board)
            except (OSError,EOFError,zlib.error,ValueError,TypeError,AttributeError,KeyError):
                # One broken shard cannot block today's other sports or replace the last board.
                report['sports'][sport][day]={'state':'invalid_data_retained'}
    if not dry_run:
        path=dist/BOARD_REPORT;tmp=path.with_suffix('.tmp')
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')))
        tmp.replace(path)
    return report

def test_football_window():
    from tempfile import TemporaryDirectory
    now=dt.datetime.fromisoformat('2026-12-25T17:00:00+00:00')
    days=scope(now,'football')
    assert len(days)==8 and days[0]=='2026-12-26' and days[-1]=='2027-01-02'
    stamp=(now-dt.timedelta(hours=2)).isoformat()
    last=days[-1]
    row=dict(id='espn-football-101',provider='ESPN',a='Alpha',aId='1',b='Beta',bId='2',
             date=last,start=last+'T18:00:00+07:00',status='scheduled',score=[None,None])
    base=dict(matchId=row['id'],a=row['a'],b=row['b'],provider='MoviOdds',bookmaker='bet365',
              source='https://moviodds.com/odds?sport=soccer',sourceMatchId='101',checkedAt=stamp,
              observationBasis='market_polled_at',phase='source_display',stage='prematch',period='match')
    legs=[dict(base,market='1x2',identityVerified=True,unit='winner',selection=k,price=v)
          for k,v in (('A',1.8),('X',3.1),('B',2.9))]
    binding={k:row[k] for k in ('id','provider','aId','bId','start')}
    legs.extend(dict(base,market='doubleChance',unit='winner',selection=k,price=v,
                     identityVerified=True,dailyBinding=binding,sourceReversed=False,
                     sourceIdentityBasis='unique_exact_league_team_kickoff',sourceMarketName='double chance',
                     sourceMarketGroupId='11',sourceSelectionId=str(i))
                for i,(k,v) in enumerate((('1X',1.2),('12',1.4),('X2',1.6)),1))
    # Legacy pairs with no verified fixture binding must not populate future lines.
    legs.extend(dict(base,market='totals',unit='goals',line=2.5,selection=k,price=v)
                for k,v in (('Over',1.8),('Under',1.9)))
    with TemporaryDirectory() as folder:
        dist=Path(folder)
        boards=dist/'sports-daily'/'football';boards.mkdir(parents=True)
        archives=dist/'odds-history'/'football';archives.mkdir(parents=True)
        for day in (days[2],days[3],last):
            fixture=dict(row,date=day,start=day+'T18:00:00+07:00')
            BRIDGE['save'](boards/(day+'.json.gz'),dict(sport='football',date=day,matches=[fixture]))
        (archives/(days[3]+'.json.gz')).write_bytes(b'broken gzip')
        BRIDGE['save'](archives/(last+'.json.gz'),dict(sport='football',date=last,records=legs))
        before={p:p.read_bytes() for p in dist.rglob('*.gz')}
        preview=run(dist,now,dry_run=True)
        assert not (dist/BOARD_REPORT).exists() and all(p.read_bytes()==data for p,data in before.items())
        report=run(dist,now)
        assert report==preview==json.loads((dist/BOARD_REPORT).read_text())
        assert report['dates']==days[:2] and report['footballDates']==days
        for sport in SPORTS:
            assert list(report['sports'][sport])==(days if sport in ('football','basketball') else days[:2])
        football=report['sports']['football']
        assert football[days[0]]['state']=='board_not_available'
        assert not football[days[2]]['archiveAvailable'] and football[days[3]]['state']=='invalid_data_retained'
        assert football[last]['changedRows']==1 and football[last]['recentScheduledAfter']==0
        target=boards/(last+'.json.gz')
        assert all(p.read_bytes()==data for p,data in before.items() if p!=target)
        stored=BRIDGE['read'](target)['matches'][0]
        assert stored['priceInfo']['retainedPrematch'] and stored['priceInfo']['checkedAt']==stamp
        assert stored['prices']==[1.8,2.9] and stored['priceInfo']['draw']==3.1
        assert stored['doubleChanceQuote']['dailyBinding']==binding and stored['doubleChanceQuote']['retainedPrematch']
        assert 'goalsTotalQuote' not in stored and stored['score']==row['score']
        assert run(dist,now)['sports']['football'][last]['changedRows']==0

def self_test():
    test_football_window()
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
    print('PASS football and basketball today through +7, other sports through tomorrow, archive scope and score retention')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--dry-run',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test()
    else:print(json.dumps(run(ROOT/'dist',dt.datetime.now(dt.timezone.utc),a.dry_run),ensure_ascii=False))
