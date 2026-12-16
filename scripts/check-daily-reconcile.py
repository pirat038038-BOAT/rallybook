import runpy,pathlib,datetime as dt
S=runpy.run_path(str(pathlib.Path(__file__).with_name('explorer-data.py')))
status=S['observed_status'];complete=S['complete_score']
assert status(['2','0'],[[6,4],[6,3]],3)==('completed',1)
assert status(['0','2'],[[4,6],[3,6]],3)==('completed',2)
assert status(['1','0'],[[6,3],[6,7],[1,4]],3)==('unconfirmed',None)
assert status(['2','0'],[[6,4],[4,3]],3)==('unconfirmed',None)
assert status(['',''],[],3,'CANCELLED',1)==('cancelled',None)
assert status(['1','0'],[[6,3],[6,7],[1,4]],3,'RETIRED',1)==('retired',1)
assert status(['',''],[],3,'WALKOVER',2)==('walkover',2)
assert status(['',''],[],3,'LIVE')==('live',None)
assert status(['',''],[],3,'SCHEDULED')==('scheduled',None)
assert complete([[6,3],[6,4],[6,4]],5)==1
assert complete([[6,3],[6,4],[1,0]],3) is None
body='''<h2>02. 11. 2026</h2><table class="result"><tbody><tr class="head"><td><a href="/paris/2026/atp-men/">Paris</a></td></tr><tr id="r1"><td class="time">19:20</td><td class="t-name"><a href="/player/alpha/">Alpha A.</a></td><td class="result">0</td><td class="score">4</td><td class="score">3</td><td class="course">3.20</td><td class="coursew">1.40</td><td><a href="/match-detail/?id=123">info</a></td></tr><tr id="r1b"><td class="t-name"><a href="/player/beta/">Beta B.</a></td><td class="result">2</td><td class="score">6</td><td class="score">6</td></tr></tbody></table>'''
r=S['parse_page'](body,'2026-11-02')[0]
assert [p['name'] for p in r['players']]==['Alpha A.','Beta B.'] and r['prices']==[3.2,1.4] and r['winner']==2 and r['score']=='4-6 3-6'
assert r['date']=='2026-11-03' and r['time']=='01:20'
print('All six statuses, incomplete-score rejection, ordered A/B names/prices/winner and Bangkok rollover verified')
utr=S['parse_page'](body.replace('/paris/2026/atp-men/','/utr-pro-tennis-series-3/2026/atp-men/').replace('>Paris<','>UTR Pro Tennis Series 3<'),'2026-11-02')[0]
assert utr['tournament']['level']=='UTR Series' and utr['id']==r['id']
assert utr['players']==r['players'] and utr['score']==r['score'] and utr['prices']==r['prices']
assert S['explicit_independent_level']({'title':'UTR Pro Match Series','level':'WTA'})=='UTR Series'
assert S['explicit_independent_level']({'title':'PTT Thailand Open','level':'ATP'}) is None
assert S['explicit_independent_level']({'title':'Davis Cup'})=='Team competition'
assert S['explicit_independent_level']({'title':'Wimbledon Juniors'})=='Junior'
print('PASS: UTR classification preserves IDs, participants, scores and odds; independent event types are explicit')

R=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-daily.py')))
from zoneinfo import ZoneInfo
now=dt.datetime(2026,11,9,19,0,tzinfo=ZoneInfo('Asia/Bangkok'))
assert R['overdue']('2026-11-09','12:59',now)
assert not R['overdue']('2026-11-09','13:01',now)
assert R['overdue']('2026-11-02',None,now)
assert not R['clean_name']('29 ปี') and not R['clean_name']('#18')
assert R['clean_name']('Ugo Humbert')
print('Six-hour boundary and missing/age-only name validation passed')

import copy
A=runpy.run_path(str(pathlib.Path(__file__).with_name('audit-daily.py')))
r=['te-3364775',None,'paris/2026/atp-men','player/rinderknech','player/cerundolo','unconfirmed',None,'3-6 7-6(2) 2-0',[2.44,1.55]]
assert A['apply_verified_evidence'](r,'2026-11-03') and r[5:7]==['retired',1] and r[8]==[2.44,1.55]
r2=['te-3364775',None,'paris/2026/atp-men','player/cerundolo','player/rinderknech','unconfirmed',None,'6-3 6-7(2) 0-2',[1.55,2.44]]
assert A['apply_verified_evidence'](r2,'2026-11-03') and r2[6]==2 and r2[8]==[1.55,2.44]
r3=copy.deepcopy(r);r3[3]='player/another';assert A['apply_verified_evidence'](r3,'2026-11-03') is None
c=['te-3364785',None,'paris/2026/atp-men','player/davidovich-fokina','player/kouame-d4969','unconfirmed',None,'',[1.34,3.22]]
assert A['apply_verified_evidence'](c,'2026-11-03') and c[5:7]==['cancelled',None]
print('Verified retirement, replaced pairing cancellation, ordered/reversed A/B and identity mismatch rejection passed')

assert r[13]==[68,None] and r2[13]==[None,68]
print('Match-date rank remains attached to the verified player after A/B reversal')

assert A['published_rank_for_day']({'rank':8,'rankDate':'2026-11-09'},'2026-11-03','2026-11-09') is None
assert A['published_rank_for_day']({'rank':8,'rankDate':'2026-11-09'},'2026-11-10','2026-11-09') is None
assert A['published_rank_for_day']({'rank':8,'rankDate':'2026-11-09'},'2026-11-09','2026-11-09')==8
print('Current ranking cannot overwrite a past or future match-date ranking')

record=S['parse_page'](body,'2026-11-02')[0]
prior=[record['id'],record['time'],R['key'](record['tournament']['url']),*[R['key'](p['url']) for p in record['players']],record['status'],record['winner'],record['score'],record['prices'],record['round'],record['discipline'],record['dateBasis'],record['sourceDate'],[],[],record['tournament']['gender'],record['evidence']]
record.update(status='scheduled',winner=None,score='',setScores=[])
assert R['retain_verified_terminal'](record,prior) and record['status']=='completed' and record['winner']==2
record.update(status='scheduled',winner=None);record['players'].reverse();assert R['retain_verified_terminal'](record,prior) and record['winner']==1 and record['score']=='6-4 6-3'
record.update(status='scheduled');record['id']='te-other';assert not R['retain_verified_terminal'](record,prior)
print('Pending-source regression protection preserves verified final scores and A/B orientation')

assert status(['',''],[],3,'POSTPONED')==('postponed',None)
assert status(['',''],[],3,'rescheduled')==('postponed',None)
assert status(['2','0'],[[6,4],[6,2]],3,'POSTPONED')==('completed',1)
print('Explicit postponement without guessing a winner passed')

# Source-observed unlinked Futures headings must not inherit a Challenger.
# Synthetic rows exercise the actual HTML parser; no actual fixtures are changed.
original=body[body.index('<tr id="r1">'):body.index('</tbody>')]
second=original.replace('id="r1"','id="r2"').replace('id="r1b"','id="r2b"').replace('id=123','id=124')
third=original.replace('id="r1"','id="r3"').replace('id="r1b"','id="r3b"').replace('id=123','id=125')
mixed_body=body.replace('</tbody>', '<tr class="head"><td>Futures 2026</td></tr>'+second+'<tr class="head"><td><a href="/trnava/2026/atp-men/">Trnava challenger</a></td></tr>'+third+'</tbody>')
records=S['parse_page'](mixed_body,'2026-11-02')
assert [x['id'] for x in records]==['te-123','te-124','te-125']
assert records[0]['tournament']['title']=='Paris'
group=records[1]['tournament']
assert group['title']=='Futures 2026' and group['eventIdentity']=='unlinked_source_group'
assert group['gender']=='unconfirmed' and group['country'] is None and group['level']=='unconfirmed'
assert group['url'].endswith('#unlinked-futures-2026') and 'day=2' in group['url']
assert records[2]['tournament']['title']=='Trnava challenger'
assert records[0]['prices']==records[1]['prices']==records[2]['prices']
assert records[0]['score']==records[1]['score']==records[2]['score']
assert records[1]['players']==records[0]['players']
# A generic heading at the start of a table is not lost either.
first=body.replace('<a href="/paris/2026/atp-men/">Paris</a>','Futures 2026')
assert S['parse_page'](first,'2026-11-02')[0]['tournament']['eventIdentity']=='unlinked_source_group'
print('PASS: unlinked source groups preserve match IDs, prices and scores without inheriting tournament identity.')

# Coverage diagnostics retain every fixture, distinguish absent evidence from
# explicit missing prices, and never substitute retained historical A/B.
def listing_row(start,proof,retained=(1.8,2.1)):
 row=[None]*17;row[1]=start;row[8]=list(retained);row[16]=proof;return row
partition=R['listing_time_coverage']({'matches':[
 listing_row('12:00',{'freshPrices':[1.8,2.1]}),
 listing_row('12:01',{'freshPrices':[None,None]}),
 listing_row(None,{'freshPrices':[None,None]}),
 listing_row('--:--',{}),
 listing_row('25:00',{'freshPrices':[True,2.1]})]})
assert partition['totalMatches']==5
assert partition['groups']['knownStart']=={'matches':2,'listingAB':1,'missingListingAB':1,'unknownEvidence':0,'listingCoveragePct':50.0}
assert partition['groups']['unknownStart']=={'matches':3,'listingAB':0,'missingListingAB':2,'unknownEvidence':1,'listingCoveragePct':0.0}
assert R['listing_time_coverage']({'matches':[]})['groups']['knownStart']['listingCoveragePct'] is None
print('PASS: known/unknown start source listing evidence partitions; denominator and retained A/B safeguards.')

# Monitor genuine changes on re-observed fixtures, excluding missing and
# conflicting IDs. A/B from a retained archive is not listing evidence.
def transition_row(mid,start,prices,proof=True):
 row=[None]*17;row[0]=mid;row[1]=start;row[3:5]=['player/alpha','player/beta'];row[8]=[1.8,2.1];row[10]='singles'
 row[16]={'freshPrices':prices} if proof else {}
 return row
def transition_record(mid,start,prices,reverse=False):
 keys=['alpha','beta'][::-1] if reverse else ['alpha','beta']
 return {'id':mid,'date':'2026-11-29','time':start,'discipline':'singles','players':[{'url':S['BASE']+'/player/'+k+'/'} for k in keys],'prices':prices}
old={'a':('2026-11-29',transition_row('a',None,[None,None])),
 'b':('2026-11-29',transition_row('b','12:00',[1.8,2.1])),
 'c':('2026-11-28',transition_row('c','12:00',[1.8,2.1])),
 'd':('2026-11-29',transition_row('d',None,None,False)),
 'e':('2026-11-29',transition_row('e',None,[None,None])),
 'not-seen':('2026-11-29',transition_row('not-seen',None,[None,None]))}
fresh={'a':transition_record('a','13:00',[1.8,2.1],True),
 'b':transition_record('b',None,[None,None]),
 'c':transition_record('c','12:00',[1.8,2.1]),
 'd':transition_record('d',None,[1.8,2.1]),
 'e':{**transition_record('e','13:00',[1.8,2.1]),'discipline':'doubles'},
 'f':transition_record('f','15:00',[1.8,2.1])}
changes=R['listing_transitions'](old,fresh)['dates']['2026-11-29']
assert changes['observed']==6 and changes['comparable']==4 and changes['newMatch']==1 and changes['identityConflict']==1
assert changes['startAnnounced']==['a'] and changes['startWithdrawn']==['b'] and changes['startChanged']==['c']
assert changes['listingABAppeared']==['a'] and changes['listingABDisappeared']==['b'] and changes['listingABPreviouslyUnknown']==['d']
assert R['listing_transitions'](old,{})['dates']=={}
print('PASS: listing start/price transition monitoring; reversed participant order, missing evidence and identity conflict safeguards.')


# Bounded hourly detail requests rotate across unresolved fixtures; no live calls.
retry_now=dt.datetime(2026,12,1,20,0,tzinfo=ZoneInfo('Asia/Bangkok'))
def retry_fixture(i,day='2026-11-30'):
 return {'id':f'te-{i}','date':day,'sourceDate':day,'time':'12:00','discipline':'singles',
         'tournament':{'url':R['BASE']+'/event/'},'players':[{'url':R['BASE']+'/player/a/'},{'url':R['BASE']+'/player/b/'}]}
def retry_prior(r,proof):
 row=[None]*17;row[0]=r['id'];row[2]='event';row[3:5]=['player/a','player/b'];row[10]=r['discipline'];row[12]=r['sourceDate'];row[16]=proof
 return (r['date'],row)
batch=[retry_fixture(i) for i in range(35)]
pick=R['select_detail_jobs']
first,stats=pick(batch,{},retry_now)
assert len(first)==20 and stats['deferredBudget']==15 and stats['cooldown']==0
ledger={r['id']:retry_prior(r,{'detailAttemptAt':retry_now.isoformat()}) for r in first}
second,stats=pick(batch,ledger,retry_now+dt.timedelta(minutes=5))
assert len(second)==15 and not set(r['id'] for r in first)&set(r['id'] for r in second)
assert stats['cooldown']==20 and stats['deferredBudget']==0
ledger.update({r['id']:retry_prior(r,{'detailAttemptAt':(retry_now+dt.timedelta(minutes=5)).isoformat()}) for r in second})
assert pick(batch,ledger,retry_now+dt.timedelta(minutes=59))[0]==[]
assert {r['id'] for r in pick(batch,ledger,retry_now+dt.timedelta(minutes=60))[0]}=={r['id'] for r in first}
assert pick(batch,ledger,retry_now+dt.timedelta(minutes=65))[0]==first
r=first[0];prior=ledger[r['id']][1]
assert R['previous_detail_attempt'](r,prior,retry_now)==retry_now
assert R['previous_detail_attempt']({**r,'players':r['players'][::-1]},prior,retry_now)==retry_now
assert R['previous_detail_attempt']({**r,'sourceDate':'2026-12-01'},prior,retry_now) is None
assert R['previous_detail_attempt']({**r,'discipline':'doubles'},prior,retry_now) is None
assert R['previous_detail_attempt']({**r,'players':[r['players'][0],{'url':R['BASE']+'/player/c/'}]},prior,retry_now) is None
assert R['previous_detail_attempt']({**r,'tournament':{'url':R['BASE']+'/different/'}},prior,retry_now) is None
assert R['previous_detail_attempt'](r,retry_prior(r,{'detailAttemptAt':'2026-12-01T21:00:00+07:00'})[1],retry_now) is None
assert R['previous_detail_attempt'](r,retry_prior(r,{'detailAttemptAt':'invalid','detailCheckedAt':retry_now.isoformat()})[1],retry_now)==retry_now
assert R['previous_detail_attempt'](r,retry_prior(r,{'detailAttemptAt':'2026-12-01T20:00:00'})[1],retry_now) is None
assert pick([retry_fixture(99,'2026-12-01'),r],{},retry_now,1)[0][0]['id']=='te-99'
print('PASS: 35-fixture rotation, failure/attempt cooldown, exact 60-minute boundary, identity and legacy timestamp guards.')


