"""Real league fixtures, restricted literal grammar, cached rank replacement and writer isolation."""
import pathlib,runpy,gzip,json,copy,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];A=runpy.run_path(str(ROOT/'scripts/aiscore-context.py'));N=runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'));C=runpy.run_path(str(ROOT/'scripts/sports-context.py'))
assert N['Literal']('.5').parse()==.5 and N['Literal']('12.').parse()==12
assert N['decode']('window.__NUXT__=(function(a,b){a[0]={text:"safe;string",x:.5};b.ok=true;return {list:a,meta:b};}(Array(2),{}));')['list'][0]=={'text':'safe;string','x':.5}
for expr in ['Array(200001)','Array(1+1)','Array(process.exit())','new Array(2)','1+2']:
 try:N['Literal'](expr).parse();raise AssertionError('Executable expression accepted')
 except ValueError:pass
for script in ['window.__NUXT__=(function(a){a[9]=1;return a;}(Array(2)));','window.__NUXT__=(function(a){a.constructor={};return a;}({}));']:
 try:N['decode'](script);raise AssertionError('Unsafe assignment accepted')
 except ValueError:pass
fixtures=json.loads(gzip.decompress((ROOT/'data/aiscore-context-fixtures.json.gz').read_bytes()))
for f in fixtures:
 data=f['data'];state={'football':{'comp':{'data':data}}}if f['sport']=='football'else {'basketball':{'tourData':data}};names=' '.join(t['name']for t in data['teams']+data['tables'].get('teams',[]));body=('<html><body>'+names+'<script>window.__NUXT__=(function(){return '+json.dumps({'state':state},ensure_ascii=False)+';}());</script></body></html>').encode();ctx={'leagueId':f['leagueId']};table=A['standings_page'](body,f['sport'],ctx,'https://www.aiscore.com/league/standings','2026-11-16T08:00:00+07:00')
 assert table['rows'] and all(r['season'] and r['basis']=='latest_verified_table'for r in table['rows'])
 if f['sport']=='football':
  ranks={r['teamId']:r for r in table['rows']};assert (ranks['34kgmix092a8ko9']['rank'],ranks['34kgmix092a8ko9']['points'])==(8,5);assert ranks['zrkn6in2lmfnqle']['scope']=='League · Group B'
 else:assert len(table['rows'])==30 and all(r['points']is None and 'Conference'in r['scope']for r in table['rows'])
 try:A['standings_page'](body,f['sport'],{'leagueId':'wrong'},'https://source','stamp');raise AssertionError('Wrong league accepted')
 except ValueError:pass
# Cached alias matches must receive later table publications, not remain stuck forever.
r={'teamId':'1','name':'Alpha','aliases':['Alpha'],'rank':2,'points':0,'scope':'League','season':'2026','source':'https://www.espn.com/standings','checkedAt':'2026-11-15T00:00:00Z'};r2={**r,'teamId':'2','name':'Beta','aliases':['Beta'],'rank':3};state={'tables':{'t':{'sport':'basketball','leagueName':'NBA','provider':'ESPN','rows':[r,r2]}}};row={'id':'match','a':'Alpha','b':'Beta','competition':'NBA','provider':'AiScore','standings':[copy.deepcopy(r),copy.deepcopy(r2)]};state['tables']['t']['rows'][0]={**r,'rank':1,'checkedAt':'2026-11-16T00:00:00Z'};assert C['apply'](row,state,'basketball')['standings'][0]['rank']==1
q={'market':'match_winner','sides':[{'price':2},{'price':3}],'checkedAt':'2026-11-15T00:00:00Z','sameBookmaker':True,'phase':'close','provider':'ESPN'};new={**q,'checkedAt':'2026-11-16T07:00:00+07:00','sides':[{'price':2.1},{'price':2.9}],'provider':'Scores24'};assert C['select_price']({'priceQuotes':[q,new]})['prices']==[2.1,2.9]
L=runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))
with L['exclusive']('test-lock')as acquired:
 assert acquired
 with L['exclusive']('test-lock')as second:assert not second
with L['exclusive']('test-lock')as acquired:assert acquired
print('PASS: real Mexican league and NBA source ranks, scopes/season identity, safe sparse arrays/decimal literals, alias refresh, newest quote selection and exclusive writer lock')
