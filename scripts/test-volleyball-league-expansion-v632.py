"""Offline checks for the V6.32 expansion registry."""
from copy import deepcopy
from volleyball_league_expansion_v632 import build_expansion,load_b
from volleyball_priority_daily_v628 import load_registry

def reject(a,b):
    try:build_expansion(a,b)
    except ValueError:return
    raise AssertionError("Invalid registry accepted")

def main():
    a,b=load_registry(),load_b()
    r=build_expansion(a,b)
    assert r["registeredByPriority"]=={"A":33,"B":67}
    assert r["registeredCandidates"]==100
    assert r["targetCompetitions"]==250 and r["remainingUnnamedSlots"]==150
    assert r["registrationPct"]==40
    assert r["candidatesWithDiscoveryIds"]==63
    assert r["verifiedSeasonCoveragePct"] is None
    assert sum(x["remaining"] for x in r["regions"])==150
    bad=deepcopy(b);bad["targets"][0]["key"]=a["targets"][0]["key"];reject(a,bad)
    bad=deepcopy(b);bad["targets"][1]["providerLeads"]=deepcopy(bad["targets"][0]["providerLeads"]);reject(a,bad)
    bad=deepcopy(b);bad["targets"][0]["providerBindings"]=[{"sourceId":1}];reject(a,bad)
    bad=deepcopy(b);bad["targets"].pop();reject(a,bad)
    bad=deepcopy(b);bad["targets"][0]["continent"]="Africa";bad["targets"][1]["continent"]="Africa";bad["targets"][2]["continent"]="Africa";bad["targets"][3]["continent"]="Africa";bad["targets"][4]["continent"]="Africa";bad["targets"][5]["continent"]="Africa";bad["targets"][6]["continent"]="Africa";bad["targets"][7]["continent"]="Africa";reject(a,bad)
    print("PASS A/B totals, quota reconciliation, duplicate and unapproved-binding rejection")

if __name__=="__main__":main()