# A repeated source ID with contradictory evidence is quarantined rather than
# being resolved by source page traversal order. Existing archive stays untouched.
import copy
sample=S['parse_page'](body,'2026-11-02')[0]
reconcile=R['reconcile_listing_batches']
repeat=copy.deepcopy(sample);repeat['observedAt']='different fetch timestamp'
fresh,audit=reconcile([[sample],[repeat]])
assert list(fresh)==[sample['id']] and audit=={'conflicts':[],'exactRepeats':1}
for change in ({'sourceDate':'2026-11-03'},{'date':'2026-11-04'},{'time':'12:00'},
               {'players':sample['players'][::-1]},{'prices':[1.2,4.5]},
               {'status':'scheduled','winner':None},{'score':'6-0 6-0'},
               {'tournament':{'url':R['BASE']+'/another-event/'}}):
 conflicting={**sample,**change}
 other={**sample,'id':'te-independent'}
 fresh,audit=reconcile([[sample,other],[conflicting],[repeat]])
 assert set(fresh)=={'te-independent'} and audit['exactRepeats']==0
 assert audit['conflicts'][0]['id']==sample['id'] and audit['conflicts'][0]['observations']==3
 assert reconcile([[conflicting],[sample]])[0]=={}
 assert sample['id'] not in fresh
assert reconcile([[],[]])==({}, {'conflicts':[],'exactRepeats':0})
fresh,audit=reconcile([[sample,repeat]])
assert len(fresh)==1 and audit['exactRepeats']==1
# Raw duplicate rows cannot inflate the date-level source freshness proof.
fresh,audit=reconcile([[sample],[{**sample,'date':'2026-11-04'}]])
index={'asOf':'2026-11-01','lastSuccessAt':'original'}
R['update_freshness'](index,[{'sourceDate':sample['sourceDate'],'matches':len(fresh),'rawMatches':2}], 'new','2026-12-01')
assert index['lastSuccessAt']=='original' and index['asOf']=='2026-11-01'

# V2.10: historical or future pages cannot refresh today's source clock.
clock={'asOf':'2026-12-14','verifiedThrough':'2026-12-14','lastSuccessAt':'old','updatedAt':'old'}
proofs=[{'sourceDate':'2026-12-14','matches':20},{'sourceDate':'2026-12-16','matches':10}]
R['update_freshness'](clock,proofs,'new','2026-12-15')
assert clock['lastSuccessAt']==clock['updatedAt']=='old' and clock['asOf']=='2026-12-14'
assert clock['lastAttemptAt']=='new' and clock['currentSourceState']=='retained_unverified'
state=R['source_failover_status'](proofs,[{'sourceDate':'2026-12-15','error':'timeout'}],
    ['2026-12-14','2026-12-15','2026-12-16','2026-12-17'],{'2026-12-15':30},'2026-12-15')
assert state['todayState']=='retained_unverified'
assert state['dates']['2026-12-15']=={'state':'retained_unverified','verifiedListingMatches':0,'retainedBoardMatches':30,'sourceError':True}
assert state['dates']['2026-12-16']['state']=='verified'
assert state['dates']['2026-12-17']['state']=='unavailable'
R['update_freshness'](clock,[{'sourceDate':'2026-12-15','matches':0}], 'empty','2026-12-15')
assert clock['lastSuccessAt']=='old'
R['update_freshness'](clock,[{'sourceDate':'2026-12-15','matches':1}], 'recovered','2026-12-15')
assert clock['lastSuccessAt']=='recovered' and clock['verifiedThrough']=='2026-12-15' and clock['currentSourceState']=='verified'
print('PASS V2.10: partial outage, retained board, source recovery and false freshness protection.')

print('PASS: conflicting source IDs quarantined, duplicate rows deduplicated, independent rows retained and conflict-only source proof rejected.')


# Previously observed prices and historical rank are attached to exact identity
# and local/source dates. Never construct a complete A/B pair across observations.
day='2026-12-01'
prior=['te-42','12:00','event','a','b','scheduled',None,'',[1.8,2.1],'Q1','singles','Thailand',day,[12,34],[20,40],'men',{'checkedAt':'2026-12-01T10:00:00+07:00'}]
def retention_row():
    r=copy.deepcopy(prior)
    r[3:5]=['b','a'];r[8]=[None,None];r[9]=None;r[13:15]=[[],[]]
    r[16]={'matchLocalDate':day,'freshPrices':[None,None]}
    return r
retain_meta=R['retain_match_metadata']
r=retention_row();retain_meta(r,(day,prior))
assert r[8]==[2.1,1.8] and r[9]=='Q1' and r[13:15]==[[34,12],[40,20]]
assert r[16]['freshPrices']==[None,None] and r[16]['retainedListingPricesFrom']==prior[16]['checkedAt']
r=retention_row();r[8]=[1.9,None];retain_meta(r,(day,prior));assert r[8]==[1.9,None]
r=retention_row();r[8]=[None,2.3];retain_meta(r,(day,prior));assert r[8]==[None,2.3]
r=retention_row();r[8]=[1.9,2.3];retain_meta(r,(day,prior));assert r[8]==[1.9,2.3]
r=retention_row();r[16]['matchLocalDate']='2026-12-02';retain_meta(r,(day,prior));assert r[13:15]==[[],[]] and r[8]==[None,None] and 'retainedListingPricesFrom' not in r[16]
r=retention_row();r[12]='2026-12-02';retain_meta(r,(day,prior));assert r[9] is None and r[13:15]==[[],[]] and r[8]==[None,None] and 'retainedListingPricesFrom' not in r[16]
for invalid in (float('nan'),float('inf'),True,1.0,-2.0,'2.0'):
    saved=copy.deepcopy(prior);saved[8]=[invalid,2.1];r=retention_row();retain_meta(r,(day,saved));assert r[8]==[None,None] and 'retainedListingPricesFrom' not in r[16]
r=retention_row();r[12]='2026-12-02';r[8]=[1.9,2.3];retain_meta(r,(day,prior));assert r[8]==[1.9,2.3]
for field,value in ((0,'te-other'),(2,'other-event'),(3,'other-player'),(10,'doubles')):
    r=retention_row();r[field]=value;retain_meta(r,(day,prior))
    assert r[8]==[None,None] and r[9] is None and r[13:15]==[[],[]]
r=retention_row();retain_meta(r,None);assert r[8]==[None,None]
r=retention_row();saved=copy.deepcopy(prior);saved[16]['retainedListingPricesFrom']='original-check';retain_meta(r,(day,saved))
assert r[16]['retainedListingPricesFrom']=='original-check'
assert prior[8]==[1.8,2.1] and prior[13:15]==[[12,34],[20,40]]
print('PASS tennis exact identity metadata retention, rescheduled historical ranking and non-synthetic A/B pairs.')

# Preserve round recovery proof on later blank listings, including reversed A/B.
saved=copy.deepcopy(prior);saved[9]='QF'
saved[16]['editionRoundEvidence']={'matchId':saved[0],'participants':saved[3:5],
    'sourceDate':day,'localDate':day,'discipline':saved[10],'round':'QF',
    'edition':'https://www.tennisexplorer.com/test/2026/atp-men/'}
for placeholder in (None,'','-'):
    r=retention_row();r[9]=placeholder;retain_meta(r,(day,saved))
    assert r[9]=='QF' and r[16]['editionRoundEvidence']['participants']==r[3:5]
r=retention_row();r[9]='SF';retain_meta(r,(day,saved))
assert r[9]=='SF' and 'editionRoundEvidence' not in r[16]
r=retention_row();r[16]['matchLocalDate']='2026-12-02';retain_meta(r,(day,saved))
assert r[9] is None and 'editionRoundEvidence' not in r[16]
r=retention_row();r[12]='2026-12-02';retain_meta(r,(day,saved))
assert r[9] is None and 'editionRoundEvidence' not in r[16]
for invalid in ('bad-proof',{'matchId':'other'},{}):
    bad=copy.deepcopy(saved);bad[16]['editionRoundEvidence']=invalid
    r=retention_row();r[9]='-';retain_meta(r,(day,bad))
    assert r[9]=='-' and 'editionRoundEvidence' not in r[16]
r=retention_row();r[9]='-';retain_meta(r,(day,prior[:16]))
assert r[9]=='Q1' and 'editionRoundEvidence' not in r[16]
assert saved[16]['editionRoundEvidence']['participants']==saved[3:5]
print('PASS: recovered round placeholder retention, exact date and identity guards, legacy rows.')



# A malformed source clock or odds cell must not abort the whole daily board.
clock=S['listing_start'];price=S['listing_price']
assert clock('2026-12-01','9:05')[:2]==('2026-12-01','15:05')
assert clock('2026-12-01','19:20')[:2]==('2026-12-02','01:20')
assert clock('2027-01-01','00:15')[:2]==('2027-01-01','06:15')
assert clock('2026-07-01','19:20')[:2]==('2026-07-02','00:20')
for day,raw in [('2026-12-01','24:00'),('2026-12-01','12:60'),('2026-12-01','TBD'),
                ('2026-03-29','02:30'),('2026-10-25','02:30'),('2026-12-01','')]:
    assert clock(day,raw)==(day,None,None)
for value in ('nan','inf','-inf','100000','1.0','0','-2','TBD',''):
    assert price(value) is None
assert price('1.80')==1.8
malformed=body.replace('19:20','24:99').replace('3.20','inf')
observed=S['parse_page'](malformed,'2026-11-02')[0]
assert observed['id']=='te-123' and observed['time'] is None and observed['utc'] is None
assert observed['dateBasis']=='source-date-unknown-time' and observed['prices']==[None,1.4]
assert observed['winner']==2 and observed['score']=='4-6 3-6'
assert S['parse_page'](body.replace('02. 11. 2026','31. 11. 2026'),'2026-11-02')==[]
print('PASS: single-digit source clocks, Bangkok midnight/year rollover, DST ambiguity, malformed time and nonfinite prices.')


# Recover only explicitly identified tournament editions from the already
# participant-verified match detail page. No extra source requests.
recover_event=R['recover_unlinked_event']
def unlinked_record(template=copy.deepcopy(records[1]), source_group=copy.deepcopy(group)):
    row=copy.deepcopy(template)
    row['tournament']=copy.deepcopy(source_group)
    row['evidence']={}
    return row
r=unlinked_record()
detail_doc=R['html'].fromstring('<div><h2><a href="/test-open/2026/wta-women/">ITF W15 Test Open <span class="fl-th"></span></a></h2></div>')
assert recover_event(r,detail_doc)
assert r['tournament']['level']=='ITF' and r['tournament']['gender']=='women'
assert r['tournament']['country']=='TH' and r['tournament']['eventIdentity']=='detail_linked_edition'
assert r['evidence']['eventRecoverySource']==r['source']
assert r['evidence']['eventRecoveryPreviousGroup']=='Futures 2026'
for html_source in (
    '<div><a href="/test/2026/atp-men/">ITF M15 Test</a></div>',
    '<h2><a href="/test/2025/atp-men/">ITF M15 Test</a></h2>',
    '<h2><a href="/test/2026/atp-men/">Test</a></h2>',
    '<h2><a href="/test/2026/atp-men/">ITF M15 Test</a><a href="/other/2026/atp-men/">ITF M25 Other</a></h2>',
    '<h2><a href="https://example.com/test/2026/atp-men/">ITF M15 Test</a></h2>'):
    r=unlinked_record()
    assert not recover_event(r,R['html'].fromstring(html_source))
    assert r['tournament']==group and r['evidence']=={}
r=copy.deepcopy(records[0]);assert not recover_event(r,detail_doc)
print('PASS: explicit detail edition recovery, ambiguous and unrelated event links rejected.')


# Once recovered, the edition must survive the next otherwise identical
# unlinked source listing, but never a changed participant, date or group.
original=unlinked_record();verified=copy.deepcopy(original)
assert recover_event(verified,detail_doc)
ek=R['key'](verified['tournament']['url'])
keys=[R['key'](p['url']) for p in verified['players']]
prior_event_row=[verified['id'],verified['time'],ek,*keys,verified['status'],verified['winner'],verified['score'],verified['prices'],verified['round'],verified['discipline'],verified['dateBasis'],verified['sourceDate'],[],[],verified['tournament']['gender'],verified['evidence']]
retained=unlinked_record()
assert R['retain_recovered_event'](retained,(verified['date'],prior_event_row),{ek:verified['tournament']})
assert retained['tournament']==verified['tournament'] and retained['evidence']['eventRecoveryRetained']
for field,value in [('date','2027-01-01'),('sourceDate','2027-01-01'),('discipline','doubles'),('id','te-wrong')]:
    r=unlinked_record();r[field]=value
    assert not R['retain_recovered_event'](r,(verified['date'],prior_event_row),{ek:verified['tournament']})
r=unlinked_record();r['tournament']['sourceGroupLabel']='another group'
assert not R['retain_recovered_event'](r,(verified['date'],prior_event_row),{ek:verified['tournament']})
r=unlinked_record();r['players'][0]['url']='https://www.tennisexplorer.com/player/wrong/'
assert not R['retain_recovered_event'](r,(verified['date'],prior_event_row),{ek:verified['tournament']})
print('PASS: verified edition survives identical listing refresh only.')


