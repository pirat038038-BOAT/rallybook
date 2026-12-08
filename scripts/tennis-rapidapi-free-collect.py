"""Bounded Tennis API REST collector. Never publishes to the existing site.

Requires confirmed free hard limit and exclusive use of the subscription
by this workflow. A durable reservation on main precedes every request.
Provider response storage requires separate permission. No retries.
"""
import datetime as dt
import json
import math
import os
import pathlib
import re
import runpy
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
LEDGER=ROOT/'data/tennis-rapidapi-free-quota.json'
REPORT=ROOT/'tennis-rapidapi-private-output'
P=runpy.run_path(str(ROOT/'scripts/tennis-rapidapi-probe.py'))
UTC=dt.timezone.utc
CAP=48
HOURLY=2
MAX_BYTES=4_000_000
HOST=P['HOST']
PREFIX='/tennis/v2/'

def now():
    return dt.datetime.now(UTC)

def stamp(value):
    if not isinstance(value,str):
        raise ValueError('invalid timestamp')
    t=dt.datetime.fromisoformat(value)
    if t.tzinfo is None:
        raise ValueError('timezone required')
    return t.astimezone(UTC)

def quota_state(ledger,t):
    if ledger.get('version')!=1 or not isinstance(ledger.get('reservations'),list):
        raise ValueError('invalid ledger')
    kept=[]
    for row in ledger['reservations']:
        at=stamp(row['at'])
        n=row['count']
        if type(n) is not int or not 1<=n<=HOURLY or at>t:
            raise ValueError('invalid reservation')
        if at>t-dt.timedelta(hours=24):
            kept.append(row)
    blocked=stamp(ledger['blockedUntil']) if ledger.get('blockedUntil') else None
    total=sum(r['count'] for r in kept)
    hour=sum(r['count'] for r in kept if stamp(r['at'])>t-dt.timedelta(hours=1))
    return kept,{'reserved24h':total,'reservedHour':hour,'remaining24h':max(0,CAP-total),
                 'remainingHour':max(0,HOURLY-hour),'blockedUntil':blocked.isoformat() if blocked and blocked>t else None}

def reserve_slots(ledger,t,wanted):
    kept,state=quota_state(ledger,t)
    if state['blockedUntil']:return 0
    n=max(0,min(wanted,state['remaining24h'],state['remainingHour']))
    if n:
        kept.append({'at':t.isoformat(),'count':n,'run':os.environ.get('GITHUB_RUN_ID'),
                     'attempt':os.environ.get('GITHUB_RUN_ATTEMPT')})
        ledger['reservations']=kept
    return n

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True,timeout=30,stderr=subprocess.DEVNULL).strip()

def save_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
    tmp.replace(path)

def remote_ledger_transaction(root,change,reason,deadline=None,clock=now):
    """Re-read the latest remote ledger; commit only that file, never force push."""
    path='data/tennis-rapidapi-free-quota.json'
    def run(*args,env=None,input=None,check=True):
        return subprocess.run(['git',*args],cwd=root,env=env,input=input,text=True,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=check,timeout=25)
    for attempt in range(3):
        if deadline is not None and clock()>=deadline:raise RuntimeError('reservation expired')
        run('fetch','--no-tags','origin','refs/heads/main')
        base=run('rev-parse','FETCH_HEAD').stdout.strip()
        if not re.fullmatch('[a-f0-9]{40}',base):raise RuntimeError('invalid remote tip')
        exists=run('ls-tree',base,'--',path).stdout.strip()
        ledger=json.loads(run('show',base+':'+path).stdout) if exists else {'version':1,'reservations':[]}
        changed,result=change(ledger,clock())
        if not changed:return result
        with tempfile.TemporaryDirectory(prefix='tennis-ledger-') as temp:
            env={**os.environ,'GIT_INDEX_FILE':str(pathlib.Path(temp)/'index'),
                 'GIT_AUTHOR_NAME':'rallybook-hourly-bot','GIT_COMMITTER_NAME':'rallybook-hourly-bot',
                 'GIT_AUTHOR_EMAIL':'41898282+github-actions[bot]@users.noreply.github.com',
                 'GIT_COMMITTER_EMAIL':'41898282+github-actions[bot]@users.noreply.github.com'}
            run('read-tree',base,env=env)
            raw=json.dumps(ledger,ensure_ascii=False,separators=(',',':'))+'\n'
            blob=run('hash-object','-w','--stdin',input=raw,env=env).stdout.strip()
            run('update-index','--add','--cacheinfo','100644,'+blob+','+path,env=env)
            tree=run('write-tree',env=env).stdout.strip()
            commit=run('commit-tree',tree,'-p',base,'-m',reason,env=env).stdout.strip()
        if deadline is not None and clock()>=deadline:raise RuntimeError('reservation expired')
        pushed=run('push','origin',commit+':refs/heads/main',check=False)
        if pushed.returncode==0:return result
        # Only explicit concurrency rejections are safe to reconsider.
        if not any(x in pushed.stderr for x in ('(fetch first)','(non-fast-forward)','cannot lock ref')):
            raise RuntimeError('unverified ledger push')
    raise RuntimeError('concurrent main updates')

def reserve_remote(root,t,wanted,clock=now):
    def change(ledger,at):
        before=quota_state(ledger,at)[1]
        n=reserve_slots(ledger,at,wanted)
        return bool(n),(n,before,quota_state(ledger,at)[1])
    return remote_ledger_transaction(root,change,'Reserve free Tennis API requests',
                                     deadline=t+dt.timedelta(minutes=2),clock=clock)

def pause_remote(root,until,clock=now):
    def change(ledger,at):
        quota_state(ledger,at)
        old=stamp(ledger['blockedUntil']) if ledger.get('blockedUntil') else None
        if old and old>=until:return False,old.isoformat()
        ledger['blockedUntil']=until.isoformat()
        return True,ledger['blockedUntil']
    return remote_ledger_transaction(root,change,'Pause free Tennis API after quota or access warning',clock=clock)

def upcoming(t,page=1,group='singles',ahead=1):
    day=t.astimezone(ZoneInfo('Asia/Bangkok')).date()
    return ('upcoming',PREFIX+'upcoming/matches',{
        'dateFrom':(day-dt.timedelta(days=1)).isoformat(),
        'dateTo':(day+dt.timedelta(days=ahead)).isoformat(),
        'group':group,'page':page,'limit':500,'includeAll':'true',
        'include':'preMatchOdds,fixtureDetails,metadata'})

