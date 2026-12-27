"""Backfill verified archives at staging time, without changing provider-owned rows on disk."""
from collections import Counter,defaultdict
from datetime import date,datetime,timedelta
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode
import gzip,json,re,unicodedata

ROOT=Path(__file__).resolve().parents[1]/'data/season-gaps'
TV='TVEvents.org / Live2Sport LLC'
LINK='https://www.kaggle.com/datasets/nazarini/2026-global-multi-sport-results-odds-and-tv-rights'
FD='Football-Data.co.uk'
def grab(name,default=None):
    path=ROOT/name
    if default is not None and not path.exists():return default
    with (gzip.open(path) if name.endswith('.gz') else path.open('rb')) as f:return json.load(f)

@lru_cache(maxsize=60000)
def norm(x):
    return ''.join(c for c in unicodedata.normalize('NFKD',x.casefold()) if c.isalnum())

@lru_cache(maxsize=30000)
def when(day):
    return date.fromisoformat(day).toordinal()

def points(r):
    v=re.fullmatch(r'(\d+)\s*[-:]\s*(\d+)',r.get('score') or '')
    if v:return tuple(map(int,v.groups()))

def attach(r,price,provider,source,reverse=False):
    if not price or r.get('prices'):return 0
    book,phase,prices=price
    if r.get('provider'):r.setdefault('matchProvider',r['provider'])
    if r.get('checkedAt'):r.setdefault('matchCheckedAt',r['checkedAt'])
    for k in ('checkedAt','at','tickAt'):r.pop(k,None)
    r.update(prices=prices[::-1] if reverse else prices,book=book,phase=phase,source=source,provider=provider,addedPrice=True)
    return 1

def make(mid,day,start,a,b,x,y,provider,source):
    row=dict(id=mid,date=day,a=a,b=b,status='completed',score=f'{x} - {y}',
             winner='a' if x>y else 'b' if y>x else 'draw',provider=provider,source=source,imported=True)
    if start:row['start']=start
    else:row['dateBasis']='source'
    return row

def apply(code,meta,records,pending,now,api):
    # A registry alias is not a new division. Require an existing match or
    # at least one verified archive row before resolving a registry entry.
    base={k:v for k,v in grab('register.json').items() if v['code']==code}
    aliases=grab(code+'.json',{})
    reviewed=grab(code+'-more.json',[])
    divisions=defaultdict(list)
    seasons={}
    spans=defaultdict(list)
    templates={}
    native=set()
    counts=defaultdict(Counter)
    for uid,m in meta.items():
        div=m['division']
        divisions[div].append(uid)
        seasons[div,m['season']]=uid
        templates[div]=m
        native.add(div)
        if m['basis']!='year':
            dates=[r['date'] for r in records[uid]]
            spans[div].append((min(dates),max(dates),uid))
    def edition(div,label,ref='',basis='year'):
        if (div,label) in seasons:return seasons[div,label]
        uid=api['key'](div,basis,ref or label,label)
        meta[uid]=dict(templates[div],division=div,season=label,ref=ref,basis=basis,id=uid,imported=True)
        divisions[div].append(uid)
        seasons[div,label]=uid
        return uid
    def for_date(div,day):
        matches=[uid for low,high,uid in spans[div] if low<=day<=high]
        if len(matches)==1:return matches[0]
        return edition(div,day[:4])
    routes={};restrictions={}
    def map_keys(item,div):
        for pair in item.get('tv',[]):
            key=tuple(pair)
            if 'women' in item:restrictions[key]=item['women']
            if routes.setdefault(key,div)!=div:raise ValueError(f'Ambiguous league {key}')
    for item in reviewed:
        if item['division'] in native:map_keys(item,item['division'])
    resolved={}
    tokens={(m['country'].casefold(),m['league'].casefold(),m['gender'].casefold()):m['division'] for m in meta.values()}
    for ref,v in base.items():
        item=aliases.get(ref,{})
        exact=tokens.get((v['country'].casefold(),v['league'].casefold(),v['gender'].casefold()))
        div=exact or item.get('division')
        if div and div not in native:continue
        if not div and not item.get('tv'):continue
        if not div:
            div=code+'-'+ref
            if div in native:continue
            templates[div]=dict(v,competition=ref)
        map_keys(item,div)
        resolved[ref]=(div,'native' if exact else 'alias' if div in native else 'source')
    if code=='FB':
        fill_football(meta,records,seasons,edition,counts,api)
    tv_path='tv-'+code+'.json.gz'
    if (ROOT/tv_path).is_file():
        fill_tv(code,meta,records,routes,restrictions,for_date,counts,now,grab(tv_path))
    for uid in list(meta):
        if not records[uid]:
            del records[uid],meta[uid]
    active={m['division'] for m in meta.values()}
    linked={}
    for ref,(div,method) in resolved.items():
        if div not in active:continue
        linked[ref]=dict(base[ref],division=div,method=method,added=counts[div]['added'],
                         quotes=counts[div]['quotes'],note=aliases.get(ref,{}).get('note',''))
    pending[:]=[m for m in pending if m['ref'] not in linked]
    total=Counter()
    for stats in counts.values():total.update(stats)
    return list(linked.values()),dict(baseline=len(base),linked=len(linked),added=total['added'],
        quotes=total['quotes'],verified=total['verified'],withheld=total['withheld'],
        source=sum(l['method']=='source' for l in linked.values()),affected=sum(c['quotes']+c['added']+c['verified']>0 for c in counts.values()))


