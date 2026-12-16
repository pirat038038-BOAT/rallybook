"""One bounded public ESPN summary attempt per existing hourly refresh.
Use shared cache/backoff, exact existing fixture scope and durable retry state.
"""
import argparse
import datetime as dt
import time
import json
import os
import pathlib
import runpy
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
BOX=runpy.run_path(str(ROOT/'scripts/refresh-basketball-boxscores.py'))

HINTS=runpy.run_path(str(ROOT/'scripts/basketball_summary_hints.py'))
load_recovery_hints=HINTS['load_recovery_hints']
MAX_SUMMARY_ATTEMPTS=1
HISTORY_DAYS=31
RECENT_DAYS=8
HISTORICAL_HOURS=(0,4,8,12,16,20)
def historical_slot(now):
    # Six of the existing hourly slots, spaced four hours apart. No extra
    # requests; the recent window retains 18 slots and either may borrow
    # an unused slot from the other when no eligible job remains.
    return now.astimezone(TZ).hour in HISTORICAL_HOURS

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
    window='historical' if jobs[0].get('historical') is True else 'recent'
    # Repair cadence is local to the actual window, not the scheduled slot.
    # Legacy checkpoints count until replaced by window-aware observations.
    local=[v for _,v in recent if v.get('window',window)==window and v.get('kind') in ('new','repair')]
    prefer_repair=not any(v['kind']=='repair' for v in local[:2])
    preferred=[j for j in jobs if j['repair']==prefer_repair] or jobs
    # Keep independent fairness clocks for the actual selected window.
    # Older checkpoints have no window: use their global timestamp as a
    # conservative fallback until that feed is attempted in this window.
    feed_last={};legacy_last={}
    for stamp,value in recent:
        feed=value.get('feed')
        if not isinstance(feed,str):continue
        if value.get('window')==window:
            feed_last.setdefault(feed,stamp.timestamp())
        elif 'window' not in value:
            legacy_last.setdefault(feed,stamp.timestamp())
    def key(j):
        attempt=BOX['BOX']['instant'](attempts.get(j['mid'],{}).get('at'))
        # Window, repair rotation and feed fairness always take precedence.
        return (feed_last.get(j['feed'],legacy_last.get(j['feed'],0)), -j.get('hintPriority',0), -j['gaps'],
                attempt.timestamp() if attempt else 0,
                j['start'] if j.get('historical') else -j['start'], j['mid'])
    return min(preferred,key=key)

def collect_jobs(dist,now,attempts,hints=None):
    leagues={}
    if hints:
        try:
            master=BOX['read'](dist/'basketball-api'/'league-master-priority-a.json')
            leagues=HINTS['native_leagues'](master)
        except (OSError,ValueError):
            hints=None
    jobs=[];counts={}
    today=now.astimezone(TZ).date()
    for offset in range(HISTORY_DAYS):
        day=(today-dt.timedelta(days=offset)).isoformat()
        try:
            board=BOX['read'](dist/'sports-daily'/'basketball'/(day+'.json.gz'))
            # Count recognizable IDs even on a malformed board before rejecting
            # its fixtures. An ambiguous duplicate must not authorize a fetch.
            if isinstance(board,dict) and isinstance(board.get('matches'),list):
                for candidate in board['matches']:
                    mid=candidate.get('id') if isinstance(candidate,dict) else None
                    if isinstance(mid,str):
                        counts[mid]=counts.get(mid,0)+1
            fixtures=BOX['canonical_rows'](board,day,now)
            file=dist/'sports-detail'/'basketball'/'boxscores'/(day+'.json.gz')
            saved=BOX['read'](file) if file.exists() else {'schema':1,'sport':'basketball','date':day,'matches':{}}
            if not isinstance(saved,dict) or saved.get('schema')!=1 or saved.get('sport')!='basketball' or saved.get('date')!=day or not isinstance(saved.get('matches'),dict):continue
            entries=saved['matches']
        except (OSError,ValueError,KeyError,TypeError):
            continue
        for mid,(row,feed,year) in fixtures.items():
            old=entries.get(mid)
            if old is not None and not BOX['retained_for'](old,row,feed,year,now):continue
            gaps=3 if old is None else sum((not old.get('playerBoxscore'),BOX['PLAYERS']['missing_player_stats'](old.get('playerBoxscore')),not old.get('matchEvents')))
            if not gaps:continue
            attempt=BOX['BOX']['instant'](attempts.get(mid,{}).get('at'))
            if attempt and (now-attempt).total_seconds() < (7*86400 if old else 86400):continue
            fields=HINTS['matched_fields']((hints or {}).get((mid,day)),leagues,row,feed,year,old,BOX)
            jobs.append({'repair':old is not None,'gaps':gaps,
                         'start':BOX['BOX']['instant'](row['start']).timestamp(),
                         'mid':mid,'day':day,'feed':feed,'historical':offset>=RECENT_DAYS,
                         'hintFields':fields,'hintPriority':sum(HINTS['WEIGHTS'][f] for f in fields)})
    # Do not select an event observed on multiple daily boards.
    return [j for j in jobs if counts.get(j['mid'])==1]

