"""Import a verified ESPN Summary for an existing basketball fixture."""
import argparse
from collections import Counter
from contextlib import nullcontext
from copy import deepcopy
from datetime import date, datetime, timezone
import gzip
import json
from pathlib import Path
import re
import runpy
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
BOX = runpy.run_path(str(ROOT / 'scripts/basketball-boxscore-efficiency.py'))
PLAYERS = runpy.run_path(str(ROOT / 'scripts/basketball-player-boxscore.py'))
EVENTS = runpy.run_path(str(ROOT / 'scripts/basketball-match-events.py'))
EXCLUSIVE = runpy.run_path(str(ROOT / 'scripts/refresh-lock.py'))['exclusive']
BANGKOK = ZoneInfo('Asia/Bangkok')
FEEDS = {'basketball/nba', 'basketball/wnba', 'basketball/mens-college-basketball', 'basketball/womens-college-basketball'}
ID = re.compile(r'espn-basketball-([1-9][0-9]*)')
SOURCE = 'https://site.api.espn.com/apis/site/v2/sports/'
MAX_BYTES = 8 * 1024 * 1024
MAX_FETCHES = 3


def read(path):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rb') as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Box score input exceeds size limit')
    return json.loads(raw)


def canonical_rows(board, day, now):
    if (not isinstance(board, dict) or board.get('sport') != 'basketball' or board.get('date') != day or
        not isinstance(board.get('matches'), list) or any(not isinstance(r, dict) for r in board['matches'])):
        raise ValueError('Invalid basketball daily snapshot')
    occurrences = Counter(r.get('id') for r in board['matches'] if isinstance(r.get('id'), str))
    rows = {}
    for row in board['matches']:
        mid = row.get('id')
        if not isinstance(mid, str) or not ID.fullmatch(mid) or occurrences[mid] != 1:
            continue
        if (row.get('provider') != 'ESPN' or row.get('status') != 'completed' or row.get('date') != day or
            row.get('kickoffConfirmed') is False or row.get('sourceConflicts') or row.get('supplemental')):
            continue
        start = BOX['instant'](row.get('start'))
        if not start or start >= now or start.astimezone(BANGKOK).date().isoformat() != day:
            continue
        ids = [str(row.get(side)) for side in ('aId', 'bId')]
        scores = row.get('score')
        if (not all(re.fullmatch(r'[1-9][0-9]*', i) for i in ids) or ids[0] == ids[1] or
            not isinstance(scores, list) or len(scores) != 2):
            continue
        scores = list(map(BOX['count'], scores))
        if None in scores or scores[0] == scores[1] or type(row.get('winner')) is not int or row['winner'] != (1 if scores[0] > scores[1] else 2):
            continue
        contexts = row.get('sourceContexts')
        if not isinstance(contexts, list):
            continue
        observed = {(c['feed'], c.get('seasonYear')) for c in contexts if isinstance(c, dict) and
                    c.get('provider') == 'ESPN' and isinstance(c.get('feed'), str) and c['feed'] in FEEDS and
                    c.get('teamIds') == ids and type(c.get('seasonYear')) is int and 1900 <= c['seasonYear'] <= 2100}
        if len(observed) == 1:
            feed, year = next(iter(observed))
            rows[mid] = (row, feed, year)
    return rows


def official_url(mid, feed):
    return SOURCE + feed + '/summary?event=' + mid.removeprefix('espn-basketball-')


def normalize_summary(doc, row, feed, year, now, *, extending=False):
    header = doc.get('header') if isinstance(doc, dict) else None
    if not isinstance(header, dict) or doc.get('source') != official_url(row['id'], feed):
        return None
    checked = BOX['instant'](doc.get('checkedAt'))
    if not checked or not BOX['instant'](row['start']) <= checked <= now or header.get('timeValid') is False:
        return None
    season, league = header.get('season'), header.get('league')
    if (not isinstance(season, dict) or type(season.get('year')) is not int or season['year'] != year or
        not isinstance(league, dict) or 'basketball/' + str(league.get('slug')) != feed):
        return None
    competitions = header.get('competitions')
    if not isinstance(competitions, list) or len(competitions) != 1 or not isinstance(competitions[0], dict):
        return None
    status = competitions[0].get('status')
    state = status.get('type') if isinstance(status, dict) else None
    if not isinstance(state, dict) or state.get('name') != 'STATUS_FINAL' or state.get('state') != 'post':
        return None
    parsed = BOX['parse_boxscore'](row, doc)
    if parsed is None or (not extending and not all(parsed['teams'])):
        return None
    entry = {'provider': 'ESPN', 'feed': feed, 'seasonYear': year, 'boxscore': parsed,
             'efficiency': BOX['efficiency'](parsed)}
    players = PLAYERS['parse_players'](doc, parsed)
    if players is not None:
        entry['playerBoxscore'] = {**players, 'source': parsed['source'], 'checkedAt': parsed['checkedAt']}
        profiles = PLAYERS['player_profile_observations'](doc, players, row['start'])
        if profiles:
            entry['playerProfiles'] = {'basis':'exact_final_espn_player_metadata_observed','source':parsed['source'],'checkedAt':parsed['checkedAt'],'players':profiles}
    events = EVENTS['parse_events'](doc, parsed, feed)
    if events is not None:
        entry['matchEvents'] = {**events, 'source': parsed['source'], 'checkedAt': parsed['checkedAt']}
    return entry


