"""Offline regression checks for schedule ingestion, links, mixed teams and evidence dates."""
import datetime as dt
import io
from contextlib import redirect_stdout
import gzip
import json
import os
from unittest.mock import patch as mock_patch
from pathlib import Path
import runpy
import tempfile

profiles = runpy.run_path('scripts/tennis_daily_profiles.py')
feed = runpy.run_path('scripts/tennis-free-evidence.py')
now = dt.datetime.fromisoformat('2026-12-24T11:00:00+07:00')
day = '2026-12-24'
start = '2026-12-24T04:30:00+00:00'
live = dict(date=day, start=start, competition='W35 Pune', gender='women', isQualifying=False,
            provider='LiveTennisAPI', id='lta-tennis-1', a='M. Uchijima', b='V. Milovanova')
odds = dict(live, id='mo-tennis-1', a='Victoria Milovanova', b='Maiko Uchijima',
            supplemental=True, provider='MoviOdds')
proof = profiles['pair_proof']
assert proof(live, [odds])[1] == ('Maiko Uchijima', 'Victoria Milovanova')
assert not proof(live, [odds, odds])
for change in (dict(start='2026-12-24T04:31:00Z'), dict(date='2026-12-23'),
               dict(a='Viktor Ivanov'), dict(gender='men'), dict(competition='W50 Pune')):
    assert not proof(live, [dict(odds, **change)])
assert profiles['names_fit']('S. R. Bhamidipaty', 'Shrivalli Rashmikaa Bhamidipaty')
assert not profiles['names_fit']('R. S. Bhamidipaty', 'Shrivalli Rashmikaa Bhamidipaty')
assert not profiles['names_fit']('Bartone', 'Kamilla Bartone')

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    def put(key, data, directory=None):
        path = (directory or root) / (key + '.json.gz')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(data).encode()))
    def player(slug, name):
        return dict(name=name, url='https://www.tennisexplorer.com/player/'+slug+'/', birthDate='2001-01-01')
    put('singles-data/women', dict(players=[player('maiko', 'Maiko Uchijima'), player('moyuka', 'Moyuka Uchijima'),
                                            player('victoria', 'Victoria Milovanova')]))
    put('singles-data/men', dict(players=[player('john', 'John Smith'), player('mike', 'Mike Wall')]))
    put('careers/index', {'players': {}})
    mixed = dict(live, gender='mixed', id='lta-tennis-2', competition='Mixed Open',
                 a='J. Smith / Maiko Uchijima', b='Mike Wall / V. Milovanova')
    put('live-tennis-daily/tennis/'+day, dict(date=day, matches=[live, mixed]))
    build = profiles['build']
    first = build(root,day)
    assert first['fixtures'][day+'|'+live['id']]['ids'] == [None, 'victoria']
    assert first['fixtures'][day+'|'+mixed['id']]['ids'] == ['john', 'maiko', 'mike', 'victoria']
    put('moviodds-daily/tennis/'+day, dict(date=day, matches=[odds]))
    second = build(root,day,stage=True)
    assert second['version'] != first['version']
    assert second['fixtures'][day+'|'+live['id']]['ids'] == ['maiko','victoria']
    assert len(profiles['read'](root/'careers/index.json.gz')['dailyByAthlete']['maiko']) == 2
    assert build(root,day,stage=True) == second
    assert second['linkAudit'] == {'fixtures':6,'sourceMembers':0}
    reverse=profiles['read'](root/'careers/index.json.gz')['dailyByAthlete']
    for edit in ('side','member','duplicate','missing','gender'):
        tampered=json.loads(json.dumps(reverse))
        group=tampered['maiko']
        if edit=='duplicate':
            group.append(group[0])
        elif edit=='missing':
            group.pop()
        elif edit=='gender':
            group[0]['gender']='men'
        else:
            group[0][edit]=99
        try:
            profiles['audit_profile_links'](second,tampered,{})
        except ValueError:
            pass
        else:
            raise AssertionError('Accepted invalid reverse profile '+edit)
    put('live-tennis-daily/tennis/'+day,dict(date=day,matches=[live,dict(live,a=live['b'],b=live['a'])]))
    assert day+'|'+live['id'] not in build(root,day)['fixtures']
    before=(root/'careers/index.json.gz').read_bytes()
    put('tennis-net/profiles',{})
    for damaged in (gzip.compress(b'{}'),b'truncated'):
        (root/'tennis-net/profiles.json.gz').write_bytes(damaged)
        try:
            build(root,day,stage=True)
        except (OSError,ValueError):
            pass
        else:
            raise AssertionError('Corrupt profile registry accepted for publication')
        assert (root/'careers/index.json.gz').read_bytes()==before
    print('PASS: profile publication, side/member, duplicates, missing origins and damaged snapshots')
    tie=dict(live,contestKind='team',time='11:30',status='scheduled',id='lta-tennis-fixture-3')
    stopped=dict(live,status='cancelled')
    put('live-tennis-daily/tennis/'+day,dict(date=day,matches=[tie,stopped]))
    summary=build(root,day)
    panel=summary['liveDays'][day]
    assert summary['outlookDays']==90 and panel['teamTies']==panel['interrupted']==panel['scheduled']==1
    assert day+'|'+tie['id'] not in summary['fixtures']
    prev = dict(men={'john': {'rank': 9}}, events=[{'id': 33}])
    def unavailable(_):
        raise OSError('no connection')
    def read(path):
        if path==feed['PATH']:
            return json.dumps(prev).encode()
        return (root / path.removeprefix('dist/')).read_bytes()
    saved = json.loads(feed['refresh'](read,now,unavailable)[feed['PATH']])
    assert saved['men']==prev['men'] and saved['events']==prev['events']
    assert feed['refresh'](lambda _:json.dumps(saved).encode(),now,unavailable)=={}
print('PASS: ambiguous initials, exact odds opponent, duplicate/changed fixture, mixed identity, history, daily retry guard')

def check_free_calendar():
    edition = dict(tournamentGroup=dict(level='ITF', id=4551, name='MONASTIR 35'),
                   title='WTT W15 - MONASTIR 34, TUNISIA', country='TUN',
                   startDate='2026-09-21', endDate='2026-09-27', status='past',
                   prizeMoney=15000, prizeMoneyCurrency='USD', surface='Hard')
    source = feed['WTA'] + 'from=2026-09-01'
    event, = feed['calendar'](dict(content=[edition, dict(edition, status='cancelled'),
                                           dict(edition, title='Missing tier')]), source)
    assert event['title']=='W15 MONASTIR 34' and event['date']=='2026-09-21'
    assert event['prize']==15000 and event['surface']=='HARD'
    sparse, = feed['calendar'](dict(content=[dict(edition,prizeMoney=None)]),source+'0')
    assert 'prize' not in sparse
    association = dict(id='mslta:757', title='W35 Pune', startDate='2026-12-27',
                       date='2026-12-28', endDate='2027-01-02',
                       metadataSource='https://mslta.org/news/details/757')
    merge = feed['merge_calendar']
    saved = [association, event]
    assert merge(saved, [sparse, sparse]) == (saved, [])
    other = dict(event, id=999, title='W15 ANOTHER CITY')
    for conflict in (dict(prize=17500), dict(currency='EUR'), dict(country='USA'),
                     dict(title='W15 ANOTHER CITY'), dict(surface='CLAY')):
        rows, blocked = merge(saved, [dict(event,**conflict), other])
        assert rows == saved+[other] and blocked == [dict(id=4551,startDate='2026-09-21')]
    assert merge([association], [event,dict(event,prize=9999)])[0] == [association]

    calls = []
    def request(url):
        calls.append(url)
        return dict(content=[edition], pageInfo=dict(numEntries=101))
    def read(path):
        if path != feed['PATH']:
            raise FileNotFoundError(path)
        return json.dumps(doc).encode()
    doc = dict(men={}, events=[association])
    with redirect_stdout(io.StringIO()):
        for n in (0, 1):
            stamp = now + dt.timedelta(days=n)
            doc = json.loads(feed['refresh'](read,stamp,request)[feed['PATH']])
            assert doc['providers']['WTA']['truncated'] and association in doc['events']
            assert not feed['refresh'](read,stamp,request)
    assert len(calls)==2 and 'from=2026-12-03&' in calls[0] and 'from=2026-12-18&' in calls[1]
    print('PASS: official WTT event title, prize retention, association editions, conflicts and capped daily lookups')


check_free_calendar()

net = runpy.run_path('scripts/tennis-net.py')
receipt = dict(date=day, start=start,time='11:30', id='net-1', a=live['b'], b=live['a'], title='Pune ITF',
               source='https://tennisexplorer.net/live-match-detail/?id=1',draw='singles',gender='women',
               checkedAt='2026-12-24T14:00:00+07:00',prices=[1.4,3.6],playerIds=['victoria','maiko'],
               final={'sets':[2,0],'games':[[6,6],[2,1]],'winnerSide':1})
rows=[dict(live,status='unconfirmed')]
checked=profiles['net_merge'](rows,dict(matches=[receipt]),day)
assert checked[0]['orderedPlayerIds'] == ['maiko','victoria']
assert checked[0]['playerIds'] == ['victoria','maiko']
assert len(rows)==1 and rows[0]['netIds']==['maiko','victoria'] and checked[0]['prices']==[3.6,1.4]
assert rows[0]['finalResult']['winnerSide']==2 and rows[0]['finalResult']['games'][0]==[2,1]
assert not checked[0]['resultConflict']
for change in (dict(source='https://tennisexplorer.net/live-match-detail/?id=2'),
               dict(source=receipt['source']+'&id=1'),dict(draw='doubles')):
    assert not profiles['net_merge']([],dict(matches=[dict(receipt,**change)]),day)
