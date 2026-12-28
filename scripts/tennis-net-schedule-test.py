"""Offline regression coverage for the free tennis listings and profile queues."""
import datetime as dt
import json
from pathlib import Path
import runpy
from urllib.parse import parse_qs, urlsplit

net = runpy.run_path(str(Path(__file__).with_name('tennis-net.py')))


codes = json.loads(Path(__file__).with_name('data').joinpath('country-codes.json').read_text())
assert all(net['compatible_country'](label,'US',codes) for label in ('US','USA','United States'))
assert not net['compatible_country']('Canada','US',codes)
print('PASS equivalent country labels and conflicting ATP flags')


def refresh_at(now):
    requests = []
    state = {key: now.isoformat() for key in ('profiles', 'singles', 'doubles')}

    def read(path):
        if path == net['STATE']:
            return json.dumps(state).encode()
        raise FileNotFoundError(path)

    def request(path):
        requests.append(path)
        pieces = parse_qs(urlsplit(path).query)
        day = dt.date(*(int(pieces[k][0]) for k in ('year', 'month', 'day')))
        return f'<div id="center"><span class="tab">{day:%d. %m. %Y}</span></div>'.encode()

    net['refresh'](read, now, request, lambda _: None)
    assert len(set(requests)) == len(requests) == 6
    return requests


for month, boundary in [(1, 6), (7, 5)]:
    midnight = dt.datetime(2026, month, 1, tzinfo=net['TH'])
    yesterday = midnight.date() - dt.timedelta(days=1)
    suffix = f'/?type=all&year={yesterday.year}&month={yesterday.month}&day={yesterday.day}'
    before = refresh_at(midnight + dt.timedelta(hours=boundary, seconds=-1))
    after = refresh_at(midnight + dt.timedelta(hours=boundary))
    assert '/matches' + suffix in before and '/results' + suffix in after
    assert '/results' + suffix not in before and '/matches' + suffix not in after

today = dt.date(2026, 12, 26)
state = {}
rotation = []
for elapsed in (0, 3, 7, 11, 15, 20, 23):
    local = net['outlook_date'](today, state)
    rotation.append((local - today).days)
    state['outlook:' + local.isoformat()] = f'2026-12-26T{elapsed:02}:00:00+07:00'
assert rotation == [2, 3, 4, 5, 6, 7, 2]
assert net['outlook_date'](today + dt.timedelta(days=1), state) == today + dt.timedelta(days=8)

directory = dict(fixtures={}, byId={}, cards={})
for num, (offset, members) in enumerate([
        (1, ['other', 'shared']), (8, ['late', None]), (7, ['week', None, None, None]),
        (-1, ['past', 'unknown']), (0, ['shared', 'unranked'])]):
    date = (today + dt.timedelta(days=offset)).isoformat()
    directory['fixtures'][str(num)] = dict(date=date, ids=members)
    for slug in filter(None, members):
        directory['cards'][slug] = dict(ranks={})
        directory['byId'][slug] = 'women'
directory['cards']['shared']['ranks']['singles'] = {'rank': 20}
queue = list(net['profile_queue'](directory, {}, today))
assert [item[0] for item in queue] == ['unranked', 'shared', 'other', 'week']
print('PASS CET/CEST midnight, constant request count, drift-safe rotation and unique profile priority')

# An evening ITF row on the source's previous day is tomorrow in Bangkok.
page = b'''<div id="center"><span class="tab">25. 12. 2026</span><table>
<tr class="head"><td class="t-name"><a href="/live-tournament/?name=Test%20ITF&amp;flag=fr"><span class="type-men2"></span>Test ITF</a></td></tr>
<tr id="m1"><td class="time">19:15</td><td class="t-name">Player A</td>
<td><a href="/live-match-detail/?id=1&amp;dt=2026-12-25&amp;turl=%2Flive-tournament%2F%3Fname%3DTest%2520ITF%26flag%3Dfr">detail</a></td></tr>
<tr id="m1b"><td class="t-name">Player B</td></tr></table></div>'''
now = dt.datetime(2026, 12, 26, 0, 17, tzinfo=net['TH'])
rows = list(net['listing'](page, today - dt.timedelta(days=1), now))
assert len(rows) == 1 and (rows[0]['date'], rows[0]['time']) == ('2026-12-26', '01:15')