def choose(dist,now,attempts):
    return rank_jobs(collect_jobs(dist,now,attempts),attempts,now)

def queue_report(jobs,job,now):
    groups={}
    for j in jobs:
        key=('historical' if j['historical'] else 'recent',j['feed'])
        group=groups.setdefault(key,{'window':key[0],'feed':key[1],'new':0,'repair':0})
        group['repair' if j['repair'] else 'new']+=1
    preferred_window='historical' if historical_slot(now) else 'recent'
    selected_window=('historical' if job['historical'] else 'recent') if job else None
    return {'schema':1,'sport':'basketball','basis':'eligible_retained_espn_summary_jobs_after_cooldown',
            'checkedAt':now.isoformat(),'historyDays':HISTORY_DAYS,'recentDays':RECENT_DAYS,
            'preferredWindow':preferred_window,'selectedWindow':selected_window,
            'windowFallback':selected_window is not None and selected_window!=preferred_window,
            'historicalHoursBangkok':list(HISTORICAL_HOURS),'historicalSlotsPerDay':len(HISTORICAL_HOURS),'recentSlotsPerDay':24-len(HISTORICAL_HOURS),
            'maxSummaryAttempts':MAX_SUMMARY_ATTEMPTS,'eligibleJobs':len(jobs),
            'matchedHints':sum(bool(j.get('hintFields')) for j in jobs),
            'selectedFields':job.get('hintFields',[]) if job else [],'groups':sorted(groups.values(),key=lambda g:(g['window'],g['feed'])),
            'selected':None if not job else {'date':job['day'],'feed':job['feed'],'window':'historical' if job['historical'] else 'recent','kind':'repair' if job['repair'] else 'new'}}

def publish_queue(doc):
    path=ROOT/'dist'/'basketball-api'/'summary-recovery-queue.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(doc,separators=(',',':')),encoding='utf-8')
    tmp.replace(path)

def unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate key in summary attempt state')
        result[key]=value
    return result

def load_attempts(statefile,now):
    """Validate before pruning; a damaged checkpoint never resets cooldowns."""
    try: attempts=json.loads(statefile.read_text(encoding='utf-8'),object_pairs_hook=unique_object)
    except FileNotFoundError:return {}
    if not isinstance(attempts,dict):raise ValueError('Invalid summary attempt state')
    retained={}
    for mid,value in attempts.items():
        if not BOX['ID'].fullmatch(mid) or not isinstance(value,dict):
            raise ValueError('Invalid summary attempt identity')
        stamp=BOX['BOX']['instant'](value.get('at'))
        if not stamp or stamp>now:
            raise ValueError('Invalid attempt timestamp, cannot verify cooldown')
        if not isinstance(value.get('feed'),str) or value['feed'] not in BOX['FEEDS']:
            raise ValueError('Invalid summary attempt feed')
        # Older checkpoints omit kind and window; do not invent them.
        if ('kind' in value and value['kind'] not in ('new','repair')) or ('window' in value and value['window'] not in ('historical','recent')):
            raise ValueError('Invalid summary attempt classification')
        if (now-stamp).total_seconds()<=14*86400:retained[mid]=value
    return retained

def save_attempts(statefile,attempts):
    """Persist the reservation before any provider call; atomic replacement."""
    statefile.parent.mkdir(parents=True,exist_ok=True)
    tmp=statefile.with_suffix('.tmp')
    try:
        with tmp.open('w',encoding='utf-8') as handle:
            json.dump(attempts,handle,separators=(',',':'))
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(statefile)
    finally:
        tmp.unlink(missing_ok=True)

def unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate summary checkpoint key')
        result[key]=value
    return result

