"""Private, offline review of basketball source matching. Never creates approvals.
Reads the collector's existing evidence, not raw provider responses. No network.
"""
import argparse
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

def instant(v):
    try:
        t=datetime.fromisoformat(str(v).replace("Z","+00:00"))
        return t if t.tzinfo and t.utcoffset() is not None else None
    except (ValueError,TypeError,OverflowError):
        return None

def key(v):
    return "".join(c for c in unicodedata.normalize("NFKD",str(v or "")).casefold() if c.isalnum())

def pair(a,b):
    return sorted((key(a),key(b)))

def review(doc,day=None):
    if doc.get("sport")!="basketball" or not isinstance(doc.get("reviewOnly"),list):
        raise ValueError("expected private basketball mapping report")
    zone=ZoneInfo("Asia/Bangkok")
    groups=Counter()
    details=[]
    for r in doc["reviewOnly"]:
        if not isinstance(r,dict):
            continue
        t=instant(r.get("kickoff"))
        if day and (not t or t.astimezone(zone).date().isoformat()!=day):
            continue
        candidates=r.get("candidates")
        if not isinstance(candidates,list):
            candidates=[]
        category="manual_review_required"
        delta=None
        if not t:
            category="invalid_source_time"
        elif len(candidates)!=1 or not isinstance(candidates[0],dict):
            category="ambiguous_or_missing_candidate"
        else:
            c=candidates[0]
            ct=instant(c.get("start"))
            names=pair(r.get("home"),r.get("away"))
            exact=all(names) and names[0]!=names[1] and names==pair(c.get("a"),c.get("b"))
            if ct:
                delta=int((ct-t).total_seconds())
            if not ct:
                category="invalid_candidate_time"
            elif abs(delta)>=60:
                category="kickoff_shift_review"
            elif exact and c.get("sameLeague") is False:
                category="competition_label_review"
            elif not exact:
                category="participant_name_review"
            elif c.get("sameLeague") is True:
                category="identity_or_context_review"
        groups[category]+=1
        details.append({"sourceMatchId":r.get("sourceMatchId"),"category":category,
                        "kickoffDeltaSeconds":delta,"sourceLeague":r.get("league"),
                        "candidateCount":len(candidates),"requiresIndependentEvidence":True})
    catalog=doc.get("sourceCatalog",[])
    states=Counter()
    for r in catalog if isinstance(catalog,list) else []:
        if not isinstance(r,dict):
            continue
        t=instant(r.get("kickoffUtc"))
        if day and (not t or t.astimezone(zone).date().isoformat()!=day):
            continue
        league=str(r.get("league",""))
        virtual=bool(re.search(r"\b(?:e[- ]?basketball|esports|virtual)\b",league,re.I))
        states["virtual_label" if virtual else "other_label"]+=1
    return {"privateReview":True,"sourceCheckedAt":doc.get("checkedAt"),"dayICT":day,
            "reviewRows":len(details),"categories":dict(groups),"catalogLabels":dict(states),
            "details":details,"approvalsCreated":0,"note":"Review candidates are not confirmed matches. Virtual labels are descriptive, not verified identities."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("--day")
    p.add_argument("--summary-only",action="store_true")
    a=p.parse_args()
    d=review(json.loads(a.input.read_text(encoding="utf-8")),a.day)
    if a.summary_only:
        d.pop("details")
    print(json.dumps(d,ensure_ascii=False,indent=2))
