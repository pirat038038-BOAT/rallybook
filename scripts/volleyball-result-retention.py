"""Retain verified final set scores and their provenance across fixture refreshes."""
import re
from datetime import datetime
from copy import deepcopy

def count(v):
    if type(v) is int and v>=0:return v
    if isinstance(v,str) and re.fullmatch(r"[0-9]{1,3}",v):return int(v)
    return None

def pair(row):
    s=row.get("score")
    if not isinstance(s,list) or len(s)!=2:return None
    a,b=map(count,s)
    if a is None or b is None or max(a,b)!=3 or min(a,b)>=3:return None
    if type(row.get("winner")) is not int or row["winner"]!=(1 if a>b else 2):return None
    return a,b

def full_sets(row):
    score=pair(row)
    parts=row.get("periodScores")
    if not score or not isinstance(parts,list) or len(parts)!=2:return False
    if not all(isinstance(p,list) and len(p)==sum(score) for p in parts):return False
    wins=[0,0]
    for i,(x,y) in enumerate(zip(*parts),1):
        x,y=count(x),count(y)
        if x is None or y is None or max(wins)>=3:return False
        target=15 if i==5 else 25
        if max(x,y)<target or abs(x-y)<2 or (max(x,y)>target and abs(x-y)!=2):return False
        wins[int(y>x)]+=1
    return tuple(wins)==score

def instant(v):
    try:
        t=datetime.fromisoformat(v.replace("Z","+00:00"))
        return t if t.tzinfo else None
    except (ValueError,TypeError,AttributeError):return None

def valid_proof(proof,start):
    if not isinstance(proof,dict) or proof.get("provider")!="VolleyballAPI":return False
    source=proof.get("source")
    if not isinstance(source,str) or not re.fullmatch(r"https://api\.volleyballapi\.com/v1/matches/mt_[A-Za-z0-9]+",source):return False
    checked=instant(proof.get("checkedAt"));kickoff=instant(start)
    return checked is not None and kickoff is not None and checked>=kickoff

def retain(row,prior):
    # Same canonical fixture, same ordered teams and kickoff, same final result.
    if any(not row.get(k) or row.get(k)!=prior.get(k) for k in ("id","start","aId","bId","a","b")):return False
    if row.get("status")!="completed" or prior.get("status")!="completed":return False
    if row.get("sourceConflicts") or prior.get("sourceConflicts"):return False
    if not pair(row) or pair(row)!=pair(prior) or not full_sets(prior):return False
    proof=prior.get("volleyballResultRecovery")
    if not valid_proof(proof,row.get("start")):return False
    parts=row.get("periodScores") or [[],[]]
    old=prior["periodScores"]
    if not isinstance(parts,list) or len(parts)!=2:return False
    for i,side in enumerate(parts):
        if not isinstance(side,list) or len(side)>len(old[i]):return False
        for j,v in enumerate(side):
            if v not in (None,"") and count(v)!=count(old[i][j]):return False
    if full_sets(row):return False
    row["periodScores"]=deepcopy(old)
    row["volleyballResultRecovery"]=deepcopy(proof)
    # Evidence timestamp belongs to the original observation, not this refresh.
    return True


def retain_metadata(row,prior):
    """Restore missing verified metadata, never overwrite current evidence."""
    if any(not row.get(k) or row.get(k)!=prior.get(k) for k in ("id","start","aId","bId","a","b","competition")):return 0
    if row.get("sourceConflicts") or prior.get("sourceConflicts"):return 0
    if row.get("status")=="cancelled" or prior.get("status")=="cancelled":return 0
    def missing(value):
        return value is None or isinstance(value,str) and value.strip().casefold() in ("","-","—","unknown","n/a","tbd","none","null","undefined","ไม่ระบุ","ยังไม่ยืนยัน","ไม่มีข้อมูล")
    for field in ("gender","discipline","round","pool"):
        if not missing(row.get(field)) and not missing(prior.get(field)) and row[field]!=prior[field]:return 0
    if prior.get("gender") not in ("men","women","mixed") or prior.get("discipline") not in ("teams","indoor"):return 0
    evidence=prior.get("fieldEvidence")
    if not isinstance(evidence,dict):return 0
    current=row.get("fieldEvidence")
    if current is not None and not isinstance(current,dict):return 0
    checked=instant(row.get("checkedAt"))
    if checked is None:return 0
    changed=0
    for field in ("gender","discipline","round","pool"):
        value=prior.get(field);proof=evidence.get(field)
        if not missing(row.get(field)) or missing(value) or not isinstance(value,str) or len(value)>200 or re.search(r"[\x00-\x1f<>]",value):continue
        if current and field in current:continue
        if not isinstance(proof,dict) or proof.get("provider")!="VolleyballAPI":continue
        source=proof.get("source");observed=instant(proof.get("checkedAt"))
        if not isinstance(source,str) or not re.fullmatch(r"https://api\.volleyballapi\.com/v1/matches/mt_[A-Za-z0-9]+",source) or observed is None or observed>checked:continue
        row[field]=value
        if row.get("fieldEvidence") is None:row["fieldEvidence"]={}
        row["fieldEvidence"][field]=deepcopy(proof)
        changed+=1
    return changed
