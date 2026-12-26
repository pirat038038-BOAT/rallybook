"""Replay a partial Bangkok day from authorized input through publication and JS."""
import datetime as dt
import gzip
import io
import json
from pathlib import Path
import runpy
import tempfile

HERE = Path(__file__).resolve().parent
A = runpy.run_path(str(HERE / 'badminton-daily-sources.py'))
O = runpy.run_path(str(HERE / 'badminton-oddspapi-fixtures.py'))
M = runpy.run_path(str(HERE / 'free-odds-supplement.py'))
H = runpy.run_path(str(HERE / 'hourly-sport-recovery.py'))
B = H['ORDER']
now = dt.datetime.fromisoformat('2026-12-26T10:00:00+07:00')
day = now.date().isoformat()
raw = dict(eventId='G', matchId='F', category='MD',
           source='https://bwf.tournamentsoftware.com/tournament/G',
           checkedAt=(now-dt.timedelta(minutes=4)).isoformat(), start=day+'T18:00:00+07:00',
           competition='Open MD', country='THA', round='Final', status='scheduled',
           a=dict(playerIds=['1', '2'], names=['Alpha Chen', 'Beta Lee']),
           b=dict(playerIds=['3', '4'], names=['Gamma Wei', 'Delta Wang']))
one = B['normalize'](raw, now)
old = dict(one, provider='Scores24', source='https://scores24.live/en/badminton/1',
           id='scores24-badminton-1', competition='Masters MS', category='MS',
           discipline='singles', a='Player One', b='Player Two', aId='51', bId='52')
prior = dict(sport='badminton', date=day, matches=[old])
stamp = (now-dt.timedelta(minutes=1)).isoformat()
meta = dict(sources=[], dates={day: dict(matches=1, checkedAt=stamp)})
history = dict(sport='badminton', matches=[], lookup={})
candidate = dict(prior, attemptedAt=stamp, connectionStatus='partial', matches=[one])


def merge(candidate, prior=prior):
    return H['merge_day']('badminton', day, now, prior, candidate, meta, history, {one['id']: one})


doc = merge(candidate)[0]
assert len(doc['matches']) == 2 and doc['matches'][0] == old
try:
    merge(candidate, dict(doc, attemptedAt=one['checkedAt']))
except ValueError as error:
    assert str(error) == 'no_verified_fixture_advance'
else:
    raise AssertionError('Identical observation incorrectly advanced the board')
for patch in (dict(round='QF'), dict(aId='11+12'), dict(competition='Other'),
              dict(a=one['b'], b=one['a']), dict(gender='women'), dict(checkedAt=stamp)):
    try:
        merge(dict(candidate, matches=[dict(one, **patch)]))
    except ValueError as error:
        assert str(error) == 'no_verified_source_for_day'
    else:
        raise AssertionError('An unverified BWF fixture reached the archive')
swap = dict(one, a='Delta Wang + Gamma Wei', b='Beta Lee + Alpha Chen')
assert A['collision'](one, swap) == 'duplicate'
for patch in (dict(round='QF'), dict(competition='Unknown'), dict(discipline='singles'),
              dict(start=day+'T18:01:00+07:00'), dict(a='Someone Else / Gamma Wei')):
    assert A['collision'](one, dict(swap, **patch)) == 'review'
reports = [dict(provider='Scores24', date=day, status='ok', checkedAt=stamp, matches=0),
           dict(provider='Betapilive', date=day, status='failed'),
           dict(provider='AiScore', status='ok', retainedObservation=True, matches=1),
           dict(provider='SportsAPI', date=day, status='not_configured'),
           dict(provider='BWF import', status='ok', byDate={day: dict(checkedAt=one['checkedAt'])},
                parseByDate={day: dict(received=3, validated=2, identicalDuplicates=1)})]
receipts = A['primary'](day, reports, [one], doc['matches'], now)
assert [r['status'] for r in receipts[:5]] == ['empty', 'failed', 'stale', 'not_configured', 'ok']
assert receipts[0]['published'] == 1 and receipts[4]['review'] == 1
assert receipts[4]['deduplicated'] == 1
env = dict(ODDSPAPI_PUBLICATION_APPROVED='yes', ODDSPAPI_FREE_KEY='fixture-secret-for-test')
op = dict(fixtureId='X', sportId=49, statusId=0, tournamentId=1, tournamentName='Open MD',
          participant1Id=9, participant2Id=10, participant1Name=swap['a'], participant2Name=swap['b'],
          startTime=day+'T11:00:00Z', round='Final', hasOdds=True)