for conflict in (True, False):
    other = receipt['final'] if conflict else rows[0]['finalResult']
    current = dict(live,status='completed',finalResult=other)
    item = profiles['net_merge']([current],dict(matches=[receipt]),day)[0]
    assert item['resultConflict'] is conflict
    assert (item['final'] is None) is conflict
    assert current['status']==('unconfirmed' if conflict else 'completed')
standalone=[]
profiles['net_merge'](standalone,dict(matches=[receipt]),day)
assert standalone[0]['status']=='completed'
assert not profiles['net_merge']([],dict(matches=[receipt,receipt]),day)
assert not profiles['net_merge']([],dict(matches=[receipt]),'2026-12-25')
assert not profiles['net_merge']([],dict(matches=[dict(receipt,source='https://invalid/')]),day)
print('PASS: TennisExplorer.net date, host, standalone feed, duplicate, side, score and price guards')

def check_member_order():
    tournament = '/live-tournament/?name=Pune&amp;flag=in'
    html = f'''<div id="center"><span class="tab">24. 12. 2026</span><table>
    <tr class="head"><td class="t-name"><a href="{tournament}"><span class="type-mixed4"></span></a></td></tr>
    <tr id="m1"><td class="time">05:30</td><td class="t-name"><a href="/player/bravo/">Ben West</a> / <a href="/player/alfa/">Anna Lee</a></td>
    <td><a href="/live-match-detail/?id=1&amp;dt=2026-12-24&amp;turl=%2Flive-tournament%2F%3Fname%3DPune%26flag%3Din">detail</a></td></tr>
    <tr id="m1b"><td class="t-name"><a href="/doubles-team/charlie/delta/">Chris Bell / Dany May</a></td></tr>
    </table></div>'''
    source, = net['listing'](html,now.date(),now)
    assert source['playerIds']==['bravo','alfa','charlie','delta']
    row = dict(live,competition='Pune',gender='mixed',status='scheduled',
               a='Dany May / Chris Bell',b='Anna Lee / Ben West')
    match, = profiles['net_merge']([row],dict(matches=[dict(source,prices=[2.7,1.4])]),day)
    assert match['orderedPlayerIds']==['delta','charlie','alfa','bravo']
    assert match['prices']==[1.4,2.7] and match['a']==row['a'] and match['b']==row['b']
    assert not list(profiles['explorer_candidates']([dict(row,gender='men')],dict(missing=[(row['id'],'b',1)]),{}))
    for ids in (['bravo','alfa','alfa','delta'],['bravo','alfa'],['bravo','../','charlie','delta']):
        bad, = profiles['net_merge']([],dict(matches=[dict(source,playerIds=ids)]),day)
        assert not bad['orderedPlayerIds']
    retained = dict(source,playerIds=[None,None])
    assert net['retain_player_ids'](source,retained) and retained['playerIds']==source['playerIds']
    assert not net['retain_player_ids'](source,dict(source,playerIds=['alfa','bravo',None,None]))
check_member_order()
print('PASS individual mixed-doubles paths, reverse teams and partners, malformed and retained IDs')

# Late court assignment, stable identities, changed day, and bilingual score status.
late=dict(receipt,start='2026-12-24T04:40:00+00:00',time='11:40',firstStart=start)
rows=[dict(live,status='scheduled')]
item=profiles['net_merge'](rows,dict(matches=[late]),day)[0]
assert len(rows)==1 and item['liveStart']==start and rows[0]['time']=='11:40'
assert profiles['pair_proof'](dict(rows[0],start=rows[0]['firstStart']),[odds])[0]==odds['id']
rows=[dict(live,status='scheduled')]
profiles['net_merge'](rows,dict(matches=[dict(late,final=None,notice='retired')]),day)
assert rows[0]['status']=='retired' and not rows[0].get('finalResult')
try:
    list(net['listing'](b'<div id="center"><span class="tab">23. 12. 2026</span></div>',now.date(),now))
except ValueError:
    pass
else:
    raise AssertionError('Wrong calendar day accepted')
refresh=runpy.run_path('scripts/tennis-net-refresh.py')
def absent(_):
    raise FileNotFoundError()
def offline(_):
    raise OSError('test outage')
with tempfile.TemporaryDirectory() as temp:
    summary = Path(temp)/'summary'
    with mock_patch.dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)):
        state=net['refresh'](absent,now,offline,lambda t:None)
        assert list(state)==[net['STATE']] and not summary.exists()
        def stored(key):
            return state[key] if key in state else absent(key)
        def no_request(_):
            raise AssertionError('A local audit must not reset the collection cooldown')
        assert not net['refresh'](stored,now,no_request,lambda t:None)
        assert not summary.exists()
        # Both Bangkok dates are still scanned without touching provider state.
        capture = io.StringIO()
        with mock_patch.dict(net['names'], build=lambda _,day,**kw: profiles['build'](Path(temp),day,**kw)), redirect_stdout(capture):
            assert not net['refresh'](stored,now,no_request,lambda t:None,audit_profiles=True)
        log = summary.read_text()
        assert capture.getvalue()==log
        assert log.count('2026-12-24')==log.count('2026-12-25')==1
        assert log.count('no eligible positions')==2
print('PASS offline replay isolation and provider-free two-day audit during cooldown')
print('PASS: court delay, retirement, incorrect date, offline provider and retry window')

with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    put('singles-data/women',dict(players=[player('aya','Akan A.'),player('other','Akan A.')]))
    put('careers/index',{'players':{}})
    net_row=dict(receipt,a='A. Akan',playerIds=['aya',None])
    put('tennis-net/'+day,dict(date=day,matches=[net_row]))
    result=profiles['build'](root,day)
    assert result['fixtures'][day+'|net-1']['ids']==['aya',None]
    put('tennis-net/'+day,dict(date=day,matches=[dict(net_row,playerIds=[])]))
    assert not profiles['build'](root,day)['fixtures']
    raw=b'<table class="plDetail"><tr><td><h3>Akan Aya</h3><div class="date">Sex: woman</div></td></tr></table>'
    person,_=net['profile'](raw,'aya',dict(name='Akan A.'),'women',now)
    assert person['displayName']=='Akan Aya'
    try:
        net['profile'](raw,'aya',dict(name='Akan B.'),'women',now)
    except ValueError:
        pass
    else:
        raise AssertionError('Conflicting profile initial')
print('PASS exact player path, name order, profile expansion and conflicting initial')

with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    put('singles-data/women',dict(players=[player('neighbor','Victoria Milovanova'),
                                          player('maiko','Maiko Uchijima')]))
    put('careers/index', {'players': {}})
    fresh = dict(date=day,matches=[receipt])
    tomorrow = '2026-12-25'
    next_row = dict(receipt, date=tomorrow, id='net-2', start=tomorrow+'T04:30:00Z',
                    source=receipt['source'].replace('id=1','id=2'), final=None)
    both = profiles['build'](root,day,check_profiles=True,extra_boards=[
        fresh, dict(date=tomorrow,matches=[next_row])])
    for date, mid in ((day,'net-1'),(tomorrow,'net-2')):
        assert both['profileChecks'][date]['positions']==2
        assert both['fixtures'][date+'|'+mid]['ids']==[None,'maiko']
    # A known conflicting provider ID also vetoes an exact but unrelated full name.
    put('singles-data/men',dict(players=[player('victoria','Victor Milovanov')]))
    newer = dict(date=day,matches=[dict(receipt,a='Victoria Milovanova')])
    (root/'tennis-net').mkdir()
    staged = profiles['build'](root,day,stage=True,extra_board=newer)
    assert staged['fixtures'][day+'|net-1']['ids']==[None,'maiko']
    assert staged['linkConflicts'][day+'|net-1']==['victoria']
    assert both['linkConflicts'][day+'|net-1']==['victoria']
    different = dict(receipt, a='N. Milovanova', playerIds=['neighbor','maiko'])
    rejected = profiles['build'](root,day,extra_board=dict(date=day,matches=[different]))
    assert rejected['linkConflicts'][day+'|net-1']==['neighbor']
    assert 'neighbor' not in profiles['read'](root/'careers/index.json.gz')['dailyByAthlete']
print('PASS both staged Thai dates and isolation of conflicting profile histories')

short=dict(live,competition='W35 Pune 2',status='scheduled')
long=dict(live,id='lta-tennis-2',competition='W35 Pune (India)',roundCode='SF',
          matchFields={'draw':'singles'},a='Maiko Uchijima',b='Victoria Milovanova',status='scheduled')
event=dict(receipt,title='Pune 2 ITF',final=None,a=live['a'],b=live['b'],playerIds=['maiko','victoria'])
def joined(extras):
    rows=[dict(short),*extras]
    receipts=profiles['net_merge'](rows,dict(matches=[event]),day)
    profiles['reconcile_listings'](rows,receipts)
    return rows,receipts
same,details=joined([long])
assert len(same)==1 and details[0]['alternate']['roundCode']=='SF'
for change in (dict(start='2026-12-24T04:32:00+00:00'),dict(status='completed'),
               dict(b='Victoria Other'),dict(competition='W35 Pune 3'),dict(isQualifying=True)):
    assert len(joined([dict(long,**change)])[0])==2
assert len(joined([long,dict(long,id='lta-tennis-3')])[0])==3
# An absent current source must not overwrite a retained day or mark it checked.
assert 'validated:'+day not in json.loads(state[net['STATE']])
tz=net['TH']
def calendar_only(path):
    if path.startswith(('/matches/','/results/')):
        local=int(path.split('day=')[-1])
        return f'<div id="center"><span class="tab">{local}. 12. 2026</span></div>'.encode()
    raise OSError()
