"""Offline regression tests for the historical and identity reference feeds."""
import datetime as dt
import json
import unittest

if __package__:
    from .tennis import sources
else:
    from tennis import sources


def csv_row(size, fields):
    row = [''] * size
    for index, value in fields.items():
        row[index] = value
    return (','.join(row) + '\n').encode()


class TennisSources(unittest.TestCase):
    feeds = {s['id']: s for s in sources(dt.date(2026, 1, 1))}

    def test_registry(self):
        self.assertEqual(len(self.feeds), 6)
        for name, feed in self.feeds.items():
            self.assertRegex(name, r'^[a-z0-9-]+$')
            self.assertEqual(feed['sport'], 'tennis')
            self.assertTrue(feed['url'].startswith('https://'))
            self.assertTrue(feed['link'].startswith('https://'))
            with self.assertRaises(ValueError):
                feed['parse'](b'<html>missing data</html>')

    def test_tournament_start_and_conflict(self):
        parse = self.feeds['tennis-sv-tournaments']['parse']
        row = csv_row(31, {0:'2020-45', 3:'Cup', 4:'45', 7:'2020.02.29',
                           8:'2020', 9:'2', 10:'29'})
        self.assertEqual(parse(row), ['2020-02-29'])
        self.assertEqual(parse(row.replace(b'.02.', b'.03.')), [])
        self.assertEqual(parse(row + row), [])

    def test_score_dates_are_not_tournament_dates(self):
        parse = self.feeds['tennis-sv-scores']['parse']
        row = csv_row(36, {0:'2022-12', 5:'2022.10.01', 9:'2022.10.10',
                           20:'a001', 23:'b002', 27:'46 76(3) 64', 28:'2', 29:'1',
                           34:'2022-12-2022-7-1-a001-b002'})
        self.assertEqual(parse(row), [None])
        for alternative in (b'46 64 (RET)', b'W/O', b'46 64 DEF', b'64 64 46', b'61 62 65'):
            self.assertEqual(parse(row.replace(b'46 76(3) 64', alternative)), [])
        self.assertEqual(parse(row + row), [])

    def test_service_totals(self):
        parse = self.feeds['tennis-sv-serves']['parse']
        fields = {0:'2022-12-ms001-7-1-a001-b002', 5:'a001', 9:'13', 10:'25',
                  32:'b002', 36:'22', 37:'36'}
        self.assertEqual(parse(csv_row(59, fields)), [None])
        for patch in ({9:'26'}, {37:'0'}, {32:'a001'}):
            self.assertEqual(parse(csv_row(59, {**fields, **patch})), [])

    def test_identity_withholds_ambiguous_ids_on_both_sides(self):
        def payload(*pairs):
            return json.dumps({'head': {'vars':['player','tourId']}, 'results': {'bindings': [
                {'player': {'type':'uri', 'value':'http://www.wikidata.org/entity/' + q},
                 'tourId': {'type':'literal', 'value':key}} for q, key in pairs
            ]}}).encode()
        for tour, first, second in (('atp','A000','B011'), ('wta','125','345'),
                                    ('itf','one/123/tha','two/345/gbr')):
            parse = self.feeds['tennis-wikidata-' + tour]['parse']
            one = ('Q1', first)
            self.assertEqual(parse(payload(one, one, ('Q2', '?'))), [None])
            self.assertEqual(parse(payload(one, ('Q1', second))), [])
            self.assertEqual(parse(payload(one, ('Q2', first))), [])


if __name__ == '__main__':
    unittest.main()
