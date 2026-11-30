"""Capture observed standings, not reconstructed historical ranks."""
import datetime as dt,re,bisect
MAX_DAYS=400
MAX_AGE=7*86400
def stamp(v):
    try:
        t=dt.datetime.fromisoformat(str(v).replace('Z','+00:00'))
        return t.timestamp() if t.tzinfo else None
    except (ValueError,TypeError,OverflowError):return None
def table_key(key):
    return isinstance(key,str) and bool(re.fullmatch(r'ESPN\|soccer/[a-zA-Z0-9._-]+\|[0-9]{4}',key))
def capture(state,key,table):
    if not table_key(key) or table.get('sport')!='football' or table.get('provider')!='ESPN':return
    at=table.get('checkedAt');when=stamp(at)
    if when is None or not table.get('source'):return
    year=int(key.rsplit('|',1)[1]);groups={}
    for row in table.get('rows',[]):
        tid=str(row.get('teamId'));scope=row.get('scope');season=row.get('season');rank=row.get('rank')
        if not re.fullmatch(r'[1-9][0-9]*',tid) or not isinstance(scope,str) or not scope.strip() or not isinstance(season,str) or not season.strip() or row.get('seasonYear')!=year or type(rank) is not int or rank<1:continue
        groups.setdefault(tid,[]).append([scope,season,rank])
    ranks={tid:rows[0] for tid,rows in groups.items() if len(rows)==1}
    if not ranks:return
    day=dt.datetime.fromtimestamp(when,dt.timezone.utc).date().isoformat()
    history=state.setdefault('footballRankHistory',{}).setdefault(key,{})
    previous=history.get(day)
    # Keep first successful observation of each UTC day. Never replace a
    # pre-kickoff observation with a later table that may include the match.
    if not previous or when<stamp(previous['checkedAt']):
        history[day]={'checkedAt':at,'source':table['source'],'ranks':ranks}
    for d in sorted(history)[:-MAX_DAYS]:del history[d]
def index(state):
    result={}
    for key,days in state.get('footballRankHistory',{}).items():
        if not table_key(key):continue
        pairs=sorted(((stamp(v.get('checkedAt')),v) for v in days.values() if stamp(v.get('checkedAt')) is not None),key=lambda p:p[0])
        result[key]=([p[0] for p in pairs],[p[1] for p in pairs])
    return result
def match_ranks(idx,row):
    if row.get('provider')!='ESPN' or row.get('sourceConflicts') or not re.fullmatch(r'espn-football-[1-9][0-9]*',str(row.get('id'))):return None
    keys={k for k in row.get('tableKeys',[]) if table_key(k)}
    if len(keys)!=1:return None
    key=next(iter(keys));kick=stamp(row.get('start'))
    if kick is None or key not in idx:return None
    ids=[str(row.get(k)) for k in ('aId','bId')]
    if ids[0]==ids[1] or any(not re.fullmatch(r'[1-9][0-9]*',i) for i in ids):return None
    times,obs=idx[key];i=bisect.bisect_left(times,kick)-1
    if i<0 or kick-times[i]>MAX_AGE:return None
    snap=obs[i];a,b=[snap['ranks'].get(t) for t in ids]
    if not a or not b or a[:2]!=b[:2] or a[2]==b[2]:return None
    return {'basis':'observed_pre_kickoff','tableKey':key,'checkedAt':snap['checkedAt'],'source':snap['source'],'scope':a[0],'season':a[1],'teamIds':ids,'ranks':[a[2],b[2]],'start':row['start'],'matchId':row['id']}
