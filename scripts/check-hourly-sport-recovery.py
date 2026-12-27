"""Offline test of a mixed-success five-sport hourly recovery."""
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

MODULE = runpy.run_path(str(Path(__file__).with_name('hourly-sport-recovery.py')))
now = dt.datetime.fromisoformat('2026-12-17T12:22:00+07:00')
day, tomorrow = '2026-12-17', '2026-12-18'
previous = '2026-12-16T23:21:00+07:00'
observed = '2026-12-17T12:08:00+07:00'
sports = MODULE['SPORTS']
old_assets, new_assets = {}, {}
old_index, new_index = {'sports': {}}, {'sports': {}}


def archive(key, doc, assets):
    assets[key] = gzip.compress(json.dumps(doc).encode())


def game(mid, day, checked, **kw):
    return dict(id=mid, date=day, start=day+'T16:00:00+07:00', checkedAt=checked,
                provider='ESPN', source='https://www.espn.com/match/gameId/123',
                competition='Verified league', a='A', b='B', aId='1', bId='2',
                status='scheduled', **kw)


for sport in sports:
    history_path = 'sports-detail/'+sport+'/history.json.gz'
    base = game(sport+'-saved', day, previous, prices=[1.48, 2.63])
    if sport == 'football':
        base['start'] = day+'T09:00:00+07:00'
    history = {'sport': sport, 'matches': [base], 'lookup': {base['id']: base['id']}, 'coverage': {'records': 1}}
    archive(history_path, history, old_assets)
    source, meta = {}, {}
    for date in (day, tomorrow):
        path = f'sports-daily/{sport}/{date}.json.gz'
        old = [base] if date == day else []
        candidate = [dict(base, checkedAt=observed, status='completed', score=['3', '1'], winner=1, prices=[None, None])] if date == day else []
        candidate.append(dict(game(sport+'-new-'+date, date, observed), a='C', b='D', aId='3', bId='4'))
        if sport == 'basketball' and date == day:
            candidate[0]['bId'] = 'unrelated'
        if sport == 'volleyball' and date == day:
            candidate.append(dict(game(sport+'-alternate', date, observed), a='B', b='A', aId='2', bId='1'))
        if sport == 'badminton':
            candidate = []
        prior = {'sport': sport, 'date': date, 'attemptedAt': previous, 'matches': old}
        current = {'sport': sport, 'date': date, 'attemptedAt': observed, 'matches': candidate, 'connectionStatus': 'partial'}
        archive(path, prior, old_assets)
        archive(path, current, new_assets)
        source[date] = {'matches': len(old), 'checkedAt': previous}
        meta[date] = {'matches': len(candidate), 'checkedAt': observed}
    old_index['sports'][sport] = {'dates': source, 'sources': [{'date': '2026-12-16', 'status': 'ok'}]}
    new_index['sports'][sport] = {'dates': meta, 'sources': [
        {'date': date, 'status': 'failed' if sport == 'badminton' else 'ok', 'provider': 'ESPN',
         'source': 'https://site.api.espn.com/apis/site/v2/sports/scoreboard', 'accepted': meta[date]['matches']}
        for date in (day, tomorrow)]}
old_assets[MODULE['INDEX']] = json.dumps(old_index).encode()
new_assets[MODULE['INDEX']] = json.dumps(new_index).encode()


def getter(assets):
    def read(name):
        if name not in assets:
            raise FileNotFoundError(name)
        return assets[name]
    return read


assets, report = MODULE['bundle'](getter(old_assets), getter(new_assets), now,
                                  {'state': 'retained', 'failedPages': 8})
assert report['tennis']['state'] == 'retained'
assert not any(path.startswith('daily/') for path in assets)
assert not any('/badminton/' in path for path in assets)
new = json.loads(assets[MODULE['INDEX']])
assert new['sports']['badminton'] == old_index['sports']['badminton']
assert new['sports']['football']['sources'][0]['date'] == '2026-12-16'
for sport in ('football', 'basketball', 'volleyball'):
    first = json.loads(gzip.decompress(assets[f'sports-daily/{sport}/{day}.json.gz']))
    assert first['attemptedAt'] == observed and len(first['matches']) == 2
    assert first['matches'][0]['prices'] == [1.48, 2.63]
    assert first['matches'][0]['status'] == ('scheduled' if sport == 'basketball' else 'completed')
    old_history = json.loads(gzip.decompress(old_assets[f'sports-detail/{sport}/history.json.gz']))
    history = json.loads(gzip.decompress(assets[f'sports-detail/{sport}/history.json.gz']))
    targets = {row['id']: row for row in history['matches']}
    if sport == 'football':
        assert targets[old_history['matches'][0]['id']] == first['matches'][0]
    else:
        assert targets[old_history['matches'][0]['id']] == old_history['matches'][0]
    for date in (day, tomorrow):
        mid = sport+'-new-'+date
        assert history['lookup'][mid] == mid and targets[mid]['date'] == date
    assert new['sports'][sport]['dates'][day]['matches'] == 2
assert report['sports']['volleyball'][day]['withheld'] == 1
assert report['sports']['basketball'][day]['withheld'] == 1


