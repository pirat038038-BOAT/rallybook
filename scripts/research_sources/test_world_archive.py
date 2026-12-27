"""Offline parser and generated asset checks for the world archive."""
import gzip
import json
import unittest
if __package__:
    from . import world_archive as w
else:
    import world_archive as w


class FixtureTests(unittest.TestCase):
    def test_date_and_result(self):
        for stamp in ('30 February 2020', '20 May 2021', 'May', '12:30'):
            with self.assertRaises(ValueError):
                w.day_from_template(stamp, 2020)
        with self.assertRaises(ValueError):
            w.pair('0–0 cancelled')
        self.assertEqual(w.day_from_template('{{start date|2019|1|4}}', 2019), '2019-01-04')

    def test_sets(self):
        sets = [[21, 17], [19, 21], [15, 13]]
        self.assertEqual(w.set_scores([2, 1], sets, True), sets)
        for invalid in (sets[:2], sets[:2] + [[15, 14]], [[21, 12], [21, 18], [9, 15]]):
            with self.assertRaises(ValueError):
                w.set_scores([2, 1], invalid, True)

    def test_olympics_and_halves(self):
        values = dict(date='27 July 2021', team1='{{hbw-rt|ESP}}', team2='{{hbw|NOR}}', score='26–23', ht='14–9')

        def parse():
            return w.parse_box('handball', 2020, 'women', 'Summer Olympics', 'handballbox', values,
                               'Pool B', 'https://example.org', 'Japan')
        row = parse()
        self.assertEqual((row['season'], row['date']), ('2020', '2021-07-27'))
        self.assertEqual(row['periods'], [[14, 9], [12, 14]])
        self.assertEqual(len(w.unique([row, row])), 1)
        self.assertEqual(w.unique([row, dict(row, score=[27, 23])]), [])
        values.update(ot='1')
        self.assertFalse(parse()['periods'])

    def test_futsal_timestamps(self):
        v = {'goals1': '{{goal|2||20||40|pen.}}', 'goals2': '''{{goalfs|19'32"||20'12"}}'''}
        self.assertEqual(w.futsal_periods(v, [3, 2]), [[2, 1], [1, 1]])
        self.assertFalse(w.futsal_periods(v, [4, 2]))
        self.assertFalse(w.futsal_periods(dict(v, aet='yes'), [3, 2]))
        self.assertFalse(w.futsal_periods(dict(v, goals1='{{goal|41}}'), [1, 2]))

    def test_fights(self):
        head = '<title>A - Wikipedia</title><table>Muay Thai record Date Result Opponent Event Location Method Round Time '
        def bout(event, day='2021-10-22'):
            cells = (day, 'Win', 'B', event, 'Thailand', 'KO', '2', '1:49')
            return '<tr>' + ''.join('<td>' + x + '</td>' for x in cells) + '</tr>'
        body = head + bout('Cup') + bout('ONE FC') + bout('Cup', '2021-10') + bout('Kickboxing') + '</table>'
        row, = list(w.fight_rows(body, 'men', 'https://example.org'))
        self.assertIsNone(row['score'])
        self.assertEqual((row['outcome'], row['method']), ('w', 'KO'))

    def test_cricket(self):
        def innings(team, n):
            return dict(team=team, overs=[dict(deliveries=[dict(runs=dict(batter=n, total=n, extras=0))])])
        info = dict(match_type='T20', team_type='international', gender='male', teams=['A', 'B'],
                    outcome={'winner': 'B', 'method': 'D/L'}, dates=['2022-11-18'], season='2022')
        doc = dict(info=info, innings=[innings('B', 4), innings('A', 6), dict(super_over=True)])
        row = w.cricket_game(doc, 'https://example.org', '17')
        self.assertEqual((row['score'], row['outcome']), ([6, 4], 'l'))
        self.assertEqual(row['stats']['Fours'], [0, 1])
        for outcome in ({'winner': 'B'}, {'result': 'no result'}, {'result': 'tie'}):
            info['outcome'] = outcome
            with self.assertRaises(ValueError):
                w.cricket_game(doc, 'https://example.org', '17')
        doc['innings'][1] = innings('A', 4)
        self.assertEqual(w.cricket_game(doc, 'https://example.org', '17')['outcome'], 'd')

    def test_one_moneylines(self):
        game = dict(a='A', b='B', aId='a', bId='b', id='abc', status='completed', provider='ONE Championship',
                    date='2022-04-01', stage='ONE 77 & ONE 78', competition='ONE', country='Thailand', season='2022',
                    method='KO', winner='a', division='Muay Thai', source='https://www.onefc.com/events/one-77/')
        q = dict(promotion='ONE', market_type='moneyline', fighter1='B', fighter2='A', event='ONE 77',
                 bookmaker='Book', bout_date='2022-04-01', updated_at='2022-04-08T12:00:00Z',
                 fighter1_odds='3.5', fighter2_odds='1.3')
        row, = w.one_games([game], [q, q])
        self.assertEqual(row['provider'], w.ONE)
        self.assertEqual(row['outcome'], 'w')
        price, = row['quotes']
        self.assertEqual(price['prices'], [1.3, 3.5])
        self.assertEqual((price['phase'], price['at']), ('archiveSnapshot', None))
        for bad in (dict(event='ONE 7'), dict(fighter2='C'), dict(bout_date='2022-04-03'),
                    dict(fighter1_odds='nan'), dict(fighter2_odds='1')):
            self.assertFalse(list(w.one_games([game], [dict(q, **bad)])))
        self.assertFalse(list(w.one_games([game], [q, dict(q, fighter2_odds='2.8')])))
        self.assertFalse(list(w.one_games([game, game], [q])))
        self.assertFalse(list(w.one_games([dict(game, division='Kickboxing')], [q])))

    def test_bundles(self):
        for sport in w.SPORTS:
            path = w.DIST / 'research-data' / f'extended-{sport}.json.gz'
            with gzip.open(path, 'rt', encoding='utf-8') as f:
                data = json.load(f)
            sources = {(s['name'], s['url']) for s in data['sources']}
            rows = data['rows']
            self.assertEqual(data['sport'], sport)
            self.assertTrue(rows)
            self.assertEqual(len(rows), len({r['id'] for r in rows}))
            for row in rows:
                self.assertIn((row['provider'], row['source']), sources)
                self.assertNotEqual(row['ak'], row['bk'])
                if row['provider'] in (w.WIKI, w.CRICKET):
                    self.assertEqual((row['quotes'], row['start'], row['time']), ([], '', ''))
                if sport in ('volleyball', 'beachvolleyball'):
                    w.set_scores(row['score'], row['periods'], sport == 'beachvolleyball')
                elif row['periods']:
                    self.assertEqual(list(map(sum, zip(*row['periods']))), row['score'])


if __name__ == '__main__':
    unittest.main()
