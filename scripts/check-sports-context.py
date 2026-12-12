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
# Explicit ESPN basketball integer display counts and W-L text remain
# usable with absent numeric values, but incompatible evidence is rejected.
def espn_record(stats):
 doc={'name':'NBA','season':{'year':2027},'standings':{'entries':[{'team':{'id':'1','displayName':'Example'},'stats':[{'type':'rank','value':3}]+stats}]}}
 return C['espn_standings'](doc,'basketball',table_source,stamp)[0]
w={'type':'wins','displayValue':'6'}
l={'type':'losses','displayValue':'4'}
p={'type':'gamesPlayed','value':10}
record=espn_record([w,l,p])
assert C['basketball_verified_record'](record) and (record['wins'],record['losses'],record['played'])==(6,4,10)
assert C['basketball_verified_record'](espn_record([{'type':'overall','displayValue':'6-4'},p]))
for stats in ([dict(w,value=True),l,p],[dict(w,value=7),l,p],[w,l,dict(p,value=11)],[w,l,p,{'type':'wins','value':7}],[w,l,p,{'type':'draws','value':1}],[w,l,p,{'type':'total','displayValue':'7-3'}],[dict(w,displayValue='0'),dict(l,displayValue='0')]):
 record=espn_record(stats)
 assert record['rank']==3 and record['wins'] is None and record['losses'] is None and not C['basketball_verified_record'](record),stats
print('PASS basketball ESPN explicit display counts and coherent records; contradictory raw values do not leak into legacy columns')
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
# AiScore basketball normalization accepts coherent rankless records only.
AI=runpy.run_path(str(ROOT/'scripts/aiscore-context.py'))['basketball_counts']
record=AI({'position':None,'won':'6','loss':4,'total':10})
assert record['rank'] is None and record['wins']==6 and record['losses']==4
assert C['basketball_verified_record'](record)
assert AI({'position':0,'won':6,'lost':4})['rank'] is None
assert AI({'position':3,'won':6,'loss':4,'total':11})['rank']==3
assert not C['basketball_verified_record'](AI({'position':3,'won':6,'loss':4,'total':11}))
for change in ({'won':True},{'loss':-1},{'loss':4.5},{'total':11},{'draw':1},{'position':True},{'position':1.5},{'lost':5}):
 assert AI({'position':None,'won':6,'loss':4,'total':10,**change}) is None
assert AI({'position':None,'overall':'6-4'})['wins']==6
assert AI({'position':None,'won':0,'loss':0}) is None

# Synthetic Scores24 basketball table with an unassigned rank and a valid W/L record.
bk={'uniqueTournament':'test-basketball','tables':[{'leagueTableName':'Regular season','items':[{'leagueSlug':'test-basketball','sportSlug':'basketball','team':{'id':101,'name':'Alpha Club','gender':'male'},'seasonName':'2026/27','positionTotal':None,'position':None,'winTotal':6,'lossTotal':4,'matchesTotal':10}]}]}
def bk_rows(payload):return C['score24_standings'](payload,'basketball','test-basketball','https://scores24.live/en/basketball/standings',stamp)
rec=bk_rows(bk)[0]
assert rec['rank'] is None and rec['wins']==6 and rec['losses']==4 and C['basketball_verified_record'](rec)
assert C['unique_record']([rec,copy.deepcopy(rec)],101)==rec
assert C['unique_record']([rec,{**rec,'wins':7}],101) is None
for change in ({'winTotal':True},{'lossTotal':-1},{'matchesTotal':11},{'drawTotal':1},{'winTotal':0,'lossTotal':0,'matchesTotal':0},{'positionTotal':1.5},{'positionTotal':True},{'seasonName':''},{'leagueSlug':'wrong'}):
 bad=copy.deepcopy(bk);bad['tables'][0]['items'][0].update(change)
 assert not bk_rows(bad)
ranked=copy.deepcopy(bk);ranked['tables'][0]['items'][0]['positionTotal']=2
assert bk_rows(ranked)[0]['rank']==2
ranked['tables'][0]['items'][0]['matchesTotal']=11
assert bk_rows(ranked)[0]['rank']==2 and not C['basketball_verified_record'](bk_rows(ranked)[0])
# Recover the complement only with an explicit played total and zero draws
# from the same Scores24 record. Keep rank independent of W/L.
def recovered_record(patch):
 payload=copy.deepcopy(bk)
 payload['tables'][0]['items'][0].update(patch)
 rows=bk_rows(payload)
 return rows[0] if rows else None
for patch in ({'lossTotal':None,'drawTotal':0},{'winTotal':None,'drawTotal':0}):
 r=recovered_record(patch)
 assert C['basketball_verified_record'](r) and (r['wins'],r['losses'])==(6,4)
 assert r['views']['overall']['recordRecoveryBasis']=='explicit_played_and_zero_draws'
for patch in ({'lossTotal':None},{'lossTotal':None,'drawTotal':1},{'lossTotal':None,'drawTotal':False},{'lossTotal':None,'drawTotal':0,'matchesTotal':5},{'lossTotal':None,'drawTotal':0,'matchesTotal':None},{'winTotal':None,'lossTotal':None,'drawTotal':0},{'lossTotal':None,'drawTotal':0,'winTotal':True}):
 assert recovered_record(patch) is None,patch
r=recovered_record({'winTotal':None,'drawTotal':0,'lossTotal':10})
assert r['wins']==0 and r['losses']==10
r=recovered_record({'lossTotal':None,'drawTotal':0,'winHome':3,'lossHome':None,'drawHome':0,'matchesHome':5})
assert r['views']['home']['losses']==2 and r['views']['away']['losses'] is None
print('PASS basketball explicit same-scope played/W/L complement recovery with zero-draw and contradiction guards')