# Already verified terminal matches must not consume limited overdue
# detail slots simply because the listing temporarily reverts to pending.
resolved=S['parse_page'](body,'2026-11-02')[0]
terminal_row=[resolved['id'],resolved['time'],R['key'](resolved['tournament']['url']),*[R['key'](p['url']) for p in resolved['players']],resolved['status'],resolved['winner'],resolved['score'],resolved['prices'],resolved['round'],resolved['discipline'],resolved['dateBasis'],resolved['sourceDate'],[],[],resolved['tournament']['gender'],resolved['evidence']]
def pending_result():
 v=copy.deepcopy(resolved)
 v.update(status='scheduled',winner=None,score='',setScores=[])
 return v
pending_record=pending_result()
other_record={**pending_result(),'id':'te-unresolved'}
source_records={v['id']:v for v in (pending_record,other_record)}
prior_results={resolved['id']:(resolved['date'],terminal_row)}
remaining,preserved=R['unresolved_detail_candidates'](source_records,prior_results,retry_now)
assert preserved==1 and [v['id'] for v in remaining]==['te-unresolved']
assert pending_record['status']=='completed' and pending_record['winner']==resolved['winner']
assert pending_record['evidence']['terminalPreservedFrom']==terminal_row[16]
for changes in ({'discipline':'doubles'},{'date':'2026-11-04'},{'sourceDate':'2026-11-04'},
                {'tournament':{**resolved['tournament'],'url':resolved['tournament']['url']+'?type=double'}}):
 candidate={**pending_result(),**changes}
 remaining,preserved=R['unresolved_detail_candidates']({candidate['id']:candidate},prior_results,retry_now)
 assert preserved==0 and remaining==[candidate]
 assert candidate['status']=='scheduled'
invalid_terminal=copy.deepcopy(terminal_row);invalid_terminal[7]='6-4'
candidate=pending_result()
remaining,preserved=R['unresolved_detail_candidates']({candidate['id']:candidate},{candidate['id']:(candidate['date'],invalid_terminal)},retry_now)
assert preserved==0 and remaining==[candidate]
print('PASS: overdue detail slots exclude verified terminal regressions only for exact fixture identity and valid scores.')


# Distinguish actual recovered results from successful but unresolved pages.
outcome=R['detail_outcome']
assert outcome({'status':'completed','winner':1})=='completed'
assert outcome({'status':'completed','winner':None})=='still_unresolved'
assert outcome({'status':'retired','winner':2})=='retired'
assert outcome({'status':'walkover','winner':2})=='walkover'
assert outcome({'status':'cancelled','winner':None})=='cancelled'
assert outcome({'status':'postponed','winner':None})=='postponed'
for state in ('scheduled','live','unconfirmed'):
 assert outcome({'status':state,'winner':None})=='still_unresolved'
assert outcome({'status':'completed','winner':1},{'error':'broken page'})=='request_or_parse_failed'
assert outcome({'status':'unconfirmed'},{'identityReason':'participant_set_mismatch'})=='identity_rejected'
attempts={'a':{'date':'2026-12-01','category':'women-singles','outcome':'completed'},
          'b':{'date':'2026-12-01','category':'women-singles','outcome':'still_unresolved'},
          'c':{'date':'2026-12-02','category':'men-doubles','outcome':'identity_rejected'},
          'd':{'date':'2026-12-02','category':'men-doubles','outcome':'postponed'}}
summary=R['detail_recovery_summary'](attempts)
assert summary['attempted']==sum(summary['outcomes'].values())==4
assert summary['terminalRecovered']==2
assert summary['byDate']['2026-12-01']=={'completed':1,'still_unresolved':1}
assert summary['byCategory']['men-doubles']=={'identity_rejected':1,'postponed':1}
assert R['detail_recovery_summary']({})['attempted']==0
print('PASS: actual tennis detail recovery outcomes, failure separation, category/date totals and empty batches.')


# Detail-only complete score recovery requires an explicit set tally, every
# set completed, no contradictory listing score and exact A/B orientation.
def detail_cell(raw):
 return R['html'].fromstring('<td class="gScore">'+raw+'</td>')
verify_score=R['verified_detail_score']
candidate=pending_result()
assert verify_score(detail_cell('2:0 (6-4, 6-3)'),[0,1],candidate)=={'pairs':[[6,4],[6,3]],'summary':['2','0'],'winner':1}
assert verify_score(detail_cell('2:0 (6-4, 6-3)'),[1,0],candidate)=={'pairs':[[4,6],[3,6]],'summary':['0','2'],'winner':2}
for raw in ('2:0 (6-4, 4-3)','1:0 (6-4)','2:1 (6-4, 6-3)','2:0 (6-4, 6-3) extra','2:0 (6-4 6-3)','2:0 (6-4, 6-3, 1-0)'):
 assert verify_score(detail_cell(raw),[0,1],candidate) is None
candidate.update(setScores=[[4,6],[3,6]],score='4-6 3-6')
assert verify_score(detail_cell('2:0 (6-4, 6-3)'),[0,1],candidate) is None
assert verify_score(detail_cell('2:0 (6-4, 6-3)'),[1,0],candidate)['winner']==2
# Exercise the actual detail reader without making network requests.
detail_fn=R['detail']
original_fetch=detail_fn.__globals__['fetch']
def mock_detail(score,attrs='',reverse=False):
 a,b=('beta','alpha') if reverse else ('alpha','beta')
 return ('<table class="gDetail"><thead><tr><th class="plName"><a href="/player/'+a+'/">'+a+'</a></th><th class="plName"><a href="/player/'+b+'/">'+b+'</a></th></tr></thead><tbody><tr><td class="gScore" '+attrs+'>'+score+'</td></tr></tbody></table>').encode()
try:
 for reverse in (False,True):
  detail_fn.__globals__['fetch']=lambda url:mock_detail('2:0 (6-4, 6-3)',reverse=reverse)
  result=detail_fn(pending_result())
  assert result['status']=='completed' and result['winner']==(2 if reverse else 1)
  assert result['score']==('4-6 3-6' if reverse else '6-4 6-3')
  assert result['evidence']['detailScoreRecovered'] is True
 for raw,attrs in [('2:0 (6-4, 4-3)',''),('2:0 (6-4, 6-3)','data-status="LIVE"'),('2:0 (6-4, 6-3)','data-status="CANCELLED"')]:
  detail_fn.__globals__['fetch']=lambda url:mock_detail(raw,attrs)
  result=detail_fn(pending_result())
  assert not result['evidence'].get('detailScoreRecovered') and not result['setScores']
  assert result['winner'] is None
finally:
 detail_fn.__globals__['fetch']=original_fetch
print('PASS: strict detail-only set-score recovery, A/B reversal, conflicting scores and explicit status safeguards.')


# A previously unproductive, unchanged past fixture cools down longer,
# while changed evidence and current-day fixtures retain the normal retry.
historical=retry_fixture(900,'2026-11-30')
historical.update(status='scheduled',score='',setScores=[],resultSummary=['',''])
fingerprint=R['detail_listing_fingerprint'](historical)
prior=retry_prior(historical,{'detailAttemptAt':retry_now.isoformat(),
                              'detailLastOutcome':'still_unresolved',
                              'detailListingFingerprint':fingerprint})
ledger={historical['id']:prior}
after_hour=retry_now+dt.timedelta(hours=1)
assert R['detail_retry_minutes'](historical,prior,after_hour)==180
selected,stats=pick([historical],ledger,after_hour)
assert not selected and stats['extendedCooldown']==1 and stats['cooldown']==1
assert pick([historical],ledger,retry_now+dt.timedelta(minutes=179))[0]==[]
assert pick([historical],ledger,retry_now+dt.timedelta(hours=3))[0]==[historical]
changed={**historical,'score':'6-4','setScores':[[6,4]],'resultSummary':['1','0']}
assert R['detail_retry_minutes'](changed,prior,after_hour)==60
assert pick([changed],ledger,after_hour)[0]==[changed]
assert pick([changed],ledger,retry_now+dt.timedelta(minutes=59))[0]==[]
today_record={**historical,'date':'2026-12-01','sourceDate':'2026-12-01'}
today_prior=retry_prior(today_record,{'detailAttemptAt':retry_now.isoformat(),
                                    'detailLastOutcome':'still_unresolved',
                                    'detailListingFingerprint':R['detail_listing_fingerprint'](today_record)})
assert R['detail_retry_minutes'](today_record,today_prior,after_hour)==60
for failure in ('identity_rejected','request_or_parse_failed',None):
 p=retry_prior(historical,{'detailAttemptAt':retry_now.isoformat(),'detailLastOutcome':failure,'detailListingFingerprint':fingerprint})
 assert R['detail_retry_minutes'](historical,p,after_hour)==60
new_record={**historical,'id':'te-never-checked'}
assert pick([historical,new_record],ledger,after_hour,1)[0]==[new_record]
print('PASS: unchanged historical retry cooldown, fresh evidence resets, current-day protection and request-budget rotation.')


# Retirement/W/O without a winner must remain in the recovery queue.
# The explicit side index is accepted only on an identity-verified board.
try:
 for label in ('RETIRED','WALKOVER'):
  for reverse in (False,True):
   detail_fn.__globals__['fetch']=lambda url:mock_detail('',f'data-status="{label}" data-winner="1"',reverse=reverse)
   r=detail_fn(pending_result())
   assert r['status']==label.lower() and r['winner']==(2 if reverse else 1)
   assert r['evidence']['detailExplicitWinner']==r['winner']
  for attr in ('',' data-winner="0"',' data-winner="unknown"'):
   detail_fn.__globals__['fetch']=lambda url:mock_detail('',f'data-status="{label}"'+attr)
   r=detail_fn(pending_result())
   assert r['status']=='unconfirmed' and r['winner'] is None
   assert r['evidence']['detailUnconfirmedTerminalStatus']==label
   assert R['detail_outcome'](r)=='still_unresolved'
  detail_fn.__globals__['fetch']=lambda url:mock_detail('',f'data-status="{label}" data-winner="1"').replace(b'<table class="gDetail">',b'<table class="gDetail" data-winner="2">')
  r=detail_fn(pending_result())
  assert r['status']=='unconfirmed' and r['winner'] is None
finally:
 detail_fn.__globals__['fetch']=original_fetch
print('PASS: verified explicit terminal winner, reversed sides, conflicting/missing winner and retry eligibility.')


# Missing winner on a fresh terminal listing must not bypass detail recovery.
normalize=R['normalize_unverified_terminal']
for label in ('retired','walkover'):
 r=pending_result()
 r.update(status=label,winner=None)
 assert normalize(r) is True
 assert r['status']=='unconfirmed' and r['winner'] is None
 assert r['evidence']['listingUnconfirmedTerminalStatus']==label.upper()
 assert r['evidence']['statusCode']=='UNCONFIRMED'
 assert R['unresolved_detail_candidates']({r['id']:r},{},retry_now)[0]==[r]
 assert normalize(r) is False
 r=pending_result()
 r.update(status=label,winner=2)
 assert normalize(r) is False and r['winner']==2 and r['status']==label
for label in ('cancelled','postponed','scheduled','completed'):
 r=pending_result()
 r.update(status=label)
 assert normalize(r) is False and r['status']==label
r=pending_result()
r.update(status='retired',winner=None)
normalize(r)
fingerprint=R['detail_listing_fingerprint'](r)
r['evidence']['listingUnconfirmedTerminalStatus']='WALKOVER'
assert R['detail_listing_fingerprint'](r)!=fingerprint
print('PASS: fresh listings with unknown terminal winner remain eligible, confirmed winners are preserved, and terminal label changes reset retry evidence.')


# A scoreless walkover with a verified winner must survive pending listings.
walkover=copy.deepcopy(terminal_row)
walkover[5:8]=['walkover',2,'']
walkover[16]={'statusCode':'WALKOVER','detailExplicitWinner':2}
for reverse in (False,True):
 candidate=pending_result()
 if reverse:candidate['players'].reverse()
 remaining,preserved=R['unresolved_detail_candidates']({candidate['id']:candidate},{candidate['id']:(candidate['date'],walkover)},retry_now)
 assert remaining==[] and preserved==1
 assert candidate['status']=='walkover' and candidate['winner']==(1 if reverse else 2)
 assert candidate['score']=='' and candidate['setScores']==[]
 assert candidate['evidence']['terminalPreservedFrom']==walkover[16]
 # The next refresh must preserve the same result in its saved orientation.
 saved=copy.deepcopy(walkover)
 saved[3:5]=[R['key'](p['url']) for p in candidate['players']]
 saved[6]=candidate['winner'];saved[16]=candidate['evidence']
 again=pending_result()
 assert R['retain_verified_terminal'](again,saved) and again['winner']==2
for patch in ({5:'walkover',6:None},{16:{}},{16:{'statusCode':'WALKOVER','detailExplicitWinner':1}},{7:'6-4'},{3:'player/wrong'},{12:'2026-11-04'}):
 bad=copy.deepcopy(walkover)
 for idx,value in patch.items():bad[idx]=value
 candidate=pending_result()
 assert not R['retain_verified_terminal'](candidate,bad)
candidate=pending_result();candidate.update(score='6-4',setScores=[[6,4]])
assert not R['retain_verified_terminal'](candidate,walkover)
for state in ('cancelled','retired','completed'):
 candidate=pending_result();candidate['status']=state
 assert not R['retain_verified_terminal'](candidate,walkover)
print('PASS: verified scoreless walkover preservation, repeated A/B reversal, and conflicting or incomplete evidence rejection.')


# Explicit terminal listing evidence can occur before start or without a start.
# Normal upcoming and live fixtures remain subject to the six-hour gate.
for label in ('retired','walkover'):
 for time in ('23:59',None):
  candidate=pending_result()
  candidate.update(date=retry_now.date().isoformat(),time=time,status=label,winner=None)
  assert R['normalize_unverified_terminal'](candidate)
  assert not R['overdue'](candidate['date'],candidate['time'],retry_now)
  assert R['unresolved_detail_candidates']({candidate['id']:candidate},{},retry_now)==([candidate],0)
  selected,stats=R['select_detail_jobs']([candidate],{},retry_now,limit=1)
  assert selected==[candidate] and stats['selected']==1
