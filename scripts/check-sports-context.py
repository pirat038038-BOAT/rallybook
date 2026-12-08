"""Regression checks for correct A/B mapping, standings scope and evidenced prices."""
import copy,gzip,json,pathlib,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1];C=runpy.run_path(str(ROOT/'scripts/sports-context.py'));M=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'));F=json.loads(gzip.decompress((ROOT/'data/sports-context-fixtures.json.gz').read_bytes()));stamp='2026-11-16T07:00:00+07:00';source='https://www.espn.com/game';table_source='https://site.api.espn.com/apis/v2/sports/basketball/nba/standings'
assert C['american'](-350)==1.285714 and C['american']('+650')==7.5
assert C['american']('unknown') is None and C['american'](0) is None
quotes=C['espn_quotes']({'odds':[None,*F['odds']]},source,stamp);assert quotes and quotes[0]['sameBookmaker'];assert all(s['price']>1 and s['bookmaker'] for s in quotes[0]['sides'])
assert not C['espn_quotes']({'odds':[None,{'provider':{'name':'Example'},'spread':-2.5}]},source,stamp)
assert not C['espn_quotes']({'odds':[{'provider':{'name':'Example'},'moneyline':{'home':{'close':{'odds':-150}},'away':{'open':{'odds':150}}}}]},source,stamp)
q=C['score24_quotes']({'markets':[{'name':k,'value':p,'bookmaker':{'name':b}}for k,p,b in [('w1',1.1,'One'),('w2',7.5,'Two')]]},'https://scores24.live/en/basketball/odds',stamp)[0];assert not q['sameBookmaker']
r=C['espn_standings'](F['nba'],'basketball',table_source,stamp)[0];assert r['rank']>0 and r['points'] is None and r['scope']=='Eastern Conference'
entry=F['nba']['children'][0]['standings']['entries'][0];stats={v['type']:v for v in entry['stats']};assert r['wins']==stats['wins']['value'] and r['losses']==stats['losses']['value']
v=copy.deepcopy(F['volleyball']);item=v['tables'][0]['items'][0];item.update(positionTotal=None,position=1,pointsTotal=0);vr=C['score24_standings'](v,'volleyball',v['uniqueTournament'],'https://scores24.live/en/volleyball/standings',stamp)[0];assert vr['rank']==1 and vr['points']==0
# A source can publish wins/losses/points before assigning a rank.
partial=copy.deepcopy(v);item=partial['tables'][0]['items'][0]
item.update(positionTotal=None,position=None,pointsTotal=0,winTotal=2,lossTotal=1,seasonName='2026/27')
partial['tables'][0]['leagueTableName']='Regular season'
pr=C['score24_standings'](partial,'volleyball',partial['uniqueTournament'],'https://scores24.live/en/volleyball/standings',stamp)
p=next(x for x in pr if x['teamId']==str(item['team']['id']))
assert (p['rank'],p['points'],p['wins'],p['losses'])==(None,0,2,1)
assert p['views']['overall']['rank'] is None and p['views']['overall']['wins']==2
assert C['unique_record']([p,dict(p,wins=3)],p['teamId']) is None
assert C['unique_record']([p,dict(p)],p['teamId'])==p
item.update(positionTotal=1.5,pointsTotal=True,winTotal=-1,lossTotal=2.5)
invalid=C['score24_standings'](partial,'volleyball',partial['uniqueTournament'],'https://scores24.live/en/volleyball/standings',stamp)
assert not any(x['teamId']==p['teamId'] and x.get('scope')=='Regular season' for x in invalid)
try:C['score24_standings'](v,'volleyball','wrong','source',stamp);raise AssertionError('Wrong league accepted')
except ValueError:pass
base={'id':'one','date':'2026-11-16','time':'12:00','start':'2026-11-16T05:00Z','competition':'NBA','a':'Alpha','b':'Beta','aId':'1','bId':'2','provider':'ESPN','source':source,'checkedAt':stamp,'status':'completed','score':['100','90'],'winner':1,'gender':'men'}
other={**base,'id':'two','provider':'Scores24','source':'https://scores24.live/','a':'Beta','b':'Alpha','score':['90','100'],'winner':2,'sourceContexts':[{'tableKey':'t','teamIds':['b','a']}],'priceQuotes':[{**q,'sides':[{'price':3,'bookmaker':'Two'},{'price':1.5,'bookmaker':'One'}]}],'standings':[{'rank':8},{'rank':2}]}
merged=M['deduplicate']([base,other])[0];assert merged['prices']==[1.5,3] and merged['sourceContexts'][0]['teamIds']==['a','b'] and merged['standings'][0]['rank']==2
state={'tables':{'t':{'sport':'basketball','leagueName':"Women's NCAA Basketball",'gender':'women','provider':'ESPN','rows':[{**r,'teamId':'sam','name':'Samford','aliases':['Samford'],'gender':'women','rank':8},{**r,'teamId':'pur','name':'Purdue','aliases':['Purdue'],'gender':'women','rank':5}]}}}
sample={**base,'id':'alias','a':'Samford Women','b':'Purdue Women','gender':'women','competition':'National Collegiate Athletic Association Women'}
a=C['apply'](copy.deepcopy(sample),copy.deepcopy(state),'basketball');assert [r['rank']for r in a['standings']]==[8,5]
assert C['apply'](copy.deepcopy(sample),copy.deepcopy(state),'football')['standings']==[None,None]
assert C['apply']({**copy.deepcopy(sample),'gender':'men'},copy.deepcopy(state),'basketball')['standings']==[None,None]
ambiguous=copy.deepcopy(state);ambiguous['tables']['t']['rows'].append({**ambiguous['tables']['t']['rows'][0],'rank':9,'scope':'Other'})
assert C['apply'](copy.deepcopy(sample),ambiguous,'basketball')['standings']==[None,None]
# Validate every published rank/price carries genuine source provenance, with no synthetic zero placeholders.
for p in (ROOT/'dist/sports-daily').glob('*/*.gz'):
 for row in json.loads(gzip.decompress(p.read_bytes()))['matches']:
  for rank in row.get('standings',[]):
   if rank:assert rank['source'].startswith('https://') and rank['checkedAt'] and rank['basis']=='latest_verified_table' and (rank['rank'] is None or rank['rank']>0)
  if row.get('priceInfo'):assert row['prices']==[s['price']for s in row['priceInfo']['sides']] and row['priceInfo']['market']=='match_winner'