base={'id':'one','date':'2026-11-16','time':'12:00','start':'2026-11-16T05:00Z','competition':'NBA','a':'Alpha','b':'Beta','aId':'1','bId':'2','provider':'ESPN','source':source,'checkedAt':stamp,'status':'completed','score':['100','90'],'winner':1,'gender':'men'}
other={**base,'id':'two','provider':'Scores24','source':'https://scores24.live/','a':'Beta','b':'Alpha','score':['90','100'],'winner':2,'sourceContexts':[{'tableKey':'t','teamIds':['b','a']}],'priceQuotes':[{**q,'sides':[{'price':3,'bookmaker':'Two'},{'price':1.5,'bookmaker':'One'}]}],'standings':[{'rank':8},{'rank':2}]}
merged=M['deduplicate']([base,other])[0];assert merged['prices']==[1.5,3] and merged['sourceContexts'][0]['teamIds']==['a','b'] and merged['standings'][0]['rank']==2
# Synthetic women's NCAA alias fixture must carry the corresponding
# season and source envelope, not reuse the men's NBA source or native IDs.
ncaa_source='https://site.api.espn.com/apis/v2/sports/basketball/womens-college-basketball/standings?season=2027&groups=50&limit=1000'
ncaa_record={'provider':'ESPN','source':ncaa_source,'seasonYear':2027,'season':'2026-27','gender':'women','league':"Women's NCAA Basketball",'scope':'Conference','basis':'latest_verified_table','checkedAt':stamp,'wins':6,'losses':4,'played':10}
state={'tables':{'t':{'sport':'basketball','leagueName':"Women's NCAA Basketball",'gender':'women','provider':'ESPN','source':ncaa_source,'rows':[{**ncaa_record,'teamId':'101','name':'Samford','aliases':['Samford'],'rank':8},{**ncaa_record,'teamId':'102','name':'Purdue','aliases':['Purdue'],'rank':5}]}}}
sample={**base,'id':'alias','provider':'Betapilive','a':'Samford Women','b':'Purdue Women','gender':'women','competition':'National Collegiate Athletic Association Women'}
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
# Native ESPN fixture aliases may restore one side only with the exact
# ordered official context and unique alias owner, not a foreign team ID.
native={**row,'id':'espn-basketball-123','provider':'ESPN','a':'Alpha','b':'Unknown Club','aId':'101','bId':'102','sourceContexts':[{'provider':'ESPN','tableKey':key,'feed':'basketball/nba','leagueSlug':'nba','seasonYear':2027,'leagueName':'NBA','teamIds':['101','102']}]}
assert recover(native,cache,[None,None])==[a,None]
for patch in ({'provider':'Scores24'},{'id':'scores24-basketball-123'},{'aId':'999'},{'sourceContexts':[]},{'sourceConflicts':True}):
 assert recover({**native,**patch},cache,[None,None])==[None,None],patch
for patch in ({'teamIds':['102','101']},{'seasonYear':2026},{'tableEligible':False},{'feed':'basketball/wnba'},{'leagueSlug':'wnba'},{'leagueName':'WNBA'}):
 assert recover({**native,'sourceContexts':[{**native['sourceContexts'][0],**patch}]},cache,[None,None])==[None,None],patch
assert recover(native,{'tables':{key:{**table,'rows':[a,{**b,'aliases':['Alpha']}]}}},[None,None])==[None,None]
assert recover(native,{'tables':{key:{**table,'rows':[a,{**a,'rank':8},b]}}},[None,None])==[None,None]
assert recover(native,cache,[None,a])==[None,a]
print('PASS basketball native ESPN single-side alias recovery and strict identity, season and ambiguity gates')

# Identical full-name standings repeated in one table may be reused;
# conflicting identities, scopes, values and future timestamps still veto.
duplicate={**a,'checkedAt':'2026-11-17T07:00:00+07:00'}
for repeated in ([a,duplicate,b],[duplicate,a,b]):
 assert recover(row,{'tables':{key:{**table,'rows':repeated}}},[None,None])==[duplicate,None]
for patch in ({'rank':4},{'teamId':'999'},{'scope':'West'},{'wins':7},{'checkedAt':'2099-01-01T00:00:00Z'},{'seasonYear':2026},{'views':{'overall':{'wins':2,'losses':8}}}):
 assert recover(row,{'tables':{key:{**table,'rows':[a,{**a,**patch},b]}}},[None,None])==[None,None],patch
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

# Previously populated sides can recover a missing rank or W/L without cross-scope merges.
rank_only={**a,'wins':None,'losses':None}
assert recover(row,cache,[rankless,None])==[a,None]
assert recover(row,cache,[rank_only,None])==[a,None]
assert recover(row,cache,[a,None])==[a,None]
assert recover(row,{'tables':{key:{**table,'rows':[rank_only,b]}}},[rankless,None])==[rankless,None]
for change in ({'scope':'West'},{'seasonYear':2026},{'teamId':'999'},{'source':'https://example.org/table'},{'gender':'women'},{'checkedAt':'2026-11-17T07:00:00+07:00'}):
 old={**rankless,**change}
 assert recover(row,cache,[old,None])==[old,None]
# A newer coherent full snapshot may update counts; no fields from two timestamps are combined.
updated={**a,'wins':7,'losses':4,'checkedAt':'2026-11-17T07:00:00+07:00'}
assert recover(row,{'tables':{key:{**table,'rows':[updated,b]}}},[rankless,None])==[updated,None]


# Same-scope partial refresh must not discard a verified rank or W/L.
preserve=C['basketball_preserve_complete_standing']
full={**a,'season':'2026-27','league':'NBA'}
no_rank={**full,'rank':None,'checkedAt':'2026-11-17T07:00:00+07:00'}
no_record={**full,'wins':None,'losses':None,'checkedAt':no_rank['checkedAt']}
assert preserve(full,no_rank) and preserve(full,no_record)
assert not preserve(no_rank,full) and not preserve(no_record,full)
assert not preserve(full,{**full,'wins':7,'checkedAt':no_rank['checkedAt']})
for change in ({'teamId':'999'},{'scope':'West'},{'season':'2025-26'},{'source':'https://example.org'},{'gender':'women'}):
 assert not preserve(full,{**no_rank,**change})
direct={**row,'provider':'ESPN','aId':'101','bId':'102','a':'Alpha Club','b':'Beta Club','standings':[full,None],'sourceContexts':[{'provider':'ESPN','tableKey':key,'teamIds':['101','102'],'leagueName':'NBA'}]}
for partial in (no_rank,no_record):
 cached={'tables':{key:{**table,'leagueName':'NBA','checkedAt':partial['checkedAt'],'rows':[partial,b]}}}
 assert C['apply'](copy.deepcopy(direct),copy.deepcopy(cached),'basketball')['standings'][0]==full
 # The name-alias path must not bypass the same-table protection.
 aliased={**direct,'provider':'Scores24','sourceContexts':[]}
 cached['tables'][key]['rows']=[{**partial,'aliases':['Alpha Club']},{**b,'aliases':['Beta Club']}]
 assert C['apply'](copy.deepcopy(aliased),copy.deepcopy(cached),'basketball')['standings'][0]==full
