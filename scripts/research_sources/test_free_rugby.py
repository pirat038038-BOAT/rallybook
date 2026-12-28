import unittest

if __package__:
    from . import free_rugby as f
else:
    import free_rugby as f


class RugbyHistory(unittest.TestCase):
    def prices(self, *, line='-4.5', active='True', timestamp='2020-01-01T11:00:00Z',
               book='Book', sequence='0', away='1.92'):
        entry = {'start': '2020-01-01T12:00:00Z', 'quotes': []}
        first = ['1', 'Book', 'spread', sequence, '2020-01-01T10:00:00Z', '-4.50',
                 '1.85', '', away, '', '']
        close = ['1', book, 'spread', line, '1.89', '', '1.88', '', '', timestamp, active]
        f.add_quotes({'1': entry}, [first], [close])
        return entry['quotes']

    def test_movement_is_not_declared_opening(self):
        quotes = self.prices()
        self.assertEqual([q['phase'] for q in quotes], ['archiveClose', 'archiveFirst', 'archiveLast'])
        self.assertEqual(quotes[0]['prices'], quotes[2]['prices'])
        self.assertLess(quotes[1]['observedAt'], quotes[2]['observedAt'])
        self.assertTrue(all(q['ungraded'] and q['line'] == -4.5 for q in quotes))

    def test_mismatches_only_keep_close(self):
        for args in (dict(line='-3.5'), dict(book='Other'), dict(sequence='2'),
                     dict(away=''), dict(timestamp='2020-01-01T10:00:00Z')):
            self.assertEqual([q['phase'] for q in self.prices(**args)], ['archiveClose'])

    def test_invalid_closes(self):
        for args in (dict(line='-4.3'), dict(active='False'), dict(timestamp='2020-01-01T12:00:00Z')):
            self.assertFalse(self.prices(**args))
        self.assertIsNone(f.quote('ou', '-1', ['', '', '', '1.8', '1.9']))
        self.assertIsNone(f.quote('1x2', '', ['1.8', '', '1.9', '', '']))

    def test_stats_check_score_and_possession(self):
        sides = {'home': dict(tries='5', possession='0.45', metres='0'),
                 'away': dict(tries='1', possession='0.55', metres='0')}
        self.assertEqual(f.team_stats(dict(category='Rugby union', score=[2, 5]), sides),
                         {'Possession (%)': [45, 55]})