# Use the real scheduler and parser with local dated responses. Keep the
# registry test doubles below out of the acquisition and retention checks.
def daily_priority_cases():
    runner=runpy.run_path(str(Path(__file__).with_name('tennis-net-refresh.py')))
    th=net['TH']
    t=dt.datetime(2026,12,26,12,17,tzinfo=th)
    target=dt.date(2026,12,27)
    def execute(at,prior=None,deny=None,wrong=None,with_board=False,rank_denied=False):
        state={'profiles':at.isoformat(),**(prior or {})}
        sent=[]
        def read(path):
            if path==net['STATE']:
                return json.dumps(state).encode()
            raise FileNotFoundError(path)
        def get(url):
            if url.startswith('/ranking/'):
                sent.append('ranking')
                if rank_denied:
                    raise PermissionError()
                raise OSError()
            if url.startswith('/live-tournament/'):
                raise OSError()
            params=parse_qs(urlsplit(url).query)
            day=dt.date(*(int(params[k][0]) for k in ('year','month','day')))
            sent.append(day)
            if day==deny:
                raise PermissionError()
            if day==wrong:
                raise ValueError('Unexpected day')
            if with_board and day==dt.date(2026,12,25):
                return page
            return f'<div id="center"><span class="tab">{day:%d. %m. %Y}</span></div>'.encode()
        saved=net['refresh'](read,at,get,lambda _:None)
        return sent,json.loads(saved[net['STATE']]) if saved else state,saved

    # Never spend the Monday ranking budget on Sunday's European board.
    for month,day,hour in ((12,28,6),(7,6,5)):
        first=dt.datetime(2026,month,day,hour,tzinfo=th)
        early,state,_=execute(first-dt.timedelta(seconds=1))
        assert 'ranking' not in early and not {'singles','doubles'}.intersection(state)
        issued,state,_=execute(first,state)
        assert issued.count('ranking')==2
        later=first+dt.timedelta(hours=23)
        assert 'ranking' not in execute(later,dict(state,profiles=later.isoformat()))[0]

    calls,clocks,boards=execute(t,with_board=True,rank_denied=True)
    assert calls[:3]==[t.date(),t.date()-dt.timedelta(days=1),target]
    assert len(calls)==7 and calls[-1]=='ranking'
    assert net['missing_pages'](t,clocks)==[]
    actual=net['load'](boards.__getitem__,net['BASE']+'2026-12-26.json.gz')
    assert actual['accepted']==1 and actual['matches'][0]['time']=='01:15'
    assert net['BASE']+'2026-12-27.json.gz' not in boards
    assert 'doubles' not in clocks

    # The first denial stops the whole source. Checkpoint only real attempts.
    interrupted,partial,_=execute(t,deny=t.date()-dt.timedelta(days=1))
    assert len(interrupted)==2
    assert not {'tomorrow','outlook','reconcile','reconcile_tail','singles','doubles'}.intersection(partial)
    assert net['missing_pages'](t,partial)==['2026-12-25','2026-12-27']
    assert execute(t+dt.timedelta(minutes=59),partial)[0]==[]
    retry=t+dt.timedelta(hours=1)
    resumed,complete,_=execute(retry,partial)
    assert resumed.count(target)==1 and not net['missing_pages'](retry,complete)
    assert not runner['standby_due'](partial,retry-dt.timedelta(seconds=1))
    assert runner['standby_due'](partial,retry) and runner['standby_due']({},t)
    assert net['missing_pages'](retry,partial)==[]

    # A rejected tomorrow page never invalidates today's successful board.
    _,partial,boards=execute(t,wrong=target,with_board=True)
    assert net['missing_pages'](t,partial)==[target.isoformat()]
    assert net['BASE']+'2026-12-26.json.gz' in boards and 'validated:2026-12-27' not in partial
    assert target not in execute(t+dt.timedelta(minutes=31),partial)[0]
    _,partial,_=execute(t,deny=t.date()-dt.timedelta(days=2))
    assert 'tomorrow' in partial and 'reconcile' in partial and 'reconcile_tail' not in partial
    assert not net['missing_pages'](t,partial) and 'outlook' not in partial

    # Yesterday's role clock cannot suppress a different date after midnight.
    # A real recent outlook for that date must still suppress duplicates.
    midnight=dt.datetime(2027,1,1,0,18,tzinfo=th)
    yesterday=dt.date(2026,12,31)
    last=(midnight-dt.timedelta(minutes=41)).isoformat()
    prior={'daily':last,'tomorrow':last,'outlook':last}
    sent,_,_=execute(midnight,prior)
    assert sent[:3]==[yesterday,midnight.date(),dt.date(2027,1,2)]
    for key in ('outlook:2027-01-02','validated:2027-01-02'):
        sent,clocks,_=execute(midnight,{**prior,key:last})
        assert dt.date(2027,1,2) not in sent
        assert not net['missing_pages'](midnight,clocks)
    print('PASS Bangkok priority, partial failures, hourly access pause, standby guard and year rollover')