# Repeated native and alias records must agree on the full standing, not
# merely on rank. Include unmarked ESPN records and conflicting view totals.
strict=C['basketball_unique_standing']
older={**full,'checkedAt':'2026-11-16T06:00:00+07:00'}
assert strict([older,full])==full
for change in ({'wins':99},{'seasonYear':2026},{'seasonId':'other'},{'provider':'AiScore'},{'gender':'women'},{'views':{'overall':{'wins':99}}},{'scope':'West'},{'teamId':'999'},{'checkedAt':'2099-01-01T00:00:00Z'}):
 disputed={**full,**change}
 assert strict([full,disputed]) is None,change
 assert strict([disputed,full]) is None,change
 # Disable the separate single-team fallback with a non-ESPN test league.
 # Test native and alias application independently against the same table.
 testkey='Scores24|basketball|example'
 source='https://scores24.live/en/basketball/l-example/standings'
 x={**full,'source':source,'provider':'Scores24','league':'Example League'}
 y={**b,'source':source,'provider':'Scores24','league':'Example League'}
 z={**x,**change}
 t={'sport':'basketball','provider':'Scores24','leagueName':'Example League','gender':'men','source':source,'checkedAt':full['checkedAt'],'rows':[x,z,y]}
 fixture={**direct,'competition':'Example League','provider':'Scores24','standings':[None,None],'sourceContexts':[{'provider':'Scores24','tableKey':testkey,'teamIds':['101','102'],'leagueName':'Example League'}]}
 if 'teamId' not in change:
  assert C['apply'](copy.deepcopy(fixture),{'tables':{testkey:copy.deepcopy(t)}},'basketball')['standings'][0] is None,change
 aliasfixture={**fixture,'provider':'Betapilive','sourceContexts':[]}
 assert C['apply'](copy.deepcopy(aliasfixture),{'tables':{testkey:copy.deepcopy(t)}},'basketball')['standings'][0] is None,change
print('PASS: basketball conflicting same-team standings rejected in native and alias paths')
# International tables may have official names omitted from alias lists.
# Exact full names recover the pair without fabricating team identities.
x={**full,'provider':'Scores24','source':'https://scores24.live/en/basketball/l-example/standings','league':'Example League','aliases':['Short A']}
y={**x,'teamId':'102','name':'Beta Club','aliases':['Short B'],'rank':5}
testkey='Scores24|basketball|example'
t={'sport':'basketball','provider':'Scores24','leagueName':'Example League','gender':'men','source':x['source'],'checkedAt':x['checkedAt'],'rows':[x,y]}
fixture={**direct,'provider':'Betapilive','competition':'Example League','standings':[None,None],'sourceContexts':[]}
def project(rows,patch=None):
 return C['apply'](copy.deepcopy({**fixture,**(patch or {})}),{'tables':{testkey:{**t,'rows':copy.deepcopy(rows)}}},'basketball')['standings']
assert project([x,y])==[x,y]
assert project([{**x,'aliases':None},y])[0]['teamId']=='101'
for change in ({'season':'2025-26'},{'seasonYear':2026},{'provider':'AiScore'},{'source':'https://example.org/'},{'gender':'women'},{'basis':'unverified'}):
 assert project([x,{**y,**change}])==[None,None],change
assert project([x,y],{'sourceConflicts':[{}]})==[None,None]
assert project([x,y],{'provider':'Scores24','aId':'999'})==[None,None]
assert project([x,y,{**x,'teamId':'999'}])==[None,None]
print('PASS basketball official full-name index, incomplete aliases and scope/identity checks')
# A malformed retained table must not crash or manufacture a rank-check timestamp.
malformed={'tables':{key:{**table,'leagueName':'NBA','rows':[full,b]}}}
checked=C['apply'](copy.deepcopy(direct),copy.deepcopy(malformed),'basketball')
assert checked['rankChecks']==[None,None]
assert checked['standings'][0]==full
print('PASS: same-scope partial basketball standings refresh preserves verified rank and W/L; incomplete table check metadata handled')
# Same displayed price with different source evidence must not collapse
# a valid exact binding into a newer unverified observation.
import datetime as dt
clock=dt.datetime.fromisoformat('2026-11-16T05:00:00+00:00')
fixture={**base,'id':'scores24-basketball-quote-test','provider':'Scores24','status':'scheduled','start':'2026-11-16T06:00:00Z','score':[None,None],'winner':None,'aId':'101','bId':'102','sourceContexts':[{'provider':'Scores24','providerMatchId':'quote-test','teamIds':['101','102'],'sourceTeamIds':['101','102']}]}
bound={'provider':'Scores24','source':'https://scores24.live/en/basketball/odds','sourceMatchId':'quote-test','teamIds':['101','102'],'sourceTeamIds':['101','102'],'market':'match_winner','phase':'source_display','identityVerified':True,'sameBookmaker':True,'checkedAt':'2026-11-16T04:30:00Z','sides':[{'price':1.8,'bookmaker':'Book A'},{'price':2.1,'bookmaker':'Book A'}],'rowBinding':{k:fixture[k] for k in ('id','provider','aId','bId','start')}}
unverified={**bound,'identityVerified':False,'checkedAt':'2026-11-16T04:50:00Z'}
assert C['volleyball_named_current'](fixture,bound,clock)
assert C['select_price']({**fixture,'priceQuotes':[unverified,bound]},clock)['priceInfo']==bound
result=C['apply']({**fixture,'priceQuotes':[bound,unverified]}, {},'basketball')
assert len(result['priceQuotes'])==2
assert C['select_price'](result,clock)['priceInfo']==bound
for changed in ({'sourceTeamIds':['102','101']},{'rowBinding':{**bound['rowBinding'],'aId':'999'}},{'phase':'opening'},{'checkedAt':'2026-11-16T05:01:00Z'}):
 assert not C['volleyball_named_current'](fixture,{**bound,**changed},clock),changed
assert not C['volleyball_named_current']({**fixture,'status':'live'},bound,clock)
print('PASS basketball verified price evidence retained independently and preferred over newer unverified observation')