def test_football_day_health():
    row = game('espn-football-42', day, observed)
    saved = dict(game('scores24-football-99', day, previous), provider='Scores24', a='C', b='D')
    old = dict(sport='football', date=day, attemptedAt=previous, matches=[saved],
               providerCounts={'ESPN': 88}, sourceHealth=[{'date':tomorrow}], errors=[{'date':tomorrow}],
               hourlyMetadataRecovery={'stale':True}, hourlyCrossMetadataRecovery={'stale':True})
    candidate = dict(old, attemptedAt=observed, connectionStatus='ok', matches=[row])
    espn = dict(date=day, provider='ESPN', feed='soccer/all', status='ok', checkedAt=observed,
                source='https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates=20261217&limit=1000',
                accepted=2, eventStarts={row['id']:row['start'],'espn-football-43':tomorrow+'T00:15:00+07:00'},
                footballFinals={'secret': 'transient'}, rejected=[{'error':'secret'}])
    beta = dict(date=day, provider='Betapilive', status='failed', source=None,
                error='Conservative source request budget reached; deferred to next hour')
    failed = dict(date=day, provider='Scores24', status='failed', error='secret upstream message',
                  source='https://scores24.live/en/soccer/'+day)
    other = [dict(failed, **patch) for patch in (
        {'date':tomorrow}, {'checkedAt':previous}, {'retainedObservation':True}, {'scope':'detail'},
        {'source':'https://scores24.live/en/soccer/'+tomorrow})]
    meta = dict(lastAttemptAt=observed, dates={day:dict(matches=1,checkedAt=observed)},
                sources=[espn,beta,failed,*other])
    history = dict(sport='football', matches=[], lookup={})
    doc, entry, _, sources, _ = MODULE['merge_day']('football',day,now,old,candidate,meta,history)
    assert doc['providerCounts'] == {'ESPN':1,'Scores24':1}
    assert entry['connectionStatus'] == doc['connectionStatus'] == 'partial'
    assert not {'hourlyMetadataRecovery','hourlyCrossMetadataRecovery'} & doc.keys()
    assert [r['status'] for r in doc['sourceHealth']] == ['ok','deferred','failed']
    assert doc['sourceHealth'][0]['reportedRows'] == 1 and doc['errors'] == doc['sourceHealth'][1:]
    assert all(r['date']==day and r['checkedAt']==observed for r in doc['sourceHealth'])
    assert sources[0]['eventStarts'] == espn['eventStarts'] and 'eventStarts' not in json.dumps(doc)
    assert 'secret' not in json.dumps([doc,sources]) and 'footballFinals' in espn
    pages = dict(beta, source='https://stats.betapilive.com/football/'+day, status='partial',
                 matches=3, pageProofs=[dict(checkedAt=observed)], errors=[{'error':'secret'}])
    reports, health = MODULE['football_day_health'](
        [pages,dict(pages,pageProofs=[dict(checkedAt=previous)])],day,observed,now)
    assert len(health)==1 and health[0]['reportedRows']==3 and health[0]['status']=='partial'
    assert 'pageProofs' not in json.dumps([reports,health]) and 'secret' not in json.dumps(reports)


test_football_day_health()
print('PASS football merged provider totals, day-bound compact receipts and deferred versus failed')


def football_week(offset, *, source_patch=None, row_patch=None, slot_patch=None, attempt=observed,
                  isolated=False, next_day=False, duplicate=False):
    date = (now.date()+dt.timedelta(days=offset)).isoformat()
    board_day = (now.date()+dt.timedelta(days=offset + int(next_day))).isoformat()
    kickoff = board_day + ('T00:15:00+07:00' if next_day else 'T16:00:00+07:00')
    path = f'sports-daily/football/{board_day}.json.gz'
    prior, candidate = dict(old_assets), dict(new_assets)
    current = json.loads(candidate[MODULE['INDEX']])
    meta = current['sports']['football']
    receipt = dict(provider='ESPN', date=date, feed='soccer/all', status='ok', accepted=1,
                   checkedAt=attempt, eventStarts={'espn-football-42': kickoff},
                   source='https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates='
                          + date.replace('-', '') + '&limit=1000')
    receipt.update(source_patch or {})
    meta['sources'].append(receipt)
    if duplicate:
        meta['sources'].append(dict(receipt, date=board_day, source=receipt['source'].replace(
            date.replace('-', ''), board_day.replace('-', ''))))
    meta['lastAttemptAt'] = attempt
    meta['rotatingUpcomingBoard'] = dict(policy='one_existing_espn_scoreboard_slot', horizonDays=120, date=date)
    meta['rotatingUpcomingBoard'].update(slot_patch or {})
    meta['upcomingEspnObservations'] = {
        date: dict(status=receipt['status'], sampledHorizonDays=offset, attemptedAt=attempt,
                   lastUsableAt=attempt, lastAccepted=receipt['accepted']),
        '2027-01-02': {'attemptedAt': observed}}
    rows = [dict(game('espn-football-42', board_day, attempt, score=[None, None]), start=kickoff)]
    rows[0].update(row_patch or {})
    meta['dates'][board_day] = dict(matches=len(rows), checkedAt=attempt)
    archive(path, dict(sport='football', date=board_day, matches=rows, attemptedAt=attempt,
                       connectionStatus='partial'), candidate)
    if isolated:
        candidate = {path: candidate[path]}
    candidate[MODULE['INDEX']] = json.dumps(current).encode()
    out, status = MODULE['bundle'](getter(prior), getter(candidate), now, {})
    assert all(date not in status['sports'][s] for s in sports if s != 'football')
    if isolated:
        assert set(out) == {MODULE['INDEX'], MODULE['HEALTH']}
    return path in out, json.loads(out[MODULE['INDEX']])['sports']['football']


