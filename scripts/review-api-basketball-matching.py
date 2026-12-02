"""Review actual retained authorized basketball boards offline, no network.

Candidate pairs are review hints only. Never write a fixture, alias or price.
Output is bounded and goes to the private repository workflow log.
"""
import argparse,datetime as dt,json,pathlib,runpy
from collections import Counter
from difflib import SequenceMatcher
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
M=B['M'];P=B['P'];D=ROOT/'dist'
def candidate_report(source,canonical,day):
    rows=[r for r in canonical if r.get('date')==day and not r.get('sourceConflicts')]
    out=[];counts=Counter()
    for f in source:
        if f.get('canonicalId'):continue
        t=M['instant'](f.get('start'));country=M['country_key'](f.get('country'))
        h,a=[M['textkey'](f.get(k)) for k in ('a','b')]
        if not t or not h or not a or h==a:continue
        candidates=[]
        for r in rows:
            u=M['instant'](r.get('start'))
            if not u or abs((u-t).total_seconds())>=60:continue
            x,y=[M['textkey'](r.get(k)) for k in ('a','b')]
            if not x or not y or x==y:continue
            same_country=bool(country and country==M['country_key'](r.get('country')))
            orientations=[]
            for reverse,(v,w) in enumerate(((x,y),(y,x))):
                exact=int(h==v)+int(a==w)
                similarity=min(SequenceMatcher(None,h,v,autojunk=False).ratio(),SequenceMatcher(None,a,w,autojunk=False).ratio())
                orientations.append((exact,similarity,reverse))
            exact,sim,reverse=max(orientations)
            same_league=M['league_key'](f.get('competition'),'basketball') in M['league_keys'](r,'basketball')
            if exact!=2 and not (same_country and (exact==1 or (same_league and sim>=0.6))):continue
            candidates.append((exact,same_country,same_league,sim,r,reverse))
        if not candidates:continue
        candidates.sort(key=lambda q:(-q[0],-q[1],-q[2],-q[3],q[4]['id']))
        best=candidates[0]
        kind='both_exact' if best[0]==2 else 'one_exact' if best[0]==1 else 'league_similarity'
        counts[kind]+=1
        def fields(r,keys):return {k:r.get(k) for k in keys}
        out.append({'kind':kind,'source':fields(f,('sourceMatchId','leagueId','season','country','competition','a','b','aId','bId','start','status','score')),
          'candidateCount':len(candidates),'candidates':[{'fixture':fields(r,('id','country','competition','a','b','start','status','score','gender')),'exactTeams':n,'sameCountry':c,'sameLeague':l,'similarity':round(s,3),'reversed':bool(v)} for n,c,l,s,r,v in candidates[:3]]})
    out.sort(key=lambda r:({'both_exact':0,'one_exact':1,'league_similarity':2}[r['kind']],r['candidateCount'],r['source']['sourceMatchId']))
    return {'day':day,'reviewOnly':True,'sourceRows':len(source),'canonicalRows':len(canonical),'candidateCounts':dict(counts),'examples':out[:40]}
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--date',required=True);args=parser.parse_args()
    day=dt.date.fromisoformat(args.date).isoformat()
    src,ss=P['read_input'](M['read'],D/'basketball-api'/(day+'.json.gz'),day,'matches')
    can,cs=P['read_input'](M['read'],D/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
    if ss!='ok' or cs!='ok' or src.get('provider')!='API-Basketball' or src.get('sourceOnly') is not True:
        print(json.dumps({'day':day,'sourceStatus':ss,'canonicalStatus':cs,'reviewOnly':True}));return
    print(json.dumps(candidate_report(src['matches'],can['matches'],day),ensure_ascii=True,separators=(',',':')))
if __name__=='__main__':main()
