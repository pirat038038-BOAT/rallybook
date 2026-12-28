"""Unified series index. Bangkok dates. Never infer a result from kickoff time."""
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from urllib.parse import urlencode,urlsplit
import json,gzip,runpy,re

ROOT=Path(__file__).resolve().parents[1]
meeting=runpy.run_path(str(ROOT/'scripts/meeting-index.py'))
add_chess=meeting['add_chess']
consolidate=runpy.run_path(str(ROOT/'scripts/fixture-aliases.py'))['consolidate']
TZ=timezone(timedelta(hours=7))
CORE=('FB','BB','VB','BV','BS','IH','AF','TT')
EXTRA={"FS":"futsal","SN":"snooker","CH":"chess","MMA":"mma","BOX":"boxing","MT":"muaythai","HB":"handball","RG":"rugby","CR":"cricket"}
CODES=('FB','TN','BB','VB','BD','BV','BS','IH','AF','TT',*EXTRA)
STATES=('completed','scheduled','live','unconfirmed','postponed')
PHASES=('open','close','archive','pre','live','unknown')
CHECK_STATES=('ok','retained_prematch','failed','deferred','missing_response','no_price',
              'ambiguous_identity','conflicting_response','invalid_identity_or_market')

def instant(t):
    if isinstance(t,str):
        try:
            d=datetime.fromisoformat(t.replace('Z','+00:00'))
            if d.tzinfo:return d
        except ValueError:pass

def safe(v,local=False):
    if not isinstance(v,str) or not v or '\\' in v or any(ord(x)<32 for x in v):return
    try:
        u=urlsplit(v)
        if local:
            if v.startswith('/') and not v.startswith('//') and not u.netloc and not u.scheme:return v
        elif u.scheme=='https' and u.hostname and not u.username and not re.search(r'(?:api[_-]?key|token|secret|signature)=',u.query,re.I):return v
    except ValueError:pass

def state(r,now):
    status=r.get('status','unconfirmed')
    kick=instant(r.get('start'))
    if status=='live':
        seen=instant(r.get('matchCheckedAt') or r.get('checkedAt'))
        if seen and now-seen>timedelta(hours=4) or not seen and (not kick or now-kick>timedelta(hours=8)):return 'unconfirmed'
    if status=='scheduled':
        if kick and kick<=now or not kick and r['date']<str(now.astimezone(TZ).date()):return 'unconfirmed'
    return status if status in STATES else 'unconfirmed'

def extra(public,code,since):
    doc=json.load(gzip.open(public/'center-feeds'/('EX-'+EXTRA[code]+'.json.gz')))
    for m in doc['matches']:
        offers=[q for q in m.get('quotes',[]) if q['market'] in ('ha','1x2')]
        if m['status']=='cancelled' or not offers and m['date']<since:continue
        r=dict(id=m['id'],date=m['date'],a=m['a'],b=m['b'],country=m.get('country'),league=m['competition'],
               start=m.get('start'),status=m['status'],provider=m['provider'],matchProvider=m['provider'],source=m['source'],matchCheckedAt=m['checkedAt'],
               url='/sports-center.html?'+urlencode(dict(sport=code,day=m['date'],game=m['id'])))
        if m.get('priceCheck'):r['priceCheck']=m['priceCheck']
        if m.get('timeBasis')=='event':r['timeBasis']='event'
        if code=='CH':
            add_chess(r,m)
            if r.get('start'):r['timeBasis']='round'
        if m.get('score') and all(isinstance(v,(float,int,str)) for v in m['score']):r['score']=' - '.join(map(str,m['score']))
        if m.get('winner') in ('a','draw','b'):r['winner']=m['winner']
        if offers:
            order=['close','archive','pre','open','live'] if m['status']=='completed' else ['live','pre','open','archive','close']
            q=min(offers,key=lambda q:(order.index(q['phase']),-instant(q.get('at') or q.get('tickAt') or q['checkedAt']).timestamp()))
            r.update({k:q[k] for k in ('prices','book','provider','phase','at','tickAt','checkedAt','source') if q.get(k)})
        yield r


