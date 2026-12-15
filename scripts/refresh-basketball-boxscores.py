"""Import a verified ESPN Summary for an existing basketball fixture."""
import argparse
from collections import Counter
from contextlib import nullcontext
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


def normalize_summary(doc, row, feed, year, now):
    header = doc.get('header') if isinstance(doc, dict) else None
    if not isinstance(header, dict) or doc.get('source') != official_url(row['id'], feed):
        return None
    checked = BOX['instant'](doc.get('checkedAt'))
    if not checked or not BOX['instant'](row['start']) <= checked <= now or header.get('timeValid') is False:
        return None
    season, league = header.get('season'), header.get('league')
    if (not isinstance(season, dict) or season.get('year') != year or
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
    if parsed is None or not all(parsed['teams']):
        return None
    entry = {'provider': 'ESPN', 'feed': feed, 'seasonYear': year, 'boxscore': parsed,
             'efficiency': BOX['efficiency'](parsed)}
    players = PLAYERS['parse_players'](doc, parsed)
    if players is not None:
        entry['playerBoxscore'] = {**players, 'source': parsed['source'], 'checkedAt': parsed['checkedAt']}
        profiles = PLAYERS['player_profile_observations'](doc, players)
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


def can_extend(entry, new):
    # Keep the original observation when an identical/partial payload arrives.
    # A newer complete superset must agree with each previously verified field.
    old_stats, new_stats = (e['boxscore']['teams'] for e in (entry, new))
    return (BOX['instant'](new['boxscore']['checkedAt']) > BOX['instant'](entry['boxscore']['checkedAt']) and
            all(all(key in fresh and fresh[key] == value for key, value in old.items()) for old, fresh in zip(old_stats, new_stats)) and
            (any(len(fresh) > len(old) for old, fresh in zip(old_stats, new_stats)) or
             ('playerBoxscore' not in entry and 'playerBoxscore' in new) or
             PLAYERS['player_stats_extension'](entry.get('playerBoxscore'),new.get('playerBoxscore')) or
             ('playerProfiles' not in entry and 'playerProfiles' in new) or
             ('matchEvents' not in entry and 'matchEvents' in new)))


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
    saved = read(path) if path.exists() else {**scope, 'matches': {}}
    if (not isinstance(saved, dict) or any(saved.get(k) != v for k, v in scope.items()) or
        not isinstance(saved.get('matches'), dict)):
        raise ValueError('Invalid retained box score date file')
    entries = saved['matches']
    counts = Counter()

    def ingest(doc):
        meta = doc.get('header') if isinstance(doc, dict) else None
        mid = 'espn-basketball-' + str(meta.get('id')) if isinstance(meta, dict) else ''
        if mid not in eligible:
            counts['rejected'] += 1
            return
        row, feed, year = eligible[mid]
        entry = normalize_summary(doc, row, feed, year, clock())
        if entry is None:
            counts['rejected'] += 1
            return
        entry = json.loads(json.dumps(entry))  # the same list representation as retained JSON
        if mid in entries:
            if not retained_for(entries[mid], row, feed, year, clock()):
                counts['conflicts'] += 1
                return
            previous = entries[mid]['boxscore']['teams']
            if any(any(key in new and new[key] != value for key, value in old.items())
                   for old, new in zip(previous, entry['boxscore']['teams'])):
                counts['conflicts'] += 1
                return
            if 'playerBoxscore' in entries[mid]:
                # Preserve an older independently observed lineup. A conflicting
                # new player payload cannot replace accepted player evidence.
                prior_players=entries[mid]['playerBoxscore']
                fresh_players=entry.get('playerBoxscore')
                if fresh_players is not None and PLAYERS['player_stats_extension'](prior_players,fresh_players):
                    # Never replace a newer player observation with an older one.
                    if BOX['instant'](fresh_players['checkedAt']) <= BOX['instant'](prior_players['checkedAt']):
                        counts['retained'] += 1
                        return
                elif fresh_players is not None and {k:v for k,v in fresh_players.items() if k!='checkedAt'}!={k:v for k,v in prior_players.items() if k!='checkedAt'}:
                    counts['conflicts'] += 1
                    return
                else:
                    entry['playerBoxscore']=prior_players
            # Metadata is a separate dated observation, not a change to
            # the previously reconciled player statistics.
            if 'playerProfiles' in entries[mid]:
                entry['playerProfiles']=entries[mid]['playerProfiles']
            if 'matchEvents' in entries[mid]:
                prior_events=entries[mid]['matchEvents']
                fresh_events=entry.get('matchEvents')
                if fresh_events is not None and {k:v for k,v in fresh_events.items() if k!='checkedAt'}!={k:v for k,v in prior_events.items() if k!='checkedAt'}:
                    counts['conflicts'] += 1
                    return
                entry['matchEvents']=prior_events
            if not can_extend(entries[mid], entry):
                counts['retained'] += 1
                return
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
            ingest(fetch(official_url(mid, feed), clock))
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