for offset in (2, 3, 4, 5, 6, 7, 14, 90, 120):
    published, index = football_week(offset)
    date = (now.date()+dt.timedelta(days=offset)).isoformat()
    assert published and index['dates'][date]['matches'] == 1
    assert index['rotatingUpcomingBoard']['date'] == date
    assert set(index['upcomingEspnObservations']) == {date}
    assert index['upcomingEspnObservations'][date]['lastUsableAt'] == observed
for options in ({'attempt': previous}, {'source_patch': {'retainedObservation': True}},
                {'source_patch': {'accepted': 0}}, {'source_patch': {'feed': 'soccer/eng.1'}},
                {'source_patch': {'source': 'https://site.api.espn.com/scoreboard?dates=20261218'}},
                {'row_patch': {'checkedAt': '2026-12-17T12:07:00+07:00'}},
                {'row_patch': {'status': 'live'}}, {'row_patch': {'score': [0, 0]}},
                {'row_patch': {'start': day+'T12:00:00+07:00'}}):
    assert not football_week(7, **options)[0]
assert not football_week(121)[0]
assert not football_week(14, slot_patch={'policy': 'unverified'})[0]
published, crossed = football_week(6, next_day=True)
assert published and crossed['rotatingUpcomingBoard']['date'] == '2026-12-23'
proof = next(r for r in crossed['sources'] if r['date'] == '2026-12-24')
assert proof['sourceBoardDate'] == '2026-12-23' and proof['accepted'] == 1 and proof['status'] == 'partial'
assert 'dates=20261223' in proof['source']
assert not football_week(7, next_day=True)[0]  # no unsampled day outside the week
for options in ({'source_patch': {'eventStarts': {}}}, {'duplicate': True},
                {'source_patch': {'accepted': 2}}, {'source_patch': {'checkedAt': previous}},
                {'source_patch': {'status': 'failed'}}, {'row_patch': {'id': 'espn-football-43'}},
                {'row_patch': {'start': '2026-12-24T00:16:00+07:00'}}):
    assert not football_week(6, next_day=True, **options)[0]
published, failed = football_week(7, source_patch={'status': 'failed'}, isolated=True)
assert not published
assert failed['upcomingEspnObservations']['2026-12-24'] == {
    'attemptedAt': observed, 'sampledHorizonDays': 7, 'status': 'failed'}
assert failed['dates'] == old_index['sports']['football']['dates']
for provider, prefix in [('Scores24', 'https://scores24.live/en/soccer/'),
                         ('Betapilive', 'https://stats.betapilive.com/football/')]:
    page = dict(provider=provider, source=prefix+'2026-12-19', pageProofs=[dict(checkedAt=observed)])
    fixture = dict(provider=provider, source=prefix+'match/42', id=provider.lower()+'-football-42')
    assert football_week(2, source_patch=page, row_patch=fixture)[0]
    assert not football_week(2, source_patch=dict(page, source=prefix+day), row_patch=fixture)[0]
print('PASS football D+2 through D+7 and bounded rotation, failed attempts, exact source and stale row rejection')


def football_past(offset=1, *, provider='ESPN', row_change=None, source_change=None, target_change=None):
    date = (now.date()-dt.timedelta(days=offset)).isoformat()
    path = f'sports-daily/football/{date}.json.gz'
    detail = 'sports-detail/football/history.json.gz'
    before, after = dict(old_assets), dict(new_assets)
    base = dict(game(provider.lower()+'-football-123',date,previous),status='live',score=[0,0],prices=[1.7,2.1],
                provider=provider)
    if provider == 'Betapilive':
        base['source'] = 'https://stats.betapilive.com/football/match/a-b-123'
    if provider == 'Scores24':
        base['source'] = 'https://scores24.live/en/soccer/m-a-b'
        base['sourceContexts'] = [dict(provider=provider,source=base['source'],providerMatchId='123',teamIds=['1','2'])]
    final = dict(base,status='completed',statusDetail='finished',score=['0','0'],winner='draw',checkedAt=observed,
                 prices=[None,None])
    fields = ('start','checkedAt','aId','bId','source','score','winner')
    proof = {key:final.get(key) for key in fields}
    receipt = dict(provider='ESPN',date=date,feed='soccer/all',accepted=1,status='ok',checkedAt=observed,
                   eventStarts={base['id']:base['start']},footballFinals={base['id']:proof},
                   source='https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates='
                          + date.replace('-', '') + '&limit=1000')
    if provider != 'ESPN':
        prefix = 'https://stats.betapilive.com/football/' if provider == 'Betapilive' else 'https://scores24.live/en/soccer/'
        receipt = dict(provider=provider,date=date,matches=1,status='partial',source=prefix+date,
                       pageProofs=[dict(page=1,checkedAt=observed)],footballFinals={base['id']:proof})
    receipt.update(source_change or {})
    final.update(row_change or {})
    for files,row,clock in ((before,base,previous),(after,final,observed)):
        index = json.loads(files[MODULE['INDEX']])
        football = index['sports']['football']
        football['dates'][date] = dict(checkedAt=clock,matches=1)
        if files is after:
            football['lastAttemptAt'] = clock
            football['sources'].append(receipt)
        files[MODULE['INDEX']] = MODULE['encoded'](index)
        archive(path,dict(sport='football',date=date,matches=[row],attemptedAt=clock,connectionStatus='ok'),files)
    archive(detail,dict(sport='football',matches=[dict(base,**(target_change or {}))],
                        lookup={base['id']:base['id']}),before)
    results, status = MODULE['bundle'](getter(before),getter(after),now,{})
    if path not in results:
        return False
    doc = MODULE['load'](results[path], True)
    game_detail = next(r for r in MODULE['load'](results[detail], True)['matches'] if r['id']==base['id'])
    assert doc['matches'] == [game_detail] and game_detail['prices']==base['prices']
    assert game_detail['score']==['0','0'] and game_detail['winner']=='draw' and game_detail['status']=='completed'
    assert status['sports']['football'][date]['recoveredFields']=={'finalResults':1}
    assert 'footballFinals' not in results[MODULE['INDEX']].decode()
    return True


