"""Bounded public snapshot collector for Sport Research. No credentials or cookies."""
import argparse
from collections import defaultdict
import concurrent.futures
import datetime as dt
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import shutil
import tempfile
import time
import zlib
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
    urls=set()
    for s in sources:
        if not re.fullmatch('[a-z][a-z0-9-]{1,60}',s['id']) or s['id'] in keys:
            raise ValueError(s['id'])
        if s['url'] in urls:
            raise ValueError('duplicate source URL')
        keys.add(s['id'])
        urls.add(s['url'])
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

COLUMNS = {
    'scores': ['date','a','b','scoreA','scoreB','halfA','halfB','id','competition'],
    'events': ['start','end','title','series','winner','qid']
}
ERRORS = ('download', 'invalid', 'truncated')
# Empty results are meaningful for rolling fixture pages, not historical archives.
EMPTY_OK = {'bat-calendar','badminton-asia-calendar','badminton-asia-recent',
            'ncaa-vb-women-daily','ncaa-vb-men-daily'}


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
    if not dates and s['id'] not in EMPTY_OK:
        raise ValueError('empty archive')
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
                     columns=COLUMNS[kind],rows=records)
        blob=gzip.compress(encode(payload),compresslevel=7,mtime=0)
        meta['sha256']=hashlib.sha256(blob).hexdigest()
    return meta,blob

def verify(source, meta, blob, day):
    """Check attribution, summary, digest and actual rows before publishing or reusing."""
    expected = {k:source[k] for k in ('id','provider','sport','name','note','link','unit')}
    expected['source'] = source['url']
    count, dated = meta['count'], meta['dated']
    first, last = meta['first'], meta['last']
    if (any(meta.get(k) != v for k,v in expected.items())
            or type(count) is not int or type(dated) is not int or not 0 <= dated <= count <= 200000
            or not count and source['id'] not in EMPTY_OK
            or meta['state'] != ('ready' if count else 'empty')
            or not dt.datetime.fromisoformat(meta['checked']).tzinfo
            or (dated and (not open_data.date(first) or not open_data.date(last) or first > last))
            or (not dated and (first is not None or last is not None))):
        raise ValueError('invalid feed metadata')
    if 'records' not in source:
        if blob is not None or {'kind','sha256','license','terms','halves'} & meta.keys():
            raise ValueError('unexpected archive')
        return
    kind = 'events' if source['provider']=='Wikidata' else 'scores'
    if (not blob or len(blob) > LIMIT or hashlib.sha256(blob).hexdigest()!=meta['sha256']
            or meta['kind']!=kind or (meta['license'],meta['terms'])!=LICENSES[source['provider']]):
        raise ValueError('invalid archive digest or license')
    with gzip.GzipFile(fileobj=io.BytesIO(blob)) as stream:
        raw = stream.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise ValueError('expanded archive over limit')
    data = json.loads(raw)
    rows = data['rows']
    if (data['schema']!=1 or data['columns']!=COLUMNS[kind]
            or any(data[k]!=meta[k] for k in ('id','sport','provider','source','link','kind','license','terms'))
            or data['scope']!=source['note'] or not data['attribution'] or not data['modifications']
            or not isinstance(rows,list) or not rows or len(rows)!=count or count!=dated
            or rows[0][0]!=last or rows[-1][0]!=first):
        raise ValueError('inconsistent archive')
    ids = set()
    halves = 0
    previous = last
    for row in rows:
        if not isinstance(row,list) or len(row)!=len(data['columns']) or not open_data.date(row[0]) or row[0]>previous:
            raise ValueError('invalid row or date order')
        previous = row[0]
        if kind=='scores':
            stamp,a,b,x,y,h,k,uid,league=row
            if (not all(open_data.text(v) for v in (a,b,league,uid)) or a.strip().casefold()==b.strip().casefold()
                    or stamp>day.isoformat() or any(type(n) is not int or not 0<=n<1000 for n in (x,y))
                    or source['sport']=='basketball' and x==y):
                raise ValueError('invalid score')
            if h is not None or k is not None:
                if (source['sport']!='football' or type(h) is not int or type(k) is not int
                        or not (0<=h<=x and 0<=k<=y)):
                    raise ValueError('invalid halftime score')
                halves+=1
        else:
            stamp,end,title,series,winner,uid=row
            if (not open_data.text(title) or series not in open_data.SERIES[source['sport']].values()
                    or not re.fullmatch(r'Q[1-9][0-9]*',uid)
                    or end!='' and (not open_data.date(end) or end<stamp)
                    or winner!='' and (not open_data.text(winner) or (end or stamp)>day.isoformat())):
                raise ValueError('invalid event')
        if uid in ids:
            raise ValueError('duplicate record ID')
        ids.add(uid)
    if kind=='scores' and (type(meta['halves']) is not int or meta['halves']!=halves):
        raise ValueError('inconsistent half count')