def no_profiles(path):
    if path==net['STATE']:
        return json.dumps({'profiles':now.isoformat()}).encode()
    raise FileNotFoundError()
seen=net['refresh'](no_profiles,now,calendar_only,lambda seconds:None)
clocks=json.loads(seen[net['STATE']])
assert all('validated:2026-12-'+str(day) in clocks for day in (21,22,23,24))
assert not any(f.startswith('dist/tennis-net/') for f in seen)
print('PASS one-to-one tournament alias, delayed results window, missing board and dated empty response')

def upcoming_test():
    requests=[]
    def board(path):
        requests.append(path)
        return calendar_only(path)
    files=net['refresh'](no_profiles,now,board,lambda _:None)
    assert sum(url.startswith('/matches/') for url in requests)==3
    assert any(s.endswith('day=25') for s in requests)
    assert len(set(requests))==len(requests)
    def read_seen(path):
        if path==net['STATE']:return files[path]
        raise FileNotFoundError()
    requests.clear()
    net['refresh'](read_seen,now+dt.timedelta(minutes=31),board,lambda _:None)
    assert sum(url.startswith('/matches/') for url in requests)==1
    def denied(path):
        requests.append(path)
        raise PermissionError()
    requests.clear()
    net['refresh'](no_profiles,now,denied,lambda _:None)
    assert len(requests)==1
upcoming_test()
print('PASS tomorrow and rotating CET schedule request budgets, cooldown and denial')

# An offline sample cannot add a match or change an identity, even on exact overlap.
preview = runpy.run_path('scripts/tennis-source-preview.py')['preview']
sample_row = dict(sourceId='1', observedAt=now.isoformat(), start='2026-12-24T11:30:00+07:00',
                  date=day, title=live['competition'], gender='women', ids=['maiko','victoria'])
sample = dict(schema='tennis-preview-v1', fixtures=[sample_row])
unchanged = json.dumps(second, sort_keys=True)
assert preview(second, sample, now)['decisions'] == {'exactOverlap': 1}
for change, reason in [
        (dict(gender='men'), 'scopeTimeOrSideReview'),
        (dict(ids=['victoria','maiko']), 'scopeTimeOrSideReview'),
        (dict(title='Another Cup'), 'scopeTimeOrSideReview'),
        (dict(ids=['maiko','other']), 'noVerifiedReference'),
        (dict(start='2026-12-23T10:15:00Z'), 'invalid'),
        (dict(start='2026-12-24T11:30:00'), 'invalid'),
        (dict(observedAt='2026-12-28T09:00:00Z'), 'invalid'),
        (dict(ids=[None, 'victoria']), 'invalid'),
        (dict(ids=['victoria','victoria']), 'invalid')]:
    result = preview(second, dict(sample,fixtures=[dict(sample_row, **change)]), now)
    assert result['decisions'] == {reason:1}, result
for other, reason in [('1','duplicateSourceId'), ('2','duplicateFixture')]:
    result = preview(second,dict(sample,fixtures=[sample_row,dict(sample_row,sourceId=other)]),now)
    assert result['decisions']=={reason:2}
assert unchanged == json.dumps(second, sort_keys=True)
print('PASS read-only future source preview, local identities, duplicates and conflicts')

# Same-event singles alone are insufficient when a family name is shared.
# Two independently scoped members must also be a retained doubles partnership.
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    def roster(key,name):
        return dict(player(key,name),id=key,gender='women',ranking=dict(rank=46,date='2026-12-21'))
    people={key:roster(key,label) for key,label in (
        ('kim1','Ann Kim'),('kim2','Bella Kim'),('li1','Cara Li'),('li2','Dana Li'))}
    url='https://www.tennisexplorer.com/doubles-team/kim1/li1/'
    team=dict(id='pair',url=url,members=['li1','kim1'],categories=['women'])
    record=dict(sourceUpdatedAt='2026-12-19T01:10:00Z',players=people,teams={'pair':team})
    fixture=dict(live,id='lta-tennis-88',a='Li / Kim',b='Unclear / Unknown')
    singles=dict(live,a='Ann Kim',b='Cara Li')
    def link(doc=record,rows=None):
        put('doubles-data/index',doc)
        put('live-tennis-daily/tennis/'+day,dict(date=day,matches=rows or [fixture,singles]))
        return build(root,day)['fixtures'].get(day+'|'+fixture['id'],{})
    linked=link()
    assert linked['ids']==['li1','kim1',None,None] and linked['previousTeams']=={'a':'pair'}
    assert not link(dict(record,sourceUpdatedAt='2026-12-24T04:40:00Z'))
    assert not link(dict(record,teams={'pair':dict(team,url=url.replace('kim1','kim2'))}))
    assert not link(dict(record,teams={'pair':dict(team,categories=['men'])}))
    assert not link(rows=[fixture,dict(singles,competition='W35 Pune 2')])
    assert not link(rows=[fixture,singles,dict(singles,id='lta-tennis-9',a='Bella Kim')])
    assert not link(rows=[dict(fixture,isQualifying=True),singles])
    assert not link(rows=[dict(fixture,netIds=['li2','kim1',None,None]),singles])
print('PASS previously verified team, ordered roster, tournament scope, conflicts and cutoff')
runpy.run_path('scripts/tennis-net-schedule-test.py')

# A dated entry list may provide a reference for a player without a profile.
# It cannot create a player ID, invent a current rank or resolve a conflict.
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    put('singles-data/women',dict(players=[player('aya','Ayana One')]))
    ix=profiles['entry_index']
    check=profiles['entry_reference']
    event=dict(name='W35 Pune - Hardcourt',main=[[55,'Ayana One','JPN'],[414,'Bea Two','ITA']])
    listing=dict(source='https://entries.ticktocktennis.com/wta',sourceDate='2026-12-15',
                 checkedAt='2026-12-16T03:30:00+07:00',events=[['2026-12-21','itf',event]])
    put('daily/entries',dict(snapshots=dict(women=listing)))
    match=dict(live,competition='W35 Pune 2',a='B. Two',b='A. One')
    book=dict(odds,a='Ayana One',b='Bea Two')
    put('live-tennis-daily/tennis/'+day,dict(date=day,matches=[match]))
    put('moviodds-daily/tennis/'+day,dict(date=day,matches=[book]))
    result=build(root,day)
    binding=result['fixtures'][day+'|'+match['id']]
    assert binding['ids']==[None,'aya'] and binding['entryReference']['ranks']==[414,55]
    names=['Bea Two','Ayana One']
    for change in (dict(gender='men'),dict(competition='W35 Tokyo'),dict(start='2026-12-25T02:30:00Z')):
        assert not check(ix(root),dict(live,**change),names)
    assert not check(ix(root),live,['B. Two','Ayana One'])
    assert not check(ix(root),live,['Bea Two','Other Name'])
    for bad in [dict(listing,checkedAt='2026-12-24T06:00:00Z'),dict(listing,events=listing['events']*2),
                dict(listing,source='https://untrusted.invalid/')]:
        put('daily/entries',dict(snapshots=dict(women=bad)))
        assert not check(ix(root),live,names)
    put('daily/entries',dict(snapshots=dict(women=listing)))
    updated=dict(listing,publishedAt='2026-12-17T01:00:00Z',checkedAt='2026-12-18T01:00:00Z',
                 events=[dict(date='2026-12-21',title='W35 Pune',players=[['Bea Two',None],['Ayana One',55]])])
    put('daily/entry-ranks',dict(schema=1,lists=dict(women=updated)))
    assert not check(ix(root),live,names)
print('PASS retained entry ranks, order, publication scope, later withdrawals and unknown identity')

with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    put('careers/index',{'players':{}})
    pub=dict(date='2026-12-14',gender='men',discipline='singles',complete=True,players={},
             source='https://www.tennisexplorer.com/ranking/atp/?date=2026-12-14')
    put('daily/rankings/2026-12-14-men-singles',pub)
    put('daily/rankings/2026-12-14-men-doubles',pub)  # mismatched draw
    partial=dict(date='2026-12-21',gender='women',discipline='doubles',provider='WTA Official',
                 positiveOnly=True,complete=False,source='https://api.wtatennis.com/tennis/players/ranked?type=rankDoubles')
    put('official-ranking-history/2026-12-21-women-doubles',partial)
    put('official-ranking-history/2026-12-28-women-doubles',dict(partial,date='2026-12-28'))
    catalog=profiles['build'](root,day)['rankCatalog']
    assert catalog['publications']=={'men-singles':['2026-12-14'],'men-doubles':[],
                                     'women-singles':[],'women-doubles':[]}
    assert catalog['official']=={'women-singles':[],'women-doubles':['2026-12-21']}
print('PASS: verified publication inventory excludes future and mismatched draws')

