"""Offline integration checks for the weekly Football Daily writer."""
import copy
import datetime as dt
import json
from pathlib import Path
import runpy
import tempfile
import unittest

HERE = Path(__file__).parent
W = runpy.run_path(str(HERE/'enrich-football-week.py'))
H = runpy.run_path(str(HERE/'hourly-sport-recovery.py'))
STANDINGS = runpy.run_path(str(HERE/'check-football-week-standings.py'))


class Week(unittest.TestCase):
    def setUp(self):
        sample = STANDINGS['Standings']()
        sample.setUp()
        self.row, self.day, self.tables, self.now = sample.row, sample.day, sample.doc, sample.now
        self.row.update(gender='', country='England', prices=[2.0, 3.0], score=[None,None])
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.board = self.root / 'dist/sports-daily/football' / (self.day+'.json.gz')
        self.detail = self.root / 'dist/sports-detail/football'
        self.form = self.detail / 'form' / self.board.name
        for path in (self.board.parent, self.detail, self.root/'data'):
            path.mkdir(parents=True)
        W['save'](self.board, dict(sport='football', date=self.day, matches=[self.row]))
        W['save'](self.detail/'tables.json.gz', self.tables)
        W['save'](self.detail/'history.json.gz', dict(sport='football', matches=[]))

    def replay(self, write=True):
        return W['run'](self.root, write=write, clock=lambda:self.now)['days']

    def test_scope_upgrade_reproduces_proof(self):
        new = copy.deepcopy(self.row)
        W['TABLES']['apply']([new],self.tables,self.day,self.now)
        W['RECOVERY']['META']['apply']([new],self.day,self.now)
        old = dict(self.row, checkedAt='2026-12-26T12:00:00Z')
        merged = H['integrate'](old, new, 'football')
        self.assertEqual((merged['gender'], merged['discipline']), ('men','teams'))
        self.assertEqual(merged['prices'], old['prices'])
        self.assertEqual(old['gender'], '')
        self.assertIsNone(H['integrate'](old, new, 'basketball'))
        self.assertIsNone(H['integrate'](dict(old, gender='women'),new,'football'))
        for patch in [dict(fieldEvidence={}), dict(genderConflict=True), dict(sourceContexts=[]),
                      dict(aId='987'),dict(competition='Other'),dict(supplemental=True)]:
            self.assertIsNone(H['integrate'](old,dict(new,**patch),'football'),patch)

    def test_provider_postponement_keeps_score_empty(self):
        old = dict(self.row, checkedAt='2026-12-26T12:00:00Z')
        for status in ('postponed','cancelled'):
            new = dict(self.row, status=status)
            merged = H['integrate'](old,new,'football')
            self.assertEqual(merged['status'],status)
            self.assertEqual(merged['score'],[None,None])
            self.assertIsNone(H['integrate'](old,dict(new,score=[1,0]),'football'))
            self.assertIsNone(H['integrate'](dict(old,status='completed'),new,'football'))

    def test_week_and_previous_season(self):
        table = self.tables['tables'][0]
        prev = dict(source=table['source'].replace('season=2026','season=2025'),
                    checkedAt='2026-08-01T00:00:00Z', end='2026-06-01T00:00:00Z',
                    season='2025-26 English League Championship',
                    teams={'11':[[4,'2025-26 English League Championship']]})
        path = self.root/'data/previous-league-tables.json.gz'
        W['save'](path,{table['key']:prev})
        for patch in (dict(currentSeason=True),dict(source=table['source']),
                      dict(end='2027-06-01T00:00:00Z'),dict(season='2024-25 English League Championship')):
            self.assertFalse(W['verified_previous']({table['key']:dict(prev,**patch)},self.now))
        saved = self.board.read_bytes()
        dry = self.replay(False)
        self.assertEqual(saved,self.board.read_bytes())
        self.assertFalse(self.form.exists())
        self.assertEqual(len(dry),8)
        self.assertEqual(dry['2026-12-31']['state'],'unavailable')
        self.assertEqual(dry[self.day]['form']['previousRankSides'],1)
        self.assertEqual(self.replay(), dry)
        row = W['read'](self.board)['matches'][0]
        for key in ('id','date','time','prices','priceInfo','score','status','checkedAt','a','b','aId','bId'):
            self.assertEqual(row[key], self.row[key])
        self.assertEqual(row['standings'][0]['draws'],0)
        self.assertEqual(W['read'](self.form)['matches'][row['id']]['previous'][0]['rank'],4)
        previous_bytes = (self.board.read_bytes(), self.form.read_bytes())
        self.assertEqual(self.replay()[self.day]['gains'], {})
        self.assertEqual(previous_bytes,(self.board.read_bytes(),self.form.read_bytes()))

    def test_bad_board_does_not_affect_another_date(self):
        other = self.board.with_name('2026-12-31.json.gz')
        other.write_bytes(b'corrupt')
        result = self.replay()
        self.assertEqual(result['2026-12-31']['state'],'invalid_board_retained')
        self.assertEqual(other.read_bytes(),b'corrupt')
        self.assertEqual(result[self.day]['retainedStandings']['fixtures'],1)
        W['save'](self.board,dict(sport='football',date=self.day,matches=[self.row,self.row]))
        self.assertEqual(self.replay()[self.day]['state'],'invalid_board_retained')

    def test_provider_outage_and_wrong_season(self):
        boards = {self.day:W['read'](self.board)}
        def fake(url, ttl):
            if 'standings' in url:
                return json.dumps(dict(name='English League Championship', season={'year':2025})), self.now.isoformat()
            raise TimeoutError()
        tables, rounds, errors = W['fetch_sources'](boards,fake,None,lambda:self.now)
        self.assertFalse(tables['tables'] or rounds)
        self.assertEqual(errors, {'eng.2':'ValueError',self.day:'TimeoutError'})

    def test_fresh_conflict_blocks_older_table(self):
        conflicting = copy.deepcopy(self.tables)
        conflicting['tables'][0]['rows'][0]['teamId'] = '100'
        board = W['read'](self.board)
        stats = W['process'](board, {'matches':{}}, conflicting, self.tables, None,
                             {'matches':[]}, {}, {}, self.now)
        self.assertFalse(stats['retainedStandings']['fixtures'])
        self.assertEqual(board['matches'][0]['standings'],[None,None])

    def test_crossing_midnight_stops_all_writes(self):
        clock = iter([self.now,self.now+dt.timedelta(hours=2)])
        saved = self.board.read_bytes()
        with self.assertRaises(ValueError):
            W['run'](self.root,write=True,clock=lambda:next(clock))
        self.assertEqual(saved,self.board.read_bytes())


    def test_previous_rank_requires_consistent_native_ids_and_prior_time(self):
        sample = STANDINGS['Standings']()
        sample.setUp()
        sample.scope("aus.w.1", "A-League Women", "Australian A-League Women", "Australia", "women")
        table, row = sample.table, sample.row
        prev = dict(source=table["source"].replace("season=2026","season=2025"),
                    season="2025-26 Australian A-League Women", end="2026-07-01",
                    checkedAt="2026-08-11T00:00:00Z", currentSeason=False,
                    teams={"11":[[2,"Regular Season"]],"22":[[1,"Regular Season"]]})
        prior = W["verified_previous"]({table["key"]:prev},self.now)
        self.assertTrue(prior)
        for patch in (dict(currentSeason=True), dict(end="2026-08-11"),
                      dict(source=prev["source"].replace("aus.w.1","aus.1"))):
            self.assertFalse(W["verified_previous"]({table["key"]:{**prev,**patch}},self.now))
        W["TABLES"]["apply"]([row],sample.doc,self.day,self.now)
        row["sourceContexts"] = []
        places = W["closed_ranks"](row,prior,self.now)
        self.assertEqual([r["rank"] for r in places], [2,1])
        self.assertFalse(row["sourceContexts"])
        for patch in (dict(aId="33"), dict(competition="A-League Men"),
                      dict(standings=row["standings"][::-1]),dict(gender="men")):
            self.assertEqual(W["closed_ranks"]({**row,**patch},prior,self.now), [None,None])
        prior[table["key"]]["checkedAt"] = row["start"]
        self.assertEqual(W["closed_ranks"](row,prior,self.now), [None,None])


if __name__ == '__main__':
    unittest.main()
