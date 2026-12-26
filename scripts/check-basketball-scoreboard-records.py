"""Offline ESPN fixtures through the existing Python and browser table readers."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
MOD = runpy.run_path(str(ROOT / 'scripts/basketball-scoreboard-records.py'))
apply_records, merge_records = MOD['apply_records'], MOD['merge_records']
CONTEXT = runpy.run_path(str(ROOT / 'scripts/sports-context.py'))


def fixture(slug='nba'):
    year = 2025 if slug == 'wnba' else 2026
    start = '2025-08-14T19:00Z' if slug == 'wnba' else '2025-12-14T19:00Z'
    feed = 'basketball/' + slug
    source = f'https://www.espn.com/{slug}/game/_/gameId/15/b-a'.replace('/nba-development/', '/nba-g-league/')
    ctx = dict(provider='ESPN', leagueSlug=slug, seasonYear=year, source=source, teamIds=['1', '2'],
               feed=feed, leagueName=slug, tableKey=f'ESPN|{feed}|{year}')
    row = dict(provider='ESPN', id='espn-basketball-15', start=start, date=start[:8]+'15',
               checkedAt=start[:11]+'15:00Z', status='scheduled', competition=slug, source=source,
               gender=MOD['GENDER'][slug], aId='1', bId='2', a='Alpha', b='Beta', sourceContexts=[ctx])
    people = [dict(homeAway=role, id=tid, team={'id':tid, 'displayName':name},
                   records=[dict(type='home', summary='9-1'), dict(type='total', summary=record)])
              for role, tid, name, record in [('away', '2', 'Beta', '0-2'), ('home', '1', 'Alpha', '3-1')]]
    event = dict(id='15', date=start, season=dict(year=year, type=2, slug='regular-season'),
                 competitions=[dict(id='15', date=start, competitors=people)])
    return CONTEXT['apply'](row, {}, 'basketball'), event


class Scoreboard(unittest.TestCase):
    def test_native_season_and_order(self):
        for slug in MOD['GENDER']:
            row, event = fixture(slug)
            original = deepcopy(event)
            self.assertEqual(apply_records(row, event), 2)
            self.assertEqual(event, original)
            self.assertEqual(apply_records(row, event), 0)
            home, away = row['standings']
            self.assertEqual((home['wins'], home['losses'], home['played']), (3, 1, 4))
            self.assertEqual((away['wins'], away['losses']), (0, 2))
            self.assertEqual(away['season'], '2025' if slug == 'wnba' else '2025-26')
            for side in row['standings']:
                self.assertTrue(CONTEXT['basketball_verified_record'](side))
                self.assertIsNone(side['rank'])
                self.assertEqual(side['checkedAt'], row['checkedAt'])
                self.assertEqual(side['source'], row['source'])

    def test_explicit_event_stage(self):
        row, event = fixture()
        for person in event['competitions'][0]['competitors']:
            person.pop('records')
        apply_records(row, event)
        self.assertEqual(row['round'], 'Regular Season')
        proof = row['fieldEvidence']['round']
        self.assertEqual(proof['basis'], 'explicit_espn_event_stage')
        self.assertEqual(proof['sourceMatchId'], row['id'])
        self.assertEqual(proof['sourceTeamIds'], [row['aId'], row['bId']])
        self.assertEqual(proof['checkedAt'], row['checkedAt'])
        self.assertEqual(proof['source'], row['source'])

    def test_stage_ambiguity_and_existing_round(self):
        for edit in (lambda r,e: e['season'].pop('slug'),
                     lambda r,e: e['season'].update(slug='post-season'),
                     lambda r,e: e['competitions'][0].update(series={'title':'Series 1'}),
                     lambda r,e: r.update(roundConflict=True),
                     lambda r,e: r.update(round='Round 12', fieldEvidence={'round':{'basis':'exact_round'}})):
            row, event = fixture()
            edit(row, event)
            before = deepcopy(row)
            apply_records(row, event)
            self.assertEqual(row.get('round'), before.get('round'))
            self.assertEqual(row.get('fieldEvidence', {}).get('round'),
                             before.get('fieldEvidence', {}).get('round'))

    def test_actual_daily_columns(self):
        row, event = fixture()
        apply_records(row, event)
        js = """
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const c={window:{},Intl,Date,Set,URL,URLSearchParams};vm.createContext(c);
for(const f of ['hub-core','sports-daily'])vm.runInContext(fs.readFileSync('dist/'+f+'.js','utf8'),c);
const S=c.window.RallybookSports,row=JSON.parse(fs.readFileSync(0,'utf8'));
const headers=S.columns('basketball'), cells=S.rowCells(row,'basketball');
assert(cells[1].includes('Regular Season'));
assert(cells[headers.indexOf('Win % ทีมA')].includes('75.00%'));
assert(cells[headers.indexOf('Win % ทีมB')].includes('0.00%'));
const missing=Object.fromEntries(S.dailyMissingColumns([row],'basketball').map(f=>[f.name,f.missing]));
assert.equal(missing['รอบแข่งขัน'],0);
for(const s of [' A',' B']){
 for(const col of ['Win %','ชนะ','แพ้'])assert.equal(missing[col+s],0);
 assert.equal(missing['อันดับลีก'+s],1);
}
"""
        subprocess.run(['node', '-e', js], input=json.dumps(row), cwd=ROOT, text=True, check=True)

    def test_only_unambiguous_total(self):
        for raw in ([], None, [{'type':'home','summary':'2-1'}],
                    [{'type':'total','summary':'2-1'}, {'type':'total','summary':'2-2'}],
                    *[[dict(type='total', summary=x)] for x in (None, True, '0-0', '2-1-1', '4.5-1', '-1-2')]):
            row, event = fixture()
            event['competitions'][0]['competitors'][0]['records'] = raw
            self.assertEqual(apply_records(row, event), 1)
            self.assertIsNone(row['standings'][1])

    def test_scope(self):
        for edit in (lambda r,e: r.update(sourceConflicts=True), lambda r,e: r.update(gender='women'),
                     lambda r,e: r.update(provider='Scores24'), lambda r,e: r.update(checkedAt='invalid'),
                     lambda r,e: r.update(date='2025-12-14'), lambda r,e: e.update(id='555'),
                     lambda r,e: e.update(links=[{'href':'https://www.espn.com/wnba/game/_/gameId/15'}]),
                     lambda r,e: e['season'].update(year=2025), lambda r,e: e['season'].update(type=3),
                     lambda r,e: r['sourceContexts'][0].update(teamIds=['2', '1']),
                     lambda r,e: e['competitions'][0]['competitors'][1]['team'].update(id='2'),
                     lambda r,e: e['competitions'][0]['competitors'][0].update(homeAway='home')):
            row, event = fixture()
            edit(row, event)
            self.assertEqual(apply_records(row, event), 0)
            self.assertIsNone(row.get('round'))
            self.assertNotIn('round', row.get('fieldEvidence', {}))

    def test_retention_and_transfer(self):
        row, event = fixture()
        incoming = deepcopy(row)
        incoming['checkedAt'] = '2025-12-14T16:00Z'
        apply_records(incoming, event)
        table = {'rank':3, 'checkedAt':'2025-12-14T10:00Z', 'basis':'latest_verified_table'}
        row['standings'] = [table, None]
        self.assertEqual(merge_records(row, incoming), 1)
        self.assertEqual(row['standings'][0], table)
        self.assertEqual(row['standings'][1]['checkedAt'], incoming['checkedAt'])
        self.assertEqual(apply_records(row, event), 0)
        self.assertIsNot(row['standings'][1]['views'], incoming['standings'][1]['views'])
        incoming['standings'][0]['wins'] = 8
        incoming['standings'][1]['checkedAt'] = row['checkedAt']
        self.assertEqual(merge_records(fixture()[0], incoming), 0)
        self.assertEqual(merge_records(fixture('wnba')[0], incoming), 0)

    def test_updated_fallback(self):
        row, event = fixture()
        apply_records(row, event)
        row['checkedAt'] = '2025-12-14T16:00Z'
        event['competitions'][0]['competitors'][0]['records'][1]['summary'] = '1-2'
        self.assertEqual(apply_records(row, event), 2)
        self.assertEqual(row['standings'][1]['record'], '1-2')


if __name__ == '__main__':
    unittest.main()
