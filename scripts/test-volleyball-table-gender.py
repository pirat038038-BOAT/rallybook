import pathlib,runpy,copy,datetime as dt,json,gzip
ROOT=pathlib.Path(__file__).resolve().parents[1]
C=runpy.run_path(str(ROOT/'scripts/sports-context.py'))
fill=C['volleyball_gender_from_native_table']
now=dt.datetime(2026,12,8,14,tzinfo=dt.timezone.utc)
stamp='2026-12-08T13:00:00Z';url='https://scores24.live/en/volleyball/l-league/standings';key='Scores24|volleyball|league'
ctx={'provider':'Scores24','providerMatchId':'1','leagueSlug':'league','leagueName':'League','tableKey':key,'teamIds':['1','2'],'sourceTeamIds':['1','2']}
row={'id':'scores24-volleyball-1','provider':'Scores24','competition':'League','gender':'','discipline':'teams','status':'scheduled','a':'Alpha','b':'Beta','aId':'1','bId':'2','sourceContexts':[ctx]}
a={'teamId':'1','name':'Alpha','gender':'women','provider':'Scores24','source':url,'checkedAt':stamp,'basis':'latest_verified_table','scope':'Regular season','season':'2026/27'}
b=dict(a,teamId='2',name='Beta')
table={'sport':'volleyball','provider':'Scores24','leagueName':'League','source':url,'checkedAt':stamp,'rows':[a,b]}
x=copy.deepcopy(row);assert fill(x,{key:table},now) and x['gender']=='women'
assert x['fieldEvidence']['gender']['sourceTeamIds']==['1','2']
assert not fill(x,{key:table},now)
for patch in ({'gender':'men'},{'a':'Other'},{'sourceConflicts':True},{'discipline':'beach'},{'sourceContexts':[ctx,ctx]},{'sourceContexts':[dict(ctx,teamIds=['2','1'])]},{'fieldEvidence':{'gender':{}}}):
 assert not fill(copy.deepcopy(dict(row,**patch)),{key:table},now)
for patch in ({'rows':[a,dict(b,gender='men')]},{'rows':[a,dict(b,scope='Other')]},{'rows':[a,a,b]},{'source':'https://example.com'},{'checkedAt':'2026-12-06T13:00:00Z'},{'checkedAt':'2026-12-09T00:00:00Z'}):
 assert not fill(copy.deepcopy(row),{key:dict(table,**patch)},now)
state=ROOT/'data/sports-context.json.gz';daily=ROOT/'dist/sports-daily/volleyball/2026-12-08.json.gz'
if state.exists() and daily.exists():
 tables=json.loads(gzip.decompress(state.read_bytes())).get('tables',{})
 rows=json.loads(gzip.decompress(daily.read_bytes()))['matches']
 observed=dt.datetime.now(dt.timezone.utc)
 count=sum(fill(copy.deepcopy(r),tables,observed) for r in rows)
 print('VOLLEYBALL_NATIVE_TABLE_GENDER_PREVIEW '+json.dumps({'matches':len(rows),'additionalGenderFields':count}))
print('PASS exact native volleyball table gender and rejection tests')
