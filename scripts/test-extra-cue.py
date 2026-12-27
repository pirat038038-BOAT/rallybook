"""Offline checks on archived identities, result preservation and source backoff."""
from pathlib import Path
import runpy
import time
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
cue=runpy.run_path(str(ROOT/'scripts/extra-cue.py'))


def test_chess_prices():
    observed=cue['instant']('2026-12-27T05:00:00Z')
    start=cue['instant']('2026-12-27T11:00:00Z')
    row=dict(status='scheduled',a='Alpha Beta',b='Gamma Delta',round='Round 6',
             start=cue['iso'](start),competition=cue['FIDE_RAPID']+'Open')
    def group(g,types,values):
        return [dict(groupId=g,events=[[dict(type=t,cf=v,cfView=str(v),eventParams={'params':['(0)']})]
                                      for t,v in zip(types,values)])]
    board=dict(firstOpponentName='Beta Alpha',secondOpponentName=row['b'],
               champName='FIDE World Rapid Chess Championship. 2026. Round 6',
               startUnixTimestamp=int(start.timestamp()),
               marketGroups={'1':group(1,[1,2,3],[2,3,4]),'8':group(8,[4,5,6],[1.2,1.3,1.5]),
                             '2':group(2,[7,8],[2.1,1.6])})
    prices=cue['board_prices'](board,row,observed,'/en/line/chess')
    assert [p['market'] for p in prices]==['1x2','dc','ah']
    assert all(p['phase']=='pre' and p['at'] is None for p in prices)
    assert prices[-1]['line']==0 and cue['price_changes'](row,prices)==3
    assert cue['price_changes'](row,prices)==0
    updated={**prices[0],'prices':[2.2,3.1,4],'checkedAt':'2026-12-27T06:00:00Z'}
    assert cue['price_changes'](row,[updated])==1 and row['quotes'][0]==prices[0]
    assert not cue['board_prices'](board,row,start,'')
    assert not cue['board_prices'](board,{**row,'round':'Round 7'},observed,'')
    assert not cue['board_prices'](board,{**row,'a':'another'},observed,'')
    reversed_order={**row,'a':row['b'],'b':row['a']}
    flipped=cue['board_prices'](board,reversed_order,observed,'')
    assert [p['prices'] for p in flipped]==[p['prices'][::-1] for p in prices]
    print('PASS chess board identity, sides, cutoffs, and historical price preservation')


def main():
    test_chess_prices()
    for sport in ('chess','snooker','futsal'):
        doc=cue['read'](ROOT/'dist/center-feeds'/('EX-'+sport+'.json.gz'))
        rows={m['id']:m for m in doc['matches']}
        assert doc['sport']==sport and len(rows)==len(doc['matches'])>0
        for m in rows.values():
            assert m['a']!=m['b'] and m['source'].startswith('https://')
            assert m.get('winner') in ('a','b','draw',None)
            if m.get('start'):
                assert cue['day'](cue['instant'](m['start']))==m['date']
            if m.get('predictionMarkets'):
                assert [p['selection'] for p in m['predictionMarkets']]==['a','draw','b']
                for contract in m['predictionMarkets']:
                    assert contract['provider']=='Polymarket' and contract['observations']
                    assert all(0<o['price']<1 and cue['instant'](o['at'])<cue['instant'](contract['checkedAt'])
                               for o in contract['observations'])
                    assert all(q['provider']!='Polymarket' for q in m.get('quotes',[]))
            if m['provider']=='TWIC':
                assert m['start'] is None and m['aId'].startswith('fide-') and m['bId'].startswith('fide-')
                assert 'pgn' not in m and 'moves' not in m
            if m['provider']=='UEFA' and m.get('lineups'):
                assert list(map(len,m['lineups']))==[5,5] and len(m['substitutes'])==2
                assert m['lineupsSource'].endswith(m['id'].split('-')[-1]+'/lineups')
            if m['status']=='completed':
                assert m['score'] and m['winner']
            else:
                assert not m.get('winner')
        if sport=='chess':
            for t in doc.get('tables',[]):
                if t['provider']!='FIDE':
                    continue
                event=[r for r in rows.values() if r['competition']==t['competition']]
                keys={cue['match_key'](r) for r in event}
                assert len(keys)==len(event)
                participants={m[side+'Id']:m[side] for m in event for side in ('a','b')}
                for group in t['groups']:
                    for place,m in enumerate(group['rows'],1):
                        assert participants[m['id']]==m['team']
                        assert m['played']==m['w']+m['l']+m['draws']
                        assert m['points']==m['w']+m['draws']/2 and m['seed']==place
                game=next(m for m in event if m['provider']=='FIDE')
                by_id={game['id']:game}
                cue['merge'](by_id,{**game,'id':'relay','provider':'Lichess','a':'alternate spelling'},
                             {cue['match_key'](game):{game['id']}})
                assert list(by_id)==[game['id']]
        for old in cue['prior_rows'](sport):
            final=rows[old['id']]
            assert (old['a'],old['b'])==(final['a'],final['b'])
            if old['status']=='completed':
                assert old['score']==final['score'] and old['winner']==final['winner']
        final=next(m for m in rows.values() if m['status']=='completed')
        for change in ({'a':'Other'}, {'provider':'Other'}, {'status':'scheduled','score':None,'winner':None}):
            cue['merge'](rows,{**final,**change},{})
            assert rows[final['id']]==final
        for quotes in ([],[{'test':True}]):
            copy={final['id']:{**final,'quotes':quotes}}
            cue['merge'](copy,dict(final),{})
            assert copy[final['id']]['quotes']==quotes
        print('PASS',sport,'validated',len(rows),'identities and results')
    reader=cue['Reader']('chess',{}, {},time.monotonic()+10)
    def limited(*args,**kwargs):
        raise HTTPError('https://lichess.org',429,'limited',{'Retry-After':'7200'},None)
    cue['Reader'].get.__globals__['urlopen']=limited
    reader.get('https://lichess.org/api/broadcast')
    reader.get('https://lichess.org/api/broadcast')
    assert reader.attempts==1 and reader.retry>time.time()+7190
    assert not cue['Reader']('chess',{'retryAfter':reader.retry},{},time.monotonic()+60).allowed()
    print('PASS simulated 429 persisted to next reader')


if __name__=='__main__':
    main()