print('PASS: real source odds and scoped tables, null odds, same phase, zero points, numeric prices, reversed A/B, unique aliases, gender/sport/ambiguity rejection, all published evidence')


# Exact display-name recovery may fill one side without inventing the other.
url='https://site.api.espn.com/apis/v2/sports/basketball/nba/standings?season=2027&groups=50&limit=1000'
a={'teamId':'101','name':'Alpha Club','aliases':['Alpha'],'rank':3,'wins':6,'losses':4,'scope':'East','seasonYear':2027,'gender':'men','provider':'ESPN','source':url,'checkedAt':stamp,'basis':'latest_verified_table'}
b={**a,'teamId':'102','name':'Beta Club','aliases':['Beta'],'rank':5}
table={'sport':'basketball','gender':'men','provider':'ESPN','source':url,'rows':[a,b]}
key='ESPN|basketball/nba|2027';cache={'tables':{key:table}}
row={**base,'id':'scores24-basketball-test','provider':'Scores24','competition':'NBA','a':'Alpha Club','b':'Unknown Club','aId':'A1','bId':'B1'}
recover=C['basketball_single_team_standing']
assert recover(row,cache,[None,None])==[a,None]
assert C['apply'](copy.deepcopy(row),copy.deepcopy(cache),'basketball')['standings']==[a,None]
assert recover({**row,'a':'Alpha'},cache,[None,None])==[None,None]
assert recover({**row,'gender':'women'},cache,[None,None])==[None,None]
assert recover({**row,'competition':'Friendly'},cache,[None,None])==[None,None]
assert recover({**row,'sourceConflicts':[{}]},cache,[None,None])==[None,None]
assert recover({**row,'provider':'ESPN'},cache,[None,None])==[None,None]
assert recover(row,{'tables':{key:{**table,'rows':[a,{**a,'rank':4}]}}},[None,None])==[None,None]
assert recover(row,cache,[None,a])==[None,a]
assert recover(row,cache,[b,None])==[b,None]
# W/L and Win % are independently useful even if official rank is absent.
rankless={**a,'rank':None,'views':{'overall':{'wins':6,'losses':4,'played':10,'draws':0}}}
rankless_cache={'tables':{key:{**table,'rows':[rankless,b]}}}
assert C['basketball_verified_record'](rankless)
assert recover(row,rankless_cache,[None,None])==[rankless,None]
assert C['apply'](copy.deepcopy(row),copy.deepcopy(rankless_cache),'basketball')['standings']==[rankless,None]
for record in ({'wins':True,'losses':4},{'wins':6,'losses':4,'played':11},{'wins':6,'losses':4,'draws':1},{'wins':0,'losses':0},{'wins':6,'losses':None}):
 invalid={**a,'rank':None,'wins':None,'losses':None,'views':{'overall':record}}
 assert not C['basketball_verified_record'](invalid)
 assert recover(row,{'tables':{key:{**table,'rows':[invalid,b]}}},[None,None])==[None,None]
