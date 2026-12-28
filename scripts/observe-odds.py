"""Record observed pre-game A/B and 1X2 quotes. Never infer market opening or closure."""
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import Request,urlopen
import json,gzip,runpy
ROOT=Path(__file__).resolve().parents[1]
SITE='https://rallybook-sports.pirat038038.workers.dev'
SERIES=runpy.run_path(str(ROOT/'scripts/stage-series.py'))
DIR='data/season-gaps/observations/'
instant=SERIES['instant']
def capture(raw,base,now):
    record=json.loads(gzip.decompress(base)) if base else {}
    changed=False
    for m in raw:
        if m.get('status')!='scheduled' or not m.get('prices') or m.get('phase') not in ('pre','open','unknown','archive'):continue
        code=m.get('code')
        if code not in SERIES['CODES'] or not all(isinstance(m.get(k),str) and m[k] for k in ('id','a','b','book','date','provider')):continue
        if len(m['prices']) not in (2,3) or not all(type(p) in (int,float) and 1<p<=10000 for p in m['prices']):continue
        start=instant(m.get('start'))
        if not (start and now<start or not start and str(now.astimezone(SERIES['TZ']).date())<m['date']):continue
        seen=instant(m.get('checkedAt'))
        if not seen or seen>now:continue
        issued=instant(m.get('at'))
        tick=instant(m.get('tickAt'))
        if any(t and t>now for t in (issued,tick)):continue
        key=json.dumps([code,m['id'],m['a'],m['b'],m['date'],m['book'],len(m['prices']),m['provider']],ensure_ascii=False,separators=(',',':'))
        slot=record.setdefault(key,dict(meta={k:m[k] for k in ('code','id','a','b','league','date','start','book','provider','country') if m.get(k)},quotes=[]))
        slot['meta']['market']='1X2' if len(m['prices'])==3 else 'A/B'
        for k in ('aKey','bKey','edition','division'):
            if m.get(k):slot['meta'][k]=m[k]
        series=slot['quotes']
        quote={k:m[k] for k in ('prices','checkedAt','phase') if m.get(k)}
        if issued:quote['at']=m['at']
        if tick:quote['tickAt']=m['tickAt']
        if series:
            prior=series[-1]
            if instant(prior['checkedAt'])>=seen:continue
            if all(prior.get(k)==quote.get(k) for k in ('prices','at','tickAt','phase')):continue
        quote['savedAt']=now.isoformat(timespec='seconds')
        series.append(quote)
        changed=True
    if changed:return gzip.compress(json.dumps(record,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0)
def refresh(read_committed):
    req=Request(SITE+'/api/data/center/data/tour/schedule.json.gz',headers={'User-Agent':'Rallybook/1.0 public release reader'})
    with urlopen(req,timeout=30) as res:
        if res.url!=req.full_url:raise ValueError('Unexpected redirect')
        data=res.read(24000001)
    if len(data)>24000000:raise ValueError('Oversized feed')
    doc=json.loads(gzip.decompress(data) if data[:2]==b'\x1f\x8b' else data)
    now=datetime.now(timezone.utc)
    path=DIR+now.astimezone(SERIES['TZ']).strftime('%Y-%m')+'.json.gz'
    try:base=read_committed(path)
    except FileNotFoundError:base=None
    content=capture(doc['rows'],base,now)
    if content and len(content)>18000000:raise ValueError('Oversized quote archive')
    return {path:content} if content else {}
def stage(public):
    dest=public/'center/data/tour'
    index=[]
    for path in sorted((ROOT/DIR).glob('????-??.json.gz'),reverse=True):
        market=json.load(gzip.open(path))
        index.append([path.name[:7],len(market),sum(len(k['quotes']) for k in market.values())])
        SERIES['write'](dest/('observed-'+path.name),list(market.values()))
    SERIES['write'](dest/'observed.json.gz',index)
if __name__=='__main__':
    for path,raw in refresh(lambda p:(ROOT/p).read_bytes()).items():
        p=ROOT/path
        p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(raw)
        print('Stored',len(json.loads(gzip.decompress(raw))),'pre-game quotes')
