"""Open-Meteo archive estimates at verified stadiums. CC BY 4.0, temperature °C, rainfall mm, wind km/h."""
import datetime as dt
import gzip,json,re,runpy,time,unicodedata,urllib.request,urllib.parse
from pathlib import Path
from urllib.error import HTTPError
ROOT=Path(__file__).resolve().parents[1]
DIR='data/football-profiles/'
FILE=DIR+'climate.json.gz'
CLOCK=DIR+'climate-checkpoint.json'
H=runpy.run_path(str(ROOT/'scripts/football-career-archive.py'))


def key(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',text or '').casefold() if c.isalnum())


def query(g,clubs):
    s=clubs.get(g['aId'],{}).get('stadium') or {}
    if g.get('neutral') or not g.get('venue') or key(s.get('name'))!=key(g['venue']):return
    lat,lon=s.get('lat'),s.get('lon')
    if type(lat) not in (float,int) or type(lon) not in (float,int) or not (-90<=lat<=90 and -180<=lon<=180):return
    d=dt.datetime.fromisoformat(g['start'].replace('Z','+00:00'))
    if d.tzinfo is None:return
    d=d.astimezone(dt.timezone.utc)+dt.timedelta(minutes=30)
    return lat,lon,d.strftime('%Y-%m-%dT%H:00')


def hourly(lat,lon,start,end):
    args=dict(latitude=lat,longitude=lon,start_date=start,end_date=end,
              hourly='temperature_2m,precipitation,wind_speed_10m',timezone='GMT')
    url='https://archive-api.open-meteo.com/v1/archive?'+urllib.parse.urlencode(args)
    with urllib.request.urlopen(url,timeout=8) as r:d=json.load(r)
    if abs(d['latitude']-lat)>.4 or abs(d['longitude']-lon)>.4 or d['utc_offset_seconds']!=0:return {}
    h=d['hourly']
    return {t:dict(temp=a,rain=b,wind=c) for t,a,b,c in zip(h['time'],h['temperature_2m'],h['precipitation'],h['wind_speed_10m'],strict=True)
            if all(type(x) in (float,int) for x in (a,b,c)) and -90<=a<=65 and 0<=b<=500 and 0<=c<=400}


def refresh(read_committed,limit=3):
    def read(key):
        try:raw=read_committed(key)
        except (FileNotFoundError,KeyError):return {}
        return json.loads(gzip.decompress(raw) if key.endswith('.gz') else raw) if raw else {}
    now=int(time.time())
    cp=read(CLOCK)
    if cp.get('next',0)>now:return {}
    clubs=read(DIR+'clubs.json.gz')
    past=read(FILE)
    old=len(past)
    groups={}
    def games():
        yield from read(DIR+'games.json.gz').get('games',[])
        for i,meta in enumerate(H['checked_index'](read(H['INDEX']))['parts']):
            yield from H['decode_part'](read_committed(H['part'](i)),meta)
    latest=dt.date.today()-dt.timedelta(days=6)
    for g in games():
        if g['id'] in past:continue
        q=query(g,clubs)
        if q and q[2][:10]<=latest.isoformat():
            groups.setdefault((q[0],q[1],q[2][:4]),[]).append((g['id'],q[2]))
    if not groups:return {}
    jobs=sorted(groups,key=lambda k:(-int(k[2]),-len(groups[k]),k))
    nxt=now+6*3600
    i=cp.get('cursor',0)
    for _ in range(min(limit,len(jobs))):
        lat,lon,year=jobs[i%len(jobs)]
        entries=groups[lat,lon,year]
        try:
            time.sleep(.36)
            values=hourly(lat,lon,min(t for _,t in entries)[:10],max(t for _,t in entries)[:10])
            for mid,t in entries:
                if t in values:past[mid]=dict(**values[t],hour=t,lat=lat,lon=lon)
        except HTTPError as ex:
            if ex.code in (401,403,429,503):
                nxt=max(now+86400,now+int(ex.headers.get('Retry-After','0')) if str(ex.headers.get('Retry-After')).isdigit() else 0)
                break
        except (ValueError,OSError,KeyError,TypeError):pass
        i+=1
    out={CLOCK:json.dumps(dict(cursor=i,next=nxt,checked=now,added=len(past)-old)).encode()}
    if len(past)>old:out[FILE]=gzip.compress(json.dumps(past,separators=(',',':')).encode(),mtime=0)
    return out


if __name__=='__main__':
    for k,v in refresh(lambda k:(ROOT/k).read_bytes(),96).items():
        (ROOT/k).write_bytes(v)
        print(k,len(v))
