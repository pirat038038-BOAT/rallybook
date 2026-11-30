"""Audit missing basketball daily cells and prioritize existing table sources.
No provider calls; no guessed values. Used inside the existing refresh pipeline.
"""
from collections import Counter,defaultdict
import datetime as dt
import math

def text(v):
    return isinstance(v,str) and bool(v.strip())

def integer(v):
    return type(v) is int and v>=0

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
