"""Explain missing OpenFootball history matches without changing the archive."""
import argparse,datetime as dt,gzip,json,pathlib,runpy
from collections import Counter,defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-v928-alias-review.py'))
L=M['L']

def diagnose(staged,rows,before):
    boards=defaultdict(list);names=defaultdict(set)
    for doc in staged:
        season=doc['season'];L['AUDIT']['measure'](doc,season,before)
        for league in doc['leagues']:
            code=league['code']
            for r in league['matches']:
                d=dt.date.fromisoformat(r['sourceDate'])
                if d>=before:continue
                boards[(code,d)].append((season,r))
                names[(code,season)].update((r['home'],r['away']))
    idx={k:M['alias_index'](k[0],v) for k,v in names.items()}
    ids=Counter(r['id'] for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    native=defaultdict(list)
    for r in rows:
        k=L['candidate_key'](r,before)
        if k:native[k].append(r)
    counts=Counter();by=defaultdict(Counter);examples=[]
    for (code,day,a,b),group in native.items():
        d=dt.date.fromisoformat(day);r=group[0]
        near=[];same=boards.get((code,d),[])
        if len(group)!=1 or ids[r['id']]!=1:reason='ambiguousCanonical'
        else:
            def match(source_date):
                matches=[];ambiguous=False;known=False
                for season,s in boards.get((code,source_date),[]):
                    index=idx[(code,season)]
                    h,v=index.get(a,set()),index.get(b,set())
                    if len(h)>1 or len(v)>1:ambiguous=True
                    if len(h)==1 and len(v)==1 and h!=v:
                        known=True
                        if L['name'](s['home']) in h and L['name'](s['away']) in v:matches.append((season,s))
                return matches,ambiguous,known
            hits,ambiguous,known=match(d)
            if ambiguous:reason='ambiguousAlias'
            elif len(hits)>1:reason='multipleSourceFixtures'
            elif hits:
                ft=L['score'](hits[0][1]['ft'])
                reason='sourceResultMissing' if ft is None else 'sameDayScoreAgreement' if ft==L['score'](r['score']) else 'sameDayScoreConflict'
            else:
                for offset in (-1,1):
                    other=d+dt.timedelta(days=offset)
                    if other>=before:continue
                    nearby,ambiguous_near,_=match(other)
                    if not ambiguous_near:
                        near.extend((offset,s) for _,s in nearby if L['score'](s['ft'])==L['score'](r['score']))
                reason='adjacentDateScoreAgreementReview' if len(near)==1 else 'ambiguousAdjacentDate' if len(near)>1 else 'noSourceFixturesOnDate' if not same else 'knownTeamsNoSameDayFixture' if known else 'unresolvedTeamNamesOnDate'
        counts[reason]+=len(group);by[code][reason]+=len(group)
        if len(examples)<40:examples.append({'canonicalId':r['id'],'league':code,'localDateHeuristic':day,'teams':[r['a'],r['b']],'reason':reason,'sourceFixturesOnDate':len(same),'adjacentCandidates':len(near)})
    return {'mode':'diagnostic_only','beforeSourceDate':before.isoformat(),'eligibleCanonicalRows':sum(map(len,native.values())),'counts':dict(counts),'byLeague':dict(by),'examples':examples,'canonicalImport':False,'teamIdentityVerified':False,'kickoffTimezoneVerified':False,'networkRequests':0,'basis':'Reviewed league and ordered names; adjacent dates are diagnostics only and never establish identity.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--before',required=True);a=p.parse_args()
    staged=[json.loads((ROOT/'data/openfootball'/(s+'.json')).read_text()) for s in L['AUDIT']['SEASONS']]
    archive=json.loads(gzip.decompress((ROOT/'dist/sports-detail/football/history.json.gz').read_bytes()))
    if archive.get('sport')!='football' or not isinstance(archive.get('matches'),list):raise ValueError('invalid archive')
    result=diagnose(staged,archive['matches'],dt.date.fromisoformat(a.before))
    assert sum(result['counts'].values())==result['eligibleCanonicalRows']
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
