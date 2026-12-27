"""Offline tests for the two pinned international football archives."""
from collections import Counter
import csv
import datetime as dt
import gzip
import io
import json
import unittest

if __package__:
    from . import player_international as intl
else:
    import player_international as intl


def fixture(*rows, gender='men'):
    template = dict(zip(intl.HEADERS, ['2024-01-01', 'Example', 'Other', '0', '2',
                                       'Example Cup', 'A City', 'Other', 'TRUE']))
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=intl.HEADERS)
    writer.writeheader()
    for fields in rows:
        writer.writerow({**template, **fields})
    return intl.parse(out.getvalue().encode(), gender)


class InternationalFootball(unittest.TestCase):
    def test_reject_malformed_data_and_unpinned_cache(self):
        with self.assertRaises(ValueError):
            intl.checked(b'not the pinned revision', intl.FEEDS['men'])
        with self.assertRaises(ValueError):
            intl.parse(b'date,score\n2024-01-01,0\n', 'women')
        for bad in [{'date':'2025-02-29'}, {'date':'2024-1-1'}, {'date':'20261101'},
                    {'date':'1872-11-29'}, {'date':'2026-11-24'}, {'date':''},
                    {'home_score':'-1'}, {'away_score':'2.0'}, {'home_score':'2 aet'},
                    {'home_score':''}, {'neutral':'1'}, {'neutral':''}, {'neutral':'N/A'},
                    {'tournament':''}, {'home_team':'  '}, {'home_team':'other'},
                    {'home_team':'A|B'}, {'home_team':'<team>'}, {'away_team':'=A1'}]:
            with self.subTest(bad=bad):
                rows, stats = fixture(bad)
                self.assertEqual((len(rows), stats['invalid']), (0, 1))
        self.assertFalse(fixture({'date':'1956-09-22'}, gender='women')[0])
        self.assertFalse(fixture({'date':'2026-12-07'}, gender='women')[0])

    def test_collision_removes_every_candidate_even_if_scores_differ(self):
        for second in [{}, {'home_team':'oTheR', 'away_team':'Example', 'tournament':'Second'},
                       {'tournament':'Other Cup', 'home_score':'3'}, {'neutral':'?'}]:
            rows, stats = fixture({}, second, {'date':'2024-01-02'})
            self.assertEqual([r['date'] for r in rows], ['2024-01-02'])
            self.assertEqual(stats['ambiguous'] + stats['invalid'], 2)

    def test_venue_and_identity_come_from_the_correct_source(self):
        men, _ = fixture({}, {'date':'2024-01-02', 'country':'Different', 'neutral':'FALSE'})
        women, _ = fixture({}, gender='women')
        self.assertEqual([r['home'] for r in men], ['neutral', 'a'])
        self.assertEqual(men[0]['ak'], men[1]['ak'])
        for key in ['provider', 'id', 'ak', 'bk']:
            self.assertNotEqual(men[0][key], women[0][key])
        self.assertEqual(men[0]['score'], [0, 2])
        self.assertEqual((men[0]['season'], men[0]['league']), ('2024', 'Example Cup'))

    def test_snapshot_fixtures_and_provenance(self):
        with gzip.open(intl.TARGET, 'rt', encoding='utf-8') as stream:
            doc = json.load(stream)
        self.assertEqual((doc['schema'], doc['sport']), (1, 'football'))
        self.assertEqual(doc['method']['score'], 'includingExtraTimeExcludingShootout')
        self.assertEqual(len(doc['sources']), 2)
        rows = doc['rows']
        self.assertEqual(len(rows), 61993)
        records = {r['id']: r for r in rows}
        self.assertEqual(len(rows), len(records))
        pairs = {(r['gender'], r['date'], *sorted([r['ak'],r['bk']])) for r in rows}
        self.assertEqual(len(pairs), len(rows))
        # A penalty shootout does not turn the 3–3 result into a regulation win.
        final = records['martj42|men|2022-12-18|argentina|france']
        self.assertEqual((final['score'], final['home']), ([3, 3], 'neutral'))
        self.assertEqual(final['league'], 'FIFA World Cup')
        self.assertEqual(records['martj42|women|2023-08-20|england|spain']['score'], [1, 0])
        self.assertTrue(all(not (r['time'] or r['quotes'] or r['periods']) for r in rows))
        self.assertEqual(Counter(s['gender'] for s in doc['sources']), {'men':1,'women':1})
        for source in doc['sources']:
            gender = source['gender']
            feed = intl.FEEDS[gender]
            self.assertEqual(source['name'], feed['provider'])
            self.assertEqual(source['license'], feed['license'])
            self.assertEqual(source['sha256'], feed['sha256'])
            self.assertEqual(source['rawUrl'], intl.raw_url(feed))
            self.assertIn(feed['revision'], source['licenseUrl'])
            data = [r for r in rows if r['gender'] == gender]
            n, dropped, neutral, teams = (50083, 10, 13245, 337) if gender == 'men' else (11910, 0, 4797, 242)
            self.assertEqual(source['stats'], dict(read=n+dropped, invalid=0, ambiguous=dropped,
                                                  accepted=n, neutral=neutral, teams=teams))
            self.assertEqual(len(data), n)
            self.assertEqual(len({r[k] for r in data for k in ('ak', 'bk')}), teams)
            self.assertEqual(Counter(r['home'] for r in data), {'a':n-neutral, 'neutral':neutral})
            self.assertEqual((data[-1]['date'],data[0]['date']), (source['first'], source['last']))
            self.assertTrue(all(r['provider'] == feed['provider'] and
                                feed['first'] <= r['date'] <= feed['through'] and
                                str(dt.date.fromisoformat(r['date']).year) == r['season'] for r in data))
            prefix = 'martj42|football|' + gender + '|'
            self.assertTrue(all(r[s+'k'] == prefix+r[s].casefold() for r in data for s in ('a','b')))


if __name__ == '__main__':
    unittest.main()