def upcoming_events(public,racket):
    for code in ('TN','BD'):
        for e in racket['events'](public,code):yield dict(e,code=code)
    path=ROOT/'data/primary-winner/calendar.json'
    if path.exists():yield from json.loads(path.read_text())
    beach=json.load(gzip.open(public/'center-feeds/BV.json.gz'))
    for key,x in beach.get('calendar',{}).items():
        if not x.get('start') or not x.get('end'):continue
        yield dict(code='BV',date=x['start'],end=x['end'],league=x.get('name') or key.replace('/',' · ').replace('-',' ').title(),
                   provider='Volleyball World',source='https://www.volleyballworld.com/beachvolleyball/competitions/'+key+'/schedule')
    chess=json.load(gzip.open(public/'center-feeds/EX-chess.json.gz'))
    for e in chess.get('futureTours',[]):yield dict(e,code='CH')

def racket_fixtures(public,code,racket):
    # Preserve the independent fixture observation before merge() chooses a quote.
    # Only the daily badminton adapter has structured price checks. Recover them
    # for the exact source row, never by names alone or for conflicting feeds.
    files=racket['files'](public,'sports-daily/badminton') if code=='BD' else {}
    current=None
    for r in racket['fixtures'](public,code):
        if r.get('checkedAt'):r['matchCheckedAt']=r['checkedAt']
        if r.get('provider'):r['matchProvider']=r['provider']
        day=r['date']
        if day in files:
            if day!=current:
                current,checks=day,{}
                doc=racket['read'](files[day])
                if isinstance(doc,dict) and doc.get('date')==day and doc.get('sport','badminton')=='badminton':
                    for m in doc.get('matches',[]):
                        if not isinstance(m,dict):continue
                        uid=str(m.get('id') or '')
                        if uid in checks or m.get('sourceConflicts') or m.get('historyIdentityReview'):
                            checks[uid]=None
                        else:checks[uid]=m
            m=checks.get(r['id'])
            if (m and m.get('priceCheck') and m.get('date',day)==day and m.get('sport','badminton')=='badminton'
                    and m.get('competition')==r['league'] and m.get('provider')
                    and all(m.get(k)==r.get(k) for k in ('provider','a','b','start'))):
                r['priceCheck']=m['priceCheck']
        yield r

def adapter(public,code,since,modules):
    if code in EXTRA:yield from extra(public,code,since)
    elif code in CORE:yield from modules['center']['records'](public,code)
    else:
        racket=modules['racket']
        yield from racket_fixtures(public,code,racket)
        yield from racket['rows'](public,code)

def compact(r,code,now):
    if not all(str(r.get(x) or '').strip() for x in ('id','league','a','b','date')) or r['a']==r['b']:return
    if r.get('status')=='cancelled':return
    try:date.fromisoformat(r['date'])
    except (TypeError,ValueError):return
    out={k:r[k] for k in ('id','date','a','b','league','country','provider','matchProvider','timeBasis','score','winner') if r.get(k)}
    if code=='CH':
        for k in ('aId','bId','elo'):
            if r.get(k):out[k]=r[k]
    out['code']=code
    out['id']=str(out['id'])
    if isinstance(out.get('score'),list):out['score']=' - '.join(map(str,out['score']))
    if safe(r.get('url'),True):out['url']=r['url']
    if safe(r.get('source')):out['source']=r['source']
    start=instant(r.get('start'))
    if start and str(start.astimezone(TZ).date())==r['date']:out['start']=r['start']
    for key in ('matchCheckedAt','checkedAt'):
        t=instant(r.get(key))
        if t and t<=now:out[key]=r[key]
    # A recorded attempt is not the time a usable quote was last observed.
    # Do not propagate raw request metadata, error strings or provider URLs.
    check=r.get('priceCheck')
    if isinstance(check,dict) and check.get('status') in CHECK_STATES:
        when=instant(check.get('checkedAt'))
        if when and when<=now:
            out['priceCheck']={'status':check['status'],'checkedAt':when.isoformat()}
        elif not check.get('checkedAt'):
            out['priceCheck']={'status':check['status']}
    out['status']=state(dict(out,status=r.get('status')),now)
    if out['status']!='completed':out.pop('winner',None)
    if out['status'] not in ('completed','live'):out.pop('score',None)
    p=r.get('prices')
    if isinstance(p,(list,tuple)) and len(p) in (2,3) and all(type(x) in (float,int) and 1<x<=10000 for x in p) and r.get('book'):
        out.update(prices=p,book=r['book'],phase=r['phase'] if r.get('phase') in PHASES else 'unknown')
        for k in ('at','tickAt'):
            t=instant(r.get(k))
            if t and t<=(instant(out.get('checkedAt')) or now) and not (out['phase'] in ('open','close') and start and t>start):out[k]=r[k]
    return out