daily_priority_cases()


def venue_priority():
    at=dt.datetime(2026,12,26,12,0,tzinfo=net['TH'])
    state={key:at.isoformat() for key in ('profiles','singles','doubles')}
    details={}
    calls=[]
    def read(path):
        if path==net['STATE']:
            return json.dumps(state).encode()
        raise FileNotFoundError(path)
    def get(url):
        params=parse_qs(urlsplit(url).query)
        if url.startswith('/live-tournament/'):
            title=params['name'][0]
            calls.append(title)
            return details[title]
        day=dt.date(*(int(params[k][0]) for k in ('year','month','day')))
        offset=(day-at.date()).days
        titles={0:['Shared','Today'],1:['Shared']+['Next'+str(i) for i in range(10)]}.get(offset,['Other'])
        rows=[]
        for i,title in enumerate(titles):
            mid=day.day*100+i
            link=f'/live-match-detail/?id={mid}&amp;dt={day}&amp;turl=%2Flive-tournament%2F%3Fname%3D{title}%26flag%3Dfr'
            rows.append(f'''<tr class="head"><td class="t-name"><a href="/live-tournament/?name={title}&amp;flag=fr"><span class="type-men2"></span>{title}</a></td></tr>
            <tr id="m{mid}"><td class="time">12:00</td><td class="t-name">Player A</td><td><a href="{link}">detail</a></td></tr>
            <tr id="m{mid}b"><td class="t-name">Player B</td></tr>''')
            details.setdefault(title,f'<h1>{title} Open</h1><div>($1,000, clay, men)</div><a href="{link}">match</a>'.encode())
        return f'<div id="center"><span class="tab">{day:%d. %m. %Y}</span><table>{"".join(rows)}</table></div>'.encode()

    saved=net['refresh'](read,at,get,lambda _:None)
    # Two of the twelve slots already went to tomorrow and the rolling outlook.
    assert calls==['Shared','Today']+['Next'+str(i) for i in range(8)]
    board=net['load'](saved.__getitem__,net['BASE']+'2026-12-27.json.gz')
    assert len(board['matches'])==11 and len(board['venues'])==9
    assert board['venues']['/live-tournament/?name=Shared&flag=fr']['verifiedOn']=='2026-12-26'

    # A denial while enriching tomorrow must not discard either board.
    calls.clear()
    def denied(url):
        if url.startswith('/live-tournament/?name=Next'):
            calls.append('denied')
            raise PermissionError()
        return get(url)
    saved=net['refresh'](read,at,denied,lambda _:None)
    assert calls==['Shared','Today','denied']
    assert json.loads(saved[net['STATE']])['access_limited']==at.isoformat()
    for day,count in [('2026-12-26',2),('2026-12-27',11)]:
        assert net['load'](saved.__getitem__,net['BASE']+day+'.json.gz')['accepted']==count
    print('PASS bounded today/tomorrow tournament requests, same-week reuse and denial')


venue_priority()

for i in range(20):
    slug = 'next-' + str(i)
    directory['byId'][slug] = 'women'
    directory['cards'][slug] = dict(ranks={})
    directory['fixtures'][slug] = dict(date='2026-12-27', ids=[slug, None])
calls = []


def unavailable(path):
    calls.append(path)
    raise OSError()


def missing(_):
    raise FileNotFoundError()


net['names']['build'] = lambda *a, **kw: directory
net['refresh_profiles'](missing, now, unavailable, lambda _: None,
                        lambda key, hours: key != 'profile:shared', {})
assert len(set(calls)) == len(calls) == 12
assert calls[0] == '/player/unranked/' and '/player/shared/' not in calls
print('PASS previous CET ITF fixture and 12-slot profile cap with cooldown')

# Competing days must share the same budget even with a backlog on both.
def fixture(slug, offset, rank=None, draw='singles', hour=14):
    start = now.replace(hour=hour) + dt.timedelta(days=offset)
    directory['fixtures'][slug] = dict(date=start.date().isoformat(), start=start.isoformat(),
                                       ids=[slug] + [None] * (1 if draw=='singles' else 3))
    directory['cards'][slug] = dict(ranks=rank or {})
    directory['byId'][slug] = 'women'


directory = dict(fixtures={}, byId={}, cards={})
for i in range(20):
    fixture('today-'+str(i), 0)
    fixture('tomorrow-'+str(i), 1)
claims = []


def cooldown(key, hours):
    if key in ('profile:today-0', 'profile:tomorrow-0'):
        return False
    claims.append(key)
    return True