# A surname collision needs all four independent checks. IDs in source
# URLs are team IDs and must never be used as individual profile IDs.
def test_edition_team():
    from urllib.parse import urlencode

    previous='2026-12-23'
    people=[player('ann','Ann Kim'),player('bella','Bella Kim'),player('cara','Cara Lane')]
    entry=dict(name='W35 Pune - Hardcourt',main=[[500,'Ann Kim','KOR'],[777,'Cara Lane','USA']])
    listing=dict(source='https://entries.ticktocktennis.com/wta',sourceDate='2026-12-15',
                 checkedAt='2026-12-16T03:30:00+07:00',events=[['2026-12-21','itf',entry]])

    def fixture(n,date,a,b,p1,p2,ids,winner=None):
        title='Pune 8 ITF'
        draw='doubles' if '/' in a else 'singles'
        tournament='/live-tournament/?'+urlencode(dict(key='55' if draw=='doubles' else '56',
                                                       name=title,tour='wta-women'))
        url='https://tennisexplorer.net/live-match-detail/?'+urlencode(
            dict(id=n,tname=title,turl=tournament,p1=p1,p2=p2,dt=date))
        when=date+'T04:30:00Z'
        observation=date+('T06:30:00Z' if winner else 'T03:30:00Z')
        net=dict(date=date,source=url,id='net-'+str(n),a=a,b=b,title=title,draw=draw,
                 playerIds=ids,gender='women',start=when,tournament=tournament,
                 time='11:30',checkedAt=observation)
        if winner:
            net['final']=dict(winnerSide=winner,games=[[6,6],[3,1]],sets=[2,0])
        row=dict(live,id='lta-tennis-'+str(n),a=a,b=b,competition='W35 Pune 8',date=date,
                 start=when,checkedAt=observation,status='scheduled')
        return net,row

    old,old_row=fixture(11,previous,'Kim/ Lane','Two/ Three',500,502,[None,None],1)
    ids,ids_row=fixture(12,previous,'A. Kim','C. Lane',10,20,['ann','cara'])
    net,row=fixture(13,day,'Other/ Team','Kim/ Lane',501,500,[None,None])
    offer=dict(odds,id='mo-tennis-1-ab',a='Other/Team',b='Kim/Lane',competition='W35 Pune WD',
               source='https://moviodds.com/odds?sport=tennis',status='scheduled',checkedAt=net['checkedAt'])
    def links(prior=old,book=None):
        boards={previous:{'tennis-net':dict(matches=[prior])},
                day:{'tennis-net':dict(matches=[net]),'moviodds-daily':dict(matches=book or [
                    dict(offer,time='11:30',start=net['start'],provider='MoviOdds',supplemental=True,date=day)])}}
        scope=dict(ann='women',cara='women')
        bindings={day+'|'+row['id']:dict(title=row['competition'],gender='women',
                      a=row['a'],b=row['b'],ids=[None,None,'ann','cara'])}
        return profiles['source_member_links'](boards,bindings,scope,{},
                                              [(day,row['id'],row['competition'],net)])
    navigation,sources=links()
    assert navigation[day+'|'+offer['id']]['ids']==[None,None,'ann','cara']
    assert sources['cara'][0]['member']==1 and sources['cara'][0]['side']==2
    assert not {'winner','prices','score','rank'}.intersection(sources['cara'][0])
    assert not links(dict(old,source=old['source'].replace('p1=500','p1=509')))[0]
    assert not links(dict(old,a='Lane/ Kim'))[0]
    assert not links(dict(old,gender='men'))[0]
    assert not links(book=[offer,offer])[0]

    with tempfile.TemporaryDirectory() as temp:
        def store(key, data):
            put(key, data, Path(temp))
        store('singles-data/women',dict(players=people))
        store('live-tennis-daily/tennis/'+previous,dict(date=previous,matches=[old_row,ids_row]))
        def replay(prior=old,people_ids=ids,current=net,game=row,offers=None,roster=listing):
            store('tennis-net/'+previous,dict(date=previous,matches=[prior,people_ids]))
            store('tennis-net/'+day,dict(date=day,matches=[current]))
            store('daily/entries',dict(snapshots=dict(women=roster)))
            store('moviodds-daily/tennis/'+day,dict(date=day,matches=[offer] if offers is None else offers))
            store('live-tennis-daily/tennis/'+day,dict(date=day,matches=[game]))
            result=build(Path(temp),day)
            return result['fixtures'].get(day+'|'+game['id'],{})
        linked=replay()
        assert linked['ids']==[None,None,'ann','cara'],linked
        proof=linked['editionTeams']['b']
        assert proof['teamId']=='500' and proof['priorMatch']==old['id'] and proof['board']==offer['id']
        for case in (
            dict(prior=dict(old,final=dict(old['final'],winnerSide=2))),
            dict(prior=dict(old,source=old['source'].replace('p1=500','p1=990'))),
            dict(prior=dict(old,checkedAt=start)),
            dict(people_ids=dict(ids,playerIds=['bella','cara'])),
            dict(people_ids=dict(ids,playerIds=[None,'cara'])),
            dict(people_ids=dict(ids,checkedAt=start)),
            dict(current=dict(net,checkedAt=start)),
            dict(current=dict(net,a=net['b'],b=net['a'])),
            dict(current=dict(net,source=net['source'].replace('p2=500','p2=501'))),
            dict(current=dict(net,source=net['source'].replace('tennisexplorer.net','unknown.invalid'))),
            dict(game=dict(row,checkedAt=start)),
            dict(game=dict(row,isQualifying=True)),
            dict(game=dict(row,competition='W35 Pune 7')),
            dict(offers=[]),dict(offers=[offer,offer]),
            dict(offers=[offer,dict(offer,a=offer['b'],b=offer['a'])]),
            dict(offers=[dict(offer,checkedAt=start)]),
            dict(offers=[dict(offer,b='Lane/Kim')]),
            dict(offers=[dict(offer,competition='W35 Pune MD')]),
            dict(roster=dict(listing,checkedAt=start)),
            dict(roster=dict(listing,events=[['2026-12-21','itf',
                 dict(entry,main=entry['main']+[[700,'Bella Kim','USA']])]])),
        ):
            assert 'editionTeams' not in replay(**case),case
        receipt = profiles['team_receipts']
        directory = dict(fixtures={day+'|'+row['id']:linked})
        saved = receipt(directory,day,{})
        assert saved['receipts'][row['id']]['b']==proof
        assert receipt(directory,day,saved) is saved
        assert receipt({},day,saved) is saved
        assert receipt(directory,day,None)==saved
        assert receipt(directory,'2026-12-25',{})=={}
        delayed = dict(net,firstStart=net['start'],start=day+'T05:00:00Z',time='12:00')
        assert 'editionTeams' not in replay(current=delayed)
        store('tennis-net/'+day+'-edition-teams',saved)
        late='2026-12-24T12:05:00Z'
        later=dict(current=dict(net,checkedAt=late),game=dict(row,status='live',checkedAt=late),
                   roster=dict(listing,checkedAt=late),
                   prior=dict(old,checkedAt=late),people_ids=dict(ids,checkedAt=late),
                   offers=[dict(offer,status='live',checkedAt=late)])
        restored=replay(**later)
        assert restored['ids']==linked['ids'] and restored['editionTeams']==linked['editionTeams']
        shifted = dict(later,current=dict(delayed,checkedAt=late))
        for live_start in (net['start'],delayed['start']):
            result = replay(**dict(shifted,game=dict(later['game'],start=live_start)))
            assert result['start']==delayed['start'] and result['firstStart']==net['start']
            assert result['ids']==linked['ids'] and result['editionTeams']==linked['editionTeams']
        for patch in (dict(firstStart=day+'T04:25:00Z'), dict(start=day+'T03:00:00Z'),
                      dict(start=day+'T19:00:00Z'), dict(notice='cancelled'),
                      dict(source=net['source'].replace('p2=500','p2=509')),
                      dict(a=net['b'],b=net['a'])):
            assert 'editionTeams' not in replay(**dict(shifted,current=dict(shifted['current'],**patch))),patch
        assert 'editionTeams' not in replay(**dict(shifted,offers=[]))
        for update in (dict(game=dict(row,checkedAt=late,a='Wrong/ Other')),
                       dict(roster=dict(listing,sourceDate='2026-12-14')),
                       dict(roster=dict(listing,events=[['2026-12-21','itf',
                           dict(entry,main=entry['main']+[[700,'Bella Kim','USA']])]])),
                       dict(prior=dict(old,checkedAt=late,source=old['source'].replace('p1=500','p1=700'))),
                       dict(prior=dict(old,checkedAt=late,final=dict(old['final'],winnerSide=2))),
                       dict(people_ids=dict(ids,checkedAt=late,playerIds=['bella','cara'])),
                       dict(current=dict(net,checkedAt=late,start='2026-12-24T04:55:00Z')),
                       dict(offers=[dict(offer,checkedAt=late,start='2026-12-24T05:00:00Z')]),
                       dict(offers=[dict(offer,checkedAt=late,b='Lane/Kim')]),
                       dict(offers=[])):
            assert 'editionTeams' not in replay(**{**later,**update}),update
        corrupted=json.loads(json.dumps(saved))
        corrupted['receipts'][row['id']]['b']['memberIds'][0]='bella'
        assert receipt(directory,day,corrupted) is corrupted
        store('tennis-net/'+day+'-edition-teams',corrupted)
        assert 'editionTeams' not in replay(**later)
    # A qualifier may not have a main-draw singles ID. Require verified
    # directory evidence, a unique family and three same-team wins.
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        (root/'sports-country-codes.js').write_text('window.RallybookSportsCountryCodes={"kor":"KR"};')
        person=dict(people[0],id='verified',country='KR',gender='women')
        stamp=listing['checkedAt']
        store('singles-data/women',dict(players=[person,people[2]]))
        store('ranking-bios',{person['url']:dict(person,tour='women')})
        store('doubles-data/index',dict(players={'verified':person},sourceUpdatedAt=stamp))
        qual=dict(entry,main=entry['main'][1:],qual=[['','Ann Kim','KOR']])
        def roster(evt):
            return dict(listing,events=[['2026-12-21','itf',evt]])
        unseeded=roster(qual)
        only_partner=dict(ids,a='B. Park',playerIds=['park','cara'])
        store('live-tennis-daily/tennis/'+previous,
              dict(date=previous,matches=[old_row,dict(ids_row,a='B. Park')]))
        args=dict(people_ids=only_partner,roster=unseeded)
        for n in (21,22):
            assert 'editionTeams' not in replay(**args)
            date='2026-12-'+str(n)
            prior,_=fixture(n,date,'Kim/ Lane','Pair/ Opponent'+str(n),500,n,[None,None],1)
            store('tennis-net/'+date,dict(date=date,matches=[prior]))
        linked=replay(**args)
        assert linked['ids']==[None,None,'ann','cara'],linked
        proof=linked['editionTeams']['b']
        assert proof['qualifier']['member']=='ann' and len(proof['qualifier']['priorWins'])==2
        assert proof['singles']==[ids['id']]
        for change in (dict(qual,qual=[['','Ann Kim','USA']]),dict(qual,withdrawn=qual['qual']),
                       dict(qual,qual=qual['qual']+[['','Bur Kim','KOR']])):
            assert 'editionTeams' not in replay(people_ids=only_partner,roster=roster(change))
        store('singles-data/women',dict(players=people))
        assert 'editionTeams' not in replay(**args)
        store('singles-data/women',dict(players=[person,people[2]]))
        saved=receipt(dict(fixtures={day+'|'+row['id']:linked}),day,{})
        store('tennis-net/'+day+'-edition-teams',saved)
        assert replay(**{**args,'game':dict(row,status='live',checkedAt=late)})['editionTeams']['b']==proof
        store('ranking-bios',{person['url']:dict(person,tour='women',birthDate='1990-01-01')})
        assert 'editionTeams' not in replay(**args)
    print('PASS unranked qualifier identity, three distinct wins, nationality, withdrawal, collision, DOB, replay')
    print('PASS durable edition IDs, original timestamps, conflict and tamper rejection')
    print('PASS pre-match draw IDs, prior win, singles paths, unique entry roster, ordered sides and timestamps')

