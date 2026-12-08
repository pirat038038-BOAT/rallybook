import pathlib,runpy
Q=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-data-quality.py')))
base=dict(id='a',date='2026-11-29',status='completed',winner=1,score=['2','0'],periodScores=[[21,22],[15,20]],prices=[1.8,2.1],priceInfo={'source':'https://example.invalid','checkedAt':'2026-11-29T00:00:00Z'},bwfRanks=[{'rank':12},{'rank':30}],competition='Open',country='THA',provider='test')
rows=[base,dict(base,id='b',date='2026-12-01',status='scheduled',prices=[None,None]),dict(base,id='c',date='2026-12-01',status='cancelled'),dict(base,id='d',status='completed',periodScores=[[21,21],[20,19]],sourceConflicts=True),dict(base,id='e',date='2026-11-01')]
doc=Q['build'](rows,{'alias','a','b','c','d'},{'alias':'a','a':'a','b':'b','c':'c','d':'d'},'2026-11-30','now')
assert doc['daily']['records']==4 and doc['archive']['records']==5
assert doc['daily']['eligibleOdds']==2 and doc['daily']['priced']==1
assert doc['daily']['confirmed']==1 and doc['daily']['validGames']==1 and doc['daily']['rankedBoth']==1
assert doc['events'][0]['dates']==[{'date':'2026-12-01','counts':{'scheduled':1,'cancelled':1}}]
assert not Q['valid_games'](dict(base,periodScores=[[21,21],[20,19]]))
assert not Q['valid_games'](dict(base,statusDetail='Retired'))
assert not Q['priced'](dict(base,prices=[float('inf'),2]))
assert not Q['priced'](dict(base,priceInfo=None))
assert Q['build']([],set(),{},'2026-11-30','now')['daily']['eligibleOdds']==0
print('PASS: observed coverage denominators, game validation, deduplication and calendar')

now='2026-11-30T12:00:00+07:00'
q={'identityVerified':True,'market':'match_winner','source':'https://example.invalid','checkedAt':'2026-11-30T11:00:00+07:00','sides':[{'price':1.8,'bookmaker':'Book A'},{'price':2.1,'bookmaker':'book a'}]}
active=dict(base,status='scheduled',date='2026-11-30',priceInfo=q)
assert Q['fresh_state'](active,Q['timestamp'](now))=='fresh'
assert Q['fresh_state'](dict(active,priceInfo=dict(q,checkedAt='2026-11-30T10:59:59+07:00')),Q['timestamp'](now))=='stale'
assert Q['fresh_state'](dict(active,priceInfo=dict(q,checkedAt='2026-11-30T12:00:01+07:00')),Q['timestamp'](now))=='unverified'
assert Q['fresh_state'](dict(active,priceInfo=dict(q,phase='opening')),Q['timestamp'](now))=='unverified'
assert Q['fresh_state'](dict(active,priceInfo=dict(q,sides=[q['sides'][0],{'price':2.1,'bookmaker':'Other'}])),Q['timestamp'](now))=='unverified'
f=Q['freshness']([active,dict(active,id='b',prices=[None,None]),dict(active,id='c',priceInfo=dict(q,checkedAt='2026-11-30T10:00:00+07:00')),dict(active,id='d',priceInfo=dict(q,sameBookmaker=False)),dict(active,id='past',date='2026-11-29')],now,'2026-11-30')
assert f['eligible']==4 and all(f[k]==1 for k in ('fresh','missing','stale','unverified'))
assert len(f['gaps'])==3 and f['providers'][0]['eligible']==4
print('PASS: fresh price cutoff, quote identity, gap accounting and provider breakdown')

