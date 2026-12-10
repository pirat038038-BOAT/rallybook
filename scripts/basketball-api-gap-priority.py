"""Offline priority hints for bounded API-Basketball imports.

No provider requests, no price publication, and no claim that an API offers
every market. Missing full-match markets outrank stale complete observations.
"""
import datetime as dt
import zlib
import re
from collections import Counter,defaultdict

EXPECTED={'moneyline':{'A','B'},'handicap':{'A','B'},'totals':{'Over','Under'},'oddEven':{'Odd','Even'}}

def read_input(read,path,day,key):
    """Isolate a broken basketball date without rewriting the input archive.
    Canonical rows fail closed as a group: dropping an invalid row could hide
    an identity ambiguity. Individual malformed odds records are handled by grades.
    """
    try:
        doc=read(path,None)
    except (OSError,ValueError,EOFError,zlib.error):
        return {},'unreadable'
    if doc is None:return {},'wrong_scope' if path.exists() else 'missing'
    if not isinstance(doc,dict) or doc.get('sport')!='basketball' or doc.get('date')!=day:
        return {},'wrong_scope'
    rows=doc.get(key)
    if not isinstance(rows,list):return {},'invalid_rows'
    if key=='matches' and any(not isinstance(r,dict) or type(r.get('id')) not in (str,int) or not r['id'] for r in rows):
        return {},'invalid_rows'
    return doc,'ok'

def instant(value):
    try:
        t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
        return t if t.tzinfo is not None else None
    except (AttributeError,ValueError,TypeError):return None

def upcoming(rows,day,now):
    """Only unambiguous scheduled fixtures on the stated Bangkok date."""
    rows=[r for r in rows if isinstance(r,dict) and type(r.get('id')) in (str,int) and r['id']]
    # Numeric and textual variants of the same ID are ambiguous, not two games.
    counts=Counter(str(r['id']).strip() for r in rows)
    result={}
    for r in rows:
        key=str(r['id']).strip()
        if not key or counts[key]!=1 or r.get('date')!=day or r.get('status')!='scheduled' or r.get('sourceConflicts'):continue
        a,b=r.get('a'),r.get('b')
        if not all(isinstance(v,str) and v.strip() for v in (a,b)) or a.strip().casefold()==b.strip().casefold():continue
        t=instant(r.get('start'))
        if not t or t<=now or t.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat()!=day:continue
        result[r['id']]=r
    return result

def api_handicap_binding(q,line):
    """API importer stores a canonical A-oriented line and the raw signed
    Home/Away selection in sourceSelectionId. Require both to agree.
    Pair only one native market ID and one consistent source orientation.
    """
    raw=q.get('sourceSelectionId')
    if not isinstance(raw,str):return None
    m=re.fullmatch(r'([^:]+):(Home|Away)\s+([+-]?\d+(?:\.\d+)?)',raw,re.I)
    if not m or not m[1].strip():return None
    signed=float(m[3])
    side=q['selection']
    if (signed if side=='A' else -signed)!=line:return None
    return (m[1].strip(),(side=='A')==(m[2].casefold()=='home'))

def api_totals_binding(q,line):
    """Check the explicit provider selection, threshold and native market ID.
    Unlike spreads, both total selections use the same unsigned threshold.
    Never infer Over/Under from the price or mix separate native markets.
    """
    raw=q.get('sourceSelectionId')
    if not isinstance(raw,str):return None
    m=re.fullmatch(r'([^:]+):(Over|Under)\s+(\d+(?:\.\d+)?)',raw,re.I)
    if not m or not m[1].strip() or m[2].casefold()!=q['selection'].casefold():return None
    if float(m[3])!=line:return None
    return m[1].strip()

def grades(rows,records,day,now):
    fixtures=upcoming(rows,day,now)
    groups=defaultdict(lambda:defaultdict(set))
    for q in records:
        # Malformed upstream/archive fields must not abort the entire hourly recovery.
        if not isinstance(q,dict) or type(q.get('matchId')) not in (str,int) or q.get('matchId') not in fixtures:continue
        if any(not isinstance(q.get(k),str) for k in ('market','selection','phase')):continue
        if any(q.get(k) is not None and not isinstance(q.get(k),str) for k in ('stage','observationBasis')):continue
        if q.get('sourceMatchId') is not None and type(q.get('sourceMatchId')) not in (str,int):continue
        r=fixtures[q['matchId']];market=q.get('market')
        if market not in EXPECTED or q.get('selection') not in EXPECTED[market] or q.get('period')!='match' or q.get('a')!=r['a'] or q.get('b')!=r['b'] or q.get('identityVerified') is False:continue
        if q.get('phase') not in ('source_display','current','prematch','pre_match') or q.get('inPlay') is True or str(q.get('stage') or '').strip().lower().replace('-','_').replace(' ','_') in ('live','inplay','in_play','open','opening','close','closing','previous','final'):continue
        line=q.get('line');unit=q.get('unit')
        if market=='moneyline':
            if unit!='winner' or line not in (None,''):continue
            line=''
        elif market=='oddEven':
            # Legacy importer labels the explicit Odd/Even market with unit 'winner'.
            if unit not in ('points','winner') or line not in (None,''):continue
            line=''
        elif unit!='points' or type(line) not in (int,float) or not -1000<line<1000 or (market=='totals' and line<0):continue
        p=q.get('price');t=instant(q.get('checkedAt'));book=q.get('bookmaker');provider=q.get('provider');source=q.get('source')
        if type(p) not in (int,float) or not 1<p<100000 or not t or t>now or t>=instant(r['start']):continue
        if not isinstance(book,str) or book.strip().casefold() in ('','unknown','not disclosed','not_disclosed','n/a','-','ไม่ระบุ bookmaker'):continue
        if not isinstance(provider,str) or not provider.strip() or not isinstance(source,str) or not source.startswith('https://'):continue
        binding=None
        if market=='handicap' and provider=='API-Basketball':
            binding=api_handicap_binding(q,line)
            if binding is None:continue
        elif market=='totals' and provider=='API-Basketball':
            binding=api_totals_binding(q,line)
            if binding is None:continue
        key=(q['matchId'],market,line,provider,book.strip().casefold(),source,t,q.get('phase'),q.get('stage'),q.get('sourceMatchId'),q.get('observationBasis'),binding)
        groups[key][q['selection']].add(p)
    coverage={}
    for key,legs in groups.items():
        mid,market,_,_,_,_,t,_,_,_,basis,_=key
        if set(legs)!=EXPECTED[market] or any(len(v)!=1 for v in legs.values()):continue
        grade=0 if basis in ('market_polled_at','provider_snapshot_update') and (now-t).total_seconds()<=3600 else 1
        coverage[(mid,market)]=min(grade,coverage.get((mid,market),2))
    return {mid:{m:coverage.get((mid,m),2) for m in EXPECTED} for mid in fixtures}