# Volleyball uses the same selection validator but needs its own evidence
# key: same displayed prices can refer to different team IDs or checks.
vfixture={**fixture,'id':'scores24-volleyball-quote-test'}
vbound={**bound,'source':'https://scores24.live/en/volleyball/odds','rowBinding':{k:vfixture[k] for k in ('id','provider','aId','bId','start')}}
assert C['volleyball_named_current'](vfixture,vbound,clock)
for patch in ({'identityVerified':False},{'sourceTeamIds':['999','102']},{'bookmakerStatus':'not_disclosed'},{'conflict':True},{'sourceConflicts':['disputed']},{'rowBinding':{**vbound['rowBinding'],'aId':'999'}},{'stage':'opening'},{'observationBasis':'last_price_change'}):
 newer={**vbound,**patch,'checkedAt':'2026-11-16T04:50:00Z'}
 assert not C['volleyball_named_current'](vfixture,newer,clock),patch
 result=C['apply'](copy.deepcopy({**vfixture,'priceQuotes':[vbound,newer]}),{},'volleyball')
 assert len(result['priceQuotes'])==2,patch
 assert C['select_price'](result,clock)['priceInfo']==vbound,patch
same={**vbound,'checkedAt':'2026-11-16T04:45:00Z'}
result=C['apply'](copy.deepcopy({**vfixture,'priceQuotes':[vbound,same]}),{},'volleyball')
assert len(result['priceQuotes'])==1 and result['priceQuotes'][0]==same
print('PASS volleyball distinct source identity and quality evidence survives identical price deduplication')

# The archive writer may project priceInfo separately from priceQuotes.
# A later incomplete provider refresh must not replace the verified pair.
selected=copy.deepcopy({**vfixture,'prices':[1.8,2.1],'priceInfo':vbound})
unnamed={**vbound,'bookmakerStatus':'not_disclosed','identityVerified':False,'checkedAt':'2026-11-16T04:50:00Z'}
for quotes in ([],[unnamed],[None,{},unnamed],None):
 r=C['select_price'](copy.deepcopy({**selected,'priceQuotes':quotes}),clock)
 assert r['priceInfo']==vbound and r['prices']==[1.8,2.1]
 assert r['priceQuotes'].count(vbound)==1
 assert C['select_price'](r,clock)['priceQuotes'].count(vbound)==1
for patch in ({'rowBinding':{**vbound['rowBinding'],'aId':'999'}},{'checkedAt':'2026-11-16T03:59:59Z'},{'identityVerified':False},{'phase':'opening'},{'conflict':True}):
 r=C['select_price'](copy.deepcopy({**selected,'priceInfo':{**vbound,**patch},'priceQuotes':[unnamed]}),clock)
 assert r['priceInfo']==unnamed and len(r['priceQuotes'])==1,patch
r=C['select_price'](copy.deepcopy({**selected,'prices':[2.1,1.8],'priceQuotes':[unnamed]}),clock)
assert r['priceInfo']==unnamed and len(r['priceQuotes'])==1
newer={**vbound,'checkedAt':'2026-11-16T04:55:00Z'}
r=C['select_price'](copy.deepcopy({**selected,'priceQuotes':[newer]}),clock)
assert r['priceInfo']==newer and vbound in r['priceQuotes']
print('PASS volleyball selected archive price remains available across incomplete refresh and rejects expired or mismatched selected evidence')




# Betapilive's explicit WNCAA league label must not resolve to men's NCAA.
assert C['league']('WNCAA')==C['league']("NCAA Women's Basketball")=='ncaaw'
assert C['league']("NCAA Men's Basketball")=='ncaam'
wkey='ESPN|basketball/womens-college-basketball|2027'
wurl=url.replace('/nba/','/womens-college-basketball/')
wa={**a,'source':wurl,'gender':'women'}
wb={**b,'source':wurl,'gender':'women'}
wtable={**table,'gender':'women','source':wurl,'leagueName':"NCAA Women's Basketball",'rows':[wa,wb]}
wrow={**row,'provider':'Betapilive','competition':'WNCAA','gender':'women'}
assert recover(wrow,{'tables':{wkey:wtable}},[None,None])==[wa,None]
assert recover({**wrow,'gender':'men'}, {'tables':{wkey:wtable}},[None,None])==[None,None]
assert recover(wrow,cache,[None,None])==[None,None]
assert recover({**wrow,'competition':'WNCAA Friendly'}, {'tables':{wkey:wtable}},[None,None])==[None,None]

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
  for o,v in zip(before,after):
   if not o or o==v:continue
   assert v and all(o.get(k)==v.get(k) for k in ('teamId','provider','source','seasonYear','gender','scope','basis'))
   assert not o.get('rank') or v.get('rank')
   assert not C['basketball_verified_record'](o) or C['basketball_verified_record'](v)
   assert (not o.get('rank') and v.get('rank')) or (not C['basketball_verified_record'](o) and C['basketball_verified_record'](v))
  old+=sum(bool(x and x.get('rank')) for x in before);new+=sum(bool(x and x.get('rank')) for x in after)
  old_records+=sum(C['basketball_verified_record'](x) for x in before);new_records+=sum(C['basketball_verified_record'](x) for x in after)
 preview.append({'date':day,'eligibleSides':len(rows)*2,'before':old,'proposed':new,'additional':new-old,'recordsBefore':old_records,'recordsProposed':new_records,'additionalRecords':new_records-old_records})
print('BASKETBALL_SINGLE_TEAM_RANK_PREVIEW '+json.dumps(preview),flush=True)


# Same-scope volleyball refresh preserves all previously verified columns.
keep=C['volleyball_preserve_complete_standing']
vs='https://scores24.live/en/volleyball/l-example/standings'
full={'teamId':'101','name':'Alpha Club','rank':2,'points':0,'wins':0,'losses':3,'scope':'Regular season','season':'2026/27','gender':'women','provider':'Scores24','source':vs,'checkedAt':stamp,'basis':'latest_verified_table'}
partial={**full,'rank':None,'points':None,'checkedAt':'2026-11-17T07:00:00+07:00'}
assert keep(full,partial) and not keep(partial,full)
assert not keep(full,{**full,'points':3,'checkedAt':partial['checkedAt']})
for change in ({'teamId':'999'},{'season':'2025/26'},{'scope':'Playoffs'},{'gender':'men'},{'source':'https://example.org'},{'basis':'unverified'}):
 assert not keep(full,{**partial,**change})
