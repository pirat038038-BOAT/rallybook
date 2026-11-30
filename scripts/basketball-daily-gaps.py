"""Audit missing basketball daily cells and prioritize existing table sources.
No provider calls; no guessed values. Used inside the existing refresh pipeline.
"""
from collections import Counter,defaultdict
import datetime as dt
import math

def text(v):
    return isinstance(v,str) and bool(v.strip())

def integer(v):
    return type(v) in (int,float) and math.isfinite(v) and v>=0 and int(v)==v

def decimal(v):
    return type(v) in (int,float) and math.isfinite(v) and v>1

def item(seq,i):
    return seq[i] if isinstance(seq,(list,tuple)) and len(seq)>i else None

def gaps(row,form=None):
    missing={}
    def add(field,reason,source):
        missing[field]={"reason":reason,"source":source}
    for k in ('date','time','competition','country','gender','a','b'):
        if not text(row.get(k)):
            add(k,'not_reported','ESPN / Scores24 / AiScore / Betapilive')
    if row.get('status') in (None,'','unconfirmed'):
        add('status','unconfirmed','fixture feeds')
    if row.get('status')=='completed':
        score=row.get('score')
        if not isinstance(score,list) or len(score)!=2 or not all(integer(v) or (text(v) and v.isascii() and v.isdigit()) for v in score) or row.get('sourceConflicts'):
            add('score','unconfirmed_final','fixture feeds')
        periods=row.get('periodScores')
        if not isinstance(periods,list) or len(periods)!=2 or not all(isinstance(v,list) and v for v in periods) or len(periods[0])!=len(periods[1]):
            add('periodScores','not_reported','ESPN / Scores24')
    for i,side in enumerate(('A','B')):
        standing=item(row.get('standings'),i) or {}
        check=item(row.get('rankChecks'),i) or {}
        reason=check.get('status') or 'not_reported'
        if not integer(standing.get('rank')) or standing['rank']==0:
            add('rank'+side,reason,'verified league table: ESPN / Scores24 / AiScore')
        if not integer(standing.get('points')):
            add('leaguePoints'+side,'not_reported_or_not_used','verified league table')
        prev=item((form or {}).get('previous'),i) or {}
        if not integer(prev.get('rank')) or not prev['rank']:
            add('previousRank'+side,'no_verified_previous_season','previous league tables')
        overall=(standing.get('views') or {}).get('overall') or {}
        counts=[overall.get(k) if overall.get(k) is not None else standing.get(k) for k in ('wins','draws','losses')]
        history=item((form or {}).get('records'),i)
        for j,k in enumerate(('wins','draws','losses')):
            if integer(counts[j]):continue
            if k=='draws' and integer(counts[0]) and integer(counts[2]):continue # W/L-only table: not a missing factual draw value
            if all(v is None for v in counts) and isinstance(history,list) and len(history)==3 and all(integer(v) for v in history) and sum(history)>0:continue
            add(k+side,'not_reported_or_not_used' if k=='draws' else 'no_verified_record','league table / prior completed archive')
        info=row.get('priceInfo') or {}
        price=item(row.get('prices'),i)
        if not decimal(price) or not info:
            add('price'+side,(row.get('priceCheck') or {}).get('status') or 'not_reported','Scores24 / MoviOdds / ESPN')
    # AI is not sourced fact; avoid queuing fabricated predictions.
    return missing

def report(rows,forms,day,generated_at):
    fields=defaultdict(lambda:{"missing":0,"reasons":Counter(),"sourceCandidates":set()})
    fixtures=[]
    for row in rows:
        f=forms.get(row.get('id'))
        if not isinstance(f,dict) or f.get('start')!=row.get('start') or f.get('ids')!=[row.get('aId'),row.get('bId')]:f=None
        m=gaps(row,f)
        for field,x in m.items():
            fields[field]['missing']+=1;fields[field]['reasons'][x['reason']]+=1;fields[field]['sourceCandidates'].add(x['source'])
        if m:fixtures.append({"id":row.get('id'),"competition":row.get('competition'),"missing":sorted(m)})
    return {"schemaVersion":1,"sport":"basketball","date":day,"generatedAt":generated_at,"matches":len(rows),
            "fields":{k:{"missing":v['missing'],"reasons":dict(v['reasons']),"sourceCandidates":sorted(v['sourceCandidates'])} for k,v in fields.items()},
            "fixtures":fixtures,"note":"Candidate sources are existing configured feeds, not guarantees. Future scores and AI predictions are not missing factual data."}

def table_priority(docs,jobs,state,today):
    # Allocate at most half the order to today's basketball table gaps;
    # preserve regular provider rotation for all other sports.
    scores=Counter()
    for (sport,day),(_,doc) in docs.items():
        if sport!='basketball' or day!=today.isoformat():continue
        for r in doc.get('matches',[]):
            for ctx in r.get('sourceContexts',[]):
                k=ctx.get('tableKey')
                if k not in jobs or ctx.get('tableEligible') is False:continue
                if len(ctx.get('teamIds') or [])!=2:continue
                for i in (0,1):
                    standing=item(r.get('standings'),i) or {}
                    if not integer(standing.get('rank')) or not standing['rank'] or not integer(standing.get('wins')) or not integer(standing.get('losses')):
                        scores[k]+=1
    checks=state.get('tableChecks',{})
    def stamp(k):
        v=checks.get(k,{}).get('checkedAt')
        try:
            t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
            return t.timestamp() if t.tzinfo else 0
        except (AttributeError,ValueError,TypeError,OverflowError):return 0
    urgent=sorted((k for k in jobs if scores[k]),key=lambda k:(stamp(k),-scores[k],k))
    rest=sorted((k for k in jobs if not scores[k]),key=lambda k:(jobs[k].get('provider')!='ESPN',stamp(k),k))
    out=[]
    for i in range(max(len(urgent),len(rest))):
        if i<len(urgent):out.append(urgent[i])
        if i<len(rest):out.append(rest[i])
    return [(k,jobs[k]) for k in out]