test_edition_team()


def test_profile_heading():
    from collections import defaultdict
    key=profiles['name_key']
    def expand(names=None, **patch):
        people={'one':dict(dict(displayName='Example Rina',name='Example R.',gender='women',
                       country='JP',birthDate='2000-03-12',source='https://tennisexplorer.net/player/one/',
                       checkedAt='2026-12-24T00:00:00Z'),**patch)}
        names=dict(names or {})
        profiles['expand_profile_names'](people,{'one':'women'},names,{key('Rina Example')},
            defaultdict(set),{'one':{('example','r')}},{'one':{'2000-03-12'}},{'one':'JP'},'2026-12-24')
        return names
    assert expand()=={key('Rina Example'):'one'}
    assert expand({key('Rina Example'):'another'})=={key('Rina Example'):None}
    for change in [dict(displayName='Example Nina'),dict(displayName='Rina Else'),
                   dict(countryConflict=True),dict(country='KR'),dict(gender='men'),dict(birthDate='2000-03-13'),
                   dict(source='https://tennisexplorer.net/player/two/'),dict(checkedAt='2027-01-01T00:00:00Z')]:
        assert not expand(**change)
    print('PASS exact profile URL, full name, collisions, date of birth, country, tour and publication date')

test_profile_heading()

# Navigation-only links. Rebuild against the current edition and the original
# ordered roster. A stale label or a different opponent must leave a gap.
with tempfile.TemporaryDirectory() as temp:
    from copy import deepcopy
    from urllib.parse import urlencode
    root=Path(temp)
    entry=dict(source='https://entries.ticktocktennis.com/atp',sourceDate='2026-12-15',
               checkedAt='2026-12-16T00:00:00Z',events=[['2026-12-21','itf',
               {'name':'M15 Example - Claycourt','main':[[333,'Nicholas Smith','USA']]}]])
    put('daily/entries',dict(snapshots=dict(men=entry)))
    anchor=dict(day='2026-12-01',id='te-123',opponent='older',listingEvent='Old',historyEvent='Old Event')
    athlete=dict(slug='smith',archiveId=5,name='Nick Smith',country='US',nation='USA',
                 registration='Nicholas Smith',schedule='N. Smith',listing='Nicholas Smith',anchor=anchor)
    rule=dict(week='2026-12-21',event='M15 Example',edition='3',draw='singles',tournament='77',
              participant='1234',players=[athlete])
    person=dict(id=5,name='Nick Smith',gender='men',birthDate='1996-04-23',country='US',
                url='https://www.tennisexplorer.com/player/smith/')
    put('daily/dates/'+anchor['day'],dict(date=anchor['day'],players={'player/smith':person,
        'player/older':dict(name='Peter Older')},events={'event':dict(title='Old Event')},
        matches=[['te-123','15:00','event','player/older','player/smith','completed',1,'',None,None,'singles',
                  None,None,None,None,'men']]))
    put('tennis-net/history-s',{'smith':{'/match-detail/?id=123':dict(date=anchor['day'],draw='singles',
        event='Old Event',a='Older P.',b='Smith N.')}})
    def offer(d,i,opponent,title):
        start=d+'T08:00:00Z'
        return dict(id=f'mo-tennis-{i}-aabb',date=d,sourceMatchId=str(i),source='https://moviodds.com/odds?sport=tennis',
                    checkedAt=start,time='15:00',start=start,competition=title,a='Nicholas Smith',b=opponent,
                    provider='MoviOdds',supplemental=True,
                    sourceSignature=dict(home='Nicholas Smith',away=opponent,league=title,kickoffUtc=start))
    boards={anchor['day']:{'moviodds-daily':{'matches':[offer(anchor['day'],1,'Peter Older','Old')]}}}
    directory=dict(fixtures={},sourceMembers={},byId={'smith':'men'},byName={})
    for n,family in enumerate(['Brown','Gold','Green','Black'],22):
        d=f'2026-12-{n}'
        event='Example 3 ITF'
        tournament='/live-tournament/?'+urlencode(dict(key=77,tour='atp-men',name=event))
        source='https://tennisexplorer.net/live-match-detail/?'+urlencode(dict(id=n,p1=1234,p2=n,dt=d,tname=event,turl=tournament))
        base=dict(date=d,start=d+'T06:00:00Z',time='13:00',a='N. Smith',b='J. '+family,
                  gender='men',checkedAt=d+'T09:00:00Z')
        m=dict(base,provider='LiveTennisAPI',competition='M15 Example 3',id='lta-tennis-'+str(n),
               isQualifying=False,roundCode='SF' if n==25 else 'QF')
        raw=dict(base,id='net-'+str(n),draw='singles',title=event,source=source,tournament=tournament,
                 playerIds=[None,family.lower()],final={'winnerSide':1} if n<25 else None)
        listing=offer(d,n,'James '+family,'M15 Example')
        boards[d]={'live-tennis-daily':{'matches':[m]},'moviodds-daily':{'matches':[listing]},'tennis-net':{'matches':[raw]}}
        for field,r in [('fixtures',m),('sourceMembers',listing)]:
            directory[field][d+'|'+r['id']]=dict(date=d,title=r['competition'],gender='men',
                a=r['a'],b=r['b'],start=r['start'],ids=[None,family.lower()])
    def replay(docs=boards,person_record=person,config=rule,idx=directory,as_of=d):
        return profiles['reviewed_profile_links'](root,docs,idx,{'smith':person_record},as_of,[config])
    before=deepcopy(directory)
    links,byathlete=replay()
    assert len(links)==len(byathlete['smith'])==2 and directory==before
    assert all(v['ids']==['smith',None] for v in links.values())
    assert all(v['profileOnly'] and 'score' not in v and 'winner' not in v for v in byathlete['smith'])
    check=profiles['daily_profile_check']([m,listing],dict(directory,reviewedMembers=links))
    assert (check['linked'],check['positions'],check['reviewed'])==(4,4,2)
    assert len(profiles['daily_profile_check']([m,listing],dict(directory,reviewedMembers={}))['missing'])==2
    assert profiles['daily_profile_check']([m,m],directory)['excluded']==2
    assert not replay(as_of='2026-12-22')[0]
    for patch in [dict(birthDate='1996-04-24'),dict(country='GB'),dict(gender='women'),dict(countryConflict=True)]:
        assert not replay(person_record=dict(person,**patch))[0]
    for patch in [dict(week='2026-12-28'),dict(edition='4'),dict(tournament='76'),dict(participant='1235')]:
        assert not replay(config=dict(rule,**patch))[0]
    for source,patch in [('tennis-net',dict(a='J. Black',b='N. Smith')),('tennis-net',dict(notice='cancelled')),
                         ('live-tennis-daily',dict(gender='women')),('moviodds-daily',dict(sourceSignature={})),
                         ('moviodds-daily',dict(competition='M25 Example'))]:
        docs=deepcopy(boards)
        docs[d][source]['matches'][0].update(patch)
        assert not replay(docs)[0]
    clash=deepcopy(directory)
    clash['sourceMembers'][d+'|'+listing['id']]['ids'][1]='different-person'
    assert not replay(idx=clash)[0]
    assert not profiles['reviewed_profile_links'](root,boards,directory,{'smith':person},d,[rule,rule])[0]
    bad=deepcopy(boards)
    bad['2026-12-23']['tennis-net']['matches'][0]['final']['winnerSide']=2
    assert not replay(bad)[0]
    conflict=deepcopy(boards)
    conflict[d]['moviodds-daily']['matches'].append(listing)
    assert not replay(conflict)[0]
    print('PASS scoped alias, registration and history, three prior wins, side, provider, country, date, duplicates, daily checks')

    # A Sunday final crosses into Monday. The alias belongs to that match,
    # not every later edition in the same city with the same opponent.
    sunday,monday='2026-12-27','2026-12-28'
    carry=deepcopy(boards)
    carry.pop(d)
    idx=deepcopy(directory)
    for date in (sunday,monday):
        moved_start=date+'T08:00:00Z'
        moved=dict(raw,date=date,start=moved_start,time='15:00',checkedAt=date+'T07:30:00Z',
                   source=raw['source'].replace(d,date),playerIds=['smith','black'])
        carry[date]={'tennis-net':{'matches':[moved]}}
    final=dict(m,date=monday,start=moved_start,time='15:00',checkedAt=moved['checkedAt'],roundCode='F')
    quote=offer(monday,28,'James Black','M15 Example')
    carry[monday].update({'live-tennis-daily':{'matches':[final]},'moviodds-daily':{'matches':[quote]}})
    for field,r in [('fixtures',final),('sourceMembers',quote)]:
        idx[field][monday+'|'+r['id']]=dict(date=monday,title=r['competition'],gender='men',
            a=r['a'],b=r['b'],start=moved_start,ids=[None,'black'])
    def delayed(docs=carry):
        return replay(docs,idx=idx,as_of=monday)[0]
    renewed=delayed()
    assert set(renewed)=={monday+'|'+r['id'] for r in (final,quote)}
    assert all(v['ids']==['smith',None] and v['rescheduledFrom']==sunday and
               v['priorRounds']==['net-22','net-23','net-24'] for v in renewed.values())
    for affected_day,source,patch in [
            (sunday,'tennis-net',dict(final={'winnerSide':1})),
            (monday,'tennis-net',dict(source=moved['source'].replace('p2=25','p2=29'))),
            (monday,'tennis-net',dict(playerIds=['black','smith'])),
            (monday,'tennis-net',dict(checkedAt=sunday+'T07:00:00Z')),
            (monday,'live-tennis-daily',dict(roundCode='QF')),
            (monday,'live-tennis-daily',dict(start=monday+'T08:30:00Z'))]:
        changed=deepcopy(carry)
        changed[affected_day][source]['matches'][0].update(patch)
        assert not delayed(changed)
    duplicate=deepcopy(carry)
    duplicate[monday]['tennis-net']['matches'].append(dict(moved,id='net-26'))
    assert not delayed(duplicate)
    print('PASS reviewed final rescheduled into next week, ordered participants, dates, duplicates and conflicts')

    # Tournament names and local keys can recur the following Monday.
    # Keep the prior prize and court on the moved match alone.
    for date in (sunday,monday):
        carry[date]['tennis-net'].update(provider='TennisExplorer.net',date=date)
    award=dict(prize=15000,currency='USD',surface='clay',source='https://tennisexplorer.net'+tournament,
               verifiedOn='2026-12-26')
    carry[sunday]['tennis-net']['venues']={tournament:award}
    def retained(docs):
        tomorrow=docs[monday]['tennis-net']
        moves=profiles['rescheduled_matches'](docs)
        receipts=profiles['net_merge']([dict(final)],tomorrow,monday,moves)
        profiles['attach_delayed_venues'](docs,moves,monday,receipts)
        assert 'retainedVenue' not in tomorrow['matches'][0]
        return receipts[0].get('retainedVenue') if receipts else None
    assert retained(carry)==dict(award,retainedFrom=sunday)
    assert not carry[monday]['tennis-net'].get('venues')
    for patch in [dict(source='https://example.org/'),dict(prize=0),dict(surface='unknown'),dict(currency=None),
                  dict(verifiedOn='2026-12-20'),dict(verifiedOn='2026-12-28'),dict(verifiedOn='invalid')]:
        changed=deepcopy(carry)
        changed[sunday]['tennis-net']['venues'][tournament].update(patch)
        assert not retained(changed)
    for patch in [dict(country='CA'),dict(playerIds=['black','smith']),
                  dict(source=moved['source'].replace('p2=25','p2=29'))]:
        changed=deepcopy(carry)
        changed[monday]['tennis-net']['matches'][0].update(patch)
        assert not retained(changed)
    changed=deepcopy(carry)
    changed[monday]['tennis-net']['venues']={tournament:dict(award,prize=30000)}
    assert not retained(changed)
    print('PASS rescheduled prize and surface, original verification date, collisions and current venue precedence')