vbkey='Scores24|volleyball|example'
vbother={**full,'teamId':'102','name':'Beta Club','rank':3}
vbother_new={**vbother,'checkedAt':partial['checkedAt']}
vbtable={'sport':'volleyball','provider':'Scores24','gender':'women','leagueName':'Example League','source':vs,'checkedAt':partial['checkedAt'],'rows':[partial,vbother_new]}
vbrow={**base,'id':'scores24-volleyball-test','provider':'Scores24','competition':'Example League','gender':'women','a':'Alpha Club','b':'Beta Club','aId':'101','bId':'102','standings':[full,None],'sourceContexts':[{'provider':'Scores24','tableKey':vbkey,'teamIds':['101','102'],'leagueName':'Example League'}]}
assert C['apply'](copy.deepcopy(vbrow),{'tables':{vbkey:copy.deepcopy(vbtable)}},'volleyball')['standings']==[full,vbother_new]
aliasrow={**vbrow,'provider':'Betapilive','sourceContexts':[]}
assert C['apply'](copy.deepcopy(aliasrow),{'tables':{vbkey:copy.deepcopy(vbtable)}},'volleyball')['standings']==[full,vbother_new]
new={**full,'points':3,'checkedAt':partial['checkedAt']}
assert C['apply'](copy.deepcopy(vbrow),{'tables':{vbkey:{**vbtable,'rows':[new,vbother]}}},'volleyball')['standings'][0]==new
print('PASS: volleyball same-scope partial refresh preserves verified rank, points and win/loss fields')

# Equal rank does not make contradictory volleyball table rows equivalent.
unique_vb=C['volleyball_unique_standing']
assert unique_vb([full,copy.deepcopy(full)])==full
assert unique_vb([full,{**full,'aliases':['Alternate display name']}])==full
for change in ({'points':1},{'wins':1},{'losses':2},{'gender':'men'},{'scope':'Pool B'},{'season':'2025/26'},{'checkedAt':partial['checkedAt']},{'views':{'overall':{'wins':4}}},{'teamId':'999'}):
 assert unique_vb([full,{**full,**change}]) is None,change
for change in ({'points':1},{'wins':1},{'losses':2},{'gender':'men'},{'checkedAt':partial['checkedAt']}):
 conflicting={**full,**change}
 assert C['unique_record']([full,conflicting],'101','volleyball') is None,change
 ambiguous_table={**vbtable,'rows':[full,conflicting,vbother]}
 clean_alias={**aliasrow,'standings':[None,None]}
 assert C['apply'](copy.deepcopy(clean_alias),{'tables':{vbkey:copy.deepcopy(ambiguous_table)}},'volleyball')['standings']==[None,None],change
 clean_native={**vbrow,'standings':[None,None]}
 assert C['apply'](copy.deepcopy(clean_native),{'tables':{vbkey:copy.deepcopy(ambiguous_table)}},'volleyball')['standings']==[None,vbother],change
 identical_table={**vbtable,'rows':[full,copy.deepcopy(full),vbother]}
 assert C['apply'](copy.deepcopy({**aliasrow,'standings':[None,None]}),{'tables':{vbkey:identical_table}},'volleyball')['standings']==[full,vbother]
print('PASS volleyball ambiguous standings evidence rejected consistently in native and alias paths')

# Alias pairs require shared verified table provenance and explicit gender.
scope_guard=C['volleyball_pair_scope']
same_stamp={**vbother,'checkedAt':full['checkedAt']}
assert scope_guard([full,same_stamp],aliasrow)
for change in ({'scope':'Pool B'},{'season':'2025/26'},{'seasonId':'other'},{'provider':'Other'},{'source':'https://example.org'},{'gender':'men'},{'gender':None},{'basis':'unverified'},{'checkedAt':'2026-11-18T00:00:00Z'}):
 assert not scope_guard([full,{**same_stamp,**change}],aliasrow),change
 assert C['apply'](copy.deepcopy({**aliasrow,'standings':[None,None]}),{'tables':{vbkey:{**vbtable,'rows':[full,{**same_stamp,**change}]}}},'volleyball')['standings']==[None,None],change
assert not scope_guard([full,same_stamp],{**aliasrow,'gender':None})
assert C['unique_record']([None,{},full],'101','volleyball')==full
assert C['apply'](copy.deepcopy({**aliasrow,'standings':[None,None]}),{'tables':{vbkey:{**vbtable,'rows':[full,same_stamp]}}},'volleyball')['standings']==[full,same_stamp]
print('PASS volleyball alias pairs cannot combine conflicting table scopes or unknown gender')

# Volleyball alias caches may omit the official name or contain malformed
# optional entries. The official full name remains a legitimate exact alias.
valid_cache={**vbtable,'rows':[None,{}, {**full,'aliases':[]}, {**same_stamp,'aliases':None}]}
clean_alias={**aliasrow,'standings':[None,None]}
result=C['apply'](copy.deepcopy(clean_alias),{'tables':{vbkey:copy.deepcopy(valid_cache)}},'volleyball')['standings']
assert [v['teamId'] for v in result]==['101','102']
for patch in ({'checkedAt':'2099-01-01T00:00:00Z'},{'checkedAt':'invalid'},{'checkedAt':'2026-11-16T06:00:00'},{'checkedAt':None},{'teamId':'unknown'}):
 assert unique_vb([{**full,**patch}]) is None,patch
future={**full,'checkedAt':'2099-01-01T00:00:00Z'}
cache={'tables':{vbkey:{**vbtable,'rows':[future,same_stamp,None,{}]}}}
assert C['apply'](copy.deepcopy(clean_alias),copy.deepcopy(cache),'volleyball')['standings']==[None,None]
native={**vbrow,'standings':[None,None]}
assert C['apply'](copy.deepcopy(native),copy.deepcopy(cache),'volleyball')['standings']==[None,same_stamp]
print('PASS volleyball malformed alias caches and invalid observation timestamps handled without fabricated ranks')

