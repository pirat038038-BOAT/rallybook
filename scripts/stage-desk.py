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


def audit_counts(records,fields):
    return {k:sum(bool(r.get(k)) for r in records) for k in fields}

def summarize_directory(path,editions):
    rows=read(path)['people'] if path.exists() else []
    return dict(count=len(rows),fields=audit_counts(rows,'d c fed born p j t k count bio wiki'.split()),
                competition=audit_counts(editions,'country gender season league first last teams scored priced'.split()),
                seasons=len(editions),ids=len({str(r['k']) for r in rows if r.get('k')}))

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
    audits={'day':day,'built':meta['built'],'sports':{}}
    status={'day':day,'tomorrow':tomorrow,'built':meta['built'],'sports':{}}
    # Carry verified edition attributes onto daily packets, so opening the
    # calendar never requires downloading the entire archive.
    tags={ed['id']:{k:ed[k] for k in ('kind','gender','discipline')
                   if isinstance(ed.get(k),str) and ed[k]} for ed in editions['seasons']}
    for row in rows:
        for key,value in tags.get(row.get('edition'),{}).items():
            row.setdefault(key,value)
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
        ranks=Counter();kinds=Counter();verified=Counter()
        for r in daily:
            verified[sum(1 for v in r.get('positions',[]) if v and len(v)>16 and v[16] is True)]+=1
            ranks[sum(bool(v) for v in r.get('positions',[]))]+=1
            kinds.update(v[1] if v else 'missing' for v in r.get('positions',[None,None]))
        profiles=data/'athletes'/(code+'.json.gz')
        record=summarize_directory(profiles,all_ed)
        audits['sports'][code]=record
        people=record['count'] if profiles.exists() else None
        if code=='HB':
            # These are domestic league standings, never a global ranking.
            hb=public/'center-feeds/EX-handball.json.gz'
            if hb.exists():
                record['tables']=[{k:t.get(k) for k in ('country','competition','season','provider','checkedAt','groups')}
                                  for t in read(hb).get('tables',[]) if t.get('groups')]
        status['sports'][code]={**s,**day_coverage(daily,series['instant']),'both':ranks[2],'one':ranks[1],'none':ranks[0],
            'rankVerified':2*verified[2]+verified[1],'verifiedBoth':verified[2],'verifiedOne':verified[1],
            'rankKinds':dict(kinds),'rankSource':sum(kinds[k] for k in ('source','world','national','series','seed')),
            'rankCalc':kinds['calc']+kinds['standard'],'rankRb':kinds['rb'],'rankRef':kinds['reference'],'rankGap':kinds['missing'],
            'linkedToday':sum(bool(r.get('edition')) for r in daily),'pricedToday':sum(bool(r.get('prices')) for r in daily),
            'todayStates':dict(Counter(r['status'] for r in daily)),'people':people,'world':rankings.get(code,{}),
            'next':meta['sports'][code]['upcoming'],'nextPrices':meta['sports'][code]['pricedNext'],
            'podium':sum(e.get('partial')=='podium' for e in all_ed),'tableOnly':sum(bool(e.get('tableOnly')) for e in all_ed),
            'tomorrow':day_coverage(priority[tomorrow,code],series['instant'])}
    write(tour/'rank-audit.json.gz',audits)
    write(tour/'health.json.gz',status)
    write(tour/'index.json.gz',meta)
    return status