def gather(sources,fetch,day):
    groups=defaultdict(list)
    for s in sources:
        groups[urlsplit(s['url']).netloc].append(s)
    def group(items):
        results=[]
        for i,s in enumerate(items):
            if i:time.sleep(.5)
            try:
                raw=fetch(s)
                meta,blob=pack(s,raw)
                verify(s,meta,blob,day)
                results.append((s,meta,blob,None))
            except Exception as e:
                code='download' if isinstance(e,(OSError,subprocess.TimeoutExpired)) else 'invalid'
                print(s['id'],'FAILED',code,type(e).__name__,flush=True)
                results.append((s,None,None,code))
        return results
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return [item for batch in pool.map(group,groups.values()) for item in batch]


def prior_index(directory,day):
    try:
        doc=json.loads((directory/'sources.json').read_bytes())
        date=dt.date.fromisoformat(doc['date'])
        sources=doc['sources']
        if doc['schema']!=1 or date>day or not isinstance(sources,list):
            return {}
        items={m['id']:(m,m.get('retainedFrom',doc['date'])) for m in sources}
        return items if len(items)==len(sources) else {}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {}


def regressed(meta,old):
    # A cumulative results archive should not lose half its rows or a whole
    # date range on the same URL. A new season has a different URL.
    return (old and meta.get('kind')=='scores' and meta['source']==old.get('source')
            and type(old.get('count')) is int and meta['count']<old['count']
            and (meta['count']*2 < old['count'] or
                 (open_data.date(old.get('first')) and meta['first']>old['first']) or
                 (open_data.date(old.get('last')) and meta['last']<old['last'])))


def refresh(directory,day,sources,fetch):
    prior=prior_index(directory,day)
    results=[]
    retained=[]
    history={}
    for s,meta,blob,error in gather(sources,fetch,day):
        key=s['id']
        old,original=prior.get(key,(None,None))
        if error or regressed(meta,old):
            try:
                # Verify the original scope, not today's URL. Never relabel an
                # old daily scoreboard as current after one or more failed runs.
                if old is None or not open_data.date(original) or original>day.isoformat():
                    raise ValueError('no prior feed')
                date=dt.date.fromisoformat(original)
                if date not in history:
                    history[date]={v['id']:v for v in registry(date)}
                source=history[date][key]
                if any(s[k]!=source[k] for k in ('sport','unit','provider')):
                    raise ValueError('provider changed')
                prior_blob=(directory/(key+'.json.gz')).read_bytes() if 'records' in source else None
                verify(source,old,prior_blob,date)
            except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError,EOFError,zlib.error) as exc:
                if error:
                    raise ValueError(f'{key}: no verified prior feed, snapshot unchanged') from exc
                # Invalid prior metadata cannot block a fresh, verified import.
            else:
                meta=dict(old,retainedFrom=original,refreshError=error or 'truncated')
                blob=prior_blob
                retained.append(key)
                print(f"::warning::{key} retained from {original} ({meta['refreshError']})",flush=True)
        results.append((meta,blob))
    if not results or len(results)==len(retained):
        raise ValueError('no fresh feeds, snapshot unchanged')
    results.sort(key=lambda r:r[0]['id'])
    publish(directory,day,results)
    print('Research feeds:',len(results)-len(retained),'fresh,',len(retained),'retained')
    return retained


def publish(directory,day,results):
    """Stage all bytes before replacing files. Update manifest last and roll back on I/O error."""
    directory.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        staging=Path(temp)
        backup=staging/'backup'
        backup.mkdir()
        files=[]
        for meta,blob in results:
            if blob:
                name=meta['id']+'.json.gz'
                target=directory/name
                if target.is_file() and target.read_bytes()==blob:
                    continue
                (staging/name).write_bytes(blob)
                files.append(name)
        index=dict(schema=1,date=day.isoformat(),sources=[meta for meta,_ in results])
        (staging/'sources.json').write_bytes(encode(index))
        files.append('sources.json')
        installed=[]
        try:
            for name in files:
                target=directory/name
                if target.exists():
                    shutil.copy2(target,backup/name)
                (staging/name).replace(target)
                installed.append(name)
        except OSError:
            for name in reversed(installed):
                if (backup/name).exists():
                    (backup/name).replace(directory/name)
                else:
                    (directory/name).unlink()
            raise


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--output',type=Path,default=OUT)
    args=cli.parse_args()
    day=dt.datetime.now(TH).date()
    refresh(args.output,day,registry(day),lambda s:get(s['url']))


if __name__=='__main__':
    main()
