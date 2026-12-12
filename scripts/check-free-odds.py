"""Offline tests: no network, no real keys or costs."""
import datetime as dt, pathlib,runpy,tempfile,os
from collections import defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
now=dt.datetime(2026,12,1,0,tzinfo=dt.timezone.utc);ledger={'slots':{}}
for i in range(31*24):
 t=now+dt.timedelta(hours=i)
 assert set(M['reserve_slots'](ledger,t))=={'football','basketball','volleyball','badminton','tennis'}
 assert M['reserve_slots'](ledger,t)==[]
assert sum(len(v) for v in ledger['slots'].values())==3720
assert M['SPORTS']['tennis']=='tennis' and M['DAY_CAP']==120 and M['MONTH_CAP']==4000
assert M['reserve_slots'](ledger,now+dt.timedelta(days=31))
# A budget exhausted by other reserved slots cannot be exceeded.
limit={'slots':{'2026-12-other':['x']*4000}}
assert M['reserve_slots'](limit,now)==[]
assert not M['reserve_slots']({'slots':{'2026-12-01-other':['x']*120}},now)
row={'id':'m1','a':'Team B','b':'Team A','start':'2026-12-01T12:00:00Z','competition':'Test League'}
match={'id':'source-id','home':'Team A','away':'Team B','kickoff_utc':'2026-12-01T12:00:00Z','league':'Test League'}
idx=defaultdict(list);idx[M['identity'](row['a'],row['b'],row['start'])]=[row]
assert M['bind'](match,idx)==row
assert M['bind']({**match,'league':'Different League'},idx) is None
assert M['bind']({**match,'kickoff_utc':'2026-12-01T12:01:00Z'},idx) is None
base={'fixture_id':'source-id','phase':'prematch','ts':'2026-12-01T00:00:00Z','odds_dec':1.9,'suspended':False}
stamp=now+dt.timedelta(minutes=2)
def q(name,**extra):return M['market_row']({**base,'group_name':name,**extra},match,row,'football',stamp)
h=q('Asian Handicap',side='H',handicap='-1.5');a=q('Asian Handicap',side='A',handicap='+1.5')
assert h['selection']=='B' and a['selection']=='A' and h['line']==a['line']==1.5
assert q('Goal Line',side='O',line='2.5')['selection']=='Over'
assert q('Full Time Result',label='Team A')['selection']=='B'
assert q('Full Time Result',n2='X')['selection']=='X'
assert q('Double Chance',label='1X')['selection']=='X2'
assert q('Correct Score',label='1-0')['selection']=='0:1'
assert q('Full Time Result',label='Team A',suspended=True) is None
assert q('Full Time Result',label='Team A',fixture_id='wrong') is None
assert q('Full Time Result',label='Team A',ts='12:00') is None
assert q('1st Half Asian Handicap',side='H',handicap='-0.5') is None
assert q('Asian Handicap',side='H',handicap=None,line='To Win') is None
assert q('Alternative Asian Handicap',side='H',handicap='-1.5')['line']==h['line']
assert q('Alternative Goal Line',side='O',line='2.5')['unit']=='goals'
assert q('Alternative Goal Line',side='O',line='2.5',period='half-1') is None
assert q('Alternative Asian Handicap',side='H',handicap='-1.5',suspended=True) is None
def tq(name,**extra):return M['market_row']({**base,'group_name':name,**extra},match,row,'tennis',stamp)
assert tq('Match Handicap (Games)',side='H',handicap='-2.5')['market']=='gameHandicap'
assert tq('Total Games 2-Way',side='U',line='22.5')['unit']=='games'
assert tq('Total Games 2-Way',side='U',line='22.5',period='set-1') is None
assert tq('Correct Set Score',label='2-0') is None
assert tq('Total Games 2-Way',side='U',line='unknown') is None
for sport in ('badminton','volleyball'):
 def mq(name,**extra):return M['market_row']({**base,'group_name':name,**extra},match,row,sport,stamp)
 r=mq('Match Handicap (Points)',side='H',handicap='-3.5')
 assert r and r['market']=='handicap' and r['unit']=='points' and r['selection']=='B' and r['line']==3.5
 assert mq('Match Handicap (Points)',side='H',handicap='-3.5',period='1') is None
 assert mq('Match Handicap (Points)',side='H',handicap='unknown') is None
 assert mq('Match Correct Score',label='2-0')['selection']=='0:2'
 assert mq('Match Correct Score',label='2-0',suspended=True) is None
 assert mq('Correct Set Score',label='25-21') is None
for sport,source_league,target_league in [
 ('football','Colombia Primera A','Colombian Primera A'),
 ('football','Mexico Liga Premier A','Mexico. Liga Premier. Serie A'),
 ('basketball','Austria 2 Liga','Austria. Second League'),
 ('basketball','Poland 1st Division','Poland. 1 Liga'),
 ('volleyball','Türkiye Efeler League','Turkey. Efe League')]:
 canonical={**row,'competition':target_league}
 source={**match,'league':source_league}
 idx=M['mapping_index']([canonical],sport)
 assert M['smart_bind'](source,idx,sport)['id']=='m1'
 assert M['smart_bind']({**source,'kickoff_utc':'2026-12-01T12:01:00Z'},idx,sport) is None
 assert M['smart_bind']({**source,'away':'Different participant'},idx,sport) is None
 assert M['smart_bind'](source,M['mapping_index']([canonical,{**canonical,'id':'duplicate'}],sport),sport) is None
assert M['league_key']('Austria 1 Liga','basketball')!=M['league_key']('Austria 2 Liga','basketball')
assert M['league_key']('Mexico Liga Premier B','football')!=M['league_key']('Mexico Liga Premier A','football')

# Actual documented optional phase and market confirmation shape.
prematch={**match,'in_play':False,'group_status':{'40':{'polled_at':'2026-12-01T00:01:00Z','stale':False}}}
implicit={**base,'group_id':'40','group_name':'Full Time Result','label':'Team A'}
implicit.pop('phase')
r=M['market_row'](implicit,prematch,row,'football',stamp)
assert r and r['phase']=='source_display' and r['checkedAt']=='2026-12-01T00:01:00+00:00'
assert r['quotedAt']=='2026-12-01T00:00:00+00:00' and r['observationBasis']=='market_polled_at'
assert M['market_row'](implicit,{**prematch,'in_play':True},row,'football',stamp) is None
assert M['market_row'](implicit,{**prematch,'group_status':{'40':{'stale':True}}},row,'football',stamp) is None
assert M['market_row'](implicit,{**prematch,'group_status':{'40':{'polled_at':'2026-12-01T00:03:00Z'}}},row,'football',stamp) is None
# NBA Game grid: 'Line' and 'Total' are column labels, not numeric lines.
bb={**base,'group_id':'1453','group_name':'Game','line':'Line','side':'Team A','label':'-4.5'}
r=M['market_row'](bb,match,row,'basketball',stamp)
assert r and r['market']=='handicap' and r['line']==4.5 and r['selection']=='B'
r=M['market_row']({**bb,'line':'Total','side':'Over','label':'221.5'},match,row,'basketball',stamp)
assert r and r['market']=='totals' and r['line']==221.5 and r['selection']=='Over'
r=M['market_row']({**bb,'line':'To Win','label':''},match,row,'basketball',stamp)
assert r and r['market']=='moneyline' and r['selection']=='B'
# Explicit Winner grid marker is a conservative prospective schema extension.
# Do not infer identity from an arbitrary label or an incompatible spread.
winner={**bb,'line':'Winner','label':'','side':'Team A'}
def bw(**changes):return M['market_row']({**winner,**changes},match,row,'basketball',stamp)
assert bw()['market']=='moneyline' and bw()['selection']=='B'
assert bw(side='Team B',label='Team B')['selection']=='A'
assert bw(line='To Win',label='Team A')['selection']=='B'
for changes in ({'side':'','label':'Team A'},{'label':'Team B'},{'label':'1.5'},{'handicap':'-1.5'},{'group_name':'Unknown','group_id':'unknown'},{'period':'quarter-1'},{'suspended':True},{'fixture_id':'other'}):
 assert bw(**changes) is None,changes
assert M['market_row']({**base,'group_name':'Moneyline','side':'H','label':'Team B'},match,row,'basketball',stamp) is None
assert M['market_row']({**base,'group_name':'Moneyline','side':'H','line':'-2.5'},match,row,'basketball',stamp) is None
assert M['market_row'](winner,match,row,'volleyball',stamp) is None
print('PASS basketball explicit Winner grid, A/B orientation, conflict and market scope guards')
# A source-only basketball pair must preserve its real observation basis.
# A price change cannot be presented as a new market poll or mixed with one.
overlay={'id':'mo-basketball-test','sourceMatchId':'source-id','source':'https://moviodds.com/odds?sport=basketball','a':'Team B','b':'Team A'}
leg={**overlay,'matchId':overlay['id'],'provider':'MoviOdds','market':'moneyline','period':'match','phase':'source_display','unit':'winner','line':'','bookmaker':'bet365','checkedAt':'2026-12-01T00:01:00Z','price':1.9,'observationBasis':'market_polled_at','selection':'A'}
other={**leg,'selection':'B','price':2.1}
def overlay_pair(records):
 r=dict(overlay)
 M['supplemental_price'](r,records,'basketball')
 return r.get('priceInfo')
assert overlay_pair([leg,other])['observationBasis']=='market_polled_at'
assert overlay_pair([leg,other])['sourceMatchId']=='source-id'
assert overlay_pair([leg,{**other,'observationBasis':'last_price_change'}]) is None
old=[{**v,'observationBasis':'last_price_change','checkedAt':'2026-12-01T00:02:00Z'} for v in (leg,other)]
assert overlay_pair(old)['observationBasis']=='last_price_change'
assert overlay_pair([leg,other,*old])['checkedAt']==leg['checkedAt']
for patch in ({'sourceMatchId':'other'},{'a':'Wrong team'},{'identityVerified':False},{'source':'https://example.org'},{'provider':'Other'},{'matchId':'other'},{'unit':'points'},{'line':'2.5'},{'price':float('inf')},{'bookmaker':'unknown'}):
 assert overlay_pair([leg,{**other,**patch}]) is None,patch
assert overlay_pair([leg,other,{**other,'price':3.2}]) is None
print('PASS basketball source-only pair retains observation basis and rejects mixed or contradictory legs')

r=M['market_row']({**base,'group_name':'Winner','label':'Team A'},match,row,'volleyball',stamp)
assert r and r['market']=='moneyline'
assert M['market_row']({**base,'group_name':'Winner','label':'Team A','period':'2'},match,row,'volleyball',stamp) is None
# Explicit named live subperiod contracts; source coverage is not assumed.
for sport,scope,name,extras,market,unit in [
 ('football','half-2','half result',{'label':'Team A'},'1x2','winner'),
 ('football','half-1','half goals over/under',{'side':'O','line':'1.5'},'totals','goals'),
 ('basketball','quarter-3','quarter handicap',{'side':'H','handicap':'-2.5'},'handicap','points'),
 ('basketball','half-1','half total points',{'side':'U','line':'100.5'},'totals','points'),
 ('tennis','set-2','set total games',{'side':'O','line':'9.5'},'totals','games'),
 ('tennis','set-2-game-5','game winner',{'side':'H'},'moneyline','winner'),
 ('volleyball','set-3','set point handicap',{'side':'H','handicap':'-2.5'},'handicap','points'),
 ('badminton','game-2','game total points',{'side':'O','line':'35.5'},'totals','points')]:
 live={**base,'phase':'inplay','period':scope,'group_name':name,**extras}
 r=M['market_row'](live,match,row,sport,stamp)
 assert r and r['market']==market and r['unit']==unit and r['period']==scope+'-inplay' and r['phase']=='live', (sport,scope,r)
 assert M['market_row']({**live,'phase':'prematch'},match,row,sport,stamp) is None
 assert M['market_row']({**live,'period':'2'},match,row,sport,stamp) is None
 assert M['market_row']({**live,'group_name':'Match Winner'},match,row,sport,stamp) is None
assert M['market_row']({**base,'phase':'inplay','period':'set-3','group_name':'set winner','side':'H'},match,row,'football',stamp) is None
alternate={**row,'sourceContexts':[{'leagueName':'Alternate Name'}]}
assert M['bind']({**match,'league':'Alternate Name'},{M['identity'](row['a'],row['b'],row['start']):[alternate]})==alternate

# Smart mapping is strictly scoped, keeps orientation and rejects ambiguity.
nba={'id':'nba1','a':'Los Angeles Lakers','b':'Oklahoma City Thunder','competition':'NBA','start':'2026-12-01T12:00:00Z'}
board={'id':'source-id','home':'OKC Thunder','away':'LA Lakers','league':'National Basketball Association','kickoff_utc':'2026-12-01T12:00:20Z'}
mi=M['mapping_index']([nba],'basketball')
bound=M['smart_bind'](board,mi,'basketball')
assert bound and bound['id']=='nba1' and bound['_movioddsReversed'] is True
assert nba=={'id':'nba1','a':'Los Angeles Lakers','b':'Oklahoma City Thunder','competition':'NBA','start':'2026-12-01T12:00:00Z'}
quote=M['market_row']({**base,'group_name':'Moneyline','side':'H'},board,bound,'basketball',stamp)
assert quote and quote['selection']=='B' and quote['a']==nba['a']
assert M['smart_bind']({**board,'league':'WNBA'},mi,'basketball') is None
assert M['smart_bind']({**board,'home':'OKC Thunder Women'},mi,'basketball') is None
assert M['smart_bind']({**board,'kickoff_utc':'2026-12-01T12:01:00Z'},mi,'basketball') is None
assert M['smart_bind'](board,M['mapping_index']([nba,{**nba,'id':'duplicate','start':'2026-12-01T12:10:00Z'}],'basketball'),'basketball') is None
assert M['smart_bind']({**board,'gender':'women'},M['mapping_index']([{**nba,'gender':'men'}],'basketball'),'basketball') is None
assert M['smart_bind']({**board,'home':'Oklahoma Thunder'},mi,'basketball') is None
assert M['review_candidates']({**board,'home':'Oklahoma City Thundr','away':'Los Angeles Lakers'},[nba],'basketball')[0]['matchId']=='nba1'
assert M['complete_market_counts']([h],{'m1'})=={}
assert M['complete_market_counts']([h,a],{'m1'})=={'handicap':1}
assert M['complete_market_counts']([h,{**a,'checkedAt':'2026-12-01T00:03:00Z'}],{'m1'})=={}
assert M['complete_market_counts']([h,a,{**a,'price':2.4}],{'m1'})=={}
with tempfile.TemporaryDirectory() as t:
 dist=pathlib.Path(t)
 M['save'](dist/'sports-daily/football/2026-12-01.json.gz',{'matches':[row]})
 payload={'matches':[{**match,'quotes':[{**base,'group_name':'Full Time Result','label':'Team A'}]}]}
 result=M['import_board'](payload,'football',stamp,dist);assert result['matched']==1 and result['newRecords']==1
 archive=dist/'odds-history/football/2026-12-01.json.gz';before=archive.read_bytes()
 assert M['import_board'](payload,'football',stamp,dist).get('newRecords',0)==0
 assert archive.read_bytes()==before
 duplicate={'matches':payload['matches']*2}
 result=M['import_board'](duplicate,'football',stamp,dist)
 assert result['matched']==0 and result['unmatchedReasons']['duplicate_source_id']==2 and archive.read_bytes()==before
 records=M['read'](dist/'odds-history/football/2026-12-01.json.gz',{})['records']
 assert len(records)==1 and records[0]['quotedAt']==records[0]['checkedAt'] and records[0]['downloadedAt']!=records[0]['checkedAt'] and records[0]['provider']=='MoviOdds'
 report={'date':'2026-12-01','sports':{'football':{'matches':1,'markets':{'1x2':{'matchesWithRecordedPrices':1,'matchesWithFreshPrices':1}}}}}
 c=M['coverage'](report,dist)['football']
 assert c['marketCoverage']['1x2']['coveragePct']==100 and c['marketCoverage']['1x2']['completeCoveragePct']==0 and c['targetMet'] is False
with tempfile.TemporaryDirectory() as t:
 dist=pathlib.Path(t)
 date='2026-12-01'
 p=dist/'daily/dates'/(date+'.json.gz')
 fixture={'date':date,'players':{'a':{'name':'Player B','url':'https://example.org/b'},'b':{'name':'Player A','url':'https://example.org/a'}},'events':{'event':{'name':'Test Tennis'}},'matches':[['te-123','19:00','event','a','b','scheduled',None,None,[None,None],'','singles','Thailand']]}
 M['save'](p,fixture);before=p.read_bytes()
 existing={'matchId':'te-123','a':'https://example.org/b','b':'https://example.org/a','market':'moneyline','selection':'A','price':2,'bookmaker':'Existing','checkedAt':stamp.isoformat(),'provider':'TennisExplorer'}
 hp=dist/'odds-history/tennis'/(date+'.json.gz');M['save'](hp,{'sport':'tennis','date':date,'records':[existing]})
 tm={'id':'source-id','sport':'tennis','home':'Player A','away':'Player B','league':'Test Tennis','kickoff_utc':'2026-12-01T12:00:00Z','quotes':[{**base,'group_id':'83','group_name':'To Win Match','label':'Player A'},{**base,'group_id':'83','group_name':'To Win Match','label':'Player B'},{**base,'group_name':'Game Handicap','side':'H','handicap':'-2.5'},{**base,'group_name':'Total Games','side':'O','line':'22.5'}]}
 result=M['import_board']({'matches':[tm]},'tennis',stamp,dist)
 assert result['matched']==1 and result['newRecords']==4
 records=M['read'](hp,{})['records'];assert existing in records and p.read_bytes()==before
 new=[r for r in records if r['provider']=='MoviOdds']
 assert {r['market'] for r in new}=={'moneyline','gameHandicap','totals'}
 assert next(r for r in new if r['market']=='gameHandicap')['line']==2.5
 assert next(r for r in new if r['market']=='totals')['unit']=='games'
 assert all(r['a']=='https://example.org/b' and r['b']=='https://example.org/a' for r in new)
 assert M['import_board']({'matches':[dict(tm,league='Other')]},'tennis',stamp,dist).get('matched',0)==0
 assert M['import_board']({'matches':[dict(tm,kickoff_utc='2026-12-01T12:01:00Z')]},'tennis',stamp,dist).get('matched',0)==0
# Recovery queue must distinguish complete, stale, missing and terminal fixtures.
import copy
fixtures=[{'id':'m1','status':'scheduled','start':'2026-12-01T01:00:00Z'},
 {'id':'m2','status':'live','start':'2026-12-01T00:00:00Z'},
 {'id':'m3','status':'finished','start':'2026-12-01T00:00:00Z'},
 {'id':'m4','status':'scheduled','start':'2026-12-01T05:00:00Z'}]
history=[h,a,{**h,'matchId':'m2'}, {**h,'matchId':'m4','checkedAt':'2026-11-30T22:00:00Z'},{**a,'matchId':'m4','checkedAt':'2026-11-30T22:00:00Z'},
 {**h,'matchId':'m3','checkedAt':'2026-12-01T00:03:00Z'},{**a,'matchId':'m3','checkedAt':'2026-12-01T00:03:00Z'}]
before=copy.deepcopy((fixtures,history))
plan=M['recovery_queue'](fixtures,history,['handicap','totals'],stamp)
gap=plan['marketGaps']['handicap']
assert {k:gap[k] for k in ('missing','staleComplete','freshComplete','terminalMissing')}=={'missing':2,'staleComplete':1,'freshComplete':1,'terminalMissing':1}
assert gap['recoverableMissing']==1 and gap['unconfirmedStatusMissing']==0 and gap['targetCount']==4
assert gap['gapTo80']==2 and gap['maxIfActiveGapsRecovered']==3 and gap['activeOnlyCeilingPct']==75 and gap['gapAfterAllActiveRecovery']==1
# Partial-period quotes cannot satisfy the full-match target.
partial=[{**h,'period':'half-1-inplay'},{**a,'period':'half-1-inplay'}]
assert M['recovery_queue'](fixtures,partial,['handicap'],stamp)['marketGaps']['handicap']['missing']==4
unknown=[{'id':'m1','status':'scheduled','start':'2026-12-01T00:00:00Z'}]
g=M['recovery_queue'](unknown,[],['handicap'],stamp)['marketGaps']['handicap']
assert g['unconfirmedStatusMissing']==1 and g['recoverableMissing']==0 and g['gapAfterAllActiveRecovery']==1
empty=M['recovery_queue']([],[],['handicap'],stamp)['marketGaps']['handicap']
assert empty['activeOnlyCeilingPct'] is None and empty['targetCount'] is None
assert plan['fixtures'][0]['matchId']=='m2' and plan['fixtures'][-1]['action']=='historical_source_only'
assert plan['activeRecoveryCandidates']==3 and plan['queuedFixtures']==4
assert (fixtures,history)==before
# Compare today's mapping separately from multi-day board volume.
day=stamp.astimezone(M['TZ']).date()
other_day={**match,'id':'future','kickoff_utc':'2026-12-02T12:00:00Z'}
same_day={**match,'id':'unmatched'}
metrics=M['board_day_metrics']([match,match,same_day,other_day],{'source-id':row},{'m1':day.isoformat(),'m2':day.isoformat(),'other':'2026-12-02'},day)
assert metrics['distinctSourceIds']==2 and metrics['sameDayMatchedSourceIds']==1
assert metrics['eligibleCanonicalMatches']==2 and metrics['matchedCanonicalMatches']==1
assert metrics['sourceSameDayMappingPct']==50 and metrics['eligibleCanonicalMappingPct']==50
assert M['board_day_metrics']([],{}, {},day)['sourceSameDayMappingPct'] is None
assert M['review_order'](match,stamp)<M['review_order'](other_day,stamp)
assert M['review_order'](other_day,stamp)<M['review_order']({**match,'kickoff_utc':None},stamp)
# Exact current-day examples from retained November 28 review records.
for sport,source_name,target_name,home,away in [
 ('football','Japan J-League','Japanese J1 League','Shimizu S-Pulse','Urawa Red Diamonds'),
 ('football','Sweden Allsvenskan Qualification','Swedish Allsvenskan Pro/Rel','Varbergs BoIS FC','Ostersunds FK'),
 ('football','England League 1','EFL League One','Milton Keynes Dons','Notts County'),
 ('volleyball','Estonia Meeste Liiga','Estonia. League 1','Rakvere','EstNor/Kiili'),
 ('tennis','WTA Buenos Aires','Buenos Aires WTA','Player Alpha','Player Beta')]:
 canonical={'id':'v7','a':away,'b':home,'competition':target_name,'start':'2026-11-28T12:00:00Z'}
 source={'id':'v7-source','home':home,'away':away,'league':source_name,'kickoff_utc':canonical['start']}
 idx=M['mapping_index']([canonical],sport)
 assert M['smart_bind'](source,idx,sport)['_movioddsReversed']
 assert M['smart_bind']({**source,'kickoff_utc':'2026-11-28T12:01:00Z'},idx,sport) is None
 assert M['smart_bind']({**source,'home':'Unrelated participant'},idx,sport) is None
 assert M['smart_bind'](source,M['mapping_index']([canonical,{**canonical,'id':'ambiguous'}],sport),sport) is None
assert M['league_key']('Japan J-League 2','football')!=M['league_key']('Japanese J1 League','football')
assert M['league_key']('Swedish Allsvenskan','football')!=M['league_key']('Swedish Allsvenskan Pro/Rel','football')
assert M['league_key']('England League 2','football')!=M['league_key']('EFL League One','football')
assert M['league_key']('Estonia. League 1 Women','volleyball')!=M['league_key']('Estonia Meeste Liiga','volleyball')
assert M['league_key']('Buenos Aires challenger','tennis')!=M['league_key']('WTA Buenos Aires','tennis')
assert M['league_key']('Poland Plus Liga','volleyball')!=M['league_key']('Poland. Tauron Liga','volleyball')
# Actual review-queue examples: scope aliases to the observed sport.
examples=[
 ('basketball','Japan B League One','B.League One','Yokohama Excellence','Gifu Swoops','Yokohama Excellence','Gifu Swoops'),
 ('volleyball','Japan SV.League','Japan. SV.League','Osaka Sakai Blazers','Tokyo Great Bears','Osaka Blazers Sakai','Tokyo Great Bears'),
 ('badminton','Welsh Int','Welsh International, Singles','Tobias Kuenzi','Matthew Waring','Tobias Kuenzi','Matthew Waring'),
 ('tennis','Challenger Ankara','Ankara challenger','Thomas Faurel','Robert Guna','Thomas Faurel','Robert Guna')]
for sport,league,competition,home,away,aa,bb in examples:
 candidate={'id':'observed-test','a':aa,'b':bb,'competition':competition,'start':'2026-12-01T12:00:00Z'}
 source={'id':'source-id','home':home,'away':away,'league':league,'kickoff_utc':candidate['start']}
 bound=M['smart_bind'](source,M['mapping_index']([candidate],sport),sport)
 assert bound and bound['id']=='observed-test' and not bound['_movioddsReversed']
 assert M['smart_bind']({**source,'league':'Unrelated competition'},M['mapping_index']([candidate],sport),sport) is None
assert M['league_key']('Welsh International, Women, Singles','badminton')!=M['league_key']('Welsh Int','badminton')
assert M['league_key']('M15 Heraklion','tennis')!=M['league_key']('Hersonissos 6 challenger','tennis')
assert M['league_key']('Romania A1 Women','volleyball')!=M['league_key']('Romania A1','volleyball')
from collections import Counter
reasons=Counter()
assert M['market_row']({**base,'suspended':True},match,row,'football',stamp,reasons) is None
assert M['market_row']({**base,'ts':'unknown'},match,row,'football',stamp,reasons) is None
assert M['market_row']({**base,'group_name':'Unknown Market'},match,row,'football',stamp,reasons) is None
assert reasons=={'suspended':1,'invalid_quote_time':1,'market_or_selection_unmapped':1}
# Full name reordering never drops a token, expands initials or swaps doubles partners.
assert M['team_key']('Lee Zii Jia','badminton','test')==M['team_key']('Zii Jia Lee','badminton','test')
assert M['team_key']('Lee Z. J.','badminton','test')!=M['team_key']('Zii Jia Lee','badminton','test')
assert M['team_key']('Lee Jia / Wang Wei','badminton','test')!=M['team_key']('Lee Wei / Wang Jia','badminton','test')
assert M['team_key']('José García','tennis','test')==M['team_key']('Garcia Jose','tennis','test')
# Reconciliation must refuse many-to-one and duplicate provider identities.
rows2=[row];other={**match,'id':'different-source-id'}
valid,links,errors=M['resolve_board']([match,other],rows2,'football',{})
assert len(valid)==2 and links=={} and errors=={'source-id':'multiple_source_ids_for_fixture','different-source-id':'multiple_source_ids_for_fixture'}
# Explicit reviewed link requires both exact identity snapshots and evidence.
shifted={**match,'league':'Reviewed Alternate League','kickoff_utc':'2026-12-01T12:10:00Z'}
approval={'sport':'football','status':'approved','source':M['source_signature'](shifted),'fixture':M['fixture_signature'](row),'matchId':row['id'],'reversed':True,'reviewedBy':'test reviewer','reviewedAt':'2026-12-01T00:00:00Z','evidence':['https://example.org/source','https://example.org/fixture']}
approved={'source-id':approval}
assert M['approved_bind'](shifted,[row],approved,'football')['_movioddsMappingMode']=='reviewed_source_id'
assert M['approved_bind']({**shifted,'away':'Changed name'},[row],approved,'football') is None
assert M['approved_bind'](shifted,[{**row,'start':'2026-12-01T12:01:00Z'}],approved,'football') is None
assert M['approved_bind'](shifted,[row],{'source-id':{**approval,'evidence':[]}},'football') is None
assert M['approved_bind'](shifted,[row],approved,'basketball') is None
valid,links,errors=M['resolve_board']([shifted],[row],'football',approved)
assert links['source-id']['id']==row['id'] and errors=={}
# If a reviewed link contradicts an exact automatic link, reject both.
conflict={**approval,'source':M['source_signature'](match),'reversed':False}
assert M['resolve_board']([match],[row],'football',{'source-id':conflict})[2]['source-id']=='approval_conflicts_with_automatic'
# Import-level protection: two source IDs for the same canonical match
# cannot write either one's odds or change existing archive bytes.
with tempfile.TemporaryDirectory() as t:
 dist=pathlib.Path(t);date='2026-12-01'
 fixture=dist/'sports-daily/football'/(date+'.json.gz')
 archive=dist/'odds-history/football'/(date+'.json.gz')
 M['save'](fixture,{'matches':[row]})
 M['save'](archive,{'sport':'football','date':date,'records':[h,a]})
 before=(fixture.read_bytes(),archive.read_bytes())
 payload={'matches':[{**match,'quotes':[{**base,'group_name':'Full Time Result','label':'Team A'}]},{**other,'quotes':[{**base,'fixture_id':'different-source-id','group_name':'Full Time Result','label':'Team A'}]}]}
 result=M['import_board'](payload,'football',stamp,dist)
 assert result['matched']==0 and result['mappingPct']==0 and result['catalogCount']==2
 assert result['unmatchedReasons']['multiple_source_ids_for_fixture']==2
 assert (fixture.read_bytes(),archive.read_bytes())==before
# Reuse the same board in all five sports. No network and no primary writes.
for sport in M['SPORTS']:
 with tempfile.TemporaryDirectory() as t:
  dist=pathlib.Path(t);date='2026-12-01'
  primary=dist/('daily/dates' if sport=='tennis' else 'sports-daily/'+sport)/(date+'.json.gz')
  M['save'](primary,{'matches':[]});before=primary.read_bytes()
  source={**match,'in_play':False,'home':'River City','away':'Harbor Town','league':'Source-only league'}
  name='Full Time Result' if sport=='football' else 'To Win Match'
  source['quotes']=[{**base,'group_name':name,'side':'H'},{**base,'group_name':name,'side':'A'}]
  if sport=='football':source['quotes'].append({**base,'group_name':name,'label':'Draw'})
  payload={'matches':[source]}
  result=M['import_board'](payload,sport,stamp,dist)
  overlay=dist/'moviodds-daily'/sport/(date+'.json.gz')
  history=dist/'odds-history'/sport/(date+'.json.gz')
  rows3=M['read'](overlay,{})['matches'];r=rows3[0]
  assert result['matched']==0 and result['supplementalMatches']==1 and result['mappingPct']==0
  assert r['supplemental'] and r['id'].startswith('mo-'+sport+'-') and r['provider']=='MoviOdds'
  assert r['prices']==[1.9,1.9] and r['score']==[None,None] and r['winner'] is None
  assert primary.read_bytes()==before
  old_history=history.read_bytes()
  assert M['import_board'](payload,sport,stamp,dist)['newRecords']==0
  assert history.read_bytes()==old_history
  # Missing next board retains known fixture without falsely updating its status/time.
  M['import_board']({'matches':[]},sport,stamp+dt.timedelta(minutes=3),dist)
  retained=M['read'](overlay,{})['matches'][0]
  assert retained['status']=='unconfirmed' and retained['checkedAt']==r['checkedAt']
  assert primary.read_bytes()==before and history.read_bytes()==old_history
  if sport=='football':
   canonical={**row,'a':source['away'],'b':source['home'],'competition':source['league']}
   M['save'](primary,{'matches':[canonical]});before=primary.read_bytes()
   result=M['import_board'](payload,sport,stamp,dist)
   assert result['matched']==1 and result['supplementalMatches']==0
   assert M['read'](overlay,{})['matches']==[]
   archived=M['read'](history,{})['records']
   assert any(v['matchId']==r['id'] for v in archived)
   assert any(v['matchId']==canonical['id'] and v.get('originalSupplementalMatchId')==r['id'] for v in archived)
   assert primary.read_bytes()==before
   if sport=='football':
    before_repeat=history.read_bytes()
    assert M['import_board'](payload,sport,stamp,dist)['newRecords']==0
    assert history.read_bytes()==before_repeat
    src_rows=[v for v in archived if v['matchId']==r['id']]
    canonical_rows=[v for v in archived if v['matchId']==canonical['id']]
    assert len(src_rows)==len(canonical_rows)
    assert not M['bridge_supplemental_history'](src_rows,str(source['id']),r['id'],{**canonical,'_movioddsReversed':False},{**source,'away':'Unrelated'})
# Guard against near-duplicate fixtures with conflicting league labels and
# do not reuse a supplemental history ID if the source identity changes.
src={**match,'home':'River City','away':'Harbor Town','in_play':False}
r=M['valid_supplemental'](src,'football',stamp)
assert M['possible_duplicate'](r,M['duplicate_guard']([{**r,'id':'primary','competition':'Different league'}],'football'),'football')
assert M['supplemental_id']('football',src)!=M['supplemental_id']('football',{**src,'away':'Different Town'})
assert M['valid_supplemental']({**src,'home':'TBD'},'football',stamp) is None

# Reviewed league spelling variants are narrowly scoped. Exact sides and
# minute-level kickoff, gender and ambiguity checks remain mandatory.
for sport,source_league,canonical_league in [
 ('football','Ukraine Vyscha Liga','Ukrainian Premier League'),
 ('football','Vietnam V-League 2','Vietnam National First Class League'),
 ('football','Malaysia Super League','Malaysian Super League'),
 ('football','Egypt Division 2','Egyptian Division 2'),
 ('football','Israel Leumit Liga','Israel. Liga Leumit'),
 ('badminton','Welsh Int Women','Welsh International, Women, Singles'),
 ('volleyball','Czechia 1. Liga','Czech Republic. League 1')]:
 canonical={**row,'competition':canonical_league}
 source={**match,'league':source_league}
 index=M['mapping_index']([canonical],sport)
 assert M['smart_bind'](source,index,sport)['id']=='m1'
 assert M['smart_bind']({**source,'kickoff_utc':'2026-12-01T12:01:00Z'},index,sport) is None
 assert M['smart_bind']({**source,'away':'Unrelated participant'},index,sport) is None
 assert M['smart_bind'](source,M['mapping_index']([canonical,{**canonical,'id':'duplicate'}],sport),sport) is None
assert M['league_key']('Welsh Int Women','badminton')!=M['league_key']('Welsh Int','badminton')
assert M['league_key']('Vietnam V-League 1','football')!=M['league_key']('Vietnam V-League 2','football')
# Full-match / fresh set coverage must not count different scopes, books,
# timestamps, future or opening observations as complete current evidence.
metric=M['strict_market_metrics']
market=['handicap','correctScore']
stale_stamp=stamp+dt.timedelta(hours=2)
strict=metric([h,a],{'m1'},market,stamp)
assert strict['handicap']['recordedFullMatchCount']==1
assert strict['handicap']['freshFullMatchCount']==1
assert strict['handicap']['fullMatchGapTo80']==0
assert metric([h,a],{'m1'},market,stale_stamp)['handicap']['freshFullMatchCount']==0
assert metric([{**h,'period':'half-1-inplay'},{**a,'period':'half-1-inplay'}],{'m1'},market,stamp)['handicap']['recordedFullMatchCount']==0
assert metric([h,{**a,'bookmaker':'Other'}],{'m1'},market,stamp)['handicap']['recordedFullMatchCount']==0
assert metric([h,{**a,'checkedAt':(stamp+dt.timedelta(seconds=1)).isoformat()}],{'m1'},market,stamp)['handicap']['recordedFullMatchCount']==0
assert metric([{**h,'phase':'opening'},{**a,'phase':'opening'}],{'m1'},market,stamp)['handicap']['recordedFullMatchCount']==0
assert metric([h,a],set(),market,stamp)['handicap']['fullMatchCoveragePct'] is None
assert metric([h,a],{'m1'},market,None)=={}
cs=metric([q('Correct Score',label='1-0')],{'m1'},market,stamp)['correctScore']
assert cs['recordedFullMatchCount']==1 and cs['measurement']=='presence_only'
# Provider contribution must count distinct canonical matches, not raw
# quote counts, supplemental IDs, or one-sided/cross-provider price pairs.
contrib=M['provider_contributions']
p1=[{**h,'provider':'Provider1'},{**a,'provider':'Provider1'}]
p2=[{**h,'provider':'Provider2'},{**a,'provider':'Provider2'}]
extra=[{**r,'matchId':'m2'} for r in p1]
result=contrib(p1+p1+p2+extra,{'m1','m2'},['handicap'],stamp)
assert result['Provider1']['handicap']['completeOrPresenceMatches']==2
assert result['Provider1']['handicap']['exclusiveMatchesAmongNamedProviders']==1
assert result['Provider1']['handicap']['coveragePct']==100
assert result['Provider2']['handicap']['exclusiveMatchesAmongNamedProviders']==0
assert result['Provider2']['handicap']['coveragePct']==50
assert contrib([p1[0],p2[1]],{'m1'},['handicap'],stamp)=={}
assert contrib([{**r,'matchId':'source-only'} for r in p1],{'m1'},['handicap'],stamp)=={}
assert contrib([{**r,'period':'half-1-inplay'} for r in p1],{'m1'},['handicap'],stamp)=={}
assert contrib([{**r,'checkedAt':(stamp+dt.timedelta(seconds=1)).isoformat()} for r in p1],{'m1'},['handicap'],stamp)=={}
assert contrib(p1,{'m1'},['handicap'],stamp+dt.timedelta(hours=2))['Provider1']['handicap']['freshCompleteOrPresenceMatches']==0
assert contrib([{**r,'provider':None} for r in p1],{'m1'},['handicap'],stamp)=={}
assert contrib([{**q('Correct Score',label='1-0'),'provider':'Provider1'}],{'m1'},['correctScore'],stamp)['Provider1']['correctScore']['measurement']=='presence_only'
# Tennis compact tuples preserve their known context in the matcher.
tennis_doc={'events':{'e':{'title':'Example ITF','gender':'women'}},'players':{'a':{'name':'Player A'},'b':{'name':'Player B'}},'matches':[['te-1','12:00','e','a','b','scheduled',None,'',[],None,'singles','Thailand',None,[],[],None]]}
tr=list(M['tennis_rows'](tennis_doc,'2026-12-01'))[0]
assert tr['gender']=='women' and tr['discipline']=='singles'
# A time string without verified local basis cannot authorize a cross-source
# identity link. Repeated fixture IDs are never alternate binding candidates.
import copy
for basis in (None,'source-date-unknown-time','UTC'):
    bad=copy.deepcopy(tennis_doc);bad['matches'][0][11]=basis
    assert list(M['tennis_rows'](bad,'2026-12-01'))==[]
for clock in ('25:00','12:60',None):
    bad=copy.deepcopy(tennis_doc);bad['matches'][0][1]=clock
    assert list(M['tennis_rows'](bad,'2026-12-01'))==[]
bad=copy.deepcopy(tennis_doc);bad['matches'].append(copy.deepcopy(bad['matches'][0]))
assert list(M['tennis_rows'](bad,'2026-12-01'))==[]
bad['matches'][1][0]='te-2'
assert len(list(M['tennis_rows'](bad,'2026-12-01')))==2
assert len(tennis_doc['matches'])==1

assert not M['compatible_context']({'gender':'men'},tr)
assert not M['compatible_context']({'discipline':'doubles'},tr)
# The main runner must reserve at collection time, not at workflow startup.
runner=(ROOT/'scripts/run-github-refresh.py').read_text()
for name in ('free-odds-supplement.py','api-football-supplement.py'):
 assert runner.index("'scripts/"+name+"','--reserve'")<runner.index("'scripts/"+name+"','--collect'")
 assert runner.index("'scripts/build-odds-history.py'")<runner.index("'scripts/"+name+"','--reserve'")
workflow=(ROOT/'.github/workflows/hourly-tennis-data.yml').read_text()
assert 'python scripts/free-odds-supplement.py --reserve' not in workflow
assert 'python scripts/api-football-supplement.py --reserve' not in workflow

for name in ['free-odds-supplement.py','run-github-refresh.py','publish-github-data.py']:
 p=ROOT/'scripts'/name;compile(p.read_text(),str(p),'exec')
print('PASS: 31-day free quota, duplicate hour, caps, exact event binding, signed handicap, separate phases, archive idempotence and strict market coverage.')


# Narrow source-observed aliases; do not accept time shifts or ambiguous fixtures.
for sport,league,source_league,a,b,home,away in [
 ('football','Japanese J1 League','Japan J-League','Kyoto Sanga','Cerezo Osaka','Kyoto Sanga FC','Cerezo Osaka'),
 ('football','Japanese J1 League','Japan J-League','Vissel Kobe','JEF United Ichihara-Chiba','Vissel Kobe','JEF Utd Chiba'),
 ('basketball','Japan. B League One','Japan B League One','Saitama Broncos','Tokyo United','Saitama Broncos','Tokyo United BC'),
 ('basketball','Japan. B League One','Japan B League One','Tokushima Gambarous','Niigata Albirex BB','Tokushima Gambarous','Niigata Albirex'),
 ('basketball','Japan. B League One','Japan B League One','Tokyo Hachioji Bee Trains','Earthfriends Tokyo Z','Tokyo Hachioji Trains','Earth Friends Tokyo Z'),
 ('volleyball','Turkey. Efe League','Türkiye Efeler League','Spor Toto','Ziraat Bankası Ankara','Spor Toto SK','Ziraat Bankasi')]:
 row={'id':'scoped-1','a':a,'b':b,'competition':league,'start':'2026-11-28T12:00:00Z','gender':'men'}
 source={'home':home,'away':away,'league':source_league,'kickoff_utc':row['start'],'gender':'men'}
 idx=M['mapping_index']([row],sport)
 assert M['smart_bind'](source,idx,sport)['id']=='scoped-1'
 shifted={**source,'kickoff_utc':'2026-11-28T12:10:00Z'}
 assert M['smart_bind'](shifted,idx,sport) is None
 assert M['mapping_rejection'](shifted,idx,{},sport)=='kickoff_review_required'
 assert M['mapping_rejection']({**source,'gender':'women'},idx,{},sport)=='context_conflict'
 dup=M['mapping_index']([row,{**row,'id':'scoped-2'}],sport)
 assert M['mapping_rejection'](source,dup,{},sport)=='ambiguous_scoped_identity'
 assert M['smart_bind'](source,dup,sport) is None
 exact={**source,'home':a,'away':b,'league':'Unrelated competition'}
 ei={M['identity'](a,b,row['start']):[row]}
 assert M['mapping_rejection'](exact,idx,ei,sport)=='competition_or_context_mismatch'
 assert M['smart_bind'](exact,idx,sport) is None
print('PASS: observed scoped team aliases and conservative mapping rejection diagnostics.')

# November 29 same-kickoff examples from the private mapping review.
# These are binding regressions, not proof of current provider price availability.
for sport,league,source_league,a,b,home,away,country,gender,kickoff in [
 ('football','Czech Republic. Chance Liga','Czechia First League','Slavia Prague','Banik Ostrava','Slavia Prague','Banik Ostrava','CZ','men','2026-11-29T12:00:00Z'),
 ('football','Belgium. Jupiler League','Belgium First Division A','Sint-Truidense','Genk','Sint-Truidense','Genk','BE','men','2026-11-29T12:30:00Z'),
 ('volleyball','Austria. Bundesliga 2','Austria 2.Bundesliga','Union VV Dobling','Raiffeisen Wolfurt','Union VV Dobling','Raiffeisen VC Wolfurt','AT','men','2026-11-29T10:30:00Z'),
 ('volleyball','Austria. Bundesliga 2','Austria 2.Bundesliga','Union Leibnitz','HIB Volley','Union Leibnitz','HIB Volley Graz','AT','men','2026-11-29T13:30:00Z'),
 ('basketball','Finland. Division 1. Women','Finland Div.1 Women','Pantterit (Women)','Tapiolan Honka II (Women)','Pantterit (W)','Tapiolan Honka II (W)','FI','women','2026-11-29T12:00:00Z')]:
 row={'id':'review-fixture','a':a,'b':b,'competition':league,'start':kickoff,'country':country,'gender':gender}
 source={'home':home,'away':away,'league':source_league,'kickoff_utc':kickoff,'country':country,'gender':gender}
 idx=M['mapping_index']([row],sport)
 assert M['smart_bind'](source,idx,sport)['id']==row['id']
 assert M['smart_bind']({**source,'home':away,'away':home},idx,sport)['_movioddsReversed']
 assert M['smart_bind']({**source,'country':'unrelated'},idx,sport) is None
 assert M['smart_bind']({**source,'gender':'women' if gender=='men' else 'men'},idx,sport) is None
 assert M['smart_bind']({**source,'league':'Unrelated competition'},idx,sport) is None
 shifted=(M['instant'](kickoff)+dt.timedelta(minutes=10)).isoformat()
 assert M['smart_bind']({**source,'kickoff_utc':shifted},idx,sport) is None
 assert M['smart_bind'](source,M['mapping_index']([row,{**row,'id':'duplicate'}],sport),sport) is None
print('PASS: five observed fixture spelling variants, orientation and ambiguity/context/time rejection.')

# ISO codes and equivalent country names should not prevent an otherwise
# exact fixture match; sporting associations and different territories stay distinct.
for code,name,wrong in [('CZ','Czech Republic','Slovakia'),('BE','Belgium','Netherlands'),
 ('AT','Austria','Australia'),('FI','Finland','Sweden'),('TR','Turkey','Turkmenistan')]:
 row={'id':'country-test','a':'Team A','b':'Team B','competition':'Scoped League','start':'2026-11-29T12:00:00Z','country':code,'gender':'men','discipline':'singles'}
 source={'home':'Team A','away':'Team B','league':'Scoped League','kickoff_utc':row['start'],'country':name,'gender':'men','discipline':'singles'}
 idx=M['mapping_index']([row],'football')
 assert M['smart_bind'](source,idx,'football')['id']==row['id']
 assert M['smart_bind']({**source,'country':wrong},idx,'football') is None
 assert M['smart_bind']({**source,'gender':'women'},idx,'football') is None
 assert M['smart_bind']({**source,'discipline':'doubles'},idx,'football') is None
 assert M['smart_bind'](source,M['mapping_index']([row,{**row,'id':'duplicate'}],'football'),'football') is None
for a,b in [('England','United Kingdom'),('Scotland','England'),('China','Hong Kong'),('China','Taiwan'),('unknown-a','unknown-b'),('International','World')]:
 assert not M['compatible_context']({'country':a},{'country':b})
assert M['compatible_context']({'country':'unknown-a'},{'country':'unknown-a'})
assert M['compatible_context']({'country':'Belgium'},{})
print('PASS: exact country-code equivalence; preserve country, gender, discipline and duplicate safeguards.')

# Review-derived names; a fixed synthetic kickoff tests binding, not a live fixture time.
for sport,league,source_league,a,b,home,away,gender in [["football","Danish Superliga","Denmark Superligaen","Randers FC","AC Horsens","Randers FC","AC Horsens","men"],["football","Norwegian Eliteserien","Norway Eliteserien","Fredrikstad","Aalesund","Fredrikstad","Aalesund","men"],["football","South African Premiership","South Africa Premier","Marumo Gallants","Richards Bay FC","Marumo Gallants","Richards Bay FC","men"],["football","Indian Super League","India Super League","FC GOA","Kerala Blasters FC","FC Goa","Kerala Blasters","men"],["basketball","Albania. Superliga","Albania Superleague","Apollonia","Vllaznia Shkodra","Apolonia","Vllaznia Shkodra","men"],["basketball","International CEWL. Women","CEWL Women","Sokol Hradec Kralove (Women)","Polonia Warszawa (Women)","Sokol Hradec Kralove (W)","Polonia Warszawa (W)","women"],["tennis","Trnava challenger","Challenger Trnava","Botond Kisantal","Dominik Recek","Botond Kisantal","Dominik Recek","men"],["tennis","Trnava challenger","Challenger Trnava","John Sperle","Edison Ambarzumjan","John Sperle","Edison Ambarzumjan","men"],["tennis","Bogotá challenger","Challenger Bogota","Brandon Perez","Frazier Rengifo","Brandon Perez","Frazier Rengifo","men"],["tennis","Bogotá challenger","Challenger Bogota","Adhithya Ganesan","Andres Urrea","Adhithya Ganesan","Andres Urrea","men"],["tennis","Temuco challenger","Challenger Temuco","Ignacio Carou","Diego Fernandez Flores","Ignacio Carou","Diego Fernandez Flores","men"],["tennis","San Salvador challenger","Challenger San Salvador","Timo Legout","Luis Carlos Alvarez Valdes","Timo Legout","Luis Carlos Alvarez Valdes","men"]]:
 kickoff='2026-11-29T12:00:00Z'
 row={'id':'review-additional','a':a,'b':b,'competition':league,'start':kickoff,'gender':gender}
 source={'home':home,'away':away,'league':source_league,'kickoff_utc':kickoff,'gender':gender}
 idx=M['mapping_index']([row],sport)
 assert M['smart_bind'](source,idx,sport)['id']==row['id']
 assert M['smart_bind']({**source,'home':away,'away':home},idx,sport)['_movioddsReversed']
 assert M['smart_bind']({**source,'gender':'women' if gender=='men' else 'men'},idx,sport) is None
 assert M['smart_bind']({**source,'league':source_league+' Qual'},idx,sport) is None
 assert M['smart_bind']({**source,'kickoff_utc':'2026-11-29T12:10:00Z'},idx,sport) is None
 assert M['smart_bind'](source,M['mapping_index']([row,{**row,'id':'duplicate'}],sport),sport) is None
print('PASS: 12 additional scoped fixture examples and 72 binding assertions.')

# Explicit canonical country disambiguates a short league name without global aliases.
for code,country,league,source_league,a,b in [
 ('NL','Netherlands','Eredivisie','Netherlands Eredivisie','Fortuna Sittard','Heerenveen'),
 ('IT','Italy','Serie A','Italy Serie A','Udinese','Fiorentina'),
 ('ES','Spain','LALIGA','Spain La Liga','Valencia','Osasuna'),
 ('DE','Germany','2. Bundesliga','Germany Bundesliga II','Greuther Furth','Arminia Bielefeld')]:
 row={'id':'country-league','a':a,'b':b,'competition':league,'country':code,'gender':'men','start':'2026-11-29T12:00:00Z'}
 source={'home':a,'away':b,'league':source_league,'kickoff_utc':row['start'],'country':country,'gender':'men'}
 idx=M['mapping_index']([row],'football')
 assert M['smart_bind'](source,idx,'football')['id']==row['id']
 assert M['smart_bind']({**source,'country':''},idx,'football')['id']==row['id']
 assert M['smart_bind']({**source,'country':'Brazil'},idx,'football') is None
 assert M['smart_bind']({**source,'gender':'women'},idx,'football') is None
 assert M['smart_bind']({**source,'kickoff_utc':'2026-11-29T12:10:00Z'},idx,'football') is None
 for wrong in ('','BR','unknown'):
  assert M['smart_bind'](source,M['mapping_index']([{**row,'country':wrong}],'football'),'football') is None
 assert M['smart_bind'](source,M['mapping_index']([row,{**row,'id':'duplicate'}],'football'),'football') is None
 assert M['smart_bind'](source,M['mapping_index']([{**row,'competition':league+' Women'}],'football'),'football') is None
 assert M['smart_bind'](source,M['mapping_index']([row],'basketball'),'basketball') is None
print('PASS: four country-bound short league labels, no cross-country or ambiguous binding.')


# Nov 30 observed review-only candidates; league and women markers are scoped,
# team aliases are explicit, and time/context/uniqueness checks remain mandatory.
for i,(league,canonical_league,home,away,a,b,kickoff) in enumerate([
 ('Korea WKBL','South Korea. WKBL. Women','Woori WON (W)',"Shinhan S'Birds (W)",'Woori Bank Won (Women)','Shinhan Bank S-Birds (Women)','2026-11-30T10:00:00Z'),
 ('Türkiye TKBL Women','Turkey. TKBL. Women','Emlak Konut Gelisim (W)','Konya (W)','Emlak Konut Gelisim (Women)','Konya (Women)','2026-11-30T15:00:00Z'),
 ('Türkiye TKBL Women','Turkey. TKBL. Women','TED Ankara Kolejliler (W)','Istanbul Utku SK (W)','TED Ankara Kolejliler (Women)','Istanbul UTKU (Women)','2026-11-30T15:00:00Z'),
 ('Türkiye TKBL Women','Turkey. TKBL. Women','Fenerbahce Gelisim (W)','Burhaniye (W)','Fenerbahce Gelisim (Women)','Burhaniye (Women)','2026-11-30T15:30:00Z')]):
 r={'id':'women-'+str(i),'a':a,'b':b,'competition':canonical_league,'start':M['instant'](kickoff).astimezone(M['TZ']).isoformat(),'gender':'women'}
 m={'id':'source-'+str(i),'home':home,'away':away,'league':league,'kickoff_utc':kickoff,'gender':'women'}
 index=M['mapping_index']([r],'basketball')
 bound=M['smart_bind'](m,index,'basketball')
 assert bound and bound['id']==r['id'] and not bound['_movioddsReversed']
 assert M['smart_bind']({**m,'home':away,'away':home},index,'basketball')['_movioddsReversed']
 assert M['smart_bind']({**m,'gender':'men'},index,'basketball') is None
 assert M['smart_bind']({**m,'league':'Turkey KBSL Women'},index,'basketball') is None
 assert M['smart_bind']({**m,'home':home.replace(' (W)',' II (W)')},index,'basketball') is None
 assert M['smart_bind']({**m,'kickoff_utc':(M['instant'](kickoff)+dt.timedelta(minutes=1)).isoformat()},index,'basketball') is None
 assert M['smart_bind'](m,M['mapping_index']([r,{**r,'id':'duplicate'}],'basketball'),'basketball') is None
 assert M['smart_bind'](m,M['mapping_index']([r],'volleyball'),'volleyball') is None
assert M['team_key']('Istanbul Utku SK (W)','basketball','turkeykbslwomen')!=M['team_key']('Istanbul Utku (Women)','basketball','turkeykbslwomen')
print('PASS: four observed WKBL/TKBL candidates, exact orientation, gender/league/reserve/time guards, ambiguity and sport isolation.')


# Stale checkout preflight: no provider access or quota changes, no retries.
import subprocess
from unittest.mock import patch
sha='a'*40;remote=sha+'\trefs/heads/main\n'
assert M['reservation_head_current'](sha+'\n',remote)
for invalid in ('', 'b'*40+'\trefs/heads/main\n',sha+' refs/heads/other',remote+remote, 'short refs/heads/main'):
 assert not M['reservation_head_current'](sha,invalid)
assert not M['reservation_head_current']('short','short refs/heads/main')
g=M['reserve'].__globals__
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);ledger_path=p/'ledger.json';ticket=p/'ticket.json'
 initial={'slots':{}};ledger_path.write_text(__import__('json').dumps(initial));before=ledger_path.read_bytes()
 with patch.dict(g,{'ROOT':p,'LEDGER':ledger_path,'TICKET':ticket,'now':lambda:now,'enabled':lambda:True}),patch.dict(os.environ,{'MOVIODDS_FREE_KEY':'synthetic-test-only','RALLYBOOK_API_LIFECYCLE_JSON':'{}','GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/main'}),patch.object(subprocess,'check_output',side_effect=[sha+'\n','b'*40+'\trefs/heads/main\n']) as preflight,patch.object(subprocess,'run') as git,patch.dict(g,{'reserve_on_current_main':lambda: (_ for _ in ()).throw(M['ReservationError']('main advanced; recovery rejected',75))}):
  try:M['reserve']();raise AssertionError('Stale checkout reserved quota')
  except M['ReservationError'] as e:assert 'main advanced' in str(e) and e.exit_code==75
  assert preflight.call_count==2 and not git.called
  assert ledger_path.read_bytes()==before and not ticket.exists()
print('PASS: stale checkout preflight rejects remote mismatch before quota ledger write or ticket creation.')

# A failed push must never create a collection ticket or retry a possibly
# committed reservation. Its stable exit code distinguishes it from stale HEAD.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);ledger_path=p/'ledger.json';ticket=p/'ticket.json'
 ledger_path.write_text(__import__('json').dumps({'slots':{}}))
 calls=[]
 def reject_push(args,**kwargs):
  calls.append(args)
  if args[1]=='push':raise subprocess.CalledProcessError(1,args)
 with patch.dict(g,{'ROOT':p,'LEDGER':ledger_path,'TICKET':ticket,'now':lambda:now,'enabled':lambda:True}),patch.dict(os.environ,{'MOVIODDS_FREE_KEY':'synthetic-test-only','RALLYBOOK_API_LIFECYCLE_JSON':'{}','GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/main'}),patch.object(subprocess,'check_output',side_effect=[sha+'\n',remote]),patch.object(subprocess,'run',side_effect=reject_push):
  try:M['reserve']();raise AssertionError('Failed push unexpectedly returned')
  except M['ReservationError'] as e:assert e.exit_code==76 and 'no provider call' in str(e)
  assert not ticket.exists()
  assert sum(c[1]=='push' for c in calls)==1
print('PASS: failed quota push returns distinct exit code and never creates a request ticket.')



# Reconstruct four observed review-only candidates; no live odds are assumed.
for i,(sport,league,competition,home,away,a,b,start,gender) in enumerate([
 ('football','Algeria Division 1','Algeria. Ligue 1','USM Khenchela','ES Setif','USM Khenchela','ES Setif','2026-11-30T13:00:00Z','men'),
 ('football','Tunisia League 2','Tunisia. Ligue 2','Sfax Railways','Tataouine','Sfax Railways','Tataouine','2026-11-30T13:00:00Z','men'),
 ('volleyball','Denmark Elitedivision','Denmark. Volleyligaen','Odense Volley','ASV Aarhus','Odense','ASV Aarhus','2026-11-30T18:30:00Z','men'),
 ('volleyball','Brazil SuperLiga Women','Brazil. SuperLiga. Women','Fluminense (W)','Pinheiros (W)','Fluminense (Women)','Pinheiros (Women)','2026-11-30T21:30:00Z','women')]):
 r={'id':'observed-'+str(i),'a':a,'b':b,'competition':competition,'start':M['instant'](start).astimezone(M['TZ']).isoformat(),'gender':gender}
 m={'id':'source-'+str(i),'home':home,'away':away,'league':league,'kickoff_utc':start,'gender':gender}
 idx=M['mapping_index']([r],sport)
 assert M['smart_bind'](m,idx,sport)['id']==r['id']
 assert M['smart_bind']({**m,'home':away,'away':home},idx,sport)['_movioddsReversed']
 assert M['smart_bind']({**m,'league':league+' 2nd division'},idx,sport) is None
 assert M['smart_bind']({**m,'home':home+' II'},idx,sport) is None
 assert M['smart_bind']({**m,'gender':'women' if gender=='men' else 'men'},idx,sport) is None
 assert M['smart_bind']({**m,'kickoff_utc':(M['instant'](start)+dt.timedelta(minutes=1)).isoformat()},idx,sport) is None
 assert M['smart_bind'](m,M['mapping_index']([r,{**r,'id':'duplicate'}],sport),sport) is None
 assert M['smart_bind'](m,M['mapping_index']([r],'basketball'),'basketball') is None
assert M['league_key']('Algeria Division 2','football')!=M['league_key']('Algeria Division 1','football')
assert M['league_key']('Tunisia League 1','football')!=M['league_key']('Tunisia League 2','football')
assert M['team_key']('Fluminense (W)','volleyball','brazilsuperliga')!=M['team_key']('Fluminense (Women)','volleyball','brazilsuperliga')
assert M['team_key']('Odense Volley','volleyball','denmarkleague1')!=M['team_key']('Odense','volleyball','denmarkleague1')
print('PASS: four observed football/volleyball variants; tier, country/league, gender, reserve, time, orientation and uniqueness guards preserved.')

# Observed MoviOdds review candidates (30 Nov); official league/team references
# support only the scoped spelling variants, not approval of any price.
for league,competition,h,a,ca,cb,t in [
 ('Türkiye Super Lig','Turkish Super Lig','Besiktas','Galatasaray','Besiktas','Galatasaray','2026-11-30T18:00:00Z'),
 ('Türkiye Super Lig','Turkish Super Lig','Goztepe','Trabzonspor','Goztepe','Trabzonspor','2026-11-30T16:00:00Z'),
 ('England Premier League 2','England. Premier League 2','Blackburn U21','Arsenal U21','Blackburn Rovers U21','Arsenal U21','2026-11-30T19:00:00Z'),
 ('England Premier League 2','England. Premier League 2','Everton U21','Leeds U21','Everton U21','Leeds United U21','2026-11-30T19:00:00Z'),
 ('Denmark Superligaen','Danish Superliga','Odense BK','FC Nordsjaelland','Odense Boldklub','FC Nordsjælland','2026-11-30T18:00:00Z')]:
 r={'id':'canonical','a':ca,'b':cb,'competition':competition,'start':t,'gender':'men'}
 m={'id':'source','home':h,'away':a,'league':league,'kickoff_utc':t,'gender':'men'}
 idx=M['mapping_index']([r],'football')
 assert M['smart_bind'](m,idx,'football')['id']=='canonical'
 assert M['smart_bind']({**m,'home':a,'away':h},idx,'football')['_movioddsReversed']
 assert M['smart_bind']({**m,'league':league+' Women'},idx,'football') is None
 assert M['smart_bind']({**m,'gender':'women'},idx,'football') is None
 assert M['smart_bind']({**m,'home':h+' II'},idx,'football') is None
 assert M['smart_bind']({**m,'kickoff_utc':(M['instant'](t)+dt.timedelta(minutes=1)).isoformat()},idx,'football') is None
 assert M['smart_bind'](m,M['mapping_index']([r,{**r,'id':'duplicate'}],'football'),'football') is None
 # The observed Danish review had two provider candidates: do not select one
 # merely because it has a more familiar spelling.
 if league.startswith('Denmark'):
  duplicate={**r,'id':'beta','a':'Odense','b':'Nordsjaelland','competition':'Denmark. Superliga'}
  assert M['smart_bind'](m,M['mapping_index']([r,duplicate],'football'),'football') is None
assert M['team_key']('Blackburn U21','football','englandpremierleague2')!=M['team_key']('Blackburn Rovers','football','englandpremierleague2')
assert M['team_key']('Leeds U21','football','premierleague')!=M['team_key']('Leeds United U21','football','premierleague')
assert M['league_key']('Türkiye 1. Lig','football')!=M['league_key']('Türkiye Super Lig','football')
print('PASS scoped football league/team variants, ambiguity, orientation, tier, gender, reserve and kickoff guards')

# Reviewed exact fixture links: official QVA schedule, 1 Dec 2026.
# These links verify identity only, never odds availability or freshness.
import json
verified_path=ROOT/'data'/'moviodds-verified-links.json'
reviewed=json.loads(verified_path.read_text(encoding='utf-8'))['volleyball']
assert len(reviewed)>=13
for sid,approval in reviewed.items():
 s=approval['source'];f=approval['fixture'];gender=approval['gender']
 m={'id':sid,'home':s['home'],'away':s['away'],'league':s['league'],'kickoff_utc':s['kickoffUtc'],'gender':gender}
 r={'id':approval['matchId'],'a':f['a'],'b':f['b'],'competition':f['competition'],'start':f['startUtc'],'gender':gender}
 result=M['approved_bind'](m,[r],reviewed,'volleyball')
 assert result and result['id']==r['id'] and result['_movioddsReversed'] is False
 assert M['resolve_board']([m],[r],'volleyball',reviewed)[1][sid]['id']==r['id']
 assert M['approved_bind']({**m,'gender':'men' if gender=='women' else 'women'},[r],reviewed,'volleyball') is None
 wrong='men' if gender=='women' else 'women'
 assert M['approved_bind']({**m,'gender':''},[{**r,'gender':wrong}],reviewed,'volleyball') is None
 assert M['approved_bind']({**m,'gender':wrong},[{**r,'gender':''}],reviewed,'volleyball') is None
 assert M['approved_bind']({**m,'home':m['away'],'away':m['home']},[r],reviewed,'volleyball') is None
 assert M['approved_bind']({**m,'kickoff_utc':'2026-12-02T14:00:00Z'},[r],reviewed,'volleyball') is None
 assert M['approved_bind'](m,[r,r.copy()],reviewed,'volleyball') is None
 assert M['approved_bind'](m,[{**r,'competition':'Qatar U21'}],reviewed,'volleyball') is None
 assert not M['resolve_board']([m,m.copy()],[r],'volleyball',reviewed)[1]
print('PASS all reviewed volleyball fixture links, exact signatures, duplicate and context guards')

# Three December 5 TVF fixtures, corroborated by the existing reviewed official
# federation calendar and round notice. The reviewed link is fixture-specific.
tvf=json.loads((ROOT/'data'/'volleyball-tvf-official-fixtures-20261205.json').read_text())
tvf_rows={item['binding']['id']:item for item in tvf['fixtures']}
turkish_ids=('205114533','205114534','205114536')
for sid in turkish_ids:
 approval=reviewed[sid]; source=approval['source']; official=tvf_rows[approval['matchId']]
 r=dict(official['binding'],gender='men')
 m=dict(id=sid,home=source['home'],away=source['away'],league=source['league'],kickoff_utc=source['kickoffUtc'],gender='men')
 assert M['fixture_signature'](r)==approval['fixture']
 assert M['instant'](official['officialStart'])==M['instant'](m['kickoff_utc'])
 assert approval['evidence']==[tvf['source'],tvf['roundSource']]
 assert M['resolve_board']([m],[r],'volleyball',reviewed)[1][sid]['id']==r['id']
 assert not M['resolve_board']([m],[dict(r,start='2026-12-05T23:00:00+07:00')],'volleyball',reviewed)[1]
 assert not M['resolve_board']([m],[dict(r,sourceConflicts=['disputed'])],'volleyball',reviewed)[1]
print('PASS three exact TVF corroborated Turkish volleyball fixture links')


# Reviewed volleyball IDs must not fall back to automatic binding after
# identity drift, nor accept disputed/duplicate canonical identities.
v={'id':'v-1','a':'Alpha','b':'Beta','competition':'Example League','start':'2026-12-01T15:00:00Z','gender':'women'}
m={'id':'v-source','home':'Alpha','away':'Beta','league':'Example League','kickoff_utc':v['start'],'gender':'women'}
a={'sport':'volleyball','status':'approved','source':M['source_signature'](m),'fixture':M['fixture_signature'](v),'matchId':v['id'],'reversed':False,'reviewedBy':'test reviewer','reviewedAt':'2026-12-01T00:00:00Z','gender':'women','evidence':['https://example.org/source','https://example.org/fixture']}
assert M['resolve_board']([m],[v],'volleyball',{'v-source':a})[1]['v-source']['id']=='v-1'
assert M['resolve_board']([m],[v],'volleyball',{'v-source':{**a,'gender':'men'}})[2]['v-source']=='reviewed_link_invalid'
assert M['resolve_board']([m],[{**v,'sourceConflicts':[{'provider':'other'}]}],'volleyball',{})[2]['v-source']=='conflicting_canonical_identity'
assert M['resolve_board']([m],[v,{**v,'a':'Unrelated','b':'Other'}],'volleyball',{})[2]['v-source']=='conflicting_canonical_identity'
shift={**m,'kickoff_utc':'2026-12-01T15:00:01Z'}
assert M['approved_bind'](shift,[v],{'v-source':{**a,'source':M['source_signature'](shift)}},'volleyball') is None
assert M['resolve_board']([m],[v],'volleyball',{'v-source':{**a,'source':M['source_signature'](shift)}})[2]['v-source']=='reviewed_link_invalid'
print('PASS volleyball review quarantine, exact time, disputed and duplicate canonical identity checks')

# December 5 observed review-only pairs: country spelling and explicitly
# gendered top-tier labels, not new generic team aliases or kickoff tolerance.
cz_row=dict(id='betapilive-volleyball-6b0ac38ccdd963bcfc40fc73',a='Pribram',b='Zlin',competition='Czech Republic. Extraliga',start='2026-12-05T23:00:00+07:00',gender='men')
cz_source=dict(id='205114030',home='Pribram',away='Zlin',league='Czechia Extraliga',kickoff_utc='2026-12-05T16:00:00Z',gender='men')
dk_row=dict(id='betapilive-volleyball-6ae5fa807762417de8aa8a2d',a='Aalborg (Women)',b='Ikast KFUM (Women)',competition='Denmark. Volleyligaen. Women',start='2026-12-05T18:30:00+07:00',gender='women')
dk_source=dict(id='205584880',home='Aalborg (W)',away='Ikast KFUM (W)',league='Denmark Elitedivision Women',kickoff_utc='2026-12-05T11:30:00Z',gender='women')
for source,canonical in ((cz_source,cz_row),(dk_source,dk_row)):
 def lookup(m,rows):return M['resolve_board']([m],rows,'volleyball',{})[1].get(m['id'])
 assert lookup(source,[canonical])['id']==canonical['id']
 assert lookup(dict(source,home=source['away'],away=source['home']),[canonical])['_movioddsReversed']
 assert lookup(source,[canonical,dict(canonical,id='duplicate')]) is None
 assert lookup(source,[dict(canonical,sourceConflicts=['disputed'])]) is None
 assert lookup(source,[dict(canonical,gender='mixed')]) is None
 assert lookup(source,[dict(canonical,start=(M['instant'](canonical['start'])+dt.timedelta(minutes=5)).isoformat())]) is None
assert M['league_key']('Czechia Extraliga Women','volleyball')!=M['league_key']('Czechia Extraliga','volleyball')
assert M['league_key']('Czechia Extraliga','volleyball')!=M['league_key']('Czechia 1 Liga','volleyball')
assert M['league_key']('Denmark Elitedivision Women','volleyball')!=M['league_key']('Denmark Elitedivision','volleyball')
assert M['team_key']('Aalborg (W)','volleyball','denmarkvolleyligaen')!=M['team_key']('Aalborg (Women)','volleyball','denmarkvolleyligaen')
print('PASS Czech and Danish volleyball exact scoped league label recovery')

# Observed December 5 review-only Nordic fixtures with exact kickoff.
nordic_pairs=[
 ('205571048','Habo','Sollentuna','Sweden Eliteserien','betapilive-volleyball-6b0ac3d1cdd963bcfc40fcdf','Habo','Sollentuna','Sweden. Elitserien','2026-12-05T14:00:00Z','men'),
 ('205721832','Randaberg IL (W)','Viking TIF (W)','Norway Eliteserien Women','betapilive-volleyball-6b0a55c9cdd963bcfc402a97','Randaberg IL (Women)','Viking TIF (Women)','Norway. Eliteserien. Women','2026-12-05T13:00:00Z','women'),
 ('205583274','Puijo (W)','Arctic Volley (W)','Finland Mestaruusliiga Women','betapilive-volleyball-6b0ac2d7cdd963bcfc40fac7','Puijo (Women)','Arctic Volley (Women)','Finland. Mestaruusliiga. Women','2026-12-05T15:00:00Z','women'),
]
for sid,h,a,league,rid,home,away,competition,kickoff,gender in nordic_pairs:
 source=dict(id=sid,home=h,away=a,league=league,kickoff_utc=kickoff,gender=gender)
 canonical=dict(id=rid,a=home,b=away,competition=competition,start=kickoff,gender=gender)
 def lookup(m,rows):return M['resolve_board']([m],rows,'volleyball',{})[1].get(m['id'])
 assert lookup(source,[canonical])['id']==rid
 assert lookup(source,[canonical,dict(canonical,id='other')]) is None
 assert lookup(source,[dict(canonical,gender='mixed')]) is None
 assert lookup(source,[dict(canonical,sourceConflicts=['disputed'])]) is None
 assert lookup(source,[dict(canonical,start=(M['instant'](kickoff)+dt.timedelta(minutes=5)).isoformat())]) is None
 assert lookup(source,[dict(canonical,a=home+' II')]) is None
 assert lookup(source,[dict(canonical,competition=competition+' Cup')]) is None
assert M['league_key']('Sweden Eliteserien Women','volleyball')!=M['league_key']('Sweden Eliteserien','volleyball')
assert M['team_key']('Puijo (W)','volleyball','finlandmestaruusliiga')!=M['team_key']('Puijo (Women)','volleyball','finlandmestaruusliiga')
print('PASS Nordic volleyball scoped league recovery and exact team identity guards')

# December 5 observed fixtures: identical teams and times once the explicit
# women's suffix is normalized within each women's league only.
for sid,h,a,league,rid,home,away,competition,kickoff in (
 ('205116714','Haro Rioja (W)','CV Kiele Socuellamos (W)','Spain Superliga Women','betapilive-volleyball-6b0ac115cdd963bcfc40f66f','Haro Rioja (Women)','CV Kiele Socuellamos (Women)','Spain. SuperLiga. Women','2026-12-05T17:00:00Z'),
 ('205116715','Menorca (W)','Emeve (W)','Spain Superliga Women','betapilive-volleyball-6b0ac115cdd963bcfc40f66c','Menorca (Women)','Emeve (Women)','Spain. SuperLiga. Women','2026-12-05T18:00:00Z'),
 ('205582294','Slovan Bratislava (W)','SVK Pezinok (W)','Slovakia Extraliga Women','betapilive-volleyball-6afde8e1cdd963bcfc2ab7ca','Slovan Bratislava (Women)','SVK Pezinok (Women)','Slovakia. Extraliga. Women','2026-12-05T17:00:00Z'),
):
 source=dict(id=sid,home=h,away=a,league=league,kickoff_utc=kickoff,gender='women')
 canonical=dict(id=rid,a=home,b=away,competition=competition,start=kickoff,gender='women')
 def lookup(m,rows):return M['resolve_board']([m],rows,'volleyball',{})[1].get(m['id'])
 assert lookup(source,[canonical])['id']==rid
 assert lookup(dict(source,home=a,away=h),[canonical])['_movioddsReversed']
 assert lookup(source,[canonical,dict(canonical,id='other')]) is None
 assert lookup(source,[dict(canonical,gender='men')]) is None
 assert lookup(source,[dict(canonical,sourceConflicts=['disputed'])]) is None
 assert lookup(source,[dict(canonical,start=(M['instant'](kickoff)+dt.timedelta(minutes=5)).isoformat())]) is None
 assert lookup(source,[dict(canonical,b=away+' II')]) is None
 assert lookup(source,[dict(canonical,competition=competition.replace('. Women',''))]) is None
assert M['team_key']('Menorca (W)','volleyball','spainsuperliga')!=M['team_key']('Menorca (Women)','volleyball','spainsuperliga')
print('PASS Spanish and Slovak volleyball scoped women suffix normalization')

# Observed national cup, regional division and French women's top-tier
# matches with the same ordered teams and exact kickoff.
for sid,h,a,league,rid,home,away,competition,kickoff in (
 ('205715761','Brondby (W)','Gentofte (W)','Denmark Cup Women','betapilive-volleyball-6b0ac0a0cdd963bcfc40f560','Brondby (Women)','Gentofte (Women)','Denmark. Landspokal Cup. Women','2026-12-05T12:00:00Z'),
 ('205658240','Grun-Weiss Eimsbuttel (W)','Schweriner II (W)','Germany 2 North Women','betapilive-volleyball-6b0ac028cdd963bcfc40f46b','Grun-Weiss Eimsbuttel (Women)','Schweriner II (Women)','Germany. Bundesliga 2. North. Women','2026-12-05T15:00:00Z'),
 ('205123518','Evreux (W)','Saint Die des Vosges (W)','France Ligue A Women','betapilive-volleyball-6b0a3fcdcdd963bcfc4004be','Evreux (Women)','Saint Die Des Vosges (Women)','France. Pro A. Women','2026-12-05T18:00:00Z'),
):
 source=dict(id=sid,home=h,away=a,league=league,kickoff_utc=kickoff,gender='women')
 canonical=dict(id=rid,a=home,b=away,competition=competition,start=kickoff,gender='women')
 def lookup(m,rows):return M['resolve_board']([m],rows,'volleyball',{})[1].get(m['id'])
 assert lookup(source,[canonical])['id']==rid
 assert lookup(dict(source,home=a,away=h),[canonical])['_movioddsReversed']
 assert lookup(source,[canonical,dict(canonical,id='duplicate')]) is None
 assert lookup(source,[dict(canonical,gender='men')]) is None
 assert lookup(source,[dict(canonical,sourceConflicts=['disputed'])]) is None
 assert lookup(source,[dict(canonical,start=(M['instant'](kickoff)+dt.timedelta(minutes=5)).isoformat())]) is None
 assert lookup(source,[dict(canonical,competition=competition.replace('. Women',''))]) is None
 assert lookup(source,[dict(canonical,b=away+' II')]) is None
assert M['league_key']('Germany 2 North Women','volleyball')!=M['league_key']('Germany 2 South Women','volleyball')
assert M['league_key']('Germany 2 North Women','volleyball')!=M['league_key']('Germany 2.Bundesliga Pro Women','volleyball')
assert M['league_key']('Denmark Cup Women','volleyball')!=M['league_key']('Denmark Elitedivision Women','volleyball')
assert M['league_key']('France Ligue A Women','volleyball')!=M['league_key']('France Ligue B Women','volleyball')
print('PASS Danish, German regional and French women scoped volleyball fixture mappings')

# December 5 observed club spelling variants, exact teams after scoped aliasing.
for sid,h,a,league,rid,home,away,competition,kickoff,gender in (
 ('205116712','CV Melilla (W)','Cuesta Piedra Santa Cruz (W)','Spain Superliga Women','betapilive-volleyball-6b0ac115cdd963bcfc40f66e','CV Melilla (Women)','Cuesta Piedra Santa Crus (Women)','Spain. SuperLiga. Women','2026-12-05T15:00:00Z','women'),
 ('205548167','Stiinta Bucuresti (W)','Dinamo Bucuresti (W)','Romania A1 Women','betapilive-volleyball-6ae604a37762417de8aaa11c','CSU Stiinta Bucuresti (Women)','Dinamo Bucuresti (Women)','Romania. Divizia A1. Women','2026-12-05T14:00:00Z','women'),
 ('205571049','Hasthagen','Vingaker','Sweden Eliteserien','betapilive-volleyball-6b0ac3d1cdd963bcfc40fce2','Hasthagen IF','Vingaker','Sweden. Elitserien','2026-12-05T15:00:00Z','men'),
):
 source=dict(id=sid,home=h,away=a,league=league,kickoff_utc=kickoff,gender=gender)
 canonical=dict(id=rid,a=home,b=away,competition=competition,start=kickoff,gender=gender)
 def lookup(m,rows):return M['resolve_board']([m],rows,'volleyball',{})[1].get(m['id'])
 assert lookup(source,[canonical])['id']==rid
 assert lookup(dict(source,home=a,away=h),[canonical])['_movioddsReversed']
 assert lookup(source,[canonical,dict(canonical,id='duplicate')]) is None
 assert lookup(source,[dict(canonical,gender='mixed')]) is None
 assert lookup(source,[dict(canonical,sourceConflicts=['disputed'])]) is None
 assert lookup(source,[dict(canonical,start=(M['instant'](kickoff)+dt.timedelta(minutes=5)).isoformat())]) is None
 assert lookup(source,[dict(canonical,a=home+' II')]) is None
 assert lookup(source,[dict(canonical,competition=competition+' Cup')]) is None
assert M['team_key']('Hasthagen','volleyball','unrelated')!=M['team_key']('Hasthagen IF','volleyball','unrelated')
assert M['team_key']('Cuesta Piedra Santa Cruz Women','volleyball','unrelated')!=M['team_key']('Cuesta Piedra Santa Crus Women','volleyball','unrelated')
print('PASS scoped volleyball club spelling variants and identity guards')

# Five observed exact-time source-review candidates with scoped club labels.
for sid,h,a,league,rid,home,away,competition,kickoff in (
 ('205114962','Prostejov (W)','Ostrava (W)','Czechia Extraliga Women','betapilive-volleyball-6b0ac3a1cdd963bcfc40fc94','VK Prostejov (Women)','Ostrava (Women)','Czech Republic. Extraliga. Women','2026-12-05T16:00:00Z'),
 ('205114963','Selmy Brno (W)','Frydek-Mistek (W)','Czechia Extraliga Women','betapilive-volleyball-6b0ac3a1cdd963bcfc40fc91','Selmy Brno (Women)','TJ Sokol Frydek-Mistek (Women)','Czech Republic. Extraliga. Women','2026-12-05T16:30:00Z'),
 ('205660636','RIG Falkoping (W)','Engelholm (W)','Sweden Eliteserien Women','betapilive-volleyball-6b0ac3e5cdd963bcfc40fd1e','VBF RIG Falkoping (Women)','Engelholm (Women)','Sweden. Elitserien. Women','2026-12-05T14:00:00Z'),
 ('205660638','Linkopings VC (W)','Gislaved (W)','Sweden Eliteserien Women','betapilive-volleyball-6b0ac3e5cdd963bcfc40fd21','Linkopings (Women)','Gislaved (Women)','Sweden. Elitserien. Women','2026-12-05T16:00:00Z'),
 ('205584882','Hvidovre VK (W)','Koge (W)','Denmark Elitedivision Women','betapilive-volleyball-6ae5baaa7762417de8a9f40f','Hvidovre (Women)','Koge (Women)','Denmark. Volleyligaen. Women','2026-12-05T17:00:00Z'),
):
 source=dict(id=sid,home=h,away=a,league=league,kickoff_utc=kickoff,gender='women')
 canonical=dict(id=rid,a=home,b=away,competition=competition,start=kickoff,gender='women')
 def lookup(m,rows):return M['resolve_board']([m],rows,'volleyball',{})[1].get(m['id'])
 assert lookup(source,[canonical])['id']==rid
 assert lookup(dict(source,home=a,away=h),[canonical])['_movioddsReversed']
 assert lookup(source,[canonical,dict(canonical,id='duplicate')]) is None
 assert lookup(source,[dict(canonical,gender='men')]) is None
 assert lookup(source,[dict(canonical,sourceConflicts=['disputed'])]) is None
 assert lookup(source,[dict(canonical,start=(M['instant'](kickoff)+dt.timedelta(minutes=5)).isoformat())]) is None
 assert lookup(source,[dict(canonical,a=home+' II')]) is None
 assert lookup(source,[dict(canonical,b=away+' II')]) is None
 assert lookup(source,[dict(canonical,competition=competition+' Cup')]) is None
assert M['team_key']('Hvidovre VK Women','volleyball','unrelated')!=M['team_key']('Hvidovre Women','volleyball','unrelated')
print('PASS five scoped Czech, Swedish and Danish volleyball club mappings')

# Observed Romanian men's A1 pairs with exact kickoff and league.
for sid,h,a,rid,home,away in (
 ('205550478','Universitatea Cluj','Rapid Bucuresti','betapilive-volleyball-6afb1953cdd963bcfc2578a3','University Cluj','Rapid Bucuresti'),
 ('205550480','Unirea Dej','SCM Craiova','betapilive-volleyball-6b0065c3cdd963bcfc2f9fc5','CS Unirea Dej','SCMU Craiova'),
):
 kickoff='2026-12-05T16:00:00Z'
 source=dict(id=sid,home=h,away=a,league='Romania A1',kickoff_utc=kickoff,gender='men')
 canonical=dict(id=rid,a=home,b=away,competition='Romania. Divizia A1',start=kickoff,gender='men')
 def lookup(m,rows):return M['resolve_board']([m],rows,'volleyball',{})[1].get(m['id'])
 assert lookup(source,[canonical])['id']==rid
 assert lookup(dict(source,home=a,away=h),[canonical])['_movioddsReversed']
 assert lookup(source,[canonical,dict(canonical,id='duplicate')]) is None
 assert lookup(source,[dict(canonical,gender='women')]) is None
 assert lookup(source,[dict(canonical,sourceConflicts=['disputed'])]) is None
 assert lookup(source,[dict(canonical,start=(M['instant'](kickoff)+dt.timedelta(minutes=5)).isoformat())]) is None
 assert lookup(source,[dict(canonical,a=home+' II')]) is None
 assert lookup(source,[dict(canonical,competition='Romania. Divizia A2')]) is None
assert M['team_key']('Unirea Dej','volleyball','romaniaa1women')!=M['team_key']('CS Unirea Dej','volleyball','romaniaa1women')
assert M['team_key']('CSM Bucuresti','volleyball','romaniaa1')!=M['team_key']('Bucuresti','volleyball','romaniaa1')
print('PASS Romanian volleyball exact scoped club variants')








# Source-side diagnostics never count a rejected, old, one-sided or mismatched
# winner quote as a current complete price pair.
va=M['volleyball_quote_audit']
t=dt.datetime(2026,12,1,12,tzinfo=dt.timezone.utc)
vrow={'status':'scheduled','start':'2026-12-01T13:00:00Z'}
winner={'market':'moneyline','period':'match','unit':'winner','bookmaker':'bet365','phase':'source_display','checkedAt':'2026-12-01T11:30:00Z','observationBasis':'market_polled_at','sourceMatchId':'123','price':1.9}
a={**winner,'selection':'A'};b={**winner,'selection':'B','price':2.1}
assert va([],[],{},t,vrow)['state']=='no_source_quotes'
assert va({},[],{},t,vrow)['state']=='invalid_quote_container'
assert va([{}],[],{'suspended':1},t,vrow)['state']=='all_quotes_rejected'
assert va([{}],[{**a,'market':'totals'}],{},t,vrow)['state']=='no_accepted_winner_market'
assert va([{},{}],[a,b],{},t,vrow)['state']=='source_current_pair'
for other in ({**b,'checkedAt':'2026-12-01T11:29:59Z'},{**b,'bookmaker':'other'},{**b,'observationBasis':'last_price_change'},{**b,'sourceMatchId':'456'},{**b,'checkedAt':'2026-12-01T10:59:59Z'}):
 assert va([{},{}],[a,other],{},t,vrow)['state']=='winner_pair_incomplete_or_unconfirmed'
assert va([{},{}],[a,b],{},t,{**vrow,'status':'live'})['state']=='winner_pair_incomplete_or_unconfirmed'
live=[{**r,'period':'match-inplay','phase':'live'} for r in (a,b)]
assert va([{},{}],live,{},t,{'status':'live','start':'2026-12-01T11:00:00Z'})['state']=='source_current_pair'
assert va([{},{}],live,{},t,{'status':'live','start':'2026-12-01T11:45:00Z'})['state']=='winner_pair_incomplete_or_unconfirmed'
print('PASS volleyball matched quote diagnostics; no source quote, rejected markets, stale or incomplete pair, and live scope')

# Volleyball's rejected market layout report exposes categories only.
shape=M['volleyball_rejected_shape']
vb={'home':'Example Alpha','away':'Example Beta'}
s=shape({'group_name':'Winner','side':'H','label':'Example Alpha','line':'To Win','n2':'Example Beta','phase':'prematch'},vb)
assert s=='winner|match_or_absent|prematch|side=home_marker|label=home_name|line=towin|n2=away_name|handicap=empty'
s=shape({'group_name':'Line','side':'A','label':'-2.5','line':'Line','period':'set-1','phase':'inplay'},vb)
assert s=='line|other_period|inplay|side=away_marker|label=numeric|line=line|n2=empty|handicap=empty'
s=shape({'group_name':'private-text','label':'private-text','side':{'raw':'private-text'},'line':True},vb)
assert 'private-text' not in s and s.startswith('other_market|')
assert shape({'group_name':'Correct Set Score','label':'3-1'},vb).find('label=score')>=0
print('PASS volleyball rejected market layout audit: no raw provider values retained')

# MoviOdds sport documentation: explicit Winner and To Win grid marker.
# No generic Line/Total unit inference and no period guessing.
vrow={'id':'v-grid','a':'Team B','b':'Team A','start':'2026-12-01T12:00:00Z','competition':'Test League','status':'scheduled'}
vmatch={'id':'source-id','home':'Team A','away':'Team B','kickoff_utc':vrow['start'],'league':'Test League','group_status':{'77':{'polled_at':'2026-12-01T00:01:00Z'}}}
vstamp=dt.datetime(2026,12,1,0,2,tzinfo=dt.timezone.utc)
vq={'fixture_id':'source-id','phase':'prematch','ts':'2026-12-01T00:00:00Z','odds_dec':1.9,'suspended':False,'group_id':'77','group_name':'Winner','line':'To Win'}
def grid_vb(**kw):return M['market_row']({**vq,**kw},vmatch,vrow,'volleyball',vstamp)
a=grid_vb(side='Team B',label='');b=grid_vb(side='Team A',label='Team A')
assert a and b and a['market']==b['market']=='moneyline' and a['selection']=='A' and b['selection']=='B'
assert a['observationBasis']==b['observationBasis']=='market_polled_at'
assert M['volleyball_quote_audit']([{},{}],[a,b],{},vstamp,vrow)['state']=='source_current_pair'
for kw in ({'side':'Team A','label':'Team B'},{'side':'','label':'Team A'},{'side':'Team A','handicap':'1.5'},{'side':'Team A','period':'set-1'},{'side':'Team A','period':'1'},{'side':'Team A','line':'Set 2'},{'side':'Team A','line':'1.5'},{'side':'Team A','group_name':'Line'},{'side':'Team A','group_name':'Total'},{'side':'Team A','suspended':True},{'side':'Team A','fixture_id':'different'}):
 assert grid_vb(**kw) is None,kw
assert grid_vb(side='Team A',label='Team B',line=None) is None
print('PASS explicit volleyball winner grid; reversed A/B, market confirmation and rejection guards')

# Real categorical audit: 16 home + 16 away Winner quotes use line=Winner.
# Missing phase only inherits explicit in_play=False, not a live observation.
observed={**vq,'line':'Winner','phase':None,'label':''}
def observed_vb(side,**kw):
 return M['market_row']({**observed,'side':side,**kw},{**vmatch,'in_play':False},vrow,'volleyball',vstamp)
a=observed_vb('Team B');b=observed_vb('Team A')
assert a and b and a['selection']=='A' and b['selection']=='B'
assert M['volleyball_quote_audit']([{},{}],[a,b],{},vstamp,vrow)['state']=='source_current_pair'
assert M['market_row']({**observed,'side':'Team A'},{**vmatch,'in_play':True},vrow,'volleyball',vstamp) is None
assert M['market_row']({**observed,'side':'Team A'},vmatch,vrow,'volleyball',vstamp) is None
for kw in ({'label':'Unknown'},{'label':'Team A'},{'handicap':'2.5'},{'period':'set-1'},{'suspended':True},{'group_name':'Total'}):
 assert observed_vb('Team B',**kw) is None,kw
print('PASS observed Winner marker with explicit prematch state, both selections and scope checks')

# December 1 observed football candidates. Exact time and a unique scoped
# identity still mandatory. Examples are private retained feed observations,
# not independently verified schedules.
for home,away,a,b,league,comp,start in [
 ('Leyton Orient','Peterborough','Leyton Orient','Peterborough United','England League 1','EFL League One','2026-12-01T19:00:00Z'),
 ('Barnsley','Wycombe','Barnsley','Wycombe Wanderers','England League 1','EFL League One','2026-12-01T19:45:00Z'),
 ('Blackpool','Luton','Blackpool','Luton Town','England League 1','EFL League One','2026-12-01T19:45:00Z'),
 ('Bradford','Milton Keynes Dons','Bradford City','Milton Keynes Dons','England League 1','EFL League One','2026-12-01T19:45:00Z'),
 ('Cambridge Utd','Leicester','Cambridge United','Leicester City','England League 1','EFL League One','2026-12-01T19:45:00Z'),
 ('Huddersfield','Stevenage','Huddersfield Town','Stevenage','England League 1','EFL League One','2026-12-01T19:45:00Z'),
 ('Mansfield','Stockport','Mansfield Town','Stockport County','England League 1','EFL League One','2026-12-01T19:45:00Z'),
 ('Oxford Utd','Sheff Wed','Oxford United','Sheffield Wednesday','England League 1','EFL League One','2026-12-01T19:45:00Z'),
 ('Plymouth','Bromley','Plymouth Argyle','Bromley','England League 1','EFL League One','2026-12-01T19:45:00Z'),
 ('Reading','Doncaster','Reading','Doncaster Rovers','England League 1','EFL League One','2026-12-01T20:00:00Z'),
 ('Coventry','Ipswich','Coventry City','Ipswich Town','England Premier League','English Premier League','2026-12-01T20:00:00Z'),
 ('Crawley Town','Port Vale','Crawley Town','Port Vale','England League 2','EFL League Two','2026-12-01T19:45:00Z'),
 ('Newport County','Walsall','Newport County','Walsall','England League 2','EFL League Two','2026-12-01T19:45:00Z'),
 ('Real Oruro','ABB','Real Oruro','ABB','Bolivia Primera Division','Bolivian Liga Profesional','2026-12-01T19:00:00Z'),
 ('Real Tomayapo','Guabira','Real Tomayapo','Guabirá','Bolivia Primera Division','Bolivian Liga Profesional','2026-12-01T21:15:00Z'),
 ('Real Potosi','Universitario De Vinto','Real Potosí','Universitario de Vinto','Bolivia Primera Division','Bolivian Liga Profesional','2026-12-01T23:30:00Z')]:
 src={'home':home,'away':away,'league':league,'kickoff_utc':start}
 dst={'id':'review-case','a':a,'b':b,'competition':comp,'start':start}
 def bind_review(source,rows,sport='football'):
  return M['smart_bind'](source,M['mapping_index'](rows,sport),sport)
 assert bind_review(src,[dst]),(src,dst)
 reverse=bind_review(src,[{**dst,'a':b,'b':a}])
 assert reverse and reverse['_movioddsReversed']
 assert not bind_review(src,[dst,{**dst,'id':'collision'}])
 assert not bind_review(src,[{**dst,'competition':comp+' U21'}])
 assert not bind_review(src,[{**dst,'competition':comp+' Women'}])
 assert not bind_review(src,[{**dst,'start':(M['instant'](start)+dt.timedelta(minutes=2)).isoformat()}])
 assert not bind_review({**src,'country':'England'},[{**dst,'country':'Brazil'}])
print('PASS 16 retained football review cases, strict league scopes, venue orientation, duplicate and context guards')

# December 2 retained unique same-kickoff football cases.
for src,dst in [[{"home":"Quy Nhon United","away":"Becamex HCMC","league":"Vietnam V-League 2","kickoff_utc":"2026-12-02T11:00:00Z"},{"id":"betapilive-football-6af0602fcdd963bcfc12af58","a":"Quy Nhon United","b":"Becamex Ho Chi Minh City","competition":"Vietnam. V-League. Division 2","start":"2026-12-02T18:00:00+07:00"}],[{"home":"Shkendija Tetovo","away":"Aresimi 1973","league":"North Macedonia First League","kickoff_utc":"2026-12-02T11:00:00Z"},{"id":"betapilive-football-6b06af44cdd963bcfc399e3e","a":"Skendija","b":"Arsimi","competition":"Republic of North Macedonia. First League","start":"2026-12-02T18:00:00+07:00"}],[{"home":"Neftchi Baku","away":"FC Shafa","league":"Azerbaijan Cup","kickoff_utc":"2026-12-02T12:00:00Z"},{"id":"betapilive-football-6b06a85acdd963bcfc399240","a":"Neftchi Baku","b":"Shafa Baku","competition":"Azerbaijan Cup","start":"2026-12-02T19:00:00+07:00"}],[{"home":"FK Zemun","away":"Radnicki Nis","league":"Serbia Cup","kickoff_utc":"2026-12-02T12:00:00Z"},{"id":"betapilive-football-6b06af62cdd963bcfc399e93","a":"Zemun","b":"Radnicki Nis","competition":"Serbian Cup","start":"2026-12-02T19:00:00+07:00"}],[{"home":"FK Qabala","away":"FK Sahdag Qusar","league":"Azerbaijan Cup","kickoff_utc":"2026-12-02T12:00:00Z"},{"id":"betapilive-football-6b06a85acdd963bcfc399243","a":"Gabala","b":"Shahdag Qusar","competition":"Azerbaijan Cup","start":"2026-12-02T19:00:00+07:00"}],[{"home":"Vardar Skopje","away":"KF Bashkimi","league":"North Macedonia First League","kickoff_utc":"2026-12-02T12:00:00Z"},{"id":"betapilive-football-6b06af44cdd963bcfc399e42","a":"Vardar","b":"Bashkimi Kumanovo","competition":"Republic of North Macedonia. First League","start":"2026-12-02T19:00:00+07:00"}],[{"home":"FK Cukaricki","away":"Javor Ivanjica","league":"Serbia Cup","kickoff_utc":"2026-12-02T14:30:00Z"},{"id":"betapilive-football-6b06af62cdd963bcfc399e91","a":"Cukaricki","b":"Javor Ivanjica","competition":"Serbian Cup","start":"2026-12-02T21:30:00+07:00"}],[{"home":"FK Macva Sabac","away":"FK Novi Pazar","league":"Serbia Cup","kickoff_utc":"2026-12-02T14:30:00Z"},{"id":"betapilive-football-6b06af62cdd963bcfc399e90","a":"Macva Sabac","b":"Novi Pazar","competition":"Serbian Cup","start":"2026-12-02T21:30:00+07:00"}],[{"home":"FK Radnik Surdulica","away":"FK Graficar Beograd","league":"Serbia Cup","kickoff_utc":"2026-12-02T14:30:00Z"},{"id":"betapilive-football-6b06af62cdd963bcfc399e92","a":"Radnik Surdulica","b":"Graficar Beograd","competition":"Serbian Cup","start":"2026-12-02T21:30:00+07:00"}],[{"home":"FK Teleoptik Zemun","away":"Partizan Belgrade","league":"Serbia Cup","kickoff_utc":"2026-12-02T15:00:00Z"},{"id":"betapilive-football-6b06af62cdd963bcfc399e85","a":"Teleoptik","b":"Partizan Belgrade","competition":"Serbian Cup","start":"2026-12-02T22:00:00+07:00"}],[{"home":"Ganjabasar FK","away":"Shamakhi FK","league":"Azerbaijan Cup","kickoff_utc":"2026-12-02T15:00:00Z"},{"id":"betapilive-football-6af07969cdd963bcfc12dffe","a":"Ganjabasar","b":"Shamakhi","competition":"Azerbaijan Cup","start":"2026-12-02T22:00:00+07:00"}],[{"home":"Sumgayit","away":"FK Qarabag","league":"Azerbaijan Cup","kickoff_utc":"2026-12-02T15:00:00Z"},{"id":"betapilive-football-6af05609cdd963bcfc129aeb","a":"Sumqayit","b":"Qarabag","competition":"Azerbaijan Cup","start":"2026-12-02T22:00:00+07:00"}],[{"home":"Hull","away":"Nottm Forest","league":"England Premier League","kickoff_utc":"2026-12-02T19:30:00Z"},{"id":"espn-football-401879220","a":"Hull City","b":"Nottingham Forest","competition":"English Premier League","start":"2026-12-02T19:30Z"}],[{"home":"Man City","away":"Leeds","league":"England Premier League","kickoff_utc":"2026-12-02T19:30:00Z"},{"id":"espn-football-401879218","a":"Manchester City","b":"Leeds United","competition":"English Premier League","start":"2026-12-02T19:30Z"}],[{"home":"Dundee","away":"Celtic","league":"Scotland Premiership","kickoff_utc":"2026-12-02T19:45:00Z"},{"id":"espn-football-401878326","a":"Dundee","b":"Celtic","competition":"SPFL Premiership","start":"2026-12-02T19:45Z"}],[{"home":"Falkirk","away":"Motherwell","league":"Scotland Premiership","kickoff_utc":"2026-12-02T19:45:00Z"},{"id":"espn-football-401878325","a":"Falkirk","b":"Motherwell","competition":"SPFL Premiership","start":"2026-12-02T19:45Z"}],[{"home":"Kilmarnock","away":"Hibernian","league":"Scotland Premiership","kickoff_utc":"2026-12-02T19:45:00Z"},{"id":"espn-football-401878323","a":"Kilmarnock","b":"Hibernian","competition":"SPFL Premiership","start":"2026-12-02T19:45Z"}],[{"home":"Rangers","away":"Dundee Utd","league":"Scotland Premiership","kickoff_utc":"2026-12-02T19:45:00Z"},{"id":"espn-football-401878322","a":"Rangers","b":"Dundee United","competition":"SPFL Premiership","start":"2026-12-02T19:45Z"}],[{"home":"St Johnstone","away":"St Mirren","league":"Scotland Premiership","kickoff_utc":"2026-12-02T19:45:00Z"},{"id":"espn-football-401878321","a":"St Johnstone","b":"St Mirren","competition":"SPFL Premiership","start":"2026-12-02T19:45Z"}],[{"home":"Athletico Paranaense","away":"Sao Paulo","league":"Brazil Serie A","kickoff_utc":"2026-12-03T00:30:00Z"},{"id":"espn-football-401841338","a":"Athletico-PR","b":"São Paulo","competition":"Brazil Serie A","start":"2026-12-03T00:30Z"}],[{"home":"Bahia","away":"Atletico Mineiro","league":"Brazil Serie A","kickoff_utc":"2026-12-03T00:30:00Z"},{"id":"espn-football-401841339","a":"Bahia","b":"Atlético-MG","competition":"Brazil Serie A","start":"2026-12-03T00:30Z"}],[{"home":"Bragantino","away":"Fluminense","league":"Brazil Serie A","kickoff_utc":"2026-12-03T00:30:00Z"},{"id":"espn-football-401841344","a":"Red Bull Bragantino","b":"Fluminense","competition":"Brazil Serie A","start":"2026-12-03T00:30Z"}]]:
 def bind_dec2(source, rows):
  return M['smart_bind'](source,M['mapping_index'](rows,'football'),'football')
 assert bind_dec2(src,[dst]), (src,dst)
 assert bind_dec2(src,[{**dst,'a':dst['b'],'b':dst['a']}])['_movioddsReversed']
 assert not bind_dec2(src,[dst,{**dst,'id':'duplicate'}])
 assert not bind_dec2(src,[{**dst,'competition':dst['competition']+' U21'}])
 assert not bind_dec2(src,[{**dst,'competition':dst['competition']+' Women'}])
 assert not bind_dec2(src,[{**dst,'start':(M['instant'](dst['start'])+dt.timedelta(minutes=2)).isoformat()}])
print('PASS December 2 scoped football identity cases and ambiguity guards')

# Football coverage audit: supplemental is not canonical; every row counted.
audit=M['football_mapping_audit']([
 {'league':'A','state':'matched'},
 {'league':'A','state':'supplemental','reason':'missing'},
 {'league':'B','state':'review_only','mappingDiagnostic':'ambiguous'},
 {'league':'B','state':'unmatched','mappingDiagnostic':'ambiguous'},
 {'league':'B','state':'matched'}])
assert audit['total']==5 and audit['canonicalPct']==40.0
assert audit['canonicalOrSupplementalPct']==60.0
assert audit['targetCanonicalCount']==4 and audit['gapTo80Pct']==2
assert audit['unresolvedReasons']=={'missing':1,'ambiguous':2}
assert audit['leagues'][0]['league']=='B'
assert sum(x['total'] for x in audit['leagues'])==5
empty=M['football_mapping_audit']([])
assert empty['canonicalPct'] is None and empty['gapTo80Pct']==0
assert M['football_mapping_audit']([{'state':'matched'}])['gapTo80Pct']==0
print('PASS football coverage audit denominators, priority and empty board')

# Retained AFC cases: seven unique fixtures, three ambiguous pairs.
for src,rows in [[{"home":"Viettel FC","away":"Persib Bandung","league":"AFC Champions League Two","kickoff_utc":"2026-12-02T10:00:00Z"},[{"id":"betapilive-football-6b06919fcdd963bcfc397016","a":"Viettel","b":"Persib Bandung","competition":"AFC Champions League 2","start":"2026-12-02T17:00:00+07:00"},{"id":"espn-football-401912739","a":"The Cong-Viettel FC","b":"Persib Bandung","competition":"AFC Champions League Two, Group E","start":"2026-12-02T10:00Z"}]],[{"home":"Jeonbuk Motors","away":"Gamba Osaka","league":"AFC Champions League Elite","kickoff_utc":"2026-12-02T10:00:00Z"},[{"id":"espn-football-401912592","a":"Jeonbuk Hyundai Motors","b":"Gamba Osaka","competition":"AFC Champions League Elite, East Region","start":"2026-12-02T10:00Z"}]],[{"home":"FC Seoul","away":"Melbourne Victory","league":"AFC Champions League Two","kickoff_utc":"2026-12-02T10:00:00Z"},[{"id":"espn-football-401912738","a":"FC Seoul","b":"Melbourne Victory","competition":"AFC Champions League Two, Group E","start":"2026-12-02T10:00Z"},{"id":"betapilive-football-6adc3e7f7762417de8989e51","a":"Seoul","b":"Melbourne Victory","competition":"AFC Champions League 2","start":"2026-12-02T17:00:00+07:00"}]],[{"home":"Port FC","away":"Kashima Antlers","league":"AFC Champions League Elite","kickoff_utc":"2026-12-02T12:15:00Z"},[{"id":"espn-football-401912591","a":"Port FC","b":"Kashima Antlers","competition":"AFC Champions League Elite, East Region","start":"2026-12-02T12:15Z"},{"id":"betapilive-football-6b06a0a9cdd963bcfc39864f","a":"Port","b":"Kashima Antlers","competition":"AFC Champions League Elite - League stage","start":"2026-12-02T19:15:00+07:00"}]],[{"home":"Adelaide United","away":"BG Pathum United","league":"AFC Champions League Two","kickoff_utc":"2026-12-03T10:00:00Z"},[{"id":"espn-football-401912736","a":"Adelaide United FC","b":"BG Pathum United","competition":"AFC Champions League Two, Group F","start":"2026-12-03T10:00Z"}]],[{"home":"Shanghai Shenhua","away":"Svay Rieng FC","league":"AFC Champions League Two","kickoff_utc":"2026-12-03T10:00:00Z"},[{"id":"espn-football-401912734","a":"Shanghai Shenhua FC","b":"PKR Svay Rieng","competition":"AFC Champions League Two, Group G","start":"2026-12-03T10:00Z"}]],[{"home":"Lion City Sailors FC","away":"Tai Po","league":"AFC Champions League Two","kickoff_utc":"2026-12-03T10:00:00Z"},[{"id":"espn-football-401912737","a":"Lion City Sailors FC","b":"Tai Po FC","competition":"AFC Champions League Two, Group F","start":"2026-12-03T10:00Z"}]],[{"home":"Machida Zelvia","away":"Tampines Rovers FC","league":"AFC Champions League Two","kickoff_utc":"2026-12-03T10:00:00Z"},[{"id":"espn-football-401912735","a":"Machida Zelvia","b":"Tampines Rovers FC","competition":"AFC Champions League Two, Group G","start":"2026-12-03T10:00Z"}]],[{"home":"Phnom Penh Crown","away":"Gangwon FC","league":"AFC Champions League Two","kickoff_utc":"2026-12-03T12:15:00Z"},[{"id":"espn-football-401912732","a":"Phnom Penh Crown FC","b":"Gangwon FC","competition":"AFC Champions League Two, Group H","start":"2026-12-03T12:15Z"}]],[{"home":"Kitchee","away":"Kuching City FC","league":"AFC Champions League Two","kickoff_utc":"2026-12-03T12:15:00Z"},[{"id":"espn-football-401912733","a":"Kitchee SC","b":"Kuching City","competition":"AFC Champions League Two, Group H","start":"2026-12-03T12:15Z"}]]]:
 def afc_bind(s,rs):return M['smart_bind'](s,M['mapping_index'](rs,'football'),'football')
 if len(rows)>1:
  assert afc_bind(src,rows) is None,(src,rows)
  continue
 dst=rows[0]
 assert afc_bind(src,rows),(src,rows)
 assert afc_bind(src,[{**dst,'a':dst['b'],'b':dst['a']}])['_movioddsReversed']
 assert not afc_bind(src,[{**dst,'competition':dst['competition']+' Women'}])
 assert not afc_bind(src,[{**dst,'competition':dst['competition']+' U21'}])
 assert not afc_bind(src,[{**dst,'start':(M['instant'](dst['start'])+dt.timedelta(minutes=2)).isoformat()}])
 assert not afc_bind(src,[dst,{**dst,'id':'duplicate'}])
 assert not afc_bind({**src,'league':'AFC Champions League Elite' if src['league'].endswith('Two') else 'AFC Champions League Two'},rows)
print('PASS retained AFC parent scopes and ambiguity guards')

# Retained competition stage cases: unique fixtures bind; duplicates do not.
for home,away,league,kickoff,candidates in [["America de Cali","Millonarios","Colombia Primera A","2026-12-02T01:30:00Z",[["espn-football-401936046","América de Cali","Millonarios","Colombian Primera A, Semifinals","2026-12-02T01:30Z"]]],["Bayer Leverkusen","RB Leipzig","Germany DFB Pokal","2026-12-02T17:00:00Z",[["espn-football-401932936","Bayer Leverkusen","RB Leipzig","German Cup, Round of 16","2026-12-02T17:00Z"],["scores24-football-ts_jw2r09h5l0xwrz8","Bayer 04 Leverkusen","RB Leipzig","DFB Pokal","2026-12-02T17:00:00.000000Z"],["betapilive-football-6ae85c677762417de8ae7ff5","Bayer 04 Leverkusen","RasenBallsport Leipzig","Germany DFB Pokal","2026-12-03T00:00:00+07:00"]]],["Kaiserslautern","SC Freiburg","Germany DFB Pokal","2026-12-02T17:00:00Z",[["espn-football-401932917","Kaiserslautern","SC Freiburg","German Cup, Round of 16","2026-12-02T17:00Z"],["betapilive-football-6aeb5231cdd963bcfc07b4e5","1. Kaiserslautern","Freiburg","Germany DFB Pokal","2026-12-03T00:00:00+07:00"],["scores24-football-ts_318q66h8ogvoqo9","Kaiserslautern","Freiburg","DFB Pokal","2026-12-02T17:00:00.000000Z"]]],["AD Ceuta","Cadiz","Spain Copa del Rey","2026-12-02T17:30:00Z",[["betapilive-football-6b0512c4cdd963bcfc374fdc","AD Ceuta","Cadiz","Spain Copa del Rey","2026-12-03T00:30:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a55","AD Ceuta","Cadiz","Spain Copa del Rey","2026-12-03T00:30:00+07:00"],["espn-football-401936412","Ceuta","Cádiz","Copa del Rey, Second Round","2026-12-02T17:30Z"]]],["Heerenveen","De Treffers","Netherlands Cup","2026-12-02T17:45:00Z",[["espn-football-401932563","Heerenveen","De Treffers","KNVB Beker, Second Round","2026-12-02T17:45Z"]]],["Portugalete","Deportivo A Coruna","Spain Copa del Rey","2026-12-02T18:00:00Z",[["betapilive-football-6b0512c1cdd963bcfc374fa3","Club Portugalete","Deportivo de A Coruna","Spain Copa del Rey","2026-12-03T01:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a4a","Club Portugalete","Deportivo de A Coruna","Spain Copa del Rey","2026-12-03T01:00:00+07:00"],["espn-football-401936415","Portugalete","Deportivo","Copa del Rey, Second Round","2026-12-02T18:00Z"]]],["UE Sant Andreu","Eibar","Spain Copa del Rey","2026-12-02T18:00:00Z",[["espn-football-401936423","Sant Andreu","Eibar","Copa del Rey, Second Round","2026-12-02T18:00Z"]]],["Almeria","Granada","Spain Copa del Rey","2026-12-02T19:00:00Z",[["espn-football-401936425","Almería","Granada","Copa del Rey, Second Round","2026-12-02T19:00Z"],["betapilive-football-6b0512c2cdd963bcfc374fb2","UD Almeria","Granada","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a4c","UD Almeria","Granada","Spain Copa del Rey","2026-12-03T02:00:00+07:00"]]],["Cultural Leonesa","CD Castellon","Spain Copa del Rey","2026-12-02T19:00:00Z",[["espn-football-401936405","Cultural Leonesa","Castellón","Copa del Rey, Second Round","2026-12-02T19:00Z"],["betapilive-football-6b0512c1cdd963bcfc374f92","Cultural y Deportiva Leonesa","Castellon","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a5c","Cultural y Deportiva Leonesa","Castellon","Spain Copa del Rey","2026-12-03T02:00:00+07:00"]]],["Eldense","Tenerife","Spain Copa del Rey","2026-12-02T19:00:00Z",[["espn-football-401936433","Eldense","Tenerife","Copa del Rey, Second Round","2026-12-02T19:00Z"]]],["Mirandes","Leganes","Spain Copa del Rey","2026-12-02T19:00:00Z",[["espn-football-401936403","Mirandés","Leganés","Copa del Rey, Second Round","2026-12-02T19:00Z"]]],["Sabadell","Sporting Gijon","Spain Copa del Rey","2026-12-02T19:00:00Z",[["betapilive-football-6b0512c2cdd963bcfc374fc4","Sabadell","Sporting de Gijon","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a61","Sabadell","Sporting de Gijon","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["espn-football-401936402","CD Sabadell","Sporting Gijón","Copa del Rey, Second Round","2026-12-02T19:00Z"]]],["Zamora CF","Valladolid","Spain Copa del Rey","2026-12-02T19:00:00Z",[["betapilive-football-6b0512c4cdd963bcfc374fdd","Zamora","Real Valladolid","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a4d","Zamora","Real Valladolid","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["espn-football-401936404","Zamora CF","Real Valladolid","Copa del Rey, Second Round","2026-12-02T19:00Z"]]],["FC Eindhoven","Quick Boys","Netherlands Cup","2026-12-02T19:00:00Z",[["espn-football-401932562","FC Eindhoven","Quick Boys","KNVB Beker, Second Round","2026-12-02T19:00Z"],["betapilive-football-6b00f7a2cdd963bcfc30e1ab","Eindhoven","Quick Boys","Netherlands. KNVB Beker","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ae62cdd963bcfc399d14","Eindhoven","Quick Boys","Netherlands. KNVB Beker","2026-12-03T02:00:00+07:00"]]],["Eintracht Frankfurt","Borussia Dortmund","Germany DFB Pokal","2026-12-02T19:45:00Z",[["espn-football-401932916","Eintracht Frankfurt","Borussia Dortmund","German Cup, Round of 16","2026-12-02T19:45Z"]]],["Bochum","Augsburg","Germany DFB Pokal","2026-12-02T19:45:00Z",[["scores24-football-ts_dn1m1gh940nemoe","Bochum","Augsburg","DFB Pokal","2026-12-02T19:45:00.000000Z"],["betapilive-football-6ae85c917762417de8ae8038","VfL Bochum","Augsburg","Germany DFB Pokal","2026-12-03T02:45:00+07:00"],["espn-football-401932918","VfL Bochum","FC Augsburg","German Cup, Round of 16","2026-12-02T19:45Z"]]],["Arosa","Celta Vigo","Spain Copa del Rey","2026-12-02T20:00:00Z",[["espn-football-401936416","Arosa","Celta Vigo","Copa del Rey, Second Round","2026-12-02T20:00Z"],["betapilive-football-6b0512c2cdd963bcfc374fc1","Arosa","Celta","Spain Copa del Rey","2026-12-03T03:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a52","Arosa","Celta","Spain Copa del Rey","2026-12-03T03:00:00+07:00"]]],["Rayo Majadahonda","Mallorca","Spain Copa del Rey","2026-12-02T20:00:00Z",[["espn-football-401936421","Rayo Majadahonda","Mallorca","Copa del Rey, Second Round","2026-12-02T20:00Z"]]],["Sestao River","Villarreal","Spain Copa del Rey","2026-12-02T20:00:00Z",[["betapilive-football-6b0512c4cdd963bcfc374fd1","Sestao River Club","Villarreal","Spain Copa del Rey","2026-12-03T03:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a59","Sestao River Club","Villarreal","Spain Copa del Rey","2026-12-03T03:00:00+07:00"],["espn-football-401936398","Sestao","Villarreal","Copa del Rey, Second Round","2026-12-02T20:00Z"]]],["Fortuna Sittard","FC Twente","Netherlands Cup","2026-12-02T20:00:00Z",[["espn-football-401932559","Fortuna Sittard","FC Twente","KNVB Beker, Second Round","2026-12-02T20:00Z"],["betapilive-football-6af07833cdd963bcfc12ddca","Fortuna Sittard","Twente","Netherlands. KNVB Beker","2026-12-03T03:00:00+07:00"],["betapilive-football-6b00f7a2cdd963bcfc30e1b4","Fortuna Sittard","Twente","Netherlands. KNVB Beker","2026-12-03T03:00:00+07:00"]]],["O'Higgins","Colo Colo","Chile Cup","2026-12-02T22:00:00Z",[["espn-football-401936515","O'Higgins","Colo Colo","Copa Chile, Semifinals","2026-12-02T22:00Z"]]],["Boca Juniors","Platense","Argentina Cup","2026-12-02T23:00:00Z",[["espn-football-401932277","Boca Juniors","Platense","Copa Argentina, Final","2026-12-02T23:00Z"]]],["Once Caldas","Independiente Medellin","Colombia Primera A","2026-12-02T23:20:00Z",[["espn-football-401936043","Once Caldas","Independiente Medellín","Colombian Primera A, Semifinals","2026-12-02T23:20Z"]]],["Atletico Nacional","Independiente Santa Fe","Colombia Primera A","2026-12-03T01:30:00Z",[["espn-football-401936042","Atlético Nacional","Independiente Santa Fe","Colombian Primera A, Semifinals","2026-12-03T01:30Z"]]],["CD Atletico Paso","Sevilla","Spain Copa del Rey","2026-12-03T18:00:00Z",[["espn-football-401936409","Atlético Paso","Sevilla","Copa del Rey, Second Round","2026-12-03T18:00Z"]]],["Real Avila","Getafe","Spain Copa del Rey","2026-12-03T18:00:00Z",[["espn-football-401936420","Real Ávila","Getafe","Copa del Rey, Second Round","2026-12-03T18:00Z"]]],["Amorebieta","Osasuna","Spain Copa del Rey","2026-12-03T20:00:00Z",[["espn-football-401936418","Amorebieta","Osasuna","Copa del Rey, Second Round","2026-12-03T20:00Z"]]],["CD Coria","Malaga","Spain Copa del Rey","2026-12-03T20:00:00Z",[["espn-football-401936407","Coria","Málaga","Copa del Rey, Second Round","2026-12-03T20:00Z"]]],["Real Jaen","Valencia","Spain Copa del Rey","2026-12-03T20:00:00Z",[["espn-football-401936410","Real Jaen CF","Valencia","Copa del Rey, Second Round","2026-12-03T20:00Z"]]],["Real Zaragoza","Burgos","Spain Copa del Rey","2026-12-03T20:00:00Z",[["espn-football-401936419","Real Zaragoza","Burgos","Copa del Rey, Second Round","2026-12-03T20:00Z"]]]]:
 src=dict(home=home,away=away,league=league,kickoff_utc=kickoff)
 rows=[dict(zip(('id','a','b','competition','start'),c)) for c in candidates]
 def cup_bind(s,rs):return M['smart_bind'](s,M['mapping_index'](rs,'football'),'football')
 if len(rows)>1:
  assert cup_bind(src,rows) is None,(src,rows)
  continue
 dst=rows[0]
 assert cup_bind(src,rows),(src,rows)
 assert cup_bind(src,[{**dst,'a':dst['b'],'b':dst['a']}])['_movioddsReversed']
 assert not cup_bind(src,[{**dst,'competition':dst['competition']+' Women'}])
 assert not cup_bind(src,[{**dst,'competition':dst['competition']+' U21'}])
 assert not cup_bind(src,[{**dst,'start':(M['instant'](dst['start'])+dt.timedelta(minutes=2)).isoformat()}])
 assert not cup_bind(src,[dst,{**dst,'id':'duplicate'}])
print('PASS retained football stage cases and ambiguity guards')

# Regional stage evidence: retain uniqueness and exact kickoff guards.
for home,away,league,kickoff,candidates in [["Kahramanmaras Istiklal Spor","Erzurumspor FK","Türkiye Cup","2026-12-02T10:00:00Z",[["betapilive-football-6af04d89cdd963bcfc1288b6","Kahramanmaras Istiklal Spor","BB Erzurumspor","Turkish Cup (Qualification)","2026-12-02T17:00:00+07:00"]]],["Daegu FC","Hwaseong FC","South Korea K League 2","2026-12-02T10:00:00Z",[["betapilive-football-6b0c0b5dcdd963bcfc431ba1","Daegu","Hwaseong","South Korea. K League 2 (Play-off)","2026-12-02T17:00:00+07:00"]]],["Seoul E-Land FC","Busan I Park","South Korea K League 2","2026-12-02T10:00:00Z",[["betapilive-football-6b0c0b58cdd963bcfc431b98","Seoul E-Land","Busan IPark","South Korea. K League 2 (Play-off)","2026-12-02T17:00:00+07:00"]]],["1461 Trabzon FK","Sariyer","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334cea","1461 Trabzon","Sarıyer","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f31","1461 Trabzon","Sarıyer","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Silivrispor","Bursaspor","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334cf2","Silivrispor","Bursaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f2c","Silivrispor","Bursaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b0236bfcdd963bcfc334ceb","Sivasspor","Muglaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Batman Petrolspor","Malatya Yesilyurtspor","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334ced","Batman Petrolspor","Malatya Yesilyurt","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f3a","Batman Petrolspor","Malatya Yesilyurt","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Adana 01","Esenler Erokspor","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334ce9","Adana 01","Esenler Erokspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f33","Adana 01","Esenler Erokspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Ankara Keciorengucu","Mardin 1969","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bdcdd963bcfc334cd3","Keciorengucu","Mardin 1969 Spor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f2a","Keciorengucu","Mardin 1969 Spor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Sivasspor","Muglaspor","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334ceb","Sivasspor","Muglaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f3b","Sivasspor","Muglaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b0236bfcdd963bcfc334cf2","Silivrispor","Bursaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Eskisehir Anadolu SF","Samsunspor","Türkiye Cup","2026-12-02T11:00:00Z",[["betapilive-football-6aec9b1dcdd963bcfc0a6513","Eskisehir Anadolu SF","Samsunspor","Turkish Cup (Qualification)","2026-12-02T18:00:00+07:00"],["betapilive-football-6b0236bfcdd963bcfc334cef","Eskisehir Anadolu SF","Samsunspor","Turkish Cup (Qualification)","2026-12-02T18:00:00+07:00"]]],["Agios Matthaios","Panachaiki","Greece Gamma Ethniki","2026-12-02T12:00:00Z",[["betapilive-football-6b08e7cccdd963bcfc3d630f","Agios Matthaios","Panachaiki","Greece. League 3. Group 6","2026-12-02T19:00:00+07:00"]]],["Antalyaspor","Bursa Yildirimspor","Türkiye Cup","2026-12-02T12:00:00Z",[["betapilive-football-6b0236bfcdd963bcfc334cf6","Antalyaspor","Bursa Yildirimspor","Turkish Cup (Qualification)","2026-12-02T19:00:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f39","Antalyaspor","Bursa Yildirimspor","Turkish Cup (Qualification)","2026-12-02T19:00:00+07:00"]]],["Orduspor 1967","Fatih Karagumruk","Türkiye Cup","2026-12-02T12:00:00Z",[["betapilive-football-6af04f86cdd963bcfc128cf1","Orduspor 1967","Fatih Karagumruk","Turkish Cup (Qualification)","2026-12-02T19:00:00+07:00"]]],["Karacabey Belediyespor AS","Corum FK","Türkiye Cup","2026-12-02T12:30:00Z",[["betapilive-football-6af07059cdd963bcfc12ce6f","Karacabey Belediyespor","Arca Corum","Turkish Cup (Qualification)","2026-12-02T19:30:00+07:00"],["betapilive-football-6b0236c0cdd963bcfc334d11","Karacabey Belediyespor","Arca Corum","Turkish Cup (Qualification)","2026-12-02T19:30:00+07:00"]]],["Lamia","AO Karystou","Greece Gamma Ethniki","2026-12-02T13:00:00Z",[["betapilive-football-6b06ab38cdd963bcfc399674","Lamia","AO Karystos","Greece. League 3. Group 5","2026-12-02T20:00:00+07:00"]]],["Tilikratis","Aris Filiaton","Greece Gamma Ethniki","2026-12-02T13:00:00Z",[["betapilive-football-6b08e7cccdd963bcfc3d6313","Tylikratis","Aris Filiaton","Greece. League 3. Group 6","2026-12-02T20:00:00+07:00"]]],["Atromitos Patron","Pallixouriakos","Greece Gamma Ethniki","2026-12-02T13:00:00Z",[["betapilive-football-6b08e7cccdd963bcfc3d6310","Atromitos Patron","Pallixouriakos","Greece. League 3. Group 6","2026-12-02T20:00:00+07:00"]]],["AO Platarias","Panagriniakos","Greece Gamma Ethniki","2026-12-02T13:00:00Z",[["betapilive-football-6b08e7cccdd963bcfc3d6312","AO Platarias","Panagriniakos","Greece. League 3. Group 6","2026-12-02T20:00:00+07:00"]]],["Ethnikos OFPF","Ialysos","Greece Gamma Ethniki","2026-12-02T13:00:00Z",[["betapilive-football-6b06ab9ccdd963bcfc399765","Ethnikos Piraeus","Ialysos","Greece. League 3. Group 8","2026-12-02T20:00:00+07:00"]]],["Egaleo","Proodeftiki","Greece Gamma Ethniki","2026-12-02T13:00:00Z",[["betapilive-football-6b06ab9ccdd963bcfc399763","Egaleo","Proodeftiki","Greece. League 3. Group 8","2026-12-02T20:00:00+07:00"]]],["Amfiali","Apollon Kalithion FC","Greece Gamma Ethniki","2026-12-02T13:00:00Z",[["betapilive-football-6b06ab9ccdd963bcfc39975e","Amfiali","Apollon Kalythion","Greece. League 3. Group 8","2026-12-02T20:00:00+07:00"]]],["AER Afantou","Apollon Smirnis","Greece Gamma Ethniki","2026-12-02T13:00:00Z",[["betapilive-football-6b06ab9ccdd963bcfc39975d","AERA Afantou","Apollon Smyrni","Greece. League 3. Group 8","2026-12-02T20:00:00+07:00"]]],["Kocaelispor","Serikspor","Türkiye Cup","2026-12-02T15:00:00Z",[["betapilive-football-6b0236c0cdd963bcfc334d1b","Kocaelispor","Serikspor","Turkish Cup (Qualification)","2026-12-02T22:00:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f37","Kocaelispor","Serikspor","Turkish Cup (Qualification)","2026-12-02T22:00:00+07:00"]]],["Amed SK","Karsiyaka","Türkiye Cup","2026-12-02T17:30:00Z",[["betapilive-football-6b0236c0cdd963bcfc334d1c","Amedspor","Karsıyaka","Turkish Cup (Qualification)","2026-12-03T00:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f3c","Amedspor","Karsıyaka","Turkish Cup (Qualification)","2026-12-03T00:30:00+07:00"]]],["New England","Philadelphia","USA MLS","2026-12-03T00:00:00Z",[["espn-football-401933719","New England Revolution","Philadelphia Union","MLS, Eastern Conference - Round One","2026-12-03T00:00Z"]]],["Cartagines","Alajuelense","CONCACAF Central American Cup","2026-12-03T01:00:00Z",[["espn-football-401932615","Cartaginés","Alajuelense","Concacaf Central American Cup, Finals","2026-12-03T01:00Z"]]],["St. Louis City SC","LAFC","USA MLS","2026-12-03T01:30:00Z",[["espn-football-401933735","St. Louis CITY SC","LAFC","MLS, Western Conference - Round One","2026-12-03T01:30Z"]]]]:
 src=dict(home=home,away=away,league=league,kickoff_utc=kickoff)
 rows=[dict(zip(('id','a','b','competition','start'),c)) for c in candidates]
 def regional_bind(s,rs):return M['smart_bind'](s,M['mapping_index'](rs,'football'),'football')
 if len(rows)>1:
  assert regional_bind(src,rows) is None,(src,rows)
  continue
 dst=rows[0]
 assert regional_bind(src,rows),(src,rows)
 assert regional_bind(src,[{**dst,'a':dst['b'],'b':dst['a']}])['_movioddsReversed']
 assert not regional_bind(src,[dst,{**dst,'id':'duplicate'}])
 assert not regional_bind(src,[{**dst,'competition':dst['competition']+' Women'}])
 assert not regional_bind(src,[{**dst,'competition':dst['competition']+' U21'}])
 assert not regional_bind(src,[{**dst,'start':(M['instant'](dst['start'])+dt.timedelta(minutes=2)).isoformat()}])
 assert not regional_bind({**src,'league':'Unrelated Competition'},rows)
print('PASS retained regional football stage identities and ambiguity guards')

# Explicit women's national-team scopes: preserve gender and kickoff boundaries.
for home,away,league,kickoff,candidates in [["Indonesia (W)","Bhutan (W)","Women’s International Friendly","2026-12-02T08:30:00Z",[["espn-football-401936959","Bhutan","Indonesia","Women's International Friendly","2026-12-02T08:30Z"]]],["Australia (W)","Colombia (W)","Women’s International Match","2026-12-02T08:35:00Z",[["espn-football-401929255","Australia","Colombia","Women's International Friendly","2026-12-02T08:35Z"]]],["Montenegro (W)","Moldova (W)","Women’s International Match","2026-12-02T12:00:00Z",[["espn-football-401931517","Montenegro","Moldova","Women's International Friendly","2026-12-02T12:00Z"]]],["El Salvador (W)","Costa Rica (W)","CONCACAF Championship Women","2026-12-02T18:00:00Z",[["espn-football-401917875","El Salvador","Costa Rica","Concacaf W Championship, Play-In","2026-12-02T18:00Z"]]],["Panama (W)","Haiti (W)","CONCACAF Championship Women","2026-12-02T21:30:00Z",[["espn-football-401917874","Panama","Haiti","Concacaf W Championship, Play-In","2026-12-02T21:30Z"]]]]:
 src=dict(home=home,away=away,league=league,kickoff_utc=kickoff)
 rows=[dict(zip(('id','a','b','competition','start'),c)) for c in candidates]
 def women_bind(s,rs):return M['smart_bind'](s,M['mapping_index'](rs,'football'),'football')
 dst=rows[0]
 bound=women_bind(src,rows)
 assert bound,(src,rows)
 assert bound['_movioddsReversed']==(M['team_key'](home,'football',M['league_key'](league,'football'))==M['team_key'](dst['b'],'football',M['league_key'](league,'football')))
 assert not women_bind(src,[{**dst,'competition':'International Friendly'}])
 assert not women_bind(src,[{**dst,'competition':dst['competition']+' U21'}])
 assert not women_bind({**src,'gender':'women'},[{**dst,'gender':'men'}])
 assert not women_bind(src,[dst,{**dst,'id':'duplicate'}])
 assert not women_bind(src,[{**dst,'start':(M['instant'](dst['start'])+dt.timedelta(minutes=2)).isoformat()}])
 assert M['team_key'](home,'football','internationalfriendly')!=M['team_key'](home.replace(' (W)',''),'football','internationalfriendly')
print('PASS retained women football identities and scope guards')

# Retained Latin American and other league scope evidence.
for home,away,league,kickoff,candidates in [["PSIM Yogyakarta","Persikad Depok","Indonesia Cup","2026-12-02T08:30:00Z",[["betapilive-football-6b069f4acdd963bcfc39849d","PSIM Yogyakarta","Persikad Depok","Indonesia. League Cup","2026-12-02T15:30:00+07:00"]]],["Deportivo Madryn","CA Atlanta","Argentina Nacional B","2026-12-02T23:00:00Z",[["espn-football-401937355","Deportivo Madryn","Atlanta","Argentine Nacional B, Semifinals","2026-12-02T23:00Z"]]],["Toluca","Cruz Azul","Mexico Liga MX","2026-12-03T02:00:00Z",[["espn-football-401931984","Toluca","Cruz Azul","Liga MX","2026-12-03T02:00Z"]]],["Al Shabab Riyadh","Al Ittifaq Dammam","Saudi Arabia Pro League","2026-12-03T14:40:00Z",[["espn-football-401900440","Al Shabab","Al Ettifaq","Saudi Pro League","2026-12-03T14:40Z"]]],["Al Taawon Buraidah","Abha","Saudi Arabia Pro League","2026-12-03T14:45:00Z",[["espn-football-401900864","Al Taawoun","Abha","Saudi Pro League","2026-12-03T14:45Z"]]],["Al Hilal Riyadh","Al Draih","Saudi Arabia Pro League","2026-12-03T17:30:00Z",[["espn-football-401900867","Al Hilal","Al Diriyah","Saudi Pro League","2026-12-03T17:30Z"]]],["Varbergs BoIS FC","Orgryte IS","Sweden Allsvenskan Qualification","2026-12-03T18:00:00Z",[["espn-football-401933915","Varbergs BoIS FC","Örgryte IS","Swedish Allsvenskan Pro/Rel, Round 2","2026-12-03T18:00Z"]]],["Liverpool Montevideo","Penarol","Uruguay Grand Finals","2026-12-03T23:00:00Z",[["espn-football-401936535","Liverpool","Peñarol","Liga AUF Uruguaya, Championship Playoff Finals","2026-12-03T23:00Z"]]],["Club Aurora","Independiente Petrolero","Bolivia Primera Division","2026-12-04T00:00:00Z",[["espn-football-401930042","Aurora","Independiente Petrolero","Bolivian Liga Profesional","2026-12-04T00:00Z"]]],["Monterrey","Chivas Guadalajara","Mexico Liga MX","2026-12-04T03:00:00Z",[["espn-football-401931999","Monterrey","Guadalajara","Liga MX","2026-12-04T03:00Z"]]]]:
 src=dict(home=home,away=away,league=league,kickoff_utc=kickoff)
 rows=[dict(zip(('id','a','b','competition','start'),c)) for c in candidates]
 def latam_bind(s,rs):return M['smart_bind'](s,M['mapping_index'](rs,'football'),'football')
 dst=rows[0]
 assert latam_bind(src,rows),(src,rows)
 assert latam_bind(src,[{**dst,'a':dst['b'],'b':dst['a']}])['_movioddsReversed']
 assert not latam_bind(src,[dst,{**dst,'id':'duplicate'}])
 assert not latam_bind(src,[{**dst,'competition':dst['competition']+' Women'}])
 assert not latam_bind(src,[{**dst,'competition':dst['competition']+' U21'}])
 assert not latam_bind(src,[{**dst,'start':(M['instant'](dst['start'])+dt.timedelta(minutes=2)).isoformat()}])
 assert not latam_bind({**src,'league':'Unrelated Competition'},rows)
print('PASS retained Latin American and regional football scopes')

# Duplicate evidence must never create an automatic canonical binding.
for home,away,league,kickoff,candidates in [["Viettel FC","Persib Bandung","AFC Champions League Two","2026-12-02T10:00:00Z",[["betapilive-football-6b06919fcdd963bcfc397016","Viettel","Persib Bandung","AFC Champions League 2","2026-12-02T17:00:00+07:00"],["espn-football-401912739","The Cong-Viettel FC","Persib Bandung","AFC Champions League Two, Group E","2026-12-02T10:00Z"]]],["FC Seoul","Melbourne Victory","AFC Champions League Two","2026-12-02T10:00:00Z",[["espn-football-401912738","FC Seoul","Melbourne Victory","AFC Champions League Two, Group E","2026-12-02T10:00Z"],["betapilive-football-6adc3e7f7762417de8989e51","Seoul","Melbourne Victory","AFC Champions League 2","2026-12-02T17:00:00+07:00"]]],["1461 Trabzon FK","Sariyer","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334cea","1461 Trabzon","Sarıyer","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f31","1461 Trabzon","Sarıyer","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Silivrispor","Bursaspor","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334cf2","Silivrispor","Bursaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f2c","Silivrispor","Bursaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b0236bfcdd963bcfc334ceb","Sivasspor","Muglaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Batman Petrolspor","Malatya Yesilyurtspor","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334ced","Batman Petrolspor","Malatya Yesilyurt","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f3a","Batman Petrolspor","Malatya Yesilyurt","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Adana 01","Esenler Erokspor","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334ce9","Adana 01","Esenler Erokspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f33","Adana 01","Esenler Erokspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Ankara Keciorengucu","Mardin 1969","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bdcdd963bcfc334cd3","Keciorengucu","Mardin 1969 Spor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f2a","Keciorengucu","Mardin 1969 Spor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Sivasspor","Muglaspor","Türkiye Cup","2026-12-02T10:30:00Z",[["betapilive-football-6b0236bfcdd963bcfc334ceb","Sivasspor","Muglaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f3b","Sivasspor","Muglaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"],["betapilive-football-6b0236bfcdd963bcfc334cf2","Silivrispor","Bursaspor","Turkish Cup (Qualification)","2026-12-02T17:30:00+07:00"]]],["Eskisehir Anadolu SF","Samsunspor","Türkiye Cup","2026-12-02T11:00:00Z",[["betapilive-football-6aec9b1dcdd963bcfc0a6513","Eskisehir Anadolu SF","Samsunspor","Turkish Cup (Qualification)","2026-12-02T18:00:00+07:00"],["betapilive-football-6b0236bfcdd963bcfc334cef","Eskisehir Anadolu SF","Samsunspor","Turkish Cup (Qualification)","2026-12-02T18:00:00+07:00"]]],["Antalyaspor","Bursa Yildirimspor","Türkiye Cup","2026-12-02T12:00:00Z",[["betapilive-football-6b0236bfcdd963bcfc334cf6","Antalyaspor","Bursa Yildirimspor","Turkish Cup (Qualification)","2026-12-02T19:00:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f39","Antalyaspor","Bursa Yildirimspor","Turkish Cup (Qualification)","2026-12-02T19:00:00+07:00"]]],["Port FC","Kashima Antlers","AFC Champions League Elite","2026-12-02T12:15:00Z",[["espn-football-401912591","Port FC","Kashima Antlers","AFC Champions League Elite, East Region","2026-12-02T12:15Z"],["betapilive-football-6b06a0a9cdd963bcfc39864f","Port","Kashima Antlers","AFC Champions League Elite - League stage","2026-12-02T19:15:00+07:00"]]],["Karacabey Belediyespor AS","Corum FK","Türkiye Cup","2026-12-02T12:30:00Z",[["betapilive-football-6af07059cdd963bcfc12ce6f","Karacabey Belediyespor","Arca Corum","Turkish Cup (Qualification)","2026-12-02T19:30:00+07:00"],["betapilive-football-6b0236c0cdd963bcfc334d11","Karacabey Belediyespor","Arca Corum","Turkish Cup (Qualification)","2026-12-02T19:30:00+07:00"]]],["Kocaelispor","Serikspor","Türkiye Cup","2026-12-02T15:00:00Z",[["betapilive-football-6b0236c0cdd963bcfc334d1b","Kocaelispor","Serikspor","Turkish Cup (Qualification)","2026-12-02T22:00:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f37","Kocaelispor","Serikspor","Turkish Cup (Qualification)","2026-12-02T22:00:00+07:00"]]],["Bayer Leverkusen","RB Leipzig","Germany DFB Pokal","2026-12-02T17:00:00Z",[["espn-football-401932936","Bayer Leverkusen","RB Leipzig","German Cup, Round of 16","2026-12-02T17:00Z"],["scores24-football-ts_jw2r09h5l0xwrz8","Bayer 04 Leverkusen","RB Leipzig","DFB Pokal","2026-12-02T17:00:00.000000Z"],["betapilive-football-6ae85c677762417de8ae7ff5","Bayer 04 Leverkusen","RasenBallsport Leipzig","Germany DFB Pokal","2026-12-03T00:00:00+07:00"]]],["Kaiserslautern","SC Freiburg","Germany DFB Pokal","2026-12-02T17:00:00Z",[["espn-football-401932917","Kaiserslautern","SC Freiburg","German Cup, Round of 16","2026-12-02T17:00Z"],["betapilive-football-6aeb5231cdd963bcfc07b4e5","1. Kaiserslautern","Freiburg","Germany DFB Pokal","2026-12-03T00:00:00+07:00"],["scores24-football-ts_318q66h8ogvoqo9","Kaiserslautern","Freiburg","DFB Pokal","2026-12-02T17:00:00.000000Z"]]],["AD Ceuta","Cadiz","Spain Copa del Rey","2026-12-02T17:30:00Z",[["betapilive-football-6b0512c4cdd963bcfc374fdc","AD Ceuta","Cadiz","Spain Copa del Rey","2026-12-03T00:30:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a55","AD Ceuta","Cadiz","Spain Copa del Rey","2026-12-03T00:30:00+07:00"],["espn-football-401936412","Ceuta","Cádiz","Copa del Rey, Second Round","2026-12-02T17:30Z"]]],["Amed SK","Karsiyaka","Türkiye Cup","2026-12-02T17:30:00Z",[["betapilive-football-6b0236c0cdd963bcfc334d1c","Amedspor","Karsıyaka","Turkish Cup (Qualification)","2026-12-03T00:30:00+07:00"],["betapilive-football-6b06afc2cdd963bcfc399f3c","Amedspor","Karsıyaka","Turkish Cup (Qualification)","2026-12-03T00:30:00+07:00"]]],["Portugalete","Deportivo A Coruna","Spain Copa del Rey","2026-12-02T18:00:00Z",[["betapilive-football-6b0512c1cdd963bcfc374fa3","Club Portugalete","Deportivo de A Coruna","Spain Copa del Rey","2026-12-03T01:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a4a","Club Portugalete","Deportivo de A Coruna","Spain Copa del Rey","2026-12-03T01:00:00+07:00"],["espn-football-401936415","Portugalete","Deportivo","Copa del Rey, Second Round","2026-12-02T18:00Z"]]],["Almeria","Granada","Spain Copa del Rey","2026-12-02T19:00:00Z",[["espn-football-401936425","Almería","Granada","Copa del Rey, Second Round","2026-12-02T19:00Z"],["betapilive-football-6b0512c2cdd963bcfc374fb2","UD Almeria","Granada","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a4c","UD Almeria","Granada","Spain Copa del Rey","2026-12-03T02:00:00+07:00"]]],["Cultural Leonesa","CD Castellon","Spain Copa del Rey","2026-12-02T19:00:00Z",[["espn-football-401936405","Cultural Leonesa","Castellón","Copa del Rey, Second Round","2026-12-02T19:00Z"],["betapilive-football-6b0512c1cdd963bcfc374f92","Cultural y Deportiva Leonesa","Castellon","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a5c","Cultural y Deportiva Leonesa","Castellon","Spain Copa del Rey","2026-12-03T02:00:00+07:00"]]],["Sabadell","Sporting Gijon","Spain Copa del Rey","2026-12-02T19:00:00Z",[["betapilive-football-6b0512c2cdd963bcfc374fc4","Sabadell","Sporting de Gijon","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a61","Sabadell","Sporting de Gijon","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["espn-football-401936402","CD Sabadell","Sporting Gijón","Copa del Rey, Second Round","2026-12-02T19:00Z"]]],["Zamora CF","Valladolid","Spain Copa del Rey","2026-12-02T19:00:00Z",[["betapilive-football-6b0512c4cdd963bcfc374fdd","Zamora","Real Valladolid","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a4d","Zamora","Real Valladolid","Spain Copa del Rey","2026-12-03T02:00:00+07:00"],["espn-football-401936404","Zamora CF","Real Valladolid","Copa del Rey, Second Round","2026-12-02T19:00Z"]]],["FC Eindhoven","Quick Boys","Netherlands Cup","2026-12-02T19:00:00Z",[["espn-football-401932562","FC Eindhoven","Quick Boys","KNVB Beker, Second Round","2026-12-02T19:00Z"],["betapilive-football-6b00f7a2cdd963bcfc30e1ab","Eindhoven","Quick Boys","Netherlands. KNVB Beker","2026-12-03T02:00:00+07:00"],["betapilive-football-6b06ae62cdd963bcfc399d14","Eindhoven","Quick Boys","Netherlands. KNVB Beker","2026-12-03T02:00:00+07:00"]]],["Bochum","Augsburg","Germany DFB Pokal","2026-12-02T19:45:00Z",[["scores24-football-ts_dn1m1gh940nemoe","Bochum","Augsburg","DFB Pokal","2026-12-02T19:45:00.000000Z"],["betapilive-football-6ae85c917762417de8ae8038","VfL Bochum","Augsburg","Germany DFB Pokal","2026-12-03T02:45:00+07:00"],["espn-football-401932918","VfL Bochum","FC Augsburg","German Cup, Round of 16","2026-12-02T19:45Z"]]],["Arosa","Celta Vigo","Spain Copa del Rey","2026-12-02T20:00:00Z",[["espn-football-401936416","Arosa","Celta Vigo","Copa del Rey, Second Round","2026-12-02T20:00Z"],["betapilive-football-6b0512c2cdd963bcfc374fc1","Arosa","Celta","Spain Copa del Rey","2026-12-03T03:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a52","Arosa","Celta","Spain Copa del Rey","2026-12-03T03:00:00+07:00"]]],["Sestao River","Villarreal","Spain Copa del Rey","2026-12-02T20:00:00Z",[["betapilive-football-6b0512c4cdd963bcfc374fd1","Sestao River Club","Villarreal","Spain Copa del Rey","2026-12-03T03:00:00+07:00"],["betapilive-football-6b06ad33cdd963bcfc399a59","Sestao River Club","Villarreal","Spain Copa del Rey","2026-12-03T03:00:00+07:00"],["espn-football-401936398","Sestao","Villarreal","Copa del Rey, Second Round","2026-12-02T20:00Z"]]],["Fortuna Sittard","FC Twente","Netherlands Cup","2026-12-02T20:00:00Z",[["espn-football-401932559","Fortuna Sittard","FC Twente","KNVB Beker, Second Round","2026-12-02T20:00Z"],["betapilive-football-6af07833cdd963bcfc12ddca","Fortuna Sittard","Twente","Netherlands. KNVB Beker","2026-12-03T03:00:00+07:00"],["betapilive-football-6b00f7a2cdd963bcfc30e1b4","Fortuna Sittard","Twente","Netherlands. KNVB Beker","2026-12-03T03:00:00+07:00"]]]]:
 src=dict(home=home,away=away,league=league,kickoff_utc=kickoff)
 rows=[dict(zip(('id','a','b','competition','start'),c)) for c in candidates]
 idx=M['mapping_index'](rows,'football')
 evidence=M['football_duplicate_evidence'](src,idx)
 assert evidence and evidence['candidateCount']>=2,(src,rows)
 assert evidence['allExactKickoff'] and evidence['status']=='review_required'
 assert evidence['distinctIds']==len(evidence['candidateIds'])
 assert M['smart_bind'](src,idx,'football') is None
 assert not M['football_duplicate_evidence'](src,M['mapping_index'](rows[:1],'football'))
 assert not M['football_duplicate_evidence']({**src,'league':'Unrelated Competition'},idx)
# Synthetic cases distinguish shifted times and repeated IDs from exact distinct candidates.
src=dict(home='Alpha',away='Beta',league='England Premier League',kickoff_utc='2026-12-02T10:00:00Z')
r1=dict(id='fixture-a',a='Alpha',b='Beta',competition=src['league'],start=src['kickoff_utc'])
r2={**r1,'id':'fixture-b','start':'2026-12-02T10:30:00Z','sourceConflicts':['kickoff']}
e=M['football_duplicate_evidence'](src,M['mapping_index']([r1,r2],'football'))
assert e['candidateCount']==2 and e['exactKickoffCount']==1 and not e['allExactKickoff'] and e['hasSourceConflicts']
e=M['football_duplicate_evidence'](src,M['mapping_index']([r1,r1],'football'))
assert e['candidateCount']==2 and e['distinctIds']==1
assert not M['football_duplicate_evidence']({**src,'gender':'men'},M['mapping_index']([r1,{**r2,'gender':'women'}],'football'))
print('PASS football duplicate review evidence; no automatic merging')

# Provider namespaces are diagnostic only; all ambiguous fixtures remain blocked.
for ids,classification,counts,unknown in [
 (['espn-football-1','betapilive-football-2'],'cross_provider_candidates',{'espn':1,'betapilive':1},0),
 (['betapilive-football-1','betapilive-football-2'],'same_provider_multiple_ids',{'betapilive':2},0),
 (['espn-football-1','betapilive-football-2','betapilive-football-3'],'same_provider_multiple_ids',{'espn':1,'betapilive':2},0),
 (['espn-football-1','espn-football-1'],'repeated_canonical_id',{'espn':1},0),
 (['espn-football-1','other-fixture-2'],'unknown_namespace',{'espn':1},1),
 (['api-football-football-1','thesportsdb-football-2'],'cross_provider_candidates',{'api-football':1,'thesportsdb':1},0)]:
 rows=[{**r1,'id':mid} for mid in ids]
 idx=M['mapping_index'](rows,'football')
 e=M['football_duplicate_evidence'](src,idx)
 assert e['classification']==classification,(ids,e)
 assert e['providerIdCounts']==counts and e['unknownIdCount']==unknown
 assert M['smart_bind'](src,idx,'football') is None
print('PASS football duplicate provider namespace classification and quarantine')

# Duplicate report counts must agree with its entries without promoting review candidates.
report=M['football_duplicate_review_report']
catalog=[]
for sid,league,ids,conflict in [
 ('source-1','England Premier League',['espn-football-1','betapilive-football-2'],False),
 ('source-2','England Premier League',['betapilive-football-3','betapilive-football-4'],True),
 ('source-3','Spain La Liga',['espn-football-5','other-fixture-6'],False)]:
 source={**src,'league':league}
 candidates=[{**r1,'id':mid,'competition':league} for mid in ids]
 if conflict:candidates[1].update(start='2026-12-02T10:30:00Z',sourceConflicts=['kickoff'])
 evidence=M['football_duplicate_evidence'](source,M['mapping_index'](candidates,'football'))
 assert evidence and evidence['status']=='review_required'
 catalog.append(dict(sourceMatchId=sid,home=src['home'],away=src['away'],league=league,kickoffUtc=src['kickoff_utc'],state='review_only',duplicateEvidence=evidence))
catalog.append(dict(sourceMatchId='source-4',state='matched'))
summary=report(catalog)
assert summary['total']==3 and summary['allExactKickoff']==2 and summary['withSourceConflicts']==1
assert summary['byClassification']=={'cross_provider_candidates':1,'same_provider_multiple_ids':1,'unknown_namespace':1}
assert summary['byLeague']=={'England Premier League':2,'Spain La Liga':1}
assert sum(summary['byClassification'].values())==sum(summary['byLeague'].values())==len(summary['entries'])
assert all(e['duplicateEvidence']['status']=='review_required' for e in summary['entries'])
assert [e['sourceMatchId'] for e in summary['entries']]==['source-1','source-2','source-3']
assert report([])=={'total':0,'allExactKickoff':0,'withSourceConflicts':0,'byClassification':{},'byLeague':{},'entries':[]}
print('PASS football duplicate review report counts, league grouping and empty catalog')

# Three retained DFB Pokal review-only records include Scores24 IDs.
# Reconstruct exact scoped candidates with their observed provider IDs;
# classification is not identity approval and must not attach prices.
for home,away,kickoff,ids in [
 ('Bayer Leverkusen','RB Leipzig','2026-12-02T17:00:00Z',['espn-football-401932936','scores24-football-ts_jw2r09h5l0xwrz8','betapilive-football-6ae85c677762417de8ae7ff5']),
 ('Kaiserslautern','SC Freiburg','2026-12-02T17:00:00Z',['espn-football-401932917','betapilive-football-6aeb5231cdd963bcfc07b4e5','scores24-football-ts_318q66h8ogvoqo9']),
 ('Bochum','Augsburg','2026-12-02T19:45:00Z',['scores24-football-ts_dn1m1gh940nemoe','betapilive-football-6ae85c917762417de8ae8038','espn-football-401932918'])]:
 source=dict(home=home,away=away,league='Germany DFB Pokal',kickoff_utc=kickoff)
 rows=[dict(id=mid,a=home,b=away,competition='Germany DFB Pokal',start=kickoff) for mid in ids]
 idx=M['mapping_index'](rows,'football')
 evidence=M['football_duplicate_evidence'](source,idx)
 assert evidence['classification']=='cross_provider_candidates'
 assert evidence['providerIdCounts']=={'espn':1,'betapilive':1,'scores24':1}
 assert evidence['unknownIdCount']==0 and evidence['allExactKickoff']
 assert M['smart_bind'](source,idx,'football') is None
 # Prefix matching must not recognize another sport or a lookalike namespace.
 for invalid in ('scores24-tennis-1','scores24fake-football-1'):
  bad=M['mapping_index']([rows[0],{**rows[1],'id':invalid}],'football')
  assert M['football_duplicate_evidence'](source,bad)['classification']=='unknown_namespace'
print('PASS three observed DFB Pokal Scores24 namespaces and ambiguity quarantine')

# The Bangkok-date audit is additive and never changes canonical identities.
date_audit=M['football_date_coverage']
stamp=M['instant']('2026-12-02T08:01:00Z')
rows=[
 {'kickoffUtc':'2026-11-30T16:59:59Z','state':'unmatched'},
 {'kickoffUtc':'2026-11-30T17:00:00Z','state':'matched'},
 {'kickoffUtc':'2026-12-01T17:00:00Z','state':'matched'},
 {'kickoffUtc':'2026-12-02T16:59:59Z','state':'review_only'},
 {'kickoffUtc':'2026-12-02T17:00:00Z','state':'supplemental'},
 {'kickoffUtc':'2026-12-05T16:59:59Z','state':'unmatched'},
 {'kickoffUtc':'2026-12-05T17:00:00Z','state':'unmatched'},
 {'kickoffUtc':'2026-12-09T17:00:00Z','state':'unmatched'},
 {'kickoffUtc':'2026-12-02T12:00:00','state':'unmatched'},
 {'kickoffUtc':None,'state':'unmatched'}]
before=[dict(row) for row in rows]
audit=date_audit(rows,stamp)
assert rows==before
assert audit['referenceDate']=='2026-12-02' and audit['timezone']=='Asia/Bangkok'
assert audit['overlayWindow']=={'total':5,'states':{'matched':2,'review_only':1,'supplemental':1,'unmatched':1},'canonicalPct':40.0,'canonicalOrSupplementalPct':60.0}
assert audit['byDate']['2026-12-02']['total']==2
assert audit['byHorizon']['before_overlay_window']['total']==1
assert audit['byHorizon']['next_4_to_7_days']['total']==1
assert audit['byHorizon']['next_8_plus_days']['total']==1
assert audit['byHorizon']['invalid_kickoff']['total']==2
assert sum(x['total'] for x in audit['byHorizon'].values())==len(rows)
assert sum(x['total'] for x in audit['byDate'].values())==8
assert date_audit([],stamp)['overlayWindow']['canonicalPct'] is None
print('PASS football Bangkok date, overlay boundaries, invalid timestamps and denominator conservation')

# Extend canonical football matching only, retaining the +3 source-only overlay
# and all other sports' windows. A later fixture must agree with its file date.
for sport in ('football','basketball','volleyball','badminton'):
 with tempfile.TemporaryDirectory() as tmp:
  dist=pathlib.Path(tmp)
  reference=M['instant']('2026-12-02T08:00:00Z')
  fixtures=[
   ('2026-12-06','2026-12-06T12:00:00Z','d4'),
   ('2026-12-09','2026-12-09T12:00:00Z','d7'),
   ('2026-12-10','2026-12-10T12:00:00Z','d8'),
   ('2026-12-16','2026-12-16T12:00:00Z','d14'),
   ('2027-01-01','2027-01-01T12:00:00Z','d30'),
   ('2027-01-02','2027-01-02T12:00:00Z','d31'),
   ('2027-01-31','2027-01-31T12:00:00Z','d60'),
   ('2027-03-02','2027-03-02T12:00:00Z','d90'),
   ('2027-03-03','2027-03-03T12:00:00Z','d91'),
   ('2027-04-01','2027-04-01T12:00:00Z','d120'),
   ('2027-04-02','2027-04-02T12:00:00Z','d121'),
   ('2026-12-07','2026-12-08T12:00:00Z','wrong-file')]
  payload={'matches':[]}
  for date,kickoff,mid in fixtures:
   canonical={'id':mid,'a':'Home '+mid,'b':'Away '+mid,'competition':'Test League','start':kickoff,'provider':'ESPN','kickoffConfirmed':True,'time':'19:00','status':'scheduled'}
   M['save'](dist/'sports-daily'/sport/(date+'.json.gz'),{'matches':[canonical]})
   payload['matches'].append({'id':'s-'+mid,'home':canonical['a'],'away':canonical['b'],'league':'Test League','kickoff_utc':kickoff,'in_play':False,'quotes':[{ 'fixture_id':'s-'+mid,'phase':'prematch','ts':reference.isoformat(),'odds_dec':1.9,'suspended':False,'group_name':'Full Time Result','side':'H'}]})
  payload['matches'].append({'id':'s-unlinked','home':'Unlinked Home','away':'Unlinked Away','league':'Test League','kickoff_utc':'2026-12-06T14:00:00Z','in_play':False})
  primary={p:p.read_bytes() for p in (dist/'sports-daily').rglob('*.gz')}
  result=M['import_board'](payload,sport,reference,dist)
  assert result['matched']==(10 if sport=='football' else 0), (sport,result)
  assert result['supplementalMatches']==0
  assert all(p.read_bytes()==v for p,v in primary.items())
  for date,kickoff,mid in fixtures[:-2]:
   archive=dist/'odds-history'/sport/(date+'.json.gz')
   if sport=='football':
    assert {x['matchId'] for x in M['read'](archive,{})['records']}=={mid}
   else:assert not archive.exists()
  assert not list((dist/'moviodds-daily').rglob('*.gz'))
  assert not (dist/'odds-history'/sport/'2027-04-02.json.gz').exists()
  assert not (dist/'odds-history'/sport/'2026-12-07.json.gz').exists()
  if sport=='football':
   duplicate={**payload['matches'][0],'id':'other-d4'}
   conflict=M['import_board']({'matches':[payload['matches'][0],duplicate]},sport,reference,dist)
   assert conflict['matched']==0 and conflict['unmatchedReasons']['multiple_source_ids_for_fixture']==2
print('PASS football canonical +120 day coverage, wrong-date guard, no overlay expansion, sport isolation and ambiguity')

# Real local Git repositories exercise the stale-main transaction with no
# provider network, including a dirty worktree and a staged unrelated change.
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);origin=p/'origin.git';writer=p/'writer';work=p/'work'
 def local_git(root,*args):
  return subprocess.check_output(['git',*args],cwd=root,text=True,stderr=subprocess.PIPE).strip()
 local_git(p,'init','--bare','--initial-branch=main',str(origin))
 local_git(p,'clone',str(origin),str(writer))
 local_git(writer,'config','user.name','Offline Test')
 local_git(writer,'config','user.email','test@example.invalid')
 for path,content in [('scripts/free-odds-supplement.py','policy'),('scripts/api-lifecycle.py','lifecycle policy'),('.github/workflows/hourly-tennis-data.yml','workflow'),('data/free-odds-quota.json','{"slots":{}}'),('data/free-odds-last-attempt.json','{}'),('dist/fixture.txt','original')]:
  target=writer/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(content)
 local_git(writer,'add','.');local_git(writer,'commit','-m','Initial')
 local_git(writer,'push','origin','main')
 local_git(p,'clone',str(origin),str(work))
 original_head=local_git(work,'rev-parse','HEAD')
 (work/'dist/fixture.txt').write_text('unverified refresh')
 (work/'staged.txt').write_text('unrelated staged file');local_git(work,'add','staged.txt')
 original_status=local_git(work,'status','--porcelain')
 (writer/'other-code.txt').write_text('concurrent change')
 local_git(writer,'add','.');local_git(writer,'commit','-m','Concurrent source change');local_git(writer,'push','origin','main')
 remote_before=local_git(writer,'rev-parse','HEAD')
 ledger_path=work/'data/free-odds-quota.json';ticket=p/'ticket.json'
 with patch.dict(g,{'ROOT':work,'LEDGER':ledger_path,'TICKET':ticket,'now':lambda:now,'enabled':lambda:True}),patch.dict(os.environ,{'MOVIODDS_FREE_KEY':'synthetic-test-only','RALLYBOOK_API_LIFECYCLE_JSON':'{}','GITHUB_ACTIONS':'true','GITHUB_REF':'refs/heads/main','GITHUB_RUN_ID':'offline','GITHUB_RUN_ATTEMPT':'1'}):
  M['reserve']()
  result=M['read'](ticket,{})
  assert len(result['sports'])==5 and result['slot']==M['slot'](now)
  remote_after=local_git(origin,'rev-parse','main')
  assert local_git(origin,'rev-parse','main^')==remote_before
  assert local_git(origin,'diff-tree','--no-commit-id','--name-only','-r','main')=='data/free-odds-quota.json'
  assert len(M['report_ledger']()['slots'][M['slot'](now)])==5
  assert local_git(work,'rev-parse','HEAD')==original_head
  assert local_git(work,'status','--porcelain')==original_status
  assert ledger_path.read_text()=='{"slots":{}}' and (work/'dist/fixture.txt').read_text()=='unverified refresh'
  M['reserve']()
  assert not ticket.exists() and local_git(origin,'rev-parse','main')==remote_after
  local_git(writer,'pull','--ff-only','origin','main')
  (writer/'scripts/free-odds-supplement.py').write_text('changed reservation policy')
  local_git(writer,'add','.');local_git(writer,'commit','-m','Policy change');local_git(writer,'push','origin','main')
  policy_head=local_git(origin,'rev-parse','main')
  with patch.dict(g,{'now':lambda:now+dt.timedelta(hours=1)}):
   try:M['reserve']();raise AssertionError('Changed policy allowed a reservation')
   except M['ReservationError'] as e:assert e.exit_code==75 and 'policy changed' in str(e)
  assert not ticket.exists() and local_git(origin,'rev-parse','main')==policy_head
  assert local_git(work,'status','--porcelain')==original_status
  # Restore the collector but advance the lifecycle policy alone. The
  # checkout must refuse the reservation under changed shared policy.
  (writer/'scripts/free-odds-supplement.py').write_text('policy')
  (writer/'scripts/api-lifecycle.py').write_text('changed lifecycle policy')
  local_git(writer,'add','.');local_git(writer,'commit','-m','Lifecycle change');local_git(writer,'push','origin','main')
  policy_head=local_git(origin,'rev-parse','main')
  with patch.dict(g,{'now':lambda:now+dt.timedelta(hours=1)}):
   try:M['reserve']();raise AssertionError('Changed lifecycle allowed a reservation')
   except M['ReservationError'] as e:assert e.exit_code==75 and 'policy changed' in str(e)
  assert not ticket.exists() and local_git(origin,'rev-parse','main')==policy_head
  assert local_git(work,'status','--porcelain')==original_status
print('PASS: isolated current-main reservation preserves dirty worktree and index; same-hour and changed-policy guards')

# Distinguish genuine Double Chance from a combined goal-range offer.
# Test only observations already processed by the existing quote parser.
dc_stamp=M['instant']('2026-12-02T12:49:00Z')
dc_match={'id':'dc-1','home':'Home FC','away':'Away FC','league':'Test League','kickoff_utc':'2026-12-02T15:00:00Z',
 'group_status':{'dc':{'polled_at':dc_stamp.isoformat()}}}
dc_row={'id':'fixture-dc','a':'Home FC','b':'Away FC','competition':'Test League','start':dc_match['kickoff_utc']}
def dc_quote(label,**extra):
 return {'fixture_id':'dc-1','phase':'prematch','ts':(dc_stamp-dt.timedelta(minutes=10)).isoformat(),'odds_dec':1.8,'suspended':False,'group_name':'Double Chance','group_id':'dc','label':label,**extra}
def dc_audit(quotes,match=dc_match):
 source=__import__('collections').Counter();rejected=__import__('collections').Counter();accepted=[]
 for q in quotes:
  if q['group_name']=='Double Chance':
   source['exact']+=1
   r=M['market_row'](q,match,dc_row,'football',dc_stamp,rejected)
  else:
   source['combined']+=1
   r=M['market_row'](q,match,dc_row,'football',dc_stamp)
  if r:accepted.append(r)
 return M['football_double_chance_audit'](quotes,accepted,source,rejected,dc_stamp)
triplet=[dc_quote(s) for s in ('1X','12','X2')]
complete=dc_audit(triplet)
assert complete['state']=='source_recent_complete_set' and complete['confirmedRecentQuotes']==3
assert dc_audit(triplet[:2])['state']=='source_recent_partial_or_conflicting'
assert dc_audit(triplet+[dc_quote('1X',odds_dec=2.0)])['state']=='source_recent_partial_or_conflicting'
assert dc_audit(triplet,{**dc_match,'group_status':{}})['state']=='no_recent_confirmed_quotes'
assert dc_audit([dc_quote('1X',group_name='Double Chance/Goals Range')])['state']=='combined_only'
bad=dc_audit([dc_quote('1X',suspended=True),dc_quote('invalid')])
assert bad['state']=='no_accepted_full_match_quotes'
assert bad['rejectedExactQuotes']=={'suspended':1,'market_or_selection_unmapped':1}
assert dc_audit([])['state']=='no_exact_market'
assert M['football_double_chance_audit']({},[],__import__('collections').Counter(),{},dc_stamp)['state']=='invalid_quote_container'
catalog=[{'state':'matched','kickoffUtc':'2026-12-02T16:00:00Z','doubleChanceAudit':complete},
 {'state':'matched','kickoffUtc':'2026-12-02T17:00:00Z','doubleChanceAudit':bad},
 {'state':'review_only','kickoffUtc':'2026-12-02T12:00:00Z','doubleChanceAudit':complete}]
summary=M['football_double_chance_summary'](catalog,dt.date(2026,12,2))
assert summary['allMatched']['matchedFixtures']==2 and summary['todayMatched']['matchedFixtures']==1
assert summary['allMatched']['sourceExactQuotes']==5 and summary['todayMatched']['confirmedRecentQuotes']==3
print('PASS football exact Double Chance source coverage, combined market exclusion, rejected/stale/partial quotes and Bangkok date isolation')

# Live diagnostics show unmapped selections but not the original labels.
# Keep bounded, non-sensitive selection shape evidence without altering odds.
shape=M['football_double_chance_shape']
q=dc_quote('Home FC or Draw',side='1X',n2='1',line='Double Chance')
s=shape(q,dc_match)
assert s=='match_or_absent|prematch|label=home_name_draw|side=1x|n2=home_marker|line=market_marker|handicap=empty'
assert 'label=away_name_draw' in shape(dc_quote('Draw or Away FC'),dc_match)
assert 'label=both_team_names' in shape(dc_quote('Home FC or Away FC'),dc_match)
assert 'label=home_draw' in shape(dc_quote('Home / Tie'),dc_match)
assert 'label=x2' in shape(dc_quote('2X'),dc_match)
assert 'label=12' in shape(dc_quote('21'),dc_match)
assert 'label=other' in shape(dc_quote('DO_NOT_PUBLISH'),dc_match)
assert 'DO_NOT_PUBLISH' not in shape(dc_quote('DO_NOT_PUBLISH',side={'secret':'DO_NOT_PUBLISH'}),dc_match)
assert 'Home FC' not in s and 'dc-1' not in s
assert 'label=draw_marker' in shape(dc_quote('Draw'),dc_match)
assert 'label=away_marker' in shape(dc_quote('2'),dc_match)
assert 'other_period' in shape(dc_quote('1X',period='half-1'),dc_match)
# A newly recognized shape is still rejected by the unchanged parser.
assert M['market_row'](q,dc_match,dc_row,'football',dc_stamp) is None
bound=M['bounded_double_chance_shapes']
assert bound({'b':2,'a':2,'c':1},2)=={'counts':{'a':2,'b':2},'otherCount':1}
e={'state':'matched','kickoffUtc':'2026-12-02T12:00:00Z','doubleChanceAudit':{**bad,'unmappedSelectionShapes':{'counts':{s:2},'otherCount':1}}}
e2={'state':'matched','kickoffUtc':'2026-12-03T12:00:00Z','doubleChanceAudit':{**bad,'unmappedSelectionShapes':{'counts':{s:3},'otherCount':2}}}
summary=M['football_double_chance_summary']([e,e2],dt.date(2026,12,2))
assert summary['allMatched']['unmappedSelectionShapes']=={'counts':{s:5},'otherCount':3}
assert summary['todayMatched']['unmappedSelectionShapes']=={'counts':{s:2},'otherCount':1}
print('PASS bounded Double Chance selection shape evidence, non-sensitive categories and unchanged price acceptance')

# Reconstruct the six live diagnostic shapes (331 observations in the
# 2026-12-03 03:08 ICT board). No real quote prices are reconstructed.
observed=[('Home FC or Draw','1X'),('Home FC or Away FC','12'),('Draw or Away FC','X2')]
def observed_dc(phase='prematch'):
 return [dc_quote(label,n2=code,phase=phase,side='',line='',handicap=None) for label,code in observed]
for phase in ('prematch','inplay',None):
 match={**dc_match,'in_play':phase=='inplay'}
 quotes=observed_dc(phase)
 records=[M['market_row'](q,match,dc_row,'football',dc_stamp) for q in quotes]
 assert all(r is not None and r['market']=='doubleChance' for r in records)
 assert [r['selection'] for r in records]==['1X','12','X2']
 assert all(r['period']==('match-inplay' if phase=='inplay' else 'match') for r in records)
 assert M['complete_market_ids'](records,{'fixture-dc'})['doubleChance']=={'fixture-dc'}
 reversed_records=[M['market_row'](q,match,{**dc_row,'_movioddsReversed':True},'football',dc_stamp) for q in quotes]
 assert [r['selection'] for r in reversed_records]==['X2','12','1X']
for changes in ({'n2':'X2'},{'n2':''},{'label':'Unknown Club or Draw'},{'label':'Draw'},{'label':'1X','n2':'12'},{'side':'home'},{'line':'2.5'},{'handicap':0},{'group_name':'Double Chance/Goals Range'},{'period':'half-1'},{'suspended':True},{'fixture_id':'other'},{'ts':'2027-01-01T00:00:00Z'}):
 assert M['market_row']({**observed_dc()[0],**changes},dc_match,dc_row,'football',dc_stamp) is None,changes
assert M['market_row'](observed_dc()[0],{**dc_match,'group_status':{'dc':{'stale':True}}},dc_row,'football',dc_stamp) is None
assert M['market_row'](observed_dc()[0],{**dc_match,'group_status':{'dc':{'polled_at':'2027-01-01T00:00:00Z'}}},dc_row,'football',dc_stamp) is None
assert M['market_row'](observed_dc(None)[0],{**dc_match,'in_play':True},dc_row,'football',dc_stamp) is None
assert M['market_row'](observed_dc()[0],dc_match,dc_row,'tennis',dc_stamp) is None
assert dc_audit(observed_dc())['state']=='source_recent_complete_set'
assert dc_audit(observed_dc(),{**dc_match,'group_status':{}})['state']=='no_recent_confirmed_quotes'
print('PASS evidenced football Double Chance name/code agreement, reverse orientation, stale/conflicting/combined guards and complete triplets')

# Only explicit CEV women's scopes can equate terminal (W) and (Women).
for scope in ('cevcupwomen','cevchampionsleaguewomen'):
 assert M['team_key']('BKS Bielsko-Biala (Women)','volleyball',scope)==M['team_key']('BKS Bielsko Biala (W)','volleyball',scope)
 assert M['team_key']('Puijo','volleyball',scope)!=M['team_key']('Puijo (W)','volleyball',scope)
assert M['team_key']('Puijo (Women)','volleyball','cevcup')!=M['team_key']('Puijo (W)','volleyball','cevcup')

# Eleven exact-kickoff single-candidate cases retained in the Dec 3
# 12:06 ICT board. Preserve age, gender, group, and round restrictions.
women_league='U19 Euro Championship Qual Women'
women_rows=[
 ('Wales','Spain','A','08:30'),('Kosovo','Slovakia','A','12:00'),
 ('Greece','Poland','A','12:00'),('Israel','Italy','A','12:30'),
 ('Albania','Latvia','B','13:00'),('Moldova','Cyprus','B','13:00')]
tercera_rows=[
 ('Aoiz','CD Beti Onak','Aoiz','Beti Onak','11:00'),
 ('Huarte','Izarra','Huarte','Izarra','15:00'),
 ('Mutilvera','CD Pamplona','UD Mutilvera','Pamplona','15:30'),
 ('CF Gazte Berriak','CD Cortes','Gazte Berriak','CD Cortes','18:30'),
 ('Cirbonero','AD San Juan','CA Cirbonero','AD San Juan','18:30')]
cases=[]
for h,a,group,clock in women_rows:
 stamp='2026-12-03T'+clock+':00Z'
 cases.append(({'id':'w-'+h,'home':h+' U19 (W)','away':a+' U19 (W)','league':women_league,'kickoff_utc':stamp,'gender':'women'},
  {'id':'fixture-w-'+h,'a':h+' U19 (Women)','b':a+' U19 (Women)','competition':'UEFA European U19 Championship. Women (Qualification. Round 1. League '+group+')','start':stamp,'gender':'women'}))
for h,a,x,y,clock in tercera_rows:
 stamp='2026-12-03T'+clock+':00Z'
 cases.append(({'id':'t-'+h,'home':h,'away':a,'league':'Spain Tercera Group 15','kickoff_utc':stamp},
  {'id':'fixture-t-'+h,'a':x,'b':y,'competition':'Spain. Tercera Division RFEF. Group 15','start':stamp}))
sources=[m for m,r in cases];canonical=[r for m,r in cases]
valid,links,reasons=M['resolve_board'](sources,canonical,'football',{})
assert len(valid)==len(links)==11 and not reasons
for m,r in cases:
 assert links[m['id']]['id']==r['id'] and not links[m['id']]['_movioddsReversed']
 assert M['smart_bind'](m,M['mapping_index']([r,{**r,'id':'other'}],'football'),'football') is None
 assert M['smart_bind'](m,M['mapping_index']([{**r,'start':(M['instant'](r['start'])+dt.timedelta(minutes=5)).isoformat()}],'football'),'football') is None
 assert M['smart_bind'](m,M['mapping_index']([{**r,'a':r['a']+' U21'}],'football'),'football') is None
m,r=cases[0]
for wrong in ('UEFA European U19 Championship. Men (Qualification. Round 1. League A)','UEFA European U17 Championship. Women (Qualification. Round 1. League A)','UEFA European U19 Championship. Women (Qualification. Round 2. League A)'):
 assert M['smart_bind'](m,M['mapping_index']([{**r,'competition':wrong}],'football'),'football') is None
assert M['smart_bind'](m,M['mapping_index']([{**r,'gender':'men'}],'football'),'football') is None
m,r=cases[6]
assert M['smart_bind'](m,M['mapping_index']([{**r,'competition':'Spain. Tercera Division RFEF. Group 16'}],'football'),'football') is None
assert M['smart_bind'](m,M['mapping_index']([r],'basketball'),'basketball') is None
print('PASS eleven retained football U19 women and Tercera group 15 fixtures, ambiguity, age, gender, group and kickoff guards')

# Seven retained single-candidate cases; avoid unverified broader variants.
regional_cases=[
 ('Myanmar National League','Myanmar. Premier League','Ispe FC','Shan Utd','ISPE','Shan United','09:00'),
 ('Lebanon League','Lebanon. Premier League','Al Nejmeh','Riyadi Abbasiya','Al Nejmeh','Al Riyadi Al Abassiya','12:15'),
 ('Lebanon League','Lebanon. Premier League','Al Ansar Beirut','Jwaya FC','Al-Ansar Beirut','Jwaya','12:45'),
 ('Egypt Division 2','Egypt. Second Division - Group A','El Mansoura','El Seka El Hadid','El Mansoura SC','El Sekka El Hadid','12:30'),
 ('Egypt Division 2','Egypt. Second Division - Group A','Pharco FC','Ismaily SC','Pharco','Ismaily','12:30'),
 ('Brazil Campeonato Paraense U20','Brazil. Campeonato Paraense U20 (Play-off)','Paysandu U20','Capitao Poco EC U20','Paysandu U20','Capitao Poco U20','12:30'),
 ('Brazil Campeonato Paraense U20','Brazil. Campeonato Paraense U20 (Play-off)','Tesla PA U20','Tapajos U20','Tesla PA U20','Tapajos U20','18:00')]
pairs=[]
for i,(league,competition,h,a,x,y,clock) in enumerate(regional_cases):
 t='2026-12-03T'+clock+':00Z'
 pairs.append(({'id':'regional-'+str(i),'home':h,'away':a,'league':league,'kickoff_utc':t},
  {'id':'regional-fixture-'+str(i),'a':x,'b':y,'competition':competition,'start':t}))
sources=[m for m,r in pairs];rows=[r for m,r in pairs]
valid,links,reasons=M['resolve_board'](sources,rows,'football',{})
assert len(valid)==len(links)==7 and not reasons
for m,r in pairs:
 assert links[m['id']]['id']==r['id']
 assert M['smart_bind'](m,M['mapping_index']([r,{**r,'id':'duplicate'}],'football'),'football') is None
 assert M['smart_bind'](m,M['mapping_index']([{**r,'start':(M['instant'](r['start'])+dt.timedelta(minutes=5)).isoformat()}],'football'),'football') is None
 assert M['smart_bind']({**m,'country':'Myanmar'},M['mapping_index']([{**r,'country':'Japan'}],'football'),'football') is None
 assert M['smart_bind'](m,M['mapping_index']([r],'basketball'),'basketball') is None
for i,wrong in [(0,'Myanmar. First Division'),(1,'Lebanon. Second Division'),(3,'Egypt. Second Division - Group B'),(5,'Brazil. Campeonato Paraense U17 (Play-off)'),(5,'Brazil. Campeonato Paraense (Play-off)')]:
 m,r=pairs[i]
 assert M['smart_bind'](m,M['mapping_index']([{**r,'competition':wrong}],'football'),'football') is None
m,r=pairs[1]
assert M['smart_bind']({**m,'home':'Shabab Al-Sahel','away':'AC Tripoli'},M['mapping_index']([{**r,'a':'Shabab Al-Sahel','b':'Tripoli'}],'football'),'football') is None
print('PASS seven regional football alias cases, narrow division/age scopes, ambiguity and kickoff guards')

# A simulation can have the same kickoff and names as a real club fixture.
# Keep its source count visible without linking or writing its prices.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp)
 payload={'matches':[dict(dc_match,league='Esoccer Battle - 8 mins play',quotes=observed_dc())]}
 out=M['import_board'](payload,'football',dc_stamp,dist)
 assert out['sourceMatches']==0 and out['rawSourceMatches']==1 and out['excludedSimulated']==1 and out['newRecords']==0
 assert not list((dist/'odds-history').rglob('*.gz'))
for name in ('eFootball League','Virtual Football Cup','Simulated Reality League','E-Soccer Cup'):
 assert M['simulated_football'](name)
for name in ('FIFA Intercontinental Cup','Major League Soccer','English Football League'):
 assert not M['simulated_football'](name)
print('PASS simulated football separated from real source coverage before linking, no archive writes')

# A non-matching second row can reuse the canonical ID at another kickoff.
m,r=pairs[0]
for rows,sources in [([r,{**r,'a':'Other Club','start':'2026-12-04T10:00:00Z'}],[m]),([dict(r,sourceConflicts=True)],[m]),([r],[dict(m,sourceConflicts=True)])]:
 _,links,reasons=M['resolve_board'](sources,rows,'football',{})
 assert not links and reasons[str(m['id'])]=='conflicting_canonical_identity'
print('PASS football reused canonical IDs and source conflicts withheld')
summary_doc={'sport':'football','checkedAt':dc_stamp.isoformat(),'sourceCatalog':[{'state':'matched','league':'FIFA Intercontinental Cup'},{'state':'supplemental','league':'Esoccer Battle'}]}
legacy=M['football_mapping_summary'](summary_doc)
current=M['football_mapping_summary']({**summary_doc,'sourceCatalog':summary_doc['sourceCatalog'][:1],'excludedSimulated':summary_doc['sourceCatalog'][1:]})
assert legacy==current and legacy['eligible']==1 and legacy['catalogued']==2 and legacy['states']=={'matched':1} and legacy['sourceCheckedAt']==summary_doc['checkedAt']


# Six additional League Two candidates observed at the exact same kickoff.
for home,away,a,b in [
 ('Barnet','Rotherham','Barnet','Rotherham United'),
 ('Cheltenham','Rochdale','Cheltenham Town','Rochdale'),
 ('Chesterfield','Exeter','Chesterfield','Exeter City'),
 ('Gillingham','Swindon','Gillingham','Swindon Town'),
 ('Grimsby','Colchester','Grimsby Town','Colchester United'),
 ('Northampton','Fleetwood Town','Northampton Town','Fleetwood Town')]:
 src={'home':home,'away':away,'league':'England League 2','kickoff_utc':'2026-12-01T19:45:00Z'}
 dst={'id':'league-two-case','a':a,'b':b,'competition':'EFL League Two','start':src['kickoff_utc']}
 def checked_bind(source,rows):
  return M['smart_bind'](source,M['mapping_index'](rows,'football'),'football')
 assert checked_bind(src,[dst]),(src,dst)
 assert checked_bind(src,[{**dst,'a':b,'b':a}])['_movioddsReversed']
 assert not checked_bind(src,[dst,{**dst,'id':'duplicate'}])
 assert not checked_bind(src,[{**dst,'competition':'EFL League One'}])
 assert not checked_bind(src,[{**dst,'competition':'EFL League Two U21'}])
 assert not checked_bind(src,[{**dst,'competition':'EFL League Two Women'}])
 assert not checked_bind(src,[{**dst,'start':'2026-12-01T19:47:00Z'}])
print('PASS six retained League Two cases, orientation, competition qualifiers, ambiguity and time guards')

# Archived Dec 5 review evidence; exercise canonical orientation and exact division.
for league,home,away,start,competition,a,b in [
 ('Australian Championship', 'Broadmeadow Magic', 'South Melbourne', '2026-12-05T04:00:00Z', 'Australian Championship (Play-off)', 'Broadmeadow Magic', 'South Melbourne'),
 ('Japan J2-League', 'Fujieda MYFC', 'Blaublitz Akita', '2026-12-05T05:00:00Z', 'Japan. J-League Division 2', 'Fujieda MYFC', 'Blaublitz Akita'),
 ('Japan J2-League', 'Hokkaido Consadole Sapporo', 'Albirex Niigata', '2026-12-05T05:00:00Z', 'Japan. J-League Division 2', 'Consadole Sapporo', 'Albirex Niigata'),
 ('Japan J2-League', 'Tochigi City', 'Tegevajaro Miyazaki', '2026-12-05T05:00:00Z', 'Japan. J-League Division 2', 'Tochigi City', 'Tegevajaro Miyazaki'),
 ('Japan J2-League', 'Tokushima Vortis', 'Jubilo Iwata', '2026-12-05T05:00:00Z', 'Japan. J-League Division 2', 'Tokushima Vortis', 'Jubilo Iwata'),
 ('Japan J2-League', 'Ventforet Kofu', 'Sagan Tosu', '2026-12-05T05:00:00Z', 'Japan. J-League Division 2', 'Ventforet Kofu', 'Sagan Tosu'),
 ('Japan J2-League', 'Yokohama FC', 'Vanraure Hachinohe', '2026-12-05T05:00:00Z', 'Japan. J-League Division 2', 'Yokohama', 'Vanraure Hachinohe'),
 ('South Korea K League 1', 'FC Anyang', 'Gwangju FC', '2026-12-05T05:00:00Z', 'South Korea. K League 1 (Relegation Group)', 'Anyang', 'Gwangju'),
 ('South Korea K League 1', 'Gimcheon Sangmu FC', 'Pohang Steelers', '2026-12-05T05:00:00Z', 'South Korea. K League 1 (Relegation Group)', 'Gimcheon Sangmu', 'Pohang Steelers'),
 ('South Korea K League 1', 'Jeju SK', 'Bucheon FC 1995', '2026-12-05T05:00:00Z', 'South Korea. K League 1 (Relegation Group)', 'Jeju SK', 'Bucheon 1995'),
 ('Japan J3-League', 'FC Gifu', 'Reilac Shiga', '2026-12-05T05:00:00Z', 'Japan. J3 League', 'Gifu', 'Reilac Shiga'),
 ('Japan J3-League', 'Giravanz Kitakyushu', 'Tochigi SC', '2026-12-05T05:00:00Z', 'Japan. J3 League', 'Giravanz Kitakyushu', 'Tochigi'),
 ('Japan J3-League', 'Matsumoto Y FC', 'Kochi United', '2026-12-05T05:00:00Z', 'Japan. J3 League', 'Matsumoto Yamaga', 'Kochi United'),
 ('Vietnam V-League 2', 'Lam Dong', 'Hung Yen FC', '2026-12-05T08:30:00Z', 'Vietnam. V-League. Division 2', 'Lam Dong', 'Hung Yen'),
 ('Indonesia Liga Nusantara', 'PSN Ngada', 'Perseden Denpasar', '2026-12-05T08:30:00Z', 'Indonesia. Liga Nusantara (First stage)', 'PSN Ngada', 'Perseden Denpasar'),
 ('Indonesia Super League', 'Persijap Jepara', 'Arema FC', '2026-12-05T08:30:00Z', 'Indonesia. Super League', 'Persijap Jepara', 'Arema'),
 ('Malaysia Super League', 'Sabah FC', 'Melaka FC', '2026-12-05T09:00:00Z', 'Malaysia. SuperLeague', 'Sabah', 'Melaka'),
 ('Romania Liga II', 'CSM Resita', 'CS Dinamo Bucuresti', '2026-12-05T09:00:00Z', 'Romania. Liga 2', 'Resita', 'CS Dinamo Bucuresti'),
 ('Romania Liga II', 'CSC Dumbravita', 'AFC Metalul Buzau', '2026-12-05T09:00:00Z', 'Romania. Liga 2', 'Dumbravita', 'Metalul Buzau'),
 ('Romania Liga II', 'FC Bihor Oradea', 'Metaloglobus Bucuresti', '2026-12-05T09:00:00Z', 'Romania. Liga 2', 'Bihor Oradea', 'CS Metaloglobus Bucuresti'),
 ('Romania Liga II', 'SCM Ramnicu Valcea', 'CSC 1599 Selimbar', '2026-12-05T09:00:00Z', 'Romania. Liga 2', 'Ramnicu Valcea', 'CSC 1599 Selimbar'),
 ('Indonesia Super League', 'Garudayaksa', 'Borneo FC', '2026-12-05T12:00:00Z', 'Indonesia. Super League', 'Garuda Yaksa', 'Borneo'),
 ('Indonesia Super League', 'Java United FC', 'PSIM Yogyakarta', '2026-12-05T12:00:00Z', 'Indonesia. Super League', 'Java United', 'PSIM Yogyakarta'),
]:
 src=dict(id='source',league=league,home=home,away=away,kickoff_utc=start)
 dst=dict(id='canonical',competition=competition,a=a,b=b,start=start)
 def one(source,fixtures):
  return M['resolve_board']([source],fixtures,'football',{})[1].get('source')
 assert one(src,[dst])['_movioddsReversed'] is False,(league,a,b)
 assert one(dict(src,home=away,away=home),[dst])['_movioddsReversed'] is True
 assert not one(src,[dst,dict(dst,id='other')])
 assert not one(src,[dict(dst,competition=competition+' U19')])
 assert not one(src,[dict(dst,start=(M['instant'](start)+dt.timedelta(minutes=2)).isoformat())])
print('PASS Dec 5 retained football division mappings, reverse orientation and ambiguity controls')

for item,expect in [
 ({'label':'Under 2.75'},('Under',2.75)),
 ({'side':'Over','label':'2.5','line':2.5},('Over',2.5)),
 ({'side':'Under','label':'Over 2.5'},None),
 ({'side':'Over','label':'Over 2.5','line':3.5},None),
 ({'side':'Under','line':'2,2.5'},None),
 ({'label':'Exactly 2'},None),
 ({'side':'Over','line':2.5,'handicap':-2.5},None),
]:
 quote=dict(dc_quote(''),group_name='Alternative Total Goals',**{k:v for k,v in item.items() if k!='label'})
 if 'label' in item:quote['label']=item['label']
 r=M['market_row'](quote,dc_match,dc_row,'football',dc_stamp)
 assert ((r['selection'],r['line']) if r else None)==expect
 assert not M['market_row'](dict(quote,group_name='Alternative Team Total Goals'),dc_match,dc_row,'football',dc_stamp)
print('PASS full-match alternative goal lines require consistent direction, line and scope')

for params,expected in [
 ({'label':dc_match['home']+' -0.75'},('A',-0.75)),
 ({'label':dc_match['away']+' +0.75','side':'Away','handicap':0.75},('B',-0.75)),
 ({'label':dc_match['away']+' +0.75','side':'Home'},None),
 ({'label':'Away +0.75','handicap':-0.75},None),
 ({'label':'Away','line':'0,0.5'},None),
]:
 r=M['market_row']({**dc_quote(''),**params,'group_name':'Asian Handicap'},dc_match,dc_row,'football',dc_stamp)
 assert ((r['selection'],r['line']) if r else None)==expected
 if r:assert r['sourceMarketName']=='asian handicap'
print('PASS unambiguous signed Asian handicap name, side agreement, line and units')

# ESPN tournament draws can have numeric source IDs for TBD Home/TBD Away
# and a placeholder event timestamp even while the official clock is null.
fixture={'id':'espn-football-401912259','start':'2027-02-03T20:00Z','competition':'Coppa Italia','provider':'ESPN','time':'03:00','a':'Team B','b':'Team A'}
quote_match={'id':'test-pending','league':'Coppa Italia','kickoff_utc':fixture['start'],'home':'Team A','away':'Team B'}
for changes in ({'time':None},{'a':'TBD Home'},{'b':'TBD Away'},{'kickoffConfirmed':False}):
 provisional=dict(fixture)
 provisional.update(changes)
 source={**quote_match,'home':provisional['b'],'away':provisional['a']}
 _,linked,reasons=M['resolve_board']([source],[provisional],'football',{})
 assert not linked and reasons[source['id']]=='unconfirmed_participants_or_kickoff'
 assert M['resolve_board']([quote_match],[fixture],'football',{})[1][quote_match['id']]['id']==fixture['id']
print('PASS future football ESPN draws and unconfirmed kickoff cannot acquire a canonical price')

# Reconstructed Dec 5 09:15 ICT single-candidate review observations.
# No inferred result or quote prices; retain all identity guards.
dec5_cases=[
 ('England Championship','EFL Championship','Bristol City','Swansea','Bristol City','Swansea City','12:30','England'),
 ('England Championship','EFL Championship','Middlesbrough','Derby','Middlesbrough','Derby County','12:30','England'),
 ('England Championship','EFL Championship','Watford','Millwall','Watford','Millwall','12:30','England'),
 ('Germany Bundesliga II','2. Bundesliga','Kaiserslautern','Greuther Furth','Kaiserslautern','SpVgg Greuther Fürth','12:00','Germany'),
 ('Germany Bundesliga II','2. Bundesliga','Nurnberg','Bochum','1. FC Nürnberg','VfL Bochum','12:00','Germany'),
 ('South Africa Diski Challenge','South Africa. Diski Challenge','Kruger United Reserves','Stellenbosch FC Reserves','Kruger United II','Stellenbosch II','08:00','South Africa'),
 ('South Africa Diski Challenge','South Africa. Diski Challenge','Polokwane City Reserves','Kaizer Chiefs Reserves','Polokwane City II','Kaizer Chiefs II','10:30','South Africa'),
 ('Türkiye 2 Lig Beyaz','Turkey. TFF 2. Lig - White Group','Adana Demirspor','Corluspor 1947','Adana Demirspor','Corluspor 1947','10:00','Turkey'),
 ('Türkiye 2 Lig Beyaz','Turkey. TFF 2. Lig - White Group','Inegol Kafkasspor','Elazigspor','Inegol Kafkasspor','Elazigspor','10:00','Turkey'),
 ('Türkiye 3.Lig Group 1','Turkey. TFF 3. Lig. Group 1','Inkilap','Beykoz Anadoluspor','Inkilap','Beykoz Anadoluspor','12:00','Turkey'),
 ('Myanmar National League','Myanmar. Premier League','Sagaing United FC','Hantharwady United','Sagaing United','Hantharwady United','09:30','Myanmar'),
 ('CAF Confederations Cup','CAF Confederation Cup, 2026-27 CAF Confederation Cup - Group C','Red Arrows FC','AS Maniema Union','Red Arrows','AS Maniema Union','13:00',None),
 ('CAF Confederations Cup','CAF Confederation Cup, 2026-27 CAF Confederation Cup - Group C','Singida Black Stars','CR Belouizdad','Singida Black Stars','CR Belouizdad','13:00',None),
 ('CAF Champions League','CAF Champions League, 2026-27 CAF Champions League - Group C','Orlando Pirates','RSB Berkane','Orlando Pirates','RSB Berkane','13:00',None)]
dec5_pairs=[]
for i,(league,comp,h,a,x,y,clock,country) in enumerate(dec5_cases):
 t='2026-12-05T'+clock+':00Z'
 dec5_pairs.append((dict(id='dec5-'+str(i),league=league,home=h,away=a,kickoff_utc=t,country=country),
  dict(id='dec5-fixture-'+str(i),competition=comp,a=x,b=y,start=t,country=country)))
valid,links,reasons=M['resolve_board']([m for m,r in dec5_pairs],[r for m,r in dec5_pairs],'football',{})
assert len(valid)==len(links)==14 and not reasons,(len(links),reasons)
for m,r in dec5_pairs:
 def lookup(source,rows):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert lookup(m,[r])['id']==r['id']
 assert lookup({**m,'home':m['away'],'away':m['home']},[r])['_movioddsReversed']
 assert not lookup(m,[r,{**r,'id':'duplicate'}])
 assert not lookup(m,[{**r,'sourceConflicts':['test']}])
 assert not lookup(m,[{**r,'start':(M['instant'](r['start'])+dt.timedelta(minutes=2)).isoformat()}])
 assert not lookup(m,[{**r,'competition':r['competition']+' U19'}])
 assert not M['smart_bind'](m,M['mapping_index']([r],'basketball'),'basketball')
for i,wrong in [(0,'EFL League One'),(3,'Bundesliga'),(5,'South Africa Premier League'),(7,'Turkey. TFF 2. Lig - Red Group'),(9,'Turkey. TFF 3. Lig. Group 2'),(10,'Myanmar First Division'),(11,'CAF Champions League, 2026-27 CAF Champions League - Group C')]:
 m,r=dec5_pairs[i]
 assert not M['smart_bind'](m,M['mapping_index']([{**r,'competition':wrong}],'football'),'football')
m,r=dec5_pairs[5]
assert not M['smart_bind'](m,M['mapping_index']([{**r,'a':'Kruger United','b':'Stellenbosch FC'}],'football'),'football')
print('PASS fourteen retained Dec 5 football cases, reserve scope, competition group, reverse orientation and duplicate guards')

# Rejection categories reveal the structural mismatch without publishing
# team names, raw line values, provider IDs or source prices.
line_shape=M['football_line_rejection_shape']
line_q={'label':'Home FC -0.75','side':'H','n2':'1','line':'0,0.5','handicap':-0.75,'phase':'prematch'}
assert line_shape(line_q,dc_match)=='match_or_absent|prematch|label=home_name_signed_negative|side=home_marker|n2=unsigned_number|line=split_line|handicap=signed_negative|line_relation=scalar_agreement_midpoint_disagreement'
assert 'label=away_name_signed_positive' in line_shape({'label':'Away FC +0.75'},dc_match)
assert 'label=over_unsigned_number' in line_shape({'label':'Over 2.75'},dc_match)
assert 'label=under_split_line' in line_shape({'label':'Under 2/2.5'},dc_match)
assert 'line=market_marker' in line_shape({'line':'Goal Line'},dc_match)
assert 'line=zero' in line_shape({'line':0},dc_match)
assert 'side=other' in line_shape({'side':True},dc_match)
assert 'other_period|inplay' in line_shape({'period':'half-1','phase':'inplay'},dc_match)
assert 'label=other' in line_shape({'label':'PRIVATE_UNEXPECTED_LABEL'},dc_match)
assert 'PRIVATE_UNEXPECTED_LABEL' not in line_shape({'label':'PRIVATE_UNEXPECTED_LABEL','side':{'secret':'PRIVATE_UNEXPECTED_LABEL'}},dc_match)
assert 'Home FC' not in line_shape(line_q,dc_match) and '0.75' not in line_shape(line_q,dc_match)
for group in ('Handicap 2-Way','Asian Handicap','Goal Line'):
 q={**dc_quote('Home FC -0.75'),'group_name':group,'line':'0,0.5'}
 assert M['market_row'](q,dc_match,dc_row,'football',dc_stamp) is None
assert M['bounded_double_chance_shapes']({'a':4,'b':2,'c':1},2)=={'counts':{'a':4,'b':2},'otherCount':1}
print('PASS bounded football line-market rejection diagnostics, numeric/split shape privacy and unchanged parser guards')


# Five further retained same-kickoff single-candidate cases, Dec 5 09:15 ICT.
for i,(league,comp,h,a,x,y,clock,country,wrong) in enumerate([
 ('Romania Liga II','Romania. Liga 2','Cetatea 1932 Suceava','CS Afumati','Cetatea Suceava','Afumati','09:00','Romania','Romania. Liga 1'),
 ('Romania Liga II','Romania. Liga 2','CSA Steaua Bucuresti','FC Unirea 2004 Slobozia','CSA Steaua','Unirea Slobozia','12:30','Romania','Romania. Liga 3'),
 ('Greece Super League 2','Greece. SuperLeague 2','Hellas Syrou','Asteras Tripolis B','Ellas Syrou','Asteras Tripolis II','11:00','Greece','Greece. SuperLeague 1'),
 ('Greece Super League 2','Greece. SuperLeague 2','Panthrakikos','Anagennisi Karditsas','Panthrakikos','Anagennisi Karditsa','13:00','Greece','Greece. SuperLeague 1'),
 ('Spain Segunda Division RFEF Group 3','Spain. Segunda Division RFEF. Group 3','Elche Ilicitano','Real Murcia B','Elche Ilicitano','Real Murcia II','10:00','Spain','Spain. Segunda Division RFEF. Group 4'),
]):
 t='2026-12-05T'+clock+':00Z'
 m=dict(id='extra-dec5-'+str(i),league=league,home=h,away=a,kickoff_utc=t,country=country)
 r=dict(id='extra-dec5-fixture-'+str(i),competition=comp,a=x,b=y,start=t,country=country)
 def lookup(source,rows):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert lookup(m,[r])['id']==r['id'],(league,h,a)
 assert lookup({**m,'home':a,'away':h},[r])['_movioddsReversed']
 assert not lookup(m,[r,{**r,'id':'duplicate'}])
 assert not lookup(m,[{**r,'competition':wrong}])
 assert not lookup(m,[{**r,'sourceConflicts':['test']}])
 assert not lookup(m,[{**r,'country':'Japan'}])
 assert not lookup(m,[{**r,'start':(M['instant'](r['start'])+dt.timedelta(minutes=2)).isoformat()}])
 if i in (2,4):
  assert not lookup(m,[{**r,'b':y.removesuffix(' II')}])
print('PASS five additional December 5 scoped fixture identities and negative guards')


# Country-qualified short league labels and exact scoped variants from
# the retained December 5 review. Never infer country from a club name.
for i,(league,comp,h,a,x,y,clock,country,wrong) in enumerate([
 ('France Ligue 2','Ligue 2','Dunkerque','Red Star FC 93','Dunkerque','Red Star FC 93','13:00','France','Ligue 1'),
 ('Spain Segunda','LALIGA 2','Real Sociedad B','Leganes','Real Sociedad II','Leganés','13:00','Spain','LALIGA'),
 ('England National League','National League','Gateshead','Hornchurch FC','Gateshead','AFC Hornchurch','12:30','England','National League South'),
 ('Türkiye 2 Lig Beyaz','Turkey. TFF 2. Lig - White Group','68 Aksaray Belediyespor','Sanliurfaspor','68 Aksarayspor','Sanliurfaspor','10:00','Turkey','Turkey. TFF 2. Lig - Red Group'),
]):
 t='2026-12-05T'+clock+':00Z'
 m=dict(id='country-dec5-'+str(i),league=league,home=h,away=a,kickoff_utc=t,country=country)
 r=dict(id='country-dec5-fixture-'+str(i),competition=comp,a=x,b=y,start=t,country=country)
 def lookup(source,rows):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert lookup(m,[r])['id']==r['id'],(league,h,a)
 assert lookup({**m,'home':a,'away':h},[r])['_movioddsReversed']
 assert not lookup(m,[r,{**r,'id':'duplicate'}])
 assert not lookup(m,[{**r,'competition':wrong}])
 assert not lookup(m,[{**r,'country':'Japan'}])
 assert not lookup(m,[{**r,'sourceConflicts':['test']}])
 assert not lookup(m,[{**r,'start':(M['instant'](r['start'])+dt.timedelta(minutes=2)).isoformat()}])
 if i<3:
  assert not lookup(m,[{**r,'country':None}])
 if i==1:
  assert not lookup(m,[{**r,'a':'Real Sociedad'}])
print('PASS four further country and division scoped football fixture reviews')


# The Dec 5 10:13 ICT audit identifies split-label and split-line shapes.
# These synthetic cases validate the numerical agreement required before
# accepting them; the audit alone does not establish actual numeric values.
midpoint=M['football_split_midpoint']
for value,expect in [('2,2.5',2.25),('2.5/3',2.75),('-0.5,-1',-0.75),('0,-0.5',-0.25),('0,+0.5',0.25),('2,3',None),('-0.5,+0.5',None),('-0.5,1',None),('2.25,2.75',None),('2,2.5,3',None),('2,2',None),(2.25,None)]:
 assert midpoint(value)==expect,(value,expect)
for side in ('Over','Under'):
 base={**dc_quote(''),'group_name':'Goal Line','side':side,'line':'2,2.5','handicap':2.25}
 r=M['market_row'](base,dc_match,dc_row,'football',dc_stamp)
 assert r and r['selection']==side and r['line']==2.25 and r['unit']=='goals'
 for group in ('Goal Line','Alternative Goal Line'):
  for label in ('',side,side[0]):
   alt=M['market_row']({**base,'group_name':group,'label':label},dc_match,dc_row,'football',dc_stamp)
   assert alt and alt['selection']==side and alt['line']==2.25 and alt['unit']=='goals'
 for changed in ({'handicap':None},{'handicap':2.75},{'line':'2,3'},{'label':'Team Total'},{'label':'Under' if side=='Over' else 'Over'},{'side':''},{'group_name':'Alternative Team Total Goals'},{'period':'half-1'}):
  assert not M['market_row']({**base,**changed},dc_match,dc_row,'football',dc_stamp),changed
for group in ('Asian Handicap','Alternative Asian Handicap'):
 for side,label,line,selection in [('Home FC','-0.5,-1',-0.75,'A'),('Away FC','+0.5,+1',0.75,'B')]:
  base={**dc_quote(label),'group_name':group,'side':side,'line':line,'handicap':line}
  r=M['market_row'](base,dc_match,dc_row,'football',dc_stamp)
  assert r and r['selection']==selection and r['line']==-0.75 and r['sourceMarketName']=='asian handicap'
  rev=M['market_row'](base,dc_match,{**dc_row,'a':'Away FC','b':'Home FC','_movioddsReversed':True},'football',dc_stamp)
  assert rev and rev['selection']==('B' if selection=='A' else 'A') and rev['line']==0.75
  for changed in ({'handicap':None},{'line':None},{'line':-line},{'handicap':-line},{'side':'Unknown'},{'label':'0,1'},{'label':'-0.5,1'},{'group_name':'Handicap 2-Way'},{'period':'half-1'}):
   assert not M['market_row']({**base,**changed},dc_match,dc_row,'football',dc_stamp),changed
print('PASS independently corroborated football split lines, reverse orientation and rejection controls')


# Retained December 5 10:13 ICT same-kickoff single-candidate reviews.
for i,(league,comp,h,a,x,y,country,wrong) in enumerate([
 ('Italy Serie B','Italian Serie B','Mantova','Ascoli','Mantova','Ascoli','Italy','Italian Serie A'),
 ('Italy Serie B','Italian Serie B','Modena','Arezzo','Modena','Arezzo','Italy','Italian Serie C'),
 ('India Super League','Indian Super League','Inter Kashi FC','Mohun Bagan SG','Inter Kashi','Mohun Bagan Super Giant','India','India I League'),
]):
 t='2026-12-05T14:00:00Z'
 m=dict(id='horizon-dec5-'+str(i),league=league,home=h,away=a,kickoff_utc=t,country=country)
 r=dict(id='horizon-dec5-fixture-'+str(i),competition=comp,a=x,b=y,start=t,country=country)
 def lookup(source,rows):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert lookup(m,[r])['id']==r['id'],(league,h,a)
 assert lookup({**m,'home':a,'away':h},[r])['_movioddsReversed']
 assert not lookup(m,[r,{**r,'id':'duplicate'}])
 assert not lookup(m,[{**r,'competition':wrong}])
 assert not lookup(m,[{**r,'country':'Japan'}])
 assert not lookup(m,[{**r,'sourceConflicts':['test']}])
 assert not lookup(m,[{**r,'start':(M['instant'](t)+dt.timedelta(minutes=2)).isoformat()}])
stamp='2026-12-05T03:13:20+00:00'
summary=M['football_mapping_summary']({'sport':'football','checkedAt':stamp,'sourceCatalog':[
 {'league':'Italy Serie B','kickoffUtc':'2026-12-05T14:00:00Z','state':'matched'},
 {'league':'Italy Serie B','kickoffUtc':'2026-12-05T18:00:00Z','state':'supplemental'},
 {'league':'Italy Serie B','kickoffUtc':'2026-12-09T14:00:00Z','state':'unmatched'},
 {'league':'eSoccer','kickoffUtc':'2026-12-05T14:00:00Z','state':'matched'},
]})
horizon=summary['dateCoverage']
assert horizon['referenceDate']=='2026-12-05' and horizon['timezone']=='Asia/Bangkok'
assert horizon['byHorizon']['today']['total']==1
assert horizon['byHorizon']['next_1_to_3_days']['states']=={'supplemental':1}
assert horizon['byHorizon']['next_4_to_7_days']['states']=={'unmatched':1}
assert horizon['overlayWindow']['total']==2 and horizon['overlayWindow']['canonicalOrSupplementalPct']==100
assert summary['eligible']==3 and summary['excludedSimulated']==1
print('PASS retained Italy/India identities and Bangkok-date aggregate mapping coverage')


# Aggregate league gaps by Bangkok horizon, not by provider-wide denominator.
league_stamp=M['instant']('2026-12-05T03:13:20Z')
league_catalog=[
 {'league':'League A','kickoffUtc':'2026-12-05T14:00:00Z','state':'matched'},
 {'league':'League A','kickoffUtc':'2026-12-05T14:00:00Z','state':'supplemental'},
 {'league':'League A','kickoffUtc':'2026-12-05T14:00:00Z','state':'review_only'},
 {'league':'League B','kickoffUtc':'2026-12-09T14:00:00Z','state':'unmatched'},
 {'league':'League B','kickoffUtc':'2026-12-09T14:00:00Z','state':'unmatched'},
 {'league':'League C','kickoffUtc':'2026-12-09T14:00:00Z','state':'matched'},
 {'league':'League A','kickoffUtc':'2026-12-05T18:00:00Z','state':'unmatched'},
 {'league':'<private>','kickoffUtc':'2026-12-09T14:00:00Z','state':'unmatched'},
 {'league':'League X','kickoffUtc':'invalid','state':'unmatched'},
 {'league':'League Y','kickoffUtc':'2026-12-04T14:00:00Z','state':'unmatched'},
 {'league':'eSoccer','kickoffUtc':'2026-12-05T14:00:00Z','state':'unmatched'},
]
lg=M['football_mapping_summary']({'sport':'football','checkedAt':league_stamp.isoformat(),'sourceCatalog':league_catalog})['leagueGapsByHorizon']
assert lg['today']['rows']==[{'league':'League A','total':3,'matched':1,'supplemental':1,'reviewOnly':1,'unmatched':0,'gapTo80':1}]
assert lg['next_1_to_3_days']['rows'][0]['gapTo80']==1
assert lg['next_4_to_7_days']['leagueCount']==2 and [r['league'] for r in lg['next_4_to_7_days']['rows']]==['League B','League C']
assert lg['next_4_to_7_days']['rows'][0]['gapTo80']==2
assert lg['next_4_to_7_days']['rows'][1]['gapTo80']==0
assert len(M['football_league_gap_summary']([{'league':str(i),'kickoffUtc':'2026-12-09T14:00:00Z','state':'unmatched'} for i in range(60)],league_stamp)['next_4_to_7_days']['rows'])==50
canonical=M['football_mapping_summary']({'sport':'football','checkedAt':league_stamp.isoformat(),'sourceCatalog':league_catalog})['canonicalLeagueGapsByHorizon']
assert canonical['today']['rows'][0]['gapTo80']==2
assert lg['today']['rows'][0]['gapTo80']==1
# A fully supplemental league meets the combined target but has no canonical coverage.
supp=[{'league':'Supplemental only','kickoffUtc':'2026-12-05T14:00:00Z','state':'supplemental'} for _ in range(5)]
assert M['football_league_gap_summary'](supp,league_stamp)['today']['rows'][0]['gapTo80']==0
assert M['football_league_gap_summary'](supp,league_stamp,canonical_only=True)['today']['rows'][0]['gapTo80']==4
print('PASS aggregate league gap ranking by Bangkok horizon, independent canonical target and bounded publication')


# Retained MoviOdds board 10:13 ICT and canonical Dec 9/10 Bangkok dates.
# These are archived fixture observations, not externally verified schedules.
ucl_cases=[
 ('08','17:45','Villarreal','Sabah','Villarreal','Sabah FK'),
 ('08','17:45','Viking FK','Feyenoord','Viking FK','Feyenoord Rotterdam'),
 ('08','20:00','Bayern Munich','Slavia Prague','Bayern Munich','Slavia Prague'),
 ('08','20:00','Barcelona','Man City','Barcelona','Manchester City'),
 ('08','20:00','Roma','Sporting','AS Roma','Sporting CP'),
 ('08','20:00','Aston Villa','PSG','Aston Villa','Paris Saint-Germain'),
 ('08','20:00','Man Utd','RB Leipzig','Manchester United','RB Leipzig'),
 ('08','20:00','Napoli','Club Brugge','Napoli','Club Brugge'),
 ('08','20:00','AEK Athens','Galatasaray','AEK Athens','Galatasaray'),
 ('09','17:45','Real Betis','Como','Real Betis','Como'),
 ('09','17:45','Slovan Bratislava','Shakhtar Donetsk','Slovan Bratislava','Shakhtar Donetsk'),
 ('09','20:00','Liverpool','FC Porto','Liverpool','FC Porto'),
 ('09','20:00','Arsenal','Real Madrid','Arsenal','Real Madrid'),
 ('09','20:00','Borussia Dortmund','Inter Milan','Borussia Dortmund','Internazionale'),
 ('09','20:00','PSV','Atletico Madrid','PSV Eindhoven','Atlético Madrid'),
 ('09','20:00','VfB Stuttgart','Lille','VfB Stuttgart','Lille'),
 ('09','20:00','LASK Linz','Fenerbahce','LASK Linz','Fenerbahce'),
 ('09','20:00','Lens','Bodo/Glimt','Lens','Bodo/Glimt'),
]
ucl_pairs=[]
for i,(daynum,clock,h,a,x,y) in enumerate(ucl_cases):
 t='2026-12-'+daynum+'T'+clock+':00Z'
 m=dict(id='ucl-source-'+str(i),league='UEFA Champions League',home=h,away=a,kickoff_utc=t)
 r=dict(id='ucl-fixture-'+str(i),competition='UEFA Champions League, League Phase',a=x,b=y,start=t)
 ucl_pairs.append((m,r))
valid,links,reasons=M['resolve_board']([m for m,r in ucl_pairs],[r for m,r in ucl_pairs],'football',{})
assert len(valid)==len(links)==18 and not reasons,(len(links),reasons)
for m,r in ucl_pairs:
 def lookup(source,rows):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert lookup(m,[r])['id']==r['id']
 assert lookup({**m,'home':m['away'],'away':m['home']},[r])['_movioddsReversed']
 assert not lookup(m,[r,{**r,'id':'duplicate'}])
 assert not lookup(m,[{**r,'sourceConflicts':['test']}])
 assert not lookup(m,[{**r,'start':(M['instant'](r['start'])+dt.timedelta(minutes=2)).isoformat()}])
 for wrong in ('UEFA Europa League, League Phase','UEFA Conference League, League Phase','UEFA Womens Champions League, League Phase','UEFA Youth League','AFC Champions League Elite, League Stage','UEFA Champions League, Qualification'):
  assert not lookup(m,[{**r,'competition':wrong}])
print('PASS 18 retained UCL league-phase fixture identities, duplicate, reverse, scope and kickoff guards')


# Retained Dec 10/11 Bangkok archive. Distinct provider rows that normalize
# to the same match must remain in review. No selection based on provider.
europe_cases=[
 ('UEFA Europa League','10','17:45','AZ','SK Sturm Graz','AZ Alkmaar','SK Sturm Graz','AZ','Sturm'),
 ('UEFA Europa League','10','17:45','Marseille','Celta Vigo','Marseille','Celta Vigo','Olympique Marseille','Celta de Vigo'),
 ('UEFA Europa League','10','17:45','Rennes','Dinamo Zagreb','Stade Rennais','Dinamo Zagreb','Stade Rennes','Dinamo Zagreb'),
 ('UEFA Europa League','10','17:45','Anderlecht','TSG Hoffenheim','Anderlecht','TSG Hoffenheim','Anderlecht','Hoffenheim'),
 ('UEFA Europa League','10','17:45','NK Celje','Olympiacos','NK Celje','Olympiacos','Celje','Olympiacos'),
 ('UEFA Europa League','10','17:45','Jagiellonia Bialystok','Crystal Palace','Jagiellonia Bialystok','Crystal Palace','Jagiellonia','Crystal Palace'),
 ('UEFA Europa League','10','17:45','Omonia Nicosia','Celtic','Omonia Nicosia','Celtic',None,None),
 ('UEFA Europa League','10','17:45','Hapoel Beer Sheva','Juventus',"Hapoel Be'er",'Juventus','Hapoel Beer Sheva','Juventus'),
 ('UEFA Europa League','10','17:45','Ararat Armenia','NEC','Ararat-Armenia','NEC Nijmegen',None,None),
 ('UEFA Europa League','10','20:00','Bayer Leverkusen','Besiktas','Bayer Leverkusen','Besiktas','Bayer 04 Leverkusen','Besiktas'),
 ('UEFA Europa League','10','20:00','Benfica','OFI Crete','Benfica','OFI Crete','Benfica','OFI'),
 ('UEFA Europa League','10','20:00','AC Milan','Sunderland','AC Milan','Sunderland','Milan','Sunderland'),
 ('UEFA Europa League','10','20:00','Lyon','Union Saint Gilloise','Lyon','Union St.-Gilloise','Olympique Lyon','Union Saint-Gilloise'),
 ('UEFA Europa League','10','20:00','Real Sociedad','Torreense','Real Sociedad','Torreense',None,None),
 ('UEFA Europa League','10','20:00','FC Salzburg','Sparta Prague','RB Salzburg','Sparta Prague',None,None),
 ('UEFA Europa League','10','20:00','Lech Poznan','Ferencvarosi TC','Lech Poznan','Ferencvaros','Lech','Ferencvarosi'),
 ('UEFA Europa League','10','20:00','Bournemouth','Viktoria Plzen','AFC Bournemouth','Viktoria Plzen','Bournemouth','Viktoria Plzen'),
 ('UEFA Europa League','10','20:00','Levski Sofia','Lillestrom','Levski Sofia','Lillestrom','Levski','Lillestrom'),
 ('UEFA Conference League','10','15:30','Kairat Almaty','CS U Craiova','Kairat Almaty','Universitatea Craiova','Kairat','Craiova'),
 ('UEFA Conference League','10','17:45','SC Freiburg','Panathinaikos','SC Freiburg','Panathinaikos','Freiburg','Panathinaikos'),
 ('UEFA Conference League','10','17:45','FC Copenhagen','Lugano','F.C. København','FC Lugano','Copenhagen','Lugano'),
 ('UEFA Conference League','10','17:45','Getafe',"Inter Club d'Escaldes",'Getafe',"Inter D'Escaldes",'Getafe','Inter Escaldes'),
 ('UEFA Conference League','10','17:45','Lincoln Red Imps FC','Midtjylland','Lincoln Red Imps','FC Midtjylland','Lincoln','Midtjylland'),
 ('UEFA Conference League','10','17:45','SK Brann','Braga','SK Brann','Braga','Brann','Braga'),
 ('UEFA Conference League','10','17:45','Trabzonspor','FK Jablonec','Trabzonspor','Jablonec',None,None),
 ('UEFA Conference League','10','17:45','Riga FC','Atalanta','Riga FC','Atalanta','Riga','Atalanta'),
 ('UEFA Conference League','10','17:45','FC Iberia 1999','Crvena Zvezda','Iberia 1999','Red Star Belgrade',None,None),
 ('UEFA Conference League','10','17:45','KuPS Kuopio','CSKA Sofia','KuPS Kuopio','CSKA Sofia','KuPS','CSKA Sofia'),
 ('UEFA Conference League','10','20:00','Brighton','Monaco','Brighton & Hove Albion','AS Monaco','Brighton & Hove Albion','Monaco'),
 ('UEFA Conference League','10','20:00','Sint-Truidense','Ajax','Sint-Truidense','Ajax Amsterdam','St. Truidense VV','Ajax'),
 ('UEFA Conference League','10','20:00','Hearts','Borac Banja Luka','Heart of Midlothian','Borac Banja Luka',None,None),
 ('UEFA Conference League','10','20:00','Hajduk Split','FC Nordsjaelland','Hajduk Split','FC Nordsjælland','HNK Hajduk Split','Nordsjalland'),
 ('UEFA Conference League','10','20:00','AGF Aarhus','FC Twente','AGF','FC Twente','Aarhus','Twente'),
 ('UEFA Conference League','10','20:00','FC Thun','Gent','FC Thun','KAA Gent','Thun','Gent'),
 ('UEFA Conference League','10','20:00','Mjällby AIF','Pafos FC','Mjällby AIF','Pafos',None,None),
 ('UEFA Conference League','10','20:00','KF Egnatia','FK Kauno Zalgiris','Egnatia','Kauno Zalgiris','KF Egnatia Rrogozhine','Zalgiris Kaunas'),
]
for i,(league,d,clock,h,a,x,y,u,v) in enumerate(europe_cases):
 t='2026-12-'+d+'T'+clock+':00Z'
 m=dict(id='uefa-source-'+str(i),league=league,home=h,away=a,kickoff_utc=t)
 r=dict(id='uefa-fixture-'+str(i),competition=league+', League Phase',a=x,b=y,start=t)
 def lookup(source,rows):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert lookup(m,[r])['id']==r['id'],(league,h,a)
 assert lookup({**m,'home':a,'away':h},[r])['_movioddsReversed']
 assert not lookup(m,[r,{**r,'id':'duplicate'}])
 assert not lookup(m,[{**r,'sourceConflicts':['test']}])
 assert not lookup(m,[{**r,'start':(M['instant'](t)+dt.timedelta(minutes=2)).isoformat()}])
 for wrong in ('UEFA Champions League, League Phase','UEFA Youth League',league+', Qualification',league+' Women', 'UEFA Conference League, League Phase' if league=='UEFA Europa League' else 'UEFA Europa League, League Phase'):
  assert not lookup(m,[{**r,'competition':wrong}])
 if u:
  other=dict(id='scores24-uefa-'+str(i),competition='Europa League' if league=='UEFA Europa League' else league,a=u,b=v,start=t)
  assert lookup(m,[other])['id']==other['id']
  assert not lookup(m,[r,other]),(league,h,a)
print('PASS 36 retained Europa and Conference fixture identities; cross-provider duplicate quarantine')


# Dec 5 retained single-candidate domestic reviews. Exact kickoff and both
# participants required, and the Turkish third-division group must match.
for i,(league,comp,h,a,x,y,clock,country,wrong) in enumerate([
 ('Türkiye 3.Lig Group 2','Turkey. TFF 3. Lig. Group 2','Kepezspor','Bursa Yildirimspor','Kepez','Bursa Yildirimspor','10:00','Turkey','Turkey. TFF 3. Lig. Group 1'),
 ('Türkiye 3.Lig Group 2','Turkey. TFF 3. Lig. Group 2','Soke 1970 SK','Aksehirspor','Soke 1970','1922 Aksehirspor','12:00','Turkey','Turkey. TFF 3. Lig. Group 1'),
 ('Türkiye 3.Lig Group 2','Turkey. TFF 3. Lig. Group 2','Gaziemirspor','Bigaspor','Gaziemir GOG Spor','Bigaspor','12:30','Turkey','Turkey. TFF 3. Lig. Group 1'),
 ('Romania Liga II','Romania. Liga 2','CS Stefanesti','ASA Targu Mures','CS Stefanesti','Targu Mures','09:00','Romania','Romania. Liga 3'),
 ('Romania Liga II','Romania. Liga 2','CSM Slatina','CSM Olimpia Satu Mare','CSM Slatina','CSM Satu Mare','10:00','Romania','Romania. Liga 3'),
]):
 t='2026-12-05T'+clock+':00Z'
 m=dict(id='domestic-source-'+str(i),league=league,home=h,away=a,kickoff_utc=t,country=country)
 r=dict(id='domestic-fixture-'+str(i),competition=comp,a=x,b=y,start=t,country=country)
 def lookup(source,rows):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert lookup(m,[r])['id']==r['id'],(league,h,a)
 assert lookup({**m,'home':a,'away':h},[r])['_movioddsReversed']
 assert not lookup(m,[r,{**r,'id':'duplicate'}])
 assert not lookup(m,[{**r,'competition':wrong}])
 assert not lookup(m,[{**r,'country':'Japan'}])
 assert not lookup(m,[{**r,'sourceConflicts':['test']}])
 assert not lookup(m,[{**r,'start':(M['instant'](t)+dt.timedelta(minutes=2)).isoformat()}])
print('PASS five retained domestic football fixture identities and division safeguards')


# Football recovery uses the same explicit Asian quote validator as display.
scope_stamp=M['instant']('2026-12-05T03:30:00Z')
scope_rows=[{'id':'scope-1','a':'Home','b':'Away','status':'scheduled','start':'2026-12-05T05:00:00Z','asianHandicapQuote':{'checkedAt':scope_stamp.isoformat()}},
 {'id':'scope-2','a':'Alpha','b':'Beta','status':'scheduled','start':'2026-12-05T05:00:00Z'}]
assert M['football_asian_monitor'](scope_rows,[],scope_stamp)=={'recordedFullMatchCount':0,'freshFullMatchCount':0}
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-05'
 M['save'](dist/'sports-daily'/'football'/(day+'.json.gz'),{'matches':scope_rows})
 M['save'](dist/'odds-history'/'football'/(day+'.json.gz'),{'records':[]})
 scope=M['recovery_report']({'football':{'marketCoverage':{'1x2':{},'moneyline':{},'handicap':{}}}},day,scope_stamp,dist)['football']
 assert set(scope['marketGaps'])=={'1x2','handicap','explicitAsianHandicap'}
 assert scope['marketGaps']['explicitAsianHandicap']['missing']==2
 assert scope['marketGaps']['explicitAsianHandicap']['gapTo80']==2
 assert all('moneyline' not in r['missingMarkets'] for r in scope['fixtures'])
 assert all('explicitAsianHandicap' in r['missingMarkets'] for r in scope['fixtures'])
print('PASS football recovery market scope and stale projected Asian price rejection')


# Read-only quota reason and actual observation time, not report timestamp.
diag_stamp=M['instant']('2026-12-05T03:42:00Z')
diag_ledger={'slots':{'2026-12-05T02':['football'],'2026-12-05T03':['football','tennis']}}
diag_before=copy.deepcopy(diag_ledger)
diag=M['quota_slot_status'](diag_ledger,diag_stamp,{},True)
assert diag['reason']=='hour_already_reserved' and diag['reservedSports']==['football','tennis']
assert diag['reservedToday']==3 and diag['remainingDaily']==117 and diag['remainingMonthly']==3997
assert diag['nextHourUtc']=='2026-12-05T04:00:00+00:00'
assert M['quota_slot_status'](diag_ledger,diag_stamp,{},False)['reason']=='disabled'
assert M['quota_slot_status'](diag_ledger,diag_stamp,{'blockedMonth':'2026-12'},True)['reason']=='provider_month_block'
assert M['quota_slot_status'](diag_ledger,diag_stamp+dt.timedelta(hours=1),{},True)['reason']=='slot_available_not_reserved'
assert diag_ledger==diag_before
assert M['football_source_freshness']({'sourceCheckedAt':'2026-12-05T03:13:00Z'},diag_stamp)=={'state':'within_hour','ageMinutes':29}
assert M['football_source_freshness']({'sourceCheckedAt':'2026-12-05T02:41:00Z'},diag_stamp)=={'state':'older_than_hour','ageMinutes':61}
assert M['football_source_freshness']({'sourceCheckedAt':'2026-12-05T03:43:00Z'},diag_stamp)=={'state':'unknown','ageMinutes':None}
assert M['football_source_freshness'](None,diag_stamp)=={'state':'unknown','ageMinutes':None}
print('PASS read-only hourly quota skip reason and source freshness')


# Offline replay must not overwrite the observed mapping, bind prices, or
# choose between duplicate canonical identities. Only aggregate counts leave it.
replay_stamp=M['instant']('2026-12-05T03:50:00Z')
replay_day='2026-12-09';replay_kick='2026-12-09T12:00:00Z'
replay_doc={'sport':'football','checkedAt':'2026-12-05T03:13:00Z','sourceCatalog':[
 {'sourceMatchId':'1','home':'Man City','away':'PSG','league':'UEFA Champions League','kickoffUtc':replay_kick,'state':'unmatched'},
 {'sourceMatchId':'2','home':'Alpha','away':'Beta','league':'UEFA Europa League','kickoffUtc':replay_kick,'state':'review_only'},
 {'sourceMatchId':'3','home':'One','away':'Two','league':'Test League','kickoffUtc':replay_kick,'state':'supplemental'},
 {'sourceMatchId':'4','home':'Three','away':'Four','league':'Test League','kickoffUtc':replay_kick,'state':'matched'},
 {'sourceMatchId':'5','home':'Missing','away':'Other','league':'Test League','kickoffUtc':replay_kick,'state':'unmatched'},
]}
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp)
 rows=[dict(id=mid,a=a,b=b,competition=league,start=replay_kick) for mid,a,b,league in [
 ('espn-football-1','Manchester City','Paris Saint-Germain','UEFA Champions League, League Phase'),
 ('espn-football-2','Alpha','Beta','UEFA Europa League, League Phase'),
 ('scores24-football-2','Alpha','Beta','UEFA Europa League'),
 ('espn-football-3','One','Two','Test League'),
 ('espn-football-4','Three','Four','Test League')]]
 p=dist/'sports-daily'/'football'/(replay_day+'.json.gz')
 M['save'](p,{'sport':'football','date':replay_day,'matches':rows})
 before=copy.deepcopy(replay_doc);raw=p.read_bytes()
 r=M['football_retained_mapping_replay'](replay_doc,dist,replay_stamp)
 assert r['sourceRows']==5 and r['primaryDateFiles']==1
 assert r['counts']=={'candidateCanonical':3,'previouslyUnresolvedCandidate':1,'notBound':2,'supplementalCandidate':1,'previousCanonicalCandidate':1}
 assert r['duplicateClasses']=={'cross_provider_candidates':1}
 assert r['previouslyUnresolvedByLeague']=={'UEFA Champions League':1}
 assert replay_doc==before and p.read_bytes()==raw and list(dist.rglob('*.gz'))==[p]
 assert M['football_retained_mapping_replay'](replay_doc,dist,M['instant']('2026-12-05T03:00:00Z')) is None
print('PASS retained football replay, no writes, separate observed counts and duplicate quarantine')


# Replay context and previous canonical IDs are distinct evidence from current
# candidate counts. Never treat a changed ID as a confirmed transfer.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp)
 day='2026-12-09';kick=day+'T12:00:00Z'
 inputs=[
 ('1','Old A','Old B','matched','espn-football-1',{}),
 ('2','New A','New B','matched','espn-football-old',{}),
 ('3','Lost A','Lost B','matched','espn-football-3',{}),
 ('4','Team A','Team B','unmatched',None,{'country':'Japan'}),
 ('5','Next A','Next B','unmatched',None,{'gender':'women'}),
 ]
 doc={'sport':'football','checkedAt':'2026-12-05T03:13:00Z','sourceCatalog':[
  dict(sourceMatchId=i,home=a,away=b,league='Test League',kickoffUtc=kick,state=state,matchId=mid,sourceContext=ctx)
  for i,a,b,state,mid,ctx in inputs]}
 rows=[dict(id='espn-football-'+i,a=a,b=b,competition='Test League',start=kick,**extra) for i,a,b,extra in [
 ('1','Old A','Old B',{}),('2','New A','New B',{}),('4','Team A','Team B',{'country':'France'}),('5','Next A','Next B',{'gender':'men'})]]
 p=dist/'sports-daily'/'football'/(day+'.json.gz')
 M['save'](p,{'sport':'football','date':day,'matches':rows})
 before=copy.deepcopy(doc);raw=p.read_bytes()
 audit=M['football_retained_mapping_replay'](doc,dist,replay_stamp)
 assert audit['contextRetainedRows']==2
 assert audit['contextFieldCounts']=={'country':1,'gender':1}
 assert audit['canonicalTransitions']=={'sameCanonicalId':1,'changedCanonicalId':1,'previousCanonicalNotBound':1}
 review=audit['priorCanonicalReview']
 assert review['total']==2 and review['truncated'] is False
 assert [e['sourceMatchId'] for e in review['entries']]==['2','3']
 assert review['entries'][0]['previousMatchId']=='espn-football-old'
 assert review['entries'][0]['candidateMatchId']=='espn-football-2'
 assert review['entries'][0]['reason']=='changedCanonicalId'
 assert review['entries'][1]['previousMatchId']=='espn-football-3'
 assert review['entries'][1]['candidateMatchId'] is None
 assert review['entries'][1]['reason']=='participant_or_competition_unresolved'
 assert audit['unboundReasons']=={'participant_or_competition_unresolved':1,'context_conflict':2}
 assert audit['counts'].get('previouslyUnresolvedCandidate',0)==0
 assert audit['counts']['candidateCanonical']==2 and audit['counts']['notBound']==3
 assert doc==before and p.read_bytes()==raw
 # Round-trip safety flags must survive retention; old catalogues without
 # flags keep the existing behavior. No raw conflict payload is stored.
 pending={'country':'France','kickoffConfirmed':False}
 conflicted={'sourceConflicts':[{'private':'do not retain'}]}
 assert M['football_source_context'](pending)==pending
 assert M['football_source_context'](conflicted)=={'sourceConflicts':True}
 assert M['football_source_context']({'kickoffConfirmed':'false'})=={}
 assert M['football_source_context']({'kickoffConfirmed':True})=={'kickoffConfirmed':True}
 safety={'sport':'football','checkedAt':doc['checkedAt'],'sourceCatalog':[
  {**doc['sourceCatalog'][0],'state':'unmatched','matchId':None,'sourceContext':pending},
  {**doc['sourceCatalog'][1],'state':'unmatched','matchId':None,'sourceContext':M['football_source_context'](conflicted)}]}
 result=M['football_retained_mapping_replay'](safety,dist,replay_stamp)
 assert result['counts']=={'notBound':2}
 assert result['contextRetainedRows']==2 and result['contextFieldCounts']=={'country':1,'kickoffConfirmed':1,'sourceConflicts':1}
 assert result['unboundReasons']=={'unconfirmed_participants_or_kickoff':1,'conflicting_canonical_identity':1}
 source={'id':'overlay-safety','home':'Safe A','away':'Safe B','league':'Test League','kickoff_utc':'2026-12-05T10:00:00Z','in_play':False}
 assert M['valid_supplemental'](source,'football',replay_stamp)
 assert M['valid_supplemental']({**source,'kickoffConfirmed':False},'football',replay_stamp) is None
 assert M['valid_supplemental']({**source,**conflicted},'football',replay_stamp) is None
print('PASS retained context conflicts, safety flag round trip, overlay quarantine and canonical ID transition review')
# Print the actual retained archive replay for CI visibility, without network
# access, publishing data, or treating identity candidates as live coverage.
retained=M['read'](M['ROOT']/'data/moviodds-mapping/football.json',{})
retained_checked=M['instant'](retained.get('checkedAt'))
if retained_checked:
 actual=M['football_retained_mapping_replay'](retained,M['D'],retained_checked)
 if actual:
  assert sum(actual['counts'].get(k,0) for k in ('candidateCanonical','notBound'))==actual['sourceRows']
  print('FOOTBALL RETAINED REPLAY AUDIT '+json.dumps(actual,ensure_ascii=False,sort_keys=True))


# Priorities are a review-only aggregate, not permission to merge.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-09';kick=day+'T12:00:00Z'
 doc={'sport':'football','checkedAt':'2026-12-05T03:13:00Z','sourceCatalog':[]}
 rows=[]
 for i in range(5):
  h,a='Home '+str(i),'Away '+str(i)
  doc['sourceCatalog'].append(dict(sourceMatchId=str(i),home=h,away=a,league='Test League',kickoffUtc=kick,state='unmatched'))
  row=dict(id='espn-football-'+str(i),a=h,b=a,competition='Test League',start=kick)
  rows.append(row)
  if i==0:continue
  other={**row,'id':'scores24-football-'+str(i)}
  if i==2:other['start']=day+'T12:10:00Z'
  if i==3:other['sourceConflicts']=['test']
  if i==4:other['id']='espn-football-other'
  rows.append(other)
 p=dist/'sports-daily'/'football'/(day+'.json.gz')
 M['save'](p,{'sport':'football','date':day,'matches':rows})
 audit=M['football_retained_mapping_replay'](doc,dist,replay_stamp)
 assert audit['previouslyUnresolvedByHorizon']=={'next_4_to_7_days':1}
 assert audit['duplicateReviewPriorities']=={'exact_cross_provider_review':1,'kickoff_disagreement':1,'source_conflict':1,'id_namespace_or_repetition':1}
 assert audit['duplicateProviderGroups']=={'espn + scores24':3}
 assert audit['duplicateByLeague']=={'Test League':4}
 assert audit['duplicateReviewByDate']==[{'date':day,'total':4,'priorities':audit['duplicateReviewPriorities']}]
 rows[2]['kickoffConfirmed']=False # one member of the first duplicate cluster
 M['save'](p,{'sport':'football','date':day,'matches':rows})
 pending=M['football_retained_mapping_replay'](doc,dist,replay_stamp)
 assert pending['duplicateReviewPriorities']['pending_kickoff']==1
 assert 'exact_cross_provider_review' not in pending['duplicateReviewPriorities']
 assert pending['duplicateReviewByDate'][0]['total']==4
 assert pending['counts']['candidateCanonical']==1
 assert audit['counts']['candidateCanonical']==1 and audit['counts']['notBound']==4
print('PASS football replay duplicate priorities and recovery horizons')


# Retained Czech top-flight observations. Only the explicit league scope
# may use these club aliases, and an ambiguous or shifted fixture is rejected.
for i,(h,a,x,y) in enumerate([
 ('Sigma Olomouc','SK Artis Brno','Sigma Olomouc','Artis Brno'),
 ('Slovacko','FK Jablonec','1. Slovacko','Jablonec')]):
 t='2026-12-05T14:00:00Z'
 m=dict(id='cz-source-'+str(i),league='Czechia First League',home=h,away=a,kickoff_utc=t)
 r=dict(id='cz-fixture-'+str(i),competition='Czech Republic. Chance Liga',a=x,b=y,start=t)
 def lookup(source,rows):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert lookup(m,[r])['id']==r['id']
 assert lookup({**m,'home':a,'away':h},[r])['_movioddsReversed']
 assert not lookup(m,[r,{**r,'id':'duplicate'}])
 assert not lookup(m,[{**r,'competition':'Czech Republic. Second League'}])
 assert not lookup(m,[{**r,'sourceConflicts':['test']}])
 assert not lookup(m,[{**r,'start':'2026-12-05T14:02:00Z'}])
print('PASS two retained Czech league identities and scope guards')

review_source=dict(id='review',league='UEFA Europa League',home='AZ',away='SK Sturm Graz',kickoff_utc='2026-12-10T17:45:00Z')
review_rows=[
 dict(id='espn-football-1',competition='UEFA Europa League, League Phase',a='AZ Alkmaar',b='SK Sturm Graz',start='2026-12-10T17:45:00Z',provider='ESPN',source='https://www.espn.com/soccer/match/1',status='scheduled',priceQuotes=[{'private':'do not copy'}]),
 dict(id='scores24-football-2',competition='Europa League',a='Sturm',b='AZ',start='2026-12-10T17:45:00Z',provider='Scores24',source='https://scores24.example/match?secret=hidden',status='scheduled')]
review_index=M['mapping_index'](review_rows,'football')
review_details=M['football_duplicate_candidate_details'](review_source,review_index)
assert len(review_details)==2
assert review_details[0]['reversed'] is False and review_details[1]['reversed'] is True
assert review_details[0]['source']=='https://www.espn.com/soccer/match/1' and review_details[1]['source'] is None
assert all(x['kickoffDifferenceSeconds']==0 and 'priceQuotes' not in x for x in review_details)
assert not M['resolve_board']([review_source],review_rows,'football',{})[1]
assert M['football_duplicate_candidate_details'](review_source,M['mapping_index'](review_rows[:1],'football'))==[]
print('PASS bounded duplicate review details, query redaction and no automatic binding')


# Reject URL queries, fragments, whitespace and user-info, including encoded
# provider-specific credentials in a query. Plain source paths remain useful.
for unsafe in ('https://example.org/match?token=secret','https://example.org/match#private',
               'https://example.org/match path','https://user:pass@example.org/match',
               'http://example.org/match'):
 changed=[review_rows[0],{**review_rows[1],'source':unsafe}]
 details=M['football_duplicate_candidate_details'](review_source,M['mapping_index'](changed,'football'))
 assert details[1]['source'] is None,unsafe
assert review_details[0]['source']=='https://www.espn.com/soccer/match/1'
print('PASS duplicate source URL path and unsafe URL guards')


# API-Football readiness: private probe evidence is not publication consent.
ready_stamp=M['instant']('2026-12-05T04:30:00Z')
ready_last={'attemptedAt':'2026-12-05T00:06:31Z','mode':'private_probe','status':'ok','results':10,'pages':68,'remaining':99,'rawPayload':{'secret':'not reportable'}}
ready_ledger={'slots':{'2026-12-04T01':1,'2026-12-05T00':1}}
ready=M['football_api_readiness'](ready_last,ready_ledger,ready_stamp,True,False)
assert ready['mode']=='private_probe' and ready['status']=='ok' and ready['publicationApproved'] is False
assert ready['reservedToday']==1 and ready['remainingInternalDaily']==89
assert ready['probePages']==68 and ready['probePageResults']==10 and ready['providerRemainingAtProbe']==99
assert 'rawPayload' not in ready and 'secret' not in json.dumps(ready)
assert M['football_api_readiness'](ready_last,ready_ledger,ready_stamp,False,False)['status']=='disabled'
assert M['football_api_readiness'](ready_last,ready_ledger,ready_stamp,True,True)['mode']=='approved_supplement'
stale=M['football_api_readiness'](ready_last,ready_ledger,ready_stamp+dt.timedelta(days=1),True,False)
assert stale['status']=='not_checked_today' and 'probePages' not in stale and stale['reservedToday']==0
future=M['football_api_readiness'](ready_last,ready_ledger,ready_stamp-dt.timedelta(hours=5),True,False)
assert future['attemptedAt'] is None and 'probePages' not in future
assert M['football_api_readiness']({**ready_last,'blockedDay':'2026-12-05'},ready_ledger,ready_stamp,True,False)['providerDayBlocked']
print('PASS API-Football aggregate readiness, consent gate, stale probe and quota distinctions')


# Football future time alone is not proof that a conflicted or unconfirmed
# fixture is eligible for a fresh price request.
priority_stamp=M['instant']('2026-12-05T04:30:00Z')
priority_rows=[
 dict(id='espn-football-1',a='A',b='B',provider='ESPN',status='scheduled',start='2026-12-05T05:00:00Z',time='12:00'),
 dict(id='espn-football-2',a='C',b='D',provider='ESPN',status='scheduled',start='2026-12-05T05:00:00Z',time=None,kickoffConfirmed=False),
 dict(id='espn-football-3',a='E',b='F',provider='ESPN',status='scheduled',start='2026-12-05T05:00:00Z',time='12:00',sourceConflicts=['test']),
 dict(id='espn-football-4',a='G',b='H',provider='ESPN',status='unknown',start='2026-12-05T05:00:00Z',time='12:00'),
 dict(id='espn-football-5',a='I',b='J',provider='ESPN',status='completed',start='2026-12-05T02:00:00Z',time='09:00')]
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-05'
 M['save'](dist/'sports-daily'/'football'/(day+'.json.gz'),{'matches':priority_rows})
 result=M['recovery_report']({'football':{'marketCoverage':{'1x2':{},'moneyline':{}}}},day,priority_stamp,dist)['football']
 assert result['priorityCounts']=={'upcoming_2h':1,'verify_fixture_status':3,'historical_source_only':1}
 assert result['missingByAction']['explicitAsianHandicap']==result['priorityCounts']
 assert result['marketGaps']['explicitAsianHandicap']['recoverableMissing']==1
 assert result['marketGaps']['explicitAsianHandicap']['unconfirmedStatusMissing']==3
 assert result['marketGaps']['explicitAsianHandicap']['terminalMissing']==1
 assert result['marketGaps']['explicitAsianHandicap']['gapAfterAllActiveRecovery']==3
 assert result['activeRecoveryCandidates']==1
print('PASS football recovery action counts and quarantine of unconfirmed fixtures')


# Historical projection must invalidate its cache on changed kickoff
# evidence and quarantine only fields on conflicting canonical fixtures.
history_bridge=runpy.run_path(str(M['ROOT']/'scripts/bridge-daily-odds.py'))
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-04'
 now=M['instant']('2026-12-05T04:30:00Z')
 row=dict(id='espn-football-123',provider='ESPN',date=day,time='19:00',start=day+'T12:00:00Z',a='Alpha',b='Beta',status='completed',score=['2','1'],winner=1,kickoffConfirmed=True)
 quotes=[dict(matchId=row['id'],a=row['a'],b=row['b'],market='handicap',sourceMarketName='asian handicap',unit='goals',line=-0.5,selection=side,price=price,provider='MoviOdds',source='https://moviodds.com/odds?sport=soccer',observationBasis='market_polled_at',bookmaker='bet365',sourceMatchId='12345',period='match',phase='source_display',stage='prematch',checkedAt=day+'T11:00:00Z') for side,price in [('A',1.9),('B',2.0)]]
 board_path=dist/'sports-daily'/'football'/(day+'.json.gz')
 archive_path=dist/'odds-history'/'football'/(day+'.json.gz')
 M['save'](board_path,{'sport':'football','date':day,'matches':[row]})
 M['save'](archive_path,{'sport':'football','date':day,'records':quotes})
 cache={}
 recover=history_bridge['recover_football_history']
 assert recover(dist,'2026-12-05',now,cache)=={day:{'handicap':1}}
 assert cache[day][0]==3
 saved=M['read'](board_path,{})
 assert saved['matches'][0]['asianHandicapQuote']['line']==-0.5
 original_archive=archive_path.read_bytes()
 assert recover(dist,'2026-12-05',now,cache)=={}
 saved['matches'][0]['kickoffConfirmed']=False
 M['save'](board_path,saved)
 assert recover(dist,'2026-12-05',now,cache)=={day:{'handicapQuarantined':1}}
 fixed=M['read'](board_path,{})['matches'][0]
 assert 'asianHandicapQuote' not in fixed and fixed['score']==['2','1'] and fixed['winner']==1
 assert archive_path.read_bytes()==original_archive
 assert recover(dist,'2026-12-05',now,cache)=={}
 fixed['kickoffConfirmed']=True
 M['save'](board_path,{'sport':'football','date':day,'matches':[fixed]})
 assert recover(dist,'2026-12-05',now,cache)=={day:{'handicap':1}}
 saved=M['read'](board_path,{})
 saved['matches'].append(dict(saved['matches'][0]))
 M['save'](board_path,saved)
 assert recover(dist,'2026-12-05',now,cache)=={day:{'handicapQuarantined':2}}
 assert all('asianHandicapQuote' not in r for r in M['read'](board_path,{})['matches'])
 assert archive_path.read_bytes()==original_archive
print('PASS historical football replay cache, kickoff and duplicate quarantine, archive and result preservation')


# Historical recovery health distinguishes cached and missing archive dates
# from actual changed projections, and never counts a deferred file as done.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-04'
 bp=dist/'sports-daily'/'football'/(day+'.json.gz')
 ap=dist/'odds-history'/'football'/(day+'.json.gz')
 M['save'](bp,{'sport':'football','date':day,'matches':[row]})
 M['save'](ap,{'sport':'football','date':day,'records':quotes})
 M['save'](bp.with_name('2026-12-03.json.gz'),{'sport':'football','date':'2026-12-03','matches':[]})
 M['save'](bp.with_name('2026-12-05.json.gz'),{'sport':'football','date':'2026-12-05','matches':[]})
 cache={};health={}
 recover(dist,'2026-12-05',now,cache,progress=health)
 assert health['historicalBoardFiles']==2 and health['visited']==2 and health['deferred']==0
 assert health['archiveMissing']==1 and health['replayed']==1 and health['cacheHit']==0
 assert health['eligibleRows']==1 and health['projectedFieldPresence']['handicap']==1
 assert health['changes']=={'handicap':1} and health['networkRequests']==0
 second={}
 assert recover(dist,'2026-12-05',now,cache,progress=second)=={}
 assert second['cacheHit']==1 and second['replayed']==0 and second['changes']=={}
 assert second['projectedFieldPresence']['handicap']==1
 deferred={}
 recover(dist,'2026-12-05',now,cache,deadline=0,progress=deferred)
 assert deferred['visited']==0 and deferred['deferred']==2 and deferred['eligibleRows']==0
print('PASS historical football progress, cache, missing archive and deadline accounting')


# Dry-run must not modify actual files or the caller's cache. Corrupt data
# must not prevent a valid older date from being reprocessed.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-04'
 bp=dist/'sports-daily'/'football'/(day+'.json.gz')
 ap=dist/'odds-history'/'football'/(day+'.json.gz')
 M['save'](bp,{'sport':'football','date':day,'matches':[row]})
 M['save'](ap,{'sport':'football','date':day,'records':quotes})
 bad_day='2026-12-03'
 bad_bp=bp.with_name(bad_day+'.json.gz');bad_ap=ap.with_name(bad_day+'.json.gz')
 M['save'](bad_bp,{'sport':'football','date':bad_day,'matches':[]})
 bad_ap.write_bytes(b'not gzip')
 bad2_day='2026-12-02'
 bad2_bp=bp.with_name(bad2_day+'.json.gz');bad2_ap=ap.with_name(bad2_day+'.json.gz')
 bad2_bp.write_bytes(b'not gzip')
 M['save'](bad2_ap,{'sport':'football','date':bad2_day,'records':[]})
 older='2026-12-01'
 older_bp=bp.with_name(older+'.json.gz');older_ap=ap.with_name(older+'.json.gz')
 older_row={**row,'date':older,'start':older+'T12:00:00Z'}
 M['save'](older_bp,{'sport':'football','date':older,'matches':[older_row]})
 M['save'](older_ap,{'sport':'football','date':older,'records':[dict(q,checkedAt=older+'T11:00:00Z') for q in quotes]})
 before={p:p.read_bytes() for p in dist.rglob('*.gz')};cache={};health={}
 changes=recover(dist,'2026-12-05',now,cache,progress=health,dry_run=True)
 assert changes=={day:{'handicap':1},older:{'handicap':1}}
 assert health['invalidArchive']==1 and health['invalidBoard']==1 and health['replayed']==2 and health['visited']==4
 assert health['dryRun'] is True and health['changes']=={'handicap':2}
 assert not cache and all(p.read_bytes()==raw for p,raw in before.items())
 actual={}
 assert recover(dist,'2026-12-05',now,cache,progress=actual)==changes
 assert actual['dryRun'] is False and len(cache)==2
 assert bad_ap.read_bytes()==before[bad_ap] and bad2_bp.read_bytes()==before[bad2_bp]
print('PASS historical replay dry run and corrupt-date isolation')
# CI reports aggregate real retained historical evidence without writing
# production boards. Bound this read-only audit to the existing time budget.
import time as history_time
historical_now=dt.datetime.now(dt.timezone.utc)
historical_health={}
historical_cache=M['read'](M['ROOT']/'data/football-history-projection.json',{})
recover(M['D'],historical_now.astimezone(M['TZ']).date().isoformat(),historical_now,
 historical_cache,deadline=history_time.monotonic()+12,progress=historical_health,dry_run=True)
assert historical_health['dryRun'] is True and historical_health['networkRequests']==0
assert historical_health['visited']+historical_health['deferred']==historical_health['historicalBoardFiles']
print('FOOTBALL HISTORICAL REPLAY AUDIT '+json.dumps({k:v for k,v in historical_health.items() if k!='dates'},ensure_ascii=False,sort_keys=True))


# Explicit dates and fixture denominators for historical archive gaps.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-04'
 bp=dist/'sports-daily'/'football'/(day+'.json.gz')
 ap=dist/'odds-history'/'football'/(day+'.json.gz')
 M['save'](bp,{'sport':'football','date':day,'matches':[row]})
 M['save'](ap,{'sport':'football','date':day,'records':quotes})
 missing='2026-12-03';bad='2026-12-02'
 missing_rows=[{**row,'date':missing,'start':missing+'T12:00:00Z'}]
 M['save'](bp.with_name(missing+'.json.gz'),{'sport':'football','date':missing,'matches':missing_rows})
 M['save'](bp.with_name(bad+'.json.gz'),{'sport':'football','date':bad,'matches':[]})
 ap.with_name(bad+'.json.gz').write_bytes(b'not gzip')
 health={}
 recover(dist,'2026-12-05',now,{},progress=health,dry_run=True)
 assert health['archiveGapDates']==[{'date':missing,'state':'archiveMissing','boardRows':1},{'date':bad,'state':'invalidArchive','boardRows':None}]
 assert health['boardRowsWithoutArchive']==1 and health['archiveGapDatesTruncated'] is False
 assert health['visited']==3 and health['archiveMissing']==1 and health['invalidArchive']==1 and health['replayed']==1
print('PASS historical gap date inventory and fixture count')


# Historical AH evidence audit must not change accepted observations.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-04'
 bp=dist/'sports-daily'/'football'/(day+'.json.gz')
 ap=dist/'odds-history'/'football'/(day+'.json.gz')
 M['save'](bp,{'sport':'football','date':day,'matches':[row]})
 extra=[dict(quotes[0],sourceMarketName='handicap'),dict(quotes[0],observationBasis='last_price_change'),
        dict(quotes[0],matchId='unbound'),dict(quotes[0],line=1.5)]
 M['save'](ap,{'sport':'football','date':day,'records':quotes+extra})
 cache={};recover(dist,'2026-12-05',now,cache)
 before={p:p.read_bytes() for p in dist.rglob('*.gz')};before_cache=dict(cache);audit={}
 recover(dist,'2026-12-05',now,cache,progress=audit,dry_run=True,audit_asian=True)
 counts=audit['asianArchiveAudit']['counts']
 assert audit['asianArchiveAudit']['datesAudited']==1 and audit['cacheHit']==0
 assert counts=={'offered':6,'acceptedLegs':3,'market_name_unconfirmed':1,'source_or_observation_basis':1,'fixture_identity':1,'completeSets':1,'incompleteOrConflictingSets':1,'projectableFixtures':1}
 assert audit['changes']=={} and cache==before_cache and all(p.read_bytes()==raw for p,raw in before.items())
print('PASS historical Asian Handicap audit with unchanged projections, source and pair guards')
# Bypass the projection cache for an independently bounded read-only audit.
asian_history_health={}
recover(M['D'],historical_now.astimezone(M['TZ']).date().isoformat(),historical_now,
 historical_cache,deadline=history_time.monotonic()+15,progress=asian_history_health,dry_run=True,audit_asian=True)
assert asian_history_health['dryRun'] and asian_history_health['networkRequests']==0
print('FOOTBALL HISTORICAL ASIAN AUDIT '+json.dumps({k:asian_history_health[k] for k in ('visited','deferred','archiveMissing','invalidArchive','asianArchiveAudit','changes')},ensure_ascii=False,sort_keys=True))


# Football board growth must not disable the collector or remove the bound.
import gzip as board_gzip
assert M['decoded_board_cap']('football')==400000000
assert M['WIRE_CAP']==64000000
assert all(M['decoded_board_cap'](sport)==128000000 for sport in ('tennis','basketball','volleyball','badminton'))
decode=M['decode_board']
payload=b'{"matches":[]}'
compressed=board_gzip.compress(payload)
assert decode(compressed,'gzip',len(payload))==payload
assert decode(compressed,None,len(payload))==payload
assert decode(payload,None,len(payload))==payload
# Concatenated gzip members must share the same total decoded limit.
joined=board_gzip.compress(payload[:5])+board_gzip.compress(payload[5:])
assert decode(joined,'gzip',len(payload))==payload
try:decode(joined,'gzip',len(payload)-1)
except ValueError as exc:assert str(exc)=='decoded_limit'
else:raise AssertionError('gzip members must not bypass cap')
for raw,encoding in ((compressed,'gzip'),(compressed,None),(payload,None)):
 try:decode(raw,encoding,len(payload)-1)
 except ValueError as exc:assert str(exc)=='decoded_limit'
 else:raise AssertionError('decoded cap must fail closed')
try:decode(b'not gzip','gzip',100)
except OSError:pass
else:raise AssertionError('invalid compressed body must fail')
print('PASS bounded larger football board decoder, gzip magic, exact limits and sport isolation')


# Exact reobservation adds only explicit missing market/stage evidence.
# A different quote time, selection ID, line, price or identity is not proof.
new={**quotes[0],'sourceSelectionId':'explicit-selection-1'}
legacy={k:v for k,v in new.items() if k not in ('stage','sourceMarketName')}
legacy['downloadedAt']='2026-12-04T11:01:00Z'
old=dict(legacy)
enrich=M['enrich_reobserved_asian']
assert enrich(old,new)
assert old=={**legacy,'stage':'prematch','sourceMarketName':'asian handicap'}
assert not enrich(old,new)
assert M['archived_observation_key'](old,'football')==M['archived_observation_key'](new,'football')
for change in ({'sourceMarketName':'handicap'},{'stage':'inplay'},{'price':2.25},{'line':0.5},
               {'sourceMatchId':'different'},{'sourceSelectionId':'different'},{'checkedAt':'2026-12-04T11:02:00Z'},
               {'a':'Different'},{'sourceSelectionId':''},{'observationBasis':'last_price_change'}):
 candidate=dict(legacy)
 assert not enrich(candidate,{**new,**change}) and candidate==legacy,change
for change in ({'sourceMarketName':'handicap'},{'stage':'inplay'}):
 candidate={**legacy,**change};before=dict(candidate)
 assert not enrich(candidate,new) and candidate==before
print('PASS exact reobserved Asian metadata enrichment, idempotence and conflict guards')


# Missing historical archive recovery uses only native ESPN evidence
# from the exact same canonical fixture and original pre-kickoff time.
native_builder=runpy.run_path(str(M['ROOT']/'scripts/build-odds-history.py'))
native_recover=native_builder['recover_missing_football_archives']
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-11-15'
 source='https://www.espn.com/soccer/match/_/gameId/12345'
 q={'provider':'ESPN','source':source,'market':'match_winner','phase':'current','sameBookmaker':True,
    'checkedAt':day+'T10:00:00Z','sides':[{'bookmaker':'Book A','price':1.8},{'bookmaker':'Book A','price':4.0}],
    'draw':3.5,'drawBookmaker':'Book A'}
 r={'id':'espn-football-12345','provider':'ESPN','source':source,'a':'Alpha','b':'Beta','date':day,
    'start':day+'T12:00:00Z','time':'19:00','kickoffConfirmed':True,'status':'completed','score':[2,1],'priceQuotes':[q]}
 bp=dist/'sports-daily'/'football'/(day+'.json.gz');ap=dist/'odds-history'/'football'/(day+'.json.gz')
 for invalid in ({'checkedAt':day+'T13:00:00Z'},{'phase':'close'},{'phase':'live'},
                 {'source':'https://www.espn.com/soccer/match/_/gameId/999'},{'drawBookmaker':'Other'},
                 {'draw':None},{'sameBookmaker':False},{'identityVerified':False},{'observationBasis':'archive_verified_pair'}):
  M['save'](bp,{'sport':'football','date':day,'matches':[{**r,'priceQuotes':[{**q,**invalid}]}]})
  assert native_recover(dist,now,dry_run=True)['newRecords']==0,invalid
 for rows in ([r,r],[{**r,'sourceConflicts':['conflict']}],[{**r,'kickoffConfirmed':False}],
              [{**r,'priceQuotes':[q,{**q,'draw':3.8}]}]):
  M['save'](bp,{'sport':'football','date':day,'matches':rows})
  assert native_recover(dist,now,dry_run=True)['newRecords']==0
 M['save'](bp,{'sport':'football','date':day,'matches':[r]});before=bp.read_bytes()
 preview=native_recover(dist,now,dry_run=True)
 assert preview['newRecords']==3 and preview['recoveredDates']==1 and not ap.exists()
 actual=native_recover(dist,now)
 assert actual['newRecords']==3 and actual['dates'][day]['matches']==1
 saved=M['read'](ap,{})['records'];assert {v['selection'] for v in saved}=={'A','B','X'}
 assert all(v['checkedAt']==q['checkedAt'] and v['sourceMatchId']=='12345' and v['provider']=='ESPN' for v in saved)
 archive_bytes=ap.read_bytes()
 assert native_recover(dist,now)['newRecords']==0 and ap.read_bytes()==archive_bytes and bp.read_bytes()==before
print('PASS native historical winner recovery, original timestamps, conflict guards and idempotence')
native_actual=native_recover(M['D'],historical_now,dry_run=True,deadline=history_time.monotonic()+12)
print('FOOTBALL NATIVE HISTORICAL RECOVERY AUDIT '+json.dumps(native_actual,ensure_ascii=False,sort_keys=True))


# Retained France Cup fixtures: exact date, ordered participants and
# senior round of 64 only. Real time discrepancies remain withheld.
france_cases=[
 ('Aviron Bayonnais','Angers','Bayonne','Angers','2026-12-18T19:45:00Z'),
 ('Clermont Foot','Red Star FC 93','Clermont Foot','Red Star FC 93','2026-12-18T19:45:00Z'),
 ('Stade Bordelais','Lorient','Stade Bordelais','Lorient','2026-12-18T19:45:00Z'),
 ('Versailles','Nantes','Versailles 78','Nantes','2026-12-18T19:45:00Z'),
 ("Les Ulis","St-Ouen L'Aumone","Les Ulis","St-Ouen L'Aumone",'2026-12-19T12:00:00Z'),
 ('Limonest','Annecy','FC Limonest','Annecy','2026-12-19T14:30:00Z'),
 ('FC Chambly Oise','Epinal','FC Chambly','Epinal','2026-12-19T14:30:00Z'),
 ('Nimes','Cannes','Nimes','AS Cannes','2026-12-19T14:30:00Z'),
 ('Reims','Rouen','Stade de Reims','Rouen','2026-12-19T14:30:00Z'),
 ('St Pryve St Hilaire','US Orleans','Saint-Pryvé Saint Hilaire','Orléans','2026-12-19T14:30:00Z'),
 ('Montpellier','US Stade Tamponnaise','Montpellier','La Tamponnaise','2026-12-19T14:30:00Z'),
 ('Saint-Paul-en-Jarez','Troyes','St Paul en Jarez','Troyes','2026-12-19T17:00:00Z'),
 ('Chateaubriant','Brest','Chateaubriant','Brest','2026-12-19T17:00:00Z'),
 ('Union Cosnoise','Auxerre','Union Cosnoise','AJ Auxerre','2026-12-19T17:00:00Z'),
 ('Racing Paris','Le Havre','Racing Club de France','Le Havre AC','2026-12-19T17:00:00Z'),
 ('St-Pierre Milizac','PSG','Saint-Pierre Milizac','Paris Saint-Germain','2026-12-19T20:00:00Z'),
 ('Lyon','Nancy','Lyon','AS Nancy Lorraine','2026-12-20T13:45:00Z'),
 ('Paris FC','Sochaux','Paris FC','Sochaux','2026-12-20T13:45:00Z'),
 ('Sable FC','Rennes','Sablé FC','Stade Rennais','2026-12-20T13:45:00Z'),
 ('US Castanet','Marseille','Castanet','Marseille','2026-12-20T13:45:00Z'),
 ('Valenciennes','Lille','Valenciennes','Lille','2026-12-20T13:45:00Z'),
 ('US Marseille Endoume','Bourg-Peronnas','US Marseille Endoume','Bourg-Peronnas','2026-12-20T16:30:00Z'),
 ('FC Bressuire','Anglet Genets','Bressuire','Anglet Genets','2026-12-20T16:30:00Z'),
 ('FC Fleury 91','Concarneau','FC Fleury 91','Concarneau','2026-12-20T16:30:00Z'),
 ('Riviera FC','Monaco','Riviera','AS Monaco','2026-12-20T16:30:00Z'),
 ('Saint-Omer','Racing Besancon','Pays de Saint-Omer','Racing Besancon','2026-12-20T16:30:00Z'),
 ('US Reipertswiller','Lens','Reipertswiller','Lens','2026-12-20T20:00:00Z')]
for i,(a,b,x,y,t) in enumerate(france_cases):
 m=dict(id=str(i+1),league='France Cup',home=a,away=b,kickoff_utc=t)
 r=dict(id='espn-football-'+str(i+1),provider='ESPN',competition='Coupe de France, Round of 64',a=x,b=y,start=t)
 def bind_fr(m,rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
 assert bind_fr(m,[r])['id']==r['id'],(a,b)
 assert bind_fr({**m,'home':b,'away':a},[r])['_movioddsReversed']
 for wrong in ({'competition':'France Ligue 1'},{'competition':'Coupe de France Women'},{'competition':'Coupe de France, Round of 32'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](t)+dt.timedelta(minutes=15)).isoformat()}):
  assert not bind_fr(m,[{**r,**wrong}]),(a,b,wrong)
 assert not bind_fr(m,[r,{**r,'id':'scores24-football-duplicate'}])
for a,b,x,y,t,u in [
 ('CA Pontarlier','St Etienne','Pontarlier','Saint-Étienne','2026-12-18T19:45:00Z','2026-12-18T20:00:00Z'),
 ('US Oberlauterbach','Strasbourg','Oberlauterbach','Strasbourg','2026-12-18T20:00:00Z','2026-12-18T19:45:00Z'),
 ('Nice','Toulouse','Nice','Toulouse','2026-12-19T17:00:00Z','2026-12-18T19:45:00Z'),
 ('Thaon','US Quevilly','ES Thaon','US Quevilly','2026-12-20T16:30:00Z','2026-12-19T12:00:00Z')]:
 m=dict(id='shifted',league='France Cup',home=a,away=b,kickoff_utc=t)
 r=dict(id='espn-football-99',provider='ESPN',competition='Coupe de France, Round of 64',a=x,b=y,start=u)
 assert not bind_fr(m,[r]),(a,b)
print('PASS 27 retained France Cup identities and four kickoff discrepancies remain withheld')


# Conditional identity coverage uses the identical retained denominator.
# Supplemental candidates do not count twice; changed prior IDs are not stable.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-09';kick=day+'T12:00:00Z'
 doc={'sport':'football','checkedAt':'2026-12-05T03:13:00Z','sourceCatalog':[]}
 rows=[]
 for i,state in enumerate(('matched','matched','supplemental','unmatched','review_only','unmatched')):
  h,a='Home '+str(i),'Away '+str(i)
  t='2026-12-10T12:00:00Z' if i==5 else kick
  mid='espn-football-'+str(i)
  doc['sourceCatalog'].append(dict(sourceMatchId=str(i),home=h,away=a,league='Test League',kickoffUtc=t,state=state,matchId=mid if i==0 else 'espn-football-old' if i==1 else None))
  if i<4:rows.append(dict(id=mid,a=h,b=a,competition='Test League',start=kick))
 p=dist/'sports-daily'/'football'/(day+'.json.gz')
 M['save'](p,{'sport':'football','date':day,'matches':rows})
 original=copy.deepcopy(doc);raw=p.read_bytes()
 report=M['football_retained_mapping_replay'](doc,dist,replay_stamp)
 assert report['combinedIdentityScenario']=={'sourceRows':6,'baselineCombined':3,'stableCanonical':1,'retainedSupplemental':1,'newCandidates':1,'priorCanonicalNeedsReview':1,'scenarioCombined':3,'targetCount':5,'gapTo80':2,'mode':'conditional_identity_only'}
 assert report['unresolvedDateInventory']==[{'date':day,'unresolved':1,'sameDateBoardAvailable':1},{'date':'2026-12-10','unresolved':1,'sameDateBoardMissing':1}]
 assert report['unresolvedReasonsByDate']==[
  {'date':day,'total':1,'reasons':{'participant_or_competition_unresolved':1}},
  {'date':'2026-12-10','total':1,'reasons':{'participant_or_competition_unresolved':1}}]
 assert doc==original and p.read_bytes()==raw
 for bad in ({**doc,'sourceCatalog':doc['sourceCatalog']+[doc['sourceCatalog'][0]]},
             {**doc,'sourceCatalog':doc['sourceCatalog']+[{**doc['sourceCatalog'][0],'sourceMatchId':'extra','state':'unknown'}]}):
  assert M['football_retained_mapping_replay'](bad,dist,replay_stamp)['combinedIdentityScenario'] is None
print('PASS conditional football target, same-denominator guards and date-specific unresolved inventory')


# Same-day retained fixtures with a single exact kickoff counterpart.
domestic_cases=[
 ('England FA Cup','English FA Cup, Second Round','Chesterfield','Cheltenham','Chesterfield','Cheltenham Town','15:00'),
 ('England FA Cup','English FA Cup, Second Round','Exeter','Stevenage','Exeter City','Stevenage','15:00'),
 ('England FA Cup','English FA Cup, Second Round','Port Vale','Leyton Orient','Port Vale','Leyton Orient','15:00'),
 ('England FA Cup','English FA Cup, Second Round','Reading','Stockport','Reading','Stockport County','15:00'),
 ('England FA Cup','English FA Cup, Second Round','Rochdale','Newport County','Rochdale','Newport County','15:00'),
 ('England FA Cup','English FA Cup, Second Round','Rotherham','Bristol Rovers','Rotherham United','Bristol Rovers','15:00'),
 ('England FA Cup','English FA Cup, Second Round','Shrewsbury','Burton Albion','Shrewsbury Town','Burton Albion','15:00'),
 ('England Championship','EFL Championship','Cardiff','Lincoln City','Cardiff City','Lincoln City','15:00'),
 ('England Championship','EFL Championship','Norwich','Wrexham','Norwich City','Wrexham','15:00'),
 ('England Championship','EFL Championship','Portsmouth','West Brom','Portsmouth','West Bromwich Albion','15:00'),
 ('England Championship','EFL Championship','Wolverhampton','Southampton','Wolverhampton Wanderers','Southampton','15:00'),
 ('England League 2','EFL League Two','Tranmere','Salford City','Tranmere Rovers','Salford City','15:00'),
 ('Scotland Championship','SPFL Championship',"Queen's Park",'Arbroath',"Queen's Park",'Arbroath','15:00'),
 ('Vietnam V-League 2','Vietnam. V-League. Division 2','Dai Hoc Van Hien','Long An','Van Hien University','Long An','10:00'),
 ('Vietnam V-League 2','Vietnam. V-League. Division 2','Xuan Thien Phu Tho','CLB Bong da Hue','Xuan Thien Phu Tho','Hue','11:00'),
 ('Bangladesh Premier League','Bangladesh. Premier League','Dhaka Abahani','Bashundhara Kings','Abahani Limited Dhaka','Bashundhara Kings','08:30'),
 ('Saudi Arabia Pro League','Saudi Pro League','Al Riyadh','Al Hazm','Al Riyadh','Al Hazem','14:40'),
 ('Austria Bundesliga','Austrian Bundesliga','Hartberg','Grazer AK','TSV Hartberg','Grazer AK','16:00'),
 ('Denmark Superligaen','Danish Superliga','AGF Aarhus','Randers FC','AGF','Randers FC','16:00'),
 ('South Africa Premier','South African Premiership','Mamelodi Sundowns','Polokwane City','Mamelodi Sundowns','Polokwane City FC','16:00'),
 ('South Africa Premier','South African Premiership','Sekhukhune United','Amazulu','Sekhukhune United FC','AmaZulu','16:00'),
 ('Malaysia Super League','Malaysia. SuperLeague','Selangor','DPMM FC','Selangor','Brunei DPMM','13:00'),
 ('England National League','National League','Southend','Harrogate Town','Southend United','Harrogate Town','15:00'),
 ('England National League','National League','Worthing','Boston Utd','Worthing','Boston United','15:00')]
for i,(league,primary,a,b,x,y,clock) in enumerate(domestic_cases):
 t='2026-12-05T'+clock+':00Z'
 m=dict(id=str(i),league=league,home=a,away=b,kickoff_utc=t)
 r=dict(id='espn-football-'+str(i),provider='ESPN',competition=primary,a=x,b=y,start=t,country='England' if primary=='National League' else '')
 def bind_dom(m,rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
 assert bind_dom(m,[r])['id']==r['id'],(league,a,b)
 assert bind_dom({**m,'home':b,'away':a},[r])['_movioddsReversed']
 for wrong in ({'competition':'Unrelated Youth Cup'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](t)+dt.timedelta(minutes=10)).isoformat()}):
  assert not bind_dom(m,[{**r,**wrong}]),(league,a,b,wrong)
 assert not bind_dom(m,[r,{**r,'id':'scores24-football-duplicate'}])
 if league=='England FA Cup':
  assert not bind_dom(m,[{**r,'competition':'English FA Cup, Qualifying Round'}])
print('PASS 24 scoped domestic fixture identity cases and duplicate/kickoff guards')


# Retained Dec 5–7 boards: exact CAF group and domestic division evidence.
caf_cases=[
 ('CAF Champions League','CAF Champions League, 2026-27 CAF Champions League - Group B','Club Africain','Young Africans FC','Club Africain','Young Africans','2026-12-05T16:00:00Z'),
 ('CAF Confederations Cup','CAF Confederation Cup, 2026-27 CAF Confederation Cup - Group A','Primeiro de Agosto','Raja Casablanca','CD Primeiro de Agosto','Raja Casablanca','2026-12-05T16:00:00Z'),
 ('CAF Confederations Cup','CAF Confederation Cup, 2026-27 CAF Confederation Cup - Group D','Black Bulls','USM Alger','Associação Black Bulls','USM Alger','2026-12-06T13:00:00Z'),
 ('CAF Champions League','CAF Champions League, 2026-27 CAF Champions League - Group D','Horoya','Pyramids FC','Horoya','Pyramids FC','2026-12-06T16:00:00Z'),
 ('CAF Champions League','CAF Champions League, 2026-27 CAF Champions League - Group A','Wiliete SC','Petro Luanda','Wiliete SC','Petro de Luanda','2026-12-06T16:00:00Z'),
 ('CAF Confederations Cup','CAF Confederation Cup, 2026-27 CAF Confederation Cup - Group D','Real Bamako','CS Sfaxien','Réal Bamako','Club Sportif Sfaxien','2026-12-06T16:00:00Z'),
 ('CAF Champions League','CAF Champions League, 2026-27 CAF Champions League - Group A','FC Nouadhibou','Esperance de Tunis','FC Nouadhibou','Esperance Sportive de Tunis','2026-12-06T19:00:00Z'),
 ('Belgium First Division B','Belgium. Challenger Pro League','Genk II','Francs Borains','Genk II','Francs Borains','2026-12-05T15:00:00Z'),
 ('Germany Bundesliga I','Bundesliga','Eintracht Frankfurt','Werder Bremen','Eintracht Frankfurt','Werder Bremen','2026-12-05T17:30:00Z'),
 ('Germany Bundesliga I','Bundesliga','Schalke','Borussia Dortmund','Schalke 04','Borussia Dortmund','2026-12-06T14:30:00Z')]
for i,(league,primary,a,b,x,y,t) in enumerate(caf_cases):
 m=dict(id=str(i),league=league,home=a,away=b,kickoff_utc=t)
 r=dict(id='espn-football-'+str(i),provider='ESPN',competition=primary,a=x,b=y,start=t,country='Germany' if league=='Germany Bundesliga I' else '')
 def bind_caf(m,rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
 assert bind_caf(m,[r])['id']==r['id'],(league,a,b)
 assert bind_caf({**m,'home':b,'away':a},[r])['_movioddsReversed']
 for wrong in ({'competition':'Unrelated Cup'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](t)+dt.timedelta(minutes=15)).isoformat()}):
  assert not bind_caf(m,[{**r,**wrong}]),(league,a,b,wrong)
 assert not bind_caf(m,[r,{**r,'id':'scores24-football-duplicate'}])
 if league.startswith('CAF'):
  wrong_cup='CAF Confederation Cup, 2026-27 CAF Confederation Cup - Group A' if league=='CAF Champions League' else 'CAF Champions League, 2026-27 CAF Champions League - Group A'
  assert not bind_caf(m,[{**r,'competition':wrong_cup}])
 if league=='Belgium First Division B':
  assert not bind_caf(m,[{**r,'a':'Genk'}])
 if league=='Germany Bundesliga I':
  assert not bind_caf(m,[{**r,'country':'Austria'}])
# Real German duplicate clusters: all known alternate spellings must enter
# the same scoped candidate set, not create an apparent unique fixture.
for a,b,pairs in [
 ('Augsburg','Cologne',[('FC Augsburg','FC Cologne'),('Augsburg','1. Koln'),('Augsburg','Köln')]),
 ('SC Freiburg','TSG Hoffenheim',[('SC Freiburg','TSG Hoffenheim'),('Freiburg','TSG 1899 Hoffenheim'),('Freiburg','Hoffenheim')]),
 ('Bayer Leverkusen',"Borussia M'gladbach",[('Bayer Leverkusen','Borussia Mönchengladbach'),('Bayer 04 Leverkusen','Borussia Monchengladbach'),('Bayer 04 Leverkusen',"Borussia M'gladbach")]),
 ('RB Leipzig','Mainz',[('RB Leipzig','Mainz'),('RasenBallsport Leipzig','1. FSV Mainz 05'),('RB Leipzig','Mainz 05')]),
 ('Union Berlin','Hamburg',[('1. FC Union Berlin','Hamburg SV'),('Union Berlin','Hamburger')]),
 ('Elversberg','VfB Stuttgart',[('SV Elversberg','VfB Stuttgart'),('Elversberg','Stuttgart')])]:
 t='2026-12-05T14:30:00Z'
 m=dict(id='duplicate',league='Germany Bundesliga I',home=a,away=b,kickoff_utc=t)
 rows=[dict(id=p+'-football-'+str(i),provider=p,competition='Germany. Bundesliga' if p=='betapilive' else 'Bundesliga',a=x,b=y,start=t,country='Germany') for i,((x,y),p) in enumerate(zip(pairs,('espn','betapilive','scores24')))]
 assert not bind_caf(m,rows),(a,b)
 e=M['football_duplicate_evidence'](m,M['mapping_index'](rows,'football'))
 assert e and e['candidateCount']==len(rows),(a,b,e)
print('PASS 10 scoped CAF/Belgian/German fixtures and six observed German duplicate clusters')


# Retained 13:19 ICT same-competition review. Scoped aliases must not
# resolve other groups, reserve teams, duplicate providers or shifted times.
m=dict(id='turkish-review',league='Türkiye 3.Lig Group 1',home='Galataspor',away='Karabuk Idmanyurdu Spor',kickoff_utc='2026-12-05T10:00:00Z',country='Türkiye')
r=dict(id='betapilive-football-6b0b4589cdd963bcfc41f42c',provider='BetapiLive',competition='Turkey. TFF 3. Lig. Group 1',a='Galata',b='Karabuk Idman Yurdu',start='2026-12-05T17:00:00+07:00',country='Türkiye')
def bind_turkey_review(source,rows):
 return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
assert bind_turkey_review(m,[r])['id']==r['id']
assert bind_turkey_review({**m,'home':m['away'],'away':m['home']},[r])['_movioddsReversed']
for change in ({'competition':'Turkey. TFF 3. Lig. Group 2'},{'a':'Galata U19'},{'b':'Karabuk Idman Yurdu II'},{'country':'Greece'},{'start':'2026-12-05T17:15:00+07:00'},{'sourceConflicts':['test']},{'kickoffConfirmed':False}):
 assert not bind_turkey_review(m,[{**r,**change}]),change
assert not bind_turkey_review(m,[r,{**r,'id':'scores24-football-turkish-duplicate'}])
assert not bind_turkey_review({**m,'kickoffConfirmed':False},[r])
for provider in ('ESPN','Betapilive','Scores24','AiScore','API-Football'):
 assert not bind_turkey_review(m,[{**r,'provider':provider,'kickoffConfirmed':False}]),provider
assert bind_turkey_review(m,[{**r,'kickoffConfirmed':True}])['id']==r['id']

print('PASS retained Turkish group 1 fixture and eight ambiguity/context safeguards')


# Retained FL1 evidence: independent Football-Data.org fixture names,
# and observed primary competition label Ligue 1 with country France.
for i,(h,a,x,y,kick) in enumerate([
 ('Lille','Auxerre','Lille OSC','AJ Auxerre','2026-12-05T16:15:00Z'),
 ('Strasbourg','Lorient','RC Strasbourg Alsace','FC Lorient','2026-12-05T19:45:00Z'),
 ('Monaco','Angers','AS Monaco FC','Angers SCO','2026-12-05T19:45:00Z'),
 ('Paris FC','Le Mans','Paris FC','Le Mans FC','2026-12-05T19:45:00Z'),
 ('Lens','Le Havre','Racing Club de Lens','Le Havre AC','2026-12-05T19:45:00Z'),
 ('Troyes','Lyon','ES Troyes AC','Olympique Lyonnais','2026-12-06T14:00:00Z'),
 ('Rennes','Brest','Stade Rennais FC 1901','Stade Brestois 29','2026-12-06T16:15:00Z'),
 ('Marseille','Nice','Olympique de Marseille','OGC Nice','2026-12-06T19:45:00Z'),
 ('Toulouse','PSG','Toulouse FC','Paris Saint-Germain FC','2026-12-04T19:45:00Z')]):
 m=dict(id=str(i),league='France Ligue 1',home=h,away=a,kickoff_utc=kick)
 r=dict(id='espn-football-fl1-'+str(i),provider='ESPN',a=x,b=y,competition='Ligue 1',country='France',start=kick)
 def bind_fl1(rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
 assert bind_fl1([r])['id']==r['id']
 for wrong in ({'country':'Algeria'},{'country':''},{'competition':'Ligue 2'},{'competition':'Ligue 1 Women'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']}):
  assert not bind_fl1([{**r,**wrong}]),wrong
 assert not bind_fl1([r,{**r,'id':'scores24-football-fl1-'+str(i)}])
print('PASS nine retained French Ligue 1 name pairs and country, scope, duplicate guards')


# Retained Dec 5–6 Portuguese PPL source pairs. Country-qualified short
# league labels must not expand to second division, youth or women's rows.
for i,(h,a,x,y,kick) in enumerate([
 ('Nacional','Benfica','CD Nacional','Sport Lisboa e Benfica','2026-12-05T15:30:00Z'),
 ('Santa Clara','FC Porto','CD Santa Clara','FC Porto','2026-12-05T18:00:00Z'),
 ('Braga','FC Arouca','Sporting Clube de Braga','FC Arouca','2026-12-05T20:30:00Z'),
 ('Rio Ave','Casa Pia','Rio Ave FC','Casa Pia AC','2026-12-06T15:30:00Z'),
 ('Estrela Amadora','Gil Vicente','CF Estrela da Amadora','Gil Vicente FC','2026-12-06T15:30:00Z'),
 ('Estoril','Guimaraes','GD Estoril Praia','Vitória SC','2026-12-06T18:00:00Z'),
 ('Famalicao','Academico Viseu','FC Famalicão','Académico de Viseu FC','2026-12-06T20:30:00Z')]):
 m=dict(id=str(i),league='Portugal Primeira Liga',home=h,away=a,kickoff_utc=kick)
 r=dict(id='espn-football-ppl-'+str(i),provider='ESPN',a=x,b=y,competition='Liga Portugal',country='Portugal',start=kick)
 def bind_ppl(rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
 assert bind_ppl([r])['id']==r['id']
 assert bind_ppl([{**r,'competition':'Primeira Liga'}])['id']==r['id']
 for wrong in ({'country':'Brazil'},{'country':''},{'competition':'Liga Portugal 2'},{'competition':'Liga Portugal Women'},{'a':x+' U19'},{'b':y+' B'},{'kickoffConfirmed':False},{'sourceConflicts':['test']}):
  assert not bind_ppl([{**r,**wrong}]),wrong
 assert not bind_ppl([r,{**r,'id':'scores24-football-ppl-'+str(i)}])
print('PASS seven retained Portuguese top-flight pairs and scoped identity safeguards')


# The retained Western Sydney / Perth match has two provider IDs.
# Recognize the league scope, but never resolve the duplicate automatically.
m=dict(id='202801752',league='A-League',home='Western Sydney Wanderers',away='Perth Glory',kickoff_utc='2026-12-05T08:40:00Z')
r=dict(id='espn-football-401892130',provider='ESPN',a='Western Sydney Wanderers FC',b='Perth Glory FC',competition='A-League Men',country='Australia',start='2026-12-05T08:40Z')
s=dict(id='betapilive-football-6adb1f777762417de8966653',provider='Betapilive',a='Western Sydney Wanderers',b='Perth Glory',competition='Australia. A League',country='Australia',start='2026-12-05T15:40:00+07:00')
def bind_au(rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
assert bind_au([r])['id']==r['id'] and bind_au([s])['id']==s['id']
assert not bind_au([r,s])
for wrong in ({'country':'Austria'},{'country':''},{'competition':'A-League Women'},{'competition':'A-League Youth'},{'a':'Western Sydney Wanderers U21'},{'b':'Perth Glory II'},{'gender':'women','competition':'A-League Women'},{'kickoffConfirmed':False},{'sourceConflicts':['test']}):
 assert not bind_au([{**r,**wrong}]),wrong
e=M['football_duplicate_evidence'](m,M['mapping_index']([r,s],'football'))
assert e['classification']=='cross_provider_candidates' and e['allExactKickoff']
print('PASS retained Australian A-League identity and duplicate quarantine')


# Greek league names observed in the primary-source health report.
# Exact participants and kickoff still required; no speculative team aliases.
m=dict(id='greek-scope',league='Greece Super League 1',home='Kalamata',away='Levadiakos',kickoff_utc='2026-12-06T13:00:00Z')
r=dict(id='espn-football-greek-scope',provider='ESPN',a='Kalamata',b='Levadiakos',competition='Greek Super League',country='Greece',start=m['kickoff_utc'])
def bind_gr(rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
assert bind_gr([r])['id']==r['id']
s={**r,'id':'betapilive-football-greek-scope','provider':'Betapilive','competition':'Greece. SuperLeague'}
assert bind_gr([s])['id']==s['id']
assert not bind_gr([r,s])
for wrong in ({'country':''},{'country':'Cyprus'},{'competition':'Greece. SuperLeague 2'},{'competition':'Greek Super League Women'},{'competition':'Greek Cup'},{'a':'Kalamata U19'},{'b':'Levadiakos II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':'2026-12-06T13:15:00Z'}):
 assert not bind_gr([{**r,**wrong}]),wrong
print('PASS Greek senior league scope, exact identity and duplicate guards')


# Exact source-league labels observed in the retained health audit.
# These synthetic fixtures exercise the scopes without claiming that a
# candidate exists in the actual primary board. Retained replay measures it.
for country,league,primary,h,a,kick,wrong_leagues in [
 ('Chile','Chile Liga de Primera','Chilean Primera','Huachipato','Nublense','2026-12-05T21:00:00Z',('Chilean Primera B','Chilean Primera Women','Copa Chile')),
 ('Spain','Spain Segunda','Spain. Segunda Division','Sabadell','Eibar','2026-12-05T15:15:00Z',('Spain. Segunda Division RFEF. Group 3','Spain. Primera Division','Spain. Segunda Division Women'))]:
 m=dict(id='scope-test',league=league,home=h,away=a,kickoff_utc=kick)
 r=dict(id='espn-football-scope-test',provider='ESPN',a=h,b=a,competition=primary,country=country,start=kick)
 def bind_scope(rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
 assert bind_scope([r])['id']==r['id']
 for wrong in ({'country':''},{'country':'Argentina'},{'competition':wrong_leagues[0]},{'competition':wrong_leagues[1]},{'competition':wrong_leagues[2]},{'a':h+' U19'},{'b':a+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']}):
  assert not bind_scope([{**r,**wrong}]),wrong
 assert not bind_scope([r,{**r,'id':'scores24-football-scope-test'}])
print('PASS country-scoped Chilean Primera and Spanish Segunda Division labels')


# Retained women's qualifying playoff review. Country teams may omit a
# terminal women's marker only within these explicitly women's scopes.
m=dict(id='205326802',league='Womens World Cup Qual',home='Iceland (W)',away='Portugal (W)',kickoff_utc='2026-12-05T14:00:00Z')
r=dict(id='espn-football-401916363',provider='ESPN',a='Iceland',b='Portugal',competition='WWCQ - UEFA, Playoff Phase - Second Round',start='2026-12-05T14:00Z',gender='women')
s=dict(id='betapilive-football-6b0a3635cdd963bcfc3ff2f0',provider='Betapilive',a='Iceland (Women)',b='Portugal (Women)',competition='World Cup Qualification. Women - (Promotion - Play-off)',start='2026-12-05T21:00:00+07:00',gender='women')
def bind_wwcq(source,rows):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
assert bind_wwcq(m,[r])['id']==r['id'] and bind_wwcq(m,[s])['id']==s['id']
assert not bind_wwcq(m,[r,s])
assert not bind_wwcq({**m,'gender':'men'},[r])
for wrong in ({'competition':'World Cup Qualification'},{'competition':'Women U20 World Cup Qualification'},{'competition':"Women's International Friendly"},{'a':'Iceland U19'},{'gender':'men'},{'gender':'mixed'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':'2026-12-05T14:15:00Z'}):
 assert not bind_wwcq(m,[{**r,**wrong}]),wrong
e=M['football_duplicate_evidence'](m,M['mapping_index']([r,s],'football'))
assert e['classification']=='cross_provider_candidates' and e['allExactKickoff']
print("PASS retained women's World Cup qualifying scopes and duplicate quarantine")


# Women's qualifier diagnostics and reviewed links must agree with the
# automatic scope guard, even when the source omits gender.
ww_source=dict(id='ww-context',league='Womens World Cup Qual',home='Iceland (W)',away='Portugal (W)',kickoff_utc='2026-12-05T14:00:00Z')
ww_good=dict(id='espn-football-ww-context',provider='ESPN',a='Iceland',b='Portugal',competition='WWCQ - UEFA, Playoff Phase - Second Round',start=ww_source['kickoff_utc'],gender='women')
ww_bad={**ww_good,'id':'scores24-football-ww-context','gender':'men'}
ww_index=M['mapping_index']([ww_good,ww_bad],'football')
assert M['football_duplicate_evidence'](ww_source,ww_index) is None
assert M['football_duplicate_candidate_details'](ww_source,ww_index)==[]
assert M['mapping_rejection'](ww_source,M['mapping_index']([ww_bad],'football'),{},'football')=='context_conflict'
assert all(x['matchId']!=ww_bad['id'] for x in M['review_candidates'](ww_source,[ww_good,ww_bad],'football'))
ww_approval={ww_source['id']:{'sport':'football','status':'approved','source':M['source_signature'](ww_source),'fixture':M['fixture_signature'](ww_bad),'matchId':ww_bad['id'],'reversed':False,'evidence':['https://example.org/a','https://example.org/b'],'reviewedBy':'test','reviewedAt':'2026-12-05T10:00:00Z'}}
assert M['approved_bind'](ww_source,[ww_bad],ww_approval,'football') is None
assert M['resolve_board']([ww_source],[ww_good,ww_bad],'football',{})[1][ww_source['id']]['id']==ww_good['id']
print('PASS qualifier context consistency across automatic, reviewed and diagnostic paths')


# DED full names from the retained Football-Data.org board. Later dates
# are synthetic scope checks, not a claim of independently verified fixtures.
for i,(h,a,x,y,kick) in enumerate([
 ('Ajax','FC Utrecht','AFC Ajax','FC Utrecht','2026-12-06T13:30:00Z'),
 ('PSV','Telstar','PSV','Telstar 1963','2026-12-13T11:15:00Z'),
 ('FC Groningen','Feyenoord','FC Groningen','Feyenoord Rotterdam','2026-12-13T13:30:00Z'),
 ('Ajax','Cambuur Leeuwarden','AFC Ajax','SC Cambuur-Leeuwarden','2026-12-13T19:00:00Z')]):
 m=dict(id=str(i),league='Netherlands Eredivisie',home=h,away=a,kickoff_utc=kick)
 r=dict(id='espn-football-ded-'+str(i),provider='ESPN',a=x,b=y,competition='Eredivisie',country='Netherlands',start=kick)
 def bind_ded(rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
 assert bind_ded([r])['id']==r['id']
 for wrong in ({'country':'Belgium'},{'country':''},{'competition':'Eerste Divisie'},{'competition':'Eredivisie Women'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']}):
  assert not bind_ded([{**r,**wrong}]),wrong
 assert not bind_ded([r,{**r,'id':'scores24-football-ded-'+str(i)}])
print('PASS Dutch Eredivisie scoped full club names and duplicate guards')


# A newly discovered duplicate can invalidate a previously bound ID.
# Preserve both exact candidate IDs and their review evidence without
# transferring the archived price or selecting the former ID by default.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp)
 day='2026-12-05';kick=day+'T15:30:00Z'
 m=dict(sourceMatchId='204331310',home='Willem II',away='Feyenoord',league='Netherlands Eredivisie',kickoffUtc=kick,state='matched',matchId='betapilive-football-6a35905e5e99bd05c63ee4d1',sourceContext={})
 r=dict(id=m['matchId'],provider='Betapilive',a='Willem II',b='Feyenoord',competition='Netherlands. Eredivisie',country='Netherlands',start=kick)
 s=dict(id='espn-football-review-test',provider='ESPN',a='Willem II',b='Feyenoord Rotterdam',competition='Eredivisie',country='Netherlands',start=kick)
 p=dist/'sports-daily'/'football'/(day+'.json.gz')
 M['save'](p,{'sport':'football','date':day,'matches':[r,s]})
 raw=p.read_bytes()
 doc={'sport':'football','checkedAt':day+'T08:19:59Z','sourceCatalog':[m]}
 snapshot=copy.deepcopy(doc)
 report=M['football_retained_mapping_replay'](doc,dist,M['instant'](day+'T09:00:00Z'))
 review=report['priorCanonicalReview']
 assert review['total']==1 and not review['truncated']
 e=review['entries'][0]
 assert e['reason']=='ambiguous_scoped_identity' and e['previousMatchId']==r['id'] and e['candidateMatchId'] is None
 assert e['duplicateEvidence']['allExactKickoff'] and e['duplicateEvidence']['classification']=='cross_provider_candidates'
 assert {c['matchId'] for c in e['reviewCandidates']}=={r['id'],s['id']}
 assert report['combinedIdentityScenario']['stableCanonical']==0 and report['combinedIdentityScenario']['scenarioCombined']==0
 assert p.read_bytes()==raw and doc==snapshot
print('PASS prior canonical duplicate evidence retains both IDs without price transfer')


# Audit source schema without retaining values, guessing alternate-field
# semantics, or changing identity acceptance. Empty versus invalid matters.
shape=M['football_context_shape_audit']([
 {'country':'France','gender':'women','kickoffConfirmed':False},
 {'country':None,'gender':'','discipline':42,'kickoffConfirmed':'false','sourceConflicts':[],'country_code':'FR','metadata':{'secret':'not retained'}},
 {'sourceConflicts':[{'private':'not retained'}],'league_country':'France'},
 {}])
assert shape['eligibleRows']==4 and shape['rowsWithRetainedContext']==2
assert shape['fields']['country']=={'retained':1,'present_unusable':1,'absent':2}
assert shape['fields']['kickoffConfirmed']=={'retained':1,'present_unusable':1,'absent':2}
assert shape['fields']['sourceConflicts']=={'retained':1,'present_unusable':1,'absent':2}
assert shape['alternativeKeysPresent']=={'country_code':1,'metadata':1,'league_country':1}
assert 'not retained' not in str(shape) and 'France' not in str(shape)
assert M['football_context_shape_audit']([])['eligibleRows']==0
print('PASS bounded football context schema audit with no raw values')


# Seven retained Dec 7 exact-kickoff review pairs. Synthetic fixture
# reproduction validates narrow scopes; real replay reports actual gains.
for i,(league,h,a,competition,x,y,kick) in enumerate([
 ('Myanmar National League','Dagon Star United FC','Chinland FC','Myanmar. Premier League','Dagon Star United','Chinland','09:00'),
 ('Spain Primera Division RFEF Group 2','Atletico Madrid B','Rayo Majadahonda','Spain. Primera Division RFEF. Group 2','Atletico Madrid II','Rayo Majadahonda','11:00'),
 ('Portugal U23 League','Gil Vicente U23','Leixoes U23','Portugal Championship U23','Gil Vicente U23','Leixoes U23','11:00'),
 ('Vietnam V-League','Da Nang','Viettel FC','Vietnam. V-League','SHB Da Nang','Viettel','11:00'),
 ('Serbia Super Liga','Radnicki Nis','IMT Novi Belgrade','Serbia. SuperLiga','Radnicki Nis','IMT Novi Beograd','12:00'),
 ('Thailand Premier League','Prachuap FC','BG Pathum United','Thailand. Thai Premier League','Prachuap','BG Pathum United','12:00'),
 ('Portugal U23 League','Braga U23','Academico Viseu U23','Portugal Championship U23','Braga U23','Academico Viseu U23','14:00')]):
 m=dict(id='dec7-'+str(i),league=league,home=h,away=a,kickoff_utc='2026-12-07T'+kick+':00Z')
 r=dict(id='betapilive-football-dec7-'+str(i),provider='Betapilive',a=x,b=y,competition=competition,start=m['kickoff_utc'])
 def bind_dec7(rows):return M['resolve_board']([m],rows,'football',{})[1].get(m['id'])
 assert bind_dec7([r])['id']==r['id'],league
 for wrong in ({'competition':competition+' Women'},{'competition':competition+' Cup'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']}):
  assert not bind_dec7([{**r,**wrong}]),(league,wrong)
 assert not bind_dec7([r,{**r,'id':'scores24-football-dec7-'+str(i)}])
 if league=='Portugal U23 League':
  assert not bind_dec7([{**r,'competition':'Portugal Championship','a':x.replace(' U23',''),'b':y.replace(' U23','')}])
 if league=='Spain Primera Division RFEF Group 2':
  assert not bind_dec7([{**r,'competition':competition.replace('2','1')}])
print('PASS seven Dec 7 scoped football review pairs and rejection guards')


# Invalid retained rows must not silently shrink the scenario denominator.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp)
 stamp=M['instant']('2026-12-07T03:00:00Z')
 row=dict(sourceMatchId='one',home='Home',away='Away',league='Test League',kickoffUtc='2026-12-07T12:00:00Z',state='unmatched')
 doc=dict(sport='football',checkedAt=stamp.isoformat(),sourceCatalog=[row])
 def audit(rows):
  report=M['football_retained_mapping_replay']({**doc,'sourceCatalog':rows},dist,stamp)
  return report['combinedIdentityScenario'],report['replayDenominatorAudit']
 scenario,report=audit([row])
 assert scenario is not None and report['scenarioBlockers']==[] and report['replayedRows']==1
 for bad,excluded,blocker in [
  (None,'malformed_row','malformed_catalog_rows'),
  ({**row,'sourceMatchId':' '},'missing_source_id','eligible_rows_not_replayed'),
  ({**row,'sourceMatchId':'two','kickoffUtc':'invalid'},'invalid_kickoff','eligible_rows_not_replayed'),
  ({**row,'sourceMatchId':'two','kickoffUtc':'2027-12-07T12:00:00Z'},'outside_replay_window','eligible_rows_not_replayed'),
  ({**row,'sourceMatchId':'two','home':' '},'missing_identity_fields','eligible_rows_not_replayed')]:
  scenario,report=audit([row,bad])
  assert scenario is None and report['catalogRows']==2
  assert report['excludedRows']=={excluded:1} and blocker in report['scenarioBlockers']
 scenario,report=audit([row,row])
 assert scenario is None and report['scenarioBlockers']==['duplicate_source_ids']
 for state in ('unknown',None,{},[],42):
  scenario,report=audit([{**row,'state':state}])
  assert scenario is None and report['scenarioBlockers']==['unknown_source_state']
 scenario,report=audit([])
 assert scenario is None and report['scenarioBlockers']==['no_eligible_rows']
print('PASS football replay denominator audit and malformed-row guard')

# Eight exact-kickoff retained review pairs from the 10:03 ICT board.
# Test aliases only in their observed competition, with ambiguity guards.
for i,(league,h,a,competition,x,y,kick) in enumerate([
 ('North Macedonia First League','KF Shkendija Haracine','Vardar Skopje','Republic of North Macedonia. First League','Shkendija Haracine','Vardar','11:00'),
 ('Kosovo Superliga','FC Prishtina','KF Gjilani','Kosovo. Superleague','Prishtina','KF Gjilani','12:00'),
 ('Kosovo Superliga','KF Drita','KF Dukagjini','Kosovo. Superleague','KF Drita','Dukagjini','12:00'),
 ('Saudi Arabia Division 1','Al Zulfi','Damac FC','Saudi Arabia. Division 1','Al Zulfi','Damac','12:15'),
 ('Greece Super League 2','Nestos Chrisoupolis','Apollon Kalamarias','Greece. SuperLeague 2','Nestos Chrysoupoli','Apollon Kalamarias','13:00'),
 ('Tunisia League 2','CS M\'saken','AS Megrine','Tunisia. Ligue 2','CS M\'saken','Megrine','13:00'),
 ('Tunisia League 2','OC Kerkennah','AS Soliman','Tunisia. Ligue 2','OC Kerkennah','AS Slimane','13:00'),
 ('Tunisia League 2','Tataouine','CS Chebba','Tunisia. Ligue 2','Tataouine','Chebba','13:00')]):
 m=dict(id='dec7-next-'+str(i),league=league,home=h,away=a,kickoff_utc='2026-12-07T'+kick+':00Z')
 r=dict(id='betapilive-football-next-'+str(i),provider='Betapilive',a=x,b=y,competition=competition,start=m['kickoff_utc'])
 def bind_next(rows,source=m):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert bind_next([r])['id']==r['id'],league
 for wrong in ({'competition':competition+' Women'},{'competition':competition+' Cup'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](r['start'])+M['dt'].timedelta(minutes=2)).isoformat()}):
  assert not bind_next([{**r,**wrong}]),(league,wrong)
 assert not bind_next([r,{**r,'id':'scores24-football-next-'+str(i)}])
 assert not bind_next([{**r,'gender':'women'}],{**m,'gender':'men'})
print('PASS eight further retained Dec 7 football identities and safety guards')

# Eleven exact-kickoff retained review pairs from the 11:11 ICT board.
for i,(league,h,a,competition,x,y,kick) in enumerate([
 ('Uganda Premier League','Kitara FC','Mbarara City','Uganda. Premier League','Kitara','Mbarara City','13:00'),
 ('Tunisia League 2','SC Ben Arous','Stade Soussien','Tunisia. Ligue 2','\u202aSporting Club Ben Arous','Stade Soussien','13:00'),
 ('Tunisia League 2','ES Bouchamma','JS Kairouanaise','Tunisia. Ligue 2','Bouchamma','JS Kairouan','13:00'),
 ('Tunisia League 2','EM Mahdia','ES Beni-Khalled','Tunisia. Ligue 2','El Makarem de Mahdia','Etoile sportive de Beni Khalled','13:00'),
 ('Saudi Arabia Division 1','Hajer','Al Wahda Mecca','Saudi Arabia. Division 1','Hajer Club','Al-Wehda Mecca','14:30'),
 ('Spain Primera Division RFEF Group 1','Merida','Zamora CF','Spain. Primera Division RFEF. Group 1','Merida','Zamora','15:00'),
 ('Ghana Division 1','7th Wave FC','Golden Kick SC','Ghana. Division 1','7th Wave','Golden Kick','15:00'),
 ('Cyprus Division 1','Omonia Aradippou','Aris Limassol','Cyprus. First Division','Omonia Aradippou','Aris Limassol','17:00'),
 ('Croatia HNL','HNK Rijeka','NK Lokomotiva Zagreb','Croatia. HNL','Rijeka','NK Lokomotiva','17:00'),
 ('Israel Leumit Liga','FC Kafr Qasim','Maccabi Bnei Raina','Israel. Liga Leumit','Kafr Qasim','Maccabi Bnei Reineh','17:00'),
 ('Israel Leumit Liga','Bnei Yehuda Tel Aviv','Maccabi Kabilio Jaffa','Israel. Liga Leumit','Bnei Yehuda Tel Aviv','Maccabi Yafo Kabilyo','17:00')]):
 m=dict(id='dec7-late-'+str(i),league=league,home=h,away=a,kickoff_utc='2026-12-07T'+kick+':00Z')
 r=dict(id='betapilive-football-late-'+str(i),provider='Betapilive',a=x,b=y,competition=competition,start=M['instant'](m['kickoff_utc']).astimezone(M['TZ']).isoformat())
 def bind_late(rows,source=m):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert bind_late([r])['id']==r['id'],league
 for wrong in ({'competition':competition+' Women'},{'competition':competition+' Cup'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](r['start'])+M['dt'].timedelta(minutes=2)).isoformat()}):
  assert not bind_late([{**r,**wrong}]),(league,wrong)
 assert not bind_late([r,{**r,'id':'scores24-football-late-'+str(i)}])
 assert not bind_late([{**r,'gender':'women'}],{**m,'gender':'men'})
 if league=='Spain Primera Division RFEF Group 1':
  assert not bind_late([{**r,'competition':competition.replace('Group 1','Group 2')}])
print('PASS eleven later Dec 7 fixture identities, Bangkok midnight and rejection guards')

# Eleven additional exact-kickoff pairs retained at 11:11 ICT.
# The overnight local date is derived from an offset-aware timestamp.
for i,(league,h,a,competition,x,y,kick) in enumerate([
 ('Greece Super League 2','Pyrgos AFC','Athens Kallithea','Greece. SuperLeague 2','AFC Pyrgos','Kallithea','13:00'),
 ('Azerbaijan Premier League','Safa Baku','Neftchi Baku','Azerbaijan. Premier League','Shafa Baku','Neftchi Baku','15:00'),
 ('Bulgaria First League','Ludogorets Razgrad','Cherno More Varna','Bulgaria. First League','Ludogorets 1945','Cherno More Varna','16:00'),
 ('Liberia First Division','LPRC Oilers FC','Wologisi FC','Liberia. First Division','LPRC Oilers','Wologizi','16:00'),
 ('Greece Super League 1','Panetolikos','Atromitos Athinon','Greek Super League','Panetolikos','Atromitos','17:00'),
 ('Spain Primera Division RFEF Group 1','Mirandes','CD Extremadura','Spain. Primera Division RFEF. Group 1','Mirandes','Extremadura','17:15'),
 ('Cyprus Division 1','Anorthosis Famagusta','AEK Larnaca','Cyprus. First Division','Anorthosis','AEK Larnaca','18:00'),
 ('Romania Liga I','Dinamo Bucharest','Otelul Galati','Romania. Liga 1','Dinamo Bucuresti','Otelul Galati','18:00'),
 ('Netherlands Eerste Divisie','FC Dordrecht','Vitesse','Keuken Kampioen Divisie','FC Dordrecht','Vitesse','19:00'),
 ('England Southern Premier League Central','Redditch','Banbury','England. Southern Premier League. Central','Redditch United','Banbury United','19:45'),
 ('England National League South','Chelmsford','Hemel Hempstead','England. National League South','Chelmsford City','Hemel Hempstead Town','19:45')]):
 m=dict(id='dec7-overnight-'+str(i),league=league,home=h,away=a,kickoff_utc='2026-12-07T'+kick+':00Z')
 r=dict(id='betapilive-football-overnight-'+str(i),provider='Betapilive',a=x,b=y,competition=competition,start=M['instant'](m['kickoff_utc']).astimezone(M['TZ']).isoformat())
 if competition=='Greek Super League':
  r.update(id='espn-football-401896715',provider='ESPN',country='GR',kickoffConfirmed=True)
 def bind_overnight(rows,source=m):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert bind_overnight([r])['id']==r['id'],league
 for wrong in ({'competition':competition+' Women'},{'competition':competition+' Cup'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](r['start'])+M['dt'].timedelta(minutes=2)).isoformat()}):
  assert not bind_overnight([{**r,**wrong}]),(league,wrong)
 assert not bind_overnight([r,{**r,'id':'scores24-football-overnight-'+str(i)}])
 assert not bind_overnight([{**r,'gender':'women'}],{**m,'gender':'men'})
 if league=='Spain Primera Division RFEF Group 1':
  assert not bind_overnight([{**r,'competition':competition.replace('Group 1','Group 2')}])
 if league=='Netherlands Eerste Divisie':
  assert not bind_overnight([{**r,'competition':'Eredivisie'}])
print('PASS eleven remaining exact-kickoff Dec 7 football review pairs and scope guards')

# Retained future board: explicit stage scope and participant variants.
for i,(league,h,a,competition,x,y,day,kick) in enumerate([
 ('Jamaica Premier League','Molynes United FC','Humble Lions','Jamaica. National Premier League','Molynes United','Humble Lions','07','22:05'),
 ('South Africa Premier','Siwelele FC','Durban City','South African Premiership','Siwelele','Durban City','08','17:30'),
 ('AFC Champions League Elite','Al Gharafa','Al-Nassr Riyadh','AFC Champions League Elite, West Region','Al-Gharafa','Al Nassr','08','16:00'),
 ('AFC Champions League Elite','Al Ahli Jeddah','Shabab Al Ahli Dubai','AFC Champions League Elite, West Region','Al Ahli','Shabab Al Ahli','08','18:15'),
 ('England National League','Boreham Wood','Sutton Utd','National League','Boreham Wood','Sutton United','08','19:00'),
 ('England National League','Aldershot','Altrincham','National League','Aldershot Town','Altrincham','08','19:45'),
 ('England National League','Hartlepool','Forest Green','National League','Hartlepool United','Forest Green Rovers','08','19:45'),
 ('England National League','Kidderminster','Carlisle','National League','Kidderminster Harriers','Carlisle United','08','19:45'),
 ('England Championship','Blackburn','Norwich','EFL Championship','Blackburn Rovers','Norwich City','08','19:45'),
 ('England Championship','Millwall','Sheff Utd','EFL Championship','Millwall','Sheffield United','08','19:45'),
 ('England Championship','Wrexham','Charlton','EFL Championship','Wrexham','Charlton Athletic','08','19:45'),
 ('England Championship','Birmingham','Watford','EFL Championship','Birmingham City','Watford','08','20:00'),
 ('England Championship','West Ham','Middlesbrough','EFL Championship','West Ham United','Middlesbrough','08','20:00'),
 ('England EFL Trophy','Accrington Stanley','Tranmere','EFL Trophy, Round of 32','Accrington Stanley','Tranmere Rovers','08','19:00'),
 ('England EFL Trophy','Stockport','Port Vale','EFL Trophy, Round of 32','Stockport County','Port Vale','08','19:00'),
 ('England EFL Trophy','Stevenage','Gillingham','EFL Trophy, Round of 32','Stevenage','Gillingham','08','19:00'),
 ('England EFL Trophy','Cambridge Utd','Exeter','EFL Trophy, Round of 32','Cambridge United','Exeter City','08','19:00'),
 ('England EFL Trophy','Chesterfield','Oldham','EFL Trophy, Round of 32','Chesterfield','Oldham Athletic','08','19:00'),
 ('FIFA Intercontinental Cup','Palmeiras','Toluca','Intercontinental Cup, Second Round','Palmeiras','Toluca','09','17:00')]):
 m=dict(id='dec8-future-'+str(i),league=league,home=h,away=a,kickoff_utc='2026-12-'+day+'T'+kick+':00Z')
 r=dict(id='betapilive-football-future-'+str(i),provider='Betapilive',a=x,b=y,competition=competition,start=M['instant'](m['kickoff_utc']).astimezone(M['TZ']).isoformat())
 if competition=='National League':
  r['country']='England'
 def bind_future(rows,source=m):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert bind_future([r])['id']==r['id'],league
 for wrong in ({'competition':competition+' Women'},{'competition':competition+' Friendly'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](r['start'])+M['dt'].timedelta(minutes=2)).isoformat()}):
  assert not bind_future([{**r,**wrong}]),(league,wrong)
 assert not bind_future([r,{**r,'id':'scores24-football-future-'+str(i)}])
 assert not bind_future([{**r,'gender':'women'}],{**m,'gender':'men'})
 if league=='England EFL Trophy':
  assert not bind_future([{**r,'competition':'EFL Cup, Round of 32'}])
 if league=='England National League':
  assert not bind_future([{**r,'country':'France'}])
print('PASS nineteen retained future fixture identities and explicit stage boundaries')

# Retained future board: scoped variants in Dec 9-13 UTC fixtures.
for i,(league,h,a,competition,x,y,country,day,kick) in enumerate([
 ('Italy Serie B','Verona','Avellino','Italian Serie B','Hellas Verona','US Avellino','IT','09','18:00'),
 ('England EFL Trophy','Plymouth','Peterborough','EFL Trophy, Round of 32','Plymouth Argyle','Peterborough United','England','09','19:00'),
 ('England Championship','Lincoln City','Stoke','EFL Championship','Lincoln City','Stoke City','England','09','19:45'),
 ('England Championship','Preston','Portsmouth','EFL Championship','Preston North End','Portsmouth','England','09','19:45'),
 ('England National League','Gateshead','Halifax','National League','Gateshead','FC Halifax Town','England','09','19:45'),
 ('England National League','Yeovil','Wealdstone','National League','Yeovil Town','Wealdstone','England','09','19:45'),
 ('A-League','Adelaide United','Macarthur FC','A-League Men','Adelaide United FC','Macarthur FC','AU','11','08:40'),
 ('A-League','Perth Glory','Melbourne City','A-League Men','Perth Glory FC','Melbourne City FC','AU','11','10:45'),
 ('France Ligue 2','Guingamp','Dijon','Ligue 2','Guingamp','Dijon FCO','FR','11','19:00'),
 ('France Ligue 2','Laval','Dunkerque','Ligue 2','Stade Laval','Dunkerque','FR','11','19:00'),
 ('Scotland Championship','Arbroath','Partick','SPFL Championship','Arbroath','Partick Thistle','Scotland','11','19:30'),
 ('A-League','Central Coast Mariners','Brisbane Roar','A-League Men','Central Coast Mariners FC','Brisbane Roar FC','AU','12','06:00'),
 ('England Championship','Preston','Middlesbrough','EFL Championship','Preston North End','Middlesbrough','England','12','12:30'),
 ('England Championship','Stoke','West Brom','EFL Championship','Stoke City','West Bromwich Albion','England','12','12:30'),
 ('England League 2','Tranmere','York','EFL League Two','Tranmere Rovers','York City','England','12','12:30'),
 ('France Ligue 2','Pau','St Etienne','Ligue 2','Pau','Saint-Étienne','FR','12','13:00'),
 ('England League 2','Oldham','Gillingham','EFL League Two','Oldham Athletic','Gillingham','England','12','15:00'),
 ('England League 2','Shrewsbury','Port Vale','EFL League Two','Shrewsbury Town','Port Vale','England','12','15:00'),
 ('Scotland Championship','Dunfermline','Stenhousemuir','SPFL Championship','Dunfermline Athletic','Stenhousemuir','Scotland','12','15:00'),
 ('Scotland Championship','Raith','Morton','SPFL Championship','Raith Rovers','Greenock Morton','Scotland','12','15:00'),
 ('Austria Bundesliga','WSG Tirol','SCR Altach','Austrian Bundesliga','WSG Swarovski Tirol','SC Rheindorf Altach','AT','12','16:00'),
 ('Austria Bundesliga','Rapid Vienna','SV Ried','Austrian Bundesliga','Rapid Vienna','SV Josko Ried','AT','12','18:30'),
 ('Austria Bundesliga','FC Salzburg','Wolfsberger AC','Austrian Bundesliga','RB Salzburg','Wolfsberger','AT','13','13:30')]):
 m=dict(id='dec9-future-'+str(i),league=league,home=h,away=a,country=country,kickoff_utc='2026-12-'+day+'T'+kick+':00Z')
 r=dict(id='betapilive-football-dec9-'+str(i),provider='Betapilive',a=x,b=y,competition=competition,country=country,start=M['instant'](m['kickoff_utc']).astimezone(M['TZ']).isoformat())
 def bind_dec9(rows,source=m):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert bind_dec9([r])['id']==r['id'],league
 for wrong in ({'competition':competition+' Women'},{'competition':competition+' Friendly'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'country':'Brazil'},{'start':(M['instant'](r['start'])+M['dt'].timedelta(minutes=2)).isoformat()}):
  assert not bind_dec9([{**r,**wrong}]),(league,wrong)
 assert not bind_dec9([r,{**r,'id':'scores24-football-dec9-'+str(i)}])
 assert not bind_dec9([{**r,'gender':'women'}],{**m,'gender':'men'})
print('PASS twenty-three retained Dec 9-13 football fixture variants and rejection guards')

# Retained women's senior and explicitly U21 cup identities, Dec 7-13 UTC.
for i,(league,h,a,competition,x,y,day,kick) in enumerate([
 ('England U21 Premier League Cup','Coventry U21','Bromley U21','England. Premier League Cup','Coventry City U21','Bromley U21','07','19:00'),
 ('England U21 Premier League Cup','Plymouth U21','Bournemouth U21','England. Premier League Cup','Plymouth Argyle U21','Bournemouth U21','07','19:00'),
 ('England U21 Premier League Cup','Preston U21','Burnley U21','England. Premier League Cup','Preston North End U21','Burnley U21','07','19:00'),
 ('England U21 Premier League Cup','Sheff Utd U21','Brighton U21','England. Premier League Cup','Sheffield United U21','Brighton & Hove Albion U21','07','19:00'),
 ('England U21 Premier League Cup','Stockport U21','Leeds U21','England. Premier League Cup','Stockport County U21','Leeds United U21','07','19:00'),
 ('England Super League Women','Everton (W)','Arsenal (W)',"Women's Super League",'Everton','Arsenal','11','19:00'),
 ('England Super League Women','Tottenham (W)','Charlton (W)',"Women's Super League",'Tottenham Hotspur','Charlton Athletic','11','19:00'),
 ('England Super League Women','Chelsea (W)','London City Lionesses (W)',"Women's Super League",'Chelsea','London City Lionesses','12','12:45'),
 ('England Super League Women','Crystal Palace (W)','Man City (W)',"Women's Super League",'Crystal Palace','Manchester City','13','12:00'),
 ('England Super League Women','Birmingham (W)','Liverpool (W)',"Women's Super League",'Birmingham City','Liverpool','13','14:00'),
 ('England Super League Women','West Ham (W)','Aston Villa (W)',"Women's Super League",'West Ham United','Aston Villa','13','14:00')]):
 m=dict(id='dec7-scope-'+str(i),league=league,home=h,away=a,kickoff_utc='2026-12-'+day+'T'+kick+':00Z')
 r=dict(id='betapilive-football-scope-'+str(i),provider='Betapilive',a=x,b=y,competition=competition,start=M['instant'](m['kickoff_utc']).astimezone(M['TZ']).isoformat())
 def bind_scope(rows,source=m):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert bind_scope([r])['id']==r['id'],league
 for wrong in ({'competition':'English Premier League'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](r['start'])+M['dt'].timedelta(minutes=2)).isoformat()}):
  assert not bind_scope([{**r,**wrong}]),(league,wrong)
 assert not bind_scope([r,{**r,'id':'scores24-football-scope-'+str(i)}])
 if 'U21' in league:
  for gender in ('women','female','mixed'):
   assert not bind_scope([{**r,'gender':gender}])
  for wrong in ({'a':x.removesuffix(' U21')},{'b':y.replace('U21','U23')},{'competition':'England FA Cup','competitionOriginal':competition}):
   assert not bind_scope([{**r,**wrong}])
  assert not bind_scope([r],{**m,'home':h.removesuffix(' U21')})
 else:
  for gender in ('men','male','mixed'):
   assert not bind_scope([{**r,'gender':gender}])
  assert not bind_scope([{**r,'competition':'English Premier League','competitionOriginal':competition}])
  assert not bind_scope([r],{**m,'gender':'men'})
print('PASS eleven retained women and U21 football identities and strict qualifiers')

# December 7 retained source review: two exact-time single-candidate identities.
for sid,h,a,league,rid,home,away,competition,kickoff,gender in (
 ('205555669','Union Volley Napoli','Porto Viro','Italy A2','betapilive-volleyball-6b0ce1d3cdd963bcfc442fbb','Union Volley Napoli','Porto Viro','Italy. Serie A2','2026-12-07T15:00:00Z','men'),
 ('205775357','SMS PZPS Szczyrk (W)','BAS Bialystok (W)','Poland 1 Liga Women','betapilive-volleyball-6b0ce1decdd963bcfc442fcd','SMS Szczyrk (Women)','Bas Bialystok (Women)','Poland. League 1. Women','2026-12-07T17:00:00Z','women'),
):
 source=dict(id=sid,home=h,away=a,league=league,kickoff_utc=kickoff,gender=gender)
 canonical=dict(id=rid,a=home,b=away,competition=competition,start=kickoff,gender=gender)
 def vb_lookup(m,rows):return M['resolve_board']([m],rows,'volleyball',{})[1].get(m['id'])
 assert vb_lookup(source,[canonical])['id']==rid
 assert vb_lookup(dict(source,home=a,away=h),[canonical])['_movioddsReversed']
 assert vb_lookup(source,[canonical,dict(canonical,id='duplicate')]) is None
 assert vb_lookup(source,[dict(canonical,gender='women' if gender=='men' else 'men')]) is None
 assert vb_lookup(source,[dict(canonical,sourceConflicts=['disputed'])]) is None
 assert vb_lookup(source,[dict(canonical,start=(M['instant'](kickoff)+dt.timedelta(minutes=5)).isoformat())]) is None
 assert vb_lookup(source,[dict(canonical,a=home+' II')]) is None
 assert vb_lookup(source,[dict(canonical,competition=competition+' Cup')]) is None
assert M['team_key']('SMS PZPS Szczyrk Women','volleyball','unrelated')!=M['team_key']('SMS Szczyrk Women','volleyball','unrelated')
assert M['league_key']('Italy A2','volleyball')!=M['league_key']('Italy SuperLega','volleyball')
print('PASS Italy A2 and Poland women League 1 scoped mappings')

# Fifteen retained exact-kickoff cases across explicit future cup stages
# and domestic divisions, Dec 11-17 UTC.
for i,(league,h,a,competition,x,y,country,day,kick) in enumerate([
 ('Germany Bundesliga II','Magdeburg','Nurnberg','2. Bundesliga','1. FC Magdeburg','1. FC Nürnberg','DE','11','17:30'),
 ('Germany Bundesliga II','Eintracht Braunschweig','Karlsruher SC','2. Bundesliga','TSV Eintracht Braunschweig','Karlsruher SC','DE','12','12:00'),
 ('Germany Bundesliga II','Hertha Berlin','Darmstadt','2. Bundesliga','Hertha Berlin','SV Darmstadt 98','DE','12','12:00'),
 ('Germany Bundesliga II','Dynamo Dresden','Cottbus','2. Bundesliga','Dynamo Dresden','Energie Cottbus','DE','12','19:30'),
 ('Germany Bundesliga II','Bochum','Heidenheim','2. Bundesliga','VfL Bochum','1. FC Heidenheim 1846','DE','13','12:30'),
 ('Germany Bundesliga II','Greuther Furth','Wolfsburg','2. Bundesliga','SpVgg Greuther Fürth','VfL Wolfsburg','DE','13','12:30'),
 ('USA MLS','New England','Charlotte FC','MLS, Eastern Conference - Final','New England Revolution','Charlotte FC','US','12','23:30'),
 ('USA MLS','Vancouver Whitecaps','St. Louis City SC','MLS, Western Conference - Final','Vancouver Whitecaps','St. Louis CITY SC','US','13','02:00'),
 ('Scotland League Cup','Hibernian','Rangers','Scottish League Cup, Final','Hibernian','Rangers','Scotland','13','15:00'),
 ('Austria Bundesliga','LASK Linz','FK Austria Vienna','Austrian Bundesliga','LASK Linz','Austria Vienna','AT','13','16:00'),
 ('Greece Super League 1','AE Kifisias','OFI Crete','Greek Super League','Kifisia','OFI Crete','GR','14','17:00'),
 ('England EFL Cup','Man City','Bradford','Carabao Cup, Quarterfinals','Manchester City','Bradford City','England','15','20:00'),
 ('England EFL Cup','Crystal Palace','Sunderland','Carabao Cup, Quarterfinals','Crystal Palace','Sunderland','England','16','19:30'),
 ('England EFL Cup','Liverpool','Bournemouth','Carabao Cup, Quarterfinals','Liverpool','AFC Bournemouth','England','16','20:00'),
 ('England EFL Cup','Fleetwood Town','Everton','Carabao Cup, Quarterfinals','Fleetwood Town','Everton','England','17','20:00')]):
 m=dict(id='dec11-stage-'+str(i),league=league,home=h,away=a,country=country,kickoff_utc='2026-12-'+day+'T'+kick+':00Z')
 r=dict(id='betapilive-football-stage-'+str(i),provider='Betapilive',a=x,b=y,competition=competition,country=country,start=M['instant'](m['kickoff_utc']).astimezone(M['TZ']).isoformat())
 def bind_stage(rows,source=m):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert bind_stage([r])['id']==r['id'],league
 for wrong in ({'competition':competition+' Women'},{'competition':competition+' Friendly'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'country':'Brazil'},{'start':(M['instant'](r['start'])+M['dt'].timedelta(minutes=2)).isoformat()}):
  assert not bind_stage([{**r,**wrong}]),(league,wrong)
 assert not bind_stage([r,{**r,'id':'scores24-football-stage-'+str(i)}])
 assert not bind_stage([{**r,'gender':'women'}],{**m,'gender':'men'})
 if league=='Germany Bundesliga II':
  assert not bind_stage([{**r,'competition':'Bundesliga'}])
 if league=='England EFL Cup':
  assert not bind_stage([{**r,'competition':'EFL Trophy, Round of 32'}])
print('PASS fifteen retained future cup, MLS and domestic league fixture identities')

# Malformed retained catalog entries must not abort the public coverage
# report or disappear from its denominator. Do not mutate the source.
bad_catalog={'sport':'football','checkedAt':'2026-12-07T05:10:00Z','excludedSimulated':None,'sourceCatalog':[
 {'league':'Test League','kickoffUtc':'2026-12-07T12:00:00Z','state':'matched'},
 None,
 {'league':'Test League','kickoffUtc':'2026-12-07T13:00:00Z','state':[]},
 {'league':'Test League','kickoffUtc':'2026-12-07T14:00:00Z','state':{'bad':True}},
 {'league':'Test League','kickoffUtc':'2026-12-07T15:00:00Z','state':'unexpected'},
 {'league':'eSoccer','state':'matched'}]}
quality=M['football_mapping_summary'](bad_catalog)
assert quality['eligible']==5 and quality['catalogued']==6
assert quality['excludedSimulated']==1 and quality['states']=={'matched':1,'unknown':4}
assert quality['catalogQuality']=={'malformedRows':1,'unknownStateRows':3,'validStateRows':1}
assert quality['dateCoverage']['byHorizon']['invalid_kickoff']['states']=={'unknown':1}
assert bad_catalog['sourceCatalog'][2]['state']==[]
assert M['football_mapping_summary'](None) is None
assert M['football_mapping_summary']({'sport':'football','checkedAt':'invalid','sourceCatalog':[]}) is None
print('PASS football malformed catalog summary preserves denominator and source')


# Dec 7 scoped Challenger competition-label recovery (retained exact-pair review).
for title,league in [('Copenhagen challenger','Challenger Copenhagen'),('Monastir 3 challenger','Challenger Monastir'),
                     ('Trnava 2 challenger','Challenger Trnava'),('La Paz challenger','Challenger La Paz')]:
 canonical={'id':'te-123','competition':title,'gender':'men','discipline':'singles',
            'a':'Alec Deckers','b':'Nikola Slavic','start':'2026-12-07T09:00:00Z'}
 source={'id':'1234','home':'Nikola Slavic','away':'Alec Deckers','league':league,'kickoff_utc':canonical['start']}
 index=M['mapping_index']([canonical],'tennis')
 assert M['smart_bind'](source,index,'tennis')['_movioddsReversed']
 for changes in ({'gender':'women'},{'discipline':'doubles'},{'start':'2026-12-14T09:00:00Z'},
                 {'a':'Deckers A.'}):
  wrong={**canonical,**changes}
  candidate={**source,'kickoff_utc':wrong['start']}
  assert M['smart_bind'](candidate,M['mapping_index']([wrong],'tennis'),'tennis') is None
 assert M['smart_bind']({**source,'kickoff_utc':'2026-12-07T09:01:00Z'},index,'tennis') is None
 assert M['smart_bind'](source,M['mapping_index']([canonical,{**canonical,'id':'te-456'}],'tennis'),'tennis') is None
print('PASS: date- and draw-scoped Dec 7 Challenger label variants with full names, time and ambiguity guards.')

# Corrupt or incomplete primary date boards must not hide healthy replay
# evidence or be mistaken for a completely missing source fixture.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);base=dist/'sports-daily'/'football'
 stamp=M['instant']('2026-12-07T03:00:00Z')
 doc={'sport':'football','checkedAt':stamp.isoformat(),'sourceCatalog':[]}
 for day in ('07','08','09','10','11'):
  doc['sourceCatalog'].append(dict(sourceMatchId=day,home='Home '+day,away='Away '+day,league='Test League',kickoffUtc='2026-12-'+day+'T12:00:00Z',state='unmatched'))
 good=base/'2026-12-07.json.gz'
 M['save'](good,{'sport':'football','date':'2026-12-07','matches':[
  dict(id='valid',a='Home 07',b='Away 07',competition='Test League',start='2026-12-07T12:00:00Z'),
  None,dict(id=[]),dict(id='wrong-date',start='2026-12-08T12:00:00Z')]})
 corrupt=base/'2026-12-08.json.gz';corrupt.write_bytes(b'not gzip')
 M['save'](base/'2026-12-09.json.gz',[])
 M['save'](base/'2026-12-10.json.gz',{'sport':'football','date':'2026-12-10','matches':[]})
 original=good.read_bytes()
 result=M['football_retained_mapping_replay'](doc,dist,stamp)
 board=result['primaryBoardQuality'];by_date={e['date']:e for e in board['dates']}
 assert result['primaryDateFiles']==2 and result['counts']['previouslyUnresolvedCandidate']==1
 assert by_date['2026-12-07']=={'date':'2026-12-07','state':'available','rows':4,'acceptedRows':1,'rejectedRows':{'invalid_identity':2,'invalid_or_wrong_date':1}}
 assert by_date['2026-12-08']['state']=='unreadable'
 assert by_date['2026-12-09']['state']=='invalid_board'
 assert by_date['2026-12-10']['state']=='no_eligible_rows'
 assert by_date['2026-12-11']['state']=='missing'
 assert sum(board['states'].values())==len(by_date)
 impact=result['unresolvedPrimaryBoardImpact']
 assert impact['states']=={'unreadable':1,'invalid_board':1,'no_eligible_rows':1,'missing':1}
 assert [e['date'] for e in impact['dates']]==['2026-12-08','2026-12-09','2026-12-10','2026-12-11']
 assert sum(e['total'] for e in impact['dates'])==4
 # A healthy board can still contain an unmatched source identity.
 extra=dict(doc['sourceCatalog'][0],sourceMatchId='extra',home='Other home')
 second=M['football_retained_mapping_replay']({**doc,'sourceCatalog':doc['sourceCatalog']+[extra]},dist,stamp)
 assert second['unresolvedPrimaryBoardImpact']['states']['available']==1
 assert second['counts']['previouslyUnresolvedCandidate']==1
 assert good.read_bytes()==original and corrupt.read_bytes()==b'not gzip'
print('PASS football replay board quality inventory survives corrupt date files')

# Nine remaining exact-kickoff candidates from the Dec 7 13:09 ICT board.
for i,(league,h,a,competition,x,y,day,kick) in enumerate([
 ('Hong Kong League Cup','Tai Po','Kitchee','Hong Kong. League Cup (Losers Play Off)','Tai Po','Kitchee','07','12:00'),
 ('Albania First Division','KF Beselidhja Lezhe','Bylis Ballsh','Albania. Division 1','Beselidhja Lezhe','KS Bylis Ballsh','07','12:30'),
 ('Albania Championship','FK Vora','AF Elbasani','Albania. Superliga','KF Vora','AF Elbasani','07','12:30'),
 ('Türkiye 1 Lig','Mardin 1969','Sariyer','Turkey. TFF 1. Lig','Mardin 1969 Spor','Sarıyer','07','14:00'),
 ('Albania Championship','FC Dinamo City','Vllaznia Shkoder','Albania. Superliga','Dinamo City','Vllaznia','07','17:30'),
 ('AFC Champions League Elite','Al-Sadd SC','Al Quwa Al Jawiya','AFC Champions League Elite, West Region','Al Sadd','Al-Quwa Al-Jawiya','07','18:15'),
 ('Netherlands Eerste Divisie','FC Utrecht Reserves','Almere City','Keuken Kampioen Divisie','Jong FC Utrecht','Almere City','07','19:00'),
 ('England EFL Trophy','Huddersfield','Newcastle U21','EFL Trophy, Round of 32','Huddersfield Town','Newcastle United U21','08','19:00'),
 ('England EFL Trophy','Oxford Utd','Brentford U21','EFL Trophy, Round of 32','Oxford United','Brentford U21','08','19:00')]):
 m=dict(id='dec7-remain-'+str(i),league=league,home=h,away=a,kickoff_utc='2026-12-'+day+'T'+kick+':00Z')
 r=dict(id='betapilive-football-remain-'+str(i),a=x,b=y,competition=competition,start=M['instant'](m['kickoff_utc']).astimezone(M['TZ']).isoformat())
 def bind_remaining(rows,source=m):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert bind_remaining([r])['id']==r['id'],league
 for wrong in ({'competition':competition+' Women'},{'competition':competition+' Friendly'},{'a':x+' U19'},{'b':y+' II'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](r['start'])+M['dt'].timedelta(minutes=2)).isoformat()}):
  assert not bind_remaining([{**r,**wrong}]),(league,wrong)
 assert not bind_remaining([r,{**r,'id':'scores24-football-remain-'+str(i)}])
 assert not bind_remaining([{**r,'gender':'women'}],{**m,'gender':'men'})
 if league=='Netherlands Eerste Divisie':
  assert not bind_remaining([{**r,'a':'FC Utrecht'}])
 if league=='England EFL Trophy':
  assert not bind_remaining([{**r,'b':y.removesuffix(' U21')}])
  assert not bind_remaining([{**r,'b':y.replace('U21','U23')}])
 if league=='Albania First Division':
  assert not bind_remaining([{**r,'competition':'Albania. Superliga'}])
print('PASS nine retained Dec 7 football review pairs including reserve and U21 guards')

# Supplemental fixtures are already present in the combined coverage.
# Their missing canonical links must not inflate the missing-fixture queue.
partition_rows=[
 {'league':'Test A','state':'matched'},
 {'league':'Test A','state':'supplemental','mappingDiagnostic':'missing_identity'},
 {'league':'Test B','state':'review_only','mappingDiagnostic':'ambiguous_scoped_identity'},
 {'league':'Test B','state':'unmatched','reason':'missing_identity'},
 {'league':'Test C','state':'unexpected','reason':{'private':'not published'}}]
partition=M['football_recovery_partition'](partition_rows)
assert partition['sourceRows']==5 and partition['canonicalRows']==1
assert partition['supplementalRows']==1 and partition['missingCombinedRows']==2 and partition['unknownRows']==1
assert partition['missingCombinedReasons']=={'ambiguous_scoped_identity':1,'missing_identity':1}
assert partition['supplementalCanonicalReasons']=={'missing_identity':1}
assert partition['reasonsByState']['unknown']=={'unknown':1}
assert partition['targets']['80']=={'targetCount':4,'canonicalGap':3,'combinedGap':2}
assert partition['targets']['90']=={'targetCount':5,'canonicalGap':4,'combinedGap':3}
assert partition['leagues'][0]=={'league':'Test B','missingCombined':2,'supplementalCanonicalGap':0,'unknown':0}
assert M['football_mapping_audit'](partition_rows[:4])['recoveryPartition']['missingCombinedRows']==2
assert M['football_recovery_partition']([])['targets']['95']=={'targetCount':0,'canonicalGap':0,'combinedGap':0}
summary_partition=M['football_mapping_summary']({'sport':'football','checkedAt':'2026-12-07T06:09:00Z','sourceCatalog':partition_rows+[None]})['recoveryPartition']
assert summary_partition['sourceRows']==6 and summary_partition['unknownRows']==2
assert summary_partition['missingCombinedRows']==2
print('PASS football recovery partitions and independent combined versus canonical targets')

# Automatic offline recovery across Bangkok midnight: retain archived source
# observation timestamps and source IDs, no network or manual alias approval.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp)
 stamp=M['instant']('2026-12-08T00:10:00+07:00')
 day='2026-12-08';kick='2026-12-07T18:00:00Z'
 m=dict(id='offline-bridge',home='Home FC',away='Away FC',league='Test League',kickoff_utc=kick)
 mid=M['supplemental_id']('football',m)
 entry=dict(sourceMatchId=m['id'],home=m['home'],away=m['away'],league=m['league'],kickoffUtc=kick,state='supplemental',supplementalId=mid)
 doc=dict(sport='football',checkedAt='2026-12-07T15:00:00Z',sourceCatalog=[entry])
 row=dict(id='espn-football-offline',a='Away FC',b='Home FC',competition='Test League',start=kick)
 p=dist/'sports-daily'/'football'/(day+'.json.gz')
 h=dist/'odds-history'/'football'/(day+'.json.gz')
 M['save'](p,dict(sport='football',date=day,matches=[row]))
 old=dict(matchId=mid,sourceMatchId=m['id'],provider='MoviOdds',source='https://moviodds.com/odds?sport=soccer',a=m['home'],b=m['away'],market='handicap',selection='A',line=-0.5,price=1.9,checkedAt='2026-12-07T15:00:00Z',period='match',phase='source_display',bookmaker='bet365')
 M['save'](h,dict(sport='football',date=day,records=[old]))
 original=copy.deepcopy(doc);primary_bytes=p.read_bytes();history_bytes=h.read_bytes()
 bridge=M['football_auto_retained_bridge']
 assert bridge(doc,dist,stamp,False)['status']=='publication_not_approved'
 assert bridge({**doc,'checkedAt':'2026-12-01T00:00:00Z'},dist,stamp,True)['status']=='missing_or_old_catalog'
 assert bridge({**doc,'sourceCatalog':[entry,entry]},dist,stamp,True)['status']=='invalid_catalog'
 assert bridge({**doc,'sourceCatalog':[{**entry,'supplementalId':'different'}]},dist,stamp,True)['newRecords']==0
 for wrong in ({'a':'Unrelated'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':'2026-12-07T18:00:30Z'}):
  M['save'](p,dict(sport='football',date=day,matches=[{**row,**wrong}]))
  assert bridge(doc,dist,stamp,True)['newRecords']==0
 M['save'](p,dict(sport='football',date=day,matches=[row,{**row,'id':'scores24-football-offline'}]))
 assert bridge(doc,dist,stamp,True)['newRecords']==0
 M['save'](p,dict(sport='football',date=day,matches=[row]))
 other={**entry,'sourceMatchId':'other','state':'unmatched'}
 assert bridge({**doc,'sourceCatalog':[entry,other]},dist,stamp,True)['newRecords']==0
 assert h.read_bytes()==history_bytes
 result=bridge(doc,dist,stamp,True)
 assert result['status']=='completed' and result['candidateFixtures']==1 and result['bridgedFixtures']==1 and result['newRecords']==1 and result['networkRequests']==0
 archived=M['read'](h,{})['records'];assert len(archived)==2 and old in archived
 copied=next(v for v in archived if v['matchId']==row['id'])
 assert copied['checkedAt']==old['checkedAt'] and copied['price']==old['price'] and copied['line']==0.5 and copied['selection']=='B' and copied['originalSupplementalMatchId']==mid
 assert M['strict_market_metrics']([copied],{row['id']},['handicap'],stamp)['handicap']['freshFullMatchCount']==0
 once=h.read_bytes();assert bridge(doc,dist,stamp,True)['newRecords']==0 and h.read_bytes()==once
 assert p.read_bytes()==primary_bytes and doc==original
print('PASS automatic retained football history recovery across midnight with idempotence and identity guards')

# The next successful board may omit a previously stored supplemental match.
# Retain its signature and actual observation time across board replacement.
inbox_fn=M['football_recovery_inbox'];working_fn=M['football_recovery_working_catalog']
t0=M['instant']('2026-12-07T15:00:00Z');t1=t0+dt.timedelta(hours=2);t2=t1+dt.timedelta(hours=2)
src=dict(id='carry-1',home='Home FC',away='Away FC',league='Test League',kickoff_utc='2026-12-08T12:00:00Z')
entry=dict(sourceMatchId=src['id'],home=src['home'],away=src['away'],league=src['league'],kickoffUtc=src['kickoff_utc'],state='supplemental',supplementalId=M['supplemental_id']('football',src))
old=dict(sport='football',checkedAt=t0.isoformat(),sourceCatalog=[entry])
new=dict(sport='football',checkedAt=t1.isoformat(),sourceCatalog=[])
kept=inbox_fn(old,new,t1)
assert len(kept)==1 and kept[0]['retainedCheckedAt']==t0.isoformat()
second={**new,'automaticRecoveryInbox':kept}
third={**new,'checkedAt':t2.isoformat()}
assert inbox_fn(second,third,t2)==kept
assert working_fn(second,t2)['sourceCatalog']==kept
assert second['sourceCatalog']==[] and M['football_mapping_summary'](second)['eligible']==0
assert inbox_fn(second,third,t0+dt.timedelta(hours=49))==[]
assert inbox_fn(old,{**new,'sourceCatalog':[{**entry,'state':'unmatched'}]},t1)==[]
assert inbox_fn(old,{**new,'excludedSimulated':[{'sourceMatchId':src['id']}]},t1)==[]
assert inbox_fn({**old,'sourceCatalog':[{**entry,'supplementalId':'wrong'}]},new,t1)==[]
assert inbox_fn({**old,'sourceCatalog':[{**entry,'sourceContext':{'sourceConflicts':True}}]},new,t1)==[]
assert inbox_fn({**old,'sourceCatalog':[{**entry,'sourceContext':{'kickoffConfirmed':False}}]},new,t1)==[]
assert inbox_fn({**old,'automaticRecoveryInbox':[{**kept[0],'sourceContext':{'country':'GB'}}]},new,t1)==[]
# A real offline bridge uses the carry-forward candidate even when the next
# board no longer lists the source. Reappearing source IDs block that retry.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-08'
 p=dist/'sports-daily'/'football'/(day+'.json.gz');h=dist/'odds-history'/'football'/(day+'.json.gz')
 row=dict(id='espn-football-carry',a=src['home'],b=src['away'],competition=src['league'],start=src['kickoff_utc'])
 record=dict(matchId=entry['supplementalId'],sourceMatchId=src['id'],provider='MoviOdds',source='https://moviodds.com/odds?sport=soccer',a=src['home'],b=src['away'],market='1x2',selection='1',price=1.9,checkedAt=t0.isoformat(),period='match',phase='source_display',bookmaker='bet365')
 M['save'](p,dict(sport='football',date=day,matches=[row]))
 M['save'](h,dict(sport='football',date=day,records=[record]))
 stamp=M['instant']('2026-12-08T02:00:00Z')
 assert M['football_auto_retained_bridge'](working_fn({**second,'sourceCatalog':[{**entry,'state':'unmatched'}]},stamp),dist,stamp,True)['newRecords']==0
 assert M['football_auto_retained_bridge'](working_fn(second,stamp),dist,stamp,True)['newRecords']==1
 assert M['football_auto_retained_bridge'](working_fn(second,stamp),dist,stamp,True)['newRecords']==0
print('PASS automatic football recovery inbox survives successful board replacement without refreshing evidence age')

# Persistent master evidence: count distinct exact fixtures, not repeated polls.
# Existing league-scoped identity rules remain the only automatic authority.
evidence_fn=M['football_identity_evidence']
t0=M['instant']('2026-12-07T07:00:00Z');t1=t0+dt.timedelta(hours=1)
m=dict(id='evidence-one',home='Man Utd',away='Tottenham',league='England Premier League',kickoff_utc='2026-12-08T15:00:00Z')
r=dict(id='espn-football-evidence-one',a='Tottenham Hotspur',b='Manchester United',competition='English Premier League',start=m['kickoff_utc'])
def identity_evidence_for(previous,source,rows,stamp):
 valid,links,_=M['resolve_board']([source],rows,'football',{})
 return evidence_fn(previous,valid,links,stamp)
first=identity_evidence_for({},m,[r],t0)
assert len(first['entries'])==3 and first['observationsThisBoard']==3
assert any(e['sourceName']=='Man Utd' and e['canonicalName']=='Manchester United' and e['scope']=='premierleague' for e in first['entries'])
repeat=identity_evidence_for({'identityEvidence':first},m,[r],t1)
assert all(len(e['fixtures'])==1 for e in repeat['entries'])
assert all(e['firstSeen']==t0.isoformat() and e['lastSeen']==t1.isoformat() for e in repeat['entries'])
m2={**m,'id':'evidence-two','kickoff_utc':'2026-12-15T15:00:00Z'}
r2={**r,'id':'espn-football-evidence-two','start':m2['kickoff_utc']}
second=identity_evidence_for({'identityEvidence':repeat},m2,[r2],t1)
assert all(len(e['fixtures'])==2 for e in second['entries'])
summary=M['football_identity_evidence_summary']({'identityEvidence':second})
assert summary=={'mode':'verified_mapping_evidence_only','teamNamePairs':2,'leagueNamePairs':1,'repeatedFixtureEvidencePairs':3,'automaticNewAliasPromotion':False,'truncated':False}
for bad in ([{**r,'competition':'Premier League Women'}],[{**r,'sourceConflicts':['test']}],[{**r,'kickoffConfirmed':False}],[{**r,'start':'2026-12-08T15:00:30Z'}],[r,{**r,'id':'scores24-football-evidence-one'}]):
 assert identity_evidence_for({},m,bad,t0)['entries']==[]
assert evidence_fn({},[m],{m['id']:{**r,'_movioddsMappingMode':'reviewed_source_id','_movioddsReversed':True}},t0)['entries']==[]
assert evidence_fn({'identityEvidence':second},[],{},t1)['entries']==second['entries']
assert M['football_identity_evidence_summary']({})['teamNamePairs']==0
print('PASS durable football team and league evidence counts distinct fixtures without learning unapproved aliases')

# A successful transport with an empty, simulated-only or malformed football
# snapshot cannot replace last-good evidence or mutate the archive.
intake=M['import_collected_board'];ready=M['football_collection_readiness']
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);stamp=M['instant']('2026-12-07T03:00:00Z');day='2026-12-07'
 p=dist/'sports-daily'/'football'/(day+'.json.gz')
 h=dist/'odds-history'/'football'/(day+'.json.gz')
 M['save'](p,dict(sport='football',date=day,matches=[]))
 M['save'](h,dict(sport='football',date=day,records=[]))
 before=(p.read_bytes(),h.read_bytes())
 source=dict(id='intake-test',sport='soccer',home='Home FC',away='Away FC',league='Test League',kickoff_utc='2026-12-07T12:00:00Z')
 for payload,state in [(None,'invalid_schema'),({'matches':{}},'invalid_schema'),({'matches':[]},'empty_board'),
  ({'matches':[None,{},dict(source,id=None),dict(source,kickoff_utc='invalid'),dict(source,away='Home FC'),dict(source,sport='tennis')]},'no_usable_real_fixtures'),
  ({'matches':[dict(source,league='eSoccer')]},'no_usable_real_fixtures')]:
  outcome=intake(payload,'football',stamp,dist)
  assert outcome['status']=='retained_previous_board' and outcome['imported'] is False
  assert outcome['collectionReadiness']['state']==state
  assert (p.read_bytes(),h.read_bytes())==before
  assert not (dist/'moviodds-daily').exists()
 assert ready({'matches':[source,dict(source,league='eSoccer'),None]})=={'state':'ready','rawRows':3,'usableRows':1,'simulatedRows':1,'invalidRows':1}
 result=intake({'matches':[source]},'football',stamp,dist)
 assert result['status']=='ok' and result['imported'] is True and result['sourceMatches']==1
print('PASS automatic football collection retains last-good state for unusable provider snapshots')

# Basketball provider transport may return HTTP success with no usable
# fixtures. Preserve the previous overlay and archive, then accept the
# next normal reserved response without an extra request.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);stamp=M['instant']('2026-12-09T01:00:00Z');day='2026-12-09'
 source=dict(id='basketball-intake',sport=M['SPORTS']['basketball'],home='Alpha Club',away='Beta Club',league='Test League',kickoff_utc=day+'T12:00:00Z',in_play=False)
 overlay=dist/'moviodds-daily'/'basketball'/(day+'.json.gz')
 h=dist/'odds-history'/'basketball'/(day+'.json.gz')
 M['save'](overlay,dict(sport='basketball',date=day,matches=[M['valid_supplemental'](source,'basketball',stamp)]))
 M['save'](h,dict(sport='basketball',date=day,records=[]))
 before=(overlay.read_bytes(),h.read_bytes())
 for payload,state in [(None,'invalid_schema'),({'matches':{}},'invalid_schema'),({'matches':[]},'empty_board'),({'matches':[None,{},dict(source,kickoff_utc='invalid'),dict(source,away='Alpha Club'),dict(source,sport='tennis')]},'no_usable_fixtures'),({'matches':[source,source]},'no_usable_fixtures'),({'matches':[dict(source,kickoffConfirmed=False),dict(source,id='other',sourceConflicts=True)]},'no_usable_fixtures')]:
  outcome=M['import_collected_board'](payload,'basketball',stamp,dist)
  assert outcome['status']=='retained_previous_board' and outcome['imported'] is False
  assert outcome['collectionReadiness']['state']==state
  assert (overlay.read_bytes(),h.read_bytes())==before
 assert M['basketball_collection_readiness']({'matches':[source,None]},stamp)['usableRows']==1
 outcome=M['import_collected_board']({'matches':[source]},'basketball',stamp,dist)
 assert outcome['status']=='ok' and outcome['imported'] is True and outcome['sourceMatches']==1
print('PASS basketball MoviOdds empty/invalid/duplicate board protection and next valid reserved intake')
# Retained source catalog explicitly identifies e-basketball H2H GG League.
# Keep its existing history but exclude it from real competition coverage.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);stamp=M['instant']('2026-12-09T01:00:00Z');day='2026-12-09'
 real=dict(id='real-basketball',sport=M['SPORTS']['basketball'],home='Alpha Club',away='Beta Club',league='Japan B League One',kickoff_utc=day+'T12:00:00Z',in_play=False)
 simulated={**real,'id':'simulated-basketball','league':'Ebasketball H2H GG League - 4x5mins','home':'ORL Magic (GRAVITY)','away':'DAL Mavericks (DOMAIN)'}
 assert M['simulated_basketball'](simulated['league'])
 for name in ('Japan B League One','NBA','China NBL','Australia. NBL','FIBA Europe Cup','WNCAAB','Hungary NB 1.A U21'):
  assert not M['simulated_basketball'](name)
 assert M['valid_supplemental'](simulated,'basketball',stamp) is None
 overlay=dist/'moviodds-daily'/'basketball'/(day+'.json.gz')
 h=dist/'odds-history'/'basketball'/(day+'.json.gz')
 prior=M['valid_supplemental'](real,'basketball',stamp)
 old_sim={**prior,'id':'old-ebasketball','competition':simulated['league'],'sourceMatchId':'simulated-basketball'}
 M['save'](overlay,dict(sport='basketball',date=day,matches=[prior,old_sim]))
 M['save'](h,dict(sport='basketball',date=day,records=[]))
 original=(overlay.read_bytes(),h.read_bytes())
 result=M['import_collected_board']({'matches':[simulated]},'basketball',stamp,dist)
 assert result['status']=='retained_previous_board' and result['collectionReadiness']['simulatedRows']==1
 assert (overlay.read_bytes(),h.read_bytes())==original
 result=M['import_collected_board']({'matches':[simulated,real]},'basketball',stamp,dist)
 assert result['status']=='ok' and result['sourceMatches']==1 and result['rawSourceMatches']==2 and result['excludedSimulated']==1 and result['realLeagueCount']==1
 assert all(r['competition']==real['league'] for r in M['read'](overlay,{})['matches'])
 assert h.read_bytes()==original[1]
print('PASS basketball real competition scope, simulated-only intake retention, mixed-board exclusion and archive preservation')

# Retained ESPN aliases are team-ID scoped, never learned from similarity.
stamp=M['instant']('2026-12-09T01:53:00Z')
feed='basketball/mens-college-basketball';key='ESPN|'+feed+'|2027'
url='https://site.api.espn.com/apis/v2/sports/'+feed+'/standings?season=2027&groups=50&limit=1000'
league="NCAA Men's Basketball"
row={'id':'espn-basketball-123','provider':'ESPN','competition':league,'gender':'men','a':'Alpha Wildcats','b':'Beta Eagles','aId':'10','bId':'20','start':'2026-12-09T02:00:00Z','sourceContexts':[{'provider':'ESPN','feed':feed,'leagueSlug':'mens-college-basketball','tableKey':key,'leagueName':league,'seasonYear':2027,'teamIds':['10','20']}]}
def team(tid,name,alias):
 return {'teamId':tid,'name':name,'aliases':[alias,name],'provider':'ESPN','source':url,'seasonYear':2027,'gender':'men','basis':'latest_verified_table','checkedAt':'2026-12-09T00:00:00Z'}
t={'sport':'basketball','provider':'ESPN','source':url,'gender':'men','rows':[team('10','Alpha Wildcats','Alpha'),team('20','Beta Eagles','Beta')]}
source={'id':'fixture','home':'Alpha','away':'Beta','league':'NCAAB','kickoff_utc':'2026-12-09T02:00:01Z'}
def bind_alias(rows,tables,m=source):
 enriched=M['basketball_espn_alias_rows'](rows,tables,stamp)
 return M['smart_bind'](m,M['mapping_index'](enriched,'basketball'),'basketball')
r=bind_alias([row],{key:t})
assert r and r['id']==row['id'] and r['_movioddsMappingMode']=='verified_espn_team_alias' and r['_movioddsReversed'] is False
assert bind_alias([row],{key:t},{**source,'home':'Beta','away':'Alpha'})['_movioddsReversed'] is True
for patch in ({'gender':'women'},{'aId':'99'},{'sourceConflicts':True},{'sourceContexts':[]},{'kickoffConfirmed':False}):
 assert not bind_alias([{**row,**patch}],{key:t}),patch
for patch in ({'league':'WNCAAB'},{'kickoff_utc':'2026-12-09T02:10:00Z'},{'sourceConflicts':True}):
 assert not bind_alias([row],{key:t},{**source,**patch}),patch
assert not bind_alias([row],{key:{**t,'rows':t['rows']+[team('30','Other Alpha','Alpha')]}})
assert not bind_alias([row,{**row,'id':'espn-basketball-124'}],{key:t})
assert not bind_alias([row],{key:{**t,'rows':[{**x,'checkedAt':'2026-11-01T00:00:00Z'} for x in t['rows']]}})
print('PASS basketball official ESPN NCAA aliases, unique team ID, reversal, strict kickoff and scope; no fuzzy automatic matching')
# WNCAAB source names explicitly end in (W), whereas ESPN school names
# do not. Only the retained women's NCAA team-ID alias directory qualifies.
wf='basketball/womens-college-basketball';wk='ESPN|'+wf+'|2027'
wu='https://site.api.espn.com/apis/v2/sports/'+wf+'/standings?season=2027&groups=50&limit=1000'
wl="NCAA Women's Basketball"
wr={**row,'gender':'women','competition':wl,'a':'Washington State Cougars','b':'Eastern Washington Eagles','sourceContexts':[{'provider':'ESPN','feed':wf,'leagueSlug':'womens-college-basketball','tableKey':wk,'leagueName':wl,'seasonYear':2027,'teamIds':['10','20']}]}
def womens_team(tid,name,alias):
 return {**team(tid,name,alias),'gender':'women','source':wu}
wt={'sport':'basketball','provider':'ESPN','source':wu,'gender':'women','rows':[womens_team('10','Washington State Cougars','Washington State'),womens_team('20','Eastern Washington Eagles','Eastern Washington')]}
wm={**source,'home':'Washington State (W)','away':'Eastern Washington (W)','league':'WNCAAB'}
matched=bind_alias([wr],{wk:wt},wm)
assert matched and matched['id']==wr['id'] and matched['_movioddsMappingMode']=='verified_espn_team_alias'
assert bind_alias([wr],{wk:wt},{**wm,'home':wm['away'],'away':wm['home']})['_movioddsReversed'] is True
assert not bind_alias([wr],{wk:wt},{**wm,'league':'NCAAB'})
assert not bind_alias([wr],{wk:wt},{**wm,'gender':'men'})
assert not bind_alias([wr],{wk:{**wt,'rows':wt['rows']+[womens_team('30','Other Cougars','Washington State')] }},wm)
assert not bind_alias([wr,{**wr,'id':'espn-basketball-duplicate'}],{wk:wt},wm)
assert not bind_alias([wr],{wk:wt},{**wm,'kickoff_utc':'2026-12-09T02:01:00Z'})
print('PASS basketball explicit WNCAAB suffix joins to verified official ESPN aliases only; scope, time, ownership and ambiguity retained')

# European BCL review pair with exact participants and kickoff in two timezones.
bcl={'id':'205584728','home':'Hapoel Holon','away':'Spartak Subotica','league':'Basketball Champions League','kickoff_utc':'2026-12-09T17:30:00Z'}
fixture={'id':'betapilive-basketball-bcl-example','provider':'Betapilive','a':'Hapoel Holon','b':'Spartak Subotica','competition':'FIBA Champions League','gender':'men','start':'2026-12-10T00:30:00+07:00'}
def resolve_bcl(rows,source=bcl,approvals=None):
 return M['resolve_board']([source],rows,'basketball',approvals or {})[1:]
links,reasons=resolve_bcl([fixture])
assert links[bcl['id']]['id']==fixture['id'] and not reasons
for patch in ({'competition':'FIBA Champions League Asia'},{'competition':'FIBA Europe Cup'},{'competition':'FIBA Champions League Women'},{'start':'2026-12-10T00:40:00+07:00'},{'sourceConflicts':True},{'kickoffConfirmed':False}):
 assert not resolve_bcl([{**fixture,**patch}])[0],patch
assert not resolve_bcl([fixture,dict(fixture,id='other')])[0]
assert not resolve_bcl([fixture],{**bcl,'sourceConflicts':True})[0]
assert not resolve_bcl([fixture],{**bcl,'kickoffConfirmed':False})[0]
assert not resolve_bcl([fixture],{**bcl,'gender':'women'})[0]
assert not resolve_bcl([fixture],approvals={bcl['id']:{'status':'invalid'}})[0]
assert M['league_key']('FIBA Champions League','football')!='basketballchampionsleague'
print('PASS basketball European BCL exact competition alias, timezone conversion, no ambiguous or contradicted fixture bindings')
# Exact scoped identities with shifted kickoffs remain review-only.
review=M['basketball_kickoff_review']
m={'id':'nba-time-example','home':'Atlanta Hawks','away':'Boston Celtics','league':'NBA','kickoff_utc':'2026-12-09T00:10:00Z'}
r={'id':'espn-basketball-time-example','provider':'ESPN','a':'Atlanta Hawks','b':'Boston Celtics','competition':'National Basketball Association','start':'2026-12-09T07:00:00+07:00','gender':'men'}
assert review(m,r)=={'sourceMinusCanonicalSeconds':600.0,'sameLeague':True,'participantEvidence':'scoped_exact','reason':'kickoff_review_required','reviewOnly':True}
assert M['smart_bind'](m,M['mapping_index']([r],'basketball'),'basketball') is None
assert review({**m,'kickoff_utc':'2026-12-08T23:50:00Z'},r)['sourceMinusCanonicalSeconds']==-600
assert review({**m,'kickoff_utc':'2026-12-09T00:00:00Z'},r)['reason']=='within_existing_time_gate'
assert review({**m,'kickoff_utc':'2026-12-09T02:00:00Z'},r) is None
assert review(m,{**r,'a':'Other Team'})['reason']=='participant_review_required'
assert review(m,{**r,'competition':'Other League'})['reason']=='league_review_required'
assert review(m,{**r,'sourceConflicts':True})['reason']=='source_conflict'
assert review(m,{**r,'kickoffConfirmed':False})['reason']=='unconfirmed_kickoff'
assert review({**m,'gender':'women'},r)['reason']=='context_conflict'
candidates=M['review_candidates'](m,[r],'basketball')
assert len(candidates)==1 and candidates[0]['kickoffReview']==review(m,r)
assert 'kickoffReview' not in M['review_candidates'](m,[r],'football')[0]
print('PASS basketball signed UTC kickoff review evidence; existing automatic time gate remains unchanged')
# Team alias memory records distinct independently verified events, not repeated polls.
memory=M['basketball_alias_memory']
stamp=M['instant']('2026-12-09T02:00:00Z')
source={'id':'alias-event-1','home':'Alpha','away':'Beta','league':'NCAAB','kickoff_utc':'2026-12-09T03:00:00Z'}
row={'id':'espn-basketball-101','provider':'ESPN','a':'Alpha Wildcats','b':'Beta Eagles','aId':'10','bId':'20','competition':"NCAA Men's Basketball",'gender':'men','start':'2026-12-09T03:00:00Z','sourceContexts':[{'provider':'ESPN','leagueName':"NCAA Men's Basketball",'feed':'basketball/mens-college-basketball','leagueSlug':'mens-college-basketball','seasonYear':2027,'tableKey':'ESPN|basketball/mens-college-basketball|2027','teamIds':['10','20']}],'_movioddsMappingMode':'verified_espn_team_alias','_movioddsReversed':False}
one=memory({},[source],{source['id']:row},{},stamp)
assert len(one['entries'])==2 and one['stateCounts']=={'single_fixture':2}
assert one['automaticAliasPromotion'] is False
two=memory({'teamAliasMemory':one},[source],{source['id']:row},{},stamp+dt.timedelta(hours=1))
assert two['stateCounts']=={'single_fixture':2}
source2={**source,'id':'alias-event-2','kickoff_utc':'2026-12-10T03:00:00Z'}
row2={**row,'id':'espn-basketball-102','start':source2['kickoff_utc']}
three=memory({'teamAliasMemory':two},[source2],{source2['id']:row2},{},stamp+dt.timedelta(days=1))
assert three['stateCounts']=={'repeated_evidence':2}
assert all(len(v['fixtureEvidence'])==2 for v in three['entries'])
reversed_source={**source,'home':'Beta','away':'Alpha'}
rev=memory({},[reversed_source],{source['id']:{**row,'_movioddsReversed':True}},{},stamp)
assert {v['sourceName']:v['teamId'] for v in rev['entries']}=={'Alpha':'10','Beta':'20'}
for patch in ({'_movioddsMappingMode':'review_only'},{'sourceConflicts':True},{'kickoffConfirmed':False},{'aId':'20'},{'start':'2026-12-09T03:10:00Z'}):
 assert not memory({},[source],{source['id']:{**row,**patch}},{},stamp)['entries'],patch
assert not memory({},[source,source],{source['id']:row},{},stamp)['entries']
assert not memory({},[source],{source['id']:row},{source['id']:'conflict'},stamp)['entries']
assert not memory({'teamAliasMemory':one},[],{},{},stamp+dt.timedelta(days=31))['entries']
conflicted=memory({'teamAliasMemory':one},[source2],{source2['id']:{**row2,'aId':'30'}},{},stamp+dt.timedelta(days=1))
assert conflicted['stateCounts']['ambiguous']==2
print('PASS basketball persistent scoped alias evidence, repeated distinct fixtures, reverse mapping, ambiguity and expiry')
# Retained alias memory can improve the review inbox but never auto-bind.
review_idx=M['basketball_memory_review_index']
review_match=M['basketball_memory_review']
current={**source,'id':'alias-event-3','kickoff_utc':'2026-12-11T03:00:00Z'}
fixture={**row,'id':'espn-basketball-103','start':current['kickoff_utc']}
clock=stamp+dt.timedelta(days=2)
index=review_idx([fixture],{'teamAliasMemory':three},clock)
suggestions=review_match(current,index)
assert len(suggestions)==1 and suggestions[0]['matchId']==fixture['id'] and suggestions[0]['reviewOnly'] is True
assert suggestions[0]['reviewBasis']=='repeated_verified_team_alias_evidence'
assert review_match({**current,'home':'Beta','away':'Alpha'},index)[0]['reversed'] is True
assert review_match({**current,'kickoff_utc':'2026-12-11T03:01:00Z'},index)==[]
assert not review_match({**current,'gender':'women'},index)
assert not review_match({**current,'league':'WNCAAB'},index)
assert not review_match({**current,'sourceConflicts':True},index)
assert not review_match(current,review_idx([fixture],{'teamAliasMemory':one},clock))
assert not review_match(current,review_idx([fixture],{'teamAliasMemory':conflicted},clock))
assert not review_match(current,review_idx([fixture,{**fixture,'id':'duplicate'}],{'teamAliasMemory':three},clock))
assert not review_match(current,review_idx([{**fixture,'aId':'999'}],{'teamAliasMemory':three},clock))
assert not review_match(current,review_idx([fixture],{'teamAliasMemory':three},clock+dt.timedelta(days=31)))
assert M['smart_bind'](current,M['mapping_index']([fixture],'basketball'),'basketball') is None
print('PASS basketball review-only alias memory replay, no automatic link, strict time and scope, repeated evidence and ambiguity rejection')







# A corrupt primary date must not abort the next normal football intake.
# Preserve affected overlays and archive bytes while processing healthy dates.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);stamp=M['instant']('2026-12-07T03:00:00Z')
 base_dir=dist/'sports-daily'/'football';bad_day='2026-12-08';good_day='2026-12-10'
 bad=base_dir/(bad_day+'.json.gz');bad.parent.mkdir(parents=True);bad.write_bytes(b'invalid gzip')
 blocked=dict(id='blocked-date',home='Blocked Home',away='Blocked Away',league='Test League',kickoff_utc=bad_day+'T12:00:00Z',in_play=False)
 healthy=dict(id='healthy-date',home='Healthy Home',away='Healthy Away',league='Test League',kickoff_utc=good_day+'T12:00:00Z',in_play=False)
 row=dict(id='espn-football-healthy',a=healthy['home'],b=healthy['away'],competition=healthy['league'],start=healthy['kickoff_utc'])
 p=base_dir/(good_day+'.json.gz');M['save'](p,dict(sport='football',date=good_day,matches=[row]))
 overlay=dist/'moviodds-daily'/'football'/(bad_day+'.json.gz')
 M['save'](overlay,dict(sport='football',date=bad_day,matches=[M['valid_supplemental'](blocked,'football',stamp)]))
 h=dist/'odds-history'/'football'/(bad_day+'.json.gz')
 M['save'](h,dict(sport='football',date=bad_day,records=[]))
 before=(bad.read_bytes(),p.read_bytes(),overlay.read_bytes(),h.read_bytes())
 result=M['import_collected_board']({'matches':[blocked,healthy]},'football',stamp,dist)
 assert result['status']=='ok' and result['matched']==1
 assert result['failedPrimaryDateFiles']==1 and result['primaryUnavailableRows']==1
 assert result['unmatchedReasons']['primary_board_unavailable']==1
 assert (bad.read_bytes(),p.read_bytes(),overlay.read_bytes(),h.read_bytes())==before
 # Next ordinary collection automatically resumes after the primary board heals.
 M['save'](bad,dict(sport='football',date=bad_day,matches=[dict(id='espn-football-healed',a=blocked['home'],b=blocked['away'],competition=blocked['league'],start=blocked['kickoff_utc'])]))
 recovered=M['import_collected_board']({'matches':[blocked,healthy]},'football',stamp,dist)
 assert recovered['matched']==2 and recovered['failedPrimaryDateFiles']==0 and recovered['primaryUnavailableRows']==0
 assert M['read'](overlay,{})['matches']==[]
print('PASS automatic football intake isolates damaged dates and resumes after the next valid refresh')

# Accumulated evidence must be revalidated against current scoped rules.
# Multiple spellings of one canonical key are not conflicting teams.
audit_fn=M['football_identity_reuse_audit']
stamp=M['instant']('2026-12-07T10:00:00Z')
scope=M['league_key']('England Premier League','football')
def ev(a,b,kind='team',scope=scope,hashes=None):
 return dict(kind=kind,scope=scope,sourceName=a,canonicalName=b,
  fixtures=hashes if hashes is not None else ['a'*32,'b'*32],firstSeen='2026-12-07T07:00:00Z',lastSeen='2026-12-07T09:00:00Z')
rows=[ev('Man Utd','Manchester United'),ev('Man Utd','Man Utd'),
 ev('Tottenham','Tottenham Hotspur',hashes=['a'*32,'a'*32]),
 ev('England Premier League','English Premier League','league'),
 ev('Unknown Team','Different Team'),
 ev('Conflicted Club','Club A'),ev('Conflicted Club','Club B'),
 ev('Spain La Liga','LALIGA','league',M['league_key']('Spain La Liga','football')),
 ev('Invalid','Invalid',hashes=['bad']),None]
doc={'identityEvidence':{'entries':rows}};original=copy.deepcopy(doc)
audit=audit_fn(doc,stamp)
assert audit['states']=={'invalid_evidence':2,'verified_reusable_existing_rule':3,'single_fixture_evidence':1,'rule_changed':1,'conflicting_canonical_keys':2,'context_required':1},audit
assert audit['automaticNewAliasPromotion'] is False
assert len(audit['reviewPairs'])==4 and audit['reviewTruncated'] is False
assert audit['byKind']['team']['conflicting_canonical_keys']==2
assert audit['byKind']['league']['context_required']==1
assert doc==original
assert audit_fn({},stamp)['states']=={}
print('PASS automatic football identity evidence revalidation and conflict quarantine')

# Preserve a previously verified supplemental identity if the same source
# returns while a primary date is temporarily damaged. This is not a new
# source alias or a reason to change the current coverage denominator.
with tempfile.TemporaryDirectory() as tmp:
 dist=pathlib.Path(tmp);day='2026-12-08'
 t0=M['instant']('2026-12-07T15:00:00Z');t1=M['instant']('2026-12-08T01:00:00Z')
 source=dict(id='primary-failure-retry',home='Home FC',away='Away FC',league='Test League',kickoff_utc=day+'T12:00:00Z')
 entry=dict(sourceMatchId=source['id'],home=source['home'],away=source['away'],league=source['league'],kickoffUtc=source['kickoff_utc'],state='supplemental',supplementalId=M['supplemental_id']('football',source))
 previous=dict(sport='football',checkedAt=t0.isoformat(),sourceCatalog=[entry])
 unavailable={**entry,'state':'unmatched','reason':'primary_board_unavailable'}
 current=dict(sport='football',checkedAt=t1.isoformat(),sourceCatalog=[unavailable])
 inbox=M['football_recovery_inbox'];working=M['football_recovery_working_catalog']
 kept=inbox(previous,current,t1)
 assert len(kept)==1 and kept[0]['retainedCheckedAt']==t0.isoformat()
 live={**current,'automaticRecoveryInbox':kept}
 copy_working=working(live,t1)
 assert copy_working['sourceCatalog']==kept and copy_working['recoveryInboxAppliedRows']==1
 assert live['sourceCatalog']==[unavailable] and M['football_mapping_summary'](live)['states']=={'unmatched':1}
 for changed in ({'home':'Different FC'},{'league':'Other League'},{'kickoffUtc':day+'T12:01:00Z'},{'sourceContext':{'country':'GB'}},{'reason':'participant_or_competition_unresolved'},{'state':'review_only'}):
  assert inbox(previous,{**current,'sourceCatalog':[{**unavailable,**changed}]},t1)==[]
 assert inbox(previous,{**current,'excludedSimulated':[{'sourceMatchId':source['id']}]},t1)==[]
 assert inbox(previous,{**current,'sourceCatalog':[unavailable,unavailable]},t1)==[]
 p=dist/'sports-daily'/'football'/(day+'.json.gz');p.parent.mkdir(parents=True);p.write_bytes(b'broken gzip')
 h=dist/'odds-history'/'football'/(day+'.json.gz')
 record=dict(matchId=entry['supplementalId'],sourceMatchId=source['id'],provider='MoviOdds',source='https://moviodds.com/odds?sport=soccer',a=source['home'],b=source['away'],market='1x2',selection='1',price=1.9,checkedAt=t0.isoformat(),period='match',phase='source_display',bookmaker='bet365')
 M['save'](h,dict(sport='football',date=day,records=[record]));before=h.read_bytes()
 bridge=M['football_auto_retained_bridge']
 assert bridge(copy_working,dist,t1,True)['newRecords']==0 and h.read_bytes()==before
 row=dict(id='espn-football-retry',a=source['home'],b=source['away'],competition=source['league'],start=source['kickoff_utc'])
 M['save'](p,dict(sport='football',date=day,matches=[row]))
 assert bridge(working(live,t1),dist,t1,True)['newRecords']==1
 assert bridge(working(live,t1),dist,t1,True)['newRecords']==0
 assert inbox(live,current,t0+dt.timedelta(hours=49))==[]
print('PASS automatic football history retry survives returning source during temporary primary-board failure')

# Durable cross-provider evidence is not a merge authority. Preserve exact
# candidate signatures across ordinary refreshes; invalidate changed IDs.
provider_evidence=M['football_provider_match_evidence']
t0=M['instant']('2026-12-08T01:00:00Z');t1=t0+dt.timedelta(hours=1)
m=dict(id='provider-evidence-one',home='Home FC',away='Away FC',league='Test League',kickoff_utc='2026-12-09T12:00:00Z')
r=dict(id='espn-football-evidence-1',a=m['home'],b=m['away'],competition=m['league'],start=m['kickoff_utc'])
r2={**r,'id':'scores24-football-evidence-1','a':r['b'],'b':r['a']}
idx=M['mapping_index']([r,r2],'football')
dup=M['football_duplicate_evidence'](m,idx)
dup['reviewCandidates']=M['football_duplicate_candidate_details'](m,idx)
entry=dict(sourceMatchId=m['id'],home=m['home'],away=m['away'],league=m['league'],kickoffUtc=m['kickoff_utc'],state='review_only',duplicateEvidence=dup)
first=provider_evidence({},[entry],t0)
assert len(first['entries'])==1 and first['automaticMerge'] is False
e=first['entries'][0]
assert e['state']=='observed_current_board' and len(e['candidates'])==2
assert e['candidates'][1]['reversed'] is True
previous={'providerMatchEvidence':first}
repeat=provider_evidence(previous,[entry],t1)
assert repeat['entries'][0]['firstSeen']==t0.isoformat() and repeat['entries'][0]['lastSeen']==t1.isoformat()
absent=provider_evidence(previous,[],t1)
assert absent['entries'][0]['state']=='not_on_current_board' and absent['entries'][0]['lastSeen']==t0.isoformat()
assert provider_evidence(previous,[{**entry,'state':'matched'}],t1)['entries']==[]
assert provider_evidence(previous,[entry,entry],t1)['entries']==[]
assert provider_evidence(previous,[{**entry,'home':'Other FC'}],t1)['entries']==[]
assert provider_evidence(previous,[],t0+dt.timedelta(days=8))['entries']==[]
for changed in ({'hasSourceConflicts':True},{'hasPendingKickoff':True},{'allExactKickoff':False},{'classification':'same_provider_multiple_ids'}):
 assert provider_evidence({},[{**entry,'duplicateEvidence':{**dup,**changed}}],t1)['entries']==[]
conflict=provider_evidence({},[entry,{**entry,'sourceMatchId':'other-source'}],t1)
assert len(conflict['entries'])==2 and all(e['state']=='conflicting_source_ids' for e in conflict['entries'])
summary=M['football_provider_match_summary']({'providerMatchEvidence':repeat})
assert summary['states']=={'observed_current_board':1} and summary['candidateIdsByProvider']=={'espn':1,'scores24':1}
assert summary['automaticMerge'] is False
print('PASS persistent football cross-provider identity evidence retains exact signatures without merging IDs')

# Cross-provider evidence must not look unambiguous when another source
# already holds one candidate as a matched row, even if evidence is stale.
assigned=dict(sourceMatchId='already-matched',state='matched',matchId=r['id'])
claimed=provider_evidence({},[entry,assigned],t0)
assert claimed['entries'][0]['state']=='conflicting_source_ids'
assert claimed['automaticMerge'] is False
assert provider_evidence(previous,[assigned],t1)['entries'][0]['state']=='conflicting_source_ids'
assert provider_evidence({},[entry,assigned,assigned],t0)['entries'][0]['state']=='conflicting_source_ids'
unrelated={**assigned,'matchId':'espn-football-other'}
assert provider_evidence({},[entry,unrelated],t0)['entries'][0]['state']=='observed_current_board'
assert provider_evidence({},[entry,{**assigned,'state':'unmatched'}],t0)['entries'][0]['state']=='observed_current_board'
assert provider_evidence(previous,[{**assigned,'sourceMatchId':entry['sourceMatchId']}],t1)['entries']==[]
print('PASS football provider evidence detects candidate ownership conflicts with matched rows')

# Provider evidence store corruption cannot confer inherited observation age.
import copy as _football_v9_copy
old_entry=first['entries'][0]
repeated_store={'providerMatchEvidence':{**first,'entries':[old_entry,_football_v9_copy.deepcopy(old_entry)]}}
assert provider_evidence(repeated_store,[],t1)['entries']==[]
assert provider_evidence(repeated_store,[entry],t1)['entries'][0]['firstSeen']==t1.isoformat()
corrupt_store=_football_v9_copy.deepcopy(previous)
corrupt_store['providerMatchEvidence']['entries'][0]['candidates'][0]['provider']='wrong-provider'
assert provider_evidence(corrupt_store,[],t1)['entries']==[]
assert provider_evidence(corrupt_store,[entry],t1)['entries'][0]['firstSeen']==t1.isoformat()
assert provider_evidence(previous,[entry],t1)['entries'][0]['firstSeen']==t0.isoformat()
print('PASS football persistent provider evidence rejects duplicate and inconsistent stored identities')

# A broken recovery evidence stage must not clear the other evidence stores.
refresh_memory=M['football_refresh_recovery_memory']
memory_health=M['football_recovery_memory_health']
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td)/'memory.json'
 doc=dict(sport='football',sourceCatalog=[entry],excludedSimulated=[])
 refresh_memory(p,doc,[m],{},t1)
 assert memory_health(doc)['previousStore']=='missing'
 assert set(memory_health(doc)['stages'].values())=={'ok'}
 assert len(doc['providerMatchEvidence']['entries'])==1
 p.write_text('{broken',encoding='utf-8')
 refresh_memory(p,doc,[m],{},t1)
 assert memory_health(doc)['previousStore']=='unavailable'
 assert len(doc['providerMatchEvidence']['entries'])==1
 M['save'](p,dict(sport='football',sourceCatalog=[],providerMatchEvidence=first))
 refresh_memory(p,doc,[m],None,t1)
 health=memory_health(doc)
 assert health['previousStore']=='loaded'
 assert health['stages']=={'automaticRecoveryInbox':'ok','identityEvidence':'failed','providerMatchEvidence':'ok'}
 assert doc['identityEvidence']['entries']==[]
 assert doc['providerMatchEvidence']['entries'][0]['firstSeen']==t0.isoformat()
 # Simulate a failure in the last stage with a successfully rebuilt inbox.
 g=refresh_memory.__globals__
 original_inbox=g['football_recovery_inbox'];original_provider=g['football_provider_match_evidence']
 try:
  sentinel=[{'sourceMatchId':'test-inbox-sentinel'}]
  g['football_recovery_inbox']=lambda *args:sentinel
  def broken_provider(*args):raise ValueError('synthetic private error')
  g['football_provider_match_evidence']=broken_provider
  refresh_memory(p,doc,[],{},t1)
  assert doc['automaticRecoveryInbox']==sentinel
  assert memory_health(doc)['stages']['providerMatchEvidence']=='failed'
  assert doc['providerMatchEvidence']['entries']==[]
  assert 'synthetic private error' not in str(memory_health(doc))
 finally:
  g['football_recovery_inbox']=original_inbox;g['football_provider_match_evidence']=original_provider
assert memory_health({})['previousStore']=='not_reported'
print('PASS football recovery evidence stages are isolated and report bounded health')

# Last-known-good backup restores only bounded, revalidated evidence.
backup_memory=M['football_memory_backup']
backup_path=M['football_memory_backup_path']
with tempfile.TemporaryDirectory() as td:
 p=pathlib.Path(td)/'football.json'
 doc=dict(sport='football',sourceCatalog=[entry],excludedSimulated=[])
 refresh_memory(p,doc,[m],{},t0)
 backup_memory(p,doc,t0)
 assert memory_health(doc)['backupWrite']=='saved'
 b=backup_path(p);before=b.read_bytes()
 p.write_text('{broken',encoding='utf-8')
 refresh_memory(p,doc,[m],{},t1)
 assert memory_health(doc)['previousStore']=='unavailable'
 assert memory_health(doc)['backupRead']=='loaded'
 assert doc['providerMatchEvidence']['entries'][0]['firstSeen']==t0.isoformat()
 absent=dict(sport='football',sourceCatalog=[],excludedSimulated=[])
 refresh_memory(p,absent,[],{},t1)
 assert absent['providerMatchEvidence']['entries']==[]
 assert absent['automaticRecoveryInbox']==[]
 refresh_memory(p,doc,[m],None,t1)
 backup_memory(p,doc,t1)
 assert memory_health(doc)['backupWrite']=='skipped_failed_stage' and b.read_bytes()==before
 refresh_memory(p,doc,[m],{},t0+dt.timedelta(hours=49))
 assert memory_health(doc)['backupRead']=='expired'
 refresh_memory(p,doc,[m],{},t0-dt.timedelta(seconds=1))
 assert memory_health(doc)['backupRead']=='unavailable'
 b.write_text('{invalid',encoding='utf-8')
 refresh_memory(p,doc,[m],{},t1)
 assert memory_health(doc)['backupRead']=='unavailable'
 assert doc['providerMatchEvidence']['entries'][0]['firstSeen']==t1.isoformat()
 # A healthy current store takes precedence even if a backup exists.
 M['save'](p,dict(sport='football',sourceCatalog=[],providerMatchEvidence=first))
 refresh_memory(p,doc,[m],{},t1)
 assert memory_health(doc)['backupRead']=='not_needed'
 assert doc['providerMatchEvidence']['entries'][0]['firstSeen']==t0.isoformat()
print('PASS football bounded last-known-good memory backup and safe fallback')

# Priority queue uses the current Bangkok day and never authorizes a binding.
priority=M['football_recovery_priority']
pt=M['instant']('2026-12-08T16:00:00Z')
row=dict(sourceMatchId='priority-1',home='Home',away='Away',league='Test League',kickoffUtc='2026-12-08T18:00:00Z',state='unmatched',mappingDiagnostic='participant_or_competition_unresolved')
pdoc=dict(sport='football',checkedAt=pt.isoformat(),sourceCatalog=[row,{**row,'sourceMatchId':'priority-2','state':'supplemental'},{**row,'sourceMatchId':'priority-3','reason':'primary_board_unavailable'},{**row,'sourceMatchId':'priority-4','sourceContext':{'sourceConflicts':['conflict']}},{**row,'sourceMatchId':'priority-5','state':'matched'},{**row,'sourceMatchId':'duplicate'},{**row,'sourceMatchId':'duplicate'},None])
report=priority(pdoc,pt)
assert report['sourceRows']==8 and report['counts']=={'missing_combined':3,'canonical_only':1,'matched':1}
assert report['excluded']=={'invalid_or_duplicate_source_id':2,'malformed':1}
assert report['queue'][0]['horizon']=='next_1_to_3' and report['queue'][0]['gap']=='missing_combined'
assert report['actions']=={'verify_team_or_league':2,'retry_primary_board':1,'verify_context':1}
assert sum(r['rows'] for r in report['queue'])==4
assert priority(pdoc,pt+dt.timedelta(hours=2))['queue'][0]['horizon']=='today'
assert priority(pdoc,pt-dt.timedelta(seconds=1)) is None
assert report['networkRequests']==0 and report['automaticPromotion'] is False
print('PASS football priority report separates missing and supplemental work and ages across Bangkok midnight')

# Seven retained Dec 8 fixtures: exact opponent, kickoff and league scope;
# no generalized suffix removal, no automatic merge of duplicate IDs.
for i,(league,h,a,competition,x,y,kick,country) in enumerate([
 ('Jamaica Premier League','Racing United FC','Cavalier','Jamaica. National Premier League','Racing United','Cavalier','01:00','JM'),
 ('Indonesia Liga Nusantara','Persikotas Nusantara FC','Persikota Tangerang','Indonesia. Liga Nusantara (First stage)','Persikotas Nusantara','Persikota Tangerang','08:30','ID'),
 ('Indonesia Liga Nusantara','Batavia FC','Persekat Kabupaten Tegal','Indonesia. Liga Nusantara (First stage)','Batavia','Persekat Kabupaten Tegal','08:30','ID'),
 ('Azerbaijan Division 1','Baku Sporting FC','Zaqatala','Azerbaijan. Division 1','Baku Sporting','Zaqatala','10:00','AZ'),
 ('Saudi Arabia Division 1','Al Raed','Al-Bukayriyah FC','Saudi Arabia. Division 1','Al-Raed','Al-Bukayriyah','12:15','SA'),
 ('Rwanda National League','Etincelles','Rwanda Police FC','Rwanda. National League','Etincelles','Rwanda Police','13:00','RW'),
 ('England National League North','Macclesfield FC','Marine','England. National League North','Macclesfield','Marine','19:45','England'),
]):
 m13=dict(id='v13-source-'+str(i),home=h,away=a,league=league,kickoff_utc='2026-12-08T'+kick+':00Z',country=country,gender='men')
 r13=dict(id='betapilive-football-v13-'+str(i),a=x,b=y,competition=competition,start=m13['kickoff_utc'],country=country,gender='men')
 def b13(rows,source=m13):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert b13([r13])['id']==r13['id'],league
 assert b13([{**r13,'a':y,'b':x}])['_movioddsReversed'] is True
 assert not b13([r13,{**r13,'id':'scores24-football-v13-'+str(i)}])
 for wrong in ({'competition':'Other League'},{'a':x+' U21'},{'b':y+' II'},{'gender':'women'},{'country':'Brazil'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](r13['start'])+dt.timedelta(minutes=2)).isoformat()}):
  assert not b13([{**r13,**wrong}]),(league,wrong)
 assert M['team_key']('Unknown FC','football',M['league_key'](league,'football'))!=M['team_key']('Unknown','football',M['league_key'](league,'football'))
 assert M['team_key'](h if h.endswith(' FC') else a,'football','unrelatedleague')!=M['team_key'](x if h.endswith(' FC') else y,'football','unrelatedleague')
print('PASS seven exact retained football identities with scoped FC aliases and negative controls')

# Eleven exact-time retained review cases across eight league scopes.
for i,(league,h,a,competition,x,y,kick,country) in enumerate([
 ('Thailand League Cup','Khonkaen','Sukhothai FC','Thailand. League Cup','Khonkaen','Sukhothai','2026-12-08T11:00:00Z','TH'),
 ('Indonesia Super League','Isenmulang Kalteng FC','Persija Jakarta','Indonesia. Super League','Isenmulang Kalteng','Persija Jakarta','2026-12-08T12:00:00Z','ID'),
 ('England Northern Premier League','Hyde Utd','Workington','England. Northern Premier League','Hyde United','Workington','2026-12-08T19:45:00Z','England'),
 ('England Southern Premier League Central','Leiston','Halesowen','England. Southern Premier League. Central','Leiston','Halesowen Town','2026-12-08T19:45:00Z','England'),
 ('England National League North','Hednesford','Merthyr Town','England. National League North','Hednesford Town','Merthyr Town','2026-12-08T19:45:00Z','England'),
 ('England National League South','Chesham','Weston Super Mare','England. National League South','Chesham United','Weston-super-Mare','2026-12-08T19:45:00Z','England'),
 ('England National League South','Ebbsfleet United','Slough','England. National League South','Ebbsfleet United','Slough Town','2026-12-08T19:45:00Z','England'),
 ('England National League South','Horsham','Torquay','England. National League South','Horsham','Torquay United','2026-12-08T19:45:00Z','England'),
 ('England National League South','Maidenhead Utd','Truro City','England. National League South','Maidenhead United','Truro City','2026-12-08T19:45:00Z','England'),
 ('England National League','Scunthorpe','AFC Fylde','National League','Scunthorpe United','AFC Fylde','2026-12-09T19:45:00Z','England'),
 ('India Super League','Chennaiyin FC','Churchill Brothers SC','Indian Super League','Chennaiyin FC','Churchill Brothers','2026-12-10T14:00:00Z','IN'),
]):
 m14=dict(id='v14-source-'+str(i),home=h,away=a,league=league,kickoff_utc=kick,country=country,gender='men')
 r14=dict(id='betapilive-football-v14-'+str(i),a=x,b=y,competition=competition,start=kick,country=country,gender='men')
 def b14(rows,source=m14):return M['resolve_board']([source],rows,'football',{})[1].get(source['id'])
 assert b14([r14])['id']==r14['id'],league
 assert b14([{**r14,'a':y,'b':x}])['_movioddsReversed'] is True
 assert not b14([r14,{**r14,'id':'scores24-football-v14-'+str(i)}])
 for wrong in ({'competition':'Other League'},{'a':x+' U21'},{'b':y+' II'},{'gender':'women'},{'country':'Brazil'},{'kickoffConfirmed':False},{'sourceConflicts':['test']},{'start':(M['instant'](kick)+dt.timedelta(minutes=2)).isoformat()}):
  assert not b14([{**r14,**wrong}]),(league,wrong)
 assert not b14([r14],{**m14,'league':'Other League'})
 assert any(M['team_key'](p,'football','unrelatedleague')!=M['team_key'](v,'football','unrelatedleague') for p,v in ((h,x),(a,y)))
print('PASS eleven scoped club-name variants with exact kickoff, unique binding and context safeguards')

# Badminton doubles: full four-player identity, same competition and
# category only. Reordered partner names and reversed sides are safe;
# surname-only candidates remain for independent review.
bd_source={'id':'bd-source','sport':'badminton','home':'Alpha Chen / Beta Wang','away':'Gamma Lee / Delta Kim','league':'Example Open MD','kickoff_utc':'2026-12-08T10:00:00Z'}
bd_row={'id':'bd-fixture','a':'Kim Delta / Lee Gamma','b':'Wang Beta / Chen Alpha','competition':'Example Open MD','start':'2026-12-08T10:00:00Z','gender':'men','discipline':'doubles'}
def bd_lookup(rows,source=bd_source):
 return M['resolve_board']([source],rows,'badminton',{})[1].get(source['id'])
hit=bd_lookup([bd_row])
assert hit and hit['_movioddsReversed'] is True and hit['_movioddsMappingMode']=='verified_full_doubles_partners'
assert not bd_lookup([dict(bd_row,a='Kim D / Lee G')])
assert not bd_lookup([dict(bd_row,competition='Example Open 2024 MD')])
assert not bd_lookup([dict(bd_row,gender='women')])
assert not bd_lookup([dict(bd_row,start='2026-12-08T10:01:00Z')])
assert not bd_lookup([dict(bd_row,kickoffConfirmed=False)])
assert not bd_lookup([dict(bd_row,sourceConflicts=['disputed'])])
assert not bd_lookup([bd_row,dict(bd_row,id='second')])
assert not bd_lookup([bd_row,dict(bd_row,a='Other Name',b='Another Name')])
assert not bd_lookup([bd_row],dict(bd_source,home='Chen / Wang',away='Lee / Kim'))
print('PASS: exact badminton full doubles identities, edition and category safety, ambiguity and kickoff protection')

# Retained Dec 8 board: exact singles candidates, including upcoming Dec 9.
# Scope IDs and UTC dates; do not widen the time window or guess names.
for sid,mid,h,a,x,y,league,competition,kick,gender in [
 ["205887886","te-3398744","Daniela Darta Feldmane","Carolina Gasparini","Daniela Darta Feldmane","Carolina Gasparini","W15 Monastir","Monastir 62 ITF","2026-12-08T10:00:00Z","women"],
 ["205858645","te-3398318","Chihiro Muramatsu","Vivian Yang","Chihiro Muramatsu","Vivian Yang","W15 Hamilton","Hamilton (NZ) ITF","2026-12-09T01:30:00Z","women"],
 ["205868905","te-3398504","Kamonwan Yodpetch","Sara Yoshida","Kamonwan Yodpetch","Sara Yoshida","W15 Hua Hin","Hua Hin 6 ITF","2026-12-09T03:00:00Z","women"],
 ["205920220","te-3399220","Matthew Dellavedova","Pierre Delage","Matthew Dellavedova","Pierre Delage","Challenger Nonthaburi","Nonthaburi 3 challenger","2026-12-09T03:30:00Z","men"],
 ["205920222","te-3399628","Yasutaka Uchiyama","Florent Bax","Yasutaka Uchiyama","Florent Bax","Challenger Nonthaburi","Nonthaburi 3 challenger","2026-12-09T03:30:00Z","men"],
 ["205868898","te-3398492","Gaeul Jang","Nana Onozawa","Gaeul Jang","Nana Onozawa","W15 Hua Hin","Hua Hin 6 ITF","2026-12-09T04:30:00Z","women"],
 ["205868902","te-3398500","Arina Arifullina","Ying Zhang","Arina Arifullina","Ying Zhang","W15 Hua Hin","Hua Hin 6 ITF","2026-12-09T04:30:00Z","women"],
 ["205869224","te-3398450","Moerani Bouzige","Ognjen Milic","Moerani Bouzige","Ognjen Milic","Challenger Nonthaburi","Nonthaburi 3 challenger","2026-12-09T05:00:00Z","men"],
 ["205866705","te-3398570","Alana Subasic","Heerae Im","Alana Subasic","Heerae  Im","W35 Singapore","Singapur 8 ITF","2026-12-09T06:00:00Z","women"],
 ["205866716","te-3398578","Erika Sema","Rada Zolotareva","Erika Sema","Rada Zolotareva","W35 Singapore","Singapur 8 ITF","2026-12-09T06:00:00Z","women"],
 ["205866718","te-3398580","Naho Sato","Yuno Kitahara","Naho Sato","Yuno Kitahara","W35 Singapore","Singapur 8 ITF","2026-12-09T06:00:00Z","women"],
 ["205868897","te-3398490","Jiaqi Wang","Onyu Choi","Jiaqi Wang","Onyu Choi","W15 Hua Hin","Hua Hin 6 ITF","2026-12-09T06:00:00Z","women"],
 ["205868900","te-3398496","Sun Min Ha","Gyeong Seo Lee","Sun Min Ha","Gyeong Seo Lee","W15 Hua Hin","Hua Hin 6 ITF","2026-12-09T06:00:00Z","women"],
 ["205873225","te-3398906","Federica Trevisan","Sae Noguchi","Federica Trevisan","Sae Noguchi","W15 Antalya","Antalya 37 ITF","2026-12-09T07:00:00Z","women"],
 ["205873227","te-3398908","Ilay Yoruk","Denise Valente","Ilay Yoruk","Denise Valente","W15 Antalya","Antalya 37 ITF","2026-12-09T07:00:00Z","women"],
 ["205873228","te-3398910","Cristina Diaz Adrover","Oceane Babel","Cristina Diaz Adrover","Oceane Babel","W15 Antalya","Antalya 37 ITF","2026-12-09T07:00:00Z","women"],
]:
 source=dict(id=sid,home=h,away=a,league=league,kickoff_utc=kick,gender=gender,discipline='singles')
 row=dict(id=mid,a=x,b=y,competition=competition,start=kick,gender=gender,discipline='singles',kickoffConfirmed=True)
 def scoped_lookup(rows,src=source):
  return M['resolve_board']([src],rows,'tennis',{})[1].get(src['id'])
 hit=scoped_lookup([row])
 assert hit and hit['id']==mid and not hit['_movioddsReversed'],mid
 assert scoped_lookup([{**row,'a':y,'b':x}])['_movioddsReversed'],mid
 for wrong in ({'id':'te-9999999'},{'competition':'Futures 2026'},{'gender':'mixed'},
               {'discipline':'doubles'},{'a':'Other Person'},{'kickoffConfirmed':False},
               {'sourceConflicts':['disputed']},{'start':(M['instant'](kick)+dt.timedelta(minutes=2)).isoformat()}):
  assert not scoped_lookup([{**row,**wrong}]),(mid,wrong)
 tomorrow=(M['instant'](kick)+dt.timedelta(days=1)).isoformat()
 assert not scoped_lookup([{**row,'start':tomorrow}],{**source,'kickoff_utc':tomorrow})
 assert not scoped_lookup([row,row])
 assert not scoped_lookup([row],{**source,'league':league+' Qual'})
 assert not scoped_lookup([row],{**source,'home':'Different Person'})
 assert not M['resolve_board']([source,{**source,'id':sid+'-duplicate'}],[row],'tennis',{})[1]
print('PASS: 16 retained tennis competition scopes, exact participants, reverse A/B, date, conflict and duplicate guards.')

# Explicit tennis doubles category is enforced for raw and full-name paths.
# Four independent full names can establish orientation, not a surname guess.
for code,gender in [('MD','men'),('WD','women'),('XD','mixed')]:
 source={'id':'td-'+code,'home':'Alpha Chen / Beta Wang','away':'Gamma Lee / Delta Kim',
         'league':'Example Tennis '+code,'kickoff_utc':'2026-12-09T10:00:00Z'}
 row={'id':'te-draw-'+code,'a':'Kim D. / Lee G.','b':'Wang B. / Chen A.',
      'competition':source['league'],'start':source['kickoff_utc'],'gender':gender,'discipline':'doubles',
      '_tennisFullDoubles':M['tennis_double_keys']('Kim Delta / Lee Gamma','Wang Beta / Chen Alpha')}
 def td_lookup(rows,src=source):return M['resolve_board']([src],rows,'tennis',{})[1].get(src['id'])
 hit=td_lookup([row])
 assert hit and hit['_movioddsReversed'] and hit['_movioddsMappingMode']=='verified_full_doubles_partners',code
 assert not td_lookup([{**row,'gender':'women' if gender!='women' else 'men'}])
 assert not td_lookup([{**row,'discipline':'singles'}])
 assert not td_lookup([{**row,'gender':''}])
 assert not td_lookup([row],{**source,'discipline':'singles'})
 assert not td_lookup([row],{**source,'gender':'women' if gender!='women' else 'men'})
 assert not td_lookup([row],{**source,'home':'Chen / Wang','away':'Lee / Kim'})
 assert not td_lookup([row,{**row,'id':'duplicate'}])
 assert not td_lookup([{**row,'start':'2026-12-09T10:01:00Z'}])
 raw={**row,'a':source['home'],'b':source['away']}
 assert td_lookup([raw])
 assert not td_lookup([{**raw,'gender':'women' if gender!='women' else 'men'}])
 assert not td_lookup([{**raw,'discipline':'singles'}])
 approval={'sport':'tennis','status':'approved','source':M['source_signature'](source),
           'fixture':M['fixture_signature'](row),'matchId':row['id'],'reversed':True,
           'evidence':['https://example.com/a','https://example.com/b'],'reviewedBy':'test',
           'reviewedAt':'2026-12-08T10:00:00Z'}
 assert M['approved_bind'](source,[row],{source['id']:approval},'tennis')
 assert not M['approved_bind'](source,[{**row,'discipline':'singles'}],{source['id']:approval},'tennis')
print('PASS tennis MD/WD/XD explicit category and four-member identity guards')

# Dec 8 retained review: reusable scoped aliases, not date- or ID-specific repairs.
for h,a,league,home,away,competition,country,gender,kickoff in (
 ('Taraz','VC Oqzhetpes','Kazakhstan National League','Taraz','Okzhetpes','Kazakhstan. National League','Kazakhstan','men','2026-12-08T13:00:00Z'),
 ('Zhetysu Zhastar','Quanysh','Kazakhstan National League','Zhetysu-Zhastar','Kuanysh','Kazakhstan. National League','Kazakhstan','men','2026-12-08T13:00:00Z'),
 ('Tiikerit','Hurrikaani','Finland Mestaruusliiga','Tiikerit','Hurrikaani Loimaa','Finland. Mestaruusliiga','Finland','men','2026-12-08T16:30:00Z'),
 ('Nurmon Jymy (W)','LP Kangasala (W)','Finland Mestaruusliiga Women','Nurmon Jymy (Women)','Kangasala (Women)','Finland. Mestaruusliiga. Women','Finland','women','2026-12-08T16:30:00Z'),
):
 for offset in (0,7):
  start=(M['instant'](kickoff)+dt.timedelta(days=offset)).isoformat()
  src=dict(id='alias-source-'+str(offset),home=h,away=a,league=league,kickoff_utc=start,country=country,gender=gender)
  target=dict(id='alias-target-'+str(offset),a=home,b=away,competition=competition,start=start,country=country,gender=gender)
  def bound(m,rows):return M['resolve_board']([m],rows,'volleyball',{})[1].get(m['id'])
  assert bound(src,[target])['id']==target['id']
  assert bound(dict(src,home=a,away=h),[target])['_movioddsReversed']
  for patch in (dict(country='France'),dict(gender='women' if gender=='men' else 'men'),dict(competition=competition+' Cup'),dict(b=away+' II'),dict(sourceConflicts=['disputed']),dict(start=(M['instant'](start)+dt.timedelta(minutes=5)).isoformat())):
   assert bound(src,[dict(target,**patch)]) is None,patch
  assert bound(src,[target,dict(target,id='duplicate')]) is None
  assert M['team_key'](a,'volleyball','unrelated')!=M['team_key'](away,'volleyball','unrelated')
print('PASS reusable volleyball scoped aliases across new event IDs and dates, with conflict and ambiguity guards')
