"""Verified basketball field recovery using existing fixture feeds, without new requests."""
import datetime as dt
import re
import unicodedata
import copy

def identity(v):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(v or '')).casefold() if c.isalnum() and not unicodedata.combining(c))

def instant(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.tzinfo is not None else None
    except (AttributeError,TypeError,ValueError):return None

def points(v):
    if type(v) is int and 0<=v<10000:return v
    if isinstance(v,str) and re.fullmatch(r'[0-9]{1,4}',v):return int(v)
    return None

def final(row):
    s=row.get('score')
    if row.get('status')!='completed' or row.get('sourceConflicts') or not isinstance(s,list) or len(s)!=2:return None
    p=[points(x) for x in s];w=row.get('winner')
    if any(x is None for x in p) or type(w) is not int or w not in (1,2) or p[w-1]<=p[2-w]:return None
    return p

def periods(row,score):
    p=row.get('periodScores')
    if not score or not isinstance(p,list) or len(p)!=2 or not all(isinstance(v,list) and v for v in p) or len(p[0])!=len(p[1]):return None
    n=[[points(x) for x in side] for side in p]
    if any(x is None for side in n for x in side) or [sum(side) for side in n]!=score:return None
    return n

def exact(a,b):
    t=instant(a.get('start'));u=instant(b.get('start'))
    names=[identity(a.get(k)) for k in ('a','b')]
    if not t or not u or t!=u or a.get('date')!=b.get('date') or not all(names) or names[0]==names[1]:return False
    if names!=[identity(b.get(k)) for k in ('a','b')]:return False
    if not identity(a.get('competition')) or identity(a.get('competition'))!=identity(b.get('competition')):return False
    if any(a.get(k) and b.get(k) and a[k]!=b[k] for k in ('gender','discipline')):return False
    return True

def fill(target,source):
    if not exact(target,source) or target.get('sourceConflicts') or source.get('sourceConflicts'):return []
    if source.get('provider') not in ('ESPN','Scores24','AiScore','Betapilive') or not isinstance(source.get('source'),str) or not source['source'].startswith('https://') or not instant(source.get('checkedAt')) or not source.get('id'):return []
    changed=[]
    proof={k:source[k] for k in ('provider','source','checkedAt')};proof['sourceMatchId']=source['id']
    def put(k,v):
        target[k]=copy.deepcopy(v);target.setdefault('fieldEvidence',{})[k]=dict(proof);changed.append(k)
    for k in ('time','country','gender','discipline','round'):
        if not target.get(k) and isinstance(source.get(k),str) and source[k].strip():
            put(k,source[k])
            if k=='country':target['countryBasis']=source.get('countryBasis') or 'source_reported'
    old=final(target);new=final(source)
    if old is not None and old==new and not target.get('periodScoreConflict') and not source.get('periodScoreConflict'):
        good=periods(source,new);before=target.get('periodScores') or [[],[]]
        if good and not periods(target,old) and isinstance(before,list) and len(before)==2 and all(isinstance(x,list) and len(x)<=len(y) and all(points(v)==z for v,z in zip(x,y)) for x,y in zip(before,good)):
            put('periodScores',[[str(x) for x in side] for side in good])
    return changed
