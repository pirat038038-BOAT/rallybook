"""Offline tests for exact identity, phase semantics and profile statistics."""
import datetime as dt
import gzip
import json
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import free_fights as f
else:
    import free_fights as f


class FightSourceTests(unittest.TestCase):
    def test_license_drift_fails_before_opening_data(self):
        with tempfile.TemporaryDirectory() as location:
            p = Path(location)
            meta = dict(ref=f.SETS['snap'][0], licenseName='Restricted', currentVersionNumber=1)
            (p/'snap.meta').write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'license'):
                f.upstream(p, 'snap', False)

    def test_approved_tennis_score_and_close_timestamp(self):
        record = dict(winner_side='1', tour='WTA', score_raw='6-2 7-6(4)', match_date='2025-01-04',
                      player1_id='wta_1', player2_id='wta_2', player1_name='One', player2_name='Two',
                      match_id='abc', tournament_name='Example', tournament_category='W15',
                      pinnacle_close_utc='2025-01-04 14:00:00', scheduled_start_utc='2025-01-04 15:00:00',
                      pinnacle_open_player1_decimal='1.2', pinnacle_open_player2_decimal='4.5',
                      pinnacle_close_player1_decimal='1.3', pinnacle_close_player2_decimal='3.5',
                      round='F', surface='Clay')
        row = f.pinnacle(record)
        self.assertEqual(row['periods'], [[6, 2], [7, 6]])
        self.assertEqual([q['phase'] for q in row['quotes']], ['archiveOpen', 'archiveClose'])
        self.assertEqual(row['quotes'][1]['observedAt'], '2025-01-04T14:00:00Z')
        self.assertEqual(row['level'], 'ITF W15')
        for change in [{'winner_side': '2'}, {'score_raw': '2-6 6-7'}, {'score_raw': '6-0 1-0 RET'},
                       {'scheduled_start_utc': '2025-01-04 13:00:00'}, {'player2_id': 'wta_1'}]:
            self.assertIsNone(f.pinnacle({**record, **change}))
        record['pinnacle_open_player1_decimal'] = ''
        self.assertEqual([q['phase'] for q in f.pinnacle(record)['quotes']], ['archiveClose'])

    def test_serve_denominators_and_missing_fields(self):
        raw = dict(w_ace='5', w_df='3', w_svpt='60', w_1stIn='40', w_1stWon='34',
                   w_2ndWon='11', w_SvGms='10', w_bpFaced='5', w_bpSaved='2')
        self.assertEqual(f.service_stats(raw, 'w')['holds'], 7)
        for change in [{'w_df': ''}, {'w_1stWon': '42'}, {'w_bpSaved': '6'}, {'w_2ndWon': '19'}]:
            self.assertFalse(f.service_stats({**raw, **change}, 'w'))

    def test_independent_mma_observations(self):
        a, b, key = 'a'*16, 'b'*16, 'c'*16
        row = dict(ak='ufc:'+a, bk='ufc:'+b, id='ufc:'+key, date='2025-01-10', quotes=[])
        sample = dict(fight_url='http://ufcstats.com/fight-details/'+key, event_date=row['date'],
                      fighter_1_url='http://ufcstats.com/fighter-details/'+b,
                      fighter_2_url='http://ufcstats.com/fighter-details/'+a,
                      source='Book A', region='us', odds_1='2.10', odds_2='1.70',
                      adding_date='2025-01-07T21:46:52Z')
        prices = [sample, {**sample, 'odds_2': '1.80', 'adding_date': '2025-01-09T09:59:00Z'},
                  {**sample, 'odds_2': '1.90', 'adding_date': '2025-01-09T10:00:00Z'},
                  {**sample, 'fighter_1_url': sample['fighter_2_url'], 'odds_2': '1.85'},
                  {**sample, 'event_date': '2025-01-11', 'odds_2': '1.88'},
                  {**sample, 'region': 'eu', 'odds_2': '1.85'}]
        f.add_prices({row['id']: row}, reversed(prices))
        observed = [q for q in row['quotes'] if q['book'].endswith('US')]
        self.assertEqual([q['phase'] for q in observed], ['archiveFirst', 'archiveLast'])
        self.assertEqual([q['prices'] for q in observed], [[1.7, 2.1], [1.8, 2.1]])
        self.assertEqual(len(row['quotes']), 3)
        self.assertTrue(all(q['at'] is None for q in observed))
        self.assertLess(observed[0]['observedAt'], observed[1]['observedAt'])
        row['quotes'] = []
        f.add_prices({row['id']: row}, [sample, {**sample, 'odds_2': '1.75'}])
        self.assertEqual(row['quotes'], [])
        f.add_prices({row['id']: row}, [{**sample, 'source': 'zewnetrzne'}])
        self.assertEqual(row['quotes'][0]['phase'], 'archiveSnapshot')
        self.assertNotIn('observedAt', row['quotes'][0])

    def test_verified_closes_require_consistent_result_and_event(self):
        fight = dict(id='fight', a='A', b='B', date='2024-01-01', outcome='w', method='KO/TKO',
                     level='UFC 1', round='1', quotes=[])
        result = dict(fight_id='1', fighter_1='B', fighter_2='A', date='2024-01-01', result='fighter_2',
                      winner='A', method='KO/TKO', event_name='UFC 1', ending_round='1')
        quote = dict(fight_id='1', bookmaker='Book A', selection_1='B', selection_2='A', odds_1='1.6',
                     odds_2='2.1', market='moneyline', line='')
        for change in [{'winner': 'B'}, {'event_name': 'UFC 2'}, {'ending_round': '2'}]:
            with self.assertRaises(ValueError):
                f.add_closes({'fight': fight}, [{**result, **change}], [quote])
        f.add_closes({'fight': fight}, [result], [quote])
        self.assertEqual(fight['quotes'][0]['phase'], 'archiveClose')
        self.assertEqual(fight['quotes'][0]['prices'], [2.1, 1.6])
        self.assertNotIn('observedAt', fight['quotes'][0])

    def test_round_sums_disallow_unknown_zeroes_and_missing_round(self):
        fight = dict(time_format='3 Rnd (10-5-5)', finish_time='1:30', finish_round='2',
                     r_fighter_id='a', b_fighter_id='b')
        rnd = dict(r_id='a', b_id='b', round_no='1')
        for side in ('r', 'b'):
            for key in ('td_success', 'td_atmp', 'sig_landed', 'sig_atmp'):
                rnd[side+'_'+key] = '1'
                fight[side+'_total_'+key] = '2'
            rnd[side+'_ctrl'] = '0:00'
            fight[side+'_total_ctrl_seconds'] = '0'
        self.assertEqual(f.fight_duration(fight), 690)
        self.assertIsNone(f.fight_duration({**fight, 'finish_time': '5:10'}))
        self.assertFalse(f.verified_rounds(fight, [rnd]))
        self.assertFalse(f.verified_rounds(fight, [rnd, rnd]))
        total = f.verified_rounds(fight, [rnd, {**rnd, 'round_no': '2', 'r_ctrl': ''}])
        self.assertIn('b_total_ctrl_seconds', total)
        self.assertNotIn('r_total_ctrl_seconds', total)
        self.assertIn('r_total_sig_landed', total)

    def test_committed_feeds_have_unique_records_and_provenance(self):
        for sport in ('tennis', 'mma', 'boxing', 'muaythai'):
            filename = f.DATABASE/'research-data'/f'free-{sport}.json.gz'
            raw = json.loads(gzip.decompress(filename.read_bytes()))
            self.assertEqual(raw['sport'], sport)
            rows = raw['rows']
            self.assertGreater(len(rows), 1500)
            self.assertEqual(len(rows), len({x['id'] for x in rows}))
            sources = {s['url'] for s in raw['sources']}
            for r in rows:
                self.assertIn(r['source'], sources)
                self.assertNotEqual(r['ak'], r['bk'])
                for q in r['quotes']:
                    self.assertEqual(len(q['prices']), 2)
                    self.assertTrue(all(1 < p < 100000 for p in q['prices']))
                    if q['phase'] in ('archiveFirst', 'archiveLast'):
                        self.assertLess(f.utc_datetime(q['observedAt']),
                                        f.utc_datetime(r['date'])-dt.timedelta(hours=14))
                    if sport == 'tennis' and q['phase'] == 'archiveClose':
                        self.assertLessEqual(f.utc_datetime(q['observedAt']), f.utc_datetime(r['scheduledStart']))


if __name__ == '__main__':
    unittest.main()
