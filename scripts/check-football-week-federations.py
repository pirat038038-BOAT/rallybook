"""Offline current-table validation for Jordan, Uganda, Rwanda and Tanzania."""
import json
from pathlib import Path
import runpy
import unittest

F = runpy.run_path(str(Path(__file__).with_name('football-week-federations.py')))


def page(key, body):
    return (f'<title>{F["TITLES"][key]}</title><link rel="canonical" href="{F["URLS"][key]}">'
            f'<body>{body}</body>').encode()


def jordan():
    labels = ['', 'الفريق','لعب','فوز','تعادل','خسارة','له','عليه','الفارق','النقاط','']
    header = ''.join(f'<td>{label}</td>' for label in labels)
    records = []
    for pos,name in enumerate(sorted(F['JORDAN']),1):
        values = ''.join(f'<td class="tdplayed1">{n}</td>' for n in (2,1,0,1,2,2,0))
        records.append(f'<tr><td class="tdnum1">{pos}</td><td class="tdteam1">'
                       f'<img class="tdimg" src="https://www.jfa.jo/images/team1/{pos}.png">'
                       f'<span class="textgsr">{name}</span></td>{values}'
                       '<td class="tdplayed2">3</td><td class="tdsp1"></td></tr>')
    return (f'<title>{F["TITLES"]["jord"]}</title><meta name="Copyright" content="Jordan Football Association">'
            '<select id="idseasons" name="idseasons"><option value="94">2026<option value="74">2025</select>'
            '<select id="tart" name="tart"><option value="0" selected>الترتيب</option></select>'
            f'<div id="navagetor"><table class="tabletart"><tr>{header}</tr>{"".join(records)}</table></div>')


def uganda():
    columns = 'Pos Club P W D L F A GD Pts'.split()
    head = ''.join(f'<th>{v}</th>' for v in columns)
    rows = []
    for i in range(1,19):
        team = f'<a href="https://upl.co.ug/team/club-{i}/">Club {i}</a>'
        values = [i,team,2,1,0,1,2,2,0,3]
        cells = ''.join(f'<td data-label="{k}">{v}</td>' for k,v in zip(columns,values))
        rows.append(f'<tr>{cells}</tr>')
    return page('ugan',f'<table class="sp-league-table"><thead><tr>{head}</tr></thead>'
                       f'<tbody>{"".join(rows)}</tbody></table>')


def rwanda():
    menu = ('<select name="season"><option selected value="ongoing">Current season</option>'
            '<option>2026-2027</option></select><select name="round"><option selected value="all">All</option></select>')
    headers = ''.join(f'<span>{v}</span>' for v in ['', 'P','W','D','L','GF','GA','GD','PTS','Last 5','Next 3'])
    head = f'<div class="tvt-row tvt-head"><div><span class="tvt-league">Rwanda Premier League</span></div>{headers}</div>'
    rows = []
    for i in range(1,19):
        stats = ''.join(f'<span>{v}</span>' for v in [2,1,0,1,2,2,'+0'])
        rows.append(f'<div class="tvt-row"><span class="tvt-pos">{i}</span>'
                    f'<img class="tvt-crest" alt="Club {i} logo">'
                    f'<span class="tvt-name" title="Club {i}"><b class="tvt-nm">Club {i}</b></span>'
                    f'<span class="tvt-seam"></span>{stats}<span class="tvt-pts">3</span>'
                    '<span>Form</span><span>Next</span></div>')
    return page('rwan',f'{menu}<div class="tvt-board">{head}{"".join(rows)}</div>')


def tanzania(edit=None):
    columns = '# Team GP Pts W D L GF GA GD Pts'.split()
    head = ''.join(f'<th>{v}</th>' for v in columns)
    rows, games = [], []
    for i in range(1,17):
        club = f'<a href="{F["TANZ_PATH"]}/teams/club-{i}/{i}">Club {i}</a>'
        cells = ''.join(f'<td>{v}</td>' for v in (i,club,15,15,0,15,0,15,15,0,15))
        rows.append(f'<tr data-team-id="{i}">{cells}</tr>')
        for j in range(1,17):
            if i==j:
                continue
            # Every pair has drawn once. The return fixtures are in 2027.
            score = 1 if i<j else None
            games.append(dict(StageName='Regular Season',StageID=5,lge_match_isawarded=0,
                              lge_match_kickoffdatetime='2026-11-01 13:00:00' if i<j else '2027-02-01 13:00:00',
                              lge_match_statusid=3 if i<j else 1,lge_match_team1id=i,lge_match_team2id=j,
                              Team1Name=f'Club {i}',Team2Name=f'Club {j}',
                              lge_match_t1_goals=score,lge_match_t2_goals=score))
    if edit:
        edit(games)
    return page('tanz',f'<table id="leagueTable"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>'
                       f'<script>const rawMatches = {json.dumps(games)};</script>')


