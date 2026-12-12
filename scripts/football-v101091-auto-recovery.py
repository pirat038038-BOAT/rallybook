"""Recover missing football cells from retained, exactly bound observations."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import datetime as dt
import gzip
import json
from pathlib import Path
import runpy
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
A = runpy.run_path(str(ROOT / 'scripts/football-v913-column-audit.py'))
NATIVE = runpy.run_path(str(ROOT / 'scripts/football-daily-field-recovery.py'))
META = ('date', 'time', 'country', 'competition', 'tournament', 'gender',
        'discipline', 'round', 'season', 'a', 'b')
STATUS = {'scheduled', 'live', 'completed', 'cancelled', 'postponed', 'abandoned', 'walkover'}
GENDER = {'men', 'women', 'mixed'}
VIEWS = ('overall', 'home', 'away')
STATS = ('rank', 'played', 'wins', 'draws', 'losses', 'points', 'for', 'against', 'difference')
ALIASES = {'for': 'goalsFor', 'against': 'goalsAgainst', 'difference': 'goalDifference'}
MARKETS = {'doubleChanceQuote': ('1X', '12', 'X2'),
           'asianHandicapQuote': ('A', 'B'), 'goalsTotalQuote': ('Over', 'Under')}
PROVENANCE = ('teamId', 'provider', 'source', 'checkedAt', 'season', 'seasonYear', 'scope', 'gender', 'league')
IDENTITY = ('id', 'provider', 'aId', 'bId', 'start')


def native_id(value):
    return type(value) in (int, str) and A['text'](str(value)) and str(value) not in ('0', '-1', '-2')


def timestamp(value):
    return A['stamp'](value)


def trusted_source(value):
    # Evidence is already publishable. Do not copy request URLs with credentials.
    if not isinstance(value, str):
        return False
    try:
        url = urlsplit(value)
        return (url.scheme == 'https' and url.hostname and url.username is None
                and not any(key in url.query.lower() for key in ('key=', 'token=', 'secret=', 'password=', 'auth=')))
    except ValueError:
        return False


def binding(row, day):
    if (row.get('supplemental') or row.get('sourceConflicts')
            or row.get('kickoffConfirmed') is False or not all(native_id(row.get(k)) for k in IDENTITY[:-1])):
        return None
    team_ids = tuple(str(row[k]) for k in ('aId', 'bId'))
    kickoff = timestamp(row.get('start'))
    if (team_ids[0] == team_ids[1] or kickoff is None
            or kickoff.astimezone(A['TZ']).date().isoformat() != day
            or (A['text'](row.get('date')) and row['date'] != day)):
        return None
    # ESPN's native league slug and season are explicit even when the fixture
    # row has no season or display league. Other providers need explicit scope.
    league = row.get('competitionId')
    year = row.get('seasonYear')
    if row['provider'] == 'ESPN':
        contexts = A['seq'](row.get('sourceContexts'))
        scopes = {(c['leagueSlug'], c['seasonYear']) for c in contexts
                  if isinstance(c, dict) and c.get('provider') == 'ESPN'
                  and A['text'](c.get('leagueSlug')) and type(c.get('seasonYear')) is int
                  and c.get('feed') == 'soccer/' + c['leagueSlug']
                  and c.get('tableKey') == f"ESPN|soccer/{c['leagueSlug']}|{c['seasonYear']}"
                  and c.get('teamIds') == list(team_ids) and c.get('source') == row.get('source')}
        if len(scopes) != 1:
            return None
        native_league, native_year = next(iter(scopes))
        if (league is not None and league != native_league) or (year is not None and year != native_year):
            return None
        league, year = native_league, native_year
    if not native_id(league) or type(year) is not int or not 1900 <= year <= 2200:
        return None
    return (row['id'], row['provider'], *team_ids, kickoff, str(league), year)


def blank(value):
    return value is None or (isinstance(value, str) and not A['text'](value))


def same_metadata(left, right):
    fields = ('a', 'b', 'competition', 'tournament', 'gender', 'season', 'country',
              'discipline', 'round', 'competitionType', 'footballFormat', 'teamCategory')
    return all(blank(left.get(k)) or blank(right.get(k)) or left[k] == right[k] for k in fields)


def observed(obj, now, lower=None):
    since = timestamp(obj.get('checkedAt'))
    return since is not None and since <= now and (lower is None or lower <= since)


def metadata(row, prior, kickoff, changes):
    evidence = A['obj'](prior.get('fieldEvidence'))
    for field in META:
        value = prior.get(field)
        if not blank(row.get(field)) or not A['text'](value):
            continue
        if field == 'date' and value != kickoff.astimezone(A['TZ']).date().isoformat():
            continue
        if field == 'time' and value != kickoff.astimezone(A['TZ']).strftime('%H:%M'):
            continue
        if field == 'gender' and value not in GENDER:
            continue
        if field == 'round' and (row.get('roundConflict') or prior.get('roundConflict')
                                 or row.get('roundBasis') not in (None, '', prior.get('roundBasis'))):
            continue
        if field == 'country' and (prior.get('countryBasis') not in ('league', 'venue')
                                   or row.get('countryBasis') not in (None, '', prior['countryBasis'])):
            continue
        if field == 'discipline' and value != 'teams':
            continue
        # An imported field may have been inferred with a different binding.
        # Only native observations and the reviewed same-provider proof qualify.
        proof = evidence.get(field)
        if proof is not None and (not isinstance(proof, dict) or proof.get('provider') != prior['provider']
                                  or proof.get('sourceMatchId') != prior['id']
                                  or proof.get('source') != prior['source']
                                  or timestamp(proof.get('checkedAt')) != timestamp(prior['checkedAt'])):
            continue
        row[field] = value
        if field == 'country':
            row['countryBasis'] = prior['countryBasis']
        if field == 'round' and A['text'](prior.get('roundBasis')):
            row['roundBasis'] = prior['roundBasis']
        row.setdefault('fieldEvidence', {}).update({
            field: dict(provider=prior['provider'], source=prior['source'], checkedAt=prior['checkedAt'],
                        sourceMatchId=prior['id'], basis='exact retained fixture')
        })
        changes.add(field)


def standing_values(table, view):
    result = dict(A['obj'](A['obj'](table.get('views')).get(view)))
    if view == 'overall':
        for field in STATS:
            value = table.get(ALIASES.get(field, field))
            if value is not None:
                if result.get(field) is not None and result[field] != value:
                    return None
                result[field] = value
    return {k: result[k] for k in STATS if result.get(k) is not None}


def valid_stats(values):
    if values is None:
        return False
    for k, v in values.items():
        if k in ('points', 'difference'):
            if not A['number'](v) or int(v) != v:
                return False
        elif not A['count'](v) or (k == 'rank' and v == 0):
            return False
    for total, pieces, combine in (
        ('played', ('wins', 'draws', 'losses'), lambda w, d, l: w+d+l),
        ('difference', ('for', 'against'), lambda gf, ga: gf-ga),
    ):
        if total in values and all(k in values for k in pieces):
            if values[total] != combine(*(values[k] for k in pieces)):
                return False
    return True


def standings(row, prior, key, now, changes, rejects):
    kickoff, league, year = key[-3:]
    old = row.get('standings')
    if old is not None and (not isinstance(old, list) or len(old) != 2):
        return
    output = list(old or [None, None])
    # Other providers' promoted/relegated and cross-provider joins remain the
    # responsibility of their approved, existing standings adapters.
    if row['provider'] != 'ESPN' or row.get('gender') not in GENDER:
        return
    for i, side in enumerate(('A', 'B')):
        earlier = A['getside'](prior.get('standings'), i)
        current = A['getside'](output, i)
        if not earlier:
            continue
        at = timestamp(earlier.get('checkedAt'))
        source = earlier.get('source')
        if (earlier.get('provider') != row['provider'] or str(earlier.get('teamId')) != key[2+i]
                or earlier.get('seasonYear') != year or not at or at > now
                or not dt.timedelta(0) <= kickoff-at <= dt.timedelta(days=14)
                or not trusted_source(source)
                or not source.startswith(f'https://site.api.espn.com/apis/v2/sports/soccer/{league}/standings?season={year}&')
                or earlier.get('gender') not in (None, '', row['gender'])
                or not all(A['text'](earlier.get(k)) for k in ('scope', 'season'))):
            rejects['standing_binding_or_observation'] += 1
            continue
        # Mixing two different standings receipts can fabricate a season record.
        if current and any(current.get(k) != earlier.get(k) for k in PROVENANCE):
            rejects['different_standing_receipt'] += 1
            continue
        views = current.get('views')
        if views is not None and (not isinstance(views, dict)
                                  or any(v is not None and not isinstance(v, dict) for v in views.values())):
            rejects['malformed_standing_views'] += 1
            continue
        staged = deepcopy(current) or {k: earlier[k] for k in (*PROVENANCE, 'name', 'aliases', 'basis', 'unit') if k in earlier}
        applied = set()
        for view in VIEWS:
            old_values, new_values = standing_values(current, view), standing_values(earlier, view)
            if (not valid_stats(old_values) or not valid_stats(new_values)
                    or any(v != new_values[k] for k, v in old_values.items() if k in new_values)
                    or not valid_stats({**old_values, **new_values})):
                rejects['standing_conflict_or_arithmetic'] += 1
                applied.clear()
                break
            for field in new_values.keys() - old_values.keys():
                value = new_values[field]
                if staged.get('views') is None:
                    staged['views'] = {}
                if staged['views'].get(view) is None:
                    staged['views'][view] = {}
                staged['views'][view][field] = value
                if view == 'overall':
                    staged[ALIASES.get(field, field)] = value
                applied.add(f'{view}.{field}{side}')
        if applied:
            output[i] = staged
            changes.update(applied)
    if any(output):
        row['standings'] = output


def results(row, prior, kickoff, now, changes, rejects):
    if prior.get('status') != 'completed' or not observed(prior, now, kickoff):
        return
    if row.get('status') not in ('completed', None, ''):
        return
    if not A['pair'](prior.get('score')):
        return
    scores = tuple(map(int, prior['score']))
    winner = prior.get('winner')
    # Tied regulation finals can have a separate winner (e.g. shootout).
    # Do not assign a tie-break winner without the existing verified detail.
    winner_valid = (type(winner) is int and
                    ((winner == 1 and scores[0] > scores[1]) or (winner == 2 and scores[1] > scores[0]))
                    or winner == 'draw' and scores[0] == scores[1])
    current_score = row.get('score')
    current_missing = current_score is None or current_score == [None, None] or current_score == []
    if ((not current_missing and (not A['pair'](current_score) or tuple(map(int, current_score)) != scores))
            or (row.get('winner') is not None and row['winner'] != winner)):
        rejects['result_conflict'] += 1
        return
    if blank(row.get('status')) and winner_valid:
        row['status'] = 'completed'
        changes.add('status')
    if row.get('status') != 'completed':
        return
    if current_missing:
        row['score'] = deepcopy(prior['score'])
        changes.add('score')
    if row.get('winner') is None and winner_valid:
        row['winner'] = winner
        changes.add('winner')
    candidate = deepcopy(row)
    if NATIVE['retain_regulation_halves'](candidate, prior, now):
        row['matchMetadata'] = candidate['matchMetadata']
        changes.update(('firstHalf', 'secondHalf'))


def declared_market(quote, row, kickoff, now):
    if not observed(quote, now) or not native_id(quote.get('provider')):
        return False
    at = timestamp(quote.get('quotedAt')) if quote.get('quotedAt') is not None else timestamp(quote.get('checkedAt'))
    if not at or at > timestamp(quote['checkedAt']):
        return False
    # Only retained pre-match observations enter this recovery path. Other
    # adapters remain responsible for verifying current in-play market clocks.
    if quote.get('stage') != 'prematch' or quote.get('period') != 'match' or at >= kickoff:
        return False
    identity = quote.get('dailyBinding') or quote.get('rowBinding')
    return isinstance(identity, dict) and all(identity.get(k) == row[k] for k in IDENTITY)


def odds(row, prior, kickoff, now, changes, rejects):
    if row.get('status') in ('cancelled', 'postponed', 'abandoned', 'walkover'):
        return
    for field, selections in MARKETS.items():
        if row.get(field) is not None:
            continue
        quote = A['obj'](prior.get(field))
        if not quote:
            continue
        line = quote.get('line')
        if (not declared_market(quote, prior, kickoff, now) or not A['text'](quote.get('bookmaker'))
                or not all(A['price'](A['obj'](quote.get('prices')).get(s)) for s in selections)
                or (field != 'doubleChanceQuote' and not A['number'](line))
                or (field == 'goalsTotalQuote' and line < 0)):
            rejects['market_binding_or_timestamp'] += 1
            continue
        row[field] = deepcopy(quote)
        changes.add(field)
    info = A['obj'](prior.get('priceInfo'))
    p = A['seq'](prior.get('prices'))
    current = row.get('prices')
    if row.get('priceInfo') is not None or current not in (None, [], [None, None]) or not info:
        return
    if (not declared_market(info, prior, kickoff, now) or info.get('market') != 'match_winner'
            or not trusted_source(info.get('source')) or len(p) != 2 or not all(A['price'](v) for v in p)
            or not A['price'](info.get('draw')) or info.get('sameBookmaker') is not True):
        rejects['winner_market_binding_or_timestamp'] += 1
        return
    sides = A['seq'](info.get('sides'))
    if (len(sides) != 2 or not all(A['obj'](s).get('price') == v for s, v in zip(sides, p))
            or not A['text'](info.get('drawBookmaker'))
            or any(s.get('bookmaker') != info['drawBookmaker'] for s in sides)):
        rejects['winner_market_inconsistent'] += 1
        return
    row['prices'] = p[:]
    row['priceInfo'] = {**deepcopy(info), 'retainedPrematch': True}
    changes.update(('priceA', 'priceX', 'priceB'))


def index(boards):
    by_id = defaultdict(list)
    for day, board in boards.items():
        if board.get('sport') != 'football' or board.get('date') != day or not isinstance(board.get('matches'), list):
            raise ValueError(f'Invalid canonical football board {day}')
        for row in board['matches']:
            if isinstance(row, dict) and native_id(row.get('id')):
                by_id[row['id']].append((day, row))
    return by_id


def recover(before, after, now, archives=()):
    """Plan recovery without modifying inputs. Conflicting donors cannot win by priority."""
    donors = [index(source) for source in (before, *archives)]
    targets = index(after)
    output = {}
    rejects = Counter()
    columns = Counter()
    for mid, entries in targets.items():
        evidence = [candidate for source in donors for candidate in source.get(mid, ())]
        if not evidence:
            rejects['no_retained_observation'] += 1
            continue
        if len(entries) != 1 or any(len(source.get(mid, ())) > 1 for source in donors):
            rejects['duplicate_match_id'] += 1
            continue
        day, row = entries[0]
        key = binding(row, day)
        if key is None or any(day != d or key != binding(v, d) for d, v in evidence):
            rejects['identity_or_scope_unverified'] += 1
            continue
        if any(not same_metadata(a, b) for a in (row, *(v for _, v in evidence)) for _, b in evidence):
            rejects['metadata_conflict'] += 1
            continue
        finals = {tuple(map(int, v['score'])) for v in (row, *(v for _, v in evidence))
                  if v.get('status') == 'completed' and A['pair'](v.get('score'))}
        if len(finals) > 1:
            rejects['result_conflict'] += 1
            continue
        if not observed(row, now) or not all(observed(v, now) and trusted_source(v.get('source')) for _, v in evidence):
            rejects['observation_unverified'] += 1
            continue
        # Evaluate each retained observation independently. Choose the highest
        # priority one when they agree; absence alone is not disagreement.
        proposals = []
        for _, prior in evidence:
            candidate, changed = deepcopy(row), set()
            if candidate.get('fieldEvidence') is None:
                candidate.pop('fieldEvidence', None)
            if not isinstance(candidate.get('fieldEvidence', {}), dict):
                rejects['malformed_field_evidence'] += 1
                break
            metadata(candidate, prior, key[-3], changed)
            standings(candidate, prior, key, now, changed, rejects)
            results(candidate, prior, key[-3], now, changed, rejects)
            odds(candidate, prior, key[-3], now, changed, rejects)
            if changed:
                proposals.append((candidate, changed))
        else:
            if not proposals:
                continue
            # Any competing non-identical patch needs review. This also avoids
            # stitching composite statistics or odds from separate receipts.
            candidate, changed = proposals[0]
            if any(candidate != v for v, _ in proposals[1:]):
                rejects['candidate_conflict'] += 1
                continue
            candidate['retainedRecovery'] = {
                **A['obj'](row.get('retainedRecovery')),
                **{k: dict(basis='retained_exact_fixture', verifiedAt=now.isoformat()) for k in sorted(changed)},
            }
            output[mid] = (day, candidate)
            columns.update(changed)
    return output, dict(targetFixtures=len(targets), recoveredFixtures=len(output),
                        verifiedRecoveredCells=sum(columns.values()), recoveredByColumn=dict(columns),
                        rejectedCandidates=dict(rejects), networkRequests=0)


def write_plan(root, after, plan):
    patches = defaultdict(dict)
    for mid, (day, row) in plan.items():
        patches[day][mid] = row
    for day, rows in patches.items():
        path = root / 'dist/sports-daily/football' / (day + '.json.gz')
        current = A['read'](path)
        if current != after[day]:
            raise ValueError(f'Football snapshot changed during recovery: {day}')
        updated = {**current, 'matches': [rows.get(row.get('id'), row) if isinstance(row, dict) else row
                                          for row in current['matches']]}
        data = gzip.compress(json.dumps(updated, ensure_ascii=False, separators=(',', ':')).encode(), mtime=0)
        replace(path, data)


def replace(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        tmp = Path(file.name)
    try:
        tmp.write_bytes(data)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--before-root', type=Path, required=True)
    parser.add_argument('--target-root', type=Path, default=ROOT)
    parser.add_argument('--archive-root', action='append', type=Path, default=[])
    parser.add_argument('--date', required=True, action='append', type=dt.date.fromisoformat)
    parser.add_argument('--apply', action='store_true', help='Write validated football boards after planning')
    args = parser.parse_args()
    capture = runpy.run_path(str(ROOT / 'scripts/football-v10102-data-loss-audit.py'))['capture']
    days = [d.isoformat() for d in args.date]
    before, after = (capture(days, root) for root in (args.before_root, args.target_root))
    archives = [capture(days, root) for root in args.archive_root]
    plan, report = recover(before, after, dt.datetime.now(dt.timezone.utc), archives)
    if args.apply:
        write_plan(args.target_root, after, plan)
    print(json.dumps({**report, 'mode': 'apply' if args.apply else 'dry_run',
                      'canonicalBoardsWritten': len({day for day, _ in plan.values()}) if args.apply else 0},
                     ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    main()