def fetch_summary(url, now):
    request = Request(url, headers={'Accept': 'application/json', 'User-Agent': 'Rallybook/1.0'})
    with urlopen(request, timeout=10) as response:
        if response.geturl() != url:
            raise ValueError('Unexpected ESPN summary redirect')
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('ESPN summary exceeds size limit')
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise ValueError('Invalid ESPN summary')
    return {**doc, 'source': url, 'checkedAt': now().isoformat()}


def retained_for(entry, row, feed, year, now):
    if not isinstance(entry, dict) or (entry.get('provider'), entry.get('feed'), entry.get('seasonYear')) != ('ESPN', feed, year):
        return False
    box = entry.get('boxscore')
    if not isinstance(box, dict):
        return False
    checked = BOX['instant'](box.get('checkedAt'))
    efficiency = BOX['efficiency'](box)
    return bool(checked and BOX['instant'](row['start']) <= checked <= now and
                box.get('basis') == 'exact_final_espn_boxscore' and box.get('source') == official_url(row['id'], feed) and
                box.get('eventId') == row['id'].removeprefix('espn-basketball-') and box.get('start') == row['start'] and
                box.get('teamIds') == [str(row['aId']), str(row['bId'])] and box.get('score') == list(map(BOX['count'], row['score'])) and
                efficiency is not None and entry.get('efficiency') == efficiency)


TEAM_COUNTS = ('orb', 'drb', 'reb', 'ast', 'stl', 'blk', 'pf', 'tov', 'turnoverBasis')
PLAYER_FIELDS = PLAYERS['CORE_RECOVERY_KEYS'] | PLAYERS['SHOOTING_KEYS'] | {'MIN', 'seconds', 'PTS'}
PROFILE_FIELDS = ('position', 'height', 'weight', 'nationality', 'birthDate', 'photo')


def extend_verified_fields(old, incoming, allowed_fields):
    """Only flat values from validated records with matching identities."""
    if not isinstance(old, dict) or not isinstance(incoming, dict):
        raise ValueError('Invalid statistic record')
    result = dict(old)
    recovered, conflicts = [], []
    for field in sorted(allowed_fields):
        candidate = incoming.get(field)
        if candidate is None:
            continue
        previous = old.get(field)
        if previous is None:
            result[field] = candidate
            recovered.append(field)
        elif type(previous) is not type(candidate) or previous != candidate:
            conflicts.append(field)
    return {'record': dict(old) if conflicts else result,
            'recovered': [] if conflicts else recovered,
            'conflicts': conflicts, 'accepted': bool(recovered and not conflicts)}


def extend_team(old, incoming, score):
    extension = extend_verified_fields(old, incoming, TEAM_COUNTS)
    if extension['conflicts']:
        raise ValueError('Conflicting team count')
    merged, added = extension['record'], extension['recovered']
    # Made/attempted pairs are indivisible. Recheck the combined evidence,
    # since no single observation necessarily carried all three shooting pairs.
    for key in ('fg', 'three', 'ft'):
        pair = incoming.get(key)
        if pair is None:
            continue
        if merged.get(key) is None:
            merged[key] = pair
            added.append(key)
        elif merged[key] != pair:
            raise ValueError('Conflicting team shooting pair')
    if not added:
        return merged, added
    fg, three, ft = (merged.get(k) for k in ('fg', 'three', 'ft'))
    if fg and three:
        if three[0] > fg[0] or three[1] - three[0] > fg[1] - fg[0]:
            raise ValueError('Invalid combined team shooting pairs')
        if ft and 2 * fg[0] + three[0] + ft[0] != score:
            raise ValueError('Invalid combined team points')
    if all(k in merged for k in ('orb', 'drb', 'reb')) and merged['orb'] + merged['drb'] != merged['reb']:
        raise ValueError('Invalid combined team rebounds')
    return merged, added