def weights(rows,records,day,now):
    return {mid:sum(v.values()) for mid,v in grades(rows,records,day,now).items()}

def recovery_weights(graded):
    """Give missing/stale winner pairs more weight than secondary markets.
    Keep raw grades and coverage counts separate from this selection policy.
    Each fixture remains eligible until all four markets are fresh."""
    return {mid:4*v['moneyline']+sum(v[m] for m in EXPECTED if m!='moneyline') for mid,v in graded.items()}

def deadline_weights(graded,rows,day,now):
    """Prioritize winner gaps before the remaining pre-match opportunity ends.
    No new API calls: only change the ordering inside an eligible date/scope.
    A bounded boost retains priority for broader gaps and leaves fresh pairs alone."""
    fixtures=upcoming(rows,day,now)
    weights=recovery_weights(graded)
    for mid,g in graded.items():
        if mid not in fixtures or not g['moneyline']:continue
        seconds=(instant(fixtures[mid]['start'])-now).total_seconds()
        if 0<seconds<=3600:weights[mid]+=4*g['moneyline']
        elif 3600<seconds<=10800:weights[mid]+=2*g['moneyline']
    return weights

def summarize(graded):
    return {m:{'missing':sum(v[m]==2 for v in graded.values()),'stale':sum(v[m]==1 for v in graded.values()),'fresh':sum(v[m]==0 for v in graded.values())} for m in EXPECTED}

def choose_date(boards,now,gaps=None):
    """Today receives two of three hourly slots, tomorrow one, if both active."""
    today=now.date().isoformat()
    tomorrow=(now.date()+dt.timedelta(days=1)).isoformat()
    active=[day for day in (today,tomorrow) if upcoming(boards.get(day,[]),day,now)]
    if gaps is not None:active=[day for day in active if any(v>0 for v in gaps.get(day,{}).values())]
    if len(active)==2:return tomorrow if now.hour%3==2 else today
    return active[0] if active else None

def cursor_for(cursor,day,attempt_day=None):
    if not isinstance(cursor,dict):return {}
    entry=cursor['dates'].get(day,{}) if isinstance(cursor.get('dates'),dict) else cursor if cursor.get('date')==day else {}
    if not isinstance(entry,dict):return {}
    # A league queried for tomorrow can be queried again when the date arrives.
    # Old cursors lacked an attempt date; conservatively assume the target day.
    if attempt_day is not None and entry.get('attemptDay',entry.get('date'))!=attempt_day:return {}
    return entry

def retry_keys(entry,now):
    """Only retry an explicitly timestamped scope after a four-hour pause.
    Legacy cursors and malformed/future timestamps never authorize retries.
    The existing endpoint and league cooldown filters still run first.
    """
    if not isinstance(entry,dict) or not isinstance(entry.get('attemptedAt'),dict):return set()
    keys=entry.get('keys')
    if not isinstance(keys,list):return set()
    return {k for k in keys if isinstance(k,str) and (t:=instant(entry['attemptedAt'].get(k))) and (now-t).total_seconds()>=4*3600}

def update_cursor(cursor,day,seen,chosen,local_today,stamp=None):
    dates=dict(cursor.get('dates') or {}) if isinstance(cursor,dict) and isinstance(cursor.get('dates'),dict) else {}
    if isinstance(cursor,dict) and cursor.get('date'):dates.setdefault(cursor['date'],{'date':cursor['date'],'keys':cursor.get('keys',[])})
    prior=cursor_for(cursor,day,local_today)
    keys=list(dict.fromkeys([*seen,chosen]))
    old=prior.get('attemptedAt')
    attempts={k:v for k,v in old.items() if k in keys and instant(v)} if isinstance(old,dict) else {}
    if stamp is not None:attempts[chosen]=stamp.isoformat()
    else:attempts.pop(chosen,None)
    dates[day]={'date':day,'attemptDay':local_today,'keys':keys,'attemptedAt':attempts}
    return {'dates':{k:v for k,v in dates.items() if local_today<=k<=(dt.date.fromisoformat(local_today)+dt.timedelta(days=1)).isoformat()}}
