"""Discover additional league-label candidates, including daily rows without native league IDs.
No automatic classification, registration, or cross-provider merge.
"""
import collections
import datetime as dt
import json
import pathlib
import runpy
import unicodedata

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/football-v101091-auto-recovery.py'))
A=R['A']

def norm(v):
    return ' '.join(unicodedata.normalize('NFKC',v).casefold().split()) if isinstance(v,str) else ''

def known(v):
    return norm(v) not in ('','unknown','none','null','ไม่ระบุประเทศ','undefined','-')

def discover(boards,inventory):
    exact=collections.defaultdict(set)
    by_name=collections.defaultdict(set)
    for l in inventory['leagues']:
        name=norm(l['name'])
        exact[(norm(l['country']),name)].add(l['directoryId'])
        by_name[name].add(l['directoryId'])
    groups=collections.defaultdict(list)
    excluded=collections.Counter()
    for entries in R['index'](boards).values():
        if len(entries)!=1:
            excluded['duplicate_id']+=1;continue
        day,r=entries[0]
        if r.get('supplemental') or r.get('sourceConflicts'):
            excluded['supplemental_or_conflicting']+=1;continue
        if not all(known(r.get(k)) for k in ('provider','country','competition')):
            excluded['missing_required_label']+=1;continue
        gender=r.get('gender') if r.get('gender') in ('men','women','mixed') else 'unknown'
        fmt=norm(r.get('competitionType')) if known(r.get('competitionType')) else 'unknown'
        team=norm(r.get('teamCategory')) if known(r.get('teamCategory')) else 'unknown'
        key=(r['provider'],norm(r['country']),norm(r['competition']),gender,fmt,team)
        groups[key].append((day,r))
    rows=[]
    for (provider,country,name,gender,fmt,team),observations in sorted(groups.items()):
        matches=exact[(country,name)]
        name_matches=by_name[name]
        keys=set()
        bound=0
        for day,r in observations:
            binding=R['binding'](r,day)
            if binding:
                bound+=1;keys.add((str(binding[-2]),binding[-1]))
        status='existing_label_review' if matches else 'same_name_other_scope_review' if name_matches else 'new_label_review'
        rows.append({'provider':provider,'country':observations[0][1]['country'],'competition':observations[0][1]['competition'],'gender':gender,'reportedCompetitionType':fmt,'reportedTeamCategory':team,'observations':len(observations),'boundObservations':bound,'nativeScopes':[{'competitionId':k,'seasonYear':y} for k,y in sorted(keys)],'dates':sorted({d for d,_ in observations}),'possibleDirectoryIds':sorted(matches or name_matches),'status':status,'sampleMatchIds':[r['id'] for _,r in observations[:5]],'needsIdentityEvidence':True})
    return {'scope':'Daily provider label groups, including unbound fixtures. Different labels, rounds and providers may represent one league. Not a unique league count or confirmed new registrations.','indexedIds':len(R['index'](boards)),'eligibleObservations':sum(r['observations'] for r in rows),'excludedIds':dict(excluded),'labelGroups':len(rows),'statusCounts':dict(collections.Counter(r['status'] for r in rows)),'genderCounts':dict(collections.Counter(r['gender'] for r in rows)),'reportedFormatCounts':dict(collections.Counter(r['reportedCompetitionType'] for r in rows)),'registeredNewLeagues':0,'canonicalWrites':0,'networkRequests':0,'candidates':rows}

def test():
    inv={'leagues':[{'directoryId':'A','country':'England','name':'League'}]}
    day='2026-12-15'
    base={'provider':'Test','country':'England','competition':'League','gender':'men'}
    boards={day:{'sport':'football','date':day,'matches':[{**base,'id':'1'},{**base,'id':'2','competition':'Other'},{**base,'id':'3','competition':'','gender':'women'}]}}
    out=discover(boards,inv)
    assert out['statusCounts']=={'existing_label_review':1,'new_label_review':1}
    assert out['eligibleObservations']==2 and out['excludedIds']=={'missing_required_label':1}
    assert out['registeredNewLeagues']==0

if __name__=='__main__':
    test()
    now=dt.datetime.now(dt.timezone.utc)
    days=[(now.astimezone(A['TZ']).date()+dt.timedelta(days=i)).isoformat() for i in range(3)]
    capture=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))['capture']
    inventory=json.loads(pathlib.Path('football-league-inventory.json').read_text(encoding='utf-8'))
    out=discover(capture(days,ROOT),inventory)
    assert out['eligibleObservations']+sum(out['excludedIds'].values())==out['indexedIds']
    pathlib.Path('football-league-discovery.json').write_text(json.dumps({'checkedAt':now.isoformat(),**out},ensure_ascii=False,indent=2),encoding='utf-8')
    print('Daily league discovery:',out['statusCounts'],'gender:',out['genderCounts'],'observations:',out['eligibleObservations'])
