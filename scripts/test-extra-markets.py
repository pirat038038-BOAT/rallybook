"""Offline market and supplementary archive checks. Run with python3 scripts/test-extra-markets.py."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
markets = runpy.run_path(str(HERE / 'extra-markets.py'))
validate = runpy.run_path(str(HERE / 'extra-center.py'))['validate']
# 01:30 on the following Bangkok day.
START = '2024-01-01T18:30:00Z'
DAY = '2024-01-02'
CHECK = '2024-01-01T15:00:00Z'
LATER = '2024-01-01T16:00:00Z'
FINAL = '2024-01-01T21:00:00Z'
LINK = 'https://example.org/matches/101'


def packed(doc):
    return gzip.compress(json.dumps(doc).encode(), mtime=0)


def archive(sport='rugby', **changes):
    match = dict(id='original-101', provider='Official', source=LINK, checkedAt=CHECK,
                 competition='League', country='Spain', date=DAY, start=START,
                 a='A team', b='B team', status='scheduled')
    match.update(changes)
    return dict(sport=sport, checkedAt=FINAL, matches=[match])


def board_item(sport='rugby', *, reverse=False, **changes):
    sides = [dict(name='A team', id=11), dict(name='B team', id=22)]
    item = dict(id=101, slug='a-b-101', sportSlug=sport, leagueSlug='league',
                teams=sides[::-1] if reverse else sides, matchDate=START, checked=CHECK,
                boardCountry='Spain', competition='League', link=LINK, isFinished=False,
                isLive=False, status=dict(name='not_started'))
    item.update(changes)
    return item


def odds_row(sport='rugby', draw=True):
    # Deliberately shuffled: infer A/X/B solely from the market outcome keys.
    values = [('w2', 4.25), ('w1', 1.67)] + ([('x', 3.30)] if draw else [])
    return dict(id='101', sport_slug=sport, slug='a-b-101',
                markets=[dict(name=k, value=v) for k, v in values])


def priced(sport='rugby', draw=True, **changes):
    item = board_item(sport, **changes)
    item['quote'] = markets['quote'](item, odds_row(sport, draw), item['checked'])
    return item


def apply(doc, item):
    bundle = dict(boards={doc['sport']: {'test': item}}, tables={})
    return markets['apply'](doc, bundle)


def query_state(key, data):
    query = dict(queryKey=[key], state=dict(status='success', data=dict(data=data)))
    return 'window.__REACT_QUERY_STATE__=JSON.parse(' + json.dumps(json.dumps(dict(queries=[query]))) + ')'


class MarketTests(unittest.TestCase):
    def test_market_identity_and_clock(self):
        item = board_item()
        for changes in (dict(slug='another'), dict(id=102), dict(sport_slug='mma')):
            self.assertIsNone(markets['quote'](item, dict(odds_row(), **changes), CHECK))
        self.assertIsNone(markets['quote'](item, odds_row(), START))
        self.assertIsNone(markets['quote'](board_item('futsal'), odds_row('futsal', False), CHECK))
        duplicated = odds_row()
        duplicated['markets'].append(dict(name='w1', value=2.5))
        self.assertIsNone(markets['quote'](item, duplicated, CHECK))
        for bad in (None, '3.2', True, 0, 1, -110, float('nan'), float('inf'), 10001):
            row = odds_row()
            row['markets'][0]['value'] = bad
            self.assertIsNone(markets['quote'](item, row, CHECK))
        for flag, phase in [('isLive', 'live'), ('isFinished', 'archive')]:
            quote = priced(checked=FINAL, **{flag: True})['quote']
            self.assertEqual(quote['phase'], phase)
            self.assertIsNone(quote['at'])

    def test_side_alignment_and_repeated_refresh(self):
        for sport, draw, expected in [('rugby', True, [1.67, 3.3, 4.25]), ('mma', False, [1.67, 4.25])]:
            for reverse in (False, True):
                with self.subTest(sport=sport, reverse=reverse):
                    item = priced(sport, draw, reverse=reverse, matchDate='2024-01-02T01:30:00+07:00')
                    source = deepcopy(item)
                    doc = archive(sport)
                    for _ in range(2):
                        apply(doc, item)
                    match, = doc['matches']
                    quote, = match['quotes']
                    self.assertEqual((match['a'], match['b']), ('A team', 'B team'))
                    self.assertEqual(quote['market'], '1x2' if draw else 'ha')
                    self.assertEqual(quote['prices'], expected[::-1] if reverse else expected)
                    self.assertEqual(item, source, 'applying a board must not mutate the next lookup')

    def test_wrong_sides_times_and_ambiguous_matches(self):
        for item in (priced(matchDate='2024-01-02T18:30:00Z'), priced(matchDate='2024-01-01T18:31:00Z'),
                     priced(teams=[dict(name='A team'), dict(name='C team')])):
            self.assertEqual(apply(archive(), item), archive())
        doc = archive()
        doc['matches'].append(dict(doc['matches'][0], id='other', a='B team', b='A team'))
        self.assertEqual(apply(deepcopy(doc), priced()), doc)

    def test_snooker_date_only_requires_competition_score_and_unique_pair(self):
        doc = archive('snooker', start=None, status='completed', score=[4, 2], winner='a', checkedAt=FINAL)
        item = priced('snooker', False, reverse=True, checked=FINAL, isFinished=True,
                      resultScores=[dict(type='FT', value='2:4')])
        result = apply(deepcopy(doc), item)['matches'][0]
        self.assertEqual(result['quotes'][0]['prices'], [4.25, 1.67])
        for changes in (dict(resultScores=[dict(type='FT', value='4:2')]),
                        dict(competition='Other'), dict(matchDate='2023-12-30T18:30:00Z')):
            self.assertEqual(apply(deepcopy(doc), dict(item, **changes)), doc)
        doc['matches'].append(dict(doc['matches'][0], id='another'))
        self.assertEqual(apply(deepcopy(doc), item), doc)

    def test_new_futsal_fixture_and_conflicting_final(self):
        item = priced('futsal', checked=FINAL, isFinished=True, winner=1, status=dict(name='ended'),
                      resultScores=[dict(type=k, value=v) for k, v in [('1', '2:1'), ('2', '1:1'), ('FT', '3:2')]])
        doc = dict(sport='futsal', checkedAt=CHECK, matches=[])
        apply(doc, item)
        apply(doc, item)
        match, = doc['matches']
        self.assertEqual((match['date'], match['winner'], match['score']), (DAY, 'a', [3, 2]))
        self.assertEqual(match['periods'], [[2, 1], [1, 1]])
        self.assertEqual(len(match['quotes']), 1)
        for changes in (dict(teams=item['teams'][::-1]), dict(matchDate='2023-12-22T18:30:00Z'),
                        dict(winner=2, resultScores=[dict(type='FT', value='2:3')])):
            self.assertEqual(apply(deepcopy(doc), dict(item, **changes)), doc)
        # An existing fixture from another feed also owns the reverse-order key.
        prior = archive('futsal')
        apply(prior, priced('futsal', reverse=True))
        self.assertEqual(len(prior['matches']), 1)
        self.assertEqual(prior['matches'][0]['id'], 'original-101')

    def test_price_changes_append_in_order(self):
        first = priced()['quote']
        changed = dict(first, checkedAt=LATER, prices=[1.78, 3.25, 4.20])
        match = {}
        # This local wall clock is later than LATER, but 22:30 GMT+7 is 15:30 UTC.
        stale = dict(first, checkedAt='2024-01-01T22:30:00+07:00')
        for quote in (first, first, dict(first, checkedAt=LATER), changed, first, stale):
            markets['attach'](match, quote)
        self.assertEqual(match['quotes'], [first, changed])

    def test_query_bound_to_requested_board(self):
        day = '2024-01-01'
        key = dict(_id='sportLeagues', path=dict(sportSlug='rugby'),
                   query={'date_between[]': [day + ' 00:00:00', day + ' 23:59:59']})
        data = [dict(league=dict(sportSlug='rugby', slug='league', name='League'),
                     matches=[board_item(), board_item('boxing'), board_item(leagueSlug='wrong')])]
        body = query_state(key, data)
        item, = markets['board']('rugby', body, day, CHECK)
        self.assertEqual(item['id'], 101)
        for sport, date in [('rugby', DAY), ('boxing', day)]:
            self.assertFalse(list(markets['board'](sport, body, date, CHECK)))

    def test_handball_local_clock_and_market_order(self):
        row = ('<tr data-dt="01,07,2024,20,30"><a href="/handball/spain/league/a-b/">'
               '<span>A team</span> - <span>B team</span></a>')
        row += ''.join(f"""<td data-odd="{v}" onclick="my_selections_click('1x2', 'handball')"></td>"""
                       for v in (1.65, 3.25, 4.20)) + '</tr>'
        (_, item), = markets['handball'](row, CHECK)
        self.assertEqual(item['matchDate'], '2024-07-01T18:30:00Z')
        self.assertEqual(item['quote']['prices'], [1.65, 3.25, 4.20])
        self.assertFalse(list(markets['handball'](row, item['matchDate'])))
        self.assertFalse(list(markets['handball'](row.replace('1x2', 'ou', 1), CHECK)))

    def test_futsal_standings_require_unique_teams_and_ranks(self):
        def parsed(rows):
            data = dict(uniqueTournament='league', season='2024',
                        tables=[dict(leagueTableName='Group', items=rows)])
            return markets['table']('league', query_state(dict(_id='leaguesStandings'), data), CHECK)

        a, b = board_item('futsal')['teams']
        first = dict(sportSlug='futsal', leagueSlug='league', position=1, team=a,
                     matchesTotal=1, winTotal=1, lossTotal=0, drawTotal=0, pointsTotal=3,
                     goalsForTotal=3, goalsAgainstTotal=2)
        second = dict(first, position=2, team=b, winTotal=0, lossTotal=1, pointsTotal=0,
                      goalsForTotal=2, goalsAgainstTotal=3)
        table = parsed([second, first])
        self.assertEqual([r['id'] for r in table['groups'][0]['rows']], ['11', '22'])
        for error in (dict(position=1), dict(team=a), dict(matchesTotal=2), dict(leagueSlug='other')):
            self.assertIsNone(parsed([first, dict(second, **error)]))
        doc = dict(sport='futsal', checkedAt=CHECK, matches=[])
        apply(doc, priced('futsal'))
        bundle = dict(boards={}, tables={'league': table})
        bad = deepcopy(bundle)
        bad['tables']['league']['groups'][0]['rows'][0]['team'] = 'Unrelated team'
        self.assertFalse(markets['apply'](doc, bad)['tables'])
        for _ in range(2):
            markets['apply'](doc, bundle)
        self.assertEqual(len(doc['tables']), 1)
        self.assertEqual(validate('futsal', None, packed(doc)), doc)

    def test_backoff_avoids_all_network_calls(self):
        fetch = markets['harvest']
        paused = {'scores24.live': 4102444800, 'www.betexplorer.com': 4102444800}
        with patch.object(Path, 'read_bytes', return_value=b'{}'), \
                patch.dict(fetch.__globals__, urlopen=lambda *a, **kw: self.fail('unexpected network access')):
            bundle = fetch(paused)
        self.assertEqual(bundle['retryAfter'], paused)
        self.assertFalse(any(bundle['boards'].values()))


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.quote = priced()['quote']
        self.doc = archive(quotes=[self.quote], status='completed', score=[2, 1], winner='a', checkedAt=FINAL)
        self.raw = packed(self.doc)

    def invalid(self, doc, before=None):
        with self.assertRaises((ValueError, KeyError, TypeError)):
            validate('rugby', before, packed(doc))

    def test_identity_date_and_duplicate_ids(self):
        self.assertEqual(validate('rugby', self.raw, self.raw), self.doc)
        self.invalid(dict(self.doc, matches=self.doc['matches'] * 2))
        for field, value in [('source', 'http://example.org'), ('provider', ''), ('date', '2024-01-01'),
                             ('start', '2024-01-02T01:30:00'), ('a', 'B team')]:
            doc = deepcopy(self.doc)
            doc['matches'][0][field] = value
            self.invalid(doc)

    def test_retention_of_ids_results_and_exact_price_history(self):
        updated = deepcopy(self.doc)
        updated['matches'][0]['quotes'].append(dict(self.quote, checkedAt=LATER, prices=[1.75, 3.2, 4.2]))
        self.assertEqual(validate('rugby', self.raw, packed(updated)), updated)
        for changes in (dict(id='replacement'), dict(a='B team', b='A team'), dict(provider='Other'),
                        dict(date='2023-12-23', start='2023-12-22T18:30:00Z'),
                        dict(score=[1, 2], winner='b'), dict(status='scheduled', score=None, winner=None),
                        dict(quotes=[]), dict(quotes=[dict(self.quote, prices=[4.25, 3.3, 1.67])]),
                        dict(quotes=updated['matches'][0]['quotes'][::-1])):
            doc = deepcopy(self.doc)
            doc['matches'][0].update(changes)
            self.invalid(doc, self.raw)
        self.invalid(dict(self.doc, checkedAt=CHECK), self.raw)

    def test_missing_quote_and_auxiliary_sources(self):
        for key in ('source', 'checkedAt', 'provider', 'book'):
            doc = deepcopy(self.doc)
            del doc['matches'][0]['quotes'][0][key]
            self.invalid(doc)
        for field in ('tables', 'events', 'rosters'):
            self.invalid(dict(self.doc, **{field: [dict(provider='Official', checkedAt=CHECK)]}))
        for changes in (dict(lineupsSource=LINK), dict(lineups=[['A']]), dict(substitutes=[['A'], ['']])):
            doc = deepcopy(self.doc)
            doc['matches'][0].update(changes)
            self.invalid(doc)

    def test_supported_lines_and_explicit_bookmaker_timestamps(self):
        doc = deepcopy(self.doc)
        doc['matches'][0]['quotes'].extend(
            dict(self.quote, checkedAt=LATER, at=CHECK, market=m, line=x, prices=[1.9, 1.95])
            for m, x in [('ou', 2.5), ('ah', -1.25)])
        self.assertEqual(validate('rugby', self.raw, packed(doc)), doc)

    def test_invalid_price_provenance_market_and_values(self):
        invalid = [dict(source='https://user@example.org/'), dict(book=' '), dict(provider=''),
                   dict(at=LATER), dict(checkedAt='2024-01-01'), dict(phase='estimated'),
                   dict(market='unknown'), dict(market='ha'), dict(prices=[1.5, 2.1]),
                   dict(market='ah', prices=[1.7, 2.1]),
                   dict(market='ou', prices=[1.7, 2.1], line=float('inf'))]
        invalid.extend(dict(prices=[1.5, x, 2.0]) for x in (False, None, '2', 0, 1, 10001, float('nan')))
        for changes in invalid:
            with self.subTest(changes=changes):
                doc = deepcopy(self.doc)
                doc['matches'][0]['quotes'][0].update(changes)
                self.invalid(doc)


if __name__ == '__main__':
    unittest.main()