assert football_past(1) and football_past(2) and not football_past(3)
assert football_past(provider='Betapilive') and football_past(provider='Scores24')
assert not football_past(provider='Betapilive',source_change={'pageProofs':[dict(page=1,checkedAt=previous)]})
assert not football_past(provider='Scores24',row_change={'sourceContexts':[]})
for change in ({'aId':'9'}, {'a':'someone else'}, {'score':[1,0]}, {'winner':1},
               {'start':'2026-12-16T18:00:00Z'}, {'checkedAt':previous}, {'supplemental':True}):
    assert not football_past(row_change=change)
for change in ({'status':'failed'}, {'footballFinals':{}}, {'retainedObservation':True},
               {'eventStarts':{}}, {'source':'https://site.api.espn.com/other'}):
    assert not football_past(source_change=change)
for change in ({'aliasIds':['other']},{'score':[1,0]},{'sourceConflicts':['a']},{'aId':'other'}):
    assert not football_past(target_change=change)
fixture = dict(game('espn-football-123',day,previous),start=day+'T09:00:00+07:00',statusDetail='Scheduled')
live = dict(fixture,checkedAt=observed,status='live',score=[1,0],statusDetail="52'")
assert MODULE['integrate'](fixture,live,'football')['statusDetail']=="52'"
assert MODULE['integrate'](dict(live,checkedAt=previous,score=[1,1]),live,'football') is None
assert not MODULE['verified_row'](dict(live,start=day+'T13:00:00+07:00'),'football',day,{'ESPN'},now)
print('PASS football prior finals, result-only synchronized history, ambiguous identity and live clock guards')

# A dated zero source response is distinct from a confirmed empty schedule or an outage.
sport = 'badminton'
old_index['sports'][sport]['dates'][tomorrow]['matches'] = 0
source = new_index['sports'][sport]['sources'][1]
source.update({'status': 'ok', 'provider': 'Scores24', 'source': 'https://scores24.live/en/badminton/' + tomorrow, 'checkedAt': observed, 'matches': 0})
new_assets[MODULE['INDEX']] = json.dumps(new_index).encode()
out, report = MODULE['bundle'](getter(old_assets), getter(new_assets), now, {})
assert report['sports'][sport][tomorrow]['state'] == 'source_returned_zero'
assert report['sports'][sport][tomorrow]['zeroMatchProviders'] == ['Scores24']
empty = json.loads(gzip.decompress(out[f'sports-daily/{sport}/{tomorrow}.json.gz']))
assert empty['sourceHealth'] == [source] and empty['matches'] == []
assert empty['connectionStatus'] == 'partial'
assert 'ยังยืนยันไม่ได้' in empty['coverage']
# The actual official event window is a negative test: even two agreeing
# zero boards on the finals day or during the Series do not prove no fixtures.
watch = json.loads(Path(__file__).resolve().parents[1].joinpath('dist/badminton-event-watch.json').read_text())
for event_id, date in [('bwf-5849', '2026-12-20'), ('bwf-5850', '2026-12-22')]:
    event = next(e for e in watch['events'] if e['id'] == event_id)
    assert event['from'] <= date <= event['to']
    ts = date + 'T09:00:00+07:00'
    receipts = [dict(source, date=date, checkedAt=ts, provider=provider, source=url + date)
                for provider, url in [('Scores24', 'https://scores24.live/en/badminton/'),
                                      ('Betapilive', 'https://stats.betapilive.com/badminton/')]]
    candidate = {'sport': sport, 'date': date, 'matches': [], 'attemptedAt': ts, 'connectionStatus': 'ok'}
    meta = {'dates': {date: {'matches': 0, 'checkedAt': ts}}, 'sources': receipts}
    history = {'sport': sport, 'lookup': {}, 'matches': []}
    doc, entry, result_history, _, outcome = MODULE['merge_day'](
        sport, date, dt.datetime.fromisoformat(date + 'T09:10:00+07:00'),
        {'sport': sport, 'date': date, 'matches': []}, candidate, meta, history)
    assert outcome['state'] == 'source_returned_zero'
    assert outcome['zeroMatchProviders'] == ['Betapilive', 'Scores24']
    assert doc['connectionStatus'] == entry['connectionStatus'] == 'partial'
    assert doc['matches'] == result_history['matches'] == []
    assert doc['sourceHealth'] == receipts
assert empty['columnRecoveryResult']['beforeRows'] == empty['columnRecoveryResult']['afterRows'] == 0
for patch in ({'checkedAt':previous}, {'retainedObservation':True}, {'scope':'exact_fixture_detail'},
              {'rejected':[{'reason':'unparseable'}]}, {'source':source['source'].replace(tomorrow,day)}):
    assert MODULE['badminton_board_receipt'](dict(source, **patch), tomorrow, now) is None
prior_bad = game('badminton-saved', day, previous)
prior_bad.update(provider='Scores24',source='https://scores24.live/en/badminton/example', country=None, round='Known round')
proof = dict(provider='Scores24', source=prior_bad['source'], sourceMatchId=prior_bad['id'], checkedAt=observed)
candidate_bad = dict(prior_bad, checkedAt=observed, country='China', round='Different round',
                     fieldEvidence={'country':proof,'round':proof})