def test_historical_navigation():
    """Archived identities survive an empty base without becoming score evidence."""
    from copy import deepcopy
    from urllib.parse import urlencode

    week = '2026-12-21'
    title = 'Example 3 ITF'
    url = '/live-tournament/?'+urlencode(dict(key=81,tour='wta-women',name=title))
    team = dict(label='Kim/ Lane',players=[['kim','k','Ann Kim'],['lane','l','Cara Lane']],
                archiveTeam='pair',anchor='net-10')
    rules = {'81':dict(week=week,event='W35 Example 3',draw='doubles',participants={'15':team})}
    db = dict(teams={'pair':dict(members=['l','k'])},players={
        pid:dict(id=pid,name=name,gender='women',url='https://www.tennisexplorer.com/player/'+slug+'/')
        for slug,pid,name in team['players']})
    validate = profiles['checked_draw_players']
    assert validate(rules,db,[],{})=={('81','15'):team}
    official = dict(id='w',name='Jane Example',birthDate='2000-04-04',url='https://www.wtatennis.com/players/123/')
    rule = {'2':dict(draw='singles',event='W35 Example',participants={'1':dict(label='J. Example',
                  players=[['wta-123','w','Jane Example']])})}
    bios = {official['url']:dict(official,tour='women')}
    assert validate(rule,{},[official],bios)
    assert not validate(rule,{},[dict(official,birthDate='2000-04-05')],bios)
    assert not validate(rule,{},[official,official],bios)
    reordered = deepcopy(rules)
    reordered['81']['participants']['15']['players'].reverse()
    assert not validate(reordered,db,[],{})
    wrong=deepcopy(db)
    wrong['players']['k']['gender']='men'
    assert not validate(rules,wrong,[],{})
    wrong=deepcopy(db)
    wrong['teams']['pair']['members']=['l','z']
    assert not validate(rules,wrong,[],{})

    doc, scheduled = {}, {}
    for n,d in enumerate(['2026-12-22','2026-12-25'],10):
        src='https://tennisexplorer.net/live-match-detail/?'+urlencode(
            dict(id=n,p1=15,p2=n+60,dt=d,tname=title,turl=url))
        raw=dict(id='net-'+str(n),date=d,title=title,tournament=url,source=src,draw='doubles',
                 gender='women',a='Kim/ Lane',b='One/ Two' if n==10 else 'Other/ Team',
                 time='15:00',start=d+'T08:00:00Z',checkedAt=d+'T06:00:00Z',playerIds=[None,None])
        doc[d]={'tennis-net':dict(matches=[raw])}
        scheduled[d,raw['id']]=dict(raw,provider='TennisExplorer.net',competition=title)
    def replay(docs=doc,config=rules,date='2026-12-26',base=None):
        directory=dict(fixtures=base or {},sourceMembers={},reviewedMembers={},
                       byId={'kim':'women','lane':'women'},cards={'kim':dict(name='Ann Kim'),'lane':dict(name='Cara Lane')})
        reverse={}
        profiles['historical_profile_links'](docs,scheduled,directory,reverse,config,validate(config,db,[],{}),date)
        return directory,reverse
    key=d+'|net-11'
    directory,reverse=replay()
    assert directory['reviewedMembers'][key]['ids']==['kim','lane',None,None]
    assert profiles['audit_profile_links'](directory,{}, {},reverse)['reviewedMembers']==4
    assert reverse['lane'][-1]['member']==1 and reverse['lane'][-1]['profileOnly']
    assert not any(k in reverse['lane'][-1] for k in ('score','winner','rank','odds'))
    assert key not in replay(date=d)[0]['reviewedMembers']
    assert key not in replay(config={'81':dict(rules['81'],week='2026-12-14')})[0]['reviewedMembers']
    for patch in (dict(a='Lane/ Kim'),dict(notice='cancelled'),dict(gender='men'),
                  dict(source=src.replace('p1=15','p1=30')),dict(start=d+'T20:00:00Z')):
        changed=deepcopy(doc)
        changed[d]['tennis-net']['matches'][0].update(patch)
        assert key not in replay(docs=changed)[0]['reviewedMembers']
    changed=deepcopy(doc)
    changed[d]['tennis-net']['matches']*=2
    assert key not in replay(docs=changed)[0]['reviewedMembers']
    clash=dict(directory['reviewedMembers'][key],ids=['lane',None,None,None])
    assert key not in replay(base={key:clash})[0]['reviewedMembers']
    # No reviewed crosswalk required if an independent later appearance already
    # has an exact participant URL, team ID and fully verified partner receipt.
    base={key:dict(directory['reviewedMembers'][key],editionTeams={'a':{'teamId':'15'}})}
    assert '2026-12-22|net-10' in replay(config={},base=base)[0]['reviewedMembers']
    assert not replay(config={},base={key:dict(base[key],editionTeams={})})[0]['reviewedMembers']
    print('PASS historical links, date boundary, prior/cross-day team evidence, reversed partners, duplicate and conflict checks')


test_historical_navigation()

