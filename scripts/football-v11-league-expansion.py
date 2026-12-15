"""Discover expansion candidates from observed provider league-season bindings.
Exact label checks are review hints, not canonical identity verification.
"""
import collections
import json
import pathlib
import sys
import unicodedata

TARGET=2000

def norm(v):
    return ' '.join(unicodedata.normalize('NFKC',str(v or '')).casefold().split())

def report(inv,mapping,quality):
    leagues=inv['leagues']
    labels=collections.defaultdict(list)
    names=collections.defaultdict(list)
    native=collections.defaultdict(set)
    for l in leagues:
        labels[(norm(l['country']),norm(l['name']))].append(l)
        names[norm(l['name'])].append(l)
        for task in l['standingsRecovery']['tasks']:
            native[task['tableKey']].add(l['directoryId'])
    candidates=[]
    for m in mapping['mappings']:
        if len(m['labels'])!=1 or m['status']!='single_observed_label':
            candidates.append({'provider':m['provider'],'competitionId':m['competitionId'],'seasonYear':m['seasonYear'],'observations':m['observations'],'status':'ambiguous_source_label','labels':m['labels'],'possibleDirectoryIds':[]})
            continue
        label=m['labels'][0]
        country,name=norm(label['country']),norm(label['competition'])
        exact=labels[(country,name)]
        similar=names[name]
        key='ESPN|soccer/'+m['competitionId']+'|'+str(m['seasonYear']) if m['provider']=='ESPN' else None
        ids=sorted(set(x['directoryId'] for x in exact+similar)|native.get(key,set()))
        status='existing_candidate_review' if ids else 'new_candidate_review'
        if country in ('','unknown','ไม่ระบุประเทศ') or name in ('','unknown'):status='missing_label_review'
        candidates.append({'provider':m['provider'],'competitionId':m['competitionId'],'seasonYear':m['seasonYear'],'observations':m['observations'],'status':status,'labels':m['labels'],'possibleDirectoryIds':ids})
    counts=dict(collections.Counter(x['status'] for x in candidates))
    shortlist=len(inv['priorityA']['candidates'])
    return {'targetUniqueCompetitions':TARGET,'registeredDirectoryEntries':len(leagues),'nominalDifferenceFromTarget':max(0,TARGET-len(leagues)),'verifiedUniqueCount':None,'priorityATarget':200,'priorityACandidates':shortlist,'priorityAShortlistGap':max(0,200-shortlist),'qualityGateCounts':quality['counts'],'candidateCounts':counts,'candidates':candidates,'scope':'Observed daily native league-season candidates only. Different seasons may represent one league. No automatic registration, merge or claim of new unique competitions.'}

if __name__=='__main__':
    root=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else '.')
    def load(name):return json.loads((root/name).read_text(encoding='utf-8'))
    out=report(load('football-league-inventory.json'),load('football-provider-mapping-audit.json'),load('football-league-quality-gate.json'))
    assert sum(out['candidateCounts'].values())==len(out['candidates'])
    (root/'football-league-expansion-candidates.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Expansion review:',out['candidateCounts'],'Priority A shortlist gap:',out['priorityAShortlistGap'])