filled = MODULE['integrate'](prior_bad,candidate_bad,'badminton')
assert filled['country']=='China' and filled['round']=='Known round'
assert filled['fieldEvidence']=={'country':proof} and prior_bad['country'] is None
bad_proof = dict(candidate_bad, fieldEvidence={'country':dict(proof, sourceMatchId='another-fixture')})
assert MODULE['integrate'](prior_bad,bad_proof,'badminton')['country'] is None
assert not MODULE['verified_row'](dict(candidate_bad, status='completed', score=[3,0], winner=1),
                                  'badminton',day,{'Scores24'},now)

source['source'] = 'https://unrelated.example/board'
new_assets[MODULE['INDEX']] = json.dumps(new_index).encode()
_, report = MODULE['bundle'](getter(old_assets), getter(new_assets), now, {})
assert report['sports'][sport][tomorrow]['state'] == 'retained'

# Bad freshness must never be promoted to a recent observation.
_, report = MODULE['bundle'](getter(old_assets), getter(new_assets), now+dt.timedelta(hours=2), {})
assert all(value['state'] == 'retained' for dates in report['sports'].values() for value in dates.values())
clock = now.timestamp()
beta = 'stats.betapilive.com'
original = {beta: {'windowStart': clock-180, 'requests': 5, 'retryAfter': clock+300}}
candidate = {beta: {'windowStart': clock-180, 'requests': 8, 'retryAfter': clock+30, 'private': 'discard'},
             'unrecognized.example': {'retryAfter': clock+180}}
policy = MODULE['retain_backoff'](original, candidate, now)
assert policy == {beta: {'windowStart': clock-180, 'requests': 8, 'retryAfter': clock+300}}
assert MODULE['retain_backoff'](original, {beta: {'windowStart': clock, 'requests': 1}}, now) == original

merge_quota = MODULE['retain_badminton_quota']
utc_now = dt.datetime.fromisoformat('2026-12-17T06:30:00+00:00')
prior_quota = {'date': '2026-12-16', 'attempts': 7, 'hour': '2026-12-16T23', 'hourAttempts': 2,
               'cooldownUntil': '2026-12-18T01:00:00+00:00', 'cooldownReason': 'payment_required'}
new_quota = {'date': '2026-12-17', 'attempts': 1, 'hour': '2026-12-17T06', 'hourAttempts': 1,
             'cooldownUntil': '2026-12-17T08:00:00+00:00', 'unknown': 'never persisted'}
merged_quota = merge_quota(prior_quota, new_quota, utc_now)
assert merged_quota == {'date': '2026-12-17', 'attempts': 1, 'hour': '2026-12-17T06', 'hourAttempts': 1,
                       'cooldownUntil': prior_quota['cooldownUntil'], 'cooldownReason': 'payment_required'}
assert merge_quota(merged_quota, {**new_quota, 'hour': '2026-12-17T05', 'attempts': 0, 'hourAttempts': 0}, utc_now) == merged_quota
assert merge_quota({}, prior_quota, utc_now) == prior_quota
assert merge_quota(prior_quota, new_quota, utc_now + dt.timedelta(days=2))['cooldownReason']=='payment_required'
try:
    merge_quota(prior_quota, {**new_quota, 'hour': '2026-12-17T07'}, utc_now)
except ValueError:
    pass
else:
    raise AssertionError('Future quota window was accepted')
with tempfile.TemporaryDirectory() as temp:
    quota_path = Path(temp) / 'badminton-sportsapi-quota.json'
    sportsapi = runpy.run_path(str(Path(__file__).with_name('badminton-sportsapi.py')))
    sportsapi['save_quota'](quota_path, merged_quota)
    try:
        sportsapi['reserve_request'](quota_path, utc_now, paced=True)
    except sportsapi['QuotaDeferred'] as error:
        assert 'payment required' in str(error)
    else:
        raise AssertionError('SportsAPI reserved a request during the persisted payment cooldown')
print('PASS independent hourly recovery, retained results and odds, exact routes, identity conflicts, provider zero receipts, and provider quota cooldowns')

# Exercise git's real tree diff: staged no-ops cannot cancel a valid recovery.
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / 'work'
    remote = Path(tmp) / 'remote.git'
    root.mkdir()
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.PIPE)
    git('init', '-q', '-b', 'main')
    git('init', '-q', '--bare', str(remote))
    git('config', 'user.email', 'test@example.invalid')
    git('config', 'user.name', 'Test')
    git('remote', 'add', 'origin', str(remote))
    (root / 'league-master').write_bytes(b'unchanged')
    (root / 'board').write_bytes(b'old')
    git('add', '.')
    git('commit', '-qm', 'baseline')
    git('push', 'origin', 'main')
    base = git('rev-parse', 'HEAD').decode().strip()
    push = MODULE['push_assets']
    saved_root = push.__globals__['ROOT']
    push.__globals__['ROOT'] = root
    commit = push(base, {'league-master': b'unchanged', 'board': b'new'})
    assert git('diff-tree', '--no-commit-id', '--name-only', '-r', commit) == b'board\n'
    assert git('ls-remote', 'origin', 'refs/heads/main').decode().split()[0] == commit
    assert push(commit, {'league-master': b'unchanged', 'board': b'new'}) is None
    assert git('ls-remote', 'origin', 'refs/heads/main').decode().split()[0] == commit
    push.__globals__['ROOT'] = saved_root
    assert (root / 'board').read_bytes() == b'old'
