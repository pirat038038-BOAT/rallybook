"""Exact-date basketball source observation ledger; no network access."""
import datetime as dt
from collections import defaultdict

FEEDS=('basketball/nba','basketball/wnba','basketball/mens-college-basketball','basketball/womens-college-basketball')
KEYS=tuple('ESPN|'+f for f in FEEDS)+('Scores24','Betapilive','AiScore')

def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (AttributeError,TypeError,ValueError,OverflowError):
        return None

def source_key(report):
    p=report.get('provider')
    if p=='ESPN':
        return 'ESPN|'+report['feed'] if report.get('feed') in FEEDS else None
    return p if p in ('Scores24','Betapilive','AiScore') else None

def update(previous,reports,rows,today,attempted,finished):
    """Retain last usable observation separately from latest attempt.

    A cached response, failed attempt, partial empty board, or rolling
    AiScore board without exact-date rows cannot advance source freshness.
    """
    start,end=instant(attempted),instant(finished)
    if start is None or end is None or start>end:
        raise ValueError('invalid observation clock')
    days={(today+dt.timedelta(days=i)).isoformat() for i in range(-2,8)}
    previous=previous if isinstance(previous,dict) else {}
    out={}
    for day in sorted(days):
        prior=previous.get(day)
        if isinstance(prior,dict):
            out[day]={k:dict(v) for k,v in prior.items() if k in KEYS and isinstance(v,dict)}
    ai=defaultdict(set)
    for row in rows:
        if isinstance(row,dict) and row.get('provider')=='AiScore' and row.get('date') in days and isinstance(row.get('id'),str) and row['id']:
            ai[row['date']].add(row['id'])
    grouped=defaultdict(list)
    for r in reports:
        if not isinstance(r,dict):continue
        key=source_key(r)
        if key is None:continue
        if key=='AiScore' and r.get('date') is None:
            # Rolling board: absence of a date is not a verified empty board.
            for day in days:
                grouped[day,key].append(r)
        elif key!='AiScore' and r.get('date') in days:
            grouped[r['date'],key].append(r)
    for (day,key),batch in sorted(grouped.items()):
        entry=out.setdefault(day,{}).setdefault(key,{})
        old_attempt=instant(entry.get('attemptedAt'))
        if old_attempt is not None and start<old_attempt<=end:continue
        entry.update(attemptedAt=attempted,status='ambiguous_attempt')
        if len(batch)!=1:continue
        r=batch[0]
        status=r.get('status')
        entry['status']=status if status in ('ok','partial','failed','deferred') else 'unknown'
        if status not in ('ok','partial'):continue
        count=len(ai[day]) if key=='AiScore' else r.get('accepted',r.get('matches'))
        if key=='AiScore' and not count:
            entry['status']='no_date_observation'
            continue
        if r.get('retainedObservation') or r.get('retainedPages'):
            entry['status']='retained_observation'
            continue
        observed=instant(r.get('checkedAt'))
        if type(count) is not int or count<0 or (status=='partial' and count==0) or observed is None or not start<=observed<=end:
            entry['status']='unverified_observation'
            continue
        old=instant(entry.get('lastUsableAt'))
        if old is not None and observed<old<=end:continue
        entry.update(lastUsableAt=r['checkedAt'],lastUsableStatus=status,lastUsableRows=count)
    return out

def prioritize(jobs,today,now,ledger):
    """Move stale tomorrow ESPN/Scores24 jobs into existing basketball
    historical slots, without changing any current-day or other-sport slot.
    No new jobs and no changes to Betapilive quota or order.
    """
    tomorrow=today+dt.timedelta(days=1)
    slots=[i for i,j in enumerate(jobs) if j[1]=='basketball' and j[0] in ('espn','scores24') and j[4] is not None and j[4]!=today]
    day=ledger.get(tomorrow.isoformat(),{}) if isinstance(ledger,dict) else {}
    day=day if isinstance(day,dict) else {}
    def priority(j):
        if j[4]!=tomorrow:return 1
        key='ESPN|'+j[2] if j[0]=='espn' else 'Scores24'
        r=day.get(key,{})
        t=instant(r.get('lastUsableAt')) if isinstance(r,dict) else None
        return 0 if t is None or t>now or now-t>dt.timedelta(hours=1) or r.get('lastUsableStatus')!='ok' or r.get('status')!='ok' else 1
    result=list(jobs)
    for i,j in zip(slots,sorted((jobs[i] for i in slots),key=priority)):
        result[i]=j
    return result