def calendar_task(t,scheduled=False):
    day=t.astimezone(ZoneInfo('Asia/Bangkok')).date()
    if scheduled:
        # Four-day rotation guarantees each tour/season a planned opportunity
        # in December even when live matches occupy all live follow-ups.
        slot=day.toordinal()%4
        tour=('atp','wta')[slot%2]
        year=day.year+int(day.month==12 and slot>=2)
    else:
        tour='atp' if (t.toordinal()+t.hour//4)%2==0 else 'wta'
        year=day.year+int(day.month==12 and t.hour%8==0)
    since=max(day,dt.date(year,1,1))
    params={'pageNo':1,'pageSize':500,'since':since.isoformat(),'include':'rating'+(',singlesPrize' if tour=='atp' else '')}
    return ('calendar',PREFIX+tour+'/tournament/calendar/'+str(year),params)

def calendar_summary(payload,path,params):
    if not isinstance(payload,dict) or payload.get('error') or payload.get('success') is False or not isinstance(payload.get('data'),list):
        raise ValueError('invalid calendar response')
    m=re.fullmatch(re.escape(PREFIX)+r'(atp|wta)/tournament/calendar/([0-9]{4})',path)
    if not m:raise ValueError('invalid calendar route')
    tour,year=m.groups()
    requested=params['pageNo']
    actual=payload.get('pageNo',payload.get('page'))
    if actual is not None and P['ident'](actual)!=requested:raise ValueError('calendar page mismatch')
    more=payload.get('hasNextPage')
    total=P['nonnegative'](payload.get('total'))
    return {'requestedTour':tour,'requestedSeason':int(year),'requestedSince':params['since'],
            'requestedPage':requested,'reportedPageConfirmed':actual is not None,
            'rowsReturned':len(payload['data']),'providerTotal':total,
            'hasNextPage':more if type(more) is bool else None,
            'scope':'calendar_sample_only; no verified tournament identity or completeness claim',
            'canonicalCoveragePct':None}

def plan(t,manual=False):
    # Six live blocks; eighteen upcoming blocks per 24 hours. Rank pages
    # rotate by UTC date, result pages and future dates share remaining slots.
    if manual:
        return [upcoming(t,ahead=0)]
    h=t.hour
    day=t.date()
    if h%4==0:
        return [('live',PREFIX+'extend/api/events/live',{}),('live_odds',None,{})]
    first=upcoming(t,page=1,ahead=1)
    if h%4==1:
        second=('results',PREFIX+('atp' if (h//4)%2==0 else 'wta')+'/results/'+(day-dt.timedelta(days=1)).isoformat()+'/'+day.isoformat(),
                {'pageNo':1,'pageSize':500,'filter':'PlayerGroup:both'})
    elif h%4==2:
        tour='atp' if (h//4)%2==0 else 'wta'
        # Each tour gets three slots/day. Cover all four singles pages
        # within two days, refreshing page one daily; reserve one rotating
        # doubles slot each week without increasing the request budget.
        i=(h//8)%3
        group='doubles' if i==2 and day.weekday() in (2,5) else 'singles'
        page=1 if i==0 or group=='doubles' else 2+((day.toordinal()*2+i-1)%3)
        second=('rankings',PREFIX+tour+'/ranking/'+group,{'pageNo':page,'pageSize':500})
        if group=='singles':
            monday=day-dt.timedelta(days=day.weekday())
            second[2]['filter']='RankingDate:'+monday.isoformat()
    elif h==7:
        second=calendar_task(t,scheduled=True)
    elif (h//4)%2==0:
        second=upcoming(t,page=1,group='doubles',ahead=2)
    else:
        second=(('player_profile' if (t.toordinal()+h//4)%3==0 else 'prematch_odds'),None,{})
    return [first,second]

def quota(headers):
    result={}
    for name in ('x-ratelimit-requests-limit','x-ratelimit-requests-remaining','x-ratelimit-requests-reset',
                 'x-rate-limit-rapid-free-plans-hard-limit-limit','x-rate-limit-rapid-free-plans-hard-limit-remaining',
                 'x-rate-limit-rapid-free-plans-hard-limit-reset'):
        v=headers.get(name)
        if isinstance(v,str) and re.fullmatch('[0-9]{1,12}',v):
            result[name]=int(v)
    return result

def sufficient(q):
    # Unknown or unexpectedly small remaining quota stops the batch.
    return q.get('x-ratelimit-requests-remaining',0)>2 and q.get('x-rate-limit-rapid-free-plans-hard-limit-remaining',0)>2

class ResponseProblem(ValueError):
    def __init__(self,reason,quota):
        super().__init__(reason)
        self.quota=quota


def get(path,params,key):
    if not path or not path.startswith(PREFIX) or '?' in path or '..' in path or '://' in path:
        raise ValueError('invalid endpoint')
    url='https://'+HOST+path
    if params:url+='?'+urllib.parse.urlencode(params)
    req=urllib.request.Request(url,headers={'X-RapidAPI-Key':key,'X-RapidAPI-Host':HOST,'Accept':'application/json'})
    with urllib.request.build_opener(P['NoRedirect']()).open(req,timeout=20) as r:
        q=quota(r.headers)
        if r.headers.get('x-rapidapi-mock-response','').lower()=='true':
            raise ResponseProblem('mock response',q)
        raw=r.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ResponseProblem('response too large',q)
    try:return json.loads(raw),q
    except (ValueError,UnicodeError):raise ResponseProblem('invalid JSON',q) from None

def live_targets(payload):
    if not isinstance(payload,dict) or payload.get('success') is not True or not isinstance(payload.get('results'),list):
        raise ValueError('invalid live response')
    ids=[]
    for row in payload['results']:
        if not isinstance(row,dict) or row.get('status')!='InPlay' or row.get('tourType') not in ('atp','wta'):
            continue
        # Stable live matchKey is different from live event ID; do not use
        # deprecated matchId or numeric fixture ID for live odds.
        key=row.get('matchKey')
        eid=P['ident'](row.get('id'))
        if eid and isinstance(key,str) and re.fullmatch(r'[0-9]+-[0-9]+-[0-9]+-[0-9]+',key):
            ids.append((eid,key))
    counts=Counter(eid for eid,_ in ids)
    keys=Counter(key for _,key in ids)
    return sorted((eid,key) for eid,key in ids if counts[eid]==1 and keys[key]==1)

def live_ids(payload):
    return [eid for eid,_ in live_targets(payload)]

def candidate_matches(payload,t):
    rows=payload.get('matches',[])
    found=[]
    for row in rows:
        if not isinstance(row,dict) or row.get('type') not in ('atp','wta'):continue
        key=row.get('liveMatchId')
        if not isinstance(key,str) or not re.fullmatch(r'[0-9]+-[0-9]+-[0-9]+-[0-9]+',key):continue
        a,b,tour,round_id=map(int,key.split('-'))
        if min(a,b,tour)<=0 or a==b:continue
        if (P['ident'](P['obj'](row.get('player1')).get('id')),P['ident'](P['obj'](row.get('player2')).get('id')),P['ident'](P['obj'](row.get('tournament')).get('id')))!=(a,b,tour):continue
        if str(row.get('roundId'))!=str(round_id):continue
        try:
            start=stamp(row['date'].replace('Z','+00:00'))
        except (KeyError,ValueError,TypeError,AttributeError):continue
        if not t<=start<=t+dt.timedelta(hours=48):continue
        o=P['obj'](row.get('odds'))
        missing=not (P['price'](o.get('k1')) and P['price'](o.get('k2')) and P['price'](o.get('kf1')) and P['price'](o.get('kf2')))
        found.append((row['type'],key,missing))
    counts=Counter((x[0],x[1]) for x in found)
    return sorted((x for x in found if counts[x[:2]]==1),key=lambda x:(not x[2],x[0],x[1]))

def prematch_summary(payload,key):
    if not isinstance(payload.get('odds'),list):raise ValueError('invalid odds array')
    a,b,tour,round_id=map(int,key.split('-'))
    counts=Counter()
    for row in payload['odds']:
        if not isinstance(row,dict):continue
        if {P['ident'](row.get('id1_o')),P['ident'](row.get('id2_o'))}!={a,b}:continue
        if P['ident'](row.get('id_t_o'))!=tour or str(row.get('id_r_o'))!=str(round_id):continue
        unit={'Marathonbet':'games','Pinnacle':'sets'}.get(row.get('bookmaker'))
        if not unit or str(row.get('id_b_o'))!=('1' if unit=='games' else '2'):continue
        counts['verifiedBookmakerRows']+=1
        if all(P['price'](row.get(k)) for k in ('k1','k2')):counts['moneylinePairs']+=1
        try:
            total=float(row.get('total'))
            if math.isfinite(total) and total>0 and row.get('totalUnit')==unit and all(P['price'](row.get(k)) for k in ('ktb','ktm')):counts[unit+'TotalPairs']+=1
        except (ValueError,TypeError):pass
        try:
            x,y=float(row.get('f1')),float(row.get('f2'))
            if math.isfinite(x) and math.isfinite(y) and abs(x+y)<1e-8 and row.get('handicapUnit')==unit and all(P['price'](row.get(k)) for k in ('kf1','kf2')):counts[unit+'HandicapPairs']+=1
        except (ValueError,TypeError):pass
        if all(P['price'](row.get(k)) for k in ('k20','k21','k12','k02')):counts['completeBestOfThreeCorrectScoreRows']+=1
        if all(P['price'](row.get(k)) for k in ('k30','k31','k32','k23','k13','k03')):counts['completeBestOfFiveCorrectScoreRows']+=1
    return {'rowsReturned':len(payload['odds']),**dict(counts),'quoteTimestampVerified':False,'canonicalCoveragePct':None}

def profile_summary(payload,pid):
    d=payload.get('data')
    if d=={} or payload=={}:return {'found':False}
    if not isinstance(d,dict) or P['ident'](d.get('id'))!=pid:
        raise ValueError('profile ID mismatch')
    info=P['obj'](d.get('information'))
    fields=('name','birthday','countryAcr','currentRank','points','height','weight','plays','coach','image','rankingDate')
    def present(v):
        return v is not None and not isinstance(v,bool) and (not isinstance(v,str) or bool(v.strip()))
    return {'found':True,'fieldsPresent':{k:present(d.get(k) if d.get(k) is not None else info.get(k)) for k in fields},
            'currentRankingNotMatchDate':True}

def pbp_summary(payload,key):
    if payload=={}:return {'found':False}
    meta=P['obj'](payload.get('meta'))
    if payload.get('success') is not True or meta.get('matchKey')!=key:
        raise ValueError('point-by-point identity mismatch')
    a,b,_,_=map(int,key.split('-'))
    if (P['ident'](P['obj'](meta.get('player1')).get('id')),P['ident'](P['obj'](meta.get('player2')).get('id')))!=(a,b):
        raise ValueError('point-by-point orientation mismatch')
    sets=P['obj'](payload.get('result')).get('sets')
    if not isinstance(sets,list):raise ValueError('missing sets')
    games=points=0
    for s in sets:
        for g in P['obj'](s).get('games',[]) or []:
            if not isinstance(g,dict):continue
            games+=1
            points+=isinstance(g.get('fifteens_content'),str) and bool(g['fifteens_content'].strip())
    return {'found':bool(sets),'setsReturned':len(sets),'gamesReturned':games,'gamesWithPointSequence':points}

def stat_pair(metric):
    if not isinstance(metric,dict):return False
    for side in ('player1','player2'):
        obj=P['obj'](metric.get(side))
        value=P['nonnegative'](obj.get('value'))
        if value is None:return False
        if 'total' in obj:
            total=P['nonnegative'](obj['total'])
            if total is None or value>total:return False
        if 'percentage' in obj:
            pct=obj['percentage']
            if isinstance(pct,bool) or not isinstance(pct,(int,float)) or not math.isfinite(pct) or not 0<=pct<=100:return False
    return True

STAT_FIELDS={'service':('aces','doubleFaults','breakPointsSaved','serviceGamesTotal','firstServeAccuracy','secondServeAccuracy','firstServePointsAccuracy'),
             'return':('returnGamesTotal','breakPointsScored','firstReturnPoints','secondReturnPoints'),
             'points':('maxPointsInRow','servicePointsScored','receiverPointsScored'),
             'games':('maxGamesInRow',)}

def live_statistics_summary(payload,source,event_id):
    # Statistics route does not document an echoed event ID; confirm exact
    # ordered player names from the unique live-list event, no fuzzy mapping.
    events=[r for r in source.get('results',[]) if isinstance(r,dict) and P['ident'](r.get('id'))==event_id]
    if len(events)!=1 or payload.get('success') is not True:raise ValueError('statistics identity missing')
    expected=events[0]
    for side,n in (('player1',1),('player2',2)):
        name=exact_text(P['obj'](expected.get(side)).get('name'))
        shown=exact_text(expected.get('participant'+str(n)))
        received=exact_text(P['obj'](payload.get(side)).get('name'))
        if not name or not received or name!=received or (shown and shown!=name):raise ValueError('statistics participant mismatch')
    groups=payload.get('statistics')
    if not isinstance(groups,dict):raise ValueError('statistics missing')
    periods={}
    for period in ('ALL','1ST','2ND','3RD','4TH','5TH'):
        if not isinstance(groups.get(period),dict):continue
        fields={category+'.'+field:stat_pair(P['obj'](groups[period].get(category)).get(field))
                for category,metrics in STAT_FIELDS.items() for field in metrics}
        periods[period]={'fieldsPresent':sum(fields.values()),'fieldsMissing':sum(not v for v in fields.values()),'availability':fields}
    return {'periodsReturned':len(periods),'periods':periods,'identityScope':'requested_event_and_ordered_names; no canonical mapping',
            'canonicalCoveragePct':None}

def choose_followup(task,first_payload,first_params,t):
    kind,path,params=task
    if kind=='live_odds':
        targets=live_targets(first_payload)
        if not targets:return calendar_task(t) if t.hour in (0,12) else upcoming(t,ahead=1)
        eid,key=targets[(t.toordinal()+t.hour//4)%len(targets)]
        mode=(t.toordinal()+t.hour//4)%4
        if mode==0:
            return ('point_by_point',PREFIX+'extend/api/event/pbp/'+key.replace('-','/'),{})
        if mode==2:
            return ('live_statistics',PREFIX+'extend/api/event/get/statistics/'+str(eid),{})
        if mode==1:
            return ('odds_history',PREFIX+'extend/api/event/odds/history/'+str(eid),{'sincetime':int((t-dt.timedelta(hours=6)).timestamp())})
        return ('live_odds',PREFIX+'extend/api/event/recent-odds/get/'+str(eid),{'inplay':'true'})
    if kind in ('prematch_odds','player_profile'):
        # Only spend a pagination request if the provider reports another page.
        if first_payload.get('hasNextPage') is True and (t.toordinal()+t.hour//4)%2==0:
            return ('upcoming',PREFIX+'upcoming/matches',{**first_params,'page':2})
        candidates=candidate_matches(first_payload,t)
        if not candidates:return calendar_task(t)
        pool=[x for x in candidates if x[2]] or candidates
        tour,key,_=pool[(t.toordinal()+t.hour//4)%len(pool)]
        if kind=='player_profile':
            pid=key.split('-')[(t.toordinal()+t.hour//4)%2]
            if (t.toordinal()+t.hour//4)%2==0:
                return ('ranking_history',PREFIX+'ranking/'+tour+'/player/'+pid+'/history',{'months':24})
            return (kind,PREFIX+tour+'/player/profile/'+pid,{'include':'form,ranking,country'})
        return (kind,PREFIX+'matches/'+key+'/odds',{'type':tour,'source':'today'})
    return task

def history_summary(payload,event_id,t):
    meta=P['obj'](payload.get('meta'))
    if payload.get('success') is not True or P['ident'](meta.get('eventId'))!=event_id:
        raise ValueError('odds history event mismatch')
    groups=payload.get('result')
    if not isinstance(groups,dict):raise ValueError('invalid history response')
    records=Counter();seen=set()
    for book,markets in groups.items():
        if not isinstance(markets,dict):continue
        for market,entries in markets.items():
            if not isinstance(entries,list):continue
            for row in entries:
                if not isinstance(row,dict) or row.get('oddType') not in ('pre','inplay'):continue
                if not all(P['price'](row.get(k)) for k in ('od1','od2')):continue
                try:
                    if isinstance(row.get('addTime'),bool):continue
                    ts=float(row.get('addTime'))
                    if not math.isfinite(ts) or not 0<=t.timestamp()-ts<=6*3600:continue
                except (ValueError,TypeError,OverflowError):continue
                signature=(book,market,str(row.get('line')),ts,row['oddType'],float(row['od1']),float(row['od2']))
                if signature in seen:continue
                seen.add(signature)
                records[row['oddType']]+=1
                records['within60Minutes']+=int(t.timestamp()-ts<=3600)
    return {'uniqueTimestampedPairs':len(seen),'preMatchPairs':records['pre'],'inPlayPairs':records['inplay'],
            'timestampWithin60Minutes':records['within60Minutes'],'canonicalCoveragePct':None}

def exact_text(v):
    # Keep accents and word order. Never expand initials or use fuzzy similarity.
    return ' '.join(v.casefold().split()) if isinstance(v,str) else ''

def full_name(v):
    s=exact_text(v)
    words=s.split()
    if len(words)<2 or any(len(w.rstrip('.'))<2 or w.endswith('.') for w in words):return ''
    return s

def match_audit(doc,payload,day):
    """Private review candidates only; no crosswalk persistence or writes."""
    rows=doc.get('matches')
    if doc.get('date')!=day.isoformat() or not isinstance(rows,list):
        raise ValueError('invalid canonical day')
    players=P['obj'](doc.get('players'));events=P['obj'](doc.get('events'))
    canonical={};provider={};counts=Counter();gaps=Counter();available=Counter()
    # Count identity collisions before filtering by names, date or status.
    # An apparently valid row cannot hide a contradictory second row.
    canonical_ids=Counter(r[0] for r in rows if isinstance(r,list) and r and isinstance(r[0],str))
    source_rows=payload.get('matches',[])
    if not isinstance(source_rows,list):raise ValueError('invalid provider match list')
    provider_ids=Counter((r.get('type'),P['ident'](r.get('matchId'))) for r in source_rows
                         if isinstance(r,dict) and r.get('type') in ('atp','wta') and P['ident'](r.get('matchId')))
    for row in rows:
        if not isinstance(row,list) or len(row)<17 or row[10]!='singles' or row[5]!='scheduled':continue
        counts['scheduledSingles']+=1
        if not isinstance(row[0],str) or not re.fullmatch(r'te-\d+',row[0]) or row[11]!='Thailand' or row[12]!=day.isoformat():
            counts['canonicalInsufficientIdentity']+=1;continue
        if canonical_ids[row[0]]!=1:
            counts['ambiguousCanonicalRows']+=1;continue
        ev=P['obj'](events.get(row[2]))
        a,b=(full_name(P['obj'](players.get(k)).get('name')) for k in row[3:5])
        title=exact_text(ev.get('title'));gender=row[15];clock=row[1]
        if not a or not b or a==b or not title or gender not in ('men','women') or not isinstance(clock,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock):
            counts['canonicalInsufficientIdentity']+=1;continue
        key=(gender,title,clock,*sorted((a,b)))
        canonical.setdefault(key,[]).append(row)
    for row in source_rows:
        if not isinstance(row,dict):continue
        tour=row.get('type')
        if tour not in ('atp','wta'):continue
        a,b=(P['obj'](row.get(k)) for k in ('player1','player2'))
        aid,bid=P['ident'](a.get('id')),P['ident'](b.get('id'))
        an,bn=full_name(a.get('name')),full_name(b.get('name'))
        ev=P['obj'](row.get('tournament'));title=exact_text(ev.get('name'))
        mid=P['ident'](row.get('matchId'))
        if not all((aid,bid,an,bn,title,mid,P['ident'](ev.get('id')))) or aid==bid or an==bn:continue
        try:
            start=stamp(row['date'].replace('Z','+00:00')).astimezone(ZoneInfo('Asia/Bangkok'))
        except (KeyError,TypeError,ValueError,AttributeError):continue
        if start.date()!=day:continue
        key=('men' if tour=='atp' else 'women',title,start.strftime('%H:%M'),*sorted((an,bn)))
        provider.setdefault(key,[]).append(row)
    for key,rr in canonical.items():
        if len(rr)!=1:
            counts['ambiguousCanonicalRows']+=len(rr);continue
        pp=provider.get(key,[])
        if not pp:
            counts['noExactCandidate']+=1;continue
        if len(pp)!=1 or provider_ids[pp[0].get('type'),P['ident'](pp[0].get('matchId'))]!=1:
            counts['ambiguousProviderRows']+=1;continue
        counts['exactReviewCandidates']+=1
        row=rr[0];src=pp[0];ev=P['obj'](events.get(row[2]))
        p1,p2=(P['obj'](src.get(k)) for k in ('player1','player2'))
        evidence=P['obj'](row[16]);prices=evidence.get('freshPrices')
        source_report=P['summarize']({'matches':[src]},day)
        fields=source_report['fieldsPresent']
        missing={
            'listingAB':not (isinstance(prices,list) and len(prices)==2 and all(P['price'](x) for x in prices)),
            'round':not bool(row[9]),
            'country':not bool(ev.get('country')),
            'surface':not bool(ev.get('surface')) or ev.get('surface')=='MIXED'}
        possible={'listingAB':fields.get('moneylinePair',0)>0,'round':fields.get('round',0)>0,
                  'country':fields.get('country',0)>0,'surface':fields.get('surface',0)>0}
        for k in missing:
            if missing[k]:
                gaps[k]+=1
                if possible[k]:available[k]+=1
    fields=('listingAB','round','country','surface')
    return {'scope':'exact_name_time_tournament_review_only; no_verified_crosswalk; no_publication',
            **{k:counts[k] for k in ('scheduledSingles','canonicalInsufficientIdentity','ambiguousCanonicalRows','noExactCandidate','ambiguousProviderRows','exactReviewCandidates')},
            'candidateMissingFields':{k:gaps[k] for k in fields},
            'candidateProviderFieldsPresent':{k:available[k] for k in fields},
            'canonicalCoveragePct':None,'verifiedImportCount':0}

def audit_canonical_day(payload,day,group):
    if group!='singles':return {'status':'not_applicable_doubles'}
    path=ROOT/'dist/daily/dates'/(day.isoformat()+'.json')
    try:
        if path.exists():doc=json.loads(path.read_text(encoding='utf-8'))
        else:
            import gzip
            gz=path.with_suffix('.json.gz')
            if not gz.exists():return {'status':'canonical_day_missing'}
            with gzip.open(gz,'rt',encoding='utf-8') as f:doc=json.load(f)
        return {'status':'review_only',**match_audit(doc,payload,day)}
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):
        return {'status':'invalid_canonical_day'}

def upcoming_summary(payload,t,params):
    day=t.astimezone(ZoneInfo('Asia/Bangkok')).date()
    group=params.get('group','singles')
    if group not in ('singles','doubles'):raise ValueError('unexpected group')
    report=P['summarize'](payload,day,group)
    first=dt.date.fromisoformat(params['dateFrom'])
    last=dt.date.fromisoformat(params['dateTo'])
    if not 0<=(last-first).days<=4:raise ValueError('invalid request date window')
    # An inclusive UTC date window overlaps an extra Bangkok calendar day.
    # Preserve the original today's counts and report each observed local day.
    reports={}
    for n in range((last-first).days+2):
        local=first+dt.timedelta(days=n)
        r=P['summarize'](payload,local,group)
        reports[local.isoformat()]={k:r[k] for k in ('eligible','byTour','byTournamentLevel','fieldsPresent','fieldsMissing','fieldCoveragePct')}
    report['byBangkokDate']=reports
    report['canonicalReview']=audit_canonical_day(payload,day,group)
    report['requestedUtcDates']=[first.isoformat(),last.isoformat()]
    report['scope']='one_response_page; first_and_last_Bangkok_dates_may_be_partial'
    return report

def result_identity(row):
    if not isinstance(row,dict):return None
    a,b,tour,round_id=(P['ident'](row.get(k)) for k in ('player1Id','player2Id','tournamentId','roundId'))
    if not all((a,b,tour,round_id)) or a==b:return None
    for objkey,expected in (('player1',a),('player2',b),('tournament',tour)):
        if P['ident'](P['obj'](row.get(objkey)).get('id'))!=expected:return None
    # Archive numeric match IDs can be renumbered. Preserve the participants,
    # tournament edition and round; order-independent identity, winner separate.
    return (*sorted((a,b)),tour,round_id)

def results_summary(payload,path):
    rows=payload.get('data')
    if not isinstance(rows,list):raise ValueError('missing results array')
    parts=path.split('/')
    if len(parts)!=7 or parts[3] not in ('atp','wta') or parts[4]!='results':
        raise ValueError('unexpected results route')
    first,last=map(dt.date.fromisoformat,parts[-2:])
    if not 0<=(last-first).days<=1:raise ValueError('invalid results window')
    identities=Counter(k for row in rows if (k:=result_identity(row)) is not None)
    counts=Counter();by_date={};fields=('competition','country','surface','level','resultType','winner','normalScore','historicalMoneylinePair')
    for row in rows:
        key=result_identity(row)
        if key is None or identities[key]!=1:
            counts['rejectedIdentity']+=1;continue
        try:
            start=stamp(row['date'].replace('Z','+00:00'))
            if not first<=start.date()<=last:raise ValueError('outside requested dates')
        except (ValueError,TypeError,KeyError,AttributeError):
            counts['rejectedDate']+=1;continue
        counts['eligible']+=1
        local=start.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()
        daily=by_date.setdefault(local,Counter())
        daily['eligible']+=1
        t=P['obj'](row.get('tournament'))
        typ=row.get('result_type')
        a=P['ident'](row.get('player1Id'))
        completed=typ=='completed'
        valid={'competition':isinstance(t.get('name'),str) and bool(t['name'].strip()),
               'country':isinstance(t.get('countryAcr'),str) and re.fullmatch('[A-Z]{3}',t['countryAcr']) is not None,
               'surface':P['ident'](t.get('courtId')) is not None,
               'level':P['nonnegative'](t.get('rankId')) is not None,
               'resultType':typ in ('completed','retired','walkover','default'),
               'winner':P['ident'](row.get('match_winner'))==a,
               'historicalMoneylinePair':all(P['price'](row.get(k)) for k in ('odd1','odd2'))}
        if completed:
            # Syntax-only check: do not infer valid scoring or best-of rules.
            score=row.get('result')
            daily['normalScoreEligible']+=1
            valid['normalScore']=isinstance(score,str) and bool(re.fullmatch(r'\d+-\d+(?:\(\d+\))?(?:\s+\d+-\d+(?:\(\d+\))?)*',score.strip()))
        for k,v in valid.items():
            if v:daily[k]+=1
        if typ in ('walkover','retired','default'):daily[typ]+=1
    def format_day(d):
        eligible=d['eligible']
        return {'eligible':eligible,'fieldsPresent':{k:d[k] for k in fields},
                'fieldsMissing':{k:(d['normalScoreEligible'] if k=='normalScore' else eligible)-d[k] for k in fields},
                'normalScoreEligible':d['normalScoreEligible'],
                'nonNormalResults':{k:d[k] for k in ('walkover','retired','default')}}
    return {'rowsReturned':len(rows),'eligible':counts['eligible'],'rejectedIdentity':counts['rejectedIdentity'],
            'rejectedDate':counts['rejectedDate'],'byBangkokDate':{k:format_day(v) for k,v in sorted(by_date.items())},
            'hasNextPage':payload.get('hasNextPage') if type(payload.get('hasNextPage')) is bool else None,
            'requestedDates':[first.isoformat(),last.isoformat()],'scope':'one_page; score_syntax_only; historical_prices_not_fresh',
            'canonicalCoveragePct':None}

def rank_date(value,t):
    try:
        if not isinstance(value,str):return None
        day=dt.date.fromisoformat(value) if len(value)==10 else stamp(value.replace('Z','+00:00')).date()
        return day if day<=t.date() else None
    except (ValueError,TypeError,AttributeError):return None

def rank_points(row,group):
    keys=('pts',) if group=='doubles' else ('rankingPoints','point')
    values=[P['nonnegative'](row[k]) for k in keys if k in row and row[k] is not None]
    return values[0] if values and None not in values and len(set(values))==1 else None

def ranking_summary(payload,path,params,t):
    rows=payload.get('data')
    if not isinstance(rows,list):raise ValueError('missing ranking array')
    parts=path.split('/')
    if len(parts)!=6 or parts[3] not in ('atp','wta') or parts[4]!='ranking' or parts[5] not in ('singles','doubles'):
        raise ValueError('invalid ranking route')
    tour,group=parts[3],parts[5]
    requested=params.get('pageNo',1)
    if P['ident'](payload.get('pageNo',payload.get('page')))!=requested:
        raise ValueError('ranking page mismatch')
    cutoff=t.date()
    if group=='singles':
        cutoff=dt.date.fromisoformat(params['filter'].split(':',1)[1])
    candidates=[];counts=Counter()
    for row in rows:
        if not isinstance(row,dict):continue
        player=P['obj'](row.get('player'))
        pid,pos=P['ident'](player.get('id')),P['ident'](row.get('position'))
        d=rank_date(row.get('date'),t)
        # Doubles may omit the ranking date; record it as unknown,
        # never synthesize a list date from retrieval time.
        if not pid or not pos or (group=='singles' and (not d or d>cutoff)):continue
        candidates.append((pid,pos,d,row))
    ids=Counter(x[0] for x in candidates)
    ranks=set();dates=Counter();valid=0
    for pid,pos,d,row in candidates:
        if ids[pid]!=1:continue
        valid+=1
        if pos<=1800:ranks.add(pos)
        if d:dates[d.isoformat()]+=1
        player=P['obj'](row.get('player'))
        for key,value in [('name',player.get('name')),('country',player.get('countryAcr'))]:
            if isinstance(value,str) and value.strip() and (key!='country' or re.fullmatch('[A-Z]{3}',value)):counts[key]+=1
        if rank_points(row,group) is not None:counts['points']+=1
        if d:counts['rankingDate']+=1
    fields=('name','country','points','rankingDate')
    return {'tour':tour,'group':group,'requestedPage':requested,'rowsReturned':len(rows),'validPlayerRows':valid,
            'rejectedRows':len(rows)-valid,'rankingDates':dict(dates),'rankPositionsWithin1800':len(ranks),
            'lowestPosition':min(ranks) if ranks else None,'highestPosition':max(ranks) if ranks else None,
            'fieldsPresent':{k:counts[k] for k in fields},'fieldsMissing':{k:valid-counts[k] for k in fields},
            'hasNextPage':payload.get('hasNextPage') if type(payload.get('hasNextPage')) is bool else None,
            'scope':'one_page_only; ties_possible; not_combined_across_list_dates','canonicalCoveragePct':None}

def ranking_history_summary(payload,pid,t):
    if P['ident'](P['obj'](payload.get('player')).get('id'))!=pid or not isinstance(payload.get('history'),list):
        raise ValueError('history identity or schema mismatch')
    candidates=[]
    for row in payload['history']:
        if not isinstance(row,dict):continue
        d=rank_date(row.get('date'),t)
        pos=P['ident'](row.get('position'))
        if d and pos:candidates.append((d,pos))
    dates=Counter(d for d,_ in candidates)
    valid=[(d,pos) for d,pos in candidates if dates[d]==1]
    # One actual latest observation per month, no interpolation.
    monthly={}
    for d,pos in sorted(valid):
        monthly[d.strftime('%Y-%m')]=(d,pos)
    return {'rowsReturned':len(payload['history']),'uniqueDatedSnapshots':len(valid),
            'rejectedRows':len(payload['history'])-len(valid),'monthsObserved':len(monthly),
            'firstDate':min(d for d,_ in valid).isoformat() if valid else None,
            'lastDate':max(d for d,_ in valid).isoformat() if valid else None,
            'scope':'observed_dates_only; no_forward_fill','canonicalCoveragePct':None}

def summarize(kind,payload,t):
    if not isinstance(payload,dict) or payload.get('error') or payload.get('success') is False:
        raise ValueError('unexpected response')
    if kind=='upcoming':
        day=t.astimezone(ZoneInfo('Asia/Bangkok')).date()
        return P['summarize'](payload,day)
    if kind in ('results','rankings','calendar'):
        rows=payload.get('data')
        if not isinstance(rows,list):
            raise ValueError('missing data array')
        return {'rowsReturned':len(rows),'hasNextPage':payload.get('hasNextPage') if type(payload.get('hasNextPage')) is bool else None}
    if kind=='live':
        ids=live_ids(payload)
        return {'rowsReturned':len(payload['results']),'uniqueInPlayIds':len(ids)}
    if kind=='live_odds':
        groups=payload.get('result')
        if not isinstance(groups,dict):
            raise ValueError('invalid odds response')
        # Count stored pairs only, without mapping them into canonical A/B.
        pairs=fresh=0
        for books in groups.values():
            if not isinstance(books,dict):continue
            for row in books.values():
                if not isinstance(row,dict) or row.get('oddType')!='inplay' or not all(P['price'](row.get(k)) for k in ('od1','od2')):continue
                pairs+=1
                try:
                    if isinstance(row.get('addTime'),bool):continue
                    seconds=float(row.get('addTime'))
                    age=t.timestamp()-seconds
                    if 0<=age<=3600:fresh+=1
                except (TypeError,ValueError,OverflowError):pass
        return {'storedInPlayPairs':pairs,'timestampWithin60Minutes':fresh,'canonicalCoveragePct':None}
    raise ValueError('unknown endpoint family')

def finish(report):
    save_json(REPORT/'summary.json',report)
    print(json.dumps(report))

def activation_reason(key,hard_limit,automatic,manual):
    if not key:return 'missing_key'
    if hard_limit!='true':return 'free_hard_limit_not_confirmed'
    if not manual and automatic!='true':return 'hourly_automation_not_approved'
    return None

def readiness_quota(ledger,t):
    # A read-only local snapshot, never a reservation or provider balance.
    if ledger is None:
        return {'state':'not_initialized','remaining24h':None,'remainingHour':None,'blockedUntil':None}
    try:
        _,q=quota_state(ledger,t)
    except (KeyError,ValueError,TypeError,AttributeError,OverflowError):
        return {'state':'invalid','remaining24h':None,'remainingHour':None,'blockedUntil':None}
    return {'state':'backoff' if q['blockedUntil'] else 'available' if q['remaining24h'] and q['remainingHour'] else 'exhausted',**q}

def main():
    report={'attemptedAt':now().isoformat(),'reserved':0,'requests':0,'endpoints':[],
            'publicationReady':False,'status':'disabled'}
    lifecycle=runpy.run_path(str(ROOT/'scripts/api-lifecycle.py'))
    env,accounts=lifecycle['apply'](os.environ,now())
    key=env.get('TENNIS_API_FREE_KEY')
    account=next(a for a in accounts if a['id']=='tennis_rapidapi')
    if not account['automaticRequestsAllowed']:
        report['reason']=account['state']
        finish(report);return
    manual=os.environ.get('TENNIS_API_MANUAL')=='true'
    report['mode']='manual' if manual else 'hourly'
    report['limits']={'rolling24h':CAP,'rollingHour':HOURLY}
    reason=activation_reason(key,os.environ.get('TENNIS_API_FREE_HARD_LIMIT_CONFIRMED'),
                             os.environ.get('TENNIS_API_FREE_AUTOMATION_APPROVED'),manual)
    if reason:
        report['reason']=reason
        finish(report);return
    if os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise RuntimeError('main workflow only')
    t=now()
    try:
        tasks=plan(t,manual)
        n,before,after=reserve_remote(ROOT,t,len(tasks))
        report['localQuotaBefore']=before
        if not n:
            report['status']='no_safe_quota_slot'
            report['reason']='provider_backoff' if report['localQuotaBefore']['blockedUntil'] else 'local_rolling_limit'
            finish(report);return
        # Spend all reserved slots even if a request fails or the run is cancelled.
        report['reserved']=n
        report['localQuotaAfter']=after
    except Exception as exc:
        report['status']='failed'
        report['reason']='reservation_failed_no_requests'
        report['errorType']=type(exc).__name__
        finish(report)
        raise SystemExit(1)
    first_payload={};first_params={};blocked=False
    for i,(kind,path,params) in enumerate(tasks[:n]):
        if now()-t>dt.timedelta(minutes=5):break
        q=None
        try:
            if i:kind,path,params=choose_followup((kind,path,params),first_payload,first_params,t)
            if i:time.sleep(1)
            report['requests']+=1
            data,q=get(path,params,key)
            if not sufficient(q):
                blocked=True
                report['stopReason']='low_or_unconfirmed_provider_quota'
            if kind=='prematch_odds':evidence=prematch_summary(data,path.split('/')[-2])
            elif kind=='player_profile':evidence=profile_summary(data,int(path.rsplit('/',1)[-1]))
            elif kind=='point_by_point':evidence=pbp_summary(data,'-'.join(path.split('/')[-4:]))
            elif kind=='odds_history':evidence=history_summary(data,int(path.rsplit('/',1)[-1]),now())
            elif kind=='live_statistics':evidence=live_statistics_summary(data,first_payload,int(path.rsplit('/',1)[-1]))
            elif kind=='upcoming':evidence=upcoming_summary(data,now(),params)
            elif kind=='results':evidence=results_summary(data,path)
            elif kind=='rankings':evidence=ranking_summary(data,path,params,now())
            elif kind=='calendar':evidence=calendar_summary(data,path,params)
            elif kind=='ranking_history':evidence=ranking_history_summary(data,int(path.split('/')[-2]),now())
            else:evidence=summarize(kind,data,now())
            report['endpoints'].append({'family':kind,'status':'observed','quota':q,**evidence})
            if i==0:first_payload,first_params=data,params
            if os.environ.get('TENNIS_API_PRIVATE_STORAGE_APPROVED')=='true':
                save_json(REPORT/('response-'+str(i)+'.json'),{'family':kind,'endpoint':path,'params':params,'retrievedAt':now().isoformat(),'payload':data})
            if blocked:break
        except ResponseProblem as e:
            report['endpoints'].append({'family':kind,'status':'failed','errorType':type(e).__name__,'quota':e.quota})
            blocked=not sufficient(e.quota)
            if blocked:report['stopReason']='low_or_unconfirmed_provider_quota'
            break
        except urllib.error.HTTPError as e:
            report['endpoints'].append({'family':kind,'status':'failed','httpStatus':e.code})
            blocked=e.code in (401,402,403,429)
            if blocked:report['stopReason']='provider_access_or_billing_warning'
            break
        except Exception as e:
            report['endpoints'].append({'family':kind,'status':'failed','errorType':type(e).__name__,**({'quota':q} if q is not None else {})})
            break
    observed=sum(x['status']=='observed' for x in report['endpoints'])
    report['status']='observed' if observed==n else 'partial' if observed else 'failed'
    report['unusedReserved']=n-report['requests']
    if blocked:
        # Conservative hold if actual provider allowance cannot be verified.
        try:pause_remote(ROOT,now()+dt.timedelta(hours=24))
        except Exception:report['backoffPersistence']='failed; hard-limit confirmation remains mandatory'
    finish(report)
    if report['status']=='failed' or report.get('backoffPersistence'):raise SystemExit(1)

def self_test():
    t=dt.datetime(2026,12,1,8,tzinfo=UTC)
    ledger={'version':1,'reservations':[]}
    assert readiness_quota(None,t)['state']=='not_initialized'
    assert readiness_quota({},t)['state']=='invalid'
    assert readiness_quota(ledger,t)['remaining24h']==CAP
    assert readiness_quota(ledger,t)['remainingHour']==HOURLY
    assert ledger=={'version':1,'reservations':[]}
    assert readiness_quota({'version':1,'reservations':[],'blockedUntil':(t+dt.timedelta(hours=1)).isoformat()},t)['state']=='backoff'
    assert reserve_slots(ledger,t,2)==2
    assert readiness_quota(ledger,t)['state']=='exhausted'
    assert reserve_slots(ledger,t,2)==0
    assert reserve_slots(ledger,t+dt.timedelta(minutes=59),2)==0
    assert reserve_slots(ledger,t+dt.timedelta(hours=1),2)==2
    full={'version':1,'reservations':[{'at':(t-dt.timedelta(hours=i,minutes=1)).isoformat(),'count':2} for i in range(24)]}
    assert reserve_slots(full,t,2)==0
    assert reserve_slots(full,t+dt.timedelta(hours=1),2)==2
    assert reserve_slots({'version':1,'reservations':[],'blockedUntil':(t+dt.timedelta(hours=1)).isoformat()},t,2)==0
    # Real local bare remote: a stale checkout cannot erase another reservation
    # or unrelated commits, and a dirty working tree never enters the ledger commit.
    with tempfile.TemporaryDirectory(prefix='tennis-quota-test-') as tmp:
        root=pathlib.Path(tmp);remote=root/'remote.git';a=root/'a';b=root/'b'
        def g(where,*args):
            return subprocess.check_output(['git',*args],cwd=where,text=True,stderr=subprocess.PIPE).strip()
        g(root,'init','--bare','--initial-branch=main',str(remote))
        g(root,'clone',str(remote),str(a))
        for where in (a,):
            g(where,'config','user.name','Test');g(where,'config','user.email','test@example.invalid')
        (a/'base.txt').write_text('original')
        g(a,'add','base.txt');g(a,'commit','-m','initial');g(a,'push','origin','main')
        g(root,'clone',str(remote),str(b))
        g(b,'config','user.name','Test');g(b,'config','user.email','test@example.invalid')
        (b/'other.txt').write_text('independent update')
        g(b,'add','other.txt');g(b,'commit','-m','independent');g(b,'push','origin','main')
        (a/'base.txt').write_text('dirty local')
        local=g(a,'rev-parse','HEAD')
        n,before,after=reserve_remote(a,t,2,clock=lambda:t)
        assert n==2 and before['remainingHour']==2 and after['remainingHour']==0
        assert reserve_remote(b,t,2,clock=lambda:t)[0]==0
        assert g(a,'rev-parse','HEAD')==local and (a/'base.txt').read_text()=='dirty local'
        g(b,'fetch','origin','main')
        assert g(b,'show','FETCH_HEAD:other.txt')=='independent update'
        assert g(b,'show','FETCH_HEAD:base.txt')=='original'
        later=t+dt.timedelta(hours=1)
        assert reserve_remote(b,later,2,clock=lambda:later)[0]==2
        until=later+dt.timedelta(hours=24)
        assert pause_remote(a,until,clock=lambda:later)==until.isoformat()
        assert pause_remote(b,later+dt.timedelta(hours=2),clock=lambda:later)==until.isoformat()
        assert reserve_remote(b,later+dt.timedelta(hours=2),2,clock=lambda:later+dt.timedelta(hours=2))[0]==0
        g(a,'fetch','origin','main')
        saved=json.loads(g(a,'show','FETCH_HEAD:data/tennis-rapidapi-free-quota.json'))
        assert sum(r['count'] for r in saved['reservations'])==4 and saved['blockedUntil']==until.isoformat()
        try:reserve_remote(a,t,2,clock=lambda:t+dt.timedelta(minutes=2))
        except RuntimeError:pass
        else:raise AssertionError('expired reservation accepted')
    assert len(plan(t))==2 and len(plan(t,True))==1
    families={k for d in range(3) for h in range(24) for k,_,_ in plan(t.replace(hour=h)+dt.timedelta(days=d))}
    assert families=={'upcoming','results','rankings','live','live_odds','prematch_odds','player_profile','calendar'}
    assert all(plan(t.replace(hour=h))[0][2].get('page',1)==1 for h in range(24))

    # A planned daily calendar opportunity does not depend on live match availability.
    days=[dt.datetime(2026,12,1,7,tzinfo=UTC)+dt.timedelta(days=i) for i in range(4)]
    tasks=[plan(d)[1] for d in days]
    assert all(k=='calendar' for k,_,_ in tasks)
    assert {(p.split('/')[3],int(p.rsplit('/',1)[-1])) for _,p,_ in tasks}=={('atp',2026),('wta',2026),('atp',2027),('wta',2027)}
    for day in days:
        assert sum(len(plan(day.replace(hour=h))) for h in range(24))==48
    for _,path,params in tasks:
        assert dt.date.fromisoformat(params['since']).year==int(path.rsplit('/',1)[-1])
        s=calendar_summary({'data':[{}],'pageNo':1,'total':5,'hasNextPage':True},path,params)
        assert s['requestedSeason']==int(path.rsplit('/',1)[-1]) and s['rowsReturned']==1
        assert s['providerTotal']==5 and s['hasNextPage'] is True and s['canonicalCoveragePct'] is None
        assert not calendar_summary({'data':[]},path,params)['reportedPageConfirmed']
        try:calendar_summary({'data':[],'pageNo':2},path,params)
        except ValueError:pass
        else:raise AssertionError('wrong calendar page accepted')
    for i in range(4):
        jan=dt.datetime(2027,1,1,7,tzinfo=UTC)+dt.timedelta(days=i)
        assert plan(jan)[1][1].endswith('/2027')
    print('PASS calendar four-day season rotation, unchanged 48-call plan, year rollover and response scope')

    assert not sufficient({}) and not sufficient({'x-ratelimit-requests-remaining':2,'x-rate-limit-rapid-free-plans-hard-limit-remaining':200})
    assert sufficient({'x-ratelimit-requests-remaining':10,'x-rate-limit-rapid-free-plans-hard-limit-remaining':200})
    ev={'id':'42','tourType':'atp','status':'InPlay','matchKey':'1-2-3-4'}
    assert live_ids({'success':True,'results':[ev]})==[42]
    assert live_ids({'success':True,'results':[ev,ev]})==[]
    assert live_ids({'success':True,'results':[{**ev,'matchKey':None,'matchId':'1-2-3-4'}]})==[]
    quote={'od1':'1.9','od2':'2.0','oddType':'inplay','addTime':str(int(t.timestamp())-60)}
    payload={'success':True,'result':{'Full Time Result':{'Book A':quote,'Book B':{**quote,'addTime':str(int(t.timestamp())-7200)},'Book C':{**quote,'oddType':'pre'}}}}
    assert summarize('live_odds',payload,t)=={'storedInPlayPairs':2,'timestampWithin60Minutes':1,'canonicalCoveragePct':None}
    assert summarize('results',{'data':[],'hasNextPage':False},t)=={'rowsReturned':0,'hasNextPage':False}
    o={'id1_o':'2','id2_o':'1','id_t_o':'3','id_r_o':4,'id_b_o':'1','bookmaker':'Marathonbet','k1':2,'k2':1.8,'total':22.5,'totalUnit':'games','ktb':1.9,'ktm':1.9,'f1':-2.5,'f2':2.5,'handicapUnit':'games','kf1':1.9,'kf2':1.9}
    pm=prematch_summary({'odds':[o,{**o,'id_t_o':'9'}]},'1-2-3-4')
    assert pm['verifiedBookmakerRows']==1 and pm['gamesTotalPairs']==1 and pm['gamesHandicapPairs']==1
    assert 'setsTotalPairs' not in pm and not pm['quoteTimestampVerified']
    assert choose_followup(('live_odds',None,{}),{'success':True,'results':[]},{},t)[0]=='upcoming'
    assert choose_followup(('live_odds',None,{}),{'success':True,'results':[]},{},t.replace(hour=12))[0]=='calendar'
    assert profile_summary({'data':{'id':12,'height':180,'currentRank':2}},12)['fieldsPresent']['height']
    assert profile_summary({},12)=={'found':False}
    try:profile_summary({'data':{'id':99}},12)
    except ValueError:pass
    else:raise AssertionError('wrong player accepted')
    pb={'success':True,'meta':{'matchKey':'1-2-3-4','player1':{'id':1},'player2':{'id':2}},'result':{'sets':[{'games':[{'fifteens_content':'15:0'},{'fifteens_content':''}]}]}}
    assert pbp_summary(pb,'1-2-3-4')['gamesWithPointSequence']==1
    try:pbp_summary(pb,'2-1-3-4')
    except ValueError:pass
    else:raise AssertionError('wrong match accepted')
    hist={'success':True,'meta':{'eventId':42},'result':{'Book A':{'Full Time Result':[quote,quote,{**quote,'addTime':str(int(t.timestamp())+5)}]}}}
    assert history_summary(hist,42,t)=={'uniqueTimestampedPairs':1,'preMatchPairs':0,'inPlayPairs':1,'timestampWithin60Minutes':1,'canonicalCoveragePct':None}
    try:history_summary(hist,43,t)
    except ValueError:pass
    else:raise AssertionError('wrong live event accepted')
    row={'matchId':5,'type':'atp','date':'2026-12-01T18:00:00Z','player1':{'id':1},'player2':{'id':2},'tournament':{'id':3,'rankId':0}}
    p={'group':'singles','dateFrom':'2026-11-30','dateTo':'2026-12-02'}
    report=upcoming_summary({'matches':[row]},t,p)
    assert report['eligible']==0
    assert report['byBangkokDate']['2026-12-02']['eligible']==1
    assert report['byBangkokDate']['2026-12-02']['byTournamentLevel']=={'0':1}
    assert report['byBangkokDate']['2026-12-03']['fieldCoveragePct']['country'] is None
    result_path=PREFIX+'atp/results/2026-11-30/2026-12-01'
    finished={'player1Id':1,'player2Id':2,'tournamentId':3,'roundId':4,'matchId':999,
              'player1':{'id':1},'player2':{'id':2},'tournament':{'id':3,'name':'Test','rankId':0,'courtId':1,'countryAcr':'THA'},
              'date':'2026-11-30T18:00:00Z','result_type':'completed','result':'6-4 7-6(4)','match_winner':1,'odd1':1.9,'odd2':2.0}
    rr=results_summary({'data':[finished]},result_path)
    assert rr['eligible']==1 and rr['byBangkokDate']['2026-12-01']['fieldsPresent']['normalScore']==1
    assert rr['byBangkokDate']['2026-12-01']['fieldsPresent']['level']==1
    assert rr['byBangkokDate']['2026-12-01']['fieldsPresent']['historicalMoneylinePair']==1
    assert results_summary({'data':[finished,{**finished,'matchId':1000}]},result_path)['rejectedIdentity']==2
    assert results_summary({'data':[{**finished,'date':'2026-12-02T00:00:00Z'}]},result_path)['rejectedDate']==1
    wo=results_summary({'data':[{**finished,'result_type':'walkover','result':'w/o'}]},result_path)['byBangkokDate']['2026-12-01']
    assert wo['normalScoreEligible']==0 and wo['fieldsMissing']['normalScore']==0 and wo['nonNormalResults']['walkover']==1
    assert results_summary({'data':[{**finished,'match_winner':2}]},result_path)['byBangkokDate']['2026-12-01']['fieldsMissing']['winner']==1
    assert all(len(plan(t.replace(hour=h))[1][1].split('/'))==7 for h in range(1,24,4))
    rp={'pageNo':1,'filter':'RankingDate:2026-11-30'}
    ranked={'position':1,'date':'2026-11-30T00:00:00Z','rankingPoints':500,'point':500,'player':{'id':7,'name':'Test','countryAcr':'THA'}}
    rk=ranking_summary({'data':[ranked],'pageNo':1},PREFIX+'atp/ranking/singles',rp,t)
    assert rk['validPlayerRows']==1 and rk['rankPositionsWithin1800']==1 and rk['fieldsPresent']['points']==1
    assert ranking_summary({'data':[ranked,ranked],'pageNo':1},PREFIX+'atp/ranking/singles',rp,t)['validPlayerRows']==0
    assert ranking_summary({'data':[{**ranked,'point':501}],'pageNo':1},PREFIX+'atp/ranking/singles',rp,t)['fieldsMissing']['points']==1
    assert ranking_summary({'data':[{**ranked,'date':'2026-12-02'}],'pageNo':1},PREFIX+'atp/ranking/singles',rp,t)['validPlayerRows']==0
    double=ranking_summary({'data':[{'position':1,'pts':300,'player':{'id':8}}],'pageNo':1},PREFIX+'wta/ranking/doubles',{'pageNo':1},t)
    assert double['validPlayerRows']==1 and double['fieldsMissing']['rankingDate']==1
    hist=ranking_history_summary({'player':{'id':7},'history':[{'date':'2026-10-01','position':12},{'date':'2026-10-08','position':11},{'date':'2026-11-01','position':10}]},7,t)
    assert hist['monthsObserved']==2 and hist['uniqueDatedSnapshots']==3
    try:ranking_history_summary({'player':{'id':9},'history':[]},7,t)
    except ValueError:pass
    else:raise AssertionError('wrong ranking player')
    for tour in ('atp','wta'):
        pages={task[2]['pageNo'] for d in range(7) for h in range(2,24,4) for task in plan(t.replace(hour=h)+dt.timedelta(days=d)) if task[1]==PREFIX+tour+'/ranking/singles'}
        assert pages=={1,2,3,4}
    assert activation_reason('',None,None,False)=='missing_key'
    assert activation_reason('test',None,'true',False)=='free_hard_limit_not_confirmed'
    assert activation_reason('test','true',None,False)=='hourly_automation_not_approved'
    assert activation_reason('test','true',None,True) is None
    ql={'version':1,'reservations':[]}
    assert reserve_slots(ql,t,2)==2
    st=quota_state(ql,t)[1]
    assert st['remaining24h']==46 and st['remainingHour']==0
    assert quota_state(ql,t+dt.timedelta(hours=24))[1]['remaining24h']==48
    assert quota_state({'version':1,'reservations':[],'blockedUntil':(t+dt.timedelta(hours=2)).isoformat()},t)[1]['blockedUntil']
    assert ResponseProblem('invalid JSON',{}).quota=={}
    audit_day=dt.date(2026,12,1)
    src={'matchId':5,'type':'atp','date':'2026-12-01T03:00:00Z',
         'player1':{'id':1,'name':'John Example','odd':1.8,'oddBookmaker':'Marathonbet'},
         'player2':{'id':2,'name':'Mark Sample','odd':2.0,'oddBookmaker':'Marathonbet'},
         'tournament':{'id':3,'name':'Test Open','country':'THA','court':{'name':'Hard'}},
         'round':{'name':'Round 1'}}
    match=['te-1','10:00','event','p2','p1','scheduled',None,'',[None,None],None,'singles','Thailand','2026-12-01',[],[],'men',{'freshPrices':[None,None]}]
    doc={'date':audit_day.isoformat(),'matches':[match],'players':{'p1':{'name':'John Example'},'p2':{'name':'Mark Sample'}},'events':{'event':{'title':'Test Open'}}}
    rr=match_audit(doc,{'matches':[src]},audit_day)
    assert rr['exactReviewCandidates']==1 and rr['candidateProviderFieldsPresent']['listingAB']==1 and rr['verifiedImportCount']==0
    assert match_audit(doc,{'matches':[src,src]},audit_day)['ambiguousProviderRows']==1
    assert match_audit(doc,{'matches':[src,{**src,'matchId':'005','date':'2026-12-02T03:00:00Z'}]},audit_day)['ambiguousProviderRows']==1
    invalid=match.copy();invalid[11]='source-date-unknown-time'
    assert match_audit({**doc,'matches':[invalid]},{'matches':[src]},audit_day)['canonicalInsufficientIdentity']==1
    invalid=match.copy();invalid[12]='2026-12-02'
    assert match_audit({**doc,'matches':[invalid]},{'matches':[src]},audit_day)['canonicalInsufficientIdentity']==1
    conflicting=match.copy();conflicting[5]='completed'
    assert match_audit({**doc,'matches':[match,conflicting]},{'matches':[src]},audit_day)['ambiguousCanonicalRows']==1
    assert match_audit({**doc,'matches':[match,match]}, {'matches':[src]},audit_day)['ambiguousCanonicalRows']==2
    assert match_audit(doc,{'matches':[{**src,'date':'2026-12-01T03:01:00Z'}]},audit_day)['noExactCandidate']==1
    assert match_audit({**doc,'players':{**doc['players'],'p1':{'name':'Example J.'}}},{'matches':[src]},audit_day)['canonicalInsufficientIdentity']==1
    live_source={'results':[{'id':42,'player1':{'name':'John Example'},'player2':{'name':'Mark Sample'}}]}
    metric={'player1':{'value':0},'player2':{'value':5}}
    stat={'success':True,'player1':{'name':'John Example'},'player2':{'name':'Mark Sample'},'statistics':{'ALL':{'service':{'aces':metric,'doubleFaults':{'player1':{'value':True},'player2':{'value':2}}}},'1ST':{'service':{'aces':metric}}}}
    st=live_statistics_summary(stat,live_source,42)
    assert st['periodsReturned']==2 and st['periods']['ALL']['fieldsPresent']==1
    assert st['periods']['ALL']['availability']['service.aces']
    assert not stat_pair({'player1':{'value':5,'total':3},'player2':{'value':0}})
    try:live_statistics_summary({**stat,'player2':{'name':'Wrong Player'}},live_source,42)
    except ValueError:pass
    else:raise AssertionError('wrong stats participant')
    print('PASS free Tennis API collector quota, adaptive follow-up, date coverage and identity checks')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:self_test()
    else:main()
