"""Offline checks for the historical American sports supplement."""
import datetime as dt
import gzip
import json
import unittest
if __package__:
    from . import american_archive as a
else:
    import american_archive as a


class ArchiveTests(unittest.TestCase):
    def test_price_sides_and_labels(self):
        sheets = [{'nflverse': [2.3,None,1.8,4.5,1.97,1.91,1.99,1.88,42]}, {}]
        ml, ah, ou = a.center_odds(sheets, nfl=True)
        self.assertEqual((ml['prices'],ah['prices'],ou['prices']), ([2.3,1.8],[1.97,1.91],[1.99,1.88]))
        self.assertEqual((ml['line'],ah['line'],ou['line']), (None,4.5,42))
        self.assertEqual({ml['phase'],ah['phase'],ou['phase']}, {'archiveSnapshot'})
        self.assertEqual(a.center_odds([{'nflverse':[2.3,None,None]*3},{}], nfl=True), [])
        self.assertIsNone(a.market('ou','X','archiveClose',2,2,1.1))
        self.assertIsNone(a.market('ah','X','archiveOpen',1.0,2,0))

    def test_named_espn_market_never_uses_mixed_legs(self):
        pick = dict(provider=dict(name='Draft Kings'),homeTeamOdds=dict(teamId='10'),awayTeamOdds=dict(teamId='20'),
                    moneyline=dict(home=dict(open=dict(odds='+120')),away=dict(close=dict(odds='-140'))),
                    pointSpread=dict(home=dict(open=dict(odds='-110',line='-6.5')),
                                     away=dict(open=dict(odds='-100',line='+6.5'))),
                    total=dict(over=dict(close=dict(odds='-115',line='o210.5')),
                               under=dict(close=dict(odds='+105',line='u211.5'))))
        q, = a.event_odds([pick], ['10','20'])
        self.assertEqual((q['market'],q['line'],q['prices'],q['phase'],q['at']),
                         ('ah',-6.5,[1.90909,2.0],'archiveOpen',None))
        self.assertEqual(a.event_odds([pick], ['20','10']),[])
        self.assertEqual(a.event_odds([pick,pick], ['10','20']),[])

    def test_core_requires_verified_teams_event_and_explicit_non_live_provider(self):
        row = dict(id='espn-nba-123456789',ak='a|1',bk='b|2',quotes=[])
        base = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/'
        def obj(team, price):
            return {'team':{'$ref':base+'seasons/2025/teams/'+team},
                    'close':{'moneyLine':{'american':price}}}
        offer = {'provider':dict(name='ESPN BET',id='58'),
                 '$ref':base+'events/123456789/competitions/123456789/odds/58',
                 'homeTeamOdds':obj('1','-200'), 'awayTeamOdds':obj('2','+160')}
        def check(extra):
            return a.core_history(row, dict(items=[{**offer,**extra}], count=1),'basketball','nba')
        self.assertFalse(check({'homeTeamOdds':obj('7','-200')}))
        self.assertFalse(check({'$ref':offer['$ref'].replace('123456789','123456780')}))
        self.assertFalse(check({'provider':dict(name='ESPN Bet - Live Odds',id='59')}))
        reference = offer.pop('$ref')
        self.assertFalse(check({}))
        self.assertFalse(check({'propBets':{'$ref':reference.replace('123456789','123456780')+'/propBets'}}))
        self.assertTrue(check({'propBets':{'$ref':reference+'/propBets'}}))
        offer['$ref'] = reference
        self.assertTrue(check({}))
        self.assertEqual(row['quotes'][0]['prices'], [1.5,2.6])
        self.assertEqual(row['quotes'][0]['phase'], 'archiveClose')

    def test_period_totals_and_duplicate_guard(self):
        self.assertFalse(a.periods([[1,0],[0,1],[0,1],[1,0]], [2,2], 'hockey'))
        self.assertFalse(a.periods([[1,0],[0,1],[0,1]], [1,1], 'hockey'))
        self.assertTrue(a.periods([[1,0],[0,1],[0,0],[1,0]], [2,1], 'hockey'))
        row = dict(id='a',start='2025-07-01T00:00Z',ak='one',bk='two')
        self.assertEqual(a.unique([row,dict(row,id='b',ak='two',bk='one')]),[])
        self.assertEqual(a.unique([row,dict(row,start='2025-07-01T03:00Z')]),[])
        self.assertEqual(len(a.unique([row,dict(row,id='b',start='2025-07-01T03:00Z')])),2)

    def test_signed_time_and_no_venue_guess(self):
        now = dt.datetime(2026,1,1,tzinfo=dt.timezone.utc)
        event = dict(status='completed',start='2025-01-02T21:00:00Z',id='1',aId='A',bId='B',
                     a='Alpha',b='Beta',score=[2,1],competition='League')
        def convert(**kwargs):
            return a.convert({**event,**kwargs}, 'BS', 'baseball', now)
        self.assertEqual(convert()['date'],'2025-01-03')
        self.assertEqual(convert()['home'],'unknown')
        self.assertEqual(convert(neutral=True,homeAwayVerified=True)['home'],'neutral')
        for bad in [dict(status='live'),dict(aId='B'),dict(date='2025-01-02'),
                    dict(start='2026-01-01T00:00:00Z'),dict(score=[False,1])]:
            self.assertIsNone(convert(**bad))

    def test_published_supplements(self):
        for sport,codes in a.COVERAGE.items():
            with gzip.open(a.OUT/f'extended-{sport}.json.gz','rt',encoding='utf8') as f:
                doc = json.load(f)
            self.assertEqual(doc['sport'],sport)
            groups = {s['name']:s for s in doc['sources']}
            self.assertEqual(set(groups),{a.FEEDS[c][0] for c in codes})
            self.assertGreater(len(doc['rows']),1000)
            self.assertTrue(any(r['quotes'] for r in doc['rows']))
            for provider, source in groups.items():
                rows = [r for r in doc['rows'] if r['provider']==provider]
                self.assertEqual(len(a.unique(rows)), len(rows))
                self.assertEqual(len(rows),source['stats']['accepted'])
                self.assertEqual(sum(bool(r['quotes']) for r in rows),source['stats']['priced'])
                self.assertTrue(source['url'].startswith('https://') and source['note'])
                self.assertTrue(all(a.valid_pair(r['score']) and r['ak']!=r['bk'] and
                                    a.periods(r['periods'],r['score'],sport)==r['periods'] for r in rows))
                for r in rows:
                    for q in r['quotes']:
                        self.assertIn(q['phase'], ('archiveSnapshot','archiveOpen','archiveClose'))
                        self.assertIsNone(q['at'])
                        self.assertNotIn('live',q['book'].lower())
                        self.assertEqual(a.market(q['market'],q['book'],q['phase'],*q['prices'],q['line']),q)


if __name__ == '__main__':
    unittest.main()