# Selected stale quote must not hide a fresh, independently complete bound offer.
stamp='2026-11-30T13:00:00+07:00'
match=dict(active,start=stamp,priceInfo=dict(q,checkedAt='2026-11-30T09:00:00+07:00'))
alias=dict(active,id='alias',start=stamp,priceQuotes=[q],priceInfo=None)
assert Q['fresh_state'](match,Q['timestamp'](now),[q])=='fresh'
assert Q['fresh_state'](dict(match,prices=[None,None],priceInfo=None),Q['timestamp'](now),[q])=='fresh'
doc=Q['build']([match,dict(match,id='future',date='2026-12-01')],{'alias','future'},{'alias':match['id'],'future':'future'},'2026-11-30',now,[alias])
assert doc['freshnessToday']['eligible']==1 and doc['freshnessToday']['fresh']==1
assert doc['freshness']['eligible']==2 and doc['freshness']['fresh']==1
for bad in [dict(alias,start='2026-11-30T14:00:00+07:00'),dict(alias,sourceConflicts=True),dict(alias,date='2026-12-01'),dict(alias,id='unbound')]:
 assert not Q['daily_quote_index']([bad],{'alias':match['id']},{match['id']:match})
assert Q['fresh_state'](dict(match,prices=[None,None],priceInfo=None),Q['timestamp'](now),[dict(q,sides=q['sides'][:1]),dict(q,sides=q['sides'][1:])])=='missing'
print('PASS: bound multiple quotes, today scope, mismatched aliases and no mixed quote assembly')

assert Q['fresh_state'](dict(active,priceInfo=None),Q['timestamp'](now))=='unverified'
assert Q['fresh_state'](dict(active,prices=[2.1,1.8]),Q['timestamp'](now))=='unverified'
noid={k:v for k,v in q.items() if k!='identityVerified'}
assert Q['fresh_state'](dict(active,priceInfo=noid),Q['timestamp'](now))=='unverified'
assert Q['fresh_state'](dict(active,prices=[None,None]),Q['timestamp'](now),[noid])=='unverified'
wrong=dict(alias,prices=[2.1,1.8],priceQuotes=[],priceInfo=q)
assert not Q['daily_quote_index']([wrong],{'alias':match['id']},{match['id']:match})
assert Q['fresh_state'](match,Q['timestamp'](now),[noid])=='stale'
print('PASS: explicit identity, selected pair equality and raw alias checks')

# A prematch quote cannot be counted as current live evidence or vice versa.
assert Q['selected_quote_state'](dict(active,status='live'),Q['timestamp'](now))=='unverified'
assert Q['selected_quote_state'](dict(active,priceInfo=dict(q,phase='live')),Q['timestamp'](now))=='unverified'
assert Q['selected_quote_state'](dict(active,status='live',priceInfo=dict(q,phase='live')),Q['timestamp'](now))=='fresh'
assert Q['selected_quote_state'](dict(active,priceInfo=dict(q,rowBinding={'id':'wrong'})),Q['timestamp'](now))=='unverified'
assert Q['fresh_state'](dict(active,status='live',prices=[None,None]),Q['timestamp'](now),[q])=='unverified'
print('PASS: phase-specific freshness and changed fixture binding')

# Awarded matches are not played-game evidence; placeholders and invalid statuses remain gaps.
assert not Q['valid_games'](dict(base,statusDetail='Awarded'))
assert Q['stats']([dict(base,bwfRanks=[{'rank':True},{'rank':2}])])['rankedBoth']==0
bad=dict(base,status='unknown',time=' TBD ',country='ไม่มีข้อมูล',round='-',gender='null',discipline='singles')
gaps={x['column']:x for x in Q['column_gaps']([bad,dict(base,statusDetail='Awarded')],now)}
assert gaps['status']['missing']==1 and gaps['country']['missing']==1 and gaps['round']['missing']==2
assert gaps['gameScores']['eligible']==0 and gaps['category']['missing']==2
print('PASS: awarded and placeholder gap accounting')

assert not Q['valid_games'](dict(base,score=2))
assert not Q['valid_games'](dict(base,score='20'))
for score in ([21,15],[2,3],['2','unknown']):
 gaps={x['column']:x for x in Q['column_gaps']([dict(base,score=score)],now)}
 assert gaps['score']['missing']==1
print('PASS: malformed match-level game counts do not satisfy score coverage')

