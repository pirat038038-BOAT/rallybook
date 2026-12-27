"""Offline checks on archived identities, result preservation and source backoff."""
from pathlib import Path
import runpy
import time
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
cue=runpy.run_path(str(ROOT/'scripts/extra-cue.py'))


def main():
    for sport in ('chess','snooker','futsal'):
        doc=cue['read'](ROOT/'dist/center-feeds'/('EX-'+sport+'.json.gz'))
        rows={m['id']:m for m in doc['matches']}
        assert doc['sport']==sport and len(rows)==len(doc['matches'])>0
        for m in rows.values():
            assert m['a']!=m['b'] and m['source'].startswith('https://')
            assert m.get('winner') in ('a','b','draw',None)
            if m.get('start'):
                assert cue['day'](cue['instant'](m['start']))==m['date']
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