calls.clear()
net['refresh_profiles'](missing, now, unavailable, lambda _: None, cooldown, {})
assert len(set(claims)) == len(claims) == len(set(calls)) == len(calls) == 12
assert [calls[i] for i in (3,7,11)] == [f'/player/tomorrow-{n}/' for n in (1,2,3)]
assert sum('/today-' in url for url in calls) == 9
assert '/player/today-0/' not in calls and '/player/tomorrow-0/' not in calls
calls.clear()
net['refresh_profiles'](missing, now, unavailable, lambda _: None,
                        lambda key, hours: key.startswith('profile:today-'), {})
assert len(calls) == 12 and all('/today-' in url for url in calls)

directory = dict(fixtures={}, byId={}, cards={})
now = now.replace(hour=11)
rank = dict(singles=dict(rank=100, date='2026-12-21'))
fixture('current', 0, rank)
fixture('older', 0, dict(singles=dict(rank=10, date='2026-12-14')))
fixture('already-started', 0, hour=9)
fixture('missing-doubles', 0, rank, draw='doubles')
queue = list(net['profile_queue'](directory, {}, today, now=now))
assert [x[0] for x in queue] == ['missing-doubles','older','already-started','current']

# A Sunday publication doesn't satisfy a Monday fixture.
directory = dict(fixtures={}, byId={}, cards={})
now += dt.timedelta(days=1)
fixture('sunday', 1, dict(singles=dict(rank=42, date=now.date().isoformat())))
fixture('missing', 1)
queue = list(net['profile_queue'](directory, {}, now.date(), now=now))
assert [x[0] for x in queue] == ['missing','sunday']
denied = []


def refused(url):
    denied.append(url)
    raise PermissionError()


net['refresh_profiles'](missing, now, refused, lambda _: None, lambda *a: True, {})
assert denied == ['/player/missing/']
print('PASS weekly draw gaps, share after cooldown, full spillover, 12-claim cap and provider refusal')

# Isolate the writer, including stale/replaced side receipts, from production.
guard = runpy.run_path(str(Path(__file__).with_name('tennis-net-refresh.py')))
files = {}
guard['verify'].__globals__['read'] = lambda path: files[path] if path in files else missing(path)
day = now.date().isoformat()
path = net['BASE']+day+'-edition-teams.json.gz'
stamp = (now-dt.timedelta(hours=1)).isoformat()
proof = dict.fromkeys(('checkedAt','liveCheckedAt','boardCheckedAt','priorCheckedAt','entryCheckedAt'),stamp)
proof.update(memberIds=['first','second'], binding='a'*64)
directory = dict(byId={},cards={},fixtures={day+'|lta-tennis-123':dict(
    date=day,ids=['first','second',None,None],editionTeams={'a':proof})})
net['refresh_profiles'](missing,now,refused,lambda _:None,lambda *a:False,files)
assert set(files)=={path}
guard['verify'](files)
stored = net['load'](files.__getitem__,path)
assert stored['receipts']['lta-tennis-123']['a']==proof
for replacement in [dict(stored, date='2020-01-01'),dict(stored, receipts={}),
                    dict(stored,receipts={'lta-tennis-123':{'a':dict(proof,binding='b'*64)}})]:
    try:
        guard['verify']({path:net['packed'](replacement)})
    except ValueError:
        pass
    else:
        raise AssertionError('overwrote an existing identity observation')
print('PASS edition receipt persistence, date, removal and overwrite guards')

# Probes only claim idle near-term slots. Neither a name nor the probe
# response itself creates a Daily binding without rechecking the directory.
directory=dict(fixtures={},cards={},byId={s:'women' for s in ('alpha','bravo','charlie','delta')})
directory['probes']={s:dict(name='Smith A.') for s in directory['byId']}
claimed=[]
q=list(net['profile_queue'](directory,{'alpha':dict(checkedAt=stamp)},today,
                             attempt=lambda slug,hours:claimed.append((slug,hours)) or True))
assert q==[('bravo',set(),''),('charlie',set(),'')]
assert claimed==[('profile:bravo',24),('profile:charlie',24)]
print('PASS no alias injection, existing candidate exclusion and profile lookup ceiling')

# The per-player receipt outlives an evicted scheduler checkpoint. Even a
# repeated name on another court or in the candidate list gets one claim.
directory=dict(fixtures={}, cards={}, byId={}, probes={'aya':dict(name='Akan A.')})
fixture('aya',0)
directory['cards']['aya'].update(name='Akan A.',country='JP',birthDate='2000-01-01')
directory['fixtures']['second']=dict(directory['fixtures']['aya'])
def claims_for(timestamp):
    seen=[]
    list(net['profile_queue'](directory,{'aya':dict(checkedAt=timestamp)},now.date(),
                              now=now,attempt=lambda key,hours:seen.append((key,hours)) or True))
    return seen