def load_attempts(path,now):
    """Reject ambiguous state before selecting a job; preserve legacy entries."""
    try:
        attempts=json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique_object)
    except FileNotFoundError:
        return {}
    if not isinstance(attempts,dict):raise ValueError('Invalid summary attempt state')
    retained={}
    for mid,value in attempts.items():
        if not BOX['ID'].fullmatch(mid) or not isinstance(value,dict):
            raise ValueError('Invalid summary attempt identity')
        stamp=BOX['BOX']['instant'](value.get('at'))
        if not stamp or stamp>now:
            raise ValueError('Invalid summary attempt timestamp; cannot verify cooldown')
        if ('feed' in value and (not isinstance(value['feed'],str) or value['feed'] not in BOX['FEEDS'])) or ('kind' in value and value['kind'] not in ('new','repair')) or ('window' in value and value['window'] not in ('historical','recent')):
            raise ValueError('Invalid summary attempt metadata')
        if (now-stamp).total_seconds()<=14*86400:
            retained[mid]=value
    return retained

def save_attempts(path,attempts):
    """Commit reservation before provider access; never truncate the prior file."""
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,
                                         prefix=path.name+'.',suffix='.tmp',delete=False) as handle:
            tmp=pathlib.Path(handle.name)
            json.dump(attempts,handle,separators=(',',':'))
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def run(hint_path=None, dry_run=False):
    now=dt.datetime.now(dt.timezone.utc)
    statefile=ROOT/'data'/'basketball-center-summary-attempts.json'
    attempts=load_attempts(statefile,now)
    hints=load_recovery_hints(hint_path,now)
    jobs=collect_jobs(ROOT/'dist',now,attempts,hints)
    job=rank_jobs(jobs,attempts,now)
    inventory=queue_report(jobs,job,now)
    if dry_run:
        print('BASKETBALL_CENTER_PREVIEW '+json.dumps({**inventory,'summaryAttempts':0}))
        return
    if not job:
        publish_queue({**inventory,'outcome':'no_eligible_job','summaryAttempts':0})
        print('BASKETBALL_CENTER_SUMMARY '+json.dumps({'status':'no_eligible_job','requests':0}))
        return
    mid,day,feed=(job[k] for k in ('mid','day','feed'))
    shared=runpy.run_path(str(ROOT/'scripts/refresh-sports-context.py'))
    backoff=shared['SOURCE_BACKOFF']
    if backoff.exists():
        hold=json.loads(backoff.read_text()).get('site.api.espn.com',{}).get('retryAfter',0)
        if hold>time.time():
            publish_queue({**inventory,'outcome':'provider_cooldown','summaryAttempts':0})
            return
    def fetch(url,clock):
        body,stamp=shared['fetch'](url,86400)
        doc=json.loads(body)
        if not isinstance(doc,dict):raise ValueError('Invalid summary')
        return {**doc,'source':url,'checkedAt':stamp}
    with BOX['EXCLUSIVE']('basketball-boxscores-'+day) as locked:
        if not locked:
            publish_queue({**inventory,'outcome':'date_locked','summaryAttempts':0})
            return
        attempts[mid]={'at':now.isoformat(),'feed':feed,'kind':'repair' if job['repair'] else 'new','window':'historical' if job['historical'] else 'recent'}
        save_attempts(statefile,attempts)
        report=BOX['collect'](ROOT/'dist',day,[],[mid],apply=True,fetch=fetch,refresh_missing_players=True)
        publish_queue({**inventory,'outcome':'accepted' if report.get('accepted',0)>0 else 'no_new_verified_entry','summaryAttempts':report.get('requests',0),'accepted':report.get('accepted',0),'written':bool(report.get('written'))})
        print('BASKETBALL_CENTER_SUMMARY '+json.dumps({**report,'kind':'repair' if job['repair'] else 'new','feed':feed,'missingGroupsBefore':job['gaps'],'window':'historical' if job['historical'] else 'recent'}))
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recovery-hints',type=pathlib.Path)
    parser.add_argument('--dry-run',action='store_true',help='Preview scheduling without writing or fetching')
    args=parser.parse_args()
    # The state and budget are shared by all dates, even when the selected
    # window changes during a refresh.
    with BOX['EXCLUSIVE']('basketball-center-summary') as locked:
        if locked:
            run(args.recovery_hints,args.dry_run)
        else:
            print('BASKETBALL_CENTER_SUMMARY busy; requests=0')

if __name__=='__main__':main()