def extend_player_record(player, fresh, key, allowed, stamp):
    extension = extend_verified_fields(player[key], fresh[key], allowed)
    if extension['conflicts']:
        raise ValueError('Conflicting player fields')
    if not extension['accepted']:
        return 0
    if key == 'stats' and not PLAYERS['valid_player_stats'](extension['record']):
        raise ValueError('Invalid combined player statistics')
    player[key] = extension['record']
    dates = player.setdefault('fieldObservedAt', {})
    if not isinstance(dates, dict):
        raise ValueError('Invalid retained player evidence dates')
    dates.update(dict.fromkeys(extension['recovered'], stamp))
    # MIN and its exact seconds conversion are one observed statistic.
    fields = set(extension['recovered'])
    return len(fields) - int({'MIN', 'seconds'} <= fields)


def extend_players(old, incoming):
    added = 0
    for team, fresh in zip(old['teams'], incoming['teams'], strict=True):
        if team['teamId'] != fresh['teamId']:
            raise ValueError('Player team mismatch')
        for player, candidate in zip(team['players'], fresh['players'], strict=True):
            for key in ('playerId', 'name', 'starter', 'didNotPlay'):
                if type(player[key]) is not type(candidate[key]) or player[key] != candidate[key]:
                    raise ValueError('Player identity or role mismatch')
            if not player['didNotPlay']:
                added += extend_player_record(player, candidate, 'stats', PLAYER_FIELDS, incoming['checkedAt'])
    return added


def extend_profiles(old, incoming):
    profiles = {p['playerId']: p for p in old['players']}
    if len(profiles) != len(old['players']):
        raise ValueError('Duplicate profile')
    added = 0
    for fresh in incoming['players']:
        player = profiles.get(fresh['playerId'])
        if player is None:
            player = {**fresh, 'fields': {}}
            old['players'].append(player)
        if player['name'] != fresh['name'] or player['teamId'] != fresh['teamId']:
            raise ValueError('Profile identity mismatch')
        added += extend_player_record(player, fresh, 'fields', PROFILE_FIELDS, incoming['checkedAt'])
    return added


def extend_summary(previous, incoming):
    """Stage an all-or-nothing extension after both boxes bound to the same fixture."""
    stamp = incoming['boxscore']['checkedAt']
    observed = BOX['instant'](stamp)
    for key in ('boxscore', 'playerBoxscore', 'playerProfiles', 'matchEvents'):
        if key not in previous:
            continue
        old = previous[key]
        checked = BOX['instant'](old['checkedAt'])
        if not checked or old['source'] != incoming['boxscore']['source']:
            raise ValueError('Unverified prior observation')
        if checked >= observed:
            return previous, {}
        if key in incoming and old['basis'] != incoming[key]['basis']:
            raise ValueError('Inconsistent evidence basis')
    if 'extendedAt' in previous:
        last_extension = BOX['instant'](previous['extendedAt'])
        if not last_extension:
            raise ValueError('Invalid retained extension date')
        if last_extension >= observed:
            return previous, {}

    result = deepcopy(previous)
    counts = Counter()
    box = result['boxscore']
    for i, team_id in enumerate(box['teamIds']):
        team, added = extend_team(box['teams'][i], incoming['boxscore']['teams'][i], box['score'][i])
        if added:
            box['teams'][i] = team
            observations = box.setdefault('teamFieldObservedAt', {})
            if not isinstance(observations, dict) or not isinstance(observations.setdefault(team_id, {}), dict):
                raise ValueError('Invalid retained team evidence dates')
            observations[team_id].update(dict.fromkeys(added, stamp))
            counts['teamFieldsRecovered'] += len(added) - int('tov' in added and 'turnoverBasis' in added)
    if counts['teamFieldsRecovered']:
        result['efficiency'] = BOX['efficiency'](box)

    # Each group retains its original checkedAt. Only new fields receive a
    # timestamp override, and an unchanged group never advances in freshness.
    for key, merge, count_key in (('playerBoxscore', extend_players, 'playerFieldsRecovered'),
                                  ('playerProfiles', extend_profiles, 'profileFieldsRecovered')):
        if key not in incoming:
            continue
        if key not in previous:
            result[key] = incoming[key]
            counts[key + 'Added'] += 1
        else:
            added = merge(result[key], incoming[key])
            if added:
                counts[count_key] += added
    if 'matchEvents' in incoming:
        if 'matchEvents' not in previous:
            result['matchEvents'] = incoming['matchEvents']
            counts['matchEventsAdded'] += 1
        elif any(previous['matchEvents'][k] != incoming['matchEvents'][k] for k in ('events', 'regulationPeriods')):
            raise ValueError('Conflicting play-by-play')
    if counts:
        result['extendedAt'] = stamp
    return result, counts