# Regular-game denominators match column gaps; awarded/default are not missing games.
regular=[base,dict(base,id='ret',statusDetail='Retired'),dict(base,id='award',statusDetail='Awarded'),dict(base,id='default',statusDetail='Default'),dict(base,id='missing',periodScores=None),dict(base,id='bool',winner=True)]
s=Q['stats'](regular)
assert s['eligibleGames']==3 and s['validGames']==1 and s['confirmed']==5
assert not Q['valid_games'](regular[-1])
g=next(x for x in Q['column_gaps'](regular,now) if x['column']=='gameScores')
assert g['eligible']==3 and g['missing']==2
assert next(x for x in Q['column_gaps']([dict(base,round='TBA')],now) if x['column']=='round')['missing']==1
print('PASS: consistent regular-game denominators and placeholder coverage')

# The prize amount is not a currency-qualified value. Count calendar
# fields separately, and exclude stale, wrong-day or disputed evidence.
calendar_proof={'id':'badmintonapi-tr_synthetic','name':'2026 Open','from':'2026-11-29','to':'2026-12-02','hostCountryCode':'THA','city':'Example','venue':'Example Hall','prizeMoney':{'amount':120000,'currency':None},'provider':'Badminton API','source':'https://badmintonapi.com/documentation/calendar','checkedAt':'2026-11-30T10:00:00+07:00','associationBasis':'exact_event_title_season_and_confirmed_date_range'}
with_calendar=dict(active,tournamentCalendar=calendar_proof)
keys=('tournamentCalendarId','hostCountryCode','hostCity','venue','prizeMoneyAmount')
gaps={x['column']:x for x in Q['column_gaps']([with_calendar],now)}
assert all(gaps[k]['eligible']==1 and gaps[k]['missing']==0 for k in keys)
assert gaps['prizeMoneyWithCurrency']['missing']==1
for bad in (dict(with_calendar,sourceConflicts=True),dict(with_calendar,date='2026-12-03'),dict(with_calendar,tournamentCalendar=dict(calendar_proof,checkedAt='2026-11-28T10:00:00+07:00')),dict(with_calendar,tournamentCalendar=dict(calendar_proof,source='https://example.invalid')),dict(with_calendar,tournamentCalendar=dict(calendar_proof,associationBasis='guess'))):
 gaps={x['column']:x for x in Q['column_gaps']([bad],now)}
 assert all(gaps[k]['missing']==1 for k in keys)
for invalid in (True,-1,'120000'):
 bad=dict(with_calendar,tournamentCalendar=dict(calendar_proof,prizeMoney={'amount':invalid,'currency':None}))
 assert next(x for x in Q['column_gaps']([bad],now) if x['column']=='prizeMoneyAmount')['missing']==1
print('PASS: verified calendar detail quality, stale evidence, date scope and unknown prize currency')

# A retained calendar proof must still bind the current competition,
# season, source tournament and country; no proof follows a renamed row.
for bad in (dict(with_calendar,competition='Other Open'),
            dict(with_calendar,competition='Open 2024, MD'),
            dict(with_calendar,competition='2025 Open 2026'),
            dict(with_calendar,country='Malaysia'),
            dict(with_calendar,provider='Badminton API',sourceTournamentId='tr_other'),
            dict(with_calendar,alsoReportedBy=[{'mappingConflict':True}]),
            dict(with_calendar,alsoReportedBy='invalid')):
 assert not Q['calendar_proof'](bad,Q['timestamp'](now))
for label in ('2026 Open, MD','Open 2026, WD','Open. Women. Doubles'):
 assert Q['calendar_proof'](dict(with_calendar,competition=label),Q['timestamp'](now))
