"""Offline exact NCAA previous season rank regression."""
import pathlib,runpy,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/team-match-form.py'))
url='https://site.api.espn.com/apis/v2/sports/volleyball/womens-college-volleyball/standings?season=2026&groups=50&limit=1000'
a={'teamId':'1','name':'Alpha','provider':'ESPN','source':url,'gender':'women','seasonYear':2026,'basis':'latest_verified_table','scope':'Conference A'}
b=dict(a,teamId='2',name='Beta')
row={'id':'scores24-volleyball-1','date':'2026-12-08','competition':'NCAA หญิง','gender':'women','discipline':'teams','a':'Alpha','b':'Beta','standings':[a,b]}
key='ESPN|volleyball/womens-college-volleyball|2026'
table={'source':url.replace('2026&','2025&'),'end':'2025-12-31','checkedAt':'2026-01-02T12:00:00Z','season':'2025','teams':{'1':[[2,'Conference A']],'2':[[4,'Conference B']]},'currentSeason':False}
prior={key:table}
result=F['previous_ranks'](row,prior)
assert [r['rank'] for r in result]==[2,4]
assert result[0]['basis']=='verified_current_espn_volleyball_team_pair'
for change in ({'gender':'men'},{'competition':'Friendly'},{'discipline':'beach'},{'a':'Other'},{'sourceConflicts':True},{'date':'2025-12-08'},{'standings':[a,a]},{'standings':[a,dict(b,source='https://example.com')]}):
    assert F['previous_ranks'](dict(row,**change),prior)==[None,None]
for change in ({'end':'2026-12-31'},{'season':'2024'},{'source':url},{'currentSeason':True},{'checkedAt':'2025-12-01T00:00:00Z'}):
    assert F['previous_ranks'](row,{key:dict(table,**change)})==[None,None]
result=F['previous_ranks'](row,{key:dict(table,teams={'1':[[2,'A'],[3,'B']],'2':[[4,'B']]})})
assert result[0] is None and result[1]['rank']==4
bound=dict(row,sourceContexts=[{'tableKey':key,'teamIds':['1','2']}])
assert 'basis' not in F['previous_ranks'](bound,prior)[0]
# A direct source context must meet the same season safeguards as fallback.
direct=dict(bound,standings=[])
assert [r['rank'] for r in F['previous_ranks'](direct,prior)]==[2,4]
for change in ({'sourceConflicts':True},{'gender':'men'},{'discipline':'beach'},{'date':'2027-12-08'},{'sourceContexts':[{'tableKey':key,'teamIds':['1','1']}]},{'sourceContexts':[{'tableKey':key,'teamIds':['1']}]},):
    assert F['previous_ranks'](dict(direct,**change),prior)==[None,None]
for change in ({'currentSeason':True,'fixtureYears':['2026']},{'end':'2025-12-31','checkedAt':'2025-12-01T00:00:00Z'},{'source':url},{'season':'2024'}):
    assert F['previous_ranks'](direct,{key:dict(table,**change)})==[None,None]
bad=F['previous_ranks'](direct,{key:dict(table,teams={'1':[[0,'A']],'2':[[4,'B']]})})
assert bad[0] is None and bad[1]['rank']==4
# Single verified team: recover only that side, never infer the opponent.
single_a=dict(a,checkedAt='2026-12-07T12:00:00Z')
single_b=dict(b,checkedAt='2026-12-07T12:00:00Z')
single=dict(row,provider='ESPN',aId='1',bId='2',start='2026-12-08T08:00:00Z',standings=[single_a,None])
r=F['previous_ranks'](single,prior)
assert r[0]['rank']==2 and r[0]['basis']=='verified_current_espn_volleyball_single_team' and r[1] is None
r=F['previous_ranks'](dict(single,standings=[None,single_b]),prior)
assert r[0] is None and r[1]['rank']==4
for change in ({'provider':'Unknown'},{'aId':'9'},{'bId':'1'},{'aId':False},{'kickoffConfirmed':False},{'start':'2026-12-09T08:00:00Z'},{'a':'Alias','standings':[dict(single_a,aliases=['Alias']),None]},{'standings':[dict(single_a,checkedAt='2026-12-08T10:00:00Z'),None]},{'standings':[dict(single_a,checkedAt='invalid'),None]},{'sourceConflicts':True}):
    assert F['previous_ranks'](dict(single,**change),prior)==[None,None],change
# Retained snapshots: quantify potential improvement without changing data.
import gzip,json
cache=ROOT/'data/previous-league-tables.json.gz'
if cache.exists():
    previous=json.loads(gzip.decompress(cache.read_bytes()))
    p=ROOT/'dist/sports-daily/volleyball/2026-12-08.json.gz'
    if p.exists():
        rows=json.loads(gzip.decompress(p.read_bytes()))['matches']
        before=after=rejected=added=0
        for r in rows:
            baseline=F['previous_ranks'](dict(r,id='baseline'),previous)
            proposed=F['previous_ranks'](r,previous)
            for old,new in zip(baseline,proposed):
                if old is not None and new is None:rejected+=1
                if old is None and new is not None:added+=1
                if old is not None and new is not None:assert old==new
            before+=sum(x is not None for x in baseline)
            after+=sum(x is not None for x in proposed)
        print('VOLLEYBALL_PREVIOUS_RANK_PREVIEW '+json.dumps({'matches':len(rows),'baselineSides':before,'proposedSides':after,'additionalSides':added,'rejectedSides':rejected}))
print('PASS NCAA volleyball previous rank scope, season and exact participant pair')
