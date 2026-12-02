"""Replay retained source fixtures with the current matching rules; no API calls or writes."""
import datetime as dt,pathlib,runpy,json
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'));I=B['I'];M=B['M'];P=B['P']
def replay(day):
    d=ROOT/'dist'
    src,ss=P['read_input'](M['read'],d/'basketball-api'/(day+'.json.gz'),day,'matches')
    can,cs=P['read_input'](M['read'],d/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
    if ss!='ok' or cs!='ok' or src.get('provider')!='API-Basketball' or src.get('sourceOnly') is not True:return {'date':day,'sourceStatus':ss,'canonicalStatus':cs}
    source=[]
    for r in src['matches']:
        source.append({'id':r['sourceMatchId'],'home':r['a'],'away':r['b'],'homeId':r.get('aId'),'awayId':r.get('bId'),'league':r['competition'],'leagueId':r['leagueId'],'season':r.get('season'),'country':r.get('country'),'kickoff_utc':r['start'],'status':r.get('sourceStatus'),'reportedTotal':r.get('score') if r.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']})
    _,links,reasons=I['resolve_games'](source,can['matches'],'basketball')
    prior={r['sourceMatchId']:r['canonicalId'] for r in src['matches'] if r.get('canonicalId')}
    new={sid:r['id'] for sid,r in links.items()}
    return {'date':day,'sourceRows':len(source),'canonicalRows':len(can['matches']),'previousSnapshotMatched':len(prior),'replayedMatched':len(new),'added':len(new.keys()-prior.keys()),'lost':len(prior.keys()-new.keys()),'changed':sum(new[sid]!=prior[sid] for sid in prior.keys()&new.keys()),'modes':dict(Counter(r['_movioddsMappingMode'] for r in links.values())),'newSourceIds':sorted(new.keys()-prior.keys())}
if __name__=='__main__':
    for path in sorted((ROOT/'dist'/'basketball-api').glob('????-??-??.json.gz'))[-3:]:
        print('BASKETBALL_REPLAY '+json.dumps(replay(path.name[:10]),ensure_ascii=True))