for state in ('scheduled','live','unconfirmed'):
 candidate=pending_result()
 candidate.update(date=retry_now.date().isoformat(),time=None,status=state,winner=None)
 candidate['evidence'].pop('listingUnconfirmedTerminalStatus',None)
 assert R['unresolved_detail_candidates']({candidate['id']:candidate},{},retry_now)==([],0)
print('PASS: explicit unresolved terminal listings enter recovery before the overdue gate; ordinary pending fixtures do not.')


# New explicit terminal evidence must not be hidden by an older result.
for field in ('listingUnconfirmedTerminalStatus','detailUnconfirmedTerminalStatus'):
 for previous_state,previous_row in (('completed',terminal_row),('walkover',walkover)):
  candidate=pending_result();candidate['status']='unconfirmed'
  candidate['evidence'][field]='RETIRED'
  assert not R['retain_verified_terminal'](candidate,previous_row)
  assert candidate['status']=='unconfirmed' and candidate['winner'] is None
  remaining,preserved=R['unresolved_detail_candidates']({candidate['id']:candidate},{candidate['id']:(candidate['date'],previous_row)},retry_now)
  assert remaining==[candidate] and preserved==0
 candidate=pending_result();candidate['status']='unconfirmed'
 candidate['evidence'][field]='WALKOVER'
 assert R['retain_verified_terminal'](candidate,walkover) and candidate['winner']==2
 candidate=copy.deepcopy(resolved);candidate.update(status='unconfirmed',winner=None,round=None)
 candidate['evidence'][field]='RETIRED'
 prior_qualifier=copy.deepcopy(terminal_row);prior_qualifier[9]='Q1'
 R['restore_verified_round'](candidate,prior_qualifier)
 assert candidate['round']=='Q1' and candidate['status']=='unconfirmed' and candidate['winner'] is None
print('PASS: conflicting explicit terminal evidence remains unresolved, matching verified walkovers survive, and round restoration cannot infer a contradictory winner.')


# Event-only recovery covers known-result and upcoming unlinked fixtures
# without taking more than four slots or sharing the result queue.
event_candidates={}
for n in range(8):
 candidate=unlinked_record()
 candidate.update(id='te-event-'+str(n),date=retry_now.date().isoformat(),sourceDate=retry_now.date().isoformat())
 event_candidates[candidate['id']]=candidate
excluded=[event_candidates['te-event-0']]
selected,plan=R['event_only_jobs'](event_candidates,{},excluded,retry_now)
assert len(selected)==4 and plan['eligible']==7 and excluded[0] not in selected
assert len(R['select_detail_jobs'](batch,{},retry_now,limit=20-len(selected))[0])+len(selected)==20
candidate=event_candidates['te-event-1']
saved=copy.deepcopy(prior_event_row)
saved[0]=candidate['id'];saved[2]=R['key'](candidate['tournament']['url'])
saved[3:5]=[R['key'](p['url']) for p in candidate['players']]
saved[10]=candidate['discipline'];saved[12]=candidate['sourceDate']
saved[16]={'eventOnlyAttemptAt':retry_now.isoformat()}
ledger={candidate['id']:(candidate['date'],saved)}
assert R['event_only_jobs']({candidate['id']:candidate},ledger,[],retry_now)[0]==[]
assert candidate['evidence']['eventOnlyAttemptAt']==retry_now.isoformat()
assert R['event_only_jobs']({candidate['id']:candidate},ledger,[],retry_now+dt.timedelta(hours=24))[0]==[candidate]
saved[3]='player/wrong'
assert R['event_only_jobs']({candidate['id']:candidate},ledger,[],retry_now)[0]==[candidate]
# Exercise actual participant-verified event-only reader. Its successful
# metadata recovery must leave the listing result and prices untouched.
candidate=unlinked_record()
candidate['players']=copy.deepcopy(resolved['players'])
event_fn=R['event_only_detail'];original_event_fetch=event_fn.__globals__['fetch']
before={k:copy.deepcopy(candidate[k]) for k in ('status','winner','score','setScores','prices','players')}
try:
 event_fn.__globals__['fetch']=lambda url: b'<div><h2><a href="/test-open/2026/wta-women/">ITF W15 Test Open</a></h2>'+mock_detail('2:0 (6-4, 6-3)')+b'</div>'
 assert event_fn(candidate)
 assert candidate['tournament']['eventIdentity']=='detail_linked_edition'
 assert all(candidate[k]==v for k,v in before.items())
 candidate=unlinked_record()
 candidate['players'][0]['url']=S['BASE']+'/player/wrong/'
 try:
  event_fn(candidate)
 except ValueError:pass
 else:raise AssertionError('Wrong participant was accepted')
 assert candidate['tournament']['eventIdentity']=='unlinked_source_group'
finally:
 event_fn.__globals__['fetch']=original_event_fetch
print('PASS: bounded event-only detail recovery, 24-hour exact-fixture cooldown and unchanged result/price evidence.')


# A bounded, explicit ITF edition code in a verified heading can identify
# an ITF event even when the provider omits the literal word ITF.
for code,gender in [('M15','atp-men'),('M25','atp-men'),('W15','wta-women'),('W35','wta-women'),('W50','wta-women'),('W75','wta-women'),('W100','wta-women')]:
 candidate=unlinked_record()
 doc=R['html'].fromstring('<h2><a href="/test-open/2026/'+gender+'/">'+code+' Test Open</a></h2>')
 assert recover_event(candidate,doc)
 assert candidate['tournament']['level']=='ITF'
 assert candidate['tournament']['itfEditionCode']==code
 assert candidate['tournament']['gender']==('men' if code.startswith('M') else 'women')
for code,gender in [('W15','atp-men'),('M25','wta-women'),('ITF W15','atp-men'),('W125','wta-women'),('M150','atp-men'),('Test W15','wta-women'),('Futures 2026','atp-men'),('25K','atp-men')]:
 candidate=unlinked_record()
 doc=R['html'].fromstring('<h2><a href="/test-open/2026/'+gender+'/">'+code+' Test Open</a></h2>')
 assert not recover_event(candidate,doc)
 assert candidate['tournament']==group
candidate=unlinked_record()
doc=R['html'].fromstring('<h2><a href="/test-open/2026/wta-women/">W15 Test Open</a><a href="/other-open/2026/wta-women/">W35 Other Open</a></h2>')
assert not recover_event(candidate,doc)
print('PASS: explicit ITF edition codes recover only gender-compatible and unambiguous tournament links.')


# Conflicting explicit heading evidence cannot be silently dropped.
for markup in (
 '<h2><a href="/test/2026/atp-men/">W15 Test Open</a><a href="/other/2026/wta-women/">W15 Other Open</a></h2>',
 '<h2><a href="/test/2026/wta-women/">W15 Test Open</a><a href="/test/2026/wta-women/">Challenger Test Open</a></h2>',
 '<h2><a href="/test/2026/wta-women/">W15 Test Open <span class="fl-th"></span></a><a href="/test/2026/wta-women/">W15 Test Open <span class="fl-jp"></span></a></h2>'):
 candidate=unlinked_record()
 assert not recover_event(candidate,R['html'].fromstring(markup))
 assert candidate['tournament']==group
candidate=unlinked_record()
doc=R['html'].fromstring('<h2><a href="/test/2026/wta-women/">W15 Test Open <span class="fl-th"></span></a><a href="/test/2026/wta-women/">W15 Test Open</a></h2>')
assert recover_event(candidate,doc) and candidate['tournament']['country']=='TH'
print('PASS: contradictory heading evidence is rejected and repeated compatible headings preserve explicit country.')


# A repeated edition link must preserve exact ITF sublevel evidence and
# must not choose between conflicting explicit codes for the same URL.
candidate=unlinked_record()
doc=R['html'].fromstring('<h2><a href="/test/2026/wta-women/">W15 Test Open</a><a href="/test/2026/wta-women/">W35 Test Open</a></h2>')
assert not recover_event(candidate,doc) and candidate['tournament']==group
for labels in [('W15 Test Open','ITF Test Open'),('ITF Test Open','W15 Test Open')]:
 candidate=unlinked_record()
 doc=R['html'].fromstring('<h2>'+''.join('<a href="/test/2026/wta-women/">'+label+'</a>' for label in labels)+'</h2>')
 assert recover_event(candidate,doc)
 assert candidate['tournament']['itfEditionCode']=='W15'
 assert candidate['tournament']['title']=='W15 Test Open'
print('PASS: exact ITF edition code survives generic repeated links; contradictory codes are rejected.')


# Unsupported numeric codes cannot be reclassified by the ITF prefix.
for label in ('ITF W125 Test Open','ITF M150 Test Open','ITF M1000 Test Open'):
 candidate=unlinked_record()
 doc=R['html'].fromstring('<h2><a href="/test/2026/wta-women/">'+label+'</a></h2>')
 assert not recover_event(candidate,doc) and candidate['tournament']==group
candidate=unlinked_record()
doc=R['html'].fromstring('<h2><a href="/test/2026/wta-women/">W15</a></h2>')
assert recover_event(candidate,doc) and candidate['tournament']['itfEditionCode']=='W15'
print('PASS: unsupported prefixed numeric codes rejected; exact standalone valid code accepted.')


# Sublevel coverage is an additive audit, with unconfirmed ITF matches
# retained in the denominator and invalid/partial prices excluded.
events_fixture={
 'a':{'title':'ITF W15 Test','level':'ITF','gender':'women','itfEditionCode':'W15'},
 'b':{'title':'ITF M25 Test','level':'ITF','gender':'men','itfEditionCode':'M25'},
 'c':{'title':'ITF Test','level':'ITF','gender':'women'},
 'd':{'title':'ITF W15 Test','level':'ITF','gender':'men','itfEditionCode':'W15'},
 'e':{'title':'ITF W125 Test','level':'ITF','gender':'women','itfEditionCode':'W125'},
 'f':{'title':'UTR Pro Tennis Series','level':'ITF','gender':'women','itfEditionCode':'W15'},
}
def sublevel_row(event,prices,discipline='singles'):
 row=[None]*17;row[2]=event;row[8]=prices;row[10]=discipline;return row
fixture={'events':events_fixture,'matches':[
 sublevel_row('a',[1.8,2.1]),sublevel_row('a',[1.8,None],'doubles'),
 sublevel_row('b',[2.0,1.9]),sublevel_row('c',[1.8,2.1]),
 sublevel_row('d',[float('inf'),2.1]),sublevel_row('e',[True,2.1]),
 sublevel_row('f',[1.8,2.1])]}
sublevels=R['itf_sublevel_counts']([fixture])
assert sublevels=={'W15':{'matches':2,'pricedAB':1,'formats':{'singles':1,'doubles':1}},
 'M25':{'matches':1,'pricedAB':1,'formats':{'singles':1}},
 'unconfirmed':{'matches':3,'pricedAB':1,'formats':{'singles':3}}}
assert R['itf_sublevel_counts']([])=={}
print('PASS: ITF sublevel counts preserve unknowns, reject invalid prices and exclude independent tours.')


# Existing linked ITF editions can acquire explicit sublevels locally.
enrich_code=R['enrich_explicit_itf_sublevel']
event={'title':'ITF W35 Test Open','level':'ITF','gender':'women','url':'https://www.tennisexplorer.com/test-open/2026/wta-women/'}
candidate=copy.deepcopy(event)
assert enrich_code(candidate)
assert candidate['itfEditionCode']=='W35' and candidate['itfEditionCodeSource']=='explicit linked edition title'
assert not enrich_code(candidate)
for changes in (
 {'title':'ITF 25K Test Open'},{'title':'ITF W125 Test Open'},
 {'title':'ITF M25 Test Open'},{'gender':'men'},
 {'url':'https://www.tennisexplorer.com/test-open/2026/atp-men/'},
 {'url':'https://example.com/test-open/2026/wta-women/'},
 {'eventIdentity':'unlinked_source_group'},{'level':'WTA'},
 {'title':'ITF W35 UTR Series'},{'itfEditionCode':'W15'}):
 candidate={**event,**changes}
 before=copy.deepcopy(candidate)
 assert not enrich_code(candidate) and candidate==before
candidate={'title':'M25 Test Open','level':'ITF','gender':'men','url':'https://www.tennisexplorer.com/test-open/2027/atp-men/?type=double'}
assert enrich_code(candidate) and candidate['itfEditionCode']=='M25'
print('PASS: linked source titles recover exact ITF codes locally, without promoting unlinked or contradictory evidence.')


# Report actionable rejection reasons without changing archive evidence.
for markup,reason in (
 ('<h2>Futures</h2>','no_edition_link'),
 ('<h2><a href="/test/2025/atp-men/">ITF M15 Test</a></h2>','edition_year_mismatch'),
 ('<h2><a href="/test/2026/atp-men/">Unknown</a></h2>','missing_edition_name'),
 ('<h2><a href="/test/2026/atp-men/">Test Open</a></h2>','unconfirmed_tour_level'),
 ('<h2><a href="/test/2026/wta-women/">W125 Test Open</a></h2>','unsupported_edition_code'),
 ('<h2><a href="/test/2026/atp-men/">W15 Test Open</a></h2>','edition_gender_conflict'),
 ('<h2><a href="/test/2026/wta-women/">W15 UTR Series</a></h2>','edition_level_conflict'),
 ('<h2><a href="/test/2026/wta-women/">W15 Test Open</a><a href="/test/2026/wta-women/">W35 Test Open</a></h2>','conflicting_edition_codes'),
 ('<h2><a href="/test/2026/wta-women/">W15 Test Open</a><a href="/other/2026/wta-women/">W35 Other Open</a></h2>','ambiguous_edition_links')):
 candidate=unlinked_record();before=copy.deepcopy(candidate);diagnostic={}
 assert not recover_event(candidate,R['html'].fromstring(markup),diagnostic)
 assert diagnostic=={'reason':reason} and candidate==before
candidate=unlinked_record();diagnostic={}
assert recover_event(candidate,detail_doc,diagnostic) and diagnostic=={'reason':'recovered'}
print('PASS: actionable event recovery rejection diagnostics preserve match evidence.')


# Count valid stored pairs independently from last observed listing evidence.
def coverage_row(stored,observed=None,discipline='singles'):
 row=[None]*17;row[2]='event';row[8]=stored;row[10]=discipline;row[15]='women'
 row[16]={} if observed is None else {'freshPrices':observed}
 return row
