"""Offline validation for the 200-competition expansion."""
from copy import deepcopy
from volleyball_league_expansion_v632 import build_expansion, load_b, load_c
from volleyball_priority_daily_v628 import load_registry

def reject(a,b,c):
    try:build_expansion(a,b,c)
    except ValueError:return
    raise AssertionError("Invalid expansion accepted")

def main():
    a,b,c=load_registry(),load_b(),load_c()
    r=build_expansion(a,b,c)
    assert r["registeredByPriority"]=={"A":33,"B":67,"C":100}
    assert r["registeredCandidates"]==200 and r["remainingUnnamedSlots"]==50
    assert r["registrationPct"]==80 and r["targetCompetitions"]==250
    assert sum(x["remaining"] for x in r["regions"])==50
    assert r["candidatesWithDiscoveryIds"]==136
    assert r["verifiedSeasonCoveragePct"] is None
    bad=deepcopy(c);bad["targets"][0]["key"]=b["targets"][0]["key"];reject(a,b,bad)
    bad=deepcopy(c);bad["targets"][0]["providerLeads"]=deepcopy(b["targets"][0]["providerLeads"]);reject(a,b,bad)
    bad=deepcopy(c);bad["targets"][0]["providerBindings"]=[{"sourceId":1}];reject(a,b,bad)
    bad=deepcopy(c);bad["targets"].pop();reject(a,b,bad)
    assert build_expansion(a,b)["registeredCandidates"]==100
    print("PASS 200 candidate counts, regional quotas, source-ID collision checks, no automatic binding and A/B compatibility")

if __name__=="__main__":main()
