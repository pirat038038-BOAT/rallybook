"""Read-only before/after canonical football audit; missing data is a review signal, not proof of deletion."""
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/football-v1096-recovery-monitor.py'))
A=R['A']
G=runpy.run_path(str(ROOT/'scripts/football-v10103-goal-recovery.py'))
COLS=R['COLS']+tuple(f+s for f in G['CHECK_FIELDS'] for s in ('A','B'))+('score','winner')

def identity(row):
    ids=[row.get(k) for k in ('aId','bId')]
    start=A['stamp'](row.get('start'))
    if (not start or not A['text'](row.get('provider')) or not A['text'](row.get('id'))
        or any(type(v) not in (str,int) or str(v).strip().casefold() in ('','0','-1','-2','none','null','unknown','undefined') for v in ids)
        or str(ids[0])==str(ids[1]) or row.get('kickoffConfirmed') is False or row.get('sourceConflicts')):
        return None
    return (row['provider'],str(ids[0]),str(ids[1]),start.astimezone(dt.timezone.utc).isoformat(),row.get('competition'))

def available(row):
    out=set()
    for f in R['META']:
        v=row.get(f)
        if (v in ('men','women','mixed') if f=='gender' else v=='teams' if f=='discipline' else A['text'](v)) and not (f=='round' and row.get('roundConflict')):
            out.add(f)
    for i,side in enumerate(('A','B')):
        st=A['getside'](row.get('standings'),i)
        for f in R['FIELDS']:
            v=st.get(f) if f=='rank' else R['R']['S']['value'](st,f)
            if (A['count'](v) and v>0 if f=='rank' else R['R']['S']['valid'](v,f)):
                out.add(f+side)
        out.update(f+side for f in G['stored_values'](st))
    if row.get('status') in ('live','completed') and A['pair'](row.get('score')):
        out.add('score')
        if row.get('status')=='completed' and type(row.get('winner')) in (int,str) and row['winner'] in (1,2,'draw'):
            out.add('winner')
    return out

def capture(days,root=ROOT):
    boards={}
    for day in days:
        path=root/'dist/sports-daily/football'/(day+'.json.gz')
        if not path.exists():continue
        doc=A['read'](path)
        if doc.get('sport')!='football' or doc.get('date')!=day or not isinstance(doc.get('matches'),list):
            raise ValueError('Invalid football snapshot: '+day)
        boards[day]=doc
    return boards

def index(boards):
    by_id=collections.defaultdict(list);excluded=0
    for day,doc in boards.items():
        for row in doc['matches']:
            if not isinstance(row,dict) or not A['text'](row.get('id')):
                excluded+=1;continue
            # Keep malformed/conflicting occurrences in the index so that an
            # otherwise valid duplicate cannot silently become comparable.
            by_id[row['id']].append((day,row))
    return by_id,excluded

def compare(before,after,started,finished):
    if not (started.utcoffset() is not None and finished.utcoffset() is not None and started<=finished):
        raise ValueError('Invalid comparison clock')
    left,invalid_before=index(before);right,invalid_after=index(after)
    counters=collections.Counter();lost=collections.Counter();gained=collections.Counter()
    review=[]
    for mid in sorted(left.keys()|right.keys()):
        old=left.get(mid,[]);new=right.get(mid,[])
        if len(old)>1 or len(new)>1:
            counters['ambiguousDuplicateIds']+=1
            review.append(dict(matchId=mid,reason='duplicate_id',beforeDates=[d for d,r in old],afterDates=[d for d,r in new]))
            continue
        if not old:
            counters['newIds']+=1;continue
        day,r=old[0]
        if not new:
            reason='snapshot_unavailable' if day not in after else 'fixture_absent_from_window'
            counters[reason]+=1
            review.append(dict(matchId=mid,reason=reason,beforeDate=day))
            continue
        nextday,q=new[0]
        if day not in after or nextday not in before:
            counters['nonOverlappingSnapshot']+=1;continue
        if day!=nextday or r.get('date')!=day or q.get('date')!=nextday:
            counters['dateChangedOrUnbound']+=1
            review.append(dict(matchId=mid,reason='date_changed_or_unbound',beforeDate=day,afterDate=nextday,beforeStart=r.get('start'),afterStart=q.get('start')))
            continue
        a,b=identity(r),identity(q)
        if (a is None or b is None or a!=b or r.get('supplemental') or q.get('supplemental')
            or (r.get('gender') in ('men','women','mixed') and q.get('gender') in ('men','women','mixed') and r['gender']!=q['gender'])):
            counters['identityChangedOrUnverified']+=1;continue
        counters['comparableFixtures']+=1
        fields_before=available(r);fields_after=available(q)
        # Status changes can legitimately remove live score eligibility.
        if r.get('status')!=q.get('status'):
            counters['statusChanged']+=1
            fields_before-= {'score','winner'}
            fields_after-= {'score','winner'}
        missing=fields_before-fields_after;added=fields_after-fields_before
        lost.update(missing);gained.update(added)
        if missing:
            counters['fixturesWithMissingPreviouslyAvailableCells']+=1
            review.append(dict(matchId=mid,reason='previously_available_cells_missing',date=day,
                provider=r['provider'],fields=sorted(missing)))
    return dict(startedAt=started.isoformat(),checkedAt=finished.isoformat(),
        beforeDates=sorted(before),afterDates=sorted(after),
        missingAfterDates=sorted(before.keys()-after.keys()),
        invalidBeforeRows=invalid_before,invalidAfterRows=invalid_after,
        counts=dict(counters),missingPreviouslyAvailableCells=sum(lost.values()),
        newlyAvailableCells=sum(gained.values()),missingByColumn=dict(sorted(lost.items())),
        newlyAvailableByColumn=dict(sorted(gained.items())),review=review[:500],
        reviewCount=len(review),reviewTruncated=len(review)>500,networkRequests=0,
        basis='Canonical stored availability only for exact same-date native identity. Duplicate IDs, date moves, missing snapshots and status changes are separated. No automatic restoration or proof of permanent deletion; overlays and odds excluded.')

def write(report,root=ROOT):
    path=root/'dist/sports-detail/football/data-loss-audit.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n')
    tmp.replace(path)