doc={'events':{'event':{'title':'ITF W35 Test','level':'ITF','gender':'women'}},'matches':[
 coverage_row([1.8,2.1],[1.8,2.1]),
 coverage_row([1.8,2.1],[None,None],'doubles'),
 coverage_row([1.8,2.1]),
 coverage_row([float('inf'),2.1],[float('inf'),2.1]),
 coverage_row([True,2.1],[1.9,None]),
 coverage_row([1.8],None),
 coverage_row([None,None],[1.8,2.1])]}
counts=R['level_counts']([doc])['ITF']
assert counts=={'matches':7,'pricedAB':3,'listingAB':2,'listingABMissing':3,'listingABUnknown':2,'storedABWithoutListingPair':2,'formats':{'singles':6,'doubles':1},'genders':{'women':7}}
assert R['level_counts']([])=={}
assert counts['listingAB']+counts['listingABMissing']+counts['listingABUnknown']==counts['matches']
print('PASS: valid stored and last observed listing A/B coverage are distinct, invalid/partial pairs stay in denominator.')


# Reuse already-fetched edition metadata without additional calls.
E=runpy.run_path(str(pathlib.Path(__file__).with_name('enrich-daily.py')))
heading_code=E['explicit_heading_code']
event={'title':'ITF Test Open','level':'ITF','gender':'women','url':'https://www.tennisexplorer.com/test-open/2026/wta-women/?type=double'}
obs={'url':'https://www.tennisexplorer.com/test-open/2026/wta-women/','title':'ITF W35 Test Open 2026'}
assert heading_code(event,obs)=='W35'
for changes in ({'title':'ITF Test Open 2026 35,000 $'},{'title':'W35 Test Open 2025'},{'title':'W125 Test Open 2026'},{'title':'M25 Test Open 2026'},{'title':'W35 UTR Series 2026'},{'url':'https://www.tennisexplorer.com/other/2026/wta-women/'},{'url':'https://example.com/test-open/2026/wta-women/'},{'error':'network'}):
 assert heading_code(event,{**obs,**changes}) is None
for changes in ({'level':'WTA'},{'gender':'men'},{'eventIdentity':'unlinked_source_group'},{'itfEditionCode':'W15'}):
 assert heading_code({**event,**changes},obs) is None
assert heading_code(event,None) is None
assert heading_code({'level':'ITF','gender':'men','url':'https://www.tennisexplorer.com/test-open/2027/atp-men/'},{'url':'https://www.tennisexplorer.com/test-open/2027/atp-men/','title':'M25 Test Open 2027'})=='M25'
print('PASS: exact edition metadata heading supplies missing ITF code without guessing from prize or changing identity.')


# Repeated verified pages without edition links receive a longer retry
# interval; other outcomes retain the original 24-hour retry policy.
candidate=unlinked_record()
candidate.update(id='te-event-retry',date=retry_now.date().isoformat(),sourceDate=retry_now.date().isoformat())
saved=copy.deepcopy(prior_event_row)
saved[0]=candidate['id'];saved[2]=R['key'](candidate['tournament']['url'])
saved[3:5]=[R['key'](p['url']) for p in candidate['players']]
saved[10]=candidate['discipline'];saved[12]=candidate['sourceDate']
saved[16]={'eventOnlyAttemptAt':retry_now.isoformat(),'eventOnlyReason':'no_edition_link'}
ledger={candidate['id']:(candidate['date'],saved)}
for hours in (0,24,48,71):
 assert R['event_only_jobs']({candidate['id']:candidate},ledger,[],retry_now+dt.timedelta(hours=hours))[0]==[]
assert candidate['evidence']['eventOnlyReason']=='no_edition_link'
assert R['event_only_jobs']({candidate['id']:candidate},ledger,[],retry_now+dt.timedelta(hours=72))[0]==[candidate]
for reason in ('ambiguous_edition_links','request_or_parse_failed','identity_rejected'):
 saved[16]['eventOnlyReason']=reason
 assert R['event_only_jobs']({candidate['id']:candidate},ledger,[],retry_now+dt.timedelta(hours=24))[0]==[candidate]
 assert candidate['evidence']['eventOnlyReason']==reason
saved[16]['eventOnlyReason']='no_edition_link'
saved[3]='player/wrong'
fresh_candidate=copy.deepcopy(candidate);fresh_candidate['evidence']={}
assert R['event_only_jobs']({candidate['id']:fresh_candidate},ledger,[],retry_now)[0]==[fresh_candidate]
assert 'eventOnlyReason' not in fresh_candidate['evidence']
print('PASS: event-only no-link retry is bounded, exact-identity scoped, and preserves other retry intervals.')


# Entering the result queue must not erase the independent event cooldown.
candidate=unlinked_record()
candidate.update(id='te-event-queue-transition',date=retry_now.date().isoformat(),sourceDate=retry_now.date().isoformat())
saved=copy.deepcopy(prior_event_row)
saved[0]=candidate['id'];saved[2]=R['key'](candidate['tournament']['url'])
saved[3:5]=[R['key'](p['url']) for p in candidate['players']]
saved[10]=candidate['discipline'];saved[12]=candidate['sourceDate']
saved[16]={'eventOnlyAttemptAt':retry_now.isoformat(),'eventOnlyReason':'no_edition_link'}
ledger={candidate['id']:(candidate['date'],saved)}
selected,plan=R['event_only_jobs']({candidate['id']:candidate},ledger,[candidate],retry_now+dt.timedelta(hours=1))
assert selected==[] and plan['eligible']==0 and plan['cooldown']==0
assert candidate['evidence']['eventOnlyAttemptAt']==retry_now.isoformat()
assert candidate['evidence']['eventOnlyReason']=='no_edition_link'
saved[16]=copy.deepcopy(candidate['evidence'])
next_record=copy.deepcopy(candidate);next_record['evidence']={}
assert R['event_only_jobs']({candidate['id']:next_record},ledger,[],retry_now+dt.timedelta(hours=48))[0]==[]
assert R['event_only_jobs']({candidate['id']:next_record},ledger,[],retry_now+dt.timedelta(hours=72))[0]==[next_record]
saved[3]='player/wrong'
next_record['evidence']={}
assert R['event_only_jobs']({candidate['id']:next_record},ledger,[next_record],retry_now)[0]==[]
assert 'eventOnlyAttemptAt' not in next_record['evidence']
print('PASS: result-queue exclusion preserves only exact-fixture event retry evidence.')


# Verified result details also inspect edition links, without a second request.
candidate=pending_result()
candidate['tournament']=copy.deepcopy(group)
try:
 detail_fn.__globals__['fetch']=lambda url:mock_detail('2:0 (6-4, 6-3)')
 result=detail_fn(candidate)
 assert result['status']=='completed'
 assert result['evidence']['eventDetailReason']=='no_edition_link'
 assert result['evidence']['eventDetailAttemptAt']
finally:
 detail_fn.__globals__['fetch']=original_fetch
candidate=unlinked_record()
candidate.update(id='te-event-detail-shared',date=retry_now.date().isoformat(),sourceDate=retry_now.date().isoformat())
saved=copy.deepcopy(prior_event_row)
saved[0]=candidate['id'];saved[2]=R['key'](candidate['tournament']['url'])
saved[3:5]=[R['key'](p['url']) for p in candidate['players']]
saved[10]=candidate['discipline'];saved[12]=candidate['sourceDate']
saved[16]={'eventDetailAttemptAt':retry_now.isoformat(),'eventDetailReason':'no_edition_link'}
ledger={candidate['id']:(candidate['date'],saved)}
assert R['event_only_jobs']({candidate['id']:candidate},ledger,[],retry_now+dt.timedelta(hours=48))[0]==[]
assert R['event_only_jobs']({candidate['id']:candidate},ledger,[],retry_now+dt.timedelta(hours=72))[0]==[candidate]
saved[16]['eventOnlyAttemptAt']=(retry_now+dt.timedelta(hours=1)).isoformat()
saved[16]['eventOnlyReason']='ambiguous_edition_links'
assert R['event_only_jobs']({candidate['id']:candidate},ledger,[],retry_now+dt.timedelta(hours=25))[0]==[candidate]
print('PASS: verified result-detail edition checks share cooldown without double counting event-only attempts.')


# Same-origin absolute and relative links to the identical edition are
# equivalent, including a breadcrumb with multiple CSS classes.
candidate=unlinked_record();diagnostic={}
doc=R['html'].fromstring('<nav class="layout breadcrumb compact"><a href="https://www.tennisexplorer.com/test-open/2026/wta-women">ITF W15 Test Open</a><a href="/test-open/2026/wta-women/">ITF W15 Test Open</a></nav>')
assert recover_event(candidate,doc,diagnostic)
assert candidate['tournament']['url']=='https://www.tennisexplorer.com/test-open/2026/wta-women/'
assert diagnostic['reason']=='recovered'
for href in ('https://www.tennisexplorer.com.evil.test/test-open/2026/wta-women/','https://www.tennisexplorer.com@evil.test/test-open/2026/wta-women/','//evil.test/test-open/2026/wta-women/','/test-open/2026/wta-women/?redirect=x','/test-open/2026/wta-women/#other'):
 candidate=unlinked_record();before=copy.deepcopy(candidate);diagnostic={}
 assert not recover_event(candidate,R['html'].fromstring('<h2><a href="'+href+'">ITF W15 Test Open</a></h2>'),diagnostic)
 assert candidate==before and diagnostic['reason']=='no_edition_link'
candidate=unlinked_record()
assert not recover_event(candidate,R['html'].fromstring('<div class="not-breadcrumb"><a href="/test-open/2026/wta-women/">ITF W15 Test Open</a></div>'))
print('PASS: exact same-origin edition link normalization and breadcrumb token matching preserve source guards.')


# Diversify the event-only lookup budget across distinct source groups.
# This is scheduling only: group membership never verifies an edition.
candidates={}
for idx,label in enumerate(('A','A','A','A','B','C','D','E')):
 candidate=unlinked_record()
 candidate.update(id=f'te-diverse-{idx}',date=retry_now.date().isoformat(),sourceDate=retry_now.date().isoformat())
 candidate['tournament'].update(sourceGroupLabel=label,url=group['url']+'-'+label)
 candidates[candidate['id']]=candidate
selected,plan=R['event_only_jobs'](candidates,{},[],retry_now,limit=4)
assert [v['tournament']['sourceGroupLabel'] for v in selected]==['A','B','C','D']
assert plan['readyGroups']==5 and plan['selectedGroups']==4
same_group={k:v for k,v in candidates.items() if v['tournament']['sourceGroupLabel']=='A'}
selected,plan=R['event_only_jobs'](same_group,{},[],retry_now,limit=4)
assert len(selected)==4 and plan['readyGroups']==1 and plan['selectedGroups']==1
assert all(v['tournament']['eventIdentity']=='unlinked_source_group' for v in selected)
selected,plan=R['event_only_jobs'](candidates,{},[candidates['te-diverse-4']],retry_now,limit=4)
assert [v['tournament']['sourceGroupLabel'] for v in selected]==['A','C','D','E']
assert plan['eligible']==7
print('PASS: event-only group diversity, spare-slot fill and result-queue exclusion.')

# Audit exact observed attempts, retaining original group on successful recovery.
candidate=unlinked_record()
original=dict(candidate['tournament'])
candidate['tournament']={'url':R['BASE']+'/verified-open/2026/wta-women/'}
audit=R['event_only_attempt_record'](candidate,original,True,None,'recovered')
assert audit['id']==candidate['id'] and audit['source']==candidate['source']
assert audit['sourceGroupLabel']==original['sourceGroupLabel']
assert audit['sourceGroupPage']==original['sourceGroupPage']
assert audit['outcome']=='recovered' and audit['recoveredEditionUrl']==candidate['tournament']['url']
for error,reason,outcome in ((None,'no_edition_link','unresolved'),('timeout','request_or_parse_failed','failed')):
 audit=R['event_only_attempt_record'](candidate,original,False,error,reason)
 assert audit['outcome']==outcome and audit['reason']==reason and audit['recoveredEditionUrl'] is None
selected,plan=R['event_only_jobs'](candidates,{},[],retry_now,limit=4)
assert plan['deferredBudget']==4
print('PASS: exact event-only attempt audit and deferred budget without additional requests.')

# Newer valid detail check must govern cooldown even when the older attempt
# timestamp also exists; invalid future/naive values cannot extend it.
candidate=retry_fixture(123)
older=retry_now-dt.timedelta(minutes=70)
newer=retry_now-dt.timedelta(minutes=10)
p=retry_prior(candidate,{'detailAttemptAt':older.isoformat(),'detailCheckedAt':newer.isoformat()})
assert R['previous_detail_attempt'](candidate,p[1],retry_now)==newer
assert pick([candidate],{candidate['id']:p},retry_now)[0]==[]
assert pick([candidate],{candidate['id']:p},retry_now+dt.timedelta(minutes=50))[0]==[candidate]
p_reverse=retry_prior(candidate,{'detailAttemptAt':newer.isoformat(),'detailCheckedAt':older.isoformat()})
assert R['previous_detail_attempt'](candidate,p_reverse[1],retry_now)==newer
for invalid in ((retry_now+dt.timedelta(minutes=1)).isoformat(),'invalid','2026-12-01T20:00:00'):
 p_bad=retry_prior(candidate,{'detailAttemptAt':older.isoformat(),'detailCheckedAt':invalid})
 assert R['previous_detail_attempt'](candidate,p_bad[1],retry_now)==older
moved={**candidate,'date':(dt.date.fromisoformat(candidate['date'])+dt.timedelta(days=1)).isoformat()}
assert pick([moved],{candidate['id']:p},retry_now)[0]==[moved]
print('PASS: newest valid detail timestamp, exact cooldown boundary and moved local date isolation.')

# Tournament metadata must be available on --fast hourly runs. Offline tests
# use the observed Angers summary format and verified exact edition crosswalk.
M=runpy.run_path(str(pathlib.Path(__file__).with_name('enrich-schedule.py')))
parse_fields=M['parse_event_fields']
assert parse_fields('(100,000 €, indoors, women)')=={'surface':None,'venue':'I','prize':100000.0,'currency':'EUR'}
assert parse_fields('(30,000 $, hard, indoors, men)')['surface']=='HARD'
assert parse_fields('(15,000 $, clay, outdoors, women)')['venue']=='O'
for malformed in ('(-100,000 €, indoors)','(100-200 €, indoors)','(100,00 €, indoors)','(100 € , 200 $, indoors)'):
 assert 'prize' not in parse_fields(malformed)