# Navigation hints stay independent of Rallybook's identity, history and rank data.
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    missing = dict(live, a='Rhea Arora / M. Uchijima', b='Akansha Ghosh / Amodini Naik')
    tomorrow = dict(live, date='2026-12-25', id='lta-tennis-2', a='Rhea Arora', b='Future Player')
    put('live-tennis-daily/tennis/'+day, dict(date=day, matches=[missing]))
    put('live-tennis-daily/tennis/'+tomorrow['date'], dict(date=tomorrow['date'], matches=[tomorrow]))
    put('singles-data/women', dict(players=[player('ghosh','Akansha Ghosh')]))
    result = profiles['build'](root,day,check_profiles=True)
    key = 'women|arora rhea'
    assert set(result['explorerQueue']) == {key,'women|amodini naik','women|future player'}
    hit = dict(name='Arora Rhea', url='arora-7091a', type='p', sex='woman')
    today = now.date()
    def lookup(*hits):
        return net['search_player'](json.dumps(dict(links=hits)),key,today)
    assert not lookup() and not lookup(hit,hit)
    for change in (dict(url='../x'),dict(type='t'),dict(sex='man'),dict(name='Arora R.'),
                   dict(name='Arora Rhea Devi'),dict(url='//example.com')):
        assert not lookup(dict(hit,**change))
    stored = root/'tennis-net/player-links.json'
    stored.parent.mkdir(exist_ok=True)
    qualified = dict(hit, name='Arora Rhea (2001)', last=True)
    for label in ('Arora Rhea (2099)', 'Arora Rhea (01)', 'Arora Rhea (2001) (2002)',
                  'Arora Rhea (2001) Other', 'Arora Ray (2001)', 'Arora R. (2001)'):
        assert not lookup(dict(qualified, name=label))
    assert not lookup(dict(qualified, last=False)) and not lookup(qualified, hit)
    search_receipt = lookup(qualified)
    assert search_receipt['name'] == qualified['name']
    stored.write_text(json.dumps({key:search_receipt}))
    def hint(*players):
        put('singles-data/women',dict(players=players))
        return profiles['build'](root,day,check_profiles=True)
    registered = player(hit['url'],'Arora R.')
    assert not hint()['explorerLinks']
    assert not hint(dict(registered, birthDate='2002-01-01'))['explorerLinks']
    assert not hint(dict(registered, name='Arora K.'))['explorerLinks']
    assert not hint(dict(registered, name='Arora Ray'))['explorerLinks']
    assert not hint(registered, player('second','Arora R.'))['explorerLinks']
    for date in (None, '2001-01-01'):
        projected = hint(dict(registered,birthDate=date))
        assert projected['explorerLinks'] == {key:hit['url']}
        assert 'arora rhea' not in projected['byName'] and hit['url'] not in projected['cards']
        assert all(hit['url'] not in row['ids'] for row in projected['fixtures'].values())
    for patch in (dict(gender='men'),dict(birthDate='2003-05-09'),dict(countryConflict=True),
                  dict(displayName='Arora Rita')):
        person = dict(source='https://tennisexplorer.net/player/arora-7091a/', name='Arora R.',
                      checkedAt=now.isoformat(), **patch)
        put('tennis-net/profiles',{hit['url']:person})
        assert not hint(registered)['explorerLinks']
    (root/'tennis-net/profiles.json.gz').unlink()
    assert not hint(registered, player('internal','Rhea Arora'))['explorerLinks']
    put('singles-data/women', dict(players=[player('ghosh','Akansha Ghosh')]))
    print('PASS qualified search hits retain source year, reject collisions, preserve internal precedence and never bind rankings')
    stored.write_text(json.dumps({key:lookup(hit)}))
    cached = profiles['build'](root,day,check_profiles=True)
    assert cached['explorerLinks']=={key:hit['url']} and key not in cached['explorerQueue']
    for field in ('byId','byName','fixtures','cards','profileChecks'):
        assert cached[field]==result[field]
    assert not profiles['explorer_links']({key:lookup(hit)},today+dt.timedelta(days=30))
    put('singles-data/women',dict(players=[player('local','Rhea Arora')]))
    rebound=profiles['build'](root,day,check_profiles=True)
    assert not rebound['explorerLinks'] and key not in rebound['explorerQueue']
    assert rebound['byName']['arora rhea']=='local'
    for n in (1, 7, 8):
        date = (today-dt.timedelta(days=n)).isoformat()
        old = dict(live, date=date, start=date+'T04:30:00Z', id=f'lta-tennis-{100+n}',
                   a='Prior Player '+('A'*n+'BC'), b='Amodini Naik')
        put('live-tennis-daily/tennis/'+date, dict(date=date, matches=[old]))
    backlog = profiles['build'](root,day,check_profiles=True)
    order = list(backlog['explorerQueue'].values())
    assert order[:len(rebound['explorerQueue'])] == list(rebound['explorerQueue'].values())
    assert order[-2:] == ['Prior Player ABC','Prior Player AAAAAAABC']
    assert len(order)==len(rebound['explorerQueue'])+2 and order.count('Amodini Naik')==1
print('PASS external name searches, tour, uniqueness, expiry and Rallybook precedence')

def check_link_budget():
    queue = {'women|'+profiles['name_key']('Name '+letter*2):'Name '+letter*2 for letter in 'abcdef'}
    cards = {'test-'+str(i):dict(ranks={}) for i in range(15)}
    directory = dict(cards=cards, byId={k:'women' for k in cards}, explorerQueue=queue,
                     fixtures={k:dict(date=day,ids=[k,None]) for k in cards})
    calls, claims = [], []
    def claim(k,h):
        claims.append((k,h))
        return len(claims)>1
    def unavailable(url):
        calls.append(url)
        raise OSError()
    with mock_patch.dict(net['names'],build=lambda *a,**kw:directory):
        net['refresh_profiles'](absent,now,unavailable,lambda _:None,claim,{})
        assert len(calls)==12 and sum(u.startswith(net['SEARCH']) for u in calls)==4
        assert calls[0].endswith('Name%20bb&t=p&all=1') and claims[0][1]==24
        calls.clear()
        def deny(url):
            calls.append(url)
            raise PermissionError()
        net['refresh_profiles'](absent,now,deny,lambda _:None,claim,{})
        assert len(calls)==1
check_link_budget()
print('PASS 4 searches within 12 total calls, cooldown and denial')

def check_rescheduled_match():
    original = dict(receipt, final=None, tournament='/live-tournament/?key=42')
    new = dict(original, date='2026-12-25', start='2026-12-25T04:30:00Z',
               checkedAt='2026-12-24T17:00:00+07:00')
    def moves(old=original,**changes):
        boards = {r['date']:{'tennis-net':dict(matches=[r])} for r in (old,dict(new,**changes))}
        return profiles['rescheduled_matches'](boards)
    board = dict(matches=[original])
    row = dict(live,status='unconfirmed')
    item = profiles['net_merge']([row],board,day,moves())[0]
    assert row['status']=='postponed' and item['movedTo']['date']==new['date'] and item['prices'] is None
    assert row['a']==live['a'] and row['b']==live['b'] and 'movedTo' not in original
    assert not moves(old=receipt)
    for change in (dict(checkedAt=original['checkedAt']),dict(playerIds=[None,None]),
                   dict(tournament='/live-tournament/?key=43'),dict(time='16:30'),
                   dict(a='Another Player'),dict(source='https://example.test/')):
        assert not moves(**change)
check_rescheduled_match()
print('PASS Thai-day reschedule evidence and original fixture isolation')


def check_upcoming_profiles():
    full = 'Aya Marie De Silva'
    expected = dict(name='De Silva A.', country='IND')
    source = 'https://moviodds.com/odds?sport=tennis'
    opening = dict(live, a=full, b='Local Player')
    quote = dict(odds, a=full, b='Other Player', source=source, competition='UTR Pro Test Women',
                 gender='', id='mo-tennis-12-a', time='11:30', checkedAt=start)
    key = profiles['name_key'](full)
    match = profiles['profile_initial_matches']
    assert match(expected['name'],'De Silva Aya Marie')
    for wrong in ['Silva Aya Marie', 'De Silva Bea', 'De Silva A.', 'De Wolf Aya']:
        assert not match(expected['name'],wrong)
    scope = profiles['explorer_tour']
    assert scope(quote,{})=='women' and not scope(quote,dict(gender='men'))
    assert not scope(dict(quote,competition='UTR Pro Test'),{})
    assert scope(dict(quote,competition='UTR Pro Test'),dict(gender='men'))=='men'
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        def save(key, data):
            put(key, data, root)
        save('singles-data/women',dict(players=[dict(player('silva',expected['name']),country='IND')]))
        save('live-tennis-daily/tennis/'+day,dict(date=day,matches=[opening]))
        save('moviodds-daily/tennis/'+day,dict(date=day,matches=[quote]))
        save('careers/index',dict(players={}))
        before = profiles['build'](root,day,check_profiles=True)
        assert key not in before['byName'] and 'silva' in before['probes']
        assert 'women|'+key in before['explorerQueue']
        raw=b'<table class="plDetail"><tr><td><h3>De Silva Aya Marie</h3><div class="date">Age: 25 (1. 1. 2001)</div><div class="date">Sex: woman</div><div class="date">Country: India</div></td></tr></table>'
        person,_=net['profile'](raw,'silva',expected,'women',now)
        assert person['country']=='IN'
        save('tennis-net/profiles',{'silva':person})
        after = profiles['build'](root,day,stage=True,check_profiles=True)
        assert after['byName'][key]=='silva' and 'women|'+key not in after['explorerQueue']
        assert after['fixtures'][day+'|'+opening['id']]['ids']==['silva',None]
        assert after['sourceMembers'][day+'|'+quote['id']]['ids']==['silva',None]
        assert after['linkAudit']['fixtures']==after['linkAudit']['sourceMembers']==1
        save('tennis-net/profiles',{'silva':dict(person,country='US')})
        conflict = profiles['build'](root,day)
        assert key not in conflict['byName'] and not conflict['fixtures']
    print('PASS multi-part verified profile expansion, local history and scoped UTR searches')


