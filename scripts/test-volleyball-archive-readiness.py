import unittest
from volleyball_archive_readiness import report

NOW="2026-12-08T16:00:00Z"
def fixture(i,**kw):
    return {**dict(id=str(i),provider="ESPN",date="2026-12-08",start="2026-12-08T09:00:00Z",
        checkedAt="2026-12-08T12:00:00Z",aId="1",bId="2",gender="women",discipline="teams",
        status="completed",score=[3,0],winner=1,periodScores=[[25,25,25],[20,21,22]]),**kw}
class TestReadiness(unittest.TestCase):
    def test_counts(self):
        rows=[fixture(1),fixture(2,periodScores=None),fixture(3,periodScores=[[25],[20]]),
              fixture(4,gender=None),fixture(5,status="scheduled"),fixture(6,aId="0"),
              fixture(7),fixture(7),fixture(8,score=[2,0]),fixture(9,sourceConflicts=["x"])]
        r=report(dict(sport="volleyball",date="2026-12-08",matches=rows),NOW)
        self.assertEqual(r["matches"],10)
        self.assertEqual(r["counts"],dict(final_valid_complete_sets=1,final_valid_sets_missing=1,
            final_valid_sets_conflicting_or_partial=1,missing_scope=1,scheduled_metadata_candidate=1,
            invalid_team_ids=1,duplicate_provider_id=2,invalid_final_result=1,source_conflict=1))
        self.assertEqual(r["counts"],r["byProvider"]["ESPN"])
    def test_empty(self):
        r=report(dict(sport="volleyball",date="2026-12-08",matches=[]),NOW)
        self.assertEqual(r["counts"],{})
if __name__=="__main__":unittest.main()
