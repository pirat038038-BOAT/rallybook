"""Append-only ESPN history packets. The immutable bootstrap stays available offline."""
from hashlib import sha256
import gzip
import json
import re

ROOT = 'data/football-profiles/'
INDEX = ROOT+'games-extra.json.gz'
MAX_ROWS = 1200
CLUB_SEASONS = ROOT+'rosters.json.gz'
CLUB_INDEX = 'dist/football-rosters.json.gz'


def part(number):
    return ROOT+f'games-part-{number:05}.json.gz'


def valid_slug(slug):
    return isinstance(slug,str) and re.fullmatch(r'[a-z0-9]+(?:[._-][a-z0-9]+)*',slug) and len(slug)<=70


def checked_index(doc):
    if not doc:
        return {'schema':1,'parts':[],'ids':[]}
    ids=doc['ids']
    if (doc.get('schema')!=1 or len(ids)!=len(set(ids)) or
        any(not re.fullmatch('[1-9][0-9]{0,11}',k) for k in ids) or
        sum(p['count'] for p in doc['parts'])!=len(ids) or
        any(not 0<p['count']<=MAX_ROWS for p in doc['parts'])):
        raise ValueError('Bad fixture index')
    return doc


def decode_part(raw,meta):
    if sha256(raw).hexdigest()!=meta['sha256']:
        raise ValueError('Unexpected football archive revision')
    doc=json.loads(gzip.decompress(raw))
    if doc['schema']!=1 or len(doc['games'])!=meta['count']:
        raise ValueError('Incomplete football archive')
    return doc['games']


def rows(data):
    """Load one compressed shard at a time, and require a complete index."""
    path=data/'games-extra.json.gz'
    if not path.exists():
        return
    index=checked_index(json.loads(gzip.decompress(path.read_bytes())))
    pending=set(index['ids'])
    for i,meta in enumerate(index['parts']):
        for game in decode_part((data/part(i).split('/')[-1]).read_bytes(),meta):
            pending.remove(game['id'])
            yield game
    if pending:
        raise ValueError('Missing football games')


def append(reader,index,added,packed):
    """Only the open tail may be extended. Never propose a partial replacement."""
    added=dict(added)
    if not added:
        return {}
    previous=set(index['ids'])
    if previous.intersection(added) or any(k!=v['id'] for k,v in added.items()):
        raise ValueError('Duplicate or unbound event ID')
    parts=index['parts'].copy()
    proposals={}
    tail={}
    if parts and parts[-1]['count']<MAX_ROWS:
        meta=parts.pop()
        games=decode_part(reader(part(len(parts))),meta)
        tail={g['id']:g for g in games}
        if len(tail)!=len(games) or not previous.issuperset(tail):
            raise ValueError('Unindexed match')
    def emit():
        if len(parts)>=len(index['parts']):
            try:
                orphan=reader(part(len(parts)))
            except (FileNotFoundError,KeyError):
                orphan=None
            if orphan:
                raise ValueError('Refuse to overwrite an unindexed archive part')
        buf=packed(tail)
        proposals[part(len(parts))]=buf
        parts.append({'count':len(tail),'sha256':sha256(buf).hexdigest()})
        tail.clear()
    for k,g in sorted(added.items()):
        tail[k]=g
        if len(tail)==MAX_ROWS:
            emit()
    if tail:
        emit()
    result=checked_index({'schema':1,'parts':parts,'ids':sorted(previous|set(added))})
    proposals[INDEX]=gzip.compress(json.dumps(result,separators=(',',':')).encode(),mtime=0)
    return proposals


def targets(rosters,clubs,now,calendar):
    """One record per registered club/edition, plus a current target on rollover."""
    known=set()
    for k in rosters:
        m=re.fullmatch(r'([^/]+)/([1-9]\d{0,11})/(\d{4})',k)
        if m and valid_slug(m[1]) and 1990<=int(m[3])<=now.year:
            known.add((m[1],m[2],int(m[3])))
    for k,c in clubs.get('teams',{}).items():
        feed=str(c.get('feed','')).removeprefix('soccer/')
        tid=str(c.get('teamId',''))
        if (k==f'soccer/{feed}|{tid}' and valid_slug(feed) and re.fullmatch('[1-9][0-9]{0,11}',tid)):
            known.add((feed,tid,now.year-int(not calendar(feed,now.year) and now.month<7)))
    active={(f,t)for f,t,y in known}
    for f,t in active:
        known.add((f,t,now.year-int(not calendar(f,now.year) and now.month<7)))
    return sorted(known,key=lambda j:(-j[2],j[0],int(j[1]))),sorted(active)


def selection(known,active,prior,checkpoint):
    """Reserve slots for both roster gaps and seasons older than the roster database."""
    if not known:
        return
    # Rotate two extra checks through yesterday's measured shortfalls.
    # Restrict requests to existing provider identities. The usual full
    # rotation below continues even if the shortfall list is unavailable.
    allowed=set(known)
    urgent=[tuple(r[:3]) for r in prior.get('priorityRows',[])
            if isinstance(r,list) and len(r)==4 and tuple(r[:3]) in allowed]
    at=max(0,int(prior.get('priorityAt',0)))
    for _ in range(min(2,len(urgent))):
        yield urgent[at%len(urgent)]
        at+=1
        checkpoint['priorityAt']=at
    for key,jobs,limit in [('historical',known,5),('deep',active,2)]:
        if not jobs:
            continue
        at=max(0,int(prior.get(key,0)))
        years={}
        if key=='deep':
            for f,t,y in known:
                years.setdefault((f,t),set()).add(y)
        for _ in range(min(limit,len(jobs))):
            lap,i=divmod(at,len(jobs))
            at+=1
            job=jobs[i]
            if key=='deep':
                f,t=job
                # Never infer participation from membership in a newer roster.
                # A full dated schedule and an independent game sheet are required.
                existing=years.get((f,t),set())
                gaps=[y for y in range(max(existing,default=1990)-1,1989,-1) if y not in existing]
                if not gaps:
                    checkpoint[key]=at
                    continue
                job=(f,t,gaps[lap%len(gaps)])
            yield job
            # Commit each step only after its schedule was attempted.
            checkpoint[key]=at


def history_jobs(known,active,prior,checkpoint,team_season,excluded,recent,clock,errors,http_error):
    """Each job is a binding from an actual schedule. Preserve the unprocessed queue."""
    pending={}
    conflict={str(k):v for k,v in prior.get('conflicts',{}).items() if v>clock}
    def accept(mid,evidence,year):
        if mid in excluded or mid in conflict:
            return
        row=[evidence,year]
        if (mid in pending and pending[mid]!=row) or (mid in recent and recent[mid]!=evidence):
            pending.pop(mid,None)
            conflict[mid]=clock+7*86400
            return
        pending[mid]=row

    # Retain the cursor until there is space for all fixtures of another club.
    for mid,(ev,year) in prior.get('pending',{}).items():
        if (re.fullmatch(r'[1-9][0-9]{0,11}',mid) and len(ev)==6 and valid_slug(ev[0])
            and type(year) is int and 1990<=year<=2100):
            accept(mid,ev,year)
    checkpoint.update(pending=pending,conflicts=conflict)
    if len(pending)<400:
        for feed,tid,year in selection(known,active,prior,checkpoint):
            try:
                schedule=team_season(feed,tid,year)
                if schedule is None:  # Time budget exhausted before this request.
                    break
                for mid,ev in schedule:
                    accept(mid,ev,year)
            except http_error as exc:
                if exc.code not in (400,404):
                    raise
            except errors:
                continue
    return pending
