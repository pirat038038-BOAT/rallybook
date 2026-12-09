"""Bounded TennisExplorer career-high collection; no career dates are inferred."""
import datetime as dt
import gzip
import json
import pathlib
import re
import time
import unicodedata
import urllib.error
import urllib.request
from lxml import html

ROOT=pathlib.Path(__file__).resolve().parents[1]
D=ROOT/'dist'
OUT=D/'career-high.json'
MARKET=ROOT/'data/market-refresh-state.json.gz'
BASE='https://www.tennisexplorer.com/player/'
def url_key(value):
    if not isinstance(value,str):return None
    clean=value.split('?')[0].rstrip('/')+'/'
    return clean if re.fullmatch(r'https://www\.tennisexplorer\.com/player/[a-z0-9-]+/',clean) else None

def name_key(value):
    normalized=unicodedata.normalize('NFKD',str(value).casefold())
    return sorted(re.findall(r'[^\W_]+',''.join(c for c in normalized if not unicodedata.combining(c))))

def parse(body,player,tour,url):
    if not url_key(url) or url_key(player.get('explorerUrl') or player.get('profileUrl'))!=url:
        raise ValueError('Exact profile URL required')
    doc=html.fromstring(body)
    boxes=doc.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," plDetail ")]')
    if len(boxes)!=1:raise ValueError('Profile block not unique')
    box=boxes[0]
    names=box.xpath('.//h3')
    if len(names)!=1 or not name_key(player.get('name','')) or name_key(names[0].text_content())!=name_key(player.get('name','')):
        raise ValueError('Player name mismatch')
    line=' '.join(' '.join(box.itertext()).split())
    sex=re.search(r'\bSex:\s*(man|woman)\b',line,re.I)
    if not sex:raise ValueError('Player tour missing')
    observed_tour='women' if sex[1].lower()=='woman' else 'men'
    if tour is not None and tour!=observed_tour:raise ValueError('Player tour mismatch')
    tour=observed_tour
    birth=re.search(r'\bAge:\s*\d+\s*\((\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\)',line)
    dob=dt.date(int(birth[3]),int(birth[2]),int(birth[1])).isoformat() if birth else None
    if player.get('birthDate') and player['birthDate']!=dob:raise ValueError('Birth date mismatch')
    records={}
    for kind in ('singles','doubles'):
        matches=re.findall(r'Current\s*/\s*Highest\s+rank\s*-\s*'+kind+r'\s*:\s*(\d+\.?|-)\s*/\s*(\d+\.?|-)',line,re.I)
        if len(matches)!=1:continue
        current,high=matches[0]
        if high=='-':continue
        rank=int(high.rstrip('.'))
        if not 1<=rank<=100000:continue
        if current!='-' and not rank<=int(current.rstrip('.')):continue
        records[kind]={'rank':rank,'date':None,'dateBasis':'not provided by TennisExplorer profile'}
    if not records:raise ValueError('No explicit career high')
    return {'provider':'TennisExplorer','source':url,'name':player['name'],'birthDate':dob,'tour':tour,'records':records}

def roster():
    candidates={}
    for filename,var,tour in [('players.js','players','women'),('male-data.js','malePlayers','men')]:
        raw=(D/filename).read_text()
        for suffix in ('','25'):
            found=re.search(r'const '+var+suffix+r'=(.*?);\n',raw)
            if not found:continue
            for p in json.loads(found[1]):
                url=url_key(p.get('explorerUrl') or p.get('profileUrl'))
                if url:candidates.setdefault(url,(p,tour))
    # Include separately indexed doubles specialists where an exact URL exists.
    idx=D/'doubles-data/index.json.gz'
    if idx.exists():
        for p in json.loads(gzip.decompress(idx.read_bytes()))['players'].values():
            url=url_key(p.get('url'))
            if url and p.get('name'):
                candidates.setdefault(url,({'name':p['name'],'explorerUrl':url,'birthDate':p.get('birthDate'),'rank':(p.get('ranking') or {}).get('rank')},p.get('gender') if p.get('gender') in ('men','women') else None))
    # The career archive also contains historical and unranked players missing
    # from both current singles and doubles directories.
    idx=D/'careers/index.json.gz'
    if idx.exists():
        for p in json.loads(gzip.decompress(idx.read_bytes()))['players'].values():
            url=url_key(p.get('url'))
            tour=(p.get('native') or {}).get('gender') or p.get('gender')
            if url and p.get('name'):
                candidates.setdefault(url,({'name':p['name'],'explorerUrl':url,'birthDate':p.get('birthDate')},tour if tour in ('men','women') else None))
    return candidates

