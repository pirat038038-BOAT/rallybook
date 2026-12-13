"""Read-only Priority A source mapping. Exact candidates are not approvals."""
import json
import unicodedata
from pathlib import Path
from collections import Counter
from volleyball_source_integration_v2 import resolve
from volleyball_database_center import _rows

REGISTRY=Path(__file__).resolve().parents[1]/"data/volleyball-priority-a-v6.json"

def norm(value):
    return " ".join(unicodedata.normalize("NFKC",str(value or "")).casefold().split())

def country(value):
    v=norm(value)
    return {"usa":"united states","us":"united states","turkey":"türkiye","south korea":"south korea","korea republic":"south korea"}.get(v,v)

def mapping(conn, registry=None):
    registry=registry if registry is not None else json.loads(REGISTRY.read_text(encoding="utf-8"))
    targets=registry["targets"]
    keys=Counter(t["key"] for t in targets)
    if any(n!=1 for n in keys.values()):
        raise ValueError("Duplicate registry key")
    comps=_rows(conn,"SELECT id,name,country,gender,discipline FROM vb2_competitions")
    reviewed=bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='vb2_binding_reviews'").fetchone())
    rows=[]
    for t in targets:
        if t.get("priority")!="A":continue
        candidates=[c for c in comps if country(c["country"])==country(t["country"]) and
            c["gender"]==t["gender"] and c["discipline"]==t["discipline"] and
            norm(c["name"])==norm(t["candidateLeague"])]
        bindings=[]
        invalid=0
        # Explicit registry bindings must be independently reviewed in VB2.
        for b in t.get("providerBindings",[]):
            try:
                if not reviewed:raise ValueError("Review table absent")
                cid=resolve(conn,b["sourceId"],"competition",b["externalId"])
                if cid not in {c["id"] for c in candidates}:raise ValueError("Scope mismatch")
                bindings.append({"sourceId":b["sourceId"],"canonicalId":cid})
            except (KeyError,ValueError,TypeError,PermissionError):
                invalid+=1
        state="review_required"
        if len(candidates)>1:state="ambiguous"
        elif not candidates:state="missing_competition"
        elif bindings and not invalid:state="bound"
        elif invalid:state="binding_review_required"
        cid=candidates[0]["id"] if len(candidates)==1 else None
        seasons=_rows(conn,"SELECT id,label FROM vb2_seasons WHERE competition_id=? ORDER BY label DESC",(cid,)) if cid else []
        rows.append({"key":t["key"],"country":t["country"],"gender":t["gender"],
            "league":t["candidateLeague"],"state":state,"candidate_count":len(candidates),
            "candidate_id":cid,"seasons":seasons,"approved_bindings":bindings,"invalid_bindings":invalid})
    counts=Counter(r["state"] for r in rows)
    return {"version":"6.2","targets":len(rows),"counts":dict(counts),"rows":rows,
        "note":"Exact names are discovery candidates only. No provider requests, automatic aliases or database writes."}
