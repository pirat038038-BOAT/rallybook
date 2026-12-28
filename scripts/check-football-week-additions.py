"""Offline checks for edition-specific league tables and exact competition names."""
from pathlib import Path
import runpy
import unittest

from lxml import html

HERE = Path(__file__).resolve().parent
A = runpy.run_path(str(HERE/'football-week-additions.py'))
S = runpy.run_path(str(HERE/'football-week-league-source.py'))
BASE = runpy.run_path(str(HERE/'check-football-week-league-source.py'))


def sanctions(title):
    rows, clubs, notes = [], [], []
    names = list(A['SANCTIONS'][title].items()) + [(f'Club_{n}', f'Club {n}') for n in range(18)]
    for n, (ident, name) in enumerate(names):
        note = ''
        if n < 2:
            ref = 'cite_note-table_note_CLUB0.112-'+str(n)
            note = f'<sup><a href="#{ref}">[{n}]</a></sup>'
            notes.append(f'<li id="{ref}">↑ {name} were deducted 3 points and 3 goals due to match violence.[12]</li>')
        rows.append(f'<tr><td>{n+1}</td><th><a href="/wiki/{ident}">{name}</a>{note}</th></tr>')
        clubs.append(dict(teamId=ident, name=name, wins=5, draws=6, points=18 if note else 21))
    doc = html.fromstring('<div><table>'+''.join(rows)+'</table><ol>'+''.join(notes)+'</ol></div>')
    return doc.xpath('//tr'), clubs


class Additions(unittest.TestCase):
    def test_league_name_and_teams_are_scoped_together(self):
        S['LEAGUES'].update(A['LEAGUES'])
        row = dict(BASE['beta'](), country='Saudi Arabia', competition='Saudi Arabia. Division 1',
                   a="Al-Ta'ee", b='Al Jeel Club')
        key = S['candidate'](row, BASE['DAY'], BASE['NOW'])
        self.assertEqual(key, ('Saudi_First_Division_League', 2026, ('League table',''), ('Al-Tai','Al-Jeel')))
        for edit in (dict(country='Syria'), dict(competition='Saudi Pro League'), dict(gender='women'),
                     dict(competition='Saudi Arabia. Division 1 U19'), dict(b='Al-Tai')):
            self.assertFalse(S['candidate'](dict(row, **edit), BASE['DAY'], BASE['NOW']))

    def test_unverified_israeli_table_skips_both_seasons(self):
        S['LEAGUES'].update(A['LEAGUES'])
        day, now = BASE['DAY'], BASE['NOW']
        row = dict(BASE['beta'](), country='Israel', competition='Israel Premier League',
                   a='Hapoel Haifa', b='Maccabi Netanya')
        self.assertNotIn('Israeli_Premier_League', {rule[0] for rule in S['LEAGUES'].values()})
        self.assertIsNone(S['candidate'](row, day, now))
        def no_fetch(url, ttl):
            self.fail('Unverified table requested: '+url)
        self.assertEqual(S['fetch_tables']({day: {'matches': [row]}}, no_fetch, lambda: now), ({}, {}))
        self.assertEqual(S['apply']([row], {}, day, now)['fixtures'], 0)
        self.assertEqual(S['previous_pair'](row, {}, day, now), [None, None])
        self.assertEqual(row['standings'], [None, None])

    def test_npfl_requires_exact_edition_club_penalty_and_footnote(self):
        for title in A['SANCTIONS']:
            check = A['deducted_goals']
            rows, clubs = sanctions(title)
            self.assertEqual(check(title, rows, clubs), 6)
            self.assertEqual(check(title+'2', rows, clubs), 0)
            self.assertEqual(check(title, rows[:-1], clubs[:-1]), 0)
            for index, change in [(0, dict(teamId='Unknown')), (0, dict(points=21)), (5, dict(points=18))]:
                other = clubs[:]
                other[index] = dict(other[index], **change)
                self.assertEqual(check(title, rows, other), 0)
            notes = rows[0].xpath('//li')
            notes[0].text = notes[0].text.replace('3 goals', '2 goals')
            self.assertEqual(check(title, rows, clubs), 0)
            rows, clubs = sanctions(title)
            rows[1].xpath('.//sup/a')[0].set('href', rows[0].xpath('.//sup/a')[0].get('href'))
            self.assertEqual(check(title, rows, clubs), 0)


if __name__ == '__main__':
    unittest.main()