def save(data):
    tmp=OUT.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
    tmp.replace(OUT)

def main():
    data=json.loads(OUT.read_text()) if OUT.exists() else {'players':{}}
    now=time.time()
    if MARKET.exists():
        state=json.loads(gzip.decompress(MARKET.read_bytes()))
        if state.get('sourceBackoffUntil',0)>now:
            print('TennisExplorer source pause active; career highs retained');return
    if data.get('explorerRetryAfter',0)>now:
        print('TennisExplorer career-high pause active');return
    records=data.setdefault('explorerPlayers',{})
    attempts=data.setdefault('explorerAttempts',{})
    jobs=[]
    candidates=roster()
    for url,(p,tour) in candidates.items():
        if now-attempts.get(url,0)<(7*86400 if url in records else 86400):continue
        jobs.append((url,p,tour))
    jobs.sort(key=lambda x:(x[0] in records,attempts.get(x[0],0),x[1].get('rank') or 99999,x[0]))
    start=time.monotonic();success=0;failures=0
    for url,p,tour in jobs[:8]:
        if time.monotonic()-start>35:break
        attempts[url]=time.time()
        try:
            with urllib.request.urlopen(url,timeout=8) as response:
                if url_key(response.geturl())!=url:raise ValueError('Redirected profile')
                body=response.read(3000001)
            if len(body)>3000000:raise ValueError('Oversized profile')
            record=parse(body,p,tour,url)
            record['checkedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
            previous=records.get(url,{})
            if previous.get('tour')==record['tour'] and name_key(previous.get('name'))==name_key(p['name']) and previous.get('birthDate')==record.get('birthDate'):
                record['records']={**previous.get('records',{}),**record['records']}
            records[url]=record;success+=1
        except urllib.error.HTTPError as e:
            failures+=1
            if e.code in (403,429):
                from email.utils import parsedate_to_datetime
                delay=86400 if e.code==403 else 3600
                raw=e.headers.get('Retry-After','')
                try:delay=max(delay,int(raw) if raw.isdigit() else parsedate_to_datetime(raw).timestamp()-time.time())
                except (ValueError,TypeError,OverflowError):pass
                data['explorerRetryAfter']=time.time()+delay
                save(data);break
        except (OSError,ValueError):failures+=1
        save(data)
    coverage={}
    for tour in ('men','women',None):
        urls=[u for u,(_,t) in candidates.items() if (t or records.get(u,{}).get('tour'))==tour]
        counts={k:sum(bool(records.get(u,{}).get('records',{}).get(k,{}).get('rank')) for u in urls) for k in ('singles','doubles')}
        coverage[tour or 'unconfirmed']={'eligibleProfiles':len(urls),'attemptedProfiles':sum(u in attempts for u in urls),'rankFields':counts,'bothRanks':sum(all(records.get(u,{}).get('records',{}).get(k,{}).get('rank') for k in ('singles','doubles')) for u in urls)}
    data['explorerCoverage']={'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'scope':'exact URL-bound current and historical local roster; rank fields only; unknown or never ranked not counted','byTour':coverage}
    save(data)
    print(json.dumps({'source':'TennisExplorer','successful':success,'failed':failures,'retained':len(records),'datesInferred':0,'coverage':coverage}))

if __name__=='__main__':main()
