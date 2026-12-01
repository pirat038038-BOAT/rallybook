"""Use authorized API-Basketball games response to fill verified existing fixtures.
No network requests, no new fixture IDs, no price updates or fabricated scores.
"""
import datetime as dt
import pathlib
import runpy
from collections import Counter
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
F=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
I=runpy.run_path(str(ROOT/'scripts/api-sports-extra-import.py'))
M=I['M']
SOURCE='https://api-sports.io/sports/basketball'
def score_parts(raw):
    scores=raw.get('scores')
    if not isinstance(scores,dict):return None,None
    sides=[scores.get(k) for k in ('home','away')]
    if not all(isinstance(s,dict) for s in sides):return None,None
    total=[F['points'](s.get('total')) for s in sides]
    if any(v is None for v in total):return None,None
    # Never infer a quarter or half from an incomplete source breakdown.
    periods=[[F['points'](s.get('quarter_'+str(i))) for i in range(1,5)] for s in sides]
    if any(v is None for side in periods for v in side):return total,None
    ot=[F['points'](s.get('over_time')) for s in sides]
    if any(s.get('over_time') is not None for s in sides):
        if any(v is None for v in ot):return total,None
        if any(ot):
            for side,v in zip(periods,ot):side.append(v)
    if [sum(s) for s in periods]!=total:return total,None
    return total,periods
def apply(doc,games,stamp):
    counts=Counter()
    if doc.get('sport')!='basketball' or not isinstance(doc.get('matches'),list):return {}
    day=doc.get('date')
    raw_by_id={}
    sources=[]
    for raw in games:
        if not isinstance(raw,dict):continue
        f=I['fixture'](raw)
        if not f:continue
        start=F['instant'](f['kickoff_utc'])
        if start.astimezone(TZ).date().isoformat()!=day:continue
        # If the source gives both ISO date and epoch, they must agree.
        epoch=raw.get('timestamp')
        if epoch is not None and (type(epoch) is not int or abs(start.timestamp()-epoch)>1):
            counts['timestampConflict']+=1;continue
        sources.append({**f,'sport':M['SPORTS']['basketball']})
        raw_by_id[f['id']]=raw
    _,links,reasons=M['resolve_board'](sources,doc['matches'],'basketball',{})
    counts['sourceFixtures']=len(sources);counts['matched']=len(links)
    counts['identityRejected']=len(reasons)
    canonical_counts=Counter(r.get('id') for r in doc['matches'])
    canonical={r['id']:r for r in doc['matches'] if r.get('id') and canonical_counts[r['id']]==1}
    for sid,bound in links.items():
        row=canonical.get(bound['id']);raw=raw_by_id[sid]
        if not row or row.get('sourceConflicts') or row.get('date')!=day or row.get('status') in ('postponed','cancelled','abandoned'):continue
        reversed_=bound.get('_movioddsReversed') is True
        proof={'provider':'API-Basketball','source':SOURCE,'checkedAt':stamp.isoformat(),'sourceMatchId':sid,'basis':'authorized_exact_fixture'}
        def put(k,v):
            row[k]=v;row.setdefault('fieldEvidence',{})[k]=dict(proof);counts[k]+=1
        country=(raw.get('country') or {}).get('name') if isinstance(raw.get('country'),dict) else None
        if not row.get('country') and isinstance(country,str) and country.strip():
            put('country',country);row['countryBasis']='league'
        if not row.get('round') and isinstance(raw.get('stage'),str) and raw['stage'].strip():put('round',raw['stage'])
        # Only supplement completed results already independently confirmed.
        # Keep live, scheduled, final status, scores and winner unchanged.
        status=raw.get('status') or {}
        if not isinstance(status,dict) or status.get('short') not in ('FT','AOT') or row.get('status')!='completed':continue
        total,periods=score_parts(raw)
        if total is None or periods is None:continue
        if reversed_:total.reverse();periods.reverse()
        old=F['final'](row)
        if old!=total or row.get('periodScoreConflict') or F['periods'](row,old):continue
        before=row.get('periodScores') or [[],[]]
        if not isinstance(before,list) or len(before)!=2 or not all(isinstance(a,list) and len(a)<=len(b) and all(F['points'](x)==y for x,y in zip(a,b)) for a,b in zip(before,periods)):continue
        put('periodScores',[[str(v) for v in side] for side in periods])
    return dict(counts)
