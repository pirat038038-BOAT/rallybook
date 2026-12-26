"""Fill a verified basketball fixture's ESPN stage and overall W/L.

The scoreboard is a season-record fallback. It does not supply a league
position. Keeping observations separate avoids attributing a rank to this
source or changing the timestamp on an existing league-table observation.
"""
import datetime as dt
import re
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
BASIS = 'espn_scoreboard_regular_season_total'
GENDER = {'nba-development': 'men', 'nbl': 'men', 'nba': 'men', 'wnba': 'women',
          'mens-college-basketball': 'men', 'womens-college-basketball': 'women'}


def instant(value):
    try:
        stamp = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        return stamp if stamp.tzinfo else None
    except (AttributeError, TypeError, ValueError):
        return None


def context(row, *, allow_pending=False):
    """Require a single native, ordered ESPN table context for this game."""
    if (not isinstance(row, dict) or row.get('provider') != 'ESPN' or row.get('supplemental')
            or row.get('sourceConflicts') or (row.get('kickoffConfirmed') is False and not allow_pending)
            or row.get('status') not in ('scheduled', 'live', 'completed')):
        return None
    match = re.fullmatch(r'espn-basketball-([1-9][0-9]*)', str(row.get('id')))
    checked, start = instant(row.get('checkedAt')), instant(row.get('start'))
    if (not match or not checked or checked > dt.datetime.now(dt.timezone.utc)
            or not start or row.get('date') != start.astimezone(TZ).date().isoformat()):
        return None
    ids = [row.get('aId'), row.get('bId')]
    if ids[0] == ids[1] or not all(isinstance(i, str) and re.fullmatch('[1-9][0-9]*', i) for i in ids):
        return None
    if not all(isinstance(row.get(k), str) and row[k].strip() for k in ('a', 'b')):
        return None
    if not isinstance(row.get('sourceContexts'), list):
        return None
    native = [c for c in row['sourceContexts'] if isinstance(c, dict) and c.get('provider') == 'ESPN']
    if len(native) != 1:
        return None
    c = native[0]
    slug, year = c.get('leagueSlug'), c.get('seasonYear')
    if not isinstance(slug, str) or slug not in GENDER or row.get('gender') != GENDER[slug]:
        return None
    feed = 'basketball/' + slug
    local = start.astimezone(TZ)
    expected_year = local.year + (slug != 'wnba' and local.month >= 7)
    if (c.get('feed') != feed or c.get('teamIds') != ids or c.get('tableEligible') is False
            or type(year) is not int or year != expected_year or c.get('tableKey') != f'ESPN|{feed}|{year}'
            or c.get('source') != row.get('source')
            or not re.fullmatch(r'https://www\.espn\.com/' + slug.replace('nba-development','nba-g-league') + '/game/_/gameId/' +
                                match[1] + r'(?:/[^?#]*)?', str(row.get('source')))):
        return None
    return c


def observation(row, ctx, side, summary, checked):
    if not isinstance(summary, str) or not re.fullmatch(r'[0-9]{1,3}-[0-9]{1,3}', summary):
        return None
    wins, losses = map(int, summary.split('-'))
    if not wins + losses:
        return None
    year = ctx['seasonYear']
    season = str(year) if ctx['leagueSlug'] == 'wnba' else f'{year-1}-{year%100:02d}'
    overall = dict(wins=wins, losses=losses, played=wins + losses, draws=0, record=summary)
    return dict(**overall, rank=None, points=None, views={'overall': overall},
                unit='season_record', basis=BASIS, provider='ESPN', scope='Regular season',
                seasonYear=year, season=season, teamId=ctx['teamIds'][side],
                name=row['ab'[side]], gender=row['gender'], league=ctx.get('leagueName'),
                tableKey=ctx['tableKey'], source=row['source'], sourceMatchId=row['id'],
                start=row['start'], checkedAt=checked)