def point(v):
    if integer(v):return int(v)
    if text(v) and v.isascii() and v.isdigit():return int(v)
    return None

def pair(v):
    if not isinstance(v,list) or len(v)!=2:return None
    p=[point(x) for x in v]
    return p if all(x is not None for x in p) else None

def period_pair(v,final):
    if not isinstance(v,list) or len(v)!=2 or not all(isinstance(x,list) and x for x in v) or len(v[0])!=len(v[1]):return None
    p=[[point(x) for x in side] for side in v]
    if any(x is None for side in p for x in side) or [sum(side) for side in p]!=final:return None
    return p

def recover_fixture(row,source,identity):
    """Fill missing factual cells using an already fetched, exactly linked Scores24 event.
    Never create fixtures, change an established final, or transfer price/standing evidence.
    """
    if row.get('sourceConflicts') or source.get('sourceConflicts'):return []
    if source.get('provider')!='Scores24' or not text(source.get('checkedAt')) or not text(source.get('source')):return []
    try:
        observed=dt.datetime.fromisoformat(source['checkedAt'].replace('Z','+00:00'))
        if observed.tzinfo is None or observed>dt.datetime.now(dt.timezone.utc):return []
        previous=dt.datetime.fromisoformat(row['checkedAt'].replace('Z','+00:00')) if text(row.get('checkedAt')) else None
        newer=previous is None or (previous.tzinfo is not None and observed>=previous)
    except (ValueError,TypeError,AttributeError):return []
    if not identity(row.get('competition')) or identity(row.get('competition'))!=identity(source.get('competition')):return []
    try:
        a=dt.datetime.fromisoformat(row['start'].replace('Z','+00:00'))
        b=dt.datetime.fromisoformat(source['start'].replace('Z','+00:00'))
        if a.tzinfo is None or b.tzinfo is None or a!=b:return []
    except (KeyError,AttributeError,ValueError,TypeError):return []
    names=[identity(row.get(k)) for k in ('a','b')]
    snames=[identity(source.get(k)) for k in ('a','b')]
    if not all(names) or names[0]==names[1] or sorted(names)!=sorted(snames):return []
    if row.get('gender') and source.get('gender') and row['gender']!=source['gender']:return []
    # Require an existing exact provider event binding; no name-only fallback.
    src_ctx=[c for c in source.get('sourceContexts',[]) if c.get('provider')=='Scores24' and c.get('providerMatchId')]
    if len(src_ctx)!=1:return []
    ctx=src_ctx[0];ids=ctx.get('teamIds') or []
    if len(ids)!=2 or ids[0]==ids[1] or not all(text(x) for x in ids):return []
    rev=names!=snames
    ordered=ids[::-1] if rev else ids
    direct=row.get('id')==source.get('id') and row.get('provider')=='Scores24' and [str(row.get('aId')),str(row.get('bId'))]==ordered
    linked=[c for c in row.get('sourceContexts',[]) if c.get('provider')=='Scores24' and str(c.get('providerMatchId'))==str(ctx['providerMatchId'])]
    if not direct and not (linked and all(c.get('teamIds')==ordered for c in linked)):return []
    if linked and any(c.get('teamIds')!=ordered for c in linked):return []
    updates={}
    for k in ('time','country','gender','discipline'):
        if not text(row.get(k)) and text(source.get(k)):updates[k]=source[k]
    if 'country' in updates:updates['countryBasis']=source.get('countryBasis') or 'source_reported'
    status=source.get('status')
    original=row.get('status')
    if status=='completed' and (original=='completed' or newer):
        final=pair(source.get('score'))
        winner=source.get('winner')
        if final and final[0]!=final[1] and type(winner) is int and winner in (1,2) and final[winner-1]>final[2-winner]:
            if rev:final=final[::-1];winner=3-winner
            old=pair(row.get('score'))
            # An already final result must agree; a live snapshot can be superseded.
            if original in ('scheduled','live','unconfirmed',None,'','completed') and (original!='completed' or old is None or old==final) and (original!='completed' or row.get('winner') in (None,winner)):
                if original!='completed' or old is None or row.get('winner') is None:
                    updates.update(status='completed',score=[str(v) for v in final],winner=winner,statusDetail=source.get('statusDetail') or 'completed')
                periods=source.get('periodScores')
                if rev and isinstance(periods,list):periods=periods[::-1]
                valid=period_pair(periods,final)
                if valid and not period_pair(row.get('periodScores'),final):
                    # Only replace empty/incomplete periods, not a conflicting complete split.
                    old_periods=row.get('periodScores')
                    if not old_periods or (isinstance(old_periods,list) and len(old_periods)==2 and all(not x for x in old_periods)):
                        updates['periodScores']=[[str(v) for v in side] for side in valid]
    elif newer and original in (None,'','unconfirmed') and status in ('scheduled','postponed','cancelled'):
        updates['status']=status
        updates['statusDetail']=source.get('statusDetail') or status
    if updates:
        evidence=row.setdefault('fieldRecovery',{})
        for k in updates:
            evidence[k]={'provider':'Scores24','source':source['source'],'checkedAt':source['checkedAt'],'providerMatchId':ctx['providerMatchId']}
        row.update(updates)
    return sorted(updates)