def collect(dist, day, summaries, fetch_ids=(), apply=False, now=None, fetch=fetch_summary, refresh_missing_players=False):
    clock = now or (lambda: datetime.now(timezone.utc))
    when = clock()
    if date.fromisoformat(day).isoformat() != day or len(fetch_ids) > MAX_FETCHES or len(set(fetch_ids)) != len(fetch_ids):
        raise ValueError('Use a Bangkok date and at most three unique ESPN fetch IDs')
    board_path = dist / 'sports-daily' / 'basketball' / (day + '.json.gz')
    original_board = read(board_path)
    eligible = canonical_rows(original_board, day, when)
    path = dist / 'sports-detail' / 'basketball' / 'boxscores' / (day + '.json.gz')
    scope = {'schema': 1, 'sport': 'basketball', 'date': day}
    existed = path.exists()
    saved = read(path) if existed else {**scope, 'matches': {}}
    if (not isinstance(saved, dict) or any(saved.get(k) != v for k, v in scope.items()) or
        not isinstance(saved.get('matches'), dict)):
        raise ValueError('Invalid retained box score date file')
    # Keep the original snapshot for the pre-write comparison. Extensions
    # are staged on deep copies and never mutate these retained entries.
    entries = dict(saved['matches'])
    counts = Counter()

    def ingest(doc, requested_id=None):
        meta = doc.get('header') if isinstance(doc, dict) else None
        mid = 'espn-basketball-' + str(meta.get('id')) if isinstance(meta, dict) else ''
        if mid not in eligible or (requested_id is not None and requested_id != mid):
            counts['rejected'] += 1
            return
        row, feed, year = eligible[mid]
        entry = normalize_summary(doc, row, feed, year, clock(), extending=mid in entries)
        if entry is None:
            counts['rejected'] += 1
            return
        entry = json.loads(json.dumps(entry))  # the same list representation as retained JSON
        if mid in entries:
            if not retained_for(entries[mid], row, feed, year, clock()):
                counts['conflicts'] += 1
                return
            try:
                entry, changes = extend_summary(entries[mid], entry)
            except (ValueError, KeyError, TypeError, IndexError):
                counts['conflicts'] += 1
                return
            if not changes:
                counts['retained'] += 1
                return
            counts.update(changes)
            counts['extendedEntries'] += 1
        entries[mid] = entry
        counts['accepted'] += 1

    for summary in summaries:
        ingest(summary)
    for mid in fetch_ids:
        if not isinstance(mid, str) or mid not in eligible:
            counts['rejected'] += 1
            continue
        row, feed, year = eligible[mid]
        if mid in entries:
            valid = retained_for(entries[mid], row, feed, year, clock())
            if not (valid and refresh_missing_players and (PLAYERS['missing_player_stats'](entries[mid].get('playerBoxscore')) or not entries[mid].get('matchEvents'))):
                counts['retained' if valid else 'conflicts'] += 1
                continue
        counts['requests'] += 1
        try:
            ingest(fetch(official_url(mid, feed), clock), requested_id=mid)
        except HTTPError as error:
            counts['http_' + str(error.code)] += 1
            if error.code in (401, 403, 429):
                break
        except (OSError, URLError, ValueError):
            counts['fetch_failed'] += 1
    written = bool(apply and counts['accepted'])
    if written:
        if read(board_path) != original_board:
            raise ValueError('Daily fixture snapshot changed during box score collection')
        if path.exists() != existed or (existed and read(path) != saved):
            raise ValueError('Retained box scores changed during collection')
        saved = {**saved, 'matches': entries}
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix('.tmp')
        temp.write_bytes(gzip.compress(json.dumps(saved, separators=(',', ':')).encode(), mtime=0))
        temp.replace(path)
        if read(path) != saved:
            raise RuntimeError('Box score snapshot readback failed')
    return {'date': day, 'verifiedEntries': sum(retained_for(entries.get(mid), *fixture, clock())
                                               for mid, fixture in eligible.items()),
            'requests': counts['requests'], **counts, 'written': written}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--date', required=True, help='Date on the Bangkok fixture board')
    parser.add_argument('--summary', action='append', default=[], type=Path, help='Retained ESPN Summary JSON with source and checkedAt')
    parser.add_argument('--fetch-id', action='append', default=[], help='Fetch an exact ESPN fixture ID missing a retained summary')
    parser.add_argument('--apply', action='store_true', help='Save the verified public date asset')
    args = parser.parse_args()
    try:
        day = date.fromisoformat(args.date).isoformat()
        with EXCLUSIVE('basketball-boxscores-' + day) if args.apply else nullcontext(True) as locked:
            if not locked:
                parser.error('Another writer is updating this basketball box score date')
            report = collect(ROOT / 'dist', day, [read(p) for p in args.summary], args.fetch_id, args.apply)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    print(json.dumps(report))


if __name__ == '__main__':
    main()