assert Q['calendar_proof'](dict(with_calendar,provider='Badminton API',sourceTournamentId='tr_synthetic'),Q['timestamp'](now))
assert Q['calendar_proof'](dict(with_calendar,country='Thailand',tournamentCalendar=dict(calendar_proof,hostCountry='Thailand')),Q['timestamp'](now))
assert not Q['calendar_proof'](dict(with_calendar,tournamentCalendar=dict(calendar_proof,name='2024 Open')),Q['timestamp'](now))
assert Q['calendar_proof'](dict(with_calendar,competition='2026 Open, MD',date='2027-01-01',tournamentCalendar=dict(calendar_proof,**{'from':'2026-12-30','to':'2027-01-02','checkedAt':'2026-12-31T10:00:00+07:00'})),Q['timestamp']('2026-12-31T12:00:00+07:00'))
print('PASS: retained calendar coverage requires exact edition, title, provider ID and country')

# Exact observed archive denominator, category/provider totals and gap reasons.
gbase=dict(base,gender='men',discipline='singles')
games=[gbase,dict(gbase,id='missing',periodScores=None),dict(gbase,id='partial',periodScores=[[21,22],[15]]),dict(gbase,id='conflict',periodScoreConflict=True),dict(gbase,id='winner',winner=None),dict(gbase,id='shape',periodScores='bad'),dict(gbase,id='bad',periodScores=[[21,21],[20,19]]),dict(gbase,id='retired',statusDetail='Retired'),dict(gbase,id='unconfirmed',sourceConflicts=True),dict(gbase,id='mixed',gender='mixed',discipline='doubles',provider='other'),dict(gbase,id='unknown',gender='unknown')]
g=Q['game_quality'](games,'2026-12-08')
assert g['eligible']==9 and g['valid']==3 and g['missing']==6
assert g['gapCount']==6 and len(g['gaps'])==6
assert all(g['reasons'][k]==1 for k in ('missing_games','incomplete_games','conflicting_games','unknown_winner','invalid_shape','invalid_games_or_result'))
assert sum(c['eligible'] for c in g['categories'])==g['eligible']==sum(c['eligible'] for c in g['providers'])
assert g['categories'][0]['eligible']==7 and g['categories'][-1]['eligible']==1
assert Q['stats'](games)['eligibleGames']==g['eligible'] and Q['stats'](games)['validGames']==g['valid']
many=Q['game_quality']([dict(gbase,id=str(i),periodScores=None) for i in range(205)],'2026-12-08')
assert many['gapCount']==205 and len(many['gaps'])==200 and many['missing']==205
assert Q['build']([],set(),{},'2026-12-08',now)['gameQuality']['eligible']==0
print('PASS: observed game-score gap diagnosis, categories, providers, excluded matches and bounded details')

# Match-date cohorts use actual totals, not average daily percentages.
cohort=[dict(base,id='one',date='2026-12-07'),
        *[dict(base,id='bad'+str(i),date='2026-12-08',periodScores=None,prices=[None,None],bwfRanks=None) for i in range(3)],
        dict(base,id='old',date='2026-11-30'),dict(base,id='future',date='2026-12-09'),
        dict(base,id='invalid',date='2026-02-30')]
p=Q['period_coverage'](cohort,'2026-12-08')
assert [r['start'] for r in p['daily']]==['2026-12-08','2026-12-07','2026-11-30']
w=p['weekly'][0]
assert w['start']=='2026-12-07' and w['end']=='2026-12-13' and w['partial']
assert w['observedDays']==2 and w['eligibleGames']==4 and w['validGames']==1
assert w['eligibleOdds']==4 and w['priced']==1 and w['rankedBoth']==1
assert p['monthly'][0]['records']==4 and p['monthly'][1]['records']==1
assert p['yearly'][0]['records']==5
assert not p['weekly'][1]['partial']
boundary=Q['period_coverage']([dict(base,date='2026-12-31'),dict(base,date='2027-01-01')],'2027-01-02')
assert len(boundary['weekly'])==1 and boundary['weekly'][0]['start']=='2026-12-28'
assert len(boundary['yearly'])==2
assert all(not rows for rows in Q['period_coverage']([],'2026-12-08').values())
print('PASS: archive period coverage, weighted denominators, invalid/future dates and calendar boundaries')

