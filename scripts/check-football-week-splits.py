"""Offline regression tests for first-stage splits and reviewed division changes."""
from pathlib import Path
import runpy
import unittest

from lxml import html

HERE = Path(__file__).resolve().parent
S = runpy.run_path(str(HERE/'football-week-splits.py'))
L = runpy.run_path(str(HERE/'football-week-league-source.py'))
META = dict(previous=True, seasonYear=2025, asOf=None)
E = '2025–26_Egyptian_Premier_League'
I = '2025–26_Indian_Football_League'
LOWER = '2025–26_I-League_2'


def row(rank, club, played, *, goals=None, points=None):
    # In the synthetic league each fixture is a 1–1 draw.
    goals = played if goals is None else goals
    points = played if points is None else points
    values = ''.join(f'<td>{x}</td>' for x in (played,0,played,0,goals,goals,0,points))
    name = club.replace('_',' ')
    return f'<tr><td>{rank}</td><th><a href="/wiki/{club}">{name}</a></th>{values}</tr>'


def table(h2, rows, h3='', note='Source: IFL', source=S['IFL']):
    head = ''.join(f'<th>{v}</th>' for v in 'Pos Team Pld W D L GF GA GD Pts'.split())
    heading = f'<h3>{h3}</h3>' if h3 else ''
    return (f'<h2>{h2}</h2>{heading}<table class="wikitable"><tr>{head}</tr>{"".join(rows)}</table>'
            f'<div>{note}<a href="{source}">source</a></div>')


def egypt():
    clubs = [f'Club_{i}' for i in range(21)]
    clubs[7] = 'Wadi_Degla'
    regular = table('Regular season', [row(i+1,c,20) for i,c in enumerate(clubs)],
                    note='Source: Soccerway (regular season)',
                    source='https://www.soccerway.com/egypt/premier-league-2025-2026/standings/')
    first = table('Championship play-offs', [row(i+1,c,6,points=26) for i,c in enumerate(reversed(clubs[:7]))],
                  note='Updated to match(es) played on 20 May 2026. Source: Soccerway',
                  source='https://int.soccerway.com/national/egypt/premier-league/20252026/championship-round/r84773/')
    second = table('Relegation play-offs', [row(i+1,c,13,points=33,goals=33) for i,c in enumerate(clubs[7:])],
                   note='Updated to match(es) played on 29 May 2026. Source: Soccerway',
                   source='https://www.soccerway.com/egypt/premier-league/standings/jaw9aQQF/standings/overall/')
    return regular, first, second


def india():
    clubs = [f'Club_{i}' for i in range(10)]
    regular = table('First stage', [row(i+1,c,9) for i,c in enumerate(clubs)], 'First stage league table')
    final = list(reversed(clubs[:6])) + clubs[6:]
    first = table('Promotion round', [row(i+1,c,14) for i,c in enumerate(final[:6])], 'Points table')
    second = table('Relegation round', [row(i+1,c,12) for i,c in enumerate(final[6:])], 'Points table')
    rows = [row(i+1,c,14 if i<6 else 12) for i,c in enumerate(final)]
    rows.insert(6,'<tr>'+'<td></td>'*11+'</tr>')
    return regular, first, second, table('Final league table', rows)


def parse(title, body, **changes):
    return S['closed'](html.fromstring(body), title, L['parse_rows'], dict(META, **changes))


