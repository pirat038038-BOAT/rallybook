"""Offline tests for changed divisions, exact club articles and request limits."""
import copy
import runpy
import unittest
from pathlib import Path
from urllib.error import HTTPError

HERE = Path(__file__).parent
A = runpy.run_path(str(HERE/'football-week-adjacent.py'))
S = runpy.run_path(str(HERE/'check-football-week-league-source.py'))
L = S['S']
L['LEAGUES'].update(A['LEAGUES'])
DAY, NOW = S['DAY'], S['NOW']


class Adjacent(unittest.TestCase):
    def setUp(self):
        self.row = S['beta']()
        self.tables, errors = L['fetch_tables']({DAY:{'matches':[self.row]}},
            lambda url, ttl: (S['article'](S['TITLE'] if ttl==3600 else S['PRIOR']), NOW.isoformat()), lambda: NOW)
        self.assertFalse(errors)
        self.assertEqual(L['apply']([self.row],self.tables,DAY,NOW)['fixtures'],1)
        prior = self.tables[S['PRIOR']]
        self.old = prior['National League North','Table']
        # Complete a small synthetic table with uniquely identified clubs.
        self.old['rows'][-1].update(teamId='Not_Alpha',name='Other Club')
        for i in range(5,25):
            self.old['rows'].append(dict(teamId='north'+str(i),name='Other '+str(i),played=46,rank=i))
        moved = dict(self.old, scope='National League / Table',
            rows=[dict(teamId='premier'+str(i),name='Premier '+str(i),played=46,rank=i) for i in range(1,25)])
        moved['rows'][21].update(teamId='Alpha_F.C.', name='Alpha')
        prior['National League','Table'] = moved
        self.moved = moved

    def ranks(self):
        return A['previous_pair'](L,self.row,self.tables,DAY,NOW)

    def test_same_division_and_unique_previous_club(self):
        before = copy.deepcopy(self.row), copy.deepcopy(self.tables)
        a, b = self.ranks()
        self.assertEqual((a['rank'], a['league'], a['currentLeague']), (22,'National League',self.row['competition']))
        self.assertEqual(a['basis'],'closed_adjacent_wikipedia_division')
        self.assertEqual((a['currentTier'],a['priorTier']), (6,5))
        self.assertEqual(a['teamId'], self.row['standings'][0]['teamId'])
        self.assertEqual(b['basis'],'closed_same_league_verified_club_article')
        self.assertEqual(before,(self.row,self.tables))

    def test_club_name_alone_or_duplicated_article_rejected(self):
        self.moved['rows'][21]['teamId']='Not_Alpha'
        self.assertIsNone(self.ranks()[0])
        self.moved['rows'][21]['teamId']='Alpha_F.C.'
        self.tables[S['PRIOR']]['National League South','Table']=copy.deepcopy(self.moved)
        self.assertIsNone(self.ranks()[0])

    def test_requires_complete_edition_and_unchanged_binding(self):
        self.moved['rows'].pop()
        self.assertIsNone(self.ranks()[0])
        self.moved['rows'].append(dict(teamId='last',name='Last',rank=24,played=46))
        self.row['standingsEvidence']['dailyBinding']['aId']='foreign'
        self.assertIsNone(self.ranks()[0])

    def test_fetch_unique_prior_without_repeating_active_pages(self):
        calls, errors, attempts = [], {}, {}
        def deny(url, ttl):
            calls.append((url,ttl))
            raise HTTPError(url,429,'Rate limit',{},None)
        def collect():
            A['supplement']({DAY:{'matches':[self.row, self.row]}},self.tables,errors,L,deny,lambda:NOW,attempts)
        collect()
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0][1],43200)
        self.assertNotIn(S['PRIOR'],errors)
        self.assertEqual(set(errors.values()),{'HTTPError'})
        errors.clear()
        collect()
        self.assertEqual(len(calls),2)
        self.assertNotEqual(calls[0],calls[1])

    def test_native_standings_never_replaced(self):
        sample = runpy.run_path(str(HERE/'check-football-week-previous.py'))['Previous']()
        sample.setUp()
        before = copy.deepcopy(sample.rows)
        proposed = A['proposals'](sample.rows,sample.day,sample.now)
        self.assertEqual(sample.rows,before)
        self.assertTrue(all(row['standings']==[None,None] for row in proposed))
        sample.source['sourceConflicts']=True
        self.assertEqual(A['proposals'](sample.rows,sample.day,sample.now),sample.rows)

    def test_dated_group_requires_exact_source_and_completed_schedule(self):
        from lxml import html
        title = '2025–26_Saudi_Second_Division_League'
        key = ('Group A','League table')
        status = 'Updated to match(es) played on 10 April 2026. Source: saff.com.saRules for classification:'
        table = html.fromstring('<table><tr><th>Pos</th></tr>'+
            '<tr><td>1</td><td>Club</td><td>30</td></tr>'*16+'</table>')
        def check(note):
            return A['closed_groups'](title, table, key, note, L['text'])[1]
        self.assertTrue(check(status).startswith('Source:'))
        self.assertFalse(check(status.replace('10 April','9 April')).startswith('Source:'))
        self.assertFalse(check(status.replace('saff.com.sa','other')).startswith('Source:'))
        table.xpath('./tr[last()]/td[last()]')[0].text = '29'
        self.assertFalse(check(status).startswith('Source:'))

    def test_archived_heading_overrides_only_the_reviewed_edition(self):
        self.assertEqual(A['prior_key']('Saudi_Pro_League',2025,('Standings','')),('League table',''))
        self.assertEqual(A['prior_key']('Saudi_Pro_League',2026,('Standings','')),('Standings',''))


if __name__=='__main__':
    unittest.main()