# Drilldowns are disjoint within each dimension and scope; don't sum
# providers across dimensions or count source aliases as extra fixtures.
grouped=[dict(base,date='2026-12-08',gender='men',discipline='singles',provider='P1',competition='Open',country='THA'),
 dict(base,id='g2',date='2026-12-07',gender='women',discipline='doubles',provider='P2',competition='Open',country='JPN',periodScores=None),
 dict(base,id='g3',date='2026-11-30',provider='unknown',competition='-',country=None),
 dict(base,id='g4',date='2026-12-09',status='scheduled',provider='P1',gender='mixed',discipline='doubles'),
 dict(base,id='g5',date='2026-12-10',status='cancelled'),
 dict(base,id='bad',date='2026-02-30')]
groups=Q['coverage_groups'](grouped,'2026-12-08')
assert groups['archive']['total']['records']==3
assert groups['today']['total']['records']==1
assert groups['last7']['total']['records']==2
assert groups['last30']['total']['records']==3
assert groups['upcoming']['total']['records']==1
for scope in groups.values():
 for kind in ('provider','category','tournament'):
  for field in ('records','confirmed','eligibleOdds','priced','eligibleGames','validGames','rankedBoth','unconfirmed'):
   assert sum(r[field] for r in scope[kind])==scope['total'][field]
assert {r['country'] for r in groups['archive']['tournament'] if r['label']=='Open'}=={'THA','JPN'}
assert {r['label'] for r in groups['archive']['category']}=={'MS','WD','unknown'}
assert Q['coverage_groups']([],'2026-12-08')['today']['provider']==[]
print('PASS: scoped coverage partitions, tournament-country separation, unknown and invalid dates')

# Preserve actual prior hourly observations, never synthesize absent hours.
old={'schema':1,'generatedAt':'2026-12-08T08:01:00+07:00','archive':Q['stats']([base])}
new={'schema':1,'generatedAt':'2026-12-08T09:01:00+07:00','archive':Q['stats']([base,dict(base,periodScores=None)])}
history=Q['coverage_trend'](new,old)
assert len(history)==2 and history[0]['records']==1 and history[1]['records']==2
old2=dict(new,coverageTrend=history)
new2=dict(new,generatedAt='2026-12-08T09:20:00+07:00',archive=Q['stats']([base,base]))
h=Q['coverage_trend'](new2,old2)
assert len(h)==2 and h[-1]['validGames']==2
# Ignore future, expired, malformed and impossible samples.
bad=[dict(h[0],generatedAt='2026-12-08T10:00:00+07:00'),dict(h[0],generatedAt='2026-11-30T09:00:00+07:00'),dict(h[0],generatedAt='2026-12-07T08:00:00+07:00',validGames=9),dict(h[0],generatedAt='bad')]
assert Q['coverage_trend'](new2,dict(old2,coverageTrend=h+bad))==h
assert len(Q['coverage_trend'](new2,None))==1
assert Q['coverage_trend'](dict(new2,generatedAt='invalid'),old2)==[]
print('PASS: actual hourly coverage history, same-hour deduplication and invalid snapshot rejection')

# Source reports are scope observations, not counted HTTP requests.
def source_index(stamp,rows):
 return {'updatedAt':stamp,'sports':{'badminton':{'sources':rows}}}
source_rows=[{'provider':'Scores24','status':'ok','matches':0},{'provider':'Scores24','status':'partial','matches':2},
 {'provider':'Scores24','status':'failed'},{'provider':'Scores24','status':'deferred'},
 {'provider':'Scores24','status':'ok','retainedObservation':True},{'provider':'SportsAPI','status':'failed','error':'HTTP 402'},
 {'provider':'BWF import','status':'not_configured'},{'provider':'unknown','status':'ok'}]
