"""Offline request-order checks for the scheduled Sports Center collectors."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
NOW = datetime.fromisoformat('2026-12-31T17:01:00+00:00')  # Bangkok 1 January, 00:01
SOURCE_DAYS = ('2027-01-01', '2026-12-31', '2027-01-02')


def load(name):
    return runpy.run_path(str(HERE / (name + '.py')))


class DailyPriority(unittest.TestCase):
    def test_espn_all_three_sports_before_rotation(self):
        api = load('center-americas')
        sports = api['SPORTS']
        calls = []
        parsed = []

        def get(url):
            calls.append(url)
            league = dict(abbreviation=url.split('/')[-2], teams=[dict(team=dict(id=1, displayName='A'))])
            return dict(sports=[dict(leagues=[league])]), api['iso'](NOW)

        def batch(urls):
            for url in urls:
                calls.append(url)
                if 'scoreboard?' in url:
                    yield url, dict(events=[{}]), api['iso'](NOW)

        def parse(sport, event, teams, url, stamp):
            self.assertTrue(url.startswith(api['api'](sport)))
            parsed.append(url)

        refresh = api['refresh']
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
                refresh.__globals__, now=lambda: NOW, OUT=Path(tmp), parse=parse):
            refresh(sports, SimpleNamespace(batch=batch, get=get), False)
        expected = [api['api'](s)+'scoreboard?dates='+day.replace('-', '')
                    for day in SOURCE_DAYS for s in sports]
        self.assertEqual(calls[:9], expected)
        self.assertEqual(len(parsed), 6*len(sports))
        self.assertEqual(len(set(parsed)), len(parsed))
        self.assertTrue(set(expected).issubset(parsed))
        self.assertEqual(str(api['priority_days'](NOW-timedelta(minutes=2))[0]), '2026-12-31')

    def test_international_boards_include_both_ncaa_groups(self):
        plan = load('center-global')['plan']
        with patch.dict(plan.__globals__, now=lambda: NOW):
            jobs = plan(('AF', 'IH', 'BS'), False, None)
        self.assertEqual(len(set(jobs)), len(jobs))
        self.assertEqual(len(jobs), 15)  # three hockey boards and two college football groups
        for i, day in enumerate(SOURCE_DAYS):
            urls = jobs[i*5:(i+1)*5]
            self.assertTrue(all('dates='+day.replace('-', '') in url for url in urls))
            self.assertTrue(any('groups=80' in url for url in urls))
            self.assertTrue(any('groups=81' in url for url in urls))
        with patch.dict(plan.__globals__, now=lambda: NOW):
            archive = plan(('AF', 'IH', 'BS'), True, SimpleNamespace(get=lambda url: None))
        self.assertTrue(set(jobs).issubset(archive))
        self.assertTrue(any('seasontype=' in url for url in archive))

    def test_hockey_leagues_keep_rotation_within_priority(self):
        plan = load('center-hockey')['league_plan']
        order = plan([], NOW)
        rows = [dict(date=day, competitionId=key)
                for day, key in zip(SOURCE_DAYS, reversed(order))]
        rows.append(dict(date=SOURCE_DAYS[2], competitionId=order[-1]))
        self.assertEqual(plan(rows, NOW), [order[-1], order[-3], *order[:-3], order[-2]])

    def test_table_tennis_and_beach_schedules(self):
        api = load('center-rackets')
        collect = api['collect']
        calls = []
        dates = dict(later='2027-01-10', tomorrow=SOURCE_DAYS[2], today=SOURCE_DAYS[0])
        calendar = {name: dict(start=d, end=d) for name,d in dates.items()}
        urls = [api['BEACH']+name+'/schedule' for name in dates]
        sitemap = ''.join('<loc>'+url+'</loc>' for url in urls)

        def fetch(url):
            calls.append(url)
            if url==api['SITEMAP']:
                return sitemap, NOW
            raise OSError('offline')

        def read(path):
            match = dict(id='m', status='completed', start='2026-12-01T08:00:00Z', a='A', b='B', aId=1, bId=2)
            return dict(calendar=calendar, matches=[match])

        with patch.dict(collect.__globals__, now=lambda: NOW, read=read, fetch=fetch,
                        blocked=lambda *args: False, save=lambda *args: None,
                        time=SimpleNamespace(monotonic=lambda: 0, sleep=lambda n: None), print=lambda *a,**kw: None):
            collect('TT', False, 14)
            self.assertEqual(calls[:3], [api['TABLE']+d for d in SOURCE_DAYS])
            calls.clear()
            collect('BV', False, 14)
            self.assertEqual(calls, [api['SITEMAP'], *reversed(urls)])

    def test_supplementary_board_rotation_and_limits(self):
        api = load('extra-markets')
        sports = api['SPORTS']
        for hour in range(168):
            stamp = NOW+timedelta(hours=hour)
            jobs = list(api['board_plan'](stamp))
            self.assertEqual(len(set(jobs)), len(jobs))
            today = stamp.astimezone(api['THAI']).date()
            for i, delta in enumerate((0, -1, 1)):
                group = jobs[i*len(sports):(i+1)*len(sports)]
                self.assertCountEqual(group, [(s, str(today+timedelta(days=delta))) for s in sports])
            for s in sports:
                self.assertLessEqual(sum(sport==s for sport, _ in jobs), 5 if s in ('futsal', 'snooker') else 4)

    def test_field_daily_and_known_tournaments_precede_rotation(self):
        api = load('extra-field')
        feeds, calls = {}, []
        for s, ids in api['COMP'].items():
            rows = {d: dict(date=d, competitionId=cid) for d, cid in zip(SOURCE_DAYS, ids[-3:])}
            feeds[s] = SimpleNamespace(rows=rows, collect=lambda url,*args: calls.append(url))
        boards = api['boards']
        with patch.dict(boards.__globals__, now=lambda: NOW, rotate=lambda keys,n: keys[:n]):
            boards(feeds, False)
        self.assertEqual(calls[:2], [api['AI']+'en/today-matches/'+s for s in feeds])
        self.assertEqual([u.split('/')[-1] for u in calls[2:8]],
                         [ids[i] for i in (-3, -1, -2) for ids in api['COMP'].values()])
        self.assertEqual(len(set(calls)), len(calls))

    def test_chess_reserves_tomorrow_before_older_results(self):
        chess = load('extra-cue')['chess']
        calls = []
        rounds = [dict(id=f'round00{i}', startsAt=int((NOW+timedelta(hours=h)).timestamp()*1000),
                       finished=h<0) for i,h in enumerate((-1, 1, 2, 3, 4, 25))]
        raw = json.dumps(dict(tour=dict(name='Test Open'), rounds=rounds)).encode()

        def get(url):
            if 'broadcast?' in url:
                return raw
            calls.append(url.split('/')[-1])

        with patch.dict(chess.__globals__, now=lambda: NOW):
            list(chess(SimpleNamespace(get=get), False, {}))
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[-1], 'round005.pgn')
        self.assertNotIn('round000.pgn', calls)

    def test_combat_event_pages_with_budget(self):
        api = load('extra-combat')
        rank = api['card_priority']
        links = ['old', 'other', 'next', 'current']
        rows = {url: dict(source=url, date=day) for url,day in zip(('current','old','next'),SOURCE_DAYS)}
        with patch.dict(rank.__globals__, now=lambda: NOW):
            _, ranks = rank(SimpleNamespace(rows=rows))
        self.assertEqual(api['prioritize_cards'](links, links[:2], ranks), ['current','next'])


if __name__ == '__main__':
    unittest.main()
