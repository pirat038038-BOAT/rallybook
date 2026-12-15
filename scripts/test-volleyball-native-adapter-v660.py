"""V6.60 reviewed native adapter regression (synthetic data only)."""
import sqlite3
import unittest
from copy import deepcopy
from volleyball_historical_results_v6 import migrate
from volleyball_source_integration_v2 import bind_reviewed_batch
from volleyball_native_adapter_v660 import ingest,readiness
NOW="2026-12-15T18:00:00Z"
DAY="2026-12-15"
URL="https://scores24.live/en/volleyball/m-example-123"
class NativeAdapterTest(unittest.TestCase):
    def setUp(self):
        c=self.conn=sqlite3.connect(":memory:")
        self.addCleanup(c.close);migrate(c)
        c.execute("INSERT INTO vb2_sources VALUES(1,'Scores24','https://scores24.live','owned','Synthetic fixture only')")
        c.execute("INSERT INTO vb2_competitions VALUES(1,'SuperLega','Italy','M','indoor','1')")
        c.execute("INSERT INTO vb2_seasons VALUES(1,1,'2026/27')")
        c.executemany("INSERT INTO vb2_teams VALUES(?,?,'Italy','M','indoor','club')",[(1,"Alpha"),(2,"Beta")])
        c.execute("INSERT INTO vb2_matches VALUES(1,1,1,2,'2026-12-15T12:00:00Z','scheduled',NULL,NULL)")
        bind_reviewed_batch(c,1,[dict(entity_type=k,external_id=e,canonical_id=i,source_url=URL,observed_at="2026-12-01T00:00:00Z") for k,e,i in [("competition","italy-superlega",1),("season","native-season",1),("team","1",1),("team","2",2),("match","scores24-volleyball-123",1)]],reviewer="test",review_note="Synthetic only",reviewed_at="2026-12-02T00:00:00Z")
        c.commit()
        self.row=dict(id="scores24-volleyball-123",provider="Scores24",source=URL,date=DAY,start=DAY+"T12:00:00Z",checkedAt=DAY+"T14:00:00Z",country="Italy",countryBasis="league",gender="men",discipline="teams",competition="SuperLega",a="Alpha",b="Beta",aId="1",bId="2",status="completed",score=[3,0],winner=1,periodScores=[[25,25,25],[20,19,21]],sourceContexts=[dict(provider="Scores24",providerMatchId="123",leagueSlug="italy-superlega",leagueName="SuperLega",source=URL,sourceTeamIds=["1","2"],teamIds=["1","2"],tableKey="Scores24|volleyball|italy-superlega")])
    def run_adapter(self,*,dry=True,row=None,**overrides):
        args=dict(league_key="VB_ITA_M_01",season_id=1,source_id=1,competition_external_id="italy-superlega",season_external_id="native-season",document={"sport":"volleyball","date":DAY,"matches":[self.row if row is None else row]},match_ids=["scores24-volleyball-123"])
        args.update(overrides)
        return ingest(self.conn,NOW,dry_run=dry,**args)
    def test_atomic_apply(self):
        self.assertEqual(readiness(self.conn,NOW)["targetLeagues"],33)
        self.assertEqual(self.run_adapter()["setScoresAddedOrPlanned"],3)
        self.assertEqual(self.conn.execute("SELECT status FROM vb2_matches").fetchone()[0],"scheduled")
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb2_set_scores").fetchone()[0],0)
        r=self.run_adapter(dry=False)
        self.assertEqual(r["updatedOrPlanned"],1)
        self.assertEqual(r["setObservationsAddedOrPlanned"],3)
        self.assertEqual(self.conn.execute("SELECT status FROM vb2_matches").fetchone()[0],"completed")
        self.assertEqual(self.run_adapter(dry=False)["setScoresAddedOrPlanned"],0)
        self.assertEqual(self.run_adapter(dry=False)["retained"],1)
    def test_reject(self):
        for delta in ({"gender":"women"},{"sourceConflicts":["conflict"]},{"start":DAY+"T11:00:00Z"},{"periodScores":[[25,25,25],[25,20,20]]},{"checkedAt":DAY+"T11:00:00Z"},{"aId":"2"}):
            with self.assertRaises(ValueError):self.run_adapter(dry=False,row={**self.row,**delta})
        with self.assertRaises(PermissionError):self.run_adapter(season_external_id="unreviewed")
        with self.assertRaises(ValueError):self.run_adapter(document={"sport":"volleyball","date":DAY,"matches":[self.row,self.row]})
        self.assertEqual(self.conn.execute("SELECT status FROM vb2_matches").fetchone()[0],"scheduled")
        self.assertEqual(self.conn.execute("SELECT count(*) FROM vb2_result_observations").fetchone()[0],0)
        self.conn.execute("UPDATE vb2_sources SET import_permission='display_only'");self.conn.commit()
        with self.assertRaises(PermissionError):self.run_adapter()
if __name__=="__main__":unittest.main()