# Native volleyball standings must bind to the original provider and league;
# same-provider aliases cannot override a different native team identity.
valid_native=C['volleyball_native_context_valid']
ctx=vbrow['sourceContexts'][0]
assert valid_native(vbrow,ctx,vbtable)
for patch in ({'teamIds':['102','101']},{'teamIds':['101']},{'teamIds':['101','101']},{'teamIds':['101','-5']},{'provider':'Other'},{'leagueName':'Other League'}):
 assert not valid_native(vbrow,{**ctx,**patch},vbtable),patch
for patch in ({'provider':'Other'},{'sport':'basketball'},{'leagueName':'Other League'},{'gender':'men'}):
 assert not valid_native(vbrow,ctx,{**vbtable,**patch}),patch
for patch in ({'sourceConflicts':['disputed']},{'kickoffConfirmed':False},{'timeValid':False},{'aId':'-1'},{'bId':'101'}):
 assert not valid_native({**vbrow,**patch},ctx,vbtable),patch
clean={**vbrow,'standings':[None,None]}
coherent={**vbtable,'rows':[full,same_stamp]}
for patch in ({'aId':'999'},{'aId':'102','bId':'101'},{'sourceConflicts':['disputed']},{'kickoffConfirmed':False}):
 assert C['apply'](copy.deepcopy({**clean,**patch}),{'tables':{vbkey:copy.deepcopy(coherent)}},'volleyball')['standings']==[None,None],patch
assert C['apply'](copy.deepcopy(clean),{'tables':{vbkey:copy.deepcopy(coherent)}},'volleyball')['standings']==[full,same_stamp]
print('PASS volleyball native table scope and alias identity rejection')

# Native ID alone is insufficient: each record must belong to this
# table's actual source and provider. The other valid side still survives.
native_record_guard=C['volleyball_native_standing_valid']
assert native_record_guard(full,clean,coherent)
for patch in ({'provider':'Other'},{'source':'https://example.org'},{'source':None},{'basis':'unverified'},{'scope':None},{'season':None},{'gender':'men'},{'gender':'mixed'}):
 bad={**full,**patch}
 assert not native_record_guard(bad,clean,coherent),patch
 actual=C['apply'](copy.deepcopy(clean),{'tables':{vbkey:{**coherent,'rows':[bad,same_stamp]}}},'volleyball')['standings']
 assert actual==[None,same_stamp],patch
assert native_record_guard({**full,'gender':None},clean,coherent)
assert C['apply'](copy.deepcopy(clean),{'tables':{vbkey:{**coherent,'rows':[{**full,'gender':None},same_stamp]}}},'volleyball')['standings']==[{**full,'gender':None},same_stamp]
print('PASS volleyball native standings reject inconsistent row provenance independently for each side')


# Do not report "team not in table" from a different league/provider or from
# a replaced native team. The correct scope still supplies check evidence.
for bad_ctx in ({**ctx,'leagueName':'Other League'},{**ctx,'teamIds':['999','102']},{**ctx,'provider':'Other'}):
 checked=C['apply'](copy.deepcopy({**clean,'sourceContexts':[bad_ctx]}),{'tables':{vbkey:copy.deepcopy(coherent)}},'volleyball')
 assert checked['rankChecks']==[None,None],bad_ctx
checked=C['apply'](copy.deepcopy(clean),{'tables':{vbkey:copy.deepcopy(coherent)}},'volleyball')
assert all(c and c['source']==vs for c in checked['rankChecks'])
print('PASS volleyball rank diagnostics require the same verified context as recovery')

# Basketball form counts only coherent completed scores and winner evidence.
basketball_final_usable=runpy.run_path(str(ROOT/'scripts/team-match-form.py'))['basketball_final_usable']
final={'status':'completed','score':['80','72'],'winner':1}
assert basketball_final_usable(final)
assert basketball_final_usable({**final,'score':[72,80],'winner':2})
assert basketball_final_usable({**final,'score':[80,80],'winner':'draw'})
for patch in ({'winner':True},{'winner':2},{'score':[None,72]},{'score':[False,72]},
              {'score':['-80','72']},{'score':['80.5','72']},{'score':'80'},
              {'score':[80,80]},{'status':'scheduled'},{'sourceConflicts':True}):
 assert not basketball_final_usable({**final,**patch}),patch
print('PASS basketball form final score and winner consistency')

# Designated home/away comes only from ordered native evidence.
BFORM=runpy.run_path(str(ROOT/'scripts/team-match-form.py'))
native_basket={'provider':'ESPN','id':'espn-basketball-123','aId':'1','bId':'2',
               'sourceContexts':[{'provider':'ESPN','teamIds':['1','2'],'feed':'basketball/nba'}]}
assert BFORM['basketball_home_away'](native_basket)==('home','away')
for change in ({'provider':'Other'},{'sourceConflicts':True},{'bId':'1'},
               {'sourceContexts':[]},{'sourceContexts':[{'provider':'ESPN','teamIds':['2','1'],'feed':'basketball/nba'}]}):
 assert BFORM['basketball_home_away']({**native_basket,**change})==(None,None)
basket_history={'A':[(80,70,'B','home'),(70,90,'C','away'),(99,90,'B',None)],
                'B':[(70,80,'A','away'),(90,99,'A',None)]}
win=BFORM['basketball_history_windows'](basket_history,['A','B'])['teams']
assert win[0]['overall']['all']['matches']==3
assert win[0]['h2h']['all']['matches']==2
assert win[0]['home']['5']['wins']==1 and win[0]['away']['5']['losses']==1
assert win[0]['home']['5']['completeWindow'] is False
assert win[0]['orientationKnownMatches']==2 and win[0]['orientationUnknownMatches']==1
assert win[1]['home']['all']['matches']==0 and win[1]['home']['all']['winPct'] is None
assert win[0]['overall']['all']['completeWindow'] is None
print('PASS basketball observed overall, H2H and designated home/away windows')

# Verified regulation quarters, halves and OT remain independent samples.
periods=BFORM['basketball_history_periods']
q={'status':'completed','score':[85,82],'winner':1,
   'periodScores':[[20,20,20,20,5],[20,20,20,20,2]],
   'halfScoreBasis':'verified_quarter_sum','halfScores':[[40,40],[40,40]]}
pa,pb=periods(q)
assert pa['OT']==(5,2) and pb['OT']==(2,5)
assert pa['Q4']==(20,20) and pa['H2']==(40,40)
h={'status':'completed','score':[80,72],'winner':1,
   'periodScores':[[40,40],[35,37]],'halfScoreBasis':'reported_halves',
   'halfScores':[[40,35],[40,37]]}
