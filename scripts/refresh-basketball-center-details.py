"""One bounded public ESPN summary attempt per existing hourly refresh.
Use shared cache/backoff, exact existing fixture scope and durable retry state.
"""
import datetime as dt
import json
import pathlib
import runpy
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
BOX=runpy.run_path(str(ROOT/'scripts/refresh-basketball-boxscores.py'))

HISTORY_DAYS=31
RECENT_DAYS=8
def historical_slot(now):
    # Two dedicated existing hourly slots each day, no extra fetch.
    return now.astimezone(TZ).hour in (4,16)

def rank_jobs(jobs,attempts,now):
    """Rotate feeds and reserve one of every three attempted jobs for enrichment.
    Fall back to the other class if the preferred class has no eligible job.
    This changes ordering only; the caller still fetches at most one summary.
    """
    if not jobs:return None
    historical=[j for j in jobs if j.get('historical') is True]
    current=[j for j in jobs if j.get('historical') is not True]
    jobs=(historical if historical_slot(now) else current) or jobs
    recent=[]
    for value in attempts.values():
        stamp=BOX['BOX']['instant'](value.get('at'))
        if stamp and 0<=(now-stamp).total_seconds()<=14*86400:
            recent.append((stamp,value))
    recent.sort(key=lambda item:item[0],reverse=True)
    prefer_repair=not any(v.get('kind')=='repair' for _,v in recent[:2])
    # If all previous attempts have been repairs, prefer new matches.
    if recent and recent[0][1].get('kind')=='repair':prefer_repair=False
    preferred=[j for j in jobs if j['repair']==prefer_repair] or jobs
    feed_last={}
    for stamp,value in recent:
        if isinstance(value.get('feed'),str):
            feed_last.setdefault(value['feed'],stamp.timestamp())
    def key(j):
        attempt=BOX['BOX']['instant'](attempts.get(j['mid'],{}).get('at'))
        return (feed_last.get(j['feed'],0),-j['gaps'],attempt.timestamp() if attempt else 0,j['start'] if j.get('historical') else -j['start'],j['mid'])
    return min(preferred,key=key)

def choose(dist,now,attempts):
    jobs=[]
    today=now.astimezone(TZ).date()
    for offset in range(HISTORY_DAYS):
        day=(today-dt.timedelta(days=offset)).isoformat()
        try:
            board=BOX['read'](dist/'sports-daily'/'basketball'/(day+'.json.gz'))
            fixtures=BOX['canonical_rows'](board,day,now)
            file=dist/'sports-detail'/'basketball'/'boxscores'/(day+'.json.gz')
            entries=BOX['read'](file)['matches'] if file.exists() else {}
            if not isinstance(entries,dict):continue
        except (OSError,ValueError,KeyError,TypeError):
            continue
        for mid,(row,feed,year) in fixtures.items():
            old=entries.get(mid)
            if old is not None and not BOX['retained_for'](old,row,feed,year,now):continue
            gaps=3 if old is None else sum((not old.get('playerBoxscore'),BOX['PLAYERS']['missing_shooting'](old.get('playerBoxscore')),not old.get('matchEvents')))
            if not gaps:continue
            attempt=BOX['BOX']['instant'](attempts.get(mid,{}).get('at'))
            if attempt and (now-attempt).total_seconds() < (7*86400 if old else 86400):continue
            jobs.append({'repair':old is not None,'gaps':gaps,'start':BOX['BOX']['instant'](row['start']).timestamp(),'mid':mid,'day':day,'feed':feed,'historical':offset>=RECENT_DAYS})
    return rank_jobs(jobs,attempts,now)

def main():
    now=dt.datetime.now(dt.timezone.utc)
    statefile=ROOT/'data'/'basketball-center-summary-attempts.json'
    try: attempts=json.loads(statefile.read_text())
    except FileNotFoundError:attempts={}
    if not isinstance(attempts,dict) or any(not isinstance(v,dict) for v in attempts.values()):raise ValueError('Invalid summary attempt state')
    attempts={k:v for k,v in attempts.items() if (stamp:=BOX['BOX']['instant'](v.get('at'))) and 0<=(now-stamp).total_seconds()<=14*86400}
    job=choose(ROOT/'dist',now,attempts)
    if not job:
        print('BASKETBALL_CENTER_SUMMARY '+json.dumps({'status':'no_eligible_job','requests':0}))
        return
    mid,day,feed=(job[k] for k in ('mid','day','feed'))
    shared=runpy.run_path(str(ROOT/'scripts/refresh-sports-context.py'))
    def fetch(url,clock):
        body,stamp=shared['fetch'](url,86400)
        doc=json.loads(body)
        if not isinstance(doc,dict):raise ValueError('Invalid summary')
        return {**doc,'source':url,'checkedAt':stamp}
    with BOX['EXCLUSIVE']('basketball-boxscores-'+day) as locked:
        if not locked:return
        attempts[mid]={'at':now.isoformat(),'feed':feed,'kind':'repair' if job['repair'] else 'new'}
        statefile.parent.mkdir(parents=True,exist_ok=True)
        tmp=statefile.with_suffix('.tmp')
        tmp.write_text(json.dumps(attempts,separators=(',',':')),encoding='utf-8');tmp.replace(statefile)
        report=BOX['collect'](ROOT/'dist',day,[],[mid],apply=True,fetch=fetch,refresh_missing_players=True)
        print('BASKETBALL_CENTER_SUMMARY '+json.dumps({**report,'kind':'repair' if job['repair'] else 'new','feed':feed,'missingGroupsBefore':job['gaps'],'window':'historical' if job['historical'] else 'recent'}))
if __name__=='__main__':main()
