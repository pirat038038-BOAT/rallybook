"""Offline validation for the full 250-target roadmap."""
from copy import deepcopy
from volleyball_league_expansion_v632 import build_expansion, load_b, load_c, load_d
from volleyball_priority_daily_v628 import load_registry
from volleyball_league_roadmap_v630 import QUOTAS

def reject(a,b,c,d):
    try:build_expansion(a,b,c,d)
    except ValueError:return
    raise AssertionError("Invalid registry accepted")

def main():
    a,b,c,d=load_registry(),load_b(),load_c(),load_d()
    r=build_expansion(a,b,c,d)
    assert r["version"]=="6.34"
    assert r["registeredByPriority"]=={"A":33,"B":67,"C":100,"D":50}
    assert r["registeredCandidates"]==250 and r["remainingUnnamedSlots"]==0
    assert r["registrationPct"]==100
    assert r["candidatesWithDiscoveryIds"]==158
    assert r["verifiedSeasonCoveragePct"] is None
    for region in r["regions"]:
        assert (region["registeredMen"],region["registeredWomen"])==QUOTAS[region["continent"]]
        assert region["remaining"]==0
    assert build_expansion(a,b,c)["registeredCandidates"]==200
    bad=deepcopy(d);bad["targets"][0]["key"]=c["targets"][0]["key"];reject(a,b,c,bad)
    bad=deepcopy(d);bad["targets"][0]["providerLeads"]=deepcopy(c["targets"][0]["providerLeads"]);reject(a,b,c,bad)
    bad=deepcopy(d);bad["targets"][0]["providerBindings"]=[{"sourceId":1}];reject(a,b,c,bad)
    bad=deepcopy(d);bad["targets"].pop();reject(a,b,c,bad)
    reject(a,b,None,d)
    print("PASS all 250 registration targets, regional quotas, no automatic bindings, identity safeguards and backward compatibility")

if __name__=="__main__":main()
