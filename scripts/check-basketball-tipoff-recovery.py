"""Exercise ESPN basketball schedule corrections through the offline hourly publication bundle."""
import datetime as dt
import gzip
import json
import runpy
import unittest
from copy import deepcopy
from pathlib import Path

H = runpy.run_path(str(Path(__file__).with_name('hourly-sport-recovery.py')))
W = H['BASKETBALL_WINDOW']
NOW = dt.datetime.fromisoformat('2025-12-31T10:15:00+07:00')
STAMP = (NOW - dt.timedelta(minutes=4)).isoformat()
PREVIOUS = (NOW - dt.timedelta(hours=1)).isoformat()
EARLIER = (NOW - dt.timedelta(hours=3)).isoformat()
DAYS = [NOW.date() + dt.timedelta(days=n) for n in (2, 3)]
OLD, NEXT = map(str, DAYS)
FEED = 'basketball/mens-college-basketball'
MID = 'espn-basketball-401925719'
HISTORY = 'sports-detail/basketball/history.json.gz'


def daily(day):
    return f'sports-daily/basketball/{day}.json.gz'


def form(day):
    return f'sports-detail/basketball/form/{day}.json.gz'


def fixture(mid, start, stamp, teams, confirmed=True):
    local = dt.datetime.fromisoformat(start).astimezone(H['TZ'])
    source = 'https://www.espn.com/mens-college-basketball/game/_/gameId/' + mid.rsplit('-', 1)[1]
    league = "NCAA Men's Basketball"
    ctx = dict(provider='ESPN', feed=FEED, teamIds=list(teams), leagueName=league, seasonYear=2026,
               leagueSlug='mens-college-basketball', source=source, tableKey=f'ESPN|{FEED}|2026')
    row = dict(id=mid, date=str(local.date()), start=start, time=local.strftime('%H:%M') if confirmed else None,
               kickoffConfirmed=confirmed, status='scheduled', statusDetail='Scheduled' if confirmed else '1/2 - TBD',
               a='Team ' + teams[0], b='Team ' + teams[1], aId=teams[0], bId=teams[1], competition=league,
               country='United States', gender='men', discipline='teams', source=source, provider='ESPN',
               sourceContexts=[ctx], checkedAt=stamp, score=[None, None], winner=None, periodScores=[[], []],
               prices=[None, None], priceQuotes=[])
    W['metadata'](row, FEED, dict(id='41', season=dict(year=2026, displayName='2025-26')), dict(timeValid=confirmed))
    assert H['BASKETBALL_RECORDS']['context'](row, allow_pending=True) == ctx
    return row


def scoped(rows):
    boards = []
    for day in [DAYS[0] - dt.timedelta(days=1), *DAYS]:
        observed = [r for r in rows if r['start'][:10] == str(day)]
        url = f'https://site.api.espn.com/apis/site/v2/sports/{FEED}/scoreboard?dates={day:%Y%m%d}&limit=1000&groups=50'
        board = dict(provider='ESPN', feed=FEED, date=str(day), source=url, status='ok',
                     accepted=len(observed), events=len(observed), rejected=[])
        W['observations'](observed, board)
        boards.append(board)
    return W['local_reports'](boards, DAYS)


def index(rows, observed, stamp):
    sports = {sport: dict(dates={}, sources=[]) for sport in H['SPORTS']}
    files = {H['INDEX']: dict(sports=sports, updatedAt=stamp)}
    meta = sports['basketball']
    meta.update(lastAttemptAt=stamp, sources=scoped(observed))
    for date in (OLD, NEXT):
        selected = [r for r in rows if r['date'] == date]
        meta['dates'][date] = dict(matches=len(selected), checkedAt=stamp, connectionStatus='partial', tournaments=1)
        files[daily(date)] = dict(sport='basketball', date=date, matches=selected, attemptedAt=stamp,
                                  connectionStatus='partial', providerCounts={'ESPN': len(selected)})
    return files


def reader(files):
    def read(path):
        if path not in files:
            raise FileNotFoundError(path)
        raw = H['encoded'](files[path])
        return gzip.compress(raw, mtime=0) if path.endswith('.gz') else raw
    return read