assert M['edition_identity']('https://www.tennisexplorer.com/angers/2026/wta-women/')==M['edition_identity']('https://www.tennisexplorer.com/angers/2026/wta-women/?type=double')
assert M['edition_identity']('https://example.org/angers/2026/wta-women/') is None
url='https://www.tennisexplorer.com/angers/2026/wta-women/'
base={'url':url,'gender':'women','surface':None,'prize':None,'currency':None,'venue':'I'}
other={**base,'url':url.replace('2026','2025')}
generic={**base,'eventIdentity':'unlinked_source_group'}
doc={'date':retry_now.date().isoformat(),'events':{'a':base,'b':other,'c':generic},'matches':[['a1',None,'a'],['a2',None,'a'],['b1',None,'b'],['c1',None,'c']]}
calls=[]
def metadata_fetch(u,kind):
 calls.append(u)
 return {'url':u,'source':u,'surface':'CLAY','prize':15000,'currency':'USD'}
result=E['hourly_metadata']([doc],retry_now,limit=1,fetcher=metadata_fetch,retained=({},{}) )
assert base['prize']==100000 and base['currency']=='EUR' and base['surface']=='HARD'
assert base['surfaceSource']=='https://www.wtatennis.com/tournaments/2056/angers/2026/'
assert calls==[other['url']] and generic['surface'] is None
assert result['before']['both']==0 and result['after']['both']==3 and result['after']['matches']==4
missing={**other,'surface':None,'prize':None,'currency':None,'surfaceSource':None,'prizeSource':None}
doc2={'date':doc['date'],'events':{'b':missing},'matches':[['b1',None,'b']]}
result=E['hourly_metadata']([doc2],retry_now+dt.timedelta(hours=1),fetcher=metadata_fetch,overrides={},retained=({},{}))
assert result['cooldown']==1 and not result['attempts']
result=E['hourly_metadata']([doc2],retry_now+dt.timedelta(hours=6),fetcher=lambda u,k:{'url':u,'source':url,'surface':'HARD','prize':999,'currency':'USD'},overrides={},retained=({},{}))
assert result['attempts'][0]['outcome']=='request_or_identity_failed' and missing['prize'] is None
print('PASS: exact tournament prize and surface recovery, currency integrity, unlinked guard, cooldown and coverage.')

# Historical queue receives reserved capacity without exceeding total budget.
def sample_meta(i,day):
 e={'url':f'https://www.tennisexplorer.com/meta-test-{i}/2026/wta-women/','gender':'women','surface':None,'prize':None}
 return {'date':day,'events':{'e':e},'matches':[[str(i),None,'e']]}
samples=[sample_meta(i,retry_now.date().isoformat() if i<10 else '2026-01-01') for i in range(15)]
result=E['hourly_metadata'](samples,retry_now,limit=8,fetcher=metadata_fetch,overrides={},retained=({},{}))
assert result['recentSelected']==6 and result['historicalSelected']==2 and len(result['attempts'])==8
assert result['todayAfter']['both']==6 and result['after']['both']==8
assert result['deferred']==7
# An unverified indoor=hard legacy value can be corrected using explicit
# clay evidence; a conflicting already-verified field is preserved.
legacy={'surface':'HARD','venue':'I','prize':None}
observation={'surface':'CLAY','venue':'I','surfaceSource':url,'prize':15000,'currency':'USD','prizeSource':url}
assert E['apply_exact_metadata'](legacy,observation)==2 and legacy['surface']=='CLAY'
assert E['apply_exact_metadata'](legacy,{**observation,'surface':'GRASS','prize':20000})==0
print('PASS: bounded archive rotation, current-day coverage and explicit correction of ambiguous legacy indoor surface.')

# Reuse retained WTA official calendar and direct surface evidence only
# for the exact edition and valid date interval, with conflict rejection.
u='https://www.tennisexplorer.com/courmayeur-wta/2026/wta-women/'
official='https://api.wtatennis.com/tennis/tournaments?from=2026-11-01&to=2026-12-31&pageSize=100'
cal={'url':u,'gender':'women','title':'Courmayeur WTA','startDate':'2026-10-26','endDate':'2026-11-01','endDateBasis':'official_calendar','metadataSource':official,'surface':'HARD','venue':'I','prize':115000,'currency':'USD'}
direct,dated=E['retained_edition_evidence']({},[cal])
assert E['local_metadata_for_day'](u,'2026-10-28',direct,dated)=={'surface':'HARD','surfaceSource':official,'venue':'I','prize':115000,'currency':'USD','prizeSource':official}
assert E['local_metadata_for_day'](u,'2026-11-02',direct,dated)=={}
assert E['local_metadata_for_day'](u.replace('2026','2025'),'2026-10-28',direct,dated)=={}
direct,dated=E['retained_edition_evidence']({u:{'direct':True,'surface':'CLAY','source':u}},[cal])
assert 'surface' not in E['local_metadata_for_day'](u,'2026-10-28',direct,dated)
assert E['local_metadata_for_day'](u,'2026-10-28',direct,dated)['prize']==115000
direct,dated=E['retained_edition_evidence']({},[cal,{**cal,'prize':100000,'currency':'EUR'}])
assert 'prize' not in E['local_metadata_for_day'](u,'2026-10-28',direct,dated)
for bad in ({**cal,'gender':'men'},{**cal,'endDateBasis':'guessed'},{**cal,'endDate':'2026-12-31'},{**cal,'eventIdentity':'unlinked_source_group'}):
 assert E['retained_edition_evidence']({},[bad])==({}, {})
doc3={'date':'2026-10-28','events':{'e':{'url':u,'gender':'women'}},'matches':[['x',None,'e']]}
result=E['hourly_metadata']([doc3],retry_now,limit=0,overrides={},retained=E['retained_edition_evidence']({},[cal]))
assert result['retainedEvidenceFields']==2 and result['after']['both']==1 and not result['attempts']
print('PASS: retained exact calendar and direct surface evidence, no extra requests, date/gender/year guards and conflicts.')

# Today's recovery report separates missing identity from linked metadata
# gaps and assigns network slots according to actual missing matches.
today=retry_now.date().isoformat()
samples=[sample_meta(i,today if i<8 else '2026-01-01') for i in range(12)]
for i,d in enumerate(samples):
 d['events']['e']['level']='ITF' if i%2 else 'WTA'
# Heavy current-day edition should outrank the older archive and retain
# at least two slots for historical editions under the existing budget.
samples[7]['matches']=[[str(j),None,'e'] for j in range(20)]
unknown={'date':today,'events':{'e':{'eventIdentity':'unlinked_source_group','level':'unconfirmed'}},'matches':[['unknown',None,'e']]}
samples.append(unknown)
gaps=E['metadata_gap_report'](samples,today)
assert gaps['byLevel']['unconfirmed']['missingIdentity']==1
assert gaps['byLevel']['ITF']['linkedMissing']==23
assert gaps['linkedEditionGaps'][0]['missingMatches']==20
result=E['hourly_metadata'](samples,retry_now,limit=8,fetcher=metadata_fetch,overrides={},retained=({},{}))
assert result['attempts'][0]['edition']==samples[7]['events']['e']['url']
assert result['todaySelected']==6 and result['historicalSelected']==2
assert result['todayGapsBefore']['byLevel']['unconfirmed']['missingIdentity']==1
assert result['todayGapsAfter']['byLevel']['unconfirmed']['missingIdentity']==1
assert result['todayAfter']['both']==25
assert len(result['attempts'])==8
print('PASS: actual daily metadata gaps by level, missing identity separation and priority with bounded historical rotation.')

# Tournament summary extraction: a header's adjacent metadata can be
# wrapped in different HTML elements, but round payout tables are never
# a substitute for the total purse and wrong-gender summaries are rejected.
parse_summary=M['parse_event_summary']
def summary_doc(markup):
 return R['html'].fromstring('<main><h1>Example 2026</h1>'+markup+'</main>').xpath('//h1')[0]
assert parse_summary(summary_doc('<div>Edition information</div><p>(15,000 $, hard, women)</p>'),'women')=={'surface':'HARD','venue':None,'prize':15000.0,'currency':'USD'}
assert parse_summary(summary_doc('<span>(56,700 €, indoors, men)</span>'),'men')=={'surface':None,'venue':'I','prize':56700.0,'currency':'EUR'}
assert parse_summary(summary_doc('<p>15,000 $, clay, women</p>'),'women')['surface']=='CLAY'
assert parse_summary(summary_doc('<p>(15,000 $, clay, men)</p>'),'women')=={'surface':None,'venue':None}
conflicting=parse_summary(summary_doc('<p>(15,000 $, clay, women)</p><div>(30,000 $, hard, women)</div>'),'women')
assert conflicting=={'surface':None,'venue':None}
assert parse_summary(summary_doc('<div><table><tr><td>(1,500 $, hard, women)</td></tr></table></div>'),'women')=={'surface':None,'venue':None}
assert parse_summary(summary_doc('<div>Unrelated information</div><h2>Draw</h2><p>(15,000 $, hard, women)</p>'),'women')=={'surface':None,'venue':None}
print('PASS: adjacent edition summaries, gender and conflict guards, no round payout inference.')

# Reviewed source crosswalks resolve formerly ambiguous indoor-only editions.
# The URL key includes the year and tour; doubles share the same exact edition.
verified_cases=[
 ('selva-gardena-itf','wta-women','women',40000,'USD','W-ITF-ITA-2026-031'),
 ('lousada-2-itf','wta-women','women',15000,'USD','W-ITF-POR-2026-019'),
 ('trnava-challenger','atp-men','men',56700,'EUR','ATP 3177'),
 ('chisinau-2-challenger','atp-men','men',56700,'EUR','ATP 3145'),
]
import json
overrides=json.loads((pathlib.Path(__file__).with_name('event-metadata-overrides.json')).read_text())
records={};rows=[]
for slug,tour,gender,prize,currency,official_id in verified_cases:
 u=f'https://www.tennisexplorer.com/{slug}/2026/{tour}/'
 assert overrides[u]['officialId']==official_id
 for suffix in ('','?type=double'):
  k=slug+suffix
  records[k]={'url':u+suffix,'gender':gender,'surface':None,'venue':'I','prize':prize,'currency':currency}
  rows.append([k,None,k])
 old=slug+'-2025'
 records[old]={'url':u.replace('/2026/','/2025/'),'gender':gender,'surface':None}
 rows.append([old,None,old])
doc={'date':'2026-12-02','events':records,'matches':rows}
result=E['hourly_metadata']([doc],retry_now,limit=0,overrides=overrides,retained=({},{}))
assert result['after']['both']==8 and not result['attempts']
assert all(records[slug]['surface']=='HARD' and records[slug]['venue']=='I' and records[slug]['currency']==currency for slug,_,_,_,currency,_ in verified_cases)
assert all(records[slug+'-2025']['surface'] is None for slug,*_ in verified_cases)
print('PASS: reviewed official ITF/European and corroborated Challenger metadata, both draws and exact-year guards.')

# A later incomplete tournament record must not regress a verified earlier
# day or misattribute a preserved prize/currency to a different source.
keep_event=R['retain_dated_event_metadata']
url='https://www.tennisexplorer.com/test-2026/2026/wta-women/'
fresh={'url':url,'gender':'women','surface':None,'prize':None,'currency':None}
dated={**fresh,'surface':'HARD','venue':'I','surfaceSource':'official-surface','prize':15000,'currency':'USD','prizeSource':'official-prize','metadataSource':'official-prize'}
latest={**fresh,'surface':'CLAY','surfaceSource':'later-surface','prize':30000,'currency':'EUR','prizeSource':'later-prize','metadataSource':'later-prize'}
result=keep_event(fresh,dated,latest)
assert (result['surface'],result['venue'],result['surfaceSource'])==('HARD','I','official-surface')
assert (result['prize'],result['currency'],result['prizeSource'],result['metadataSource'])==(15000,'USD','official-prize','official-prize')
partial={**dated,'prize':None,'currency':None}
result=keep_event(fresh,partial,latest)
assert result['surface']=='HARD' and result['prize']==30000 and result['currency']=='EUR' and result['prizeSource']=='later-prize'
legacy={**dated,'surfaceSource':None}
assert keep_event(fresh,legacy,latest)['surface']=='CLAY'
assert keep_event(fresh,{**dated,'url':url.replace('/2026/','/2025/')},latest)['prize']==30000
assert keep_event(fresh,{**dated,'gender':'men'},None)['prize'] is None
assert keep_event(fresh,{**dated,'prizeSource':None,'metadataSource':None},latest).get('prizeSource') is None
assert fresh['prize'] is None and dated['prize']==15000 and latest['prize']==30000
print('PASS: preserve dated surface and prize evidence as atomic bundles, reject mismatched year/gender and prevent source regression.')

# Consensus is about values, not matching source URLs. Preserve actual
# field provenance, reject conflicting amount/currency and court evidence.
u='https://www.tennisexplorer.com/consensus-test/2026/wta-women/'
s1='https://www.tennisexplorer.com/consensus-test/2026/wta-women/'
s2='https://www.wtatennis.com/tournaments/9999/consensus-test/2026/'
a={'url':u,'gender':'women','surface':'CLAY','venue':'O','surfaceSource':s1,'prize':15000,'currency':'USD','prizeSource':s1}
b={**a,'surfaceSource':s2,'prizeSource':s2}
missing={'url':u,'gender':'women'}
consensus=E['consensus_edition_metadata']
assert consensus([a,b])=={'surface':'CLAY','surfaceSource':s1,'venue':'O','prize':15000,'currency':'USD','prizeSource':s1}
assert consensus([b,a])==consensus([a,b])
assert consensus([a,{**b,'venue':'I'}]).get('venue') is None
assert 'surface' not in consensus([a,{**b,'surface':'HARD'}])
assert 'prize' not in consensus([a,{**b,'currency':'EUR'}])
assert 'prize' not in consensus([a,{**b,'prize':30000}])
assert consensus([a,b],recurring=True)=={}
assert consensus([{'surface':'HARD','venue':'I','prize':15000,'currency':'USD'}])=={}
dated_docs=[{'date':day,'events':{'e':record},'matches':[[str(i),None,'e']]} for i,(day,record) in enumerate(zip(('2026-12-01','2026-12-02','2026-12-03'),(a,b,missing)))]
result=E['hourly_metadata'](dated_docs,retry_now,limit=0,overrides={},retained=({},{}))
assert result['before']['both']==2 and result['after']['both']==3
assert result['consensusEvidenceFields']==2 and not result['attempts']
assert missing['prizeSource']==s1 and missing['surfaceSource']==s1
assert b['prizeSource']==s2 and b['surfaceSource']==s2
print('PASS: agreeing exact-edition sources recover missing fields without requests; retain separate provenance and reject value conflicts.')

