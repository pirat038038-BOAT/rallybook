"""Archive verified opening/closing quotes and provider timestamp histories separately.
Docs: https://oddspapi.io/en/docs/get-historical-odds
"""
from collections import Counter,defaultdict
from datetime import datetime,timedelta,timezone
import gzip,json,os,re,runpy,time,unicodedata
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler,Request,build_opener
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[1]
UTC=timezone.utc
SPORTS={'mma':20,'boxing':21,'handball':22,'snooker':24,'rugby':26,'cricket':27,'futsal':29,'chess':84}
DOCS='https://oddspapi.io/en/docs/get-historical-odds'
LEDGER='data/extra-odds-cursor.json'
# v4 self-service slug, with 30s delay. The unqualified name is B2B-only.
BOOKS=('bet365','pinnacle+30','1xbet')
def instant(v):
    if not isinstance(v,str) or 'T' not in v:raise ValueError('timestamp missing')
    dt=datetime.fromisoformat(v.replace('Z','+00:00'))
    if dt.tzinfo is None:raise ValueError('zone missing')
    return dt.astimezone(UTC)
def stamp(v):return v.astimezone(UTC).isoformat().replace('+00:00','Z')
def encode(o):return json.dumps(o,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def clean(v):return ''.join(c for c in unicodedata.normalize('NFKD',v.casefold()) if c.isalnum())
def fmt(m):return (m['provider'],m['book'],m['market'],m.get('line'),m['phase'],m.get('at'),m.get('tickAt'),tuple(m['prices']),m.get('marketId'))

def insert(m,q):
    history=m.get('quotes',[])
    if any(fmt(old)==fmt(q) for old in history):return False
    if q.get('at') and q['phase'] in ('open','close'):
        for old in history:
            if old.get('at') and fmt(old)[:5]==fmt(q)[:5]:return False
            if old.get('at') and fmt(old)[:4]==fmt(q)[:4] and old['phase'] in ('open','close'):
                if (instant(old['at'])<instant(q['at']) if q['phase']=='open' else instant(q['at'])<instant(old['at'])):return False
    m.setdefault('quotes',[]).append(q)
    return True

def boundaries(doc,records,validate,now):
    # Explicit publisher records must identify both sides in archive order.
    index={m['id']:m for m in doc['matches']}
    out=0
    if not isinstance(records,list) or len(records)>20000:raise ValueError('inbox size')
    for row in records:
        try:
            m=index[row['matchId']]
            if row['sport']!=doc['sport'] or row['a']!=m['a'] or row['b']!=m['b']:continue
            if row.get('date')!=m['date'] or row.get('start')!=m.get('start'):continue
            if not m.get('start') or m.get('timeBasis')=='event':continue
            if row['evidence']!='publisher_explicit' or row['phase'] not in ('open','close'):continue
            q={k:row[k] for k in ('provider','book','market','prices','phase','source','at','checkedAt')}
            if q['market'] in ('ah','ou'):q['line']=row['line']
            if instant(q['at'])>instant(m['start']) or '?' in q['source'] or '#' in q['source']:continue
            q['evidence']='publisher_explicit'
            validate(q,now)
            out+=insert(m,q)
        except (TypeError,KeyError,ValueError,AttributeError):continue
    return out

def selections(data):
    """Bind by outcome ID rather than relying on ordering."""
    dest=defaultdict(dict)
    for m in data:
        if m['sportId'] not in SPORTS.values() or m['playerProp'] is not False:continue
        if m.get('period') not in ('fulltime','result') or m.get('handicap') not in (0,None):continue
        mt=m['marketType'].lower()
        if mt not in ('1x2','moneyline','winner','match_winner','12','matchwinner','money_line'):continue
        sides={str(r['outcomeName']).lower():str(r['outcomeId']) for r in m['outcomes']}
        order=['1','x','2'] if mt=='1x2' else ['1','2']
        if set(sides)!=set(order) or len(m['outcomes'])!=len(order) or len(set(sides.values()))!=len(order):continue
        dest[str(m['sportId'])][str(m['marketId'])]=[sides[x] for x in order]
    return dict(dest)

def link(doc,fixtures):
    sport=doc['sport']
    idx=defaultdict(list)
    for m in doc['matches']:
        if m['status']!='completed' or not m.get('start') or m.get('timeBasis')=='event':continue
        idx[instant(m['start']),clean(m['a']),clean(m['b'])].append(m)
    pairs=[]
    for f in fixtures:
        try:
            if f['sportId']!=SPORTS[sport] or f['statusId']!=2 or f['hasOdds'] is not True:continue
            if not re.fullmatch(r'id[0-9]{4,25}',f['fixtureId']):continue
            a,b=clean(f['participant1Name']),clean(f['participant2Name'])
            t=instant(f['startTime'])
            forward,rev=idx[t,a,b],idx[t,b,a]
            if not a or not b or a==b or len(forward)+len(rev)!=1:continue
            cutoff=min(t,instant(f['trueStartTime'])) if f.get('trueStartTime') else t
            m=(forward or rev)[0]
            pairs.append([sport,m['id'],f['fixtureId'],bool(rev),stamp(cutoff),m['start'],m['a'],m['b']])
        except (KeyError,TypeError,AttributeError,ValueError):continue
    counts=Counter(p[1] for p in pairs)
    ids=Counter(p[2] for p in pairs)
    return [p for p in pairs if counts[p[1]]==ids[p[2]]==1]

def ticks(response,job,specs,now):
    """Keep only simultaneously active outcomes up to scheduled or true start.
    A suspension cannot establish a closing time. Preserve individual leg times.
    """
    sport,mid,fid,flip,cutoff,*_=job
    if response.get('fixtureId')!=fid:raise ValueError('fixture mismatch')
    for book,offer in response['bookmakers'].items():
        if book not in BOOKS:continue
        for market,order in specs.get(str(SPORTS[sport]),{}).items():
            outcomes=offer.get('markets',{}).get(market,{}).get('outcomes',{})
            if not all(s in outcomes for s in order):continue
            events={}
            for i,s in enumerate(order[::-1] if flip else order):
                for hit in outcomes[s]['players'].get('0',[]):
                    t=instant(hit['createdAt'])
                    if t>=instant(cutoff) or t>now:continue
                    if type(hit.get('active')) is not bool:raise ValueError('availability')
                    price=hit.get('price') if hit['active'] else None
                    if hit['active'] and (type(price) not in (int,float) or not 1<price<=10000):raise ValueError('price')
                    if events.setdefault(t,{}).setdefault(i,price)!=price:raise ValueError('ambiguous timestamp')
            values=[None]*len(order)
            dates=[None]*len(order)
            last=None
            for t,updates in sorted(events.items()):
                for i,p in updates.items():values[i]=p;dates[i]=stamp(t)
                if None in values:last=None;continue
                if last==values:continue
                last=values.copy()
                yield dict(provider='OddsPapi',book=book,market='1x2' if len(order)==3 else 'ha',
                           prices=last,phase='pre',source=DOCS,checkedAt=stamp(now),at=None,
                           tickAt=stamp(t),sideTimes=dates.copy(),fixtureId=fid,marketId=market)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def fetch(key,endpoint,params):
    # Never log URLs or exception data. v4 uses query authentication.
    url='https://api.oddspapi.io/v4/'+endpoint+'?'+urlencode(dict(params,apiKey=key))
    req=Request(url,headers={'Accept':'application/json','User-Agent':'Rallybook/1.0 (historical sports data)'})
    with build_opener(NoRedirect()).open(req,timeout=10) as res:
        if res.url!=url or res.status!=200:raise ValueError('request denied')
        body=res.read(14_000_001)
    if len(body)>14_000_000 or key.encode() in body:raise ValueError('unexpected response')
    return json.loads(body)

def allowed(env,now):
    key=env.get('ODDSPAPI_FREE_KEY','').strip()
    if env.get('ODDSPAPI_PUBLICATION_APPROVED')!='yes' or not re.fullmatch('[a-zA-Z0-9_-]{12,200}',key):return False
    return runpy.run_path(str(ROOT/'scripts/badminton-oddspapi-fixtures.py'))['allowed'](env,now)

def collect(state,get_doc,env,now,client=fetch,sleep=time.sleep):
    if not allowed(env,now):return
    if state.get('pauseUntil',0)>now.timestamp():return
    key=env['ODDSPAPI_FREE_KEY'].strip()
    def call(endpoint,**params):
        return client(key,endpoint,params)
    month=now.strftime('%Y-%m')
    if state.get('month')!=month:state.update(month=month,cost=0)
    slot=int(now.timestamp()/28800)
    queue=state.setdefault('pending',[])
    done=state.setdefault('done',[])
    start=time.monotonic()
    try:
        # One market catalog and at most 93 fixture calls in a 31-day month.
        if state.get('catalogMonth')!=month and state['cost']<95:
            state['cost']+=1
            specs=selections(call('markets',language='en'))
            if not specs:raise ValueError('empty mapping')
            state.update(catalogMonth=month,specs=specs)
            sleep(.7)
        if state.get('slot',-1)<slot and state['cost']<95 and len(queue)<650:
            covered=[s for s,n in SPORTS.items() if str(n) in state.get('specs',{})]
            if not covered:return
            n=state.get('turn',0)
            sport=covered[n%len(covered)]
            days=0
            if (n//len(covered))%2:
                blocks=max(1,(now.date()-datetime(2026,1,1).date()).days//8)
                days=8*(1+(n//(2*len(covered)))%blocks)
            end=now-timedelta(days=days)
            state.update(slot=slot,cost=state['cost']+1)
            fixtures=call('fixtures',sportId=SPORTS[sport],statusId=2,hasOdds='true',bookmakers=','.join(BOOKS),
                     **{'from':stamp(end-timedelta(days=9)),'to':stamp(end),'language':'en'})
            known=set(done)|{p[2] for p in queue}
            for p in link(get_doc(sport),fixtures):
                if p[2] not in known and len(queue)<1200:queue.append(p)
            state.update(turn=n+1)
        for i in range(min(10,len(queue))):
            if time.monotonic()-start>45:break
            job=queue[0]
            sport,mid,fid,_,_,kickoff,a,b=job
            doc=get_doc(sport)
            m=next((m for m in doc['matches'] if m['id']==mid),None)
            if not m or [m.get('start'),m['a'],m['b']]!=[kickoff,a,b] or m['status']!='completed':
                queue.pop(0);continue
            sleep(3.25)
            payload=call('historical-odds',fixtureId=fid,bookmakers=','.join(BOOKS))
            try:history=list(ticks(payload,job,state['specs'],now))
            except (ValueError,AttributeError,TypeError,KeyError,IndexError):
                # Isolate this fixture so a malformed payload cannot block other leagues.
                queue.append(queue.pop(0))
                break
            if len(history)>180:
                grouped=defaultdict(list)
                for q in history:grouped[q['book'],q['marketId']].append(q)
                history=[]
                for h in grouped.values():
                    keep=max(2,180//len(grouped))
                    for j in sorted({round(k*(len(h)-1)/(keep-1)) for k in range(keep)}):
                        history.append(dict(h[j],sampled=len(h)>keep))
            for q in history:insert(m,q)
            queue.pop(0)
            done.append(fid)
            del done[:-12000]
    except HTTPError as exc:
        retry=exc.headers.get('Retry-After','') if exc.headers else ''
        state['pauseUntil']=int(now.timestamp())+max(3600,int(retry) if retry.isdigit() else 0)
        if exc.code==404 and queue:queue.append(queue.pop(0))
        print('Historical provider paused',exc.code)
    except (ValueError,AttributeError,TypeError,KeyError,IndexError,OSError):
        state['pauseUntil']=int(now.timestamp())+3600
        print('Historical data unavailable; retaining published entries')

def refresh(read,center,env=None):
    env=os.environ if env is None else env
    docs={};before={};changes={}
    now=datetime.now(UTC)
    def get_doc(s):
        if s not in docs:
            raw=read('dist/'+center['path'](s))
            before[s]=raw;docs[s]=center['read'](raw,s)
        return docs[s]
    for s in center['IDS']:
        try:body=read('data/extra-odds-inbox/'+s+'.json')
        except FileNotFoundError:continue
        if len(body)>5_000_000:continue
        try:boundaries(get_doc(s),json.loads(body),center['check_quote'],now)
        except (ValueError,TypeError,KeyError):continue
    if allowed(env,now):
        try:prior=read(LEDGER)
        except FileNotFoundError:prior=b'{}'
        state=json.loads(prior)
        collect(state,get_doc,env,now)
        if encode(state)!=prior:changes[LEDGER]=encode(state)
    for s,doc in docs.items():
        if doc==json.loads(gzip.decompress(before[s])):continue
        after=gzip.compress(encode(doc),compresslevel=6,mtime=0)
        try:center['validate'](s,before[s],after)
        except ValueError:
            changes.pop(LEDGER,None)
            print('Retaining historical data for',s)
            continue
        changes['dist/'+center['path'](s)]=after
    return changes