class Federations(unittest.TestCase):
    def test_jordan_only_current_professional_league_table(self):
        body = jordan()
        rows = F['parse'](body.encode(),'jord',2026)
        self.assertEqual(len(rows),10)
        self.assertEqual(dict((name,ident) for ident,name,_ in rows)['العربي'],'al-arabi-irbid')
        for old,new in [('للمحترفين','للمحترفات'),('94','95'),('74"','74" selected'),('2026','2025'),
                        ('value="0"','value="2"'),('الترتيب','ترتيب الهدافين'),('تعادل','خسارة'),
                        ('العربي','السلط'),('العربي','نادي آخر'),('/2.png','/1.png'),
                        ('tdplayed2">3','tdplayed2">4'),('team1/5.png','team1/5.png?x=5')]:
            self.assertIn(old,body)
            with self.assertRaises(ValueError):
                F['parse'](body.replace(old,new,1).encode(),'jord',2026)
        with self.assertRaises(ValueError):
            F['parse'](body.encode(),'jord',2025)

    def test_ranked_balanced_tables_need_the_correct_site_and_edition(self):
        for key, raw, n in [('ugan',uganda(),18),('rwan',rwanda(),18),('tanz',tanzania(),16)]:
            rows = F['parse'](raw,key,2026)
            self.assertEqual([r[2][0] for r in rows],list(range(1,n+1)))
            self.assertEqual(len(set(r[0] for r in rows)),n)
            self.assertEqual(rows[0], ('1','Club 1',[1,15,0,15,0,15,15,0,15]) if key=='tanz'
                             else ('club-1','Club 1',[1,2,1,0,1,2,2,0,3]))
            for bad in (raw+raw,raw.replace(b'canonical',b'other'),raw.replace(b'Club 4',b'Club 3')):
                with self.assertRaises(ValueError):
                    F['parse'](bad,key,2026)
            with self.assertRaises(ValueError):
                F['parse'](raw,key,2025)

    def test_wrong_teams_columns_or_filter(self):
        for key, raw, old, new in [
                ('ugan',uganda(),b'team/club-1/',b'team/club-2/'),
                ('ugan',uganda(),b'>W</th>',b'>D</th>'),
                ('ugan',uganda(),b'data-label="Pts">3',b'data-label="Pts">2'),
                ('rwan',rwanda(),b'ongoing',b'alltime'),
                ('rwan',rwanda(),b'value="all"',b'value="10"'),
                ('rwan',rwanda(),b'Club 1 logo',b'Club 3 logo'),
                ('rwan',rwanda(),b'>18</span>',b'>16</span>'),
                ('rwan',rwanda(),b'<span>2</span><span>2</span><span>+0</span>',
                 b'<span>2</span><span>1</span><span>+1</span>')]:
            self.assertIn(old,raw)
            with self.assertRaises(ValueError):
                F['parse'](raw.replace(old,new,1),key,2026)

    def test_tanzania_requires_the_entire_matching_dated_schedule(self):
        for edit in (lambda games: games.pop(),
                     lambda games: games.append(games[0]),
                     lambda games: games.__setitem__(0,games[1]),
                     lambda games: games[0].update(lge_match_t1_goals=2),
                     lambda games: games[0].update(lge_match_statusid=1),
                     lambda games: games[0].update(Team1Name='Club 8'),
                     lambda games: games[0].update(lge_match_kickoffdatetime='2025-11-01 13:00:00')):
            with self.assertRaises(ValueError):
                F['parse'](tanzania(edit),'tanz',2026)


if __name__=='__main__':
    unittest.main()
