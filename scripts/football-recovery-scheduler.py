"""Bounded, fair historical recovery scheduling; state is advisory, never source evidence."""
import datetime as dt,re
MAX_WINDOWS=8
MAX_RECORDS=4096
TTL=dt.timedelta(days=30)
KEY=re.compile(r'ESPN\|soccer/(?!all\|)[a-z0-9._-]+\|\d{4}')
def stamp(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (ValueError,TypeError,AttributeError):return None
def token(g):return '|'.join((g['key'],g['start'],g['end']))
def clean(state,now):
    if not isinstance(state,dict) or state.get('schema')!=1:return {'schema':1,'records':{},'blockedUntil':None}
    records={}
    raw=state.get('records')
    for k,r in (raw.items() if isinstance(raw,dict) else []):
        if not isinstance(k,str) or not isinstance(r,dict):continue
        try:
            key,a,b=k.rsplit('|',2);start,end=map(dt.date.fromisoformat,(a,b))
            if not KEY.fullmatch(key) or not 0<=(end-start).days<14:continue
        except ValueError:continue
        seen=stamp(r.get('attemptedAt'));retry=stamp(r.get('retryAt'))
        if not seen or not retry or not now-TTL<=seen<=now or not seen<=retry<=seen+dt.timedelta(days=7):continue
        if r.get('status') not in ('candidate_review','empty_or_duplicate','source_unverified','request_failed','rate_limited'):continue
        n=r.get('attempts')
        if type(n) is not int or not 1<=n<=20:continue
        records[k]=dict(attemptedAt=seen.isoformat(),retryAt=retry.isoformat(),status=r['status'],attempts=n)
    records=dict(sorted(records.items(),key=lambda x:x[1]['attemptedAt'],reverse=True)[:MAX_RECORDS])
    block=stamp(state.get('blockedUntil'))
    return dict(schema=1,records=records,blockedUntil=block.isoformat() if block and now<block<=now+dt.timedelta(days=1) else None)
def schedule(queue,state,now,budget=12):
    if type(budget) is not int or not 1<=budget<=12:raise ValueError('invalid request budget')
    state=clean(state,now);records=state['records'];eligible=[];deferred=0;exhausted=0
    if state['blockedUntil']:return [],dict(eligible=0,deferred=len(queue),exhausted=0,globalCooldown=True)
    for g in queue:
        floor=dt.date(g['year'],1,1);end=dt.date.fromisoformat(g['end']);options=[]
        for _ in range(MAX_WINDOWS):
            start=max(floor,end-dt.timedelta(days=13))
            if start>end:break
            w=dict(g,start=start.isoformat(),end=end.isoformat());r=records.get(token(w))
            if not r or stamp(r['retryAt'])<=now:options.append((w,r))
            end=start-dt.timedelta(days=1)
        if not options:
            if dt.date.fromisoformat(g['end'])<floor:exhausted+=1
            else:deferred+=1
            continue
        # Unseen windows before retries, nearest window first; rotate seasons by oldest attempt.
        w,r=min(options,key=lambda x:(x[1] is not None,stamp(x[1]['attemptedAt']) if x[1] else dt.datetime.min.replace(tzinfo=dt.timezone.utc),-dt.date.fromisoformat(x[0]['end']).toordinal()))
        prefix=g['key']+'|'
        last=max((stamp(v['attemptedAt']) for k,v in records.items() if k.startswith(prefix)),default=dt.datetime.min.replace(tzinfo=dt.timezone.utc))
        eligible.append((last,-g['deficit'],g['key'],w))
    eligible.sort(key=lambda x:x[:3])
    return [x[3] for x in eligible[:budget]],dict(eligible=len(eligible),deferred=deferred,exhausted=exhausted,globalCooldown=False)
def record(state,g,receipt,new_count,now):
    state=clean(state,now);k=token(g);old=state['records'].get(k,{});attempts=min(20,old.get('attempts',0)+1)
    if receipt.get('httpStatus') in (403,429):
        status='rate_limited';delay=dt.timedelta(days=1);state['blockedUntil']=(now+delay).isoformat()
    elif receipt.get('status')=='request_failed':
        status='request_failed';delay=dt.timedelta(hours=min(24,2**min(attempts,5)))
    elif any(x in (receipt.get('rejected') or {}) for x in ('league_identity_unverified','board_missing_or_truncated')):
        status='source_unverified';delay=dt.timedelta(days=2)
    elif new_count>0:
        status='candidate_review';delay=dt.timedelta(days=7)
    else:
        status='empty_or_duplicate';delay=dt.timedelta(days=3)
    state['records'][k]=dict(attemptedAt=now.isoformat(),retryAt=(now+delay).isoformat(),status=status,attempts=attempts)
    return clean(state,now)
def self_test():
    now=dt.datetime.fromisoformat('2026-12-16T12:00:00+00:00')
    g=lambda name,n:dict(key='ESPN|soccer/'+name+'|2026',year=2026,start='2026-11-26',end='2026-12-09',deficit=n)
    a,b=g('eng.1',100),g('esp.1',20);empty={}
    q,meta=schedule([a,b],empty,now,1);assert q==[a] and meta['eligible']==2
    s=record(empty,a,{},3,now);assert s['records'][token(a)]['status']=='candidate_review'
    q,_=schedule([a,b],s,now,1);assert q==[b]
    q,_=schedule([a],s,now);assert q[0]['end']=='2026-11-25'
    s=record(s,b,{'status':'request_failed','httpStatus':429},0,now)
    assert schedule([a,b],s,now)[1]['globalCooldown']
    assert not schedule([a,b],s,now+dt.timedelta(days=2))[1]['globalCooldown']
    s=record({},a,{'status':'request_failed'},0,now)
    assert stamp(s['records'][token(a)]['retryAt'])==now+dt.timedelta(hours=2)
    s=record(s,a,{'status':'request_failed'},0,now+dt.timedelta(hours=2))
    assert s['records'][token(a)]['attempts']==2
    s=record({},a,{'rejected':{'league_identity_unverified':1}},0,now)
    assert s['records'][token(a)]['status']=='source_unverified'
    assert not clean(s,now+dt.timedelta(days=31))['records']
    assert not clean({'schema':1,'records':{'bad':{}}},now)['records']
    early=dict(a,start='2026-01-01',end='2026-01-02')
    s=record({},early,{},0,now);assert schedule([early],s,now)[1]['deferred']==1
    assert schedule([early],s,now+dt.timedelta(days=4))[0]==[early]
    try:schedule([a],{},now,13)
    except ValueError:pass
    else:raise AssertionError('budget accepted')
    print('PASS recovery scheduler: 14 checks')
if __name__=='__main__':self_test()