def merge(a,b):
    if not a:return b
    if (a['a'],a['b'],a['date'])!=(b['a'],b['b'],b['date']):
        return a if a['status']=='completed' else b
    final=next((r for r in (a,b) if r['status']=='completed'),None)
    if a.get('prices') and b.get('prices'):
        price=max((a,b),key=lambda x:(x['phase']=='close',x.get('checkedAt','')))
    else:price=a if a.get('prices') else b
    result=dict(a,**b)
    if a.get('start') and b.get('start') and instant(a['start'])!=instant(b['start']):
        result.pop('priceCheck',None)
    # A quote can precede the result. Keep every quote field from one source.
    if price.get('prices'):
        for key in ('prices','at','tickAt','phase','book','source','checkedAt','provider'):
            result.pop(key,None)
            if price.get(key):result[key]=price[key]
    if final:
        result.update(status='completed')
        result.pop('score',None)
        result.pop('winner',None)
        for k in ('score','winner'):
            if final.get(k):result[k]=final[k]
    return result

def write(path,obj):
    raw=json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    data=gzip.compress(raw,compresslevel=5,mtime=0)
    if len(data)>22_000_000:raise ValueError('Oversize program data '+str(path))
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(data)


def build(public,now=None,codes=CODES):
    now=now or datetime.now(timezone.utc)
    today=now.astimezone(TZ).date()
    since=str(today-timedelta(days=14))
    modules={k:runpy.run_path(str(ROOT/'scripts'/(k+'-winner.py'))) for k in ('center','racket')}
    dest=public/'center/data/tour'
    schedule=[];stats={};events=[];seen=set()
    for code in codes:
        records={}
        for r in adapter(public,code,since,modules):
            row=compact(r,code,now)
            if not row:continue
            key=row['id']
            records[key]=merge(records.get(key),row)
        for duplicate in consolidate(code,records.values(),meeting['_CLUBS']):
            del records[duplicate]
        prices=[r for r in records.values() if r.get('prices')]
        prices.sort(key=lambda r:(r['date'],r.get('start',''),r['id']),reverse=True)
        recent=[r for r in records.values() if r['date']>=since]
        schedule.extend(recent)
        ahead=[r for r in recent if r['status']=='scheduled']
        stats[code]=dict(priced=len(prices),upcoming=len(ahead),pricedNext=sum(bool(r.get('prices')) for r in ahead),
                         last=max((m['date'] for m in ahead),default=None),live=sum(r['status']=='live' for r in recent),
                         tournaments=len({(r.get('country'),r['league']) for r in ahead}),
                         finished=sum(r['status']=='completed' for r in recent))
        write(dest/(code+'.json.gz'),dict(code=code,rows=prices))
        print('Tour',code,stats[code],flush=True)
        del records,prices
    for e in upcoming_events(public,modules['racket']):
        if not e.get('league') or not e.get('date') or e['code'] not in stats:continue
        end=e.get('end') or e['date']
        try:
            if date.fromisoformat(end)<today or date.fromisoformat(e['date'])>date.fromisoformat(end):continue
        except (ValueError,TypeError):continue
        source=safe(e.get('source')) or safe(e.get('url'))
        key=e['code'],e['date'],(source if e['code']=='BV' and source else (e['league'],e.get('country')))
        if key in seen:continue
        seen.add(key)
        events.append(dict(code=e['code'],league=e['league'],date=e['date'],end=end,country=e.get('country'),
                        source=source,url=safe(e.get('url'),True),provider=e.get('provider')))
    for code in stats:stats[code]['events']=sum(e['code']==code for e in events)
    schedule.sort(key=lambda r:(r['date'],r.get('start') or '~',r['code'],r['id']))
    write(dest/'schedule.json.gz',dict(rows=schedule,events=events))
    write(dest/'index.json.gz',dict(sports=stats,fromDay=since,built=now.isoformat(),schema=1))
    return stats
