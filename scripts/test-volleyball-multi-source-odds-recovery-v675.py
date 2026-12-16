"""Synthetic multi-source volleyball archive/direct recovery; no network."""
import copy
import runpy
from pathlib import Path
import unittest

HERE=Path(__file__).resolve().parent
T=runpy.run_path(str(HERE/"test-volleyball-daily-odds-sync.py"))
NOW=T["NOW"]; fixture=T["fixture"]; quote=T["quote"]; apply=T["apply"]

def direct(row,provider="Example",stamp="2026-11-30T14:40:00Z",prices=(1.7,2.3),**kw):
    return dict(dict(provider=provider,source="https://example.invalid/odds",checkedAt=stamp,
        market="match_winner",period="match",phase="prematch",identityVerified=True,sameBookmaker=True,
        rowBinding={k:row[k] for k in ("id","provider","aId","bId","start")},
        sides=[dict(bookmaker="Book",price=p) for p in prices]),**kw)

class MultiSourceTests(unittest.TestCase):
    def test_direct_when_archive_missing(self):
        m=fixture();q=direct(m);m["priceQuotes"]=[q]
        original=copy.deepcopy(q)
        r=apply([m],[])
        self.assertEqual(r["changed"],1)
        self.assertEqual(r["multiSourceRecovery"]["changedByRoute"],{"direct":1})
        self.assertEqual(r["multiSourceRecovery"]["changedByProvider"],{"Example":1})
        self.assertEqual(m["prices"],[1.7,2.3])
        self.assertEqual(m["priceInfo"],original)
        self.assertEqual(m["priceQuotes"],[original])
        self.assertEqual(apply([m],[])["changed"],0)

    def test_choose_newest_complete_source(self):
        m=fixture();m["priceQuotes"]=[direct(m,provider="Source B")]
        r=apply([m],[quote("A"),quote("B")])
        self.assertEqual(m["priceInfo"]["provider"],"Source B")
        self.assertEqual(r["multiSourceRecovery"]["changedByRoute"],{"direct":1})
        m=fixture();m["priceQuotes"]=[direct(m,stamp="2026-11-30T14:10:00Z")]
        r=apply([m],[quote("A"),quote("B")])
        self.assertEqual(r["multiSourceRecovery"]["changedByRoute"],{"archive":1})

    def test_conflicting_same_observation(self):
        m=fixture()
        m["priceQuotes"]=[direct(m),direct(m,prices=(1.8,2.2))]
        r=apply([m],[])
        self.assertEqual(r["changed"],0)
        self.assertEqual(r["multiSourceRecovery"]["conflictingObservationGroups"],1)
        m["priceQuotes"].append(direct(m,provider="Independent",prices=(1.9,2.1)))
        r=apply([m],[])
        self.assertEqual(m["priceInfo"]["provider"],"Independent")

    def test_archive_direct_conflict(self):
        m=fixture()
        m["priceQuotes"]=[direct(m,stamp="2026-11-30T14:30:00Z")]
        r=apply([m],[quote("A"),quote("B")])
        self.assertEqual(r["changed"],0)
        self.assertEqual(r["multiSourceRecovery"]["conflictingObservationGroups"],1)

    def test_invalid_direct_evidence(self):
        for patch in ({"identityVerified":False},{"sameBookmaker":False},{"bookmakerStatus":"not_disclosed"},
                      {"source":"https://["},{"source":"https://user:pass@example.invalid/odds"},
                      {"rowBinding":None},{"phase":"close"},{"phase":"live"},
                      {"checkedAt":"2026-11-30T13:59:00Z"},{"checkedAt":"2026-11-30T15:01:00Z"},
                      {"sides":[{"bookmaker":"Book","price":1.9}]},{"observationBasis":"archive_verified_pair"}):
            m=fixture();m["priceQuotes"]=[direct(m,**patch)]
            self.assertEqual(apply([m],[])["changed"],0,patch)
        m=fixture();q=direct(m);q["rowBinding"]["aId"]="other";m["priceQuotes"]=[q]
        self.assertEqual(apply([m],[])["changed"],0)

    def test_scores24_native_context(self):
        m=fixture(id="scores24-volleyball-123",aId="10",bId="20")
        q=direct(m,provider="Scores24",source="https://scores24.live/en/volleyball/odds",
                 sourceMatchId="123",teamIds=["10","20"],sourceTeamIds=["10","20"])
        m["priceQuotes"]=[q]
        self.assertEqual(apply([m],[])["changed"],0)
        m["sourceContexts"]=[dict(provider="Scores24",providerMatchId="123",teamIds=["10","20"],sourceTeamIds=["10","20"])]
        self.assertEqual(apply([m],[])["changed"],1)

    def test_closed_duplicate_and_live_phase(self):
        for m in (fixture(status="completed"),fixture(status="live",start="2026-11-30T14:00:00Z")):
            m["priceQuotes"]=[direct(m)]
            self.assertEqual(apply([m],[])["changed"],0)
        m=fixture();m["priceQuotes"]=[direct(m)]
        self.assertEqual(apply([m,copy.deepcopy(m)],[])["changed"],0)
        m=fixture(status="live",start="2026-11-30T14:00:00Z")
        m["priceQuotes"]=[direct(m,phase="live",period="match-inplay")]
        self.assertEqual(apply([m],[])["changed"],1)

if __name__=="__main__":
    unittest.main()
