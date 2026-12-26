"""Offline extraction of the public AiScore club pages. No provider code runs."""
import datetime as dt
from functools import wraps
import hashlib
from pathlib import Path
import re
import runpy

from lxml import etree, html

decode = runpy.run_path(str(Path(__file__).with_name('nuxt-literal.py')))['decode']
BASE = 'https://www.aiscore.com'
NATIVE = r'[a-z0-9]{15}'
OVERVIEW = r'/badminton/tournament-/(' + NATIVE + ')'
SCHEDULE = r'/badminton/tournament-undefined/(' + NATIVE + ')/matches'
DETAIL = r'/badminton/match-[a-z0-9-]+/(' + NATIVE + ')'
CLUB = 'China Badminton Super League'
CODES = {CLUB + ', ' + name: code for name, code in (
    ('Singles', 'MS'), ('Women Singles', 'WS'), ('Doubles', 'MD'),
    ('Women Doubles', 'WD'), ('Mixed Doubles', 'XD'))}
BAD_FIELDS = (KeyError, IndexError, TypeError, AttributeError, ValueError, OverflowError, OSError)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def public_parser(fn):
    # Do not include provider-controlled strings in exceptions or workflow logs.
    @wraps(fn)
    def checked(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except BAD_FIELDS + (RecursionError, etree.LxmlError):
            raise ValueError('Invalid AiScore badminton evidence for ' + fn.__name__) from None
    return checked


def unpack(body):
    require(isinstance(body, bytes) and 0 < len(body) <= 5_000_000, 'invalid body size')
    doc = html.fromstring(body, parser=html.HTMLParser(encoding='utf-8', no_network=True))
    (script,) = doc.xpath('//script[contains(text(),"window.__NUXT__")]')
    return doc, decode(script.text)


def native(value):
    require(isinstance(value, str) and re.fullmatch(NATIVE, value), 'invalid ID')
    return value


def label(value):
    require(isinstance(value, str) and value.strip() and len(value) <= 200
            and value.isprintable() and '<' not in value and '>' not in value, 'invalid label')
    return value


def sport(obj):
    require(type(obj['sportId']) is int and obj['sportId'] == 24, 'wrong sport')


def receipt(body, url, checked, route):
    match = re.fullmatch(re.escape(BASE) + route, url)
    require(match and dt.datetime.fromisoformat(checked.replace('Z', '+00:00')).tzinfo, 'invalid receipt')
    doc, data = unpack(body)
    return match[1], doc, data, dict(source=url, checkedAt=checked, sourceHash=hashlib.sha256(body).hexdigest())


@public_parser
def discover(body):
    """Only follow local overview links for observed individual club disciplines."""
    doc, data = unpack(body)
    board = data['data'][0]['matchesData']
    require(isinstance(board['matches'], list), 'absent fixture array')
    observed = {}
    for mid, event in unique_entries(board['matches']).items():
        try:
            sport(event)
            observed.setdefault(native(event['competition']['id']), set()).add(native(mid))
        except BAD_FIELDS:
            continue
    leagues = {}
    for lid, comp in unique_entries(board.get('competitions', [])).items():
        if lid not in observed or comp.get('name') not in CODES:
            continue
        try:
            sport(comp)
            leagues[lid] = bool(observed[lid].intersection(unique_entries(comp['matches'])))
        except BAD_FIELDS:
            continue
    links = []
    for href in doc.xpath('//a[@href]/@href'):
        match = re.fullmatch(OVERVIEW, href)
        if match and leagues.get(match[1]) and BASE + href not in links:
            links.append(BASE + href)
    return links


def team(item):
    sport(item)
    out = dict(id=native(item['id']), sportId=24, name=label(item['name']))
    if 'isDouble' in item:
        require(type(item['isDouble']) is bool, 'invalid doubles flag')
        out['isDouble'] = item['isDouble']
    return out


def competition(item):
    sport(item)
    require(item['name'] in CODES, 'unsupported club competition')
    return dict(id=native(item['id']), sportId=24, name=item['name'])


def event_fields(item):
    sport(item)
    out = dict(id=native(item['id']), sportId=24)
    for key in ('matchTime', 'statusId', 'matchStatus'):
        require(type(item[key]) is int, 'invalid event metadata')
        out[key] = item[key]
    require(out['matchTime'] > 0, 'invalid start')
    dt.datetime.fromtimestamp(out['matchTime'], dt.timezone.utc)
    if item.get('round') is not None:
        out['round'] = label(item['round'])
    if 'bmScores' in item:
        scores = item['bmScores']
        require(isinstance(scores, dict) and len(scores) <= 7, 'invalid score object')
        for key, value in scores.items():
            if key == 'server':
                require(type(value) is int and value in (1, 2), 'invalid serving side')
            else:
                require(re.fullmatch('ft|p[1-5]', key) and isinstance(value, list) and len(value) == 2
                        and all(type(x) is int and 0 <= x <= 30 for x in value), 'invalid games')
        out['bmScores'] = scores
    return out


def match_path(event):
    slugs = [event[side+'Detail']['slug'] for side in ('homeTeam', 'awayTeam')]
    require(all(re.fullmatch('[a-z0-9-]{1,160}', s) for s in slugs), 'invalid team slug')
    return '/badminton/match-' + '-'.join(slugs) + '/' + native(event['id'])


@public_parser
def detail_url(schedule, mid):
    """A match not on the first visible page needs two native slugs and an ID."""
    (event,) = [m for m in schedule['matches'] if m['id'] == native(mid)]
    path = match_path(event)
    links = [v for v in schedule['visible'] if v.endswith('/' + mid)]
    require(not links or links == [path], 'ambiguous match URL')
    return BASE + path


def unique_entries(items):
    """A malformed or duplicated ID can never replace an earlier observation."""
    entries = {}
    for item in items:
        key = item.get('id') if isinstance(item, dict) else None
        if isinstance(key, str):
            entries[key] = item if key not in entries else None
    return {k: v for k, v in entries.items() if v is not None}


def board_event(item, lid, code, stages, teams, schedule):
    event = event_fields(item)
    sid = item['stage']['id']
    require(item['competition']['id'] == lid, 'wrong league')
    if 'sportId' in item['competition']:
        sport(item['competition'])
    stage = stages[sid]['name']
    category = stage.split(', ')[-1]
    require(category in CODES.values() and (not code or category == code)
            and re.fullmatch(CLUB + r' [0-9]{4}, ' + category, stage), 'inconsistent discipline')
    if 'name' in item['competition']:
        require(category == CODES.get(item['competition']['name']), 'wrong category')
    require(item['stage'].get('name', stage) == stage, 'conflicting stage label')
    event.update(stage={'id': sid}, competition={'id': lid})
    for side in ('homeTeam', 'awayTeam'):
        tid = native(item[side]['id'])
        require(teams[tid].get('isDouble', False) == category.endswith('D'), 'invalid side')
        require(all(item[side].get(k, v) == v for k, v in teams[tid].items()), 'conflicting participant')
        event[side] = {'id': tid}
        if schedule or side + 'Detail' in item:
            full = item[side+'Detail']
            require(team(full) == teams[tid], 'participant mismatch')
            event[side+'Detail'] = dict(teams[tid], slug=full['slug'])
    require(event['homeTeam'] != event['awayTeam'], 'duplicate sides')
    if schedule:
        match_path(event)
    return event


def league_page(body, url, checked, schedule):
    lid, doc, state, result = receipt(body, url, checked, SCHEDULE if schedule else OVERVIEW)
    data = state['data'][0]
    header = data['compTopData']['compDetail']
    raw = header.get('competition', header if 'id' in header else None)
    comp = {}
    if schedule or raw:
        comp = competition(raw)
        require(comp['id'] == lid and raw['country']['name'] == 'China', 'competition mismatch')
        comp['country'] = {'name': 'China'}
    board = data['resultData']
    require(isinstance(board['matches'], list), 'absent fixture array')
    stages, teams, events = {}, {}, {}
    # Boards can include other dates. Quarantine each ambiguous or malformed
    # record and its dependents without discarding unrelated valid matches.
    for sid, stage in unique_entries(board.get('stages', [])).items():
        try:
            stages[sid] = dict(id=label(sid), name=label(stage['name']))
        except BAD_FIELDS:
            continue
    for tid, item in unique_entries(board.get('teams', [])).items():
        try:
            teams[tid] = team(item)
        except BAD_FIELDS:
            continue
    for mid, item in unique_entries(board['matches']).items():
        try:
            events[mid] = board_event(item, lid, CODES.get(comp.get('name')), stages, teams, schedule)
        except BAD_FIELDS:
            continue
    visible, dom, links = {}, {}, []
    for node in doc.xpath('//a[@href]'):
        href = node.get('href')
        if href in ('/badminton/tournament-undefined/' + lid,
                    '/badminton/tournament-undefined/' + lid + '/matches'):
            if href not in links:
                links.append(href)
            continue
        match = re.fullmatch(DETAIL, href)
        if not match or match[1] not in events:
            continue
        mid = match[1]
        if mid in dom or (schedule and href != match_path(events[mid])):
            events.pop(mid)
            dom.pop(mid, None)
            visible.pop(mid, None)
            continue
        visible[mid] = href
        dom[mid] = ' '.join(node.getparent().getparent().text_content().split())[:512]
    require(events or (comp and not board['matches']), 'unverified or invalid fixture array')
    result.update(competition=comp, matches=list(events.values()), teams=list(teams.values()),
                  stages=list(stages.values()), links=links, visible=list(visible.values()), dom=dom,
                  received=len(board['matches']), rejected=len(board['matches']) - len(events))
    return result


@public_parser
def parse_overview(body, url, checked):
    return league_page(body, url, checked, False)


@public_parser
def parse_schedule(body, url, checked):
    return league_page(body, url, checked, True)


@public_parser
def parse_detail(body, url, checked):
    mid, _, data, result = receipt(body, url, checked, DETAIL)
    # Hydration may share references. Traverse each object once, without
    # interpreting expressions or trusting the first embedded match.
    stack, seen, matches = [data], set(), []
    while stack:
        value = stack.pop()
        if not isinstance(value, (dict, list)) or id(value) in seen:
            continue
        seen.add(id(value))
        require(len(seen) <= 200_000, 'oversized detail graph')
        if isinstance(value, dict) and value.get('id') == mid and 'homeTeam' in value:
            matches.append(value)
        stack.extend(value.values() if isinstance(value, dict) else value)
    (raw,) = matches
    event = event_fields(raw)
    event['competition'] = competition(raw['competition'])
    if all('slug' in raw[k] for k in ('homeTeam', 'awayTeam')):
        path = match_path(dict(id=mid, homeTeamDetail=raw['homeTeam'], awayTeamDetail=raw['awayTeam']))
        require(url == BASE + path, 'conflicting match URL')
    doubles = CODES[event['competition']['name']].endswith('D')
    players = set()
    for side in ('homeTeam', 'awayTeam'):
        obj = event[side] = team(raw[side])
        members = obj['doubleTeams'] = [team(m) for m in raw[side].get('doubleTeams', [])]
        require(obj.get('isDouble', False) == doubles, 'wrong category')
        if doubles:
            require(len(members) == 2 and [m['name'] for m in members] == obj['name'].split('/')
                    and not any(m.get('isDouble') for m in members), 'unbound partners')
            players.update(m['id'] for m in members)
        else:
            require(not members and '/' not in obj['name'], 'unexpected partners')
    sides = {event['homeTeam']['id'], event['awayTeam']['id']}
    require(len(sides) == 2 and not players & sides and (not doubles or len(players) == 4), 'ID conflict')
    result['found'] = [event]
    return result