# Draw links must not override known listing gender or explicit match format.
for gender,discipline,href,reason in (
 ('men','singles','/test-open/2026/wta-women/','listing_gender_conflict'),
 ('unconfirmed','singles','/test-open/2026/wta-women/?type=double','edition_discipline_conflict'),
 ('women','doubles','/test-open/2026/wta-women/?type=single','edition_discipline_conflict')):
    candidate=unlinked_record();candidate['tournament']['gender']=gender;candidate['discipline']=discipline
    before=copy.deepcopy(candidate);diagnostic={}
    assert not recover_event(candidate,R['html'].fromstring('<h2><a href="'+href+'">ITF W15 Test Open</a></h2>'),diagnostic)
    assert candidate==before and diagnostic['reason']==reason
# Today's unlinked fixture retains a bounded recovery slot even if other
# dates have untested groups and the current fixture has an expired retry.
ready={};past={}
for i in range(5):
    candidate=unlinked_record();day=(retry_now.date()-dt.timedelta(days=i)).isoformat()
    candidate.update(id='te-priority-'+str(i),date=day,sourceDate=day)
    candidate['tournament'].update(sourceGroupLabel='P'+str(i),url=candidate['tournament']['url']+'-p'+str(i))
    ready[candidate['id']]=candidate
    if i==0:
        p=[candidate['id'],candidate['time'],R['key'](candidate['tournament']['url']),*[R['key'](v['url']) for v in candidate['players']],candidate['status'],candidate['winner'],candidate['score'],candidate['prices'],candidate['round'],candidate['discipline'],candidate['dateBasis'],day,[],[],candidate['tournament']['gender'],{'eventOnlyAttemptAt':(retry_now-dt.timedelta(hours=25)).isoformat(),'eventOnlyReason':'request_or_parse_failed'}]
        past[candidate['id']]=(day,p)
selected,plan=R['event_only_jobs'](ready,past,[],retry_now,limit=4)
assert len(selected)==4 and plan['todayReady']==1 and plan['todaySelected']==1
assert len({v['id'] for v in selected})==4
print('PASS: draw compatibility and reserved current-day recovery slot within existing budget.')

# Two distinct current-day groups can share half of the existing budget;
# old groups must still rotate, and same-group fixtures cannot consume
# both reserved slots.
second=copy.deepcopy(ready['te-priority-0'])
second['id']='te-priority-current-second'
second['tournament'].update(sourceGroupLabel='P-current-second',url=second['tournament']['url']+'-second')
ready[second['id']]=second
same=copy.deepcopy(second);same['id']='te-priority-current-same';ready[same['id']]=same
selected,plan=R['event_only_jobs'](ready,past,[],retry_now,limit=4)
assert len(selected)==4 and plan['todayReadyGroups']==2 and plan['todayReservedGroups']==2
assert plan['todaySelected']==2 and plan['selectedGroups']==4
assert len({v['id'] for v in selected})==4
assert sum(v['date']!=retry_now.date().isoformat() for v in selected)==2
selected,plan=R['event_only_jobs'](ready,past,[],retry_now,limit=1)
assert len(selected)==1 and plan['todaySelected']==1
print('PASS: two distinct current-day tournament groups with preserved historical rotation and request cap.')

# Tomorrow must receive a reserved slot even when historical groups are
# untested and today's two distinct groups already consume half the cap.
next_day=copy.deepcopy(second)
next_day['id']='te-priority-tomorrow'
next_day['date']=next_day['sourceDate']=(retry_now.date()+dt.timedelta(days=1)).isoformat()
next_day['tournament'].update(sourceGroupLabel='P-tomorrow',url=second['tournament']['url']+'-tomorrow')
ready[next_day['id']]=next_day
selected,plan=R['event_only_jobs'](ready,past,[],retry_now,limit=4)
assert len(selected)==4 and len({v['id'] for v in selected})==4
assert plan['todayReservedGroups']==2 and plan['tomorrowReservedGroups']==1
assert plan['tomorrowReadyGroups']==1 and plan['tomorrowSelected']==1
assert any(v['date']<retry_now.date().isoformat() for v in selected)
assert len(R['event_only_jobs'](ready,past,[],retry_now,limit=0)[0])==0
# Prioritize today/tomorrow and timezone neighbors before catch-up.
base=retry_now.date()
dates={base+dt.timedelta(days=i) for i in range(-10,4)}
ordered=R['priority_listing_dates'](dates,base)
assert ordered[:5]==[base+dt.timedelta(days=i) for i in (0,1,-1,2,3)]
assert len(ordered)==len(dates) and set(ordered)==dates
assert ordered[5:]==sorted(dates-set(ordered[:5]),reverse=True)
assert R['priority_listing_dates']({base-dt.timedelta(days=3)},base)==[base-dt.timedelta(days=3)]
print('PASS: today/tomorrow listing priority and bounded tomorrow edition recovery.')




# Round-only editions use only unallocated metadata request slots.
round_now=dt.datetime(2026,12,7,12,tzinfo=dt.timezone(dt.timedelta(hours=7)))
round_url='https://www.tennisexplorer.com/copenhagen-challenger/2026/atp-men/'
gap_url='https://www.tennisexplorer.com/trnava-2-challenger/2026/atp-men/'
def round_doc():
    complete={'url':round_url,'title':'Copenhagen challenger','gender':'men','surface':'HARD',
              'surfaceSource':round_url,'prize':100000,'currency':'EUR','prizeSource':round_url}
    incomplete={'url':gap_url,'title':'Trnava 2 challenger','gender':'men'}
    return {'date':'2026-12-07','events':{'full':complete,'gap':incomplete},'matches':[
        ['te-991','13:00','full','player/a','player/b','scheduled',None,'',[None,None],None,'singles','Thailand','2026-12-07',[],[],'men',{}],
        ['te-992','14:00','gap','player/a','player/b','scheduled',None,'',[None,None],None,'singles','Thailand','2026-12-07',[],[],'men',{}]]}
def round_fetch(url,kind):
    return {'url':url,'source':url,'sourceCheckedAt':round_now.isoformat(),'parserVersion':8,
            'surface':'HARD','prize':100000,'currency':'EUR','rounds':{'te-991':'QF'},'roundConflicts':[]}
fixture=round_doc()
report=E['hourly_metadata']([fixture],round_now,limit=1,fetcher=round_fetch,overrides={},retained=({},{}))
assert report['roundOnlySelected']==0 and len(report['attempts'])==1 and report['attempts'][0]['edition']==gap_url
fixture=round_doc()
report=E['hourly_metadata']([fixture],round_now,limit=2,fetcher=round_fetch,overrides={},retained=({},{}))
assert report['roundOnlySelected']==1 and len(report['attempts'])==2 and report['roundsFilled']==1
assert fixture['matches'][0][9]=='QF'
fixture=round_doc();fixture['events']['full']['metadataAttemptAt']=round_now.isoformat()
report=E['hourly_metadata']([fixture],round_now+dt.timedelta(hours=1),limit=2,fetcher=round_fetch,overrides={},retained=({},{}))
assert report['roundOnlySelected']==0
print('PASS: round-only spare metadata slots, existing budget, priority and cooldown.')


# A round-only gap remains automatically eligible on the next day after cooldown.
fixture=round_doc()
fixture['matches']=fixture['matches'][:1]
fixture['events'].pop('gap')
fixture['events']['full']['metadataAttemptAt']=round_now.isoformat()
next_day=round_now+dt.timedelta(days=1)
report=E['hourly_metadata']([fixture],next_day,limit=1,fetcher=round_fetch,overrides={},retained=({},{}))
assert fixture['matches'][0][9]=='QF'
assert report['roundOnlySelectedOtherDates']==1 and report['roundOnlySelectedToday']==0
assert report['roundsFilled']==1 and report['attempts'][0]['roundsFilled']==1
assert report['attempts'][0]['outcome']=='filled' and report['attempts'][0]['fieldsFilled']==0
# A second refresh does not request an already-filled round.
report=E['hourly_metadata']([fixture],next_day+dt.timedelta(hours=7),limit=1,fetcher=round_fetch,overrides={},retained=({},{}))
assert report['roundOnlySelected']==0 and report['attempts']==[]

# An older unresolved edition wins the spare slot over a recently attempted
# edition with a larger gap; requests and match denominators remain bounded.
old_round=round_doc();old_round['matches']=old_round['matches'][:1];old_round['events'].pop('gap')
old_round['events']['full']['metadataAttemptAt']=(round_now-dt.timedelta(days=2)).isoformat()
large_round=round_doc();large_round['matches']=large_round['matches'][:1];large_round['events'].pop('gap')
large_round['date']=next_day.date().isoformat()
large_round['events']['full'].update(url=gap_url,surfaceSource=gap_url,prizeSource=gap_url,metadataAttemptAt=round_now.isoformat())
large_round['matches'][0][0]='te-993'
for i in range(3):
    row=list(large_round['matches'][0]);row[0]='te-'+str(994+i);row[16]={};large_round['matches'].append(row)
report=E['hourly_metadata']([old_round,large_round],next_day,limit=1,fetcher=round_fetch,overrides={},retained=({},{}))
assert len(report['attempts'])==1 and report['attempts'][0]['edition']==round_url
assert report['roundOnlyDeferred']==1 and len(old_round['matches'])+len(large_round['matches'])==5
print('PASS: round-only rollover, truthful outcome and oldest-first spare-slot rotation.')

# A saturated normal metadata batch must not starve current missing rounds.
def saturated_round_doc():
    fixture=round_doc()
    for i in range(3):
        key='gap'+str(i)
        fixture['events'][key]={'url':'https://www.tennisexplorer.com/test-open-'+str(i)+'/2026/atp-men/','gender':'men','title':'Test Open '+str(i)}
        row=copy.deepcopy(fixture['matches'][1]);row[0]='te-'+str(1001+i);row[2]=key
        fixture['matches'].append(row)
    return fixture
fixture=saturated_round_doc()
report=E['hourly_metadata']([fixture],round_now,limit=4,fetcher=round_fetch,overrides={},retained=({},{}))
assert len(report['attempts'])==4 and report['roundOnlyReserved']==1
assert report['roundOnlySelectedToday']==1 and report['roundsFilled']==1
assert report['deferred']==1 and fixture['matches'][0][9]=='QF'
assert len({a['edition'] for a in report['attempts']})==4
fixture=saturated_round_doc()
fixture['events']['full']['metadataAttemptAt']=round_now.isoformat()
report=E['hourly_metadata']([fixture],round_now+dt.timedelta(hours=1),limit=4,fetcher=round_fetch,overrides={},retained=({},{}))
assert report['roundOnlyReserved']==0 and len(report['attempts'])==4
fixture=saturated_round_doc()
report=E['hourly_metadata']([fixture],round_now,limit=3,fetcher=round_fetch,overrides={},retained=({},{}))
assert report['roundOnlyReserved']==0 and report['roundOnlySelected']==0 and len(report['attempts'])==3
print('PASS: bounded current round recovery reservation, saturated budget, cooldown and small-batch guards.')

# A separately labelled total purse is admissible only beside an exact
# gender-confirmed edition summary, and never overrides a conflicting amount.
purse=lambda markup:parse_summary(summary_doc(markup),'women')
assert purse('<p>(clay, women)</p><div>Total prize money: USD 25,000</div>')=={'surface':'CLAY','venue':None,'prize':25000.0,'currency':'USD'}
assert purse('<p>Total purse: 25,000 EUR</p><span>(hard, women)</span>')['currency']=='EUR'
assert 'prize' not in purse('<p>(clay, women)</p><div>Winner prize: USD 25,000</div>')
assert 'prize' not in purse('<p>(clay, women)</p><div>USD 25,000</div>')
assert 'prize' not in purse('<p>(clay, women)</p><div>Total purse: 25,000 EUR, winner bonus</div>')
assert 'prize' not in purse('<p>(clay, men)</p><div>Total purse: 25,000 EUR</div>')
assert 'prize' not in purse('<p>(clay, women)</p><p>(hard, men)</p><div>Total purse: 25,000 EUR</div>')
assert 'prize' not in purse('<p>(15,000 $, clay, women)</p><div>Total purse: 25,000 EUR</div>')
assert 'prize' not in purse('<p>(clay, women)</p><div><table><tr><td>Total purse: 25,000 EUR</td></tr></table></div>')
assert 'prize' not in purse('<p>(clay, women)</p><h2>Draw</h2><div>Total purse: 25,000 EUR</div>')
print('PASS: explicit adjacent edition total purse, amount/currency agreement and payout exclusion.')

# Reserve only existing eligible slots for current unconfirmed statuses.
priority_now=dt.datetime(2026,12,8,20,0,tzinfo=ZoneInfo('Asia/Bangkok'))
historical=[dict(retry_fixture(i,'2026-12-07'),status='scheduled') for i in range(100,110)]
current=[dict(retry_fixture(i,'2026-12-08'),status='unconfirmed') for i in range(200,205)]
ledger={r['id']:retry_prior(r,{'detailAttemptAt':(priority_now-dt.timedelta(hours=2)).isoformat()}) for r in current}
selected,stats=pick(historical+current,ledger,priority_now,limit=8)
assert len(selected)==8 and stats['currentUnconfirmedReserved']==2 and stats['currentUnconfirmedSelected']==2
assert all(r['status']=='unconfirmed' for r in selected[:2])
assert len({r['id'] for r in selected})==8
assert len([r for r in selected if r['date']=='2026-12-07'])==6
for r in current:ledger[r['id']]=retry_prior(r,{'detailAttemptAt':(priority_now-dt.timedelta(minutes=30)).isoformat()})
selected,stats=pick(historical+current,ledger,priority_now,limit=8)
assert len(selected)==8 and stats['currentUnconfirmedReserved']==0 and stats['cooldown']==5
selected,stats=pick(historical+current,{},priority_now,limit=3)
assert len(selected)==3 and stats['currentUnconfirmedReserved']==0
print('PASS: bounded current status recovery reservation and historical rotation, without bypassing cooldown.')