def fill_football(meta,records,seasons,edition,counts,api):
    by_day=defaultdict(list)
    aliases={'manunited':'manchesterunited','mancity':'manchestercity','tottenham':'tottenhamhotspur',
             'wolves':'wolverhamptonwanderers','leicester':'leicestercity','westham':'westhamunited',
             'newcastle':'newcastleunited','brighton':'brightonhovealbion','bournemouth':'afcbournemouth',
             'nottinghamforest':'nottmforest','westbrom':'westbromwichalbion'}
    def name(x):
        k=norm(x)
        return aliases.get(k,k)
    for uid,m in meta.items():
        div=m['division']
        if len(div)>6:continue
        for r in records[uid]:by_day[div,when(r['date'])].append((uid,r,name(r['a']),name(r['b'])))
    known={m['division'] for m in meta.values()}
    moved=set()
    for path in sorted(ROOT.glob('fd-????.json.gz')):
        year=int(path.name[3:7])
        label=f'{year}/{(year+1)%100:02d}'
        ref=f'{year%100:02d}{(year+1)%100:02d}'
        items=grab(path.name)
        sizes=Counter(row[0] for row in items)
        protected=set()
        for league,size in sizes.items():
            div='FB-'+league
            uid=seasons.get((div,label))
            if uid and len(records[uid])>=size*.75:protected.add(div)
        for league,day,utc,a,b,x,y,q,referee in items:
            div='FB-'+league
            if div not in known:continue
            source=f'https://www.football-data.co.uk/mmz4281/{ref}/{league}.csv'
            uid=edition(div,label,ref,'source')
            k=when(day)
            near=[z for d in (k,k-1,k+1) for z in by_day.get((div,d),[])]
            i,j=name(a),name(b)
            matches=[(u,r) for u,r,l,h in near if (l,h)==(i,j)]
            if len(matches)==1:
                u,r=matches[0]
                if points(r)==(x,y) and r['status']=='completed':
                    counts[div]['quotes']+=attach(r,q,FD,source)
                    if referee and not r.get('referee'):r['referee']=referee
                    if u!=uid and meta[u]['basis']=='year' and r['id'] not in moved:
                        records[u].remove(r);records[uid].append(r);moved.add(r['id'])
                else:counts[div]['withheld']+=1
                continue
            if div in protected or matches or any(i in (l,h) or j in (l,h) or points(r)==(x,y) for _,r,l,h in near):
                counts[div]['withheld']+=1
                continue
            row=make('fd-'+api['key'](league,day,a,b),day,utc,a,b,x,y,FD,source)
            if referee:row['referee']=referee
            counts[div]['quotes']+=attach(row,q,FD,source)
            counts[div]['added']+=1
            records[uid].append(row)