ha,hb=periods(h)
assert 'Q1' not in ha and 'OT' not in ha and ha['H2']==(40,37)
for change in ({'periodScoreConflict':True},{'halfScoreConflict':True},
               {'halfScores':[[40,40],[45,42]]},
               {'periodScoreBasis':'provider_slots_unverified_format'},
               {'periodScores':[[21,19,20,20,5],[20,20,20,19,3]]},
               {'periodScores':[[20,20,20,20,4],[20,20,20,20,2]]}):
 assert periods({**q,**change})==(None,None),change
history={'A':[(85,82,'B','home',pa),(80,72,'C','away',ha),(90,81,'B',None,None)]}
windows=BFORM['basketball_history_windows'](history,['A','B'])['teams'][0]['overall']['5']
stats=windows['periods']
assert windows['matches']==3 and stats['Q1']['observedMatches']==1
assert stats['H2']['observedMatches']==2 and stats['H2']['averagePointsAgainst']==38.5
assert stats['OT']['observedMatches']==1 and stats['OT']['winPct']==100
assert BFORM['basketball_period_summary']([])['Q1']['averagePointsFor'] is None
print('PASS basketball period score reconciliation and observed sample denominators')

# Score spread uses only observed games and reports insufficient samples.
distribution=BFORM['basketball_score_distribution']
assert distribution([])=={'min':None,'max':None,'stdDev':None,'sampleSize':0}
assert distribution([80])=={'min':80,'max':80,'stdDev':None,'sampleSize':1}
assert distribution([80,100])=={'min':80,'max':100,'stdDev':10.0,'sampleSize':2}
assert distribution([80,80])['stdDev']==0
profile=BFORM['basketball_scoring_profile']([(80,90),(100,80)])
assert profile['pointDifference']=={'min':-10,'max':20,'stdDev':15.0,'sampleSize':2}
assert windows['distribution']['pointsFor']['sampleSize']==3
assert stats['Q1']['distribution']['pointsFor']['sampleSize']==1
assert stats['Q1']['distribution']['pointsFor']['stdDev'] is None
print('PASS basketball scoring distribution and sample sizes')

# Chronological trends preserve draws as streak boundaries, not wins/losses.
trend=BFORM['basketball_recent_trend']
assert trend([])['currentStreak'] is None
series=[(80,70),(90,80),(70,90),(80,80),(100,90),(110,90)]
t=trend(series)
assert t['currentStreak']=={'result':'W','matches':2}
assert t['longestWinStreak']==2 and t['longestLossStreak']==1
assert t['recentScores'][3]['movingAverage5For'] is None
assert t['recentScores'][4]['movingAverage5For']==84.0
assert t['recentScores'][5]['movingAverage5For']==90.0
assert t['recentScores'][5]['pointDifference']==20
long=trend([(90,80)]*30)
assert long['currentStreak']['matches']==30 and len(long['recentScores'])==25
assert long['recentScores'][0]['observedIndex']==6 and long['recentScores'][0]['movingAverage5For']==90
assert trend([(80,70),(80,80)])['currentStreak']['result']=='D'
assert BFORM['basketball_history_windows'](basket_history,['A','B'])['teams'][0]['trends']['home']['currentStreak']=={'result':'W','matches':1}
print('PASS basketball streaks and chronological rolling score means')

# Canonical detail rows must preserve the evidence required by historical windows.
canonical=runpy.run_path(str(ROOT/'scripts/build-sports-details.py'))['basketball_canonical_evidence']
fields=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
native={**q,**native_basket,'source':'https://www.espn.com/nba/game/_/gameId/123',
        'checkedAt':stamp,'statusDetail':'Final/OT',
        'sourceContexts':[{'provider':'ESPN','teamIds':['1','2'],'feed':'basketball/nba',
                           'leagueSlug':'nba','seasonYear':2027,'tableKey':'ESPN|basketball/nba|2027',
                           'source':'https://www.espn.com/nba/game/_/gameId/123'}]}
record={k:v for k,v in native.items() if k not in ('sourceContexts','halfScores','halfScoreBasis')}
canonical(record,native,[native],fields)
assert BFORM['basketball_home_away'](record)==('home','away')
assert BFORM['basketball_history_season'](record)==('basketball/nba',2027)
assert periods(record)[0]['OT']==(5,2)
disputed=copy.deepcopy(record)
canonical(disputed,native,[native,{'halfScoreConflict':True}],fields)
assert disputed['halfScoreConflict'] and 'halfScores' not in disputed
assert periods(disputed)==(None,None)
alias_only={k:v for k,v in native.items() if k!='sourceContexts'}
canonical(alias_only,alias_only,[alias_only,native],fields)
assert BFORM['basketball_home_away'](alias_only)==(None,None)
season_rows={'A':[(85,82,'B','home',pa,('basketball/nba',2027)),
                  (80,72,'C','away',ha,('basketball/nba',2026)),
                  (99,90,'B','away',None,('basketball/wnba',2027))]}
season=BFORM['basketball_history_windows'](season_rows,['A','B'],('basketball/nba',2027))['teams'][0]['seasonComparison']
assert season['current']['matches']==1 and season['previous']['matches']==1
assert season['currentSplit']['home']['matches']==1 and season['currentSplit']['away']['matches']==0
assert season['previousSplit']['away']['matches']==1
assert season['current']['periods']['Q1']['observedMatches']==1
print('PASS basketball canonical evidence and same-league season splits')

# Readiness counts valid fixture bindings separately from actual sample coverage.
readiness=runpy.run_path(str(ROOT/'scripts/audit-basketball-canonical-coverage.py'))['historical_analysis_readiness']
day='2026-12-11'
fixture={'id':'fixture-1','date':day,'start':day+'T12:00:00+07:00','aId':'1','bId':'2'}
five={'matches':5,'completeWindow':True,'periods':{q:{'observedMatches':5} for q in ('Q1','Q2','Q3','Q4')}}
season_sample={'basis':'native_espn_same_league_observed_archive','feed':'basketball/nba',
               'currentYear':2027,'previousYear':2026,'current':{'matches':5},'previous':{'matches':5}}