# A partial refresh must not drop separately recovered indoor/outdoor evidence.
venue_url='https://www.tennisexplorer.com/venue-retention/2026/wta-women/'
venue_base={'url':venue_url,'gender':'women','surface':'CLAY','surfaceSource':venue_url}
venue_proof={'venue':'O','venueSource':venue_url,'venueCheckedAt':'2026-12-08T12:00:00Z'}
dated_court=dict(venue_base)
fresh_venue={**venue_base,**venue_proof}
assert all(keep_event(fresh_venue,dated_court,None).get(k)==v for k,v in venue_proof.items())
assert all(keep_event(venue_base,{**venue_base,**venue_proof},None).get(k)==v for k,v in venue_proof.items())
assert all(keep_event(venue_base,dated_court,{**venue_base,**venue_proof}).get(k)==v for k,v in venue_proof.items())
venue_only={'url':venue_url,'gender':'women',**venue_proof}
assert all(keep_event(venue_only,dated_court,None).get(k)==v for k,v in venue_proof.items())
conflicting_court={**fresh_venue,'surface':'HARD'}
assert 'venue' not in keep_event(conflicting_court,dated_court,None)
assert 'venueSource' not in keep_event(conflicting_court,dated_court,None)
assert 'venueCheckedAt' not in keep_event(conflicting_court,dated_court,None)
conflicting_venue={**venue_base,'venue':'I','venueSource':'other-source','venueCheckedAt':'2026-12-08T13:00:00Z'}
assert all(keep_event(conflicting_venue,fresh_venue,None).get(k)==v for k,v in venue_proof.items())
assert 'venue' not in keep_event(venue_base,dated_court,{**fresh_venue,'gender':'men'})
assert 'venue' not in keep_event(venue_base,dated_court,{**fresh_venue,'url':venue_url.replace('/2026/','/2025/')})
utr_url='https://www.tennisexplorer.com/utr-test/2026/wta-women/'
utr={**venue_base,'url':utr_url}
assert 'venue' not in keep_event(utr,utr,{**utr,**venue_proof})
assert 'venue' not in dated_court and fresh_venue['venue']=='O'
print('PASS: independent venue retention, atomic provenance, conflicting court, exact identity and recurring UTR guards.')

# Venue-only gaps use the original budget after metadata and rounds.
fixture=round_doc()
fixture['matches'][0][9]='QF'
def venue_fetch(url,kind):
    return {**round_fetch(url,kind),'venue':'I'}
report=E['hourly_metadata']([fixture],round_now,limit=1,fetcher=venue_fetch,overrides={},retained=({},{}))
assert report['venueOnlySelected']==0 and report['venueOnlyDeferred']==1
assert len(report['attempts'])==1 and report['attempts'][0]['edition']==gap_url
fixture=round_doc();fixture['matches'][0][9]='QF'
report=E['hourly_metadata']([fixture],round_now,limit=2,fetcher=venue_fetch,overrides={},retained=({},{}))
assert report['venueOnlySelected']==1 and len(report['attempts'])==2
assert report['todayVenueBefore']['missing']==2
assert report['todayVenueAfter']=={'matches':2,'known':2,'explicitSource':2,'indoor':2,'outdoor':0,'missing':0}
fixture=round_doc();fixture['matches'][0][9]='QF'
fixture['events']['full']['metadataAttemptAt']=round_now.isoformat()
report=E['hourly_metadata']([fixture],round_now+dt.timedelta(hours=1),limit=2,fetcher=venue_fetch,overrides={},retained=({},{}))
assert report['venueOnlySelected']==0 and report['cooldown']==1
coverage=E['venue_coverage']([{'events':{'e':{'venue':'O'},'i':{'venue':'I','venueSource':round_url}},'matches':[['1',None,'e'],['2',None,'i'],['3',None,'i'],['4',None,'unknown']]}])
assert coverage=={'matches':4,'known':3,'explicitSource':2,'indoor':2,'outdoor':1,'missing':1}
print('PASS: daily venue match denominator, source coverage, bounded spare requests and cooldown.')

# Prize evidence stays atomic and retains its actual observation time.
prize_consensus=E['consensus_edition_metadata']
prize_url='https://www.tennisexplorer.com/prize-proof/2026/wta-women/'
prize_stamp='2026-12-08T10:00:00+07:00'
prize_proof={'prize':25000,'currency':'USD','prizeSource':prize_url,'prizeCheckedAt':prize_stamp}
legacy_prize={**prize_proof,'prizeSource':'https://example.org/purse'}
legacy_prize.pop('prizeCheckedAt')
assert prize_consensus([legacy_prize,prize_proof])==prize_proof
assert prize_consensus([prize_proof,legacy_prize])==prize_proof
assert prize_consensus([prize_proof,{**legacy_prize,'currency':'EUR'}])=={}
assert prize_consensus([prize_proof,{**legacy_prize,'prize':30000}])=={}
assert prize_consensus([prize_proof],recurring=True)=={}
assert 'prizeCheckedAt' not in prize_consensus([{**prize_proof,'prizeCheckedAt':'2026-12-08'}])
prize_event={}
assert E['apply_exact_metadata'](prize_event,prize_proof)==1
assert all(prize_event.get(k)==v for k,v in prize_proof.items())
assert E['apply_exact_metadata'](prize_event,{**prize_proof,'prize':30000})==0
dated_prize={prize_url:[('2026-12-07','2026-12-13',prize_proof)]}
assert E['local_metadata_for_day'](prize_url,'2026-12-08',{},dated_prize)==prize_proof
assert E['local_metadata_for_day'](prize_url,'2026-12-14',{},dated_prize)=={}
print('PASS: atomic prize provenance, timestamp, amount/currency conflicts, date bounds and recurring edition guard.')

# Use spare slots for actual source recovery, not synthetic court or purse.
def provenance_doc():
    doc=round_doc()
    doc['matches'][0][9]='QF'
    event=doc['events']['full']
    event['venue']='O'
    event.pop('surfaceSource');event.pop('prizeSource')
    return doc
fixture=provenance_doc()
report=E['hourly_metadata']([fixture],round_now,limit=1,fetcher=round_fetch,overrides={},retained=({},{}))
assert report['provenanceOnlySelected']==0 and report['provenanceOnlyDeferred']==1
assert len(report['attempts'])==1 and report['attempts'][0]['edition']==gap_url
fixture=provenance_doc()
report=E['hourly_metadata']([fixture],round_now,limit=2,fetcher=round_fetch,overrides={},retained=({},{}))
assert report['provenanceOnlySelected']==1 and len(report['attempts'])==2
assert fixture['events']['full']['surfaceSource']==round_url and fixture['events']['full']['prizeSource']==round_url
fixture=provenance_doc()
def conflicting_metadata(url,kind):
    return {**round_fetch(url,kind),'surface':'CLAY','prize':50000}
report=E['hourly_metadata']([fixture],round_now,limit=2,fetcher=conflicting_metadata,overrides={},retained=({},{}))
assert fixture['events']['full']['surface']=='HARD' and fixture['events']['full']['prize']==100000
assert 'surfaceSource' not in fixture['events']['full'] and 'prizeSource' not in fixture['events']['full']
report=E['hourly_metadata']([fixture],round_now+dt.timedelta(hours=1),limit=2,fetcher=round_fetch,overrides={},retained=({},{}))
assert report['provenanceOnlySelected']==0
source_proof={'surface':'CLAY','surfaceSource':prize_url,**prize_proof}
assert 'surface' not in prize_consensus([source_proof,{'surface':'HARD'}])
assert 'prize' not in prize_consensus([source_proof,{'prize':30000,'currency':'USD'}])
assert 'prize' not in prize_consensus([source_proof,{'prize':25000,'currency':'EUR'}])
assert prize_consensus([{'surface':'CLAY','prize':25000,'currency':'USD'}])=={}
print('PASS: spare-budget court/prize provenance recovery, conflict safeguards and cooldown.')

# Keep the eight-request cap while reserving one slot for an upcoming venue gap.
fixture=round_doc()
fixture['date']='2026-12-08'
fixture['matches'][0][9]='QF'
fixture['matches'][0][12]=fixture['date']
another=list(fixture['matches'][0]);another[0]='te-993'
fixture['matches'].append(another)
for i in range(8):
    key='missing'+str(i)
    url='https://www.tennisexplorer.com/test-venue-'+str(i)+'/2026/atp-men/'
    fixture['events'][key]={'url':url,'title':'Test '+str(i),'gender':'men'}
    row=list(fixture['matches'][1]);row[0]='te-'+str(5000+i);row[2]=key;row[12]=fixture['date']
    fixture['matches'].append(row)
report=E['hourly_metadata']([fixture],round_now,limit=8,fetcher=venue_fetch,overrides={},retained=({},{}))
assert report['venueOnlyReserved']==1 and report['venueOnlySelected']==1
assert len(report['attempts'])==8
assert any(v['edition']==round_url for v in report['attempts'])
assert fixture['events']['full']['venue']=='I'
print('PASS: upcoming venue recovery slot within existing eight-request budget.')

# Upcoming round+venue gaps can reuse the venue reservation without
# double-booking a round-only slot or increasing the eight-edition cap.
fixture=round_doc()
fixture['date']='2026-12-08'
fixture['matches'][0][9]=None
fixture['matches'][0][12]=fixture['date']
another=list(fixture['matches'][0]);another[0]='te-994'
fixture['matches'].append(another)
for i in range(8):
    key='combined-missing'+str(i)
    url='https://www.tennisexplorer.com/test-combined-venue-'+str(i)+'/2026/atp-men/'
    fixture['events'][key]={'url':url,'title':'Test '+str(i),'gender':'men'}
    row=list(fixture['matches'][1]);row[0]='te-'+str(6000+i);row[2]=key;row[12]=fixture['date']
    fixture['matches'].append(row)
combined_fixture=copy.deepcopy(fixture)
report=E['hourly_metadata']([fixture],round_now,limit=8,fetcher=venue_fetch,overrides={},retained=({},{}))
# One future-round request also covers its venue; never reserve it twice.
assert report['upcomingRoundReserved']==1 and report['roundOnlyReserved']==1, report
assert report['combinedRoundVenueReserved']==0 and report['venueOnlyReserved']==0, report
assert report['venueOnlySelected']==0 and report['venueOnlyDeferred']==0
assert len(report['attempts'])==len({v['edition'] for v in report['attempts']})==8
assert fixture['events']['full']['venue']=='I' and fixture['matches'][0][9]=='QF'
report=E['hourly_metadata']([fixture],round_now+dt.timedelta(hours=1),limit=8,fetcher=venue_fetch,overrides={},retained=({},{}))
assert report['combinedRoundVenueReserved']==0
# A distinct current-day round reservation leaves the second slot available
# for a different upcoming round+venue edition.
current=round_doc()
current['matches']=current['matches'][:1]
current['events'].pop('gap')
current_url='https://www.tennisexplorer.com/test-current-round/2026/atp-men/'
current['events']['full'].update(url=current_url,surfaceSource=current_url,
    prizeSource=current_url,venue='I',venueSource=current_url)
current['matches'][0][0]='te-995'
def combined_fetch(url,kind):
    result=venue_fetch(url,kind)
    if url==current_url:result['rounds']={'te-995':'SF'}
    return result
report=E['hourly_metadata']([combined_fixture,current],round_now,limit=8,fetcher=combined_fetch,overrides={},retained=({},{}))
assert report['roundOnlyReserved']==1 and report['upcomingRoundReserved']==0, report
assert report['combinedRoundVenueReserved']==1 and report['venueOnlyReserved']==0, report
assert len(report['attempts'])==len({v['edition'] for v in report['attempts']})==8
assert {round_url,current_url}<={v['edition'] for v in report['attempts']}
assert combined_fixture['events']['full']['venue']=='I' and combined_fixture['matches'][0][9]=='QF'
assert current['matches'][0][9]=='SF'
print('PASS: shared and distinct upcoming round/venue reservations, unique edition and cooldown.')


# Reuse already downloaded match detail evidence without additional requests.
record=pending_result()
record['id']='te-123'
record['sourceDate']='2026-12-13'
record['date']='2026-12-13'
record['dateBasis']='Thailand'
stamp='2026-12-13T13:00:00+07:00'
body=b'<meta property="og:url" content="https://www.tennisexplorer.com/match-detail/?id=123"><div id="center"><h1>Alpha - Beta</h1><div>13.12.2026, 07:00, Test Open, round of 16, clay outdoors</div></div>'+mock_detail('2:0 (6-4, 6-3)')
R['capture_detail_fields'](record,body,stamp)
facts=record['_freshDetailFields']
assert (facts['surface'],facts['venue'],facts['round'])==('CLAY','O','R16')
ks=[R['key'](p['url']) for p in record['players']]
row=['te-123','13:00','event',*ks,'scheduled',None,'',[None,None],None,record['discipline'],'Thailand',record['sourceDate'],[],[],'women',{}]
assert R['apply_fresh_detail_fields'](row,record)
assert row[16]['matchFields']==facts and row[8]==[None,None] and row[5]=='scheduled'
assert not R['apply_fresh_detail_fields'](row,record)
wrong=copy.deepcopy(record);wrong['_freshDetailFields']['surface']='GRASS'
assert not R['apply_fresh_detail_fields'](row,wrong)
assert row[16]['matchFields']['surface']=='CLAY'
wrong=copy.deepcopy(record);wrong.pop('_freshDetailFields')
R['capture_detail_fields'](wrong,body.replace(b'13.12.2026',b'12.12.2026'),stamp)
assert '_freshDetailFields' not in wrong
print('PASS: reuse verified match detail metadata, wrong-date rejection and retained field protection.')
