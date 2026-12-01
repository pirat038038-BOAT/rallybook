"""Private diagnostic of fixture overlap; never binds or changes canonical rows."""
import collections
import datetime as dt
import gzip
import json
import pathlib
import runpy
import unicodedata
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/sportapi-ai-private-fixtures.py'))
UTC=dt.timezone.utc
TZ=ZoneInfo('Asia/Bangkok')
OUT=ROOT/'data/sportapi-ai-overlap-report.json'

def keytext(v):
    if not isinstance(v,str):return ''
    return ' '.join(unicodedata.normalize('NFC',v).casefold().split())

def instant(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t.astimezone(UTC) if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError,OverflowError):
        return None

def identity(r):
    t=instant(r.get('start'))
    a,b,league=(keytext(r.get(k)) for k in ('a','b','competition'))
    if not t or not a or not b or a==b or not league:return None
    return (t,league,a,b)

def compare(source,primary):
    """Exact oriented identity candidates, not proof of cross-provider mapping."""
    sidx=collections.defaultdict(list);pidx=collections.defaultdict(list)
    for row in source:
        k=identity(row)
        if k:sidx[k].append(row)
    for row in primary:
        k=identity(row)
        if k:pidx[k].append(row)
    source_ids=collections.Counter(r.get('id') for r in source)
    primary_ids=collections.Counter(r.get('id') for r in primary)
    counts=collections.Counter()
    groups=collections.defaultdict(collections.Counter)
    matched=set()
    for r in source:
        group=groups[r.get('competition') or 'unknown']
        group['sourceRows']+=1
        k=identity(r);rid=r.get('id')
        if not isinstance(rid,str) or not rid or source_ids[rid]!=1 or not k or len(sidx[k])!=1:
            status='ambiguousOrInvalid'
        elif len(pidx[k])!=1:
            status='ambiguousOrInvalid' if pidx[k] else 'noExactCandidate'
        else:
            candidate=pidx[k][0];pid=candidate.get('id')
            if not isinstance(pid,str) or not pid or primary_ids[pid]!=1 or candidate.get('sourceConflicts'):
                status='ambiguousOrInvalid'
            else:
                status='exactCandidate';matched.add(pid)
        counts[status]+=1;group[status]+=1
    return {'sourceRows':len(source),'primaryRows':len(primary),'exactCandidates':counts['exactCandidate'],
            'noExactCandidate':counts['noExactCandidate'],'ambiguousOrInvalid':counts['ambiguousOrInvalid'],
            'primaryWithoutExactCandidate':len(primary)-len(matched),
            'bySourceLeague':[{'competition':k,**dict(v)} for k,v in sorted(groups.items(),key=lambda x:(-x[1]['noExactCandidate'],x[0]))]}

def audit(cache,primary,day,now):
    dates=M['PROBE']['source_dates_for_bangkok'](day)
    fresh=[];rows=[];states={}
    for date in dates:
        d=cache.get('days',{}).get(date,{})
        t=instant(d.get('checkedAt'))
        if t is None or not isinstance(d.get('matches'),list):
            states[date]='missing';continue
        age=(now-t).total_seconds()
        if age<0 or age>7200:
            states[date]='stale_or_invalid_time';continue
        states[date]='fresh';fresh.append(date)
        rows.extend(r for r in d['matches'] if isinstance(r,dict) and r.get('date')==day and r.get('sourceDate')==date and r.get('provider')=='SportAPI.ai')
    report={'provider':'SportAPI.ai','date':day,'checkedAt':now.isoformat(),'sourceDates':states,
            'scope':'private diagnostic; exact candidates only, not new fixtures or canonical mappings'}
    if primary is None:
        return {**report,'status':'primary_missing','sourceRows':len(rows)}
    if not fresh:
        return {**report,'status':'source_missing_or_stale','primaryRows':len(primary)}
    return {**report,'status':'complete_source_window' if len(fresh)==len(dates) else 'partial_source_window',**compare(rows,primary)}

def main():
    now=dt.datetime.now(UTC);day=now.astimezone(TZ).date().isoformat()
    cache=M['read'](M['CACHE'],{})
    path=ROOT/'dist/sports-daily/football'/(day+'.json.gz')
    primary=None
    if path.exists():
        doc=json.loads(gzip.decompress(path.read_bytes()))
        if doc.get('date')==day and doc.get('sport')=='football' and isinstance(doc.get('matches'),list):
            primary=doc['matches']
    report=audit(cache,primary,day,now)
    M['save'](OUT,report)
    print('SportAPI.ai overlap diagnostic',json.dumps({k:v for k,v in report.items() if k!='bySourceLeague'},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
