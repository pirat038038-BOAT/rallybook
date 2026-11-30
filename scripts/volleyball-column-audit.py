"""Per-column availability audit for the existing volleyball daily table.
Missing and not applicable are intentionally separate. No prediction or fake ranks.
"""
from collections import Counter
import re

def numeric(v):
    return type(v) in (int,float) and 0<=v<float("inf")

def score_value(v):
    return (type(v) is int and v>=0) or (isinstance(v,str) and re.fullmatch(r"[0-9]{1,3}",v) is not None)

def audit(doc,form_doc):
    counts=Counter()
    gaps=[]
    for row in doc["matches"]:
        missing=[]
        f=(form_doc.get("matches") or {}).get(row["id"]) or {}
        if f.get("start")!=row.get("start") or f.get("ids")!=[row.get("aId"),row.get("bId")]: f={}
        def mark(k,available,applicable=True):
            state="available" if available else "missing" if applicable else "notApplicable"
            counts[(k,state)]+=1
            if state=="missing": missing.append(k)
        for k in ("date","time","competition","country","gender","discipline","a","b"):
            mark(k,bool(row.get(k)))
        mark("status",row.get("status") not in (None,"","unconfirmed"))
        score=row.get("score") or []
        mark("score",len(score)==2 and all(score_value(v) for v in score),row.get("status") in ("live","completed"))
        parts=row.get("periodScores") or []
        mark("periodScores",len(parts)==2 and all(isinstance(p,list) and p for p in parts) and len(parts[0])==len(parts[1]) and all(score_value(v) for p in parts for v in p),row.get("status") in ("live","completed"))
        for i,side in enumerate(("A","B")):
            s=((row.get("standings") or [])+[None,None])[i] or {}
            p=((f.get("previous") or [])+[None,None])[i] or {}
            rec=((f.get("records") or [])+[None,None])[i] or []
            overall=(s.get("views") or {}).get("overall") or {}
            mark("rank"+side,numeric(s.get("rank")) and s["rank"]>0)
            mark("previousRank"+side,numeric(p.get("rank")) and p["rank"]>0)
            mark("points"+side,numeric(s.get("points")))
            for k,j in (("wins",0),("losses",2)):
                v=overall.get(k)
                if v is None:v=s.get(k)
                known=numeric(v) or (len(rec)==3 and all(numeric(x) for x in rec) and sum(rec)>0 and all(overall.get(t) is None and s.get(t) is None for t in ("wins","draws","losses")))
                mark(k+side,known)
            mark("draws"+side,False,False)
            prices=row.get("prices") or []
            mark("price"+side,bool(row.get("priceInfo")) and len(prices)>i and numeric(prices[i]) and prices[i]>1)
        mark("source",bool(row.get("provider") and row.get("source") and row.get("checkedAt")))
        mark("prediction",False,False) # Not an upstream fact; requires a validated model.
        if missing:gaps.append({"matchId":row["id"],"competition":row.get("competition"),"missing":missing})
    keys=sorted({k for k,_ in counts})
    return {"columns":{k:{s:counts[k,s] for s in ("available","missing","notApplicable")} for k in keys},
            "gaps":gaps,"matches":len(doc["matches"])}