print('PASS: byte-identical assets do not block the isolated recovery push')


def period_trial(sport, score, parts, **kwargs):
    base = game('espn-'+sport+'-123', day, previous, **kwargs)
    update = dict(base, checkedAt=observed, score=score, winner=1, status='completed', periodScores=parts)
    return base, update


def test_completed_periods():
    merge = MODULE['integrate']
    base, update = period_trial('basketball',[106,103],[[20,30,25,25,6],[20,20,30,30,3]])
    context = dict(provider='ESPN',teamIds=['1','2'],feed='basketball/nba',source=base['source'],tableKey='NBA|2026')
    update['sourceContexts']=[context]
    row = merge(base, update, 'basketball')
    assert row['halfScores']==[[50,40],[50,60]] and row['periodScores'][0][-1]==6
    assert 'halfScores' not in merge(base, dict(update,sourceContexts=[dict(context,teamIds=['2','1'])]), 'basketball')
    assert 'periodScores' not in merge(base, dict(update,score=[111,103]), 'basketball')
    assert merge(dict(base,sourceContexts=[dict(context,tableKey='NBA|2025')]),update,'basketball') is None
    assert merge(base,dict(update,aId='2',bId='1'),'basketball') is None
    settled=dict(update,checkedAt=previous,periodScores=[[19,31,25,25,6],[20,20,30,30,3]])
    held=merge(settled,update,'basketball')
    assert held['periodScoreConflict'] and held['periodScores']==settled['periodScores']
    for sport, score, parts, kind in (
        ('volleyball',[3,0],[[25,26,25],[23,24,21]],'teams'),
        ('volleyball',[2,1],[[21,18,15],[16,21,11]],'beach'),
        ('badminton',[2,0],[[21,30],[18,29]],'singles')):
        base,update=period_trial(sport,score,parts,discipline=kind)
        assert merge(base,update,sport)['periodScores']==parts
        assert 'periodScores' not in merge(base,dict(update,periodScores=[[20,20],[18,19]]),sport)
    base,update=period_trial('football',[2,1],[])
    meta=dict(provider='ESPN',teamIds=['1','2'],eventId='123',checkedAt=observed,start=base['start'],
              homeAwayVerified=True,source=base['source'],regulationHalves={'periods':[1,2],'scores':[[1,1],[1,0]]})
    assert merge(base,dict(update,matchMetadata=meta),'football')['matchMetadata']['regulationHalves']
    assert 'matchMetadata' not in merge(base,dict(update,matchMetadata=dict(meta,eventId='456')),'football')
    assert 'regulationHalves' not in merge(base,dict(update,matchMetadata=meta,score=[3,1]),'football')['matchMetadata']


test_completed_periods()
print('PASS exact-scope regulation, overtime, beach/indoor, game caps, conflict retention and ESPN halves')


def test_hourly_form():
    previous_day = '2026-12-16'
    fixture = game('espn-football-42', day, observed, gender='women')
    past = dict(game('espn-football-41', previous_day, previous, gender='women'),
                status='completed', score=['1','2'], winner=2)
    def project(rows, prior=None):
        detail = MODULE['direct_detail']
        history = {'sport':'football','matches':[detail('football',r) for r in [fixture,*rows]],
                   'lookup':{fixture['id']:fixture['id']}}
        board = {'matches':[fixture], 'sport':'football', 'date':day}
        return MODULE['recover_form']('football', board, prior or {'matches':{}}, history, {}, now)
    doc, metrics = project([past])
    seasons = {fixture['id']: {'ids':['1','2'], 'start':fixture['start'], 'sides':[None,None]}}
    preserved, extra = project([past], {'matches':{}, 'footballTeamSeasons':seasons})
    assert preserved == {**doc, 'footballTeamSeasons':seasons} and extra == metrics
    assert metrics['archiveSides'] == 2
    item = doc['matches'][fixture['id']]
    assert item['records'] == [[0,0,1], [1,0,0]]
    assert item['hourlyFormEvidence']['a']['observations'] == [[past['id'],previous]]
    assert project([past], doc) == (doc, {'archiveSides':0,'previousRankSides':0})
    for patch in ({'date':day}, {'gender':'men'}, {'competition':'Other'}, {'sourceConflicts':['x']},
                  {'winner':1}, {'checkedAt':day+'T17:00:00+07:00'}, {'checkedAt':previous_day+'T14:00:00+07:00'},
                  {'status':'live'}, {'aId':'2','bId':'1'}, {'kickoffConfirmed':False}):
        assert project([dict(past,**patch)])[1]['archiveSides'] == 0
    assert project([past,dict(past,id='espn-football-99')])[1]['archiveSides'] == 0
    assert project([past], {'matches':{fixture['id']:dict(item, ids=['2','1'])}})[1]['archiveSides'] == 0
    assert project([dict(past, bId='3')])[0]['matches'][fixture['id']]['records'] == [[0,0,1],None]