def fill_tv(code,meta,records,routes,restrictions,for_date,counts,now,items):
    pair=defaultdict(list)
    by_day=defaultdict(list)
    earliest=min((r[1] for r in items),default='9999')
    latest=max((r[1] for r in items),default='')
    ids=set()
    def register(div,r):
        ids.add(r['id'])
        if not earliest<=r['date']<=latest:return
        a,b=norm(r['a']),norm(r['b'])
        if not a or not b or a==b:return
        d=when(r['date'])
        pair[d,min(a,b),max(a,b)].append((div,r,a))
        by_day[div,d].append((a,b,r))
    for uid,m in meta.items():
        for r in records[uid]:register(m['division'],r)
    for mid,day,utc,country,league,a,b,x,y,prices in items:
        mid='tvevents-'+mid
        if mid in ids:continue
        rule=restrictions.get((country,league))
        if rule is not None and (a.endswith(' W')!=rule or b.endswith(' W')!=rule):continue
        div=routes.get((country,league))
        if code=='CR' and (not div or x==y or min(x,y)==0):continue
        left,right=norm(a),norm(b)
        if not left or not right or left==right:continue
        kick=datetime.fromisoformat(utc.replace('Z','+00:00'))
        if kick>now:continue
        d=when(day)
        same=pair.get((d,min(left,right),max(left,right)),[])
        candidates=[z for z in same if not div or z[0]==div]
        quote=['TVEvents · รวม','archive',prices] if prices else None
        if candidates:
            valid=[]
            for target,r,home in candidates:
                rev=home!=left
                seconds=None
                if r.get('start'):
                    seconds=abs((datetime.fromisoformat(r['start'].replace('Z','+00:00'))-kick).total_seconds())
                    if seconds>(10800 if div else 900):continue
                elif not div:continue
                if r['status']=='completed' and points(r)==((y,x) if rev else (x,y)):valid.append((target,r,rev))
                elif div and r['status']=='unconfirmed' and seconds is not None and seconds<=900:
                    valid.append((target,r,rev))
            if len(valid)==1:
                target,r,rev=valid[0]
                if r['status']=='unconfirmed':
                    l,h=(y,x) if rev else (x,y)
                    r.update(status='completed',score=f'{l} - {h}',winner='a' if l>h else 'b' if h>l else 'draw',
                             matchProvider=TV,resultSource=LINK)
                    counts[target]['verified']+=1
                counts[target]['quotes']+=attach(r,quote,TV,LINK,rev)
            elif div:counts[div]['withheld']+=1
            continue
        if not div:continue
        # The same league key at TVEvents can include promotion or exhibition games.
        if (code=='FB' and len(div)<=6 and div not in ('FB-FAC','FB-WC','FB-WWC')) or div in ('BB-NBA','BB-WNBA','BS-BSMLB','IH-IHNHL','AF-AFNFL'):
            counts[div]['withheld']+=1
            continue
        # Require a reviewed competition. Reject ambiguous same-day matches.
        if same or any(not r.get('imported') and (left in (i,j) or right in (i,j)
              or (k==d or code=='CR') and (points(r) in ((x,y),(y,x)) or r['status']!='completed'))
              for k in (d,d-1,d+1) for i,j,r in by_day.get((div,k),())):
            counts[div]['withheld']+=1
            continue
        uid=for_date(div,day)
        row=make(mid,day,utc,a,b,x,y,TV,LINK)
        counts[div]['quotes']+=attach(row,quote,TV,LINK)
        counts[div]['added']+=1
        records[uid].append(row)
        register(div,row)


def publish_quotes(dest,code,meta,records,write):
    """Share the same verified matches with the existing odds tab."""
    path=dest/(code+'.json.gz')
    index=dest/'index.json.gz'
    if not path.is_file() or not index.is_file():return
    with gzip.open(path) as f:prices=json.load(f)
    with gzip.open(index) as f:overview=json.load(f)
    keep={r['id']:r for r in prices['rows'] if not r.get('addedPrice')}
    for uid,rows in records.items():
        m=meta[uid]
        for r in rows:
            if not r.get('addedPrice') and not r.get('history'):continue
            if r['id'] in keep:
                old=keep[r['id']]
                if r.get('history') and (old['a'],old['b'])==(r['a'],r['b']):old['history']=r['history']
                continue
            url=r.get('url') or '/sports-center.html?'+urlencode(dict(hub='seasons',sport=code,
                division=m['division'],edition=uid,q=r['id']))
            keep[r['id']]=dict(r,code=code,country=m['country'],league=m['league'],url=url)
    prices['rows']=sorted(keep.values(),key=lambda r:(r['date'],r.get('start',''),r['id']),reverse=True)
    stats=overview['sports'][code]
    stats['priced']=len(keep)
    if len(keep)>100000:
        # Avoid parsing hundreds of thousands of rows on a phone at once.
        groups=defaultdict(list)
        recent=int(overview['built'][:4])-2
        for r in prices['rows']:
            year=int(r['date'][:4])
            start=recent-((max(0,recent-year)+3)//4)*4
            groups[start].append(r)
        stats['blocks']=[]
        for first,items in groups.items():
            file=code if first==recent else code+'-'+str(first)
            stats['blocks'].append(dict(file=file,first=first,last=int(items[0]['date'][:4]),total=len(items)))
            if file!=code:write(dest/(file+'.json.gz'),dict(code=code,rows=items))
        prices['rows']=groups[recent]
    write(path,prices)
    write(index,overview)