extra = dict(op, fixtureId='Y', tournamentName='Open WS', participant1Name='Eta Yao',
             participant2Name='Theta Tan', participant1Id=11, participant2Id=12)
third = dict(extra, fixtureId='Z', participant1Name='Jane West', participant2Name='Anne North',
             participant1Id=15, participant2Id=16)
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    path = root / 'dist/sports-daily/badminton' / (day+'.json.gz')
    path.parent.mkdir(parents=True)
    doc['sourcePipeline'] = receipts
    original = gzip.compress(json.dumps(doc).encode(), mtime=0)
    path.write_bytes(original)
    path_op = root / 'dist/badminton-fixtures/oddspapi.json'

    def send(rows, hours):
        def response(req, timeout):
            result = io.BytesIO(json.dumps(rows).encode())
            result.status, result.geturl = 200, lambda: req.full_url
            return result
        return O['collect'](env, now+dt.timedelta(hours=hours), root, response)

    report = send([op, extra, extra, dict(op, fixtureId='bad', participant2Name='TBD')], 0)
    assert report['accepted'] == 1 and report['days'][day]['deduplicated'] == 2
    saved = A['read'](path_op)['matches']
    assert len(saved) == 1 and saved[0]['prices'] == [None, None]
    movi = dict(id='71', sport='badminton', league='New Open MS', round='QF', home='Sam Bob',
                away='Oliver Gao', kickoff_utc=day+'T13:00:00Z', in_play=False)
    result = M['import_collected_board'](dict(matches=[movi]), 'badminton', now, root/'dist')
    assert result['days'][day]['received'] == result['days'][day]['validated'] == 1
    for _ in range(2):
        M['import_collected_board'](dict(matches=[movi]), 'badminton', now, root/'dist')
        public = A['public_report'](root, now, report, result)
        by_name = {r['provider']: r for r in public['days'][day]}
        assert sum(r['published'] for r in by_name.values()) == 4, by_name
        assert by_name['MoviOdds']['published'] == by_name['OddsPapi']['published'] == 1
        assert by_name['Betapilive']['status'] == 'failed' and by_name['Scores24']['status'] == 'empty'
        assert env['ODDSPAPI_FREE_KEY'] not in json.dumps(public)
    assert send([third], 6)['accepted'] == 1
    retained = A['read'](path_op)['matches']
    assert saved[0] in retained and len(retained) == 2
    assert send([], 12)['status'] == 'empty_retained' and A['read'](path_op)['matches'] == retained
    assert path.read_bytes() == original
print('PASS: partial day, BWF receipts, partner order, duplicates, review, independent failures, retained clocks and browser publication')

# Replay the saved Scores24 query schema, moving one example to the precise
# UTC/Bangkok date boundary. No fixture is created from calendar ranges.
S = runpy.run_path(str(HERE / 'scores24-sports.py'))
query = json.loads((HERE.parent / 'data/scores24-fixtures/badminton.json').read_text())
group = query['state']['data']['data'][0]
kept = group['matches'][0]
source_day = '2026-12-25'
source_url = 'https://scores24.live/en/badminton/' + source_day
moved = dict(kept, id=76543, matchDate=source_day+'T17:00:00Z', status={'name': 'scheduled'},
             isFinished=False, resultScore=None, resultScores=[], winner=None)
header = dict(query['queryKey'][0], query={'date_between[]': [source_day+' 00:00:00', source_day+' 23:59:59']})


def dated(*boards):
    queries = [dict(queryKey=[header], state={'data': {'data': groups}}) for groups in boards]
    body = 'window.__REACT_QUERY_STATE__=JSON.parse('+json.dumps(json.dumps(dict(queries=queries)))+')'
    return S['parse_daily_board'](body, 'badminton', source_day, stamp, source_url)