def test_archive_final():
    start = day+'T09:00:00+07:00'
    old = dict(game('espn-football-21',day,previous), start=start, prices=[1.2,2.2])
    final = dict(old, status='completed', checkedAt=observed, score=['1','2'], winner=2, prices=[None,None])
    board = dict(sport='football',date=day,matches=[old],attemptedAt=previous)
    candidate = dict(board, matches=[final], attemptedAt=observed, connectionStatus='ok')
    meta = dict(dates={day:dict(checkedAt=observed,matches=1)},sources=[
        dict(date=day,provider='ESPN',status='ok',source='https://site.api.espn.com/scoreboard',accepted=1)])
    def advance(target):
        history = dict(sport='football',matches=[target],lookup={old['id']:target['id']})
        return MODULE['merge_day']('football',day,now,board,candidate,meta,history)[2]
    doc = advance(old)
    assert doc['coverage']['confirmedResults']==1 and doc['matches'][0]['winner']==2
    assert doc['matches'][0]['prices']==old['prices'] and old['status']=='scheduled'
    for patch in ({'aId':'2','bId':'1'}, {'id':'other-alias'}, {'sourceConflicts':['x']},
                  {'competition':'Other'}, {'status':'completed','score':[2,1],'winner':1}):
        target = dict(old,**patch)
        assert advance(target)['matches']==[target]


def test_optional_badminton_board():
    receipt = dict(provider='SportsAPI',publicationApproved=True,scope='board',checkedAt=observed,
                   status='ok',matches=1,date=day,source='https://api.sportsapi.app/v2/fixtures')
    check = MODULE['badminton_board_receipt']
    assert check(receipt,day,now)==('SportsAPI',1)
    for patch in ({'date':tomorrow},{'scope':'exact_fixture_detail'},{'status':'failed'},
                  {'publicationApproved':False},{'checkedAt':previous},{'matches':0}):
        assert check(dict(receipt,**patch),day,now) is None
    row = dict(game('sportsapi-badminton-42', day, observed), provider='SportsAPI',source=receipt['source']+'/42')
    for source,valid in [(row['source'],True),(receipt['source']+'/43',False)]:
        assert MODULE['verified_row'](dict(row,source=source),'badminton',day,{'SportsAPI'},now)==valid


test_hourly_form()
test_archive_final()
test_optional_badminton_board()
print('PASS bounded prior form, exact history updates, approved SportsAPI badminton receipts')

def test_free_results():
    import os
    from unittest.mock import patch
    api = MODULE['RESULTS']
    event = dict(id='ev_midnight', status='finished', team_event=False, discipline='MS',
                 tournament={'name':'Open', 'id':'tr_one'}, start='2026-12-16T17:00:00Z',
                 side1={'players':[dict(id='pl_1', name='One')]}, side2={'players':[dict(id='pl_2', name='Two')]},
                 games=[[21,15],[21,19]], sets=[2,0], winner=1)
    rows, receipt = api['collect'](now, {day}, enabled=True, fetch=lambda:dict(data=[event], meta={'as_of':observed}))
    assert len(rows)==1 and rows[0]['date']==day and rows[0]['time']=='00:00'
    with patch.dict(os.environ, {'BADMINTONAPI_PUBLICATION_APPROVED':'false'}):
        assert not api['result_receipts'](rows, [receipt])
    with patch.dict(os.environ, {'BADMINTONAPI_PUBLICATION_APPROVED':'true'}):
        proofs = api['result_receipts'](rows, [receipt])
        assert not api['result_receipts']([], [receipt])
        assert not api['result_receipts'](rows*2, [receipt])
        assert not api['result_receipts'](rows, [dict(receipt,scope='reference_catalog')])
    assert len(proofs)==1
    assert not MODULE['badminton_board_receipt'](proofs[0], tomorrow, now)
    assert not MODULE['badminton_board_receipt'](proofs[0], day, now+dt.timedelta(hours=1))
    def merge(row):
        board = dict(sport='badminton',date=day,matches=[row],attemptedAt=observed,connectionStatus='partial')
        meta = dict(dates={day:dict(matches=1,checkedAt=observed)},sources=proofs)
        return MODULE['merge_day']('badminton',day,now,dict(sport='badminton',date=day,matches=[]),
                                   board,meta,dict(sport='badminton',lookup={},matches=[]))
    doc, entry, history, _, outcome = merge(rows[0])
    assert doc['connectionStatus']=='partial' and outcome['added']==1 and len(history['matches'])==1
    for change in [dict(winner=2),dict(aId='pl_2'),dict(start='2026-12-17T00:00:00Z'),
                   dict(source='https://api.badmintonapi.com/v1/events/ev_other'),dict(b='Different'),
                   dict(periodScores=[['21','21'],['18','19']]),dict(sourceTournamentId='tr_other')]:
        try:
            merge(dict(rows[0],**change))
        except ValueError as exc:
            assert str(exc)=='no_verified_fixture_advance', str(exc)
        else:
            raise AssertionError(change)
    with tempfile.TemporaryDirectory() as temp:
        ledger = Path(temp)/'quota.json'
        sportsapi['record_payment_required'](ledger,now)
        try:
            sportsapi['reserve_request'](ledger,now+dt.timedelta(days=3),paced=True)
        except sportsapi['QuotaDeferred'] as exc:
            assert 'payment required' in str(exc)
        else:
            raise AssertionError('unreviewed automatic retry after payment denial')
    print('PASS: free results at Bangkok midnight, provenance, partial board, paid-provider stop')

test_free_results()


