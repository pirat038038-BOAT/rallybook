"""Offline badminton archive projection and bridge integration regression."""
import datetime as dt,pathlib,runpy
root=pathlib.Path(__file__).resolve().parents[1]
# MoviOdds canonical daily projection: independently bound, market-confirmed pairs only.
M=runpy.run_path(str(root/'scripts/sync-badminton-daily-odds.py'))
now=dt.datetime.fromisoformat('2026-11-30T15:00:00+00:00')
row={'date':'2026-11-30','id':'scores24-badminton-42','a':'Test A','b':'Test B','aId':'a','bId':'b','start':'2026-11-30T16:00:00Z','status':'scheduled','prices':[None,None]}
q={'matchId':row['id'],'dailyBinding':M['binding'](row),'a':row['a'],'b':row['b'],'provider':'MoviOdds','market':'moneyline','period':'match','unit':'winner','line':'','phase':'source_display','source':'https://moviodds.com/odds?sport=badminton','bookmaker':'bet365','sourceMatchId':'source-42','sourceMarketGroupId':'83','observationBasis':'market_polled_at','checkedAt':'2026-11-30T14:50:00Z','downloadedAt':'2026-11-30T14:51:00Z','quotedAt':'2026-11-30T14:40:00Z'}
a=dict(q,selection='A',price=1.8,sourceSelectionId='a');b=dict(q,selection='B',price=2.1,sourceSelectionId='b')
assert M['pairs']([row],[a,b],now)[row['id']]['identityVerified'] is True
for change in ({'dailyBinding':dict(q['dailyBinding'],aId='wrong')},{'observationBasis':'last_price_change'},{'downloadedAt':'2026-11-30T14:52:00Z'},{'sourceMatchId':'wrong'},{'sourceMarketGroupId':'other'},{'sourceSelectionId':'a'},{'phase':'live'},{'bookmaker':'Other'}):
 assert M['pairs']([row],[a,dict(b,**change)],now)=={}
assert M['pairs']([row],[a,b,dict(a,price=1.9)],now)=={}
daily={'sport':'badminton','date':'2026-11-30','matches':[row]};archive={'sport':'badminton','date':daily['date'],'records':[a,b]}
assert M['apply'](daily,archive,now)['changes']>0 and row['prices']==[1.8,2.1]
assert M['apply'](daily,archive,now)['changes']==0
assert M['pairs']([dict(row,status='completed')],[a,b],now)=={}
print('PASS: daily badminton archive price projection, identity, timing and no mixed observations')

# Refuse duplicate canonical IDs and conflicting simultaneous market groups.
assert M['pairs']([row,row],[a,b],now)=={}
assert M['pairs']([row],[a,b,dict(a,sourceMarketGroupId='84',price=1.9),dict(b,sourceMarketGroupId='84')],now)=={}
assert M['pairs']([row],[dict(a,sourceSelectionId='None'),b],now)=={}
assert M['pairs']([dict(row,supplemental=True)],[a,b],now)=={}
print('PASS: duplicate fixture IDs, conflicting groups and invalid source IDs are rejected')

# Newer unknown-book or mismatched binding cannot block a verified projection.
fresh_row=dict(row,prices=[2.0,2.0],priceInfo=dict(row['priceInfo'],checkedAt='2026-11-30T14:55:00Z',sides=[{'bookmaker':'unknown','price':2.0},{'bookmaker':'unknown','price':2.0}]),priceQuotes=[])
assert M['apply'](dict(daily,matches=[fresh_row]),archive,now)['changes']>0 and fresh_row['prices']==[1.8,2.1]
assert M['pairs']([row],[a,dict(b,checkedAt='2026-11-30T13:00:00Z')],now)=={}
print('PASS: unknown bookmaker retention guard and stale observations')

# Newer verified prices from another provider remain selected; an older
# archive pair is retained only as separate evidence, not a mixed A/B quote.
other=dict(row,prices=[1.95,1.95],priceInfo=dict(row['priceInfo'],provider='Scores24',source='https://scores24.live/',checkedAt='2026-11-30T14:55:00Z',sides=[{'bookmaker':'bet365','price':1.95},{'bookmaker':'bet365','price':1.95}]),priceQuotes=[])
assert M['apply'](dict(daily,matches=[other]),archive,now)['newerRetained']==1
assert other['prices']==[1.95,1.95] and other['priceInfo']['provider']=='Scores24'
assert len(other['priceQuotes'])==1 and other['priceQuotes'][0]['provider']=='MoviOdds'
print('PASS: independently observed newer winner pair remains selected')

B=runpy.run_path(str(root/'scripts/bridge-daily-odds.py'))
blank=dict(row,prices=[None,None],priceInfo=None,priceQuotes=[])
stats=B['bridge'](dict(daily,matches=[blank]),archive,'badminton',daily['date'],now)
assert stats['updated']==1 and stats['candidateMatches']==1
assert stats['completeRecentAfter']==1 and stats['eligibleWithoutRecentPrice']==0
assert stats['updatedByProvider']=={'MoviOdds':1}
assert blank['prices']==[1.8,2.1]
assert B['bridge'](dict(daily,matches=[blank]),archive,'badminton',daily['date'],now)['updated']==0
wrong_day=dict(row,date='2026-12-01',prices=[None,None],priceInfo=None,priceQuotes=[])
assert M['apply'](dict(daily,matches=[wrong_day]),archive,now)['updatedMatches']==0
legacy=[{k:v for k,v in x.items() if k!='dailyBinding'} for x in (a,b)]
blank=dict(row,prices=[None,None],priceInfo=None,priceQuotes=[])
assert B['bridge'](dict(daily,matches=[blank]),dict(archive,records=legacy),'badminton',daily['date'],now)['updated']==0
print('PASS: integrated shared bridge, exact fixture date and no legacy bypass')