rows, source = dated([], [dict(group, matches=[moved])], [dict(group, matches=[moved])])
assert len(rows) == 1 and source['received'] == 2 and source['identicalDuplicates'] == 1
assert rows[0]['date'] == day and rows[0]['time'] == '00:00'
A['record_crossings'](rows, source)
direct = dict(provider='Scores24', date=day, status='ok', matches=0, checkedAt=stamp,
              source='https://scores24.live/en/badminton/'+day)
projected = A['primary'](day, [direct, source], rows, rows, now)[0]
assert projected['boardStatus'] == 'empty' and projected['status'] == 'partial'
assert projected['movedIn'] == projected['received'] == projected['validated'] == 1
assert A['primary'](day, [source], rows, rows, now)[0]['received'] == 1
assert A['primary'](source_day, [source], rows, [], now)[0]['movedOut'] == 1


def recover(r, receipt):
    return H['merge_day']('badminton', day, now, dict(prior, matches=[]),
                          dict(candidate, matches=[r]), dict(meta, sources=[direct, receipt]), history)


published = recover(rows[0], source)[0]
assert published['connectionStatus'] == 'partial' and published['matches'] == rows
assert published['sourceHealth'][0] == direct and published['sourceHealth'][1]['sourceDate'] == source_day
assert published['sourceHealth'][1]['scope'] == 'adjacent_fixture'
for row, origin in [(dict(rows[0], **change), source) for change in (
        dict(aId='unknown'), dict(round='Another'), dict(start=day+'T07:00:00+07:00'),
        dict(sourceBoardDate=day), dict(score=['2','0']), dict(sourceConflicts=[{}]))] + [
        (rows[0], dict(source, **change)) for change in (
            dict(source=source_url+'/other'), dict(retainedObservation=True),
            dict(checkedAt='2026-12-25T01:00:00+07:00'), dict(matches=0))]:
    try:
        recover(row, origin)
    except ValueError as error:
        assert str(error) == 'no_verified_source_for_day'
    else:
        raise AssertionError('A changed or stale cross-date fixture was accepted')
assert A['reconcile_crossings']([*rows, dict(rows[0], date=source_day)], [source]) == []
assert source['status'] == 'partial' and source['crossingReview'] == [rows[0]['id']]
bad = dict(moved, teams=[moved['teams'][0]]*2)
isolated, rejected = dated([dict(group, matches=[moved, bad, dict(moved,id=76544)])])
assert [x['id'] for x in isolated] == ['scores24-badminton-76544'] and rejected['status'] == 'partial'
_, incomplete = dated([dict(group, matches=[moved, moved, dict(bad,id=76544)])])
assert incomplete['identicalDuplicates']==1 and incomplete['conflictingIds']==0
try:
    dated([dict(league=group['league'])])
except ValueError:
    pass
else:
    raise AssertionError('Missing fixture array was reported as an empty board')
assert A['primary']('2026-12-27', [dict(provider='AiScore', status='failed')], [], [], now)[2]['status'] == 'unknown'
assert A['supplement']('OddsPapi', dict(status='empty_retained', checkedAt=stamp), day, now)['status'] == 'unknown'
print('PASS: dated parser replay, duplicate quarantine, retained UTC provenance and Bangkok midnight publication')