assert recover(row,rankless_cache,[a,None])==[a,None]

# Actual retained-data replay, without requests or writes.
import datetime as dt
from zoneinfo import ZoneInfo
today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()
state=C['read_state']();preview=[]
for delta in (-2,-1,0,1,2):
 day=(today+dt.timedelta(days=delta)).isoformat();path=ROOT/'dist/sports-daily/basketball'/(day+'.json.gz')
 if not path.exists():continue
 rows=json.loads(gzip.decompress(path.read_bytes()))['matches'];old=new=old_records=new_records=0
 for row in rows:
  before=row.get('standings') or [None,None]
  after=recover(row,state,before)
  assert all(not o or o==v for o,v in zip(before,after))
  old+=sum(bool(x and x.get('rank')) for x in before);new+=sum(bool(x and x.get('rank')) for x in after)
  old_records+=sum(C['basketball_verified_record'](x) for x in before);new_records+=sum(C['basketball_verified_record'](x) for x in after)
 preview.append({'date':day,'eligibleSides':len(rows)*2,'before':old,'proposed':new,'additional':new-old,'recordsBefore':old_records,'recordsProposed':new_records,'additionalRecords':new_records-old_records})
print('BASKETBALL_SINGLE_TEAM_RANK_PREVIEW '+json.dumps(preview),flush=True)


# A native basketball table can expose a valid season record without a rank.
basket_slug='example-basketball-league'
basket_url='https://scores24.live/en/basketball/l-'+basket_slug+'/standings'
basket_item={'leagueSlug':basket_slug,'sportSlug':'basketball','team':{'id':'123','name':'Alpha Club','gender':'male'},'seasonName':'2026/27','leagueTableName':'Regular season','positionTotal':None,'position':None,'winTotal':6,'lossTotal':4,'matchesTotal':10}
basket_doc={'uniqueTournament':basket_slug,'tables':[{'leagueTableName':'Regular season','items':[basket_item]}]}
parse=lambda doc:C['score24_standings'](doc,'basketball',basket_slug,basket_url,stamp)
partial_basket=parse(basket_doc)
assert len(partial_basket)==1 and partial_basket[0]['rank'] is None
assert partial_basket[0]['wins']==6 and partial_basket[0]['losses']==4 and partial_basket[0]['views']['overall']['played']==10
assert C['basketball_verified_record'](partial_basket[0])
assert C['unique_record'](partial_basket*2,'123')==partial_basket[0]
for update in ({'winTotal':True},{'lossTotal':-1},{'matchesTotal':11},{'drawTotal':1},{'winTotal':0,'lossTotal':0,'matchesTotal':0},{'sportSlug':'volleyball'},{'leagueSlug':'other-league'},{'seasonName':''},{'team':{'id':True,'name':'Alpha Club'}},{'winTotal':None}):
 doc=copy.deepcopy(basket_doc);doc['tables'][0]['items'][0].update(update)
 assert parse(doc)==[],update
conflict=copy.deepcopy(partial_basket[0]);conflict['wins']=7;conflict['views']['overall'].update(wins=7,played=11)
assert C['unique_record']([partial_basket[0],conflict],'123') is None
# Existing native event binding makes the source record eligible for display.
m={**base,'id':'scores24-basketball-partial','provider':'Scores24','competition':'Example Basketball League','aId':'123','bId':'456','sourceContexts':[{'provider':'Scores24','tableKey':'Scores24|basketball|'+basket_slug,'teamIds':['123','456'],'leagueName':'Example Basketball League'}]}
st={'tables':{'Scores24|basketball|'+basket_slug:{'sport':'basketball','provider':'Scores24','leagueName':'Example Basketball League','rows':partial_basket,'source':basket_url,'checkedAt':stamp}}}
result=C['apply'](copy.deepcopy(m),st,'basketball')
assert result['standings'][0]['rank'] is None and result['standings'][0]['wins']==6 and result['standings'][1] is None
print('PASS native Scores24 partial basketball standings: keep explicit W/L, reject ambiguous or invalid records and keep missing rank null')

existing={**partial_basket[0],'rank':4,'checkedAt':'2026-11-15T07:00:00+07:00'}
protected=C['apply']({**copy.deepcopy(m),'standings':[existing,None]},copy.deepcopy(st),'basketball')
assert protected['standings'][0]==existing
