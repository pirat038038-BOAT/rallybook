"""Join daily football fixtures to retained league master via exact native season evidence.
Produce a separate read-only index and retain unresolved fixtures with reasons.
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
O=runpy.run_path(str(ROOT/'scripts/football-v11-league-odds-audit.py'))

def norm(v):
    return ' '.join(unicodedata.normalize('NFKC',str(v or '')).casefold().split())

def sync(boards,master,now):
    native=collections.defaultdict(list)
    for l in master['leagues']:
        for s in l['nativeSeasons']:
            native[(s['provider'],str(s['nativeCompetitionId']),s['seasonYear'])].append((l,s))
    output=[];counts=collections.Counter();summary=collections.defaultdict(collections.Counter)
    for mid,entries in sorted(R['index'](boards).items(),key=lambda x:str(x[0])):
        if len(entries)!=1:
            output.append({'matchId':mid,'status':'duplicate_match_id','directoryId':None})
            counts['duplicate_match_id']+=1;continue
        day,r=entries[0];key=R['binding'](r,day)
        matches=native[(r['provider'],str(key[-2]),key[-1])] if key else []
        chosen=None
        if not key:status='fixture_native_scope_unverified'
        elif not matches:status='native_season_not_in_master'
        elif len(matches)!=1:status='shared_native_season_review'
        else:
            l,s=matches[0]
            if s['identityStatus']!='single_observed_association' or l['identityStatus']!='single_observed_association':status='league_identity_review'
            elif (norm(l['country']),norm(l['league']))!=(norm(r.get('country')),norm(r.get('competition'))):status='label_mismatch_review'
            elif r.get('gender') not in ('men','women') or l['category'] not in ('senior','women') or (r['gender']=='women')!=(l['category']=='women'):status='category_review'
            else:chosen=l;status='consistent_native_association'
        counts[status]+=1
        item={'date':day,'matchId':mid,'fixtureProvider':r.get('provider'),'country':r.get('country'),'competition':r.get('competition'),'gender':r.get('gender'),'status':status,'directoryId':chosen['directoryId'] if chosen else None,'candidateDirectoryIds':sorted({l['directoryId'] for l,s in matches}),'nativeCompetitionId':str(key[-2]) if key else None,'seasonYear':key[-1] if key else None}
        if chosen:
            c=summary[chosen['directoryId']];c['dailyFixtures']+=1
            if r.get('status') in ('scheduled','live'):
                c['activeFixtures']+=1
                for f,state in O['classify'](r,now).items():c[f+':'+state]+=1
            item['storedHistoricalRows']=chosen['storedMatches']
            item['storedTableSnapshots']=chosen['storedTables']
        output.append(item)
    return {'scope':'Read-only association index using exact native season, consistent retained directory identity, country, name and gender; no canonical identity certification or cross-provider joins.','checkedAt':now.isoformat(),'indexedIds':len(output),'statusCounts':dict(counts),'associatedDirectoryEntries':len(summary),'leagueSummaries':[{'directoryId':k,'metrics':dict(v)} for k,v in sorted(summary.items())],'fixtures':output,'canonicalWrites':0,'networkRequests':0}

def test():
    day='2026-12-15';now=dt.datetime(2026,12,15,8,tzinfo=dt.timezone.utc)
    r={'id':'M','provider':'P','aId':'1','bId':'2','start':'2026-12-15T20:00:00+07:00','date':day,'country':'England','competition':'Example','gender':'men','competitionId':'L','seasonYear':2026,'status':'completed'}
    l={'directoryId':'A','country':'England','league':'Example','category':'senior','identityStatus':'single_observed_association','storedMatches':3,'storedTables':1,'nativeSeasons':[{'provider':'P','nativeCompetitionId':'L','seasonYear':2026,'identityStatus':'single_observed_association'}]}
    boards={day:{'sport':'football','date':day,'matches':[r]}}
    assert sync(boards,{'leagues':[l]},now)['statusCounts']=={'consistent_native_association':1}
    assert sync(boards,{'leagues':[l,{**l,'directoryId':'B'}]},now)['statusCounts']=={'shared_native_season_review':1}
    assert sync(boards,{'leagues':[{**l,'category':'women'}]},now)['statusCounts']=={'category_review':1}
    assert sync(boards,{'leagues':[]},now)['statusCounts']=={'native_season_not_in_master':1}

if __name__=='__main__':
    test()
    now=dt.datetime.now(dt.timezone.utc)
    days=[(now.astimezone(A['TZ']).date()+dt.timedelta(days=i)).isoformat() for i in range(3)]
    capture=runpy.run_path(str(ROOT/'scripts/football-v10102-data-loss-audit.py'))['capture']
    master=json.loads(pathlib.Path('football-league-season-master.json').read_text(encoding='utf-8'))
    out=sync(capture(days,ROOT),master,now)
    assert sum(out['statusCounts'].values())==out['indexedIds']
    pathlib.Path('football-league-sync-index.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('League sync index:',out['indexedIds'],out['statusCounts'],'associated entries:',out['associatedDirectoryEntries'])