def check_rolling_badminton():
    # One player can appear in the singles and mixed doubles of a club tie.
    when = dt.datetime.fromisoformat('2026-12-26T14:00:00+07:00')
    stamp = (when-dt.timedelta(minutes=2)).isoformat()
    day = '2026-12-26'
    single = dict(provider='AiScore', date=day, start=day+'T12:00:00+07:00', time='12:00',
                  id='aiscore-badminton-match1', source='https://www.aiscore.com/badminton/match-a-b/match1',
                  aId='a1', bId='b1', a='Player Alpha', b='Player Beta', checkedAt=stamp,
                  sourceLeagueId='league1', competition='China Badminton Super League, Women Singles',
                  discipline='singles', gender='women', prices=[None,None], score=['2','0'], winner=1,
                  status='completed', statusDetail='FT', periodScores=[[15,15],[8,12]],gamePointTarget=15,bestOf=3)
    pair = dict(single,id='aiscore-badminton-match2',start=day+'T12:58:00+07:00',time='12:58',
                source='https://www.aiscore.com/badminton/match-pairs/match2',
                sourceLeagueId='league2',competition='China Badminton Super League, Mixed Doubles',
                a='Player Alpha/John Partner', b='Player Gamma/Ken Li', aId='pair1', bId='pair2',
                aMemberIds=['a1','a2'], bMemberIds=['c1','c2'], discipline='doubles',gender='mixed')
    origin = dict(provider='AiScore',source=A['AISCORE_BOARD'],sourceSportId=24,checkedAt=stamp,
                  sourceHash='a'*64,listedMatches=3,receivedByDay={day:3},status='partial')
    for patch in (dict(sourceSportId=10),dict(sourceHash=''),dict(retainedObservation=True),
                  dict(source='https://www.aiscore.com/football/'),dict(receivedByDay={})):
        assert not A['aiscore_receipts']([single,pair],dict(origin,**patch))
    assert not A['aiscore_receipts']([single,single],origin)
    assert not A['aiscore_receipts']([dict(pair,aMemberIds=['a1','c2'])],origin)
    assert not A['aiscore_receipts']([dict(pair,start='2026-12-26T17:00:00Z')],origin)
    assert A['primary'](day,[origin],[],[],when)[2]['status']=='unknown'
    receipts = A['aiscore_receipts']([single,pair],origin)
    assert len(receipts)==1 and receipts[0]['received']==3 and receipts[0]['validated']==2
    assert not H['badminton_board_receipt'](receipts[0],day,when+dt.timedelta(hours=1))
    assert not H['badminton_board_receipt'](receipts[0],'2026-12-27',when)
    assert H['VALID_GAMES'](single)
    assert not H['VALID_GAMES'](dict(single,competition='Another League'))
    assert not H['VALID_GAMES'](dict(single,provider='Scores24'))
    for patch in (dict(bMemberIds=['c1','z']),dict(winner=2),dict(sourceLeagueId='other'),dict(round='Final'),
                  dict(a=pair['b'],b=pair['a']),dict(aMemberIds=['a2','a1']),dict(time='22:00')):
        assert not A['aiscore_bound'](dict(pair,**patch),receipts)
    old = dict(sport='badminton', date=day, matches=[])
    cand = dict(old,attemptedAt=stamp,connectionStatus='partial',matches=[single,pair])
    meta = dict(dates={day:dict(checkedAt=stamp,matches=2)},sources=receipts)
    hist = dict(sport='badminton',lookup={},matches=[])
    board,_,details,_,result = H['merge_day']('badminton',day,when,old,cand,meta,hist)
    assert result['added']==2 and len(details['lookup'])==2 and board['providerCounts']['AiScore']==2
    unresolved = dict(pair, status='unconfirmed', score=[None,None], winner=None,
                      start=day+'T13:18:00+07:00', time='13:18', periodScores=[[],[]],
                      checkedAt=(when-dt.timedelta(minutes=12)).isoformat())
    retained,_,_,_,stats = H['merge_day']('badminton',day,when,dict(old,matches=[unresolved]),cand,meta,hist)
    assert stats['withheld']==1 and unresolved in retained['matches']
    assert retained['fixtureReview'][0]['reason']=='conflicting_kickoff'
    assert retained['fixtureReview'][0]['retainedCheckedAt']==unresolved['checkedAt']
    live = dict(unresolved, status='live', statusDetail='S2', score=['0','1'])
    game3 = dict(live, statusDetail='S3', score=['1','1'], checkedAt=stamp)
    assert H['integrate'](live, game3, 'badminton')['statusDetail']=='S3'
    assert H['integrate'](live, dict(game3,score=['1','0']), 'badminton')['statusDetail']=='S2'
    assert H['merge_day']('badminton',day,when,old,dict(cand,matches=[single,dict(pair,bId='other')]),meta,hist)[4]['withheld']==1
    try:
        H['merge_day']('badminton',day,when,board,cand,meta,details)
    except ValueError as error:
        assert str(error)=='inconsistent_or_stale_board'
    else:
        raise AssertionError('Replay must not advance the observation clock')


check_rolling_badminton()
print('PASS: Bangkok rolling feed, partner identities, distinct club events, 15-point results, retained and tampered evidence')

runpy.run_path(str(HERE / 'check-badminton-club-results.py'))
