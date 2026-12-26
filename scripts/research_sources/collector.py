"""Bounded public snapshot collector for Sport Research. No credentials or cookies."""
import argparse
from collections import defaultdict
import concurrent.futures
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlsplit

if __package__:
    from . import net,open_data,teams,tennis
else:
    import net,open_data,teams,tennis

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'dist' / 'research-data'
HOSTS = {'raw.githubusercontent.com','query.wikidata.org','api.openligadb.de',
         'ncaa-api.henrygd.me','usavolleyball.org','badmintonafrica.com',
         'badmintonthai.or.th','badmintonasia.org'}
LIMIT = 22 * 1024 * 1024
TH = dt.timezone(dt.timedelta(hours=7))
LICENSES = {
    'Fjelstul': ('CC BY-SA 4.0','https://creativecommons.org/licenses/by-sa/4.0/legalcode'),
    'Wikidata': ('CC0 1.0', 'https://www.wikidata.org/wiki/Wikidata:Licensing'),
    'OpenFootball': ('CC0 1.0', 'https://github.com/openfootball/football.json#license'),
    'OpenLigaDB': ('ODbL 1.0', 'https://www.openligadb.de/lizenz'),
    'FiveThirtyEight': ('CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/')
}

def registry(day):
    sources = []
    for module in (open_data, teams, net, tennis):
        sources.extend(module.sources(day))
    keys=set()
    for s in sources:
        if not re.fullmatch('[a-z][a-z0-9-]{1,60}',s['id']) or s['id'] in keys:
            raise ValueError(s['id'])
        keys.add(s['id'])
        for k in ('url','link'):
            u=urlsplit(s[k])
            if u.scheme!='https' or u.netloc not in HOSTS | (set() if k=='url' else {'github.com','www.openligadb.de','www.wikidata.org'}):
                raise ValueError('unsupported host: '+u.netloc)
    return sources

def encode(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()

def get(url):
    # URL is from the reviewed registry only. Disable redirects, netrc and curl config.
    p=subprocess.run(['curl','-q','-sS','--proto','=https','--connect-timeout','10','--max-time','48',
                      '--max-filesize',str(LIMIT),'-A','Rallybook-Research/1.0 (+https://rallybook-sports.pirat038038.workers.dev/research-source-center.html)',
                      '--write-out','%{http_code}','--',url],capture_output=True,timeout=55)
    if p.returncode or len(p.stdout)>LIMIT+3:
        raise OSError('download')
    if p.stdout[-3:]!=b'200':
        raise OSError('HTTP '+p.stdout[-3:].decode('ascii'))
    return p.stdout[:-3]

def pack(s,raw):
    meta={k:s[k] for k in ('id','sport','name','provider','unit','link','note')}
    meta['source']=s['url']
    records=None
    if 'records' in s:
        records=s['records'](raw)
        if not records: raise ValueError('empty detailed archive')
        records.sort(key=lambda r:r[0],reverse=True)
        dates=[r[0] for r in records]
    else:
        dates=s['parse'](raw)
    if not isinstance(dates,list) or len(dates)>200000 or any(d is not None and not open_data.date(d) for d in dates):
        raise ValueError('invalid dates')
    known=[d for d in dates if d]
    meta.update(count=len(dates),first=min(known,default=None),last=max(known,default=None),dated=len(known),
                state='ready' if dates else 'empty',checked=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'))
    blob=None
    if records:
        kind='events' if s['provider']=='Wikidata' else 'scores'
        license,terms=LICENSES[s['provider']]
        meta.update(kind=kind,license=license,terms=terms)
        if kind=='scores':
            meta['halves']=sum(r[5] is not None and r[6] is not None for r in records)
        payload=dict(schema=1,id=s['id'],provider=s['provider'],sport=s['sport'],license=license,terms=terms,
                     source=s['url'],kind=kind,link=s['link'],scope=s['note'],
                     attribution={'Fjelstul':'© 2023 Joshua C. Fjelstul, Ph.D. https://github.com/jfjelstul/worldcup',
                                  'FiveThirtyEight':'FiveThirtyEight Historical NBA Elo, game data via Basketball-Reference.com',
                                  'OpenLigaDB':'Daten von OpenLigaDB (www.openligadb.de), lizenziert unter ODbL 1.0'
                                  }.get(s['provider'],s['provider']),
                     modifications='Selected and normalized columns, checked dates and duplicates, sorted by descending date.',
                     columns=(['start','end','title','series','winner','qid'] if kind=='events' else
                     ['date','a','b','scoreA','scoreB','halfA','halfB','id','competition']),rows=records)
        blob=gzip.compress(encode(payload),compresslevel=7,mtime=0)
        meta['sha256']=hashlib.sha256(blob).hexdigest()
    return meta,blob

def gather(sources,fetch):
    groups=defaultdict(list)
    for s in sources:groups[urlsplit(s['url']).netloc].append(s)
    def group(items):
        results=[]
        for i,s in enumerate(items):
            if i:time.sleep(.5)
            try:
                meta,blob=pack(s,fetch(s))
                print(s['id'],meta['state'],meta['count'],flush=True)
                results.append((meta,blob))
            except Exception as e:
                print(s['id'],'FAILED',type(e).__name__,flush=True)
        return results
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return [item for batch in pool.map(group,groups.values()) for item in batch]

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--output',type=Path,default=OUT)
    args=cli.parse_args()
    day=dt.datetime.now(TH).date()
    sources=registry(day)
    results=gather(sources,lambda s:get(s['url']))
    if len(results)!=len(sources):
        raise SystemExit('Retained prior snapshot: incomplete download or parse error')
    args.output.mkdir(parents=True,exist_ok=True)
    index=[]
    for meta,blob in sorted(results,key=lambda r:r[0]['id']):
        if blob:(args.output/(meta['id']+'.json.gz')).write_bytes(blob)
        index.append(meta)
    (args.output/'sources.json').write_bytes(encode(dict(schema=1,date=day.isoformat(),sources=index)))

if __name__=='__main__':
    main()
