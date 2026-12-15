import copy
import unittest
from datetime import datetime,timezone
from volleyball_provider_discovery_v656 import build,native_scope

NOW=datetime(2026,12,15,8,tzinfo=timezone.utc)
DAY="2026-12-15"
def fixture(mid="123",slug="italy-superlega"):
    source="https://scores24.live/en/volleyball/m-example-"+mid
    return dict(id="scores24-volleyball-"+mid,provider="Scores24",source=source,
        date=DAY,start="2026-12-15T12:00:00+00:00",checkedAt="2026-12-15T07:00:00+00:00",
        country="Italy",countryBasis="league",gender="men",discipline="teams",
        competition="SuperLega",a="Alpha",b="Beta",aId="1",bId="2",status="scheduled",
        sourceContexts=[dict(provider="Scores24",providerMatchId=mid,leagueSlug=slug,
            leagueName="SuperLega",source=source,sourceTeamIds=["1","2"],teamIds=["1","2"],
            tableKey="Scores24|volleyball|"+slug)])
def boards(rows):
    return {DAY:dict(sport="volleyball",date=DAY,matches=rows)}
class DiscoveryTest(unittest.TestCase):
    def test_native_lead_only(self):
        data=boards([fixture(),fixture("124")])
        before=copy.deepcopy(data)
        result=build(data,NOW)
        self.assertEqual(data,before)
        self.assertEqual(result["targetLeagues"],33)
        self.assertEqual(result["leaguesWithNativeIdLeads"],1)
        scope=result["nativeScopes"][0]
        self.assertEqual(scope["externalId"],"italy-superlega")
        self.assertEqual(scope["distinctFixtureIds"],2)
        self.assertEqual(scope["candidateKeys"],["VB_ITA_M_01"])
        self.assertEqual(scope["state"],"priority_candidate")
        self.assertEqual(next(r for r in result["reviewQueue"] if r["key"]=="VB_ITA_M_01")["registryBindingCount"],0)
    def test_reject_invalid_scope(self):
        r=fixture()
        for patch in ({"gender":"unknown"},{"countryBasis":"venue"},{"sourceConflicts":["x"]},
            {"checkedAt":"2026-12-15T09:00:00Z"},{"aId":"9"},{"start":"2026-12-16T12:00:00Z"},
            {"sourceContexts":[]},{"sourceContexts":[{**r["sourceContexts"][0],"tableKey":"bad"}]},
            {"sourceContexts":[{**r["sourceContexts"][0],"sourceTeamIds":["2","1"]}]}):
            self.assertIsNone(native_scope({**r,**patch},DAY,NOW),patch)
        self.assertEqual(build(boards([r,r]),NOW)["nativeScopeCount"],0)
    def test_conflicting_slug(self):
        r=fixture("124")
        r["country"]="Russia"
        r["competition"]="Superliga"
        r["sourceContexts"][0]["leagueName"]="Superliga"
        result=build(boards([fixture(),r]),NOW)
        self.assertEqual(result["nativeScopes"][0]["state"],"scope_conflict")
        self.assertEqual(result["leaguesWithNativeIdLeads"],0)
if __name__=="__main__":unittest.main()