class SplitTables(unittest.TestCase):
    def test_egypt_rounds_keep_final_order_and_cumulative_points(self):
        regular, first, second = egypt()
        teams = parse(E, regular+first+second)[S['EGYPT_KEY']]['rows']
        self.assertEqual([t['rank'] for t in teams], list(range(1,22)))
        self.assertEqual([t['played'] for t in teams], [26]*7+[33]*14)
        self.assertEqual([t['goalsFor'] for t in teams], [26]*7+[33]*14)
        self.assertEqual(teams[0]['teamId'], 'Club_6')
        self.assertEqual(teams[7]['teamId'], 'Wadi_Degla_SC')
        self.assertEqual(teams[7]['points'], 33)
        for bad in (regular, first+second, regular+first, regular+first*2+second,
                    regular+first.replace('20 May', '18 May')+second,
                    regular+first.replace('Club_6','Club_8')+second,
                    regular+first.replace('>26<','>25<')+second,
                    regular+first+second.replace('>33<','>13<',1),
                    regular+first+second.replace('>14<','>1<'),
                    regular+first+second.replace('www.soccerway.com','another.example')):
            self.assertEqual(parse(E, bad), {})

    def test_india_needs_matching_groups_and_published_final(self):
        regular, first, second, final = india()
        body = regular+first+second+final
        teams = parse(I, body)[S['INDIA_KEY']]['rows']
        self.assertEqual([t['rank'] for t in teams], list(range(1,11)))
        self.assertEqual([t['played'] for t in teams], [14]*6+[12]*4)
        self.assertEqual(teams[0]['teamId'],'Club_5')
        for bad in (regular+final, regular+first+second, body+final, body.replace('IFL','[citation needed]'),
                    body.replace('<td></td>', '<td>9</td>', 1),
                    regular+first.replace('Club_5','Club_6')+second+final,
                    regular+first+second.replace('>1<','>7<',1)+final,
                    regular+first+second+final.replace('>12<','>11<'),
                    regular+first+second+final.replace('Club_8','Club_88')):
            self.assertEqual(parse(I, bad), {})
        self.assertEqual(parse(I, body, previous=False), {})
        self.assertEqual(parse(I, body, seasonYear=2026), {})
        self.assertEqual(parse('2026–27_Indian_Football_League', body), {})

    def test_lower_league_with_one_nonparticipant(self):
        rows = [row(i+1, f'Club_{i}', 8) for i in range(9)] + [row(10,'Sports_Academy_Tirur',0)]
        body = table('League table', rows, note='Source: IFL AIFF',
                     source='https://indianfootballleague.in/points-table/ileague-2/')
        self.assertEqual(parse(LOWER,body)['League table','']['rows'][1]['rank'], 2)
        for bad in (body.replace('Sports_Academy_Tirur','Other_Club'),body.replace('>8<','>7<'),
                    body.replace('IFL AIFF','IFL'),body.replace('Club_1','Club_2')):
            self.assertEqual(parse(LOWER,bad), {})

    def test_egypt_promotions_require_edition_ordinal_and_club_articles(self):
        body = """<h2>Teams</h2><p>A total of three teams were promoted to the league from the
          <a href="/wiki/2025–26_Egyptian_Second_Division_A">2025–26 Egyptian Second Division A</a>.
          The first team was champions <a href="/wiki/El_Qanah_FC">El Qanah</a>, back since the
          <a href="/wiki/2013–14_Egyptian_Premier_League">2014 Season</a>. They were joined by
          <a href="/wiki/Asyut_Petroleum_SC">Asyut Petroleum</a>, who returned by clinching the
          second promotion spot. <a href="/wiki/Abou_Qir_Fertilizers_SC">Abou Qir</a> were the
          last team to earn promotion, joining after coming third.</p>"""
        clubs = [dict(teamId=i,name=S['PROMOTED'][i]) for i in
                 ('El_Qanah_FC','Asyut_Petroleum_SC','Abou_Qir_Fertilizers_SC')]
        def promoted(source, rows=clubs, country='Egypt'):
            t = dict(seasonYear=2026, previous=False, provider='Wikipedia', source=L['source_url'](
                     '2026–27_Egyptian_Premier_League'), attribution=L['ATTRIBUTION'],
                     checkedAt='2026-12-28T12:00:00+07:00', license=L['LICENSE'], rows=rows)
            S['promotions'](html.fromstring(source), {S['EGYPT_KEY']:t})
            fixture = dict(country=country, competition='Egypt Division 1')
            return [S['promotion'](t,fixture,c) for c in clubs]
        entries = promoted(body)
        self.assertEqual([t['rank'] for t in entries], [1,2,3])
        self.assertEqual(entries[1]['league'], 'Egyptian Second Division A')
        self.assertEqual(entries[1]['sourceTeamId'], 'Asyut_Petroleum_SC')
        self.assertEqual(entries[1]['source'], L['source_url']('2026–27_Egyptian_Premier_League'))
        for bad in (body+body, body.replace('Teams','News'),body.replace('third','fourth'),
                    body.replace('joining','not joining'),
                    body.replace('2025–26','2024–25'),body.replace('El_Qanah_FC','Another_FC')):
            self.assertFalse(any(promoted(bad)))
        self.assertFalse(any(promoted(body, rows=clubs[1:])))
        self.assertFalse(any(promoted(body, country='India')))


if __name__ == '__main__':
    unittest.main()
