"""Replay native fixtures inside inert HTML. No network, credentials or wall clock."""
from copy import deepcopy
import datetime as dt
import gzip
import hashlib
from html import escape
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
P = runpy.run_path(str(HERE / 'badminton-club-pages.py'))
C = runpy.run_path(str(HERE / 'badminton-club-results.py'))
archive = json.loads(gzip.decompress(C['ARCHIVE'].read_bytes()))
now = dt.datetime.fromisoformat('2026-12-26T14:31:00+07:00')


def refused(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('invalid or ambiguous evidence accepted')


def page(payload, content=''):
    value = json.dumps(dict(data=[payload]))
    return ('<html><body>' + content + '<script>window.__NUXT__=(function(){return ' +
            value + '}());</script></body></html>').encode()


def make_board(capture, key):
    # The replay bundle records schedule data and visible row text, not full
    # HTML. Early overviews retained no nested competition details. Their
    # native ID and stage must still agree with the corresponding schedule.
    part, schedule = capture[key], capture['schedule']
    payload = dict(compTopData=dict(compDetail={'competition': part['competition']}),
                   resultData={k: part[k] for k in ('teams', 'stages', 'matches')})
    path = schedule['source'].removeprefix(P['BASE'])
    content = '<a href="' + path + '">Matches</a><a href="https://unrelated.invalid/">Other</a>'
    for href in part['visible']:
        mid = href.split('/')[-1]
        text = part.get('dom', {}).get(mid, '')
        content += '<div><div><a href="' + href + '">' + escape(text) + '</a></div></div>'
    return page(payload, content)


today, links, expected = dict(competitions=[], matches=[]), '', []
for capture in archive:
    comp = capture['schedule']['competition']
    event = capture['schedule']['matches'][0]
    today['competitions'].append(dict(comp, matches=[dict(id=event['id'])]))
    today['matches'].append(event)
    url = capture['league']['source']
    links += '<a href="' + url.removeprefix(P['BASE']) + '">Club</a>'
    expected.append(url)
extra = ('<a href="/badminton/tournament-/aaaaaaaaaaaaaaa">Unrelated</a>'
         '<a href="' + expected[0] + '?query=secret">External</a>')
assert P['discover'](page({'matchesData': today}, links + extra + links)) == expected
assert not P['discover'](page({'matchesData': dict(today, matches=[])}, links))
assert not P['discover'](page({'matchesData': dict(matches=[])}, links))
assert P['discover'](page({'matchesData': dict(today, matches=[None, *today['matches']])}, links)) == expected

captures = []
for original in archive:
    capture = {'details': {}}
    for key, parser in [('league', 'parse_overview'), ('schedule', 'parse_schedule')]:
        saved = original[key]
        body = make_board(original, key)
        part = capture[key] = P[parser](body, saved['source'], saved['checkedAt'])
        assert part['sourceHash'] == hashlib.sha256(body).hexdigest()
        assert part['checkedAt'] == saved['checkedAt'] and part['source'] == saved['source']
        assert part['visible'] == saved['visible'] and part['stages'] == saved['stages']
        assert part['links'] == [original['schedule']['source'].removeprefix(P['BASE'])]
        if key == 'schedule':
            assert part['dom'] == saved['dom']
    for mid, saved in original['details'].items():
        url = P['detail_url'](capture['schedule'], mid)
        assert url == saved['source']
        body = page(dict(matchData=saved['found']))
        detail = P['parse_detail'](body, url, saved['checkedAt'])
        assert detail['sourceHash'] == hashlib.sha256(body).hexdigest()
        capture['details'][mid] = detail
    captures.append(capture)

assert sum(len(c['details']) for c in captures) == 28
for day in ('2026-12-24', '2026-12-25'):
    rows, report = C['recover'](captures, day, [], now)
    expected_rows, _ = C['recover'](archive, day, [], now)
    assert len(rows) == report['validated'] == 20
    for row, original in zip(rows, expected_rows):
        assert dict(row, clubEvidence=original['clubEvidence']) == original

sample = archive[0]
url, stamp = (sample['schedule'][k] for k in ('source', 'checkedAt'))
body = make_board(sample, 'schedule')
for bad in (url + '?key=private', url.replace('www.', 'other.'), url.replace('https:', 'http:'),
            url.replace('www.', 'name:pass@www.'), archive[1]['schedule']['source']):
    refused(P['parse_schedule'], body, bad, stamp)
for bad in (b'', b'not a page', body + body, b'x'*5_000_001,
            body.replace(b'return {', b'return runCode({')):
    refused(P['parse_schedule'], bad, url, stamp)
refused(P['parse_schedule'], body, url, '2026-12-26T04:00:00')
for change in (lambda s: s['matches'].append(s['matches'][0]),
               lambda s: s['matches'][0].update(matchTime=True),
               lambda s: s['matches'][0].update(sportId=1),
               lambda s: s['matches'][0]['competition'].update(sportId=3),
               lambda s: s['matches'][0]['homeTeam'].update(name='Contradiction'),
               lambda s: s['matches'][0]['homeTeamDetail'].update(slug='../other'),
               lambda s: s['matches'][0]['homeTeamDetail'].update(name='Unrelated A/Unrelated B'),
               lambda s: s['matches'][0]['bmScores'].update(ft=[True, 2])):
    subject = deepcopy(sample)
    change(subject['schedule'])
    parsed = P['parse_schedule'](make_board(subject, 'schedule'), url, stamp)
    assert parsed['rejected'] == len(subject['schedule']['matches']) - len(parsed['matches'])
    assert [m['id'] for m in parsed['matches']] == [m['id'] for m in sample['schedule']['matches'][1:]]

subject = deepcopy(sample)
subject['schedule']['stages'][0].update(name='China Badminton Super League 2026, WD')
refused(P['parse_schedule'], make_board(subject, 'schedule'), url, stamp)
subject = deepcopy(sample)
subject['schedule']['visible'].append(subject['schedule']['visible'][0])
parsed = P['parse_schedule'](make_board(subject, 'schedule'), url, stamp)
assert parsed['rejected'] == 1 and subject['schedule']['visible'][0] not in parsed['visible']
subject = deepcopy(sample)
subject['schedule']['matches'].extend([None, {'id':'z'*15, 'matchTime':1, 'sportId':0}])
parsed = P['parse_schedule'](make_board(subject, 'schedule'), url, stamp)
assert parsed['rejected'] == 2 and parsed['matches'] == captures[0]['schedule']['matches']

mid, saved = next(iter(sample['details'].items()))
for change in (lambda m: m.update(id='a'*15), lambda m: m.update(sportId=1),
               lambda m: m['homeTeam']['doubleTeams'].reverse(),
               lambda m: m['awayTeam']['doubleTeams'].pop(),
               lambda m: m['homeTeam']['doubleTeams'][0].update(id=m['awayTeam']['doubleTeams'][1]['id'])):
    match = deepcopy(saved['found'][0])
    change(match)
    refused(P['parse_detail'], page({'match': match}), saved['source'], stamp)
refused(P['parse_detail'], page({'matches': saved['found'] * 2}), saved['source'], stamp)
wrong_slug = deepcopy(saved['found'][0])
wrong_slug['homeTeam']['slug'] = 'wrong-home'
wrong_slug['awayTeam']['slug'] = 'wrong-away'
refused(P['parse_detail'], page({'match': wrong_slug}), saved['source'], stamp)

# No date or season threshold is baked into the extractor. Missing boards
# cannot become a fabricated list of fixtures based on tournament dates.
next_season = deepcopy(sample)
future = next_season['schedule']
future['stages'][0]['name'] = future['stages'][0]['name'].replace('2026', '2027')
for match in future['matches']:
    match['matchTime'] += 365 * 86400
new = P['parse_schedule'](make_board(next_season, 'schedule'), url, stamp)
assert new['matches'][0]['matchTime'] == future['matches'][0]['matchTime']
future.update(matches=[], teams=[], visible=[], dom={})
assert P['parse_schedule'](make_board(next_season, 'schedule'), url, stamp)['matches'] == []
print('PASS: club discovery, 5 schedules, 28 match details, 40 finals, native participants and dated evidence')