class Scenario:
    def __init__(self, same_day=False):
        self.day = OLD if same_day else NEXT
        teams = ['50', '2065']
        self.before = fixture(MID, OLD + 'T05:00Z', EARLIER, teams, confirmed=same_day)
        self.after = fixture(MID, OLD + ('T06:00Z' if same_day else 'T20:30Z'), STAMP, teams)
        aux = [fixture(f'espn-basketball-{401900000+i}', day + 'T08:00Z', PREVIOUS,
                       [str(100+i), str(200+i)]) for i, day in enumerate((OLD, NEXT))]
        prior = [*aux, self.before]
        # Only a correction to a previously confirmed game needs two matching observations.
        self.old = index(prior, [*aux, dict(self.after, checkedAt=PREVIOUS)] if same_day else prior, PREVIOUS)
        details = [H['direct_detail']('basketball', deepcopy(r)) for r in prior]
        self.old[HISTORY] = dict(sport='basketball', lookup={r['id']: r['id'] for r in details},
                                 matches=details, reversedAliases=[], coverage=dict(records=len(prior)))
        for day in (OLD, NEXT):
            self.old[form(day)] = dict(matches={r['id']: dict(
                ids=[r['aId'], r['bId']], start=r['start'], keys=[r['aKey'], r['bKey']], cutoffDate=day,
                basis='verified_archive_before_fixture_date' if r['kickoffConfirmed'] else 'closed_season_only_pending_tipoff',
                previous=[None, None], records=[None, None], hourlyFormEvidence={})
                for r in details if r['date'] == day})
        self.observed = [*(dict(a, checkedAt=STAMP) for a in aux), self.after]
        # The collector retains old unconfirmed rows. They have no current source receipt.
        self.new = index(self.observed if same_day else [*self.observed, deepcopy(self.before)], self.observed, STAMP)
        self.meta = self.new[H['INDEX']]['sports']['basketball']

    def publish(self):
        assets, status = H['bundle'](reader(self.old), reader(self.new), NOW, dict(state='retired_archive_only'))
        files = dict(self.old)
        for key, raw in assets.items():
            files[key] = json.loads(gzip.decompress(raw) if key.endswith('.gz') else raw)
        return files, status['sports']['basketball']