idx=source_index('2026-12-08T08:01:00+07:00',source_rows)
perf=Q['source_performance'](idx,'2026-12-08T08:02:00+07:00')
assert perf['latest']['Scores24']=={'ok':1,'partial':1,'failed':1,'deferred':1,'not_configured':0,'retained':1}
assert perf['latest']['SportsAPI']['failed']==1 and 'unknown' not in perf['latest']
prev={'schema':1,'sourcePerformance':perf}
same=Q['source_performance'](idx,'2026-12-08T08:30:00+07:00',prev)
assert len(same['history'])==1 and same['totals']==perf['totals']
next_idx=source_index('2026-12-08T09:01:00+07:00',[{'provider':'Scores24','status':'ok'}])
next_perf=Q['source_performance'](next_idx,'2026-12-08T09:02:00+07:00',prev)
assert len(next_perf['history'])==2 and next_perf['totals']['Scores24']['ok']==2
assert Q['source_performance'](None,'2026-12-08T09:03:00+07:00',prev)['latest']=={}
assert Q['source_performance'](idx,'2026-12-16T09:00:00+07:00',prev)['history']==[]
assert Q['source_performance'](idx,'2026-12-08T07:00:00+07:00',prev)['history']==[]
print('PASS: observed source scope counters, retained/deferred exclusion, duplicate refresh and expiry')

# Exact-market review retains its original timestamp and validated scope.
mr={'checkedAt':'2026-12-08T12:00:00+07:00','exactMarketBatchHealth':{'badminton':{
 'fixtureScope':{'policy':'unique_archive_rows_per_day_not_complete_price_coverage','dates':{
 '2026-12-08':{'byStatus':{'scheduled':{'fixtures':3,'withExactTarget':2,'reasonCounts':{'ambiguous_identity':2,'not_targeted':1}},
 'live':{'fixtures':1,'withExactTarget':1,'reasonCounts':{'no_markets':2}}}},
 '2026-12-07':{'byStatus':{}},'2026-12-16':{'byStatus':{}}}},
 'identityQuarantine':{'basis':'local_identity_conflict_no_request','blockedSlugs':1,'affectedFixtures':2,'details':[{'slug':'test','fixtureCount':2,'fixtures':[{'id':'x','date':'2026-12-08'}]}]}}}}
review=Q['market_review'](mr,'2026-12-08T13:01:00+07:00','2026-12-08')
assert review['stale'] and list(review['days'])==['2026-12-08']
assert list(review['days']['2026-12-08'])==['scheduled']
assert review['quarantine']['affectedFixtures']==2 and review['quarantine']['details'][0]['fixtures'][0]['id']=='x'
assert Q['market_review'](mr,'2026-12-08T12:30:00+07:00','2026-12-08')['stale'] is False
assert Q['market_review'](mr,'2026-12-08T11:59:00+07:00','2026-12-08') is None
assert Q['market_review'](None,'2026-12-08T13:01:00+07:00','2026-12-08') is None
print('PASS: exact market audit freshness, scope partitions and quarantine samples')

# Individual eligible game columns are not penalized for a two-game finish.
three=dict(base,score=['2','1'],periodScores=[[21,18,21],[18,21,15]])
partial=dict(three,periodScores=[[21],[18]])
scheduled=dict(base,status='scheduled',winner=None,score=[None,None],periodScores=[[],[]])
audit={x['column']:x for x in Q['column_gaps']([base,three,partial,scheduled],now)}
assert audit['game1']['eligible']==3 and audit['game1']['missing']==0
assert audit['game2']['eligible']==3 and audit['game2']['missing']==1
assert audit['game3']['eligible']==2 and audit['game3']['missing']==1
assert audit['winner']['eligible']==3 and audit['winner']['missing']==0
assert audit['gameScores']['missing']==1
assert next(x for x in Q['column_gaps']([dict(base,periodScoreConflict=True)],now) if x['column']=='game1')['missing']==1
valid=dict(base,date='2026-11-30',time='10:00',start='2026-11-30T03:00:00Z',source='https://example.invalid',checkedAt='2026-11-30T04:00:00Z')
audit={x['column']:x for x in Q['column_gaps']([valid,dict(valid,time='11:00',checkedAt='2026-12-01T04:00:00Z')],now)}
assert audit['date']['missing']==0 and audit['sourceEvidence']['missing']==0
assert audit['verifiedKickoff']['missing']==1 and audit['observedAt']['missing']==1
print('PASS: per-game eligibility, missing winner, verified kickoff and observation time columns')

