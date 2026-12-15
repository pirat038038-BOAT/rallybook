"""V6.35 read-only audit of reviewed canonical competition identities.
No automatic source activation, imports or registry mutations.
"""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from volleyball_league_expansion_v632 import build_expansion,load_b,load_c,load_d
from volleyball_priority_daily_v628 import load_registry,token
from volleyball_league_roadmap_v630 import country
from volleyball_source_integration_v2 import resolve

def identity(c,g,d,n):
    return (country(c),g,d,token(n))

def audit(conn,registries=None):
    a,b,c,d=registries if registries is not None else (load_registry(),load_b(),load_c(),load_d())
    expansion=build_expansion(a,b,c,d)
    targets=[t for r in (a,b,c,d) for t in r["targets"]]
    tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required={"vb2_competitions","vb2_seasons","vb2_sources","vb2_source_records","vb2_binding_reviews"}
    if not required<=tables:
        return {"version":"6.35","state":"schema_missing","targetCompetitions":len(targets),
                "missingTables":sorted(required-tables),"verifiedSeasonCoveragePct":None}
    index=defaultdict(list)
    for cid,n,country_name,g,discipline in conn.execute("SELECT id,name,country,gender,discipline FROM vb2_competitions ORDER BY id"):
        index[identity(country_name,g,discipline,n)].append(cid)
    owners=defaultdict(list)
    for t in targets:
        for cid in index[identity(t["country"],t["gender"],t["discipline"],t["candidateLeague"])]:
            owners[cid].append(t["key"])
    seasons=defaultdict(list)
    for sid,cid,label in conn.execute("SELECT id,competition_id,label FROM vb2_seasons ORDER BY label DESC,id"):
        seasons[cid].append({"id":sid,"label":label})
    reviewed=defaultdict(list)
    for sid,ext,cid,name in conn.execute("""SELECT r.source_id,r.external_id,r.canonical_id,s.name
        FROM vb2_source_records r JOIN vb2_binding_reviews v USING(source_id,entity_type,external_id)
        JOIN vb2_sources s ON s.id=r.source_id
        WHERE r.entity_type='competition' AND s.import_permission IN ('owned','licensed','open_license')
          AND trim(s.permission_note)<>'' AND trim(v.reviewer)<>'' AND trim(v.review_note)<>''
        ORDER BY r.source_id,r.external_id"""):
        try:
            if resolve(conn,sid,"competition",ext)==cid:
                reviewed[cid].append({"sourceId":sid,"externalId":ext,"provider":name})
        except (ValueError,PermissionError,TypeError):
            continue
    rows=[]
    for t in targets:
        candidates=index[identity(t["country"],t["gender"],t["discipline"],t["candidateLeague"])]
        cid=candidates[0] if len(candidates)==1 else None
        collision=cid is not None and len(owners[cid])!=1
        links=reviewed[cid] if cid is not None and not collision else []
        approved={(v["sourceId"],v["externalId"]) for v in links}
        valid=[];invalid=0
        for v in t.get("providerBindings",[]):
            try:
                pair=(v["sourceId"],v["externalId"])
                if pair not in approved or pair in valid:raise ValueError("Invalid configured binding")
                valid.append(pair)
            except (KeyError,TypeError,ValueError):invalid+=1
        proposals=[v for v in links if (v["sourceId"],v["externalId"]) not in valid]
        state=("missing_canonical" if not candidates else "ambiguous_canonical" if len(candidates)!=1 or collision
               else "configured_binding_invalid" if invalid else "configured_binding_valid" if valid
               else "reviewed_binding_available" if links else "canonical_needs_reviewed_binding")
        rows.append({"key":t["key"],"priority":t["priority"],"country":t["country"],"gender":t["gender"],
            "league":t["candidateLeague"],"state":state,"canonicalCandidateIds":candidates,
            "canonicalId":cid if not collision else None,"seasons":seasons[cid] if cid is not None and not collision else [],
            "validConfiguredBindings":len(valid),"invalidConfiguredBindings":invalid,
            "registryReviewProposals":proposals,"verifiedSeasonCoveragePct":None})
    by={}
    for phase in ("A","B","C","D"):
        group=[r for r in rows if r["priority"]==phase]
        by[phase]={"targets":len(group),"states":dict(Counter(r["state"] for r in group))}
    return {"version":"6.35","state":"audited","targetCompetitions":expansion["registeredCandidates"],
            "states":dict(Counter(r["state"] for r in rows)),"byPriority":by,
            "configuredValidLeagues":sum(r["state"]=="configured_binding_valid" for r in rows),
            "leaguesWithRegistryReviewProposals":sum(bool(r["registryReviewProposals"]) for r in rows),
            "verifiedSeasonCoveragePct":None,"rows":rows,
            "note":"Proposals reflect existing authorized reviewed VB2 records, not new approvals. No writes or coverage claims."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    a=p.parse_args()
    if not a.db.is_file():p.error("Existing VB2 database required")
    conn=sqlite3.connect(a.db.resolve().as_uri()+"?mode=ro",uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps(audit(conn),ensure_ascii=False,indent=2))
    finally:conn.close()

if __name__=="__main__":main()