side={'overall':{'5':five},'seasonComparison':season_sample}
entry={'ids':['1','2'],'keys':['A','B'],'start':fixture['start'],
       'basketballHistoryWindows':{'basis':'retained_completed_matches_before_fixture_bangkok_date','teams':[side,side]}}
board={'date':day,'matches':[fixture]}
forms={'matches':{'fixture-1':entry}}
counts=readiness(board,forms,day)
assert counts['historyFixturePct']==100 and counts['bothTeamsFiveMatches']==1
assert counts['bothTeamsQuarterCoverage']==1 and counts['bothTeamsSeasonComparison']==1
assert readiness(board,None,day) is None
assert readiness(board,{'matches':{}},day)['historyFixtures']==0
assert readiness({'date':day,'matches':[fixture,fixture]},forms,day)['boundFixtures']==0
assert readiness(board,{'matches':{'fixture-1':{**entry,'ids':['2','1']}}},day)['boundFixtures']==0
assert readiness(board,{'matches':{'fixture-1':{**entry,'start':'wrong'}}},day)['boundFixtures']==0
partial=copy.deepcopy(forms)
partial['matches']['fixture-1']['basketballHistoryWindows']['teams'][0]['overall']['5']['periods']['Q4']['observedMatches']=4
assert readiness(board,partial,day)['bothTeamsQuarterCoverage']==0
assert readiness({'date':day,'matches':[]},forms,day)['historyFixturePct'] is None
print('PASS basketball historical analysis readiness denominators')









# Exact reviewed CEV fixture identity, not fuzzy club or league alias.
import datetime as _dt
_cev_audit=runpy.run_path(str(ROOT/'scripts/volleyball-column-audit.py'))
_cev_recovery=runpy.run_path(str(ROOT/'scripts/volleyball-all-column-recovery.py'))
_cev_clock=_dt.datetime(2026,12,10,9,tzinfo=_dt.timezone.utc)
_cev_key='Scores24|volleyball|international-champions-league'
_cev_url='https://scores24.live/en/volleyball/l-international-champions-league/standings'
_cev_fn=C['volleyball_reviewed_cev_standings']
for mid,binding in _cev_audit['CEV_FINAL_REVIEW_BINDINGS'].items():
 if not mid.startswith('betapilive-'):continue
 target=next(v for k,v in _cev_audit['CEV_FINAL_REVIEW_BINDINGS'].items() if k.startswith('scores24-') and v[5:]==binding[5:])
 a,b,aid,bid,source,code,pool=binding
 time=_cev_recovery['CEV_DEC10_CL'][mid][2]
 r={'id':mid,'provider':'Betapilive','competition':'CEV Champions League','country':'Europe','date':'2026-12-10','a':a,'b':b,'aId':aid,'bId':bid,'source':source,'discipline':'teams','gender':'men','round':pool,'status':'scheduled','start':'2026-12-09T'+time+':00Z','checkedAt':'2026-12-09T09:00:00Z'}
 standings=[dict(full,teamId=tid,name=name,rank=i+1,points=i*3,provider='Scores24',source=_cev_url,scope=pool,season='Champions League 26/27',gender='men',checkedAt='2026-12-10T08:00:00Z') for i,(tid,name) in enumerate(zip(target[2:4],target[:2]))]
 table={'sport':'volleyball','provider':'Scores24','leagueName':'Champions League','source':_cev_url,'rows':standings}
 state={'tables':{_cev_key:table}}
 out=copy.deepcopy(r)
 assert _cev_fn(out,state,[None,None],_cev_clock)==standings,mid
 assert out['volleyballStandingContext']['officialMatchCode']==code
 assert {k:v for k,v in out.items() if k!='volleyballStandingContext'}==r
 assert _cev_fn(copy.deepcopy(r),state,[standings[0],None],_cev_clock)==standings
 assert _cev_fn(copy.deepcopy(r),state,[dict(standings[0],season='2025/26'),None],_cev_clock)[1] is None
 for patch in ({'aId':'other'},{'a':'Other'},{'start':'2026-12-09T00:00:00Z'},{'gender':'women'},{'round':'Pool Z'},{'sourceConflicts':['disputed']},{'kickoffConfirmed':False},{'status':'postponed'},{'checkedAt':'2099-01-01T00:00:00Z'},{'fieldEvidence':{'round':{'identityBasis':'exact_reviewed_cev_dec10_cl_provider_fixture','officialMatchCode':code}}}):
  bad={**r,**patch};before=copy.deepcopy(bad)
  assert _cev_fn(bad,state,[None,None],_cev_clock)==[None,None],patch
  assert bad==before
 for patch in ({'season':'2025/26'},{'source':'https://example.org'},{'gender':'women'},{'scope':'Pool Z'},{'teamId':'invalid'},{'checkedAt':'2099-01-01T00:00:00Z'}):
  bad_table={**table,'rows':[{**standings[0],**patch},standings[1]]}
  assert _cev_fn(copy.deepcopy(r),{'tables':{_cev_key:bad_table}},[None,None],_cev_clock)==[None,None],patch
# Read-only replay on the actual retained daily board and context cache.
import gzip as _gzip,json as _json
_cev_p=ROOT/'dist/sports-daily/volleyball/2026-12-10.json.gz'
if _cev_p.exists():
 doc=_json.loads(_gzip.decompress(_cev_p.read_bytes()))
 state=C['read_state']()
 results=[]
 for r in doc.get('matches',[]):
  if r.get('provider')!='Betapilive' or r.get('id') not in _cev_audit['CEV_FINAL_REVIEW_BINDINGS']:continue
  original=copy.deepcopy(r);ranks=r.get('standings') or [None,None]
  out=_cev_fn(r,state,ranks)
  assert {k:v for k,v in r.items() if k!='volleyballStandingContext'}=={k:v for k,v in original.items() if k!='volleyballStandingContext'}
  results.append({'id':r['id'],'additionalSides':sum(not a and bool(b) for a,b in zip(ranks,out)),'rank': [v.get('rank') if v else None for v in out],'points':[v.get('points') if v else None for v in out]})
 print('VOLLEYBALL_CEV_STANDINGS_PREVIEW '+_json.dumps({'fixtures':results,'additionalSides':sum(v['additionalSides'] for v in results)}))
print('PASS exact reviewed CEV current table identity and protected fixture fields')
