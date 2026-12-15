"""V6.55 scoped SQL helpers and repeatable query-plan benchmark.
No persistent data cache: time-sensitive odds and ranks retain exact cutoff.
"""
from time import perf_counter
from volleyball_source_integration_v2 import _stamp
from zoneinfo import ZoneInfo
TH=ZoneInfo('Asia/Bangkok')

def season_rows(conn,sql,season_ids,*,extra="",params=()):
    """SQL must contain one {scope} marker after WHERE, with m as match alias.
    Bound IDs avoid full history materialization and respect SQLite limits.
    """
    if sql.count("{scope}")!=1:raise ValueError("One scope marker required")
    ids=sorted(set(season_ids))
    if any(type(v) is not int or v<1 for v in ids):raise ValueError("Invalid season ID")
    for offset in range(0,len(ids),400):
        chunk=ids[offset:offset+400]
        scope="m.season_id IN ("+",".join("?" for _ in chunk)+")"
        yield from conn.execute(sql.replace("{scope}",scope+extra),(*chunk,*params))

def register_day(conn):
    def local_day(raw):
        try:return _stamp(raw).astimezone(TH).date().isoformat()
        except (ValueError,TypeError,AttributeError,OverflowError):return None
    conn.create_function("vb655_bangkok_day",1,local_day,deterministic=True)

def benchmark_query(conn,sql,params=(),*,repeats=5):
    """Measure local SELECT only; VM steps approximated by progress callbacks.
    Timing is diagnostic, not a deterministic CI threshold.
    """
    if not sql.lstrip().upper().startswith("SELECT "):raise ValueError("SELECT required")
    if type(repeats) is not int or not 1<=repeats<=20:raise ValueError("Invalid repeats")
    plan=[r[3] for r in conn.execute("EXPLAIN QUERY PLAN "+sql,params)]
    durations=[];counts=[];result=None
    try:
        for _ in range(repeats):
            calls=0
            def progress():
                nonlocal calls
                calls+=1
                return 0
            conn.set_progress_handler(progress,100)
            t=perf_counter()
            result=list(conn.execute(sql,params))
            durations.append((perf_counter()-t)*1000);counts.append(calls)
    finally:conn.set_progress_handler(None,0)
    durations.sort()
    return {"plan":plan,"medianMs":round(durations[len(durations)//2],3),"approxVmSteps":min(counts)*100,"rows":len(result),"result":result}