# Native BWF daily projections can exist independently of canonical history.
d='2026-12-08'
fixture=dict(id='native',date=d,provider='BWF import',aId='101',bId='202',start=d+'T10:00:00+07:00',gender='men',discipline='singles')
binding={k:fixture[k] for k in ('provider','aId','bId','start','gender','discipline')}
rank=dict(rank=12,points=5000,publishedDate='2026-12-01',source='https://bwf.sport/rankings')
project={d:{'native':dict(binding=binding,ranks=[rank,None])}}
f=Q['daily_rank_coverage']
assert f([fixture,fixture],project,d)['today']==dict(eligible=1,rankA=1,rankB=0,pointsA=1,pointsB=0,both=0,conflictingIds=0)
assert f([fixture,dict(fixture,aId='999')],project,d)['today']['conflictingIds']==1
assert f([fixture,dict(fixture,aId='999')],project,d)['today']['eligible']==0
for row in (dict(fixture,sourceConflicts=True),dict(fixture,start=d+'T11:00:00+07:00')):
 assert f([row],project,d)['today']['rankA']==0
for bad in (dict(rank,points=True),dict(rank,publishedDate=d),dict(rank,publishedDate='2026-11-01'),dict(rank,source='http://example.invalid')):
 assert f([fixture],{d:{'native':dict(binding=binding,ranks=[bad,None])}},d)['today']['rankA']==0
assert f([dict(fixture,supplemental=True)],project,d)['today']['eligible']==0
assert f([],project,d)['today']['eligible']==0
print('PASS: exact daily rank and points denominator, duplicate quarantine, publication cutoff and missing projections')

# Daily board audit must use exact projected ranks rather than historical
# alias rankings or stale values carried on the raw row.
raw=dict(base,id='daily-1',date='2026-12-08',provider='Scores24',source='https://scores24.live/test',aId='a',bId='b',start='2026-12-08T10:00:00+07:00',gender='men',discipline='singles',bwfRanks=[None,None])
binding={k:raw[k] for k in ('provider','aId','bId','start','gender','discipline')}
rank={'rank':12,'points':5000,'publishedDate':'2026-12-01','source':'https://bwf.sport/rankings'}
projection={'2026-12-08':{'daily-1':{'binding':binding,'ranks':[rank,None]}}}
second=dict(raw,id='daily-2',gender='mixed',discipline='singles',bwfRanks=[rank,rank])
audit=Q['daily_board_columns']([raw,second],projection,'2026-12-08','2026-12-08T20:00:00+07:00')
cols={r['column']:r for r in audit['today']}
assert cols['rankA']['eligible']==2 and cols['rankA']['missing']==1
assert cols['rankPointsA']['missing']==1 and cols['rankB']['missing']==2
assert cols['category']['missing']==1 and cols['date']['missing']==0 and cols['sourceEvidence']['missing']==0
assert len(cols)==len(audit['today']) and all(k in cols for k in ('game1','game2','game3','verifiedKickoff','observedAt'))
assert audit['days'][0]['rows']==2 and audit['worldwideCoveragePct'] is None
assert raw['bwfRanks']==[None,None]
for changed in (dict(rank,publishedDate='2026-12-08'),dict(rank,publishedDate='2026-11-23'),dict(rank,points=None)):
 bad={'2026-12-08':{'daily-1':{'binding':binding,'ranks':[changed,None]}}}
 assert next(c for c in Q['daily_board_columns']([raw],bad,'2026-12-08','2026-12-08T20:00:00+07:00')['today'] if c['column']=='rankA')['missing']==1
assert next(c for c in Q['daily_board_columns']([dict(raw,aId='changed')],projection,'2026-12-08','2026-12-08T20:00:00+07:00')['today'] if c['column']=='rankA')['missing']==1
print('PASS: daily board column audit uses exact rank projection and adds date, winner and source')