check_upcoming_profiles()


def test_prior_winners():
    import hashlib
    day = '2026-12-28'
    start = day+'T03:00:00+00:00'
    sig = dict(home='Example One',away='Example Two',league='M25 Example',kickoffUtc=start)
    digest = hashlib.sha256(json.dumps(sig,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
    m = dict(id='mo-tennis-12-'+digest,sourceMatchId='12',a=sig['home'],b=sig['away'],competition=sig['league'],
             sourceSignature=sig,provider='MoviOdds',source='https://moviodds.com/odds?sport=tennis',
             supplemental=True,start=start,date=day,time='10:00',checkedAt=day+'T03:04:00Z',priceInfo=dict(checkedAt=start))
    a = dict(matchId=m['id'],sourceMatchId='12',a=m['a'],b=m['b'],source=m['source'],provider='MoviOdds',
             bookmaker='bet365',phase='source_display',market='moneyline',unit='winner',period='match',line='',
             observationBasis='market_polled_at',timezone='UTC',quotedAt=day+'T02:30:00Z',checkedAt=day+'T02:50:00Z',
             downloadedAt=day+'T02:51:00Z',selection='A',sourceSelectionId='91',price=1.75)
    b = dict(a,selection='B',sourceSelectionId='92',price=2.25)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        def project(rows,listing=m,fixtures=()):
            board = dict(sport='tennis',date=day,matches=[listing])
            put('moviodds-daily/tennis/'+day,board,root)
            put('odds-history/tennis/'+day,dict(sport='tennis',date=day,records=rows),root)
            profiles['stage_prior_winners'](root,day,board,fixtures)
            assert 'priorWinner' not in listing
            return profiles['read'](root/'moviodds-daily/tennis'/(day+'.json.gz'))['matches'][0].get('priorWinner')
        result = project([b,a])
        assert [v['price'] for v in result['sides']]==[1.75,2.25] and result['checkedAt']==a['checkedAt']
        assert project([a,b],dict(m,priceInfo=None))==result
        assert not project([a,b],dict(m,priceInfo=dict(checkedAt=a['checkedAt'])))
        draw = dict(m,provider='LiveTennisAPI',isQualifying=True,retained=True,
                    checkedAt=day+'T02:52:00Z',a=m['b'],b=m['a'])
        update = day+'T02:55:00Z'
        newer = [dict(r,checkedAt=update,downloadedAt=update) for r in [a,b]]
        price = dict(m,priceInfo=dict(checkedAt=update))
        assert project([a,b]+newer,price,[draw]) == result
        assert not project([a,b]+newer,price,[dict(draw,a='Different Player')])
        assert not project(newer,price,[draw])
        assert not project([a,b],dict(m,sourceSignature=dict(sig,league='Other')))
        assert not project([a,b,dict(b,price=3.5)])
        for patch in [dict(period='match-inplay'), dict(sourceSelectionId='91'),dict(price=0),
                      dict(a=b['b'],b=b['a']),dict(sourceMatchId='42'),dict(bookmaker='elsewhere'),
                      dict(quotedAt=day+'T02:33:00Z'),dict(downloadedAt=start),dict(checkedAt=day+'T02:49:00Z'),
                      dict(timezone=None),dict(source='https://example.test'), dict(phase='inplay')]:
            assert not project([a,dict(b,**patch)])
    print('PASS retained bet365 paired pre-start quotes, exact signature, phase, ordered sides and clock')
test_prior_winners()


def test_rolling_singles():
    # Isolated publication. It must never provide a missing identity.
    week = '2026-12-21'
    base = 'https://www.tennisexplorer.com/player/'
    url = base + 'john/'
    rows = {base+'fixture-'+str(i)+'/':[i,'Test Player'] for i in range(1,750)}
    rows[url] = [911, 'Smith John']
    packet = dict(date=week,players=rows)
    identity = dict(by_id={'john':'men'},labels={'john':{'john smith':'John Smith'}},
                    flags={'john':'DE'},births={'john':{'2001-01-01'}},people={})
    def join(p=packet,**change):
        return list(profiles['rolling_men_singles']({'men':p},day,**{**identity,**change}))
    def item(value):
        return dict(packet,players={**rows,url:value})
    assert join()==[('john',911,week,None)]
    assert join(item([911,'Smith John',17,'GER']))==[('john',911,week,17)]
    assert join(item([911,'Smith John',0,'DEU']))==[('john',911,week,0)]
    for invalid in [None, {},dict(packet,gender='women'),dict(packet,discipline='doubles'),
                    dict(packet,date='2026-12-14'),dict(packet,date='2026-12-28'),
                    dict(packet,players={url:rows[url]}),
                    dict(packet,players={**rows,base+'fixture-1/':[2,'Test Player']})]:
        assert not join(invalid)
    for invalid in [[True,'Smith John'],[0,'Smith John'],[10001,'Smith John'],
                    [911,'Smith J.'],[911,'Smith Johan'],[911,'John Smith',12,'US'],
                    [911,'John Smith',-1,'DE'],[911,'John Smith',17,'???']]:
        assert not join(item(invalid))
    for invalid in [dict(by_id={}),dict(by_id={'john':'women'}),dict(labels={}),
                    dict(births={'john':{'2001-01-01','2002-01-01'}}),
                    dict(people={'john':{'birthDate':'2004-05-06'}}),
                    dict(people={'john':{'countryConflict':True}})]:
        assert not join(**invalid)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        people = [player('john','John Smith'),player('mike','Mike Wall')]
        put('singles-data/men',dict(players=people),root)
        put('live-tennis-daily/tennis/'+day,dict(date=day,matches=[
            dict(live,gender='men',competition='M15 Open',a='John Smith',b='Mike Wall')]),root)
        def project():
            return profiles['build'](root,day,rolling={'men':packet})['cards']['john']['ranks']
        assert project()=={'singles':dict(rank=911,date=week,source='TennisExplorer.net',points=None)}
        for stamped in (week,day):
            people[0].update(rank=88,rankDate=stamped)
            put('singles-data/men',dict(players=people),root)
            assert project()['singles']==dict(rank=88,date=stamped,source='Rallybook',points=None)
    print('PASS retained rolling ATP singles, exact existing IDs, dated identity and conflict guards')


test_rolling_singles()


def test_completed_abbreviations():
    instant = '2026-12-27T19:30:00+00:00'
    date = '2026-12-28'
    result = dict(sets=[2, 0], games=[[7, 6], [6, 3]], winnerSide=1)
    fixture = dict(provider='LiveTennisAPI', id='lta-tennis-1', date=date, start=instant,
                   time='02:30', gender='men', a='Alan One', b='Bob Two', competition='Event',
                   matchFields={'draw': 'singles'}, finalResult=result, isQualifying=False, status='completed')
    receipt = dict(id='net-2', title='Event', date=date, start=instant, time='02:30',
                   gender='men', draw='singles', a='B. Two', b='A. One',
                   playerIds=['two', 'one'], final=dict(sets=[0, 2], games=result['games'][::-1], winnerSide=2),
                   prices=[4.1, 1.2], checkedAt='2026-12-28T04:20:00+07:00',
                   source='https://tennisexplorer.net/live-match-detail/?id=2')
    names = {'alan one':'one', 'bob two':'two-abc12'}
    tours = {'one':'men', 'two-abc12':'men'}
    people = {'one':{'name':'Alan One'}, 'two-abc12':{'name':'Bob Two'}}

    def run(raw=receipt, live=fixture, ids=tours, more=(), extra=()):
        rows = [dict(live), *more]
        bindings = profiles['net_merge'](rows, dict(matches=[raw, *extra]), date, directory=(names,ids,people))
        return [x for x in bindings if x['id'] == fixture['id']]

    item, = run()
    assert item['prices'] == [1.2, 4.1] and item['final'] == result
    assert item['a'] == 'Alan One' and item['b'] == 'Bob Two' and item['originId'] == 'net-2'
    assert item['playerIds'] == ['two', 'one'] and item['orderedPlayerIds'] == []
    assert not run(ids=dict(tours,two='men'))
    assert not run(more=[dict(fixture,id='lta-tennis-3',b='Bill Two')])
    assert not run(extra=[dict(receipt,id='net-3',source=receipt['source'][:-1]+'3')])
    for patch in (dict(final=result),dict(a='Ben Two'),dict(playerIds=['two','other']),
                  dict(start='2026-12-27T19:31:00+00:00'),dict(title='Other'),dict(gender='women')):
        assert not run(raw=dict(receipt,**patch))
    for patch in (dict(finalResult=None),dict(status='live'),dict(isQualifying=True)):
        assert not run(live=dict(fixture,**patch))
    print('PASS unique completed singles pairing, reversed result and prices, conflicting paths and names')


test_completed_abbreviations()
runpy.run_path('scripts/check-tennis-net-collisions.py', run_name='__main__')
runpy.run_path('scripts/check-tennis-qualifier-links.py', run_name='__main__')

# Keep automated collection light. CI also measures the actual retained
# priority dates, separate from the isolated replay cases above.
if os.getenv('GITHUB_EVENT_NAME') == 'pull_request':
    runpy.run_path('scripts/check-tennis-priority-days.py', run_name='__main__')
