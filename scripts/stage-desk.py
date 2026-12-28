"""Bounded timeline reads and evidence-based coverage. No synthetic timestamps."""
from collections import defaultdict,Counter
from pathlib import Path
from datetime import datetime,timezone,timedelta
import gzip,json,hashlib,runpy

def read(file):
    with gzip.open(file) as f:return json.load(f)

def slices(tour,rows):
    # Pack nearby days together. Large days can straddle packets, indexed by sport.
    # 400 KB applies to a packet, never truncate a day or a sport to meet it.
    index=defaultdict(lambda:defaultdict(list))
    sizes={}
    def emit(block):
        if not block:return
        raw=b'{"rows":['+b','.join(body for _,_,body in block)+b']}'
        body=gzip.compress(raw,compresslevel=5,mtime=0)
        if len(body)>400000 and len(block)>1:
            i=len(block)//2
            emit(block[:i]);emit(block[i:])
            return
        name='day-'+hashlib.sha256(body).hexdigest()[:16]
        (tour/(name+'.json.gz')).write_bytes(body)
        sizes[name]=len(body)
        for d,s in sorted({(d,s) for d,s,b in block}):index[d][s].append(name)
    pending=[];size=0
    for r in sorted(rows,key=lambda r:(r['date'],r['code'])):
        body=json.dumps(r,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
        if size+len(body)>1350000:
            emit(pending);pending=[];size=0
        pending.append((r['date'],r['code'],body));size+=len(body)
    emit(pending)
    print('Timeline packets',len(sizes),'largest bytes',max(sizes.values(),default=0),flush=True)
    return index

def day_coverage(rows,instant):
    # A price timestamp alone cannot establish that the match was checked.
    by_source=defaultdict(list)
    for row in rows:
        provider=row.get('matchProvider') or ('ไม่ระบุแหล่งผล' if row.get('prices') else row.get('provider')) or 'ไม่ระบุแหล่งผล'
        stamp=row.get('matchCheckedAt') or (None if row.get('prices') else row.get('checkedAt'))
        by_source[provider].append(stamp if instant(stamp) else None)
    def newest(times):
        return max(filter(None,times),key=instant,default=None)
    sources=[dict(name=k,total=len(v),dated=sum(bool(t) for t in v),last=newest(v)) for k,v in by_source.items()]
    return dict(dayCount=len(rows),checked=sum(x['dated'] for x in sources),
                lastCheck=newest(x['last'] for x in sources),sources=sources)


def stage(public):
    series=runpy.run_path(str(Path(__file__).with_name('stage-series.py')))
    write=series['write']
    data=public/'center/data'
    tour=data/'tour'
    meta=read(tour/'index.json.gz')
    rows=read(tour/'schedule.json.gz')['rows']
    editions=read(tour/'seasons.json.gz')
    rankings=read(data/'world/index.json.gz')
    codes=list(meta['sports'])
    if set(codes)!=set(series['CODES']) or set(editions['sports'])!=set(codes):raise ValueError('Missing sport')
    today=datetime.fromisoformat(meta['built']).astimezone(series['TZ']).date()
    day,tomorrow=str(today),str(today+timedelta(days=1))
    status={'day':day,'tomorrow':tomorrow,'built':meta['built'],'sports':{}}
    meta['timeline']=slices(tour,rows)
    keys={(r['code'],r['id']) for r in rows}
    if len(keys)!=len(rows):raise ValueError('Duplicate schedule IDs')
    priority=defaultdict(list)
    for row in rows:
        if row['date'] in (day,tomorrow):
            priority[row['date'],row['code']].append(row)
    for code in codes:
        s=editions['sports'][code]
        all_ed=[e for e in editions['seasons'] if e['code']==code]
        if sum(e['total'] for e in all_ed)!=s['total']:raise ValueError('Mismatch '+code)
        daily=priority[day,code]
        ranks=Counter();kinds=Counter()
        for r in daily:
            ranks[sum(bool(v) for v in r.get('positions',[]))]+=1
            kinds.update(v[1] if v else 'missing' for v in r.get('positions',[None,None]))
        profiles=data/'athletes'/(code+'.json.gz')
        people=len(read(profiles)['people']) if profiles.exists() else None
        status['sports'][code]={**s,**day_coverage(daily,series['instant']),'both':ranks[2],'one':ranks[1],'none':ranks[0],
            'rankKinds':dict(kinds),'rankSource':sum(kinds[k] for k in ('source','world','national','series','seed')),
            'rankCalc':kinds['calc']+kinds['standard'],'rankRb':kinds['rb'],'rankRef':kinds['reference'],'rankGap':kinds['missing'],
            'linkedToday':sum(bool(r.get('edition')) for r in daily),'pricedToday':sum(bool(r.get('prices')) for r in daily),
            'todayStates':dict(Counter(r['status'] for r in daily)),'people':people,'world':rankings.get(code,{}),
            'next':meta['sports'][code]['upcoming'],'nextPrices':meta['sports'][code]['pricedNext'],
            'podium':sum(e.get('partial')=='podium' for e in all_ed),'tableOnly':sum(bool(e.get('tableOnly')) for e in all_ed),
            'tomorrow':day_coverage(priority[tomorrow,code],series['instant'])}
    write(tour/'health.json.gz',status)
    write(tour/'index.json.gz',meta)
    return status