def test_tennis_writer_serialization():
    """Keep shared and standalone writes serialized from checkout through push."""
    import re
    workflows = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
    outer_groups = set()
    for workflow, job, writer in (
        ('hourly-tennis-data', 'refresh', 'hourly-sport-recovery.py --tennis-archive-only --apply'),
        ('tennis-net-daily', 'collect', 'tennis-net-refresh.py'),
    ):
        text = (workflows / (workflow + '.yml')).read_text(encoding='utf8')
        header, jobs = text.split('\njobs:\n', 1)
        # Independent run queues keep a new trigger from replacing the other
        # workflow's pending writer. A run must never wait on its own lock.
        # A workflow_run suffix can be an expression containing spaces.
        # Compare the fixed queue names independently of that suffix.
        outer = re.search(r'^concurrency:\n  group: ([a-zA-Z0-9_-]+)(?:\$\{\{[^\n]+\}\})?\n  cancel-in-progress: false$', header, re.M)
        assert outer and outer[1] != 'tennis-net-source' and outer[1] not in outer_groups, workflow
        outer_groups.add(outer[1])
        block = re.split(r'^  [\w-]+:\s*$', jobs.split('  ' + job + ':\n', 1)[1], maxsplit=1, flags=re.M)[0]
        config, steps = block.split('    steps:\n', 1)
        assert '    concurrency:\n      group: tennis-net-source\n      cancel-in-progress: false\n' in config, job
        assert steps.index('uses: actions/checkout@') < steps.index('ref: main') < steps.index(writer)
    print('PASS: both tennis writers lock before reading latest main and release before publication')


test_tennis_writer_serialization()


def test_daily_volleyball():
    cal = MODULE['VB_CALENDAR']
    today = now.date()
    days = [today + dt.timedelta(days=n) for n in range(-2, 3)]
    feeds = [('volleyball/mens-college-volleyball','M'), ('volleyball/womens-college-volleyball','F')]
    jobs = []
    week = cal['window'](jobs, feeds, days, today, {}, now)
    assert week == [today + dt.timedelta(days=n) for n in range(-2, 8)]
    assert len(jobs)==15 and all(job[0] in ('espn','scores24') and job[1]=='volleyball' for job in jobs)
    previous = {'dates': {str(d):{'checkedAt':observed,'calendarComplete':True} for d in week}}
    jobs = []
    assert cal['window'](jobs, feeds, days, today, previous, now)==days and not jobs
    next_day = today + dt.timedelta(days=1)
    cal['window'](jobs, feeds, [d+dt.timedelta(days=1) for d in days], next_day, previous, now+dt.timedelta(days=1))
    assert len(jobs)==15

    # A 17:00 UTC fixture belongs to the next day in Bangkok.
    local = str(week[-1])
    src = str(week[-2])
    row = dict(game('scores24-volleyball-77',local,observed),provider='Scores24',
               source='https://scores24.live/en/volleyball/m-77', start=src+'T17:00:00Z',discipline='teams')
    def board(d,fixtures):
        r = dict(provider='Scores24', date=d, source='https://scores24.live/en/volleyball/'+d,
                 status='ok', matches=len(fixtures))
        cal['capture'](fixtures,r,observed)
        return r
    reports = cal['local_reports']([board(src,[row]),board(local,[])],week,observed)
    assert [r['accepted'] for r in reports]==[0,1]
    assert cal['proven'](row,reports,observed)
    assert not cal['proven'](dict(row,aId='different'),reports,observed)
    assert not cal['proven'](dict(row,checkedAt=previous['dates'][local]['checkedAt']+'x'),reports,observed)
    history = dict(sport='volleyball', matches=[],lookup={})
    prior = dict(sport='volleyball',date=local,matches=[])
    new = dict(prior,matches=[row],attemptedAt=observed,connectionStatus='partial')
    meta = dict(lastAttemptAt=observed,dates={local:dict(checkedAt=observed,matches=1)},sources=reports)
    doc,entry,details,public,outcome=MODULE['merge_day']('volleyball',local,now,prior,new,meta,history)
    assert outcome['added']==1 and doc['matches']==[row] and details['lookup'][row['id']]==row['id']
    assert not any('vbEvents' in r for r in public)
    assert not entry['calendarComplete']
    assert doc['providerCounts']=={'Scores24':1}

    def reject(candidate, idx):
        try:
            MODULE['merge_day']('volleyball',local,now,prior,candidate,idx,history)
        except ValueError:
            return
        raise AssertionError('Rejected source evidence was published')
    reject(dict(new,matches=[dict(row,start=src+'T16:59:59Z')]),meta)
    reject(new,dict(meta,lastAttemptAt='2026-12-12T01:00:00Z'))
    reject(new,dict(meta,sources=[dict(r,boardSources={src:'https://scores24.live/en/football/'+src}) for r in reports]))
    empty = dict(new,matches=[])
    empty_meta = dict(meta,dates={local:dict(checkedAt=observed,matches=0)},
                      sources=[dict(provider='ESPN',source='https://site.api.espn.com/scoreboard',status='ok',
                                    boardStatus='ok',date=local,accepted=0,checkedAt=observed,calendarAt=observed)])
    reject(empty,empty_meta)
    empty_meta['sources'] = cal['local_reports']([board(local,[])],week,observed)
    zero=MODULE['merge_day']('volleyball',local,now,prior,empty,empty_meta,history)
    assert zero[4]['state']=='source_returned_zero' and zero[0]['connectionStatus']=='partial'
    expired = dict(row,provider='Betapilive')
    beta = dict(provider='Betapilive',status='partial',date=local,
                pageProofs=[dict(checkedAt=observed,retainedObservation=True)])
    cal['capture']([expired],beta,observed)
    assert not beta['vbEvents']
    final = dict(row,status='completed',score=['3','1'],winner=1)
    assert cal['prior_final'](final,row,row,details)
    assert not cal['prior_final'](final,row,dict(row,bId='another'),details)
    print('PASS: daily volleyball window, midnight, source receipts, empty boards and prior finals')


test_daily_volleyball()
