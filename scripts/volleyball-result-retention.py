"""Retain verified final set scores and their provenance across fixture refreshes."""
import re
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
    if row.get("winner")!=(1 if a>b else 2):return None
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

def retain(row,prior):
    # Same canonical fixture, same ordered teams and kickoff, same final result.
    if any(not row.get(k) or row.get(k)!=prior.get(k) for k in ("id","start","aId","bId","a","b")):return False
    if row.get("status")!="completed" or prior.get("status")!="completed":return False
    if row.get("sourceConflicts") or prior.get("sourceConflicts"):return False
    if not pair(row) or pair(row)!=pair(prior) or not full_sets(prior):return False
    proof=prior.get("volleyballResultRecovery")
    if not isinstance(proof,dict) or proof.get("provider")!="VolleyballAPI" or not proof.get("checkedAt") or not isinstance(proof.get("source"),str) or not proof["source"].startswith("https://api.volleyballapi.com/v1/matches/"):return False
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