# Diagnostic counters do not loosen the verified-pair gate.
d={}
assert M['pairs']([row],[a,dict(b,observationBasis='last_price_change'),dict(b,dailyBinding={}),dict(b,checkedAt='2026-11-30T12:00:00Z')],now,d)=={}
assert d['archiveRecords']==4 and d['eligibleFixtures']==1 and d['rejectedRecords']=={'unverified_observation_basis':1,'identity_binding':1,'invalid_or_stale_time':1}
assert d['rejectedGroups']=={'incomplete_pair':1} and d['candidateGroups']==0
assert M['pairs']([row],[a,b],now,d) and d['candidateGroups']==1 and d['rejectedRecords']=={}
assert M['pairs']([row],[a,b,dict(a,sourceMarketGroupId='84',price=1.9),dict(b,sourceMarketGroupId='84')],now,d)=={} and d['ambiguousFixtures']==1
stats=B['bridge'](dict(daily,matches=[blank]),dict(archive,records=legacy),'badminton',daily['date'],now)
assert stats['priceDiagnostics']['rejectedRecords']=={'identity_binding':2} and stats['candidateMatches']==0
print('PASS: price-gap diagnostic reasons and unchanged strict projection')


# Canonical stored quote recovery works even when the external archive
# is absent. No new observation time, no unbound or conflicting pair.
from copy import deepcopy
saved=deepcopy(row['priceInfo'])
saved.update(provider='Scores24',source='https://scores24.live/',stage='prematch',phase='prematch')
def empty_with(*quotes):
 return dict(row,prices=[None,None],priceInfo=None,priceQuotes=list(quotes))
restored=empty_with(saved)
stats=B['bridge'](dict(daily,matches=[restored]),None,'badminton',daily['date'],now)
assert stats['archiveAvailable'] is False and stats['storedPairRecovered']==1
assert stats['updatedByProvider']=={'Scores24':1} and stats['candidateMatches']==1
assert restored['prices']==[1.8,2.1] and restored['priceInfo']['checkedAt']==saved['checkedAt']
assert B['bridge'](dict(daily,matches=[restored]),None,'badminton',daily['date'],now)['updated']==0
for bad in (dict(saved,rowBinding={}),dict(saved,checkedAt='2026-11-30T13:00:00Z'),dict(saved,stage='live',phase='live'),dict(saved,sameBookmaker=False)):
 assert M['stored_pair'](empty_with(bad),now) is None
unbound={k:v for k,v in saved.items() if k!='rowBinding'}
assert M['stored_pair'](empty_with(unbound),now) is None
conflict=dict(saved,sides=[dict(saved['sides'][0],price=1.9),saved['sides'][1]])
assert M['stored_pair'](empty_with(saved,conflict),now) is None
assert M['stored_pair'](dict(empty_with(saved),sourceConflicts=[{}]),now) is None
print('PASS: fresh canonical quote recovery without archive, accurate provider attribution, no restamping or unbound pair')

# A former start is supported only by a separate, exact, earlier native board.
schedule=runpy.run_path(str(root/'scripts/badminton-archive-schedule.py'))
def schedule_case(patch=None, current=None):
 day='2026-12-10'
 before=dict(id='scores24-badminton-42',provider='Scores24',date=day,aId='1',bId='2',a='A',b='B',
             competition='Cup',source='https://scores24.live/en/badminton/m-10-12-2026-a-b',round='Final',
             status='scheduled',checkedAt=day+'T01:00:00Z',start=day+'T04:00:00Z')
 after=dict(before,status='completed',statusDetail='ended',checkedAt=day+'T08:00:00Z',start=day+'T05:00:00Z')
 after.update(current or {})
 binding={k:before[k] for k in ('id','aId','bId','start')}
 before.update(patch or {})
 board=dict(sport='badminton',date=day,matches=[after])
 record=dict(market='moneyline',matchId=before['id'],provider='MoviOdds',dailyBinding=binding)
 args=(board,dict(board,matches=[before]),dict(board,records=[record]),'f'*40,dt.date(2026,12,11))
 count=schedule['retain'](*args)
 assert not schedule['retain'](*args)
 assert 'priceInfo' not in after and 'prices' not in after
 return count
assert schedule_case()==1
for change in (dict(status='live'),dict(competition='Other'),dict(round='SF'),dict(bId='3'),dict(a='Other'),
               dict(sourceConflicts=True),dict(checkedAt='2026-12-10T05:00:00Z')):
 assert schedule_case(change)==0
assert schedule_case(current=dict(start='2026-12-10T05:00:01Z'))==0
print('PASS: historical schedule binds the earlier native fixture once without creating any price')