saved=now-dt.timedelta(days=7)
assert claims_for(saved.isoformat())==[('profile:aya',168)]
for timestamp in ((saved+dt.timedelta(seconds=1)).astimezone(dt.timezone.utc).isoformat(),
                  (now+dt.timedelta(days=1)).isoformat(),now.replace(tzinfo=None).isoformat(),'bad'):
    assert claims_for(timestamp)==[]
print('PASS profile cooldown independent of scheduler checkpoint, clock skew and overlapping probes')


def profile_html(name='Akan Aya', born='1. 1. 2000', singles='41. / 28.', doubles='82. / 60.',
                 hand='right', country='Japan', extra=''):
    fields=['Sex: woman','Country: '+country,'Age: 26 ('+born+')','Plays: '+hand,
            'Current/Highest rank - singles: '+singles,'Current/Highest rank - doubles: '+doubles]
    if extra:
        fields.append(extra)
    details=''.join('<div class="date">'+item+'</div>' for item in fields)
    return ('<table class="plDetail"><tr><td><h3>'+name+'</h3>'+details+'</td></tr></table>').encode()


directory.pop('probes')
prior,_=net['profile'](profile_html(),'aya',directory['cards']['aya'],'women',saved)
prior.update(history=1)
profiles_path=net['BASE']+'profiles.json.gz'
history_path=net['BASE']+'history-a.json.gz'
match_key='/match-detail/?id=1'
old_match=dict(date='2026-01-12',event='Test Cup',draw='singles',a='Akan Aya',b='Test Player',score='2:0',round='SF')
archive={profiles_path:net['packed']({'aya':prior}),history_path:net['packed']({'aya':{match_key:old_match}})}


def recheck(body, source=archive):
    staged={}
    net['refresh_profiles'](lambda path:source[path] if path in source else missing(path),now,
                            lambda url:body,lambda _:None,lambda *a:True,staged)
    return staged


for raw in (profile_html(name='Akan Ari'),profile_html(born='1. 1. 2001'),profile_html(country='France'),
            profile_html(hand='left'),profile_html(hand=''),profile_html(doubles=''),profile_html(singles=''),
            profile_html(singles='0. / 28.'),profile_html(singles='10. / 28.'),profile_html(singles='41. / 29.'),
            profile_html(extra='Sex: man'),profile_html(extra='Current/Highest rank - singles: 10. / 9.')):
    assert not recheck(raw)
assert not recheck(profile_html(),{profiles_path:archive[profiles_path]})
for timestamp in (saved.isoformat(),(saved-dt.timedelta(days=1)).isoformat(),saved.replace(tzinfo=None).isoformat()):
    try:
        net['verified_profile_update'](prior,dict(prior,checkedAt=timestamp))
    except ValueError:
        pass
    else:
        raise AssertionError('accepted old or undated profile')
print('PASS reject different identity, partial profile, invalid rank, conflicting fields and missing archive')

# Explicit unranking keeps the dated old observation out of the current field.
# A later different score for an old path cannot alter its archived outcome.
section=b'''<div id="matches-2026-1-data"><table>
<tr class="head"><td class="t-name"><a>Test Cup</a></td></tr>
<tr><td class="first time">12.1.</td><td class="t-name"><a href="/player/aya/">Akan Aya</a></td>
<td class="t-name"><a href="/player/test/">Test Player</a></td>
<td class="tl"><a href="/match-detail/?id=1">0:2</a></td></tr>
</table></div>'''
result=recheck(profile_html(singles='23. / 23.',doubles='- / 60.')+section+
               section.replace(b'id=1',b'id=2').replace(b'12.1.',b'13.1.'))
updated=net['load'](result.__getitem__,profiles_path)['aya']
past=net['load'](result.__getitem__,history_path)['aya']
assert updated['history']==len(past)==2 and past[match_key]==old_match
assert updated['reported']=={'singles':23} and updated['high']=={'singles':23,'doubles':60}
assert updated['checkedAt']==now.isoformat()
assert updated['lastRanked']=={'doubles':dict(rank=82,checkedAt=saved.isoformat())}
assert not recheck(profile_html()+section+section.replace(b'0:2',b'2:0'))
print('PASS dated inactive rank, genuine improvement, archived result retention, new history and collision rejection')