class TipoffRecovery(unittest.TestCase):
    def assert_transition(self, case):
        files, outcomes = case.publish()
        dates = files[H['INDEX']]['sports']['basketball']['dates']
        for day in (OLD, NEXT):
            board = files[daily(day)]
            count = 2 if day == case.day else 1
            self.assertEqual(outcomes[day]['state'], 'recovered')
            self.assertEqual(len(board['matches']), count)
            self.assertEqual(board['providerCounts'], {'ESPN': count})
            self.assertEqual(dates[day]['matches'], count)
            self.assertEqual(dates[day]['tournaments'], 1)
            self.assertEqual(outcomes[day]['matches'], count)
            self.assertEqual(board['hourlyRecovery']['matches'], count)
            self.assertEqual({r['id'] for r in board['matches']}, set(files[form(day)]['matches']))
            self.assertEqual(sum(r['id'] == MID for r in board['matches']), int(day == case.day))
            self.assertTrue(all(r['date'] == day and r['checkedAt'] == STAMP for r in board['matches']))
        saved = files[daily(OLD)]['supersededFixtures']
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['previous'], case.before)
        history = files[HISTORY]
        self.assertEqual(history['lookup'][MID], MID)
        self.assertEqual(len(history['matches']), 3)
        for source in (files[daily(case.day)], history):
            rows = [r for r in source['matches'] if r['id'] == MID]
            self.assertEqual(len(rows), 1)
            for key in ('id', 'date', 'start', 'time', 'kickoffConfirmed', 'status', 'checkedAt', 'source', 'aId', 'bId'):
                self.assertEqual(rows[0][key], case.after[key], key)
            self.assertEqual(rows[0]['fieldEvidence']['time'], case.after['fieldEvidence']['time'])
        moved = files[form(case.day)]['matches'][MID]
        self.assertEqual(moved['start'], case.after['start'])
        self.assertEqual(moved['cutoffDate'], case.day)
        self.assertEqual(moved['records'], [None, None])
        self.assertEqual(moved['ids'], ['50', '2065'])

    def assert_retained(self, case):
        files, outcomes = case.publish()
        rows = [r for day in (OLD, NEXT) for r in files[daily(day)]['matches'] if r['id'] == MID]
        self.assertEqual(rows, [case.before])
        self.assertFalse(files[daily(OLD)].get('supersededFixtures'))
        self.assertEqual([r for r in files[HISTORY]['matches'] if r['id'] == MID],
                         [r for r in case.old[HISTORY]['matches'] if r['id'] == MID])
        self.assertEqual(files[form(OLD)]['matches'][MID], case.old[form(OLD)]['matches'][MID])
        self.assertNotIn(MID, files[form(NEXT)]['matches'])
        # An unrelated game still advances even when the move cannot be published.
        self.assertTrue(any(outcomes[day]['state'] == 'recovered' and any(
            r['id'] != MID and r['checkedAt'] == STAMP for r in files[daily(day)]['matches']) for day in (OLD, NEXT)))

    def test_confirmed_tipoff_moves_provisional_game_to_next_bangkok_day(self):
        case = Scenario()
        self.assertEqual(case.after['time'], '03:30')
        self.assert_transition(case)

    def test_same_day_change_requires_two_independent_observations(self):
        self.assert_transition(Scenario(same_day=True))
        for replacement in (None, EARLIER, STAMP):
            case = Scenario(same_day=True)
            receipt = case.old[H['INDEX']]['sports']['basketball']['sources'][0]['observations']
            if replacement is None:
                del receipt[MID]
            else:
                receipt[MID][-1] = replacement
            self.assert_retained(case)
        case = Scenario(same_day=True)
        prior = case.old[H['INDEX']]['sports']['basketball']['sources'][0]
        prior['observations'][MID][1] = case.before['start']
        self.assert_retained(case)

    def test_failed_missing_or_conflicting_receipts_do_not_move_a_game(self):
        for side in (0, 1):
            case = Scenario()
            case.meta['sources'][side]['status'] = 'failed'
            self.assert_retained(case)
        case = Scenario()
        case.meta['sources'] = scoped(case.observed[:-1])
        self.assert_retained(case)
        case = Scenario()
        case.meta['sources'] = scoped([*case.observed, dict(case.before, checkedAt=STAMP)])
        self.assert_retained(case)
        case = Scenario()
        del case.new[daily(NEXT)]
        self.assert_retained(case)
        case = Scenario()
        case.new[daily(NEXT)]['matches'].remove(case.after)
        case.meta['dates'][NEXT]['matches'] -= 1
        self.assert_retained(case)

    def test_invalid_time_evidence_and_changed_team_identity(self):
        for patch in (dict(kickoffConfirmed=False), dict(time='03:31'), dict(fieldEvidence={}),
                      dict(sourceConflicts=True), dict(a='Different'), dict(competition='Other league'),
                      dict(gender='women'), dict(status='cancelled'), dict(score=['0', '0'])):
            with self.subTest(patch=patch):
                case = Scenario()
                case.after.update(patch)
                self.assert_retained(case)
        case = Scenario()
        case.after['fieldEvidence']['time']['checkedAt'] = PREVIOUS
        self.assert_retained(case)
        case = Scenario()
        case.after['aId'] = '30'
        case.after['sourceContexts'][0]['teamIds'][0] = '30'
        case.after['fieldEvidence']['time']['sourceTeamIds'][0] = '30'
        case.meta['sources'] = scoped(case.observed)
        self.assert_retained(case)

    def test_preserve_prices_aliases_and_reversed_mappings(self):
        for patch in (dict(prices=[1.8, 2.1]), dict(priceQuotes=[{'provider': 'ESPN'}]),
                      dict(priceInfo={'provider': 'ESPN'})):
            case = Scenario()
            case.before.update(patch)
            self.assert_retained(case)
        case = Scenario()
        case.old[HISTORY]['matches'][-1]['aliasIds'].append('alias')
        self.assert_retained(case)
        case = Scenario()
        case.old[HISTORY]['reversedAliases'].append(MID)
        self.assert_retained(case)


if __name__ == '__main__':
    unittest.main()