def update(row, ctx, candidates):
    old = row.get('standings')
    if old is None:
        old = [None, None]
    if not isinstance(old, list) or len(old) != 2:
        return 0
    saved = old.copy()
    changed = 0
    for i, item in enumerate(candidates):
        if not item:
            continue
        previous = old[i]
        if previous is not None:
            # Never replace league-table fields or merge two observation times.
            if not isinstance(previous, dict) or previous.get('basis') != BASIS:
                continue
            stamp = previous.get('checkedAt')
            if (not instant(stamp) or instant(stamp) >= instant(item['checkedAt'])
                    or previous != observation(row, ctx, i, previous.get('record'), stamp)):
                continue
        saved[i] = item
        changed += 1
    if changed:
        row['standings'] = saved
    return changed


def fill_event_stage(row, season, comp):
    """The existing round column accepts a match stage, including Regular Season."""
    if (season.get('slug') != 'regular-season' or season.get('type') != 2
            or comp.get('series') or comp.get('round') or comp.get('tournamentId')
            or row.get('round') or row.get('roundConflict') or row.get('roundBasis')
            or not isinstance(row.get('fieldEvidence', {}), dict)
            or 'round' in row.get('fieldEvidence', {})):
        return
    row['round'] = 'Regular Season'
    row['roundBasis'] = 'explicit_espn_event_stage'
    row.setdefault('fieldEvidence', {})['round'] = dict(
        provider='ESPN', source=row['source'], sourceMatchId=row['id'],
        sourceTeamIds=[row['aId'], row['bId']], checkedAt=row['checkedAt'],
        basis=row['roundBasis'], stage=season['slug'], seasonYear=season['year'])


def apply_records(row, event):
    """Use only the original event after context enrichment. Return W/L side count."""
    ctx = context(row)
    if (not ctx or not isinstance(event, dict) or event.get('id') != row['id'].rsplit('-', 1)[1]
            or instant(event.get('date')) != instant(row['start'])):
        return 0
    links = event.get('links')
    if links is not None and (not isinstance(links, list) or not any(
            isinstance(link, dict) and link.get('href') == row['source'] for link in links)):
        return 0
    season = event.get('season')
    if (not isinstance(season, dict) or season.get('year') != ctx['seasonYear']
            or season.get('type') != 2 or season.get('slug', 'regular-season') != 'regular-season'):
        return 0
    comps = event.get('competitions')
    if not isinstance(comps, list) or len(comps) != 1 or not isinstance(comps[0], dict):
        return 0
    comp = comps[0]
    people = comp.get('competitors')
    if (comp.get('id') != event['id'] or instant(comp.get('date')) != instant(row['start'])
            or comp.get('timeValid') is False or not isinstance(people, list) or len(people) != 2):
        return 0
    candidates = []
    for i, role in enumerate(('home', 'away')):
        found = [p for p in people if isinstance(p, dict) and p.get('homeAway') == role]
        if len(found) != 1:
            return 0
        person = found[0]
        team = person.get('team')
        if (not isinstance(team, dict) or team.get('id') != ctx['teamIds'][i]
                or person.get('id') != team['id'] or not team.get('displayName')
                or team['displayName'] != row.get('ab'[i])):
            return 0
        records = person.get('records')
        totals = [r for r in records if isinstance(r, dict) and r.get('type') == 'total'] if isinstance(records, list) else []
        summary = totals[0].get('summary') if len(totals) == 1 else None
        candidates.append(observation(row, ctx, i, summary, row['checkedAt']))
    fill_event_stage(row, season, comp)
    return update(row, ctx, candidates)


def merge_records(result, new):
    """Revalidate each scoreboard observation after an exact hourly fixture merge."""
    ctx, incoming = context(result), context(new)
    if (not ctx or not incoming or ctx['tableKey'] != incoming['tableKey']
            or any(result.get(k) != new.get(k) for k in ('id', 'start', 'aId', 'bId', 'a', 'b', 'source', 'gender'))
            or not isinstance(new.get('standings'), list) or len(new['standings']) != 2):
        return 0
    candidates = []
    for i, item in enumerate(new['standings']):
        candidate = None
        if isinstance(item, dict) and item.get('basis') == BASIS:
            expected = observation(new, incoming, i, item.get('record'), new['checkedAt'])
            if item == expected:
                candidate = expected
        candidates.append(candidate)
    return update(result, ctx, candidates)
