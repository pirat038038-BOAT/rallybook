"""Strict metadata recovery from already downloaded football fixture evidence."""
import collections,copy,datetime as dt,re,unicodedata
from zoneinfo import ZoneInfo
TZ=ZoneInfo('Asia/Bangkok')
PROVIDERS={'ESPN','Scores24','AiScore','Betapilive'}
FIELDS=('time','country','gender','discipline','round')
def pending_espn_fixture(row):
    if row.get('provider')!='ESPN':return False
    names=[str(row.get(side) or '').strip() for side in ('a','b')]
    pending_name=any(re.fullmatch(r'(?:tbd|tba|unknown|to be determined|to be announced)(?:\s+(?:home|away))?',name,re.I) for name in names)
    return bool(pending_name or row.get('kickoffConfirmed') is False or ('time' in row and not row['time']))

def identity(v):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(v or '')).casefold() if c.isalnum() and not unicodedata.combining(c))
def instant(v):
    try:
        t=dt.datetime.fromisoformat(v)
        return t if t.tzinfo is not None else None
    except (TypeError,ValueError):return None
def key(r):
    if r.get('kickoffConfirmed') is False:return None
    start=instant(r.get('start'))
    names=sorted(identity(r.get(k)) for k in ('a','b'))
    league=identity(r.get('competition'))
    if not start or not all(names) or names[0]==names[1] or not league or r.get('date')!=start.astimezone(TZ).date().isoformat():return None
    return (start,league,*names)
def eligible(r):
    return isinstance(r.get('id'),str) and '-football-' in r['id'] and r.get('provider') in PROVIDERS and not r.get('sourceConflicts') and key(r) is not None
def field_value(r,k):
    v=r.get(k)
    if not isinstance(v,str) or not v.strip():return None
    if k=='time' and v!=instant(r['start']).astimezone(TZ).strftime('%H:%M'):return None
    if k=='gender' and v not in ('men','women','mixed'):return None
    if k=='discipline' and v!='teams':return None
    if k=='country' and r.get('countryBasis') not in ('league','venue'):return None
    return v
def proof(r,k):
    # Recovered data is not a second independent observation.
    if k in (r.get('fieldEvidence') or {}):return None
    if not isinstance(r.get('source'),str) or not r['source'].startswith('https://') or not instant(r.get('checkedAt')):return None
    return {'provider':r['provider'],'source':r['source'],'checkedAt':r['checkedAt'],'sourceMatchId':r['id']}
def valid_evidence(e):
    return isinstance(e,dict) and e.get('provider') in PROVIDERS and isinstance(e.get('source'),str) and e['source'].startswith('https://') and isinstance(e.get('sourceMatchId'),str) and bool(e['sourceMatchId']) and instant(e.get('checkedAt')) is not None

def compatible(a,b):
    return not any(a.get(k) and b.get(k) and a[k]!=b[k] for k in ('gender','discipline'))
def fill_prior(row,prior):
    if not eligible(row) or not eligible(prior) or key(row)!=key(prior) or row['id']!=prior['id'] or row['provider']!=prior['provider'] or not compatible(row,prior):return
    for k in FIELDS:
        v=field_value(prior,k)
        if row.get(k) or not v:continue
        evidence=(prior.get('fieldEvidence') or {}).get(k) or proof(prior,k)
        if not valid_evidence(evidence):continue
        row[k]=v;row.setdefault('fieldEvidence',{})[k]=copy.deepcopy(evidence)
        if k=='country':row['countryBasis']=prior['countryBasis']
    for k,evidence in (prior.get('fieldEvidence') or {}).items():
        if k in FIELDS and row.get(k) and row.get(k)==prior.get(k) and valid_evidence(evidence):row.setdefault('fieldEvidence',{}).setdefault(k,copy.deepcopy(evidence))
def recover(rows):
    # The immutable originals prevent a recovered field from being treated as
    # independent confirmation by another provider during the same pass.
    groups=collections.defaultdict(list)
    for i,r in enumerate(rows):
        if eligible(r):groups[key(r)].append((i,copy.deepcopy(r)))
    stats=collections.Counter()
    for group in groups.values():
        providers=collections.Counter(r['provider'] for _,r in group)
        if len(providers)<2 or max(providers.values())>1:continue
        originals=[r for _,r in group]
        if any(not compatible(a,b) for a in originals for b in originals):continue
        for i,target in group:
            for k in FIELDS:
                if target.get(k):continue
                sources=[(r,field_value(r,k),proof(r,k)) for r in originals if r['provider']!=target['provider']]
                sources=[(r,v,p) for r,v,p in sources if v and p]
                if not sources:continue
                distinct={(identity(v),r.get('countryBasis') if k=='country' else None) for r,v,_ in sources}
                if len(distinct)!=1:continue
                r,v,p=max(sources,key=lambda item:instant(item[0]['checkedAt']))
                rows[i][k]=v;rows[i].setdefault('fieldEvidence',{})[k]=p
                if k=='country':rows[i]['countryBasis']=r['countryBasis']
                stats[k]+=1
    return dict(stats)

def clean_evidence(row):
    old=row.get('fieldEvidence')
    if not isinstance(old,dict):return
    for k in FIELDS:
        if k in old and (not field_value(row,k) or not valid_evidence(old[k])):old.pop(k,None)
