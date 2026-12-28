"""Offline tests only. No credentials or provider network access."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch, MagicMock
from urllib.parse import urlsplit, parse_qs

S = runpy.run_path(str(Path(__file__).with_name('the-odds-api-events.py')))
NOW = datetime.fromisoformat('2026-12-28T08:00:00+07:00')
PAGE = 'before' + S['EMPTY'] + 'after'
KEY = 'test_value_not_real'
ENV = dict(THE_ODDS_API_SITE_SCHEDULE='display', THE_ODDS_API_KEY=KEY)
LEAGUE = 'handball_germany_bundesliga'
CATALOG = [dict(key=LEAGUE, active=True, has_outrights=False)]


def game(ref, stamp='2026-12-28T16:59:59Z', **fields):
    return dict(dict(id=ref, sport_key=LEAGUE, sport_title='League', home_team='A & B',
                     away_team='City', commence_time=stamp), **fields)


def update(rows, page=PAGE, now=NOW, env=ENV):
    def client(key, league, bounds):
        return 200, 0, CATALOG if league is None else rows
    return S['update'](page, env, now, client, lambda _: None)


class Schedule(unittest.TestCase):
    def test_website_only(self):
        page, report = update([
            game('1'), game('2','2026-12-28T17:00:00Z'), game('3','2026-12-29T17:00:00Z'),
            game('4','2026-12-28T01:00:00Z'), game('5','2026-12-28T18:00:00'),
            game('6', sport_key='other'), game('7', home_team='City', away_team='A & B'),
            game('8', home_team='<b>bad'), game('9', home_team='FC SRL'), game('10', away_team='TBD'),
            game('11', sport_title='Virtual Boxing'), game('12', home_team='Next'), game('12')])
        self.assertEqual(report['upcoming'], {'2026-12-28':{'HB':1}, '2026-12-29':{'HB':1}})
        self.assertIn('>23.59</time> <b>A &amp; B – City</b>', page)
        self.assertIn('2026-12-29T00:00:00+07:00', page)
        self.assertNotIn(LEAGUE, page)
        self.assertNotIn(KEY, page+str(report))
        self.assertTrue(page.startswith('before') and page.endswith('after'))
        page, report = update([game(str(i), home_team=str(i)) for i in range(44)])
        self.assertEqual(report['upcoming']['2026-12-28']['HB'],44)
        self.assertEqual(page.count('<p '),20)

    def test_catalog(self):
        names = [n+'_live' for n in S['SPORTS']]
        rows = [dict(CATALOG[0], key=k) for k in names+[
            'soccer_other', 'soccer_live', 'boxing_winner','soccer_../x','aussierules_afl','upcoming']]
        pairs = S['leagues'](rows+[dict(CATALOG[0], active=False), dict(CATALOG[0], has_outrights=True)])
        self.assertEqual(len(pairs),len(names)+1)
        self.assertEqual(len(set(c for _,c in pairs[:11])),11)

    def test_requests(self):
        mock = MagicMock()
        res = mock.return_value.getresponse.return_value
        res.status = 200
        res.getheader.return_value = '0'
        res.read.side_effect = [json.dumps(CATALOG).encode(),b'[]']
        with patch.dict(S['get'].__globals__, HTTPSConnection=mock):
            page, report = S['update'](PAGE, ENV, NOW, pause=lambda _:None)
        self.assertEqual(report['state'],'checked')
        self.assertEqual(report['calls'],2)
        self.assertEqual(report['creditsReported'],0)
        self.assertEqual(report['missingCostHeaders'],0)
        self.assertNotIn('<p ', page)
        for conn in mock.call_args_list:
            self.assertEqual(conn.args[0],'api.the-odds-api.com')
        requests = mock.return_value.request.call_args_list
        self.assertEqual([r.args[0] for r in requests],['GET','GET'])
        sports, events = [urlsplit(r.args[1]) for r in requests]
        self.assertEqual(sports.path,'/v4/sports/')
        self.assertEqual(events.path,f'/v4/sports/{LEAGUE}/events')
        self.assertEqual(parse_qs(events.query),dict(apiKey=[KEY],
            commenceTimeFrom=['2026-12-27T17:00:00Z'],commenceTimeTo=['2026-12-29T16:59:59Z']))

    def test_off_cooldown_and_lifecycle(self):
        page,_ = update([game('one')])
        never = MagicMock()
        for env in [{},dict(ENV,THE_ODDS_API_SITE_SCHEDULE='off'),dict(ENV,THE_ODDS_API_KEY=''),
                    dict(ENV,RALLYBOOK_API_LIFECYCLE_JSON='{"the_odds_api":{"enabled":false}}'),
                    dict(ENV,RALLYBOOK_API_LIFECYCLE_JSON='{}!')]:
            result, report = S['update'](page, env, NOW, never)
            self.assertEqual(result,PAGE)
        self.assertEqual(S['update'](page, ENV, NOW, never),(page,{'state':'not_due'}))
        never.assert_not_called()

    def test_redaction_and_no_false_refresh(self):
        old,_ = update([game('x')])
        for bad in [(401,None,None),(429,0,None),(403,0,None),(200,1,None),
                    (200,0,[game('y',home_team=KEY)]),RuntimeError(KEY)]:
            client = MagicMock(side_effect=[(200,0,CATALOG),bad])
            page, report = S['update'](old, ENV, NOW+timedelta(hours=1),client,lambda _:None)
            self.assertNotIn(KEY, page+str(report))
            self.assertEqual(client.call_count,2)
            self.assertIn(NOW.isoformat(),page)
            self.assertNotIn('upcoming',report)
            self.assertEqual(update([],page,NOW+timedelta(hours=1))[1]['state'],'not_due')

    def test_partial_and_throttled(self):
        catalog = CATALOG+[dict(CATALOG[0], key='soccer_live')]
        for status in (404,429):
            client = MagicMock(side_effect=[(200,None,catalog),(status,0,None),(200,0,[])])
            page, report = S['update'](PAGE,ENV,NOW,client,lambda _:None)
            self.assertEqual(report['missingCostHeaders'],1)
            self.assertEqual(report['state'],'partial' if status==404 else 'denied_or_throttled')
            self.assertEqual(client.call_count,3 if status==404 else 2)


if __name__ == '__main__':
    unittest.main()
