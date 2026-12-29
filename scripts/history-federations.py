"""Small, resumable pulls of historical federation editions. No current-to-past substitution."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
import argparse, gzip, json, re, runpy, time

ROOT = Path(__file__).resolve().parents[1]
BASE = 'data/history-federations/'
world = runpy.run_path(str(ROOT/'scripts/world-rank.py'))
series = runpy.run_path(str(ROOT/'scripts/tt-series.py'))
tt = runpy.run_path(str(ROOT/'scripts/tt-positions.py'))
TODAY = datetime.now(timezone.utc).date()
packed = world['packed']


def setka(code, day):
    gender = 1 if code == 'MS' else 2
    url = series['SC']+f'?gender={gender}&date={day}&count=20'
    doc = json.loads(series['fetch'](url))
    entries = [x for i in range(1, doc['totalPages']+1) for x in doc['players'][str(i)]]
    if (len(entries) != doc['totalPlayers'] or len(entries) < 90 or
        len({p['id'] for p in entries}) != len(entries) or
        any(p['gender'] is not (code=='MS') for p in entries)):
        raise ValueError('Incomplete Setka roster')
    ratings = [float(p['ratingSc']) for p in entries]
    if any(x<y for x,y in zip(ratings,ratings[1:])):
        raise ValueError('Unexpected Setka sort')
    # Numeric order is the order on the organizer's rating board, not an ITTF place.
    rows = [[n,'setka-'+str(p['id']),p['firstName']+' '+p['lastName'],score,'']
            for n,(p,score) in enumerate(zip(entries,ratings),1)
            if 0<score<1000 and (p.get('totalMatches') or 0)>0 and 'VR_' not in p['lastName'] and p['firstName'] and p['lastName']]
    return world['release']('TT-SC'+code, str(day),url,rows,'board')


def local_boards(book):
    path=ROOT/'data/tt-positions/series.json.gz'
    if path.exists():
        for group,doc in json.load(gzip.open(path))['docs'].items():
            if group not in ('CZMS','CZWS','SCMS','SCWS'):continue
            if group.startswith('CZ'):
                rows=[[rank,'cz-'+label,label,None,'CZE'] for rank,_,label in doc['rows']]
                item=world['release']('TT-'+group,doc['date'],doc['source'],rows)
            else:
                item=world['release']('TT-'+group,doc['date'],doc['raw'],doc['rows'],'board')
            world['insert'](book,[item])
    for doc in json.load(gzip.open(ROOT/'data/tt-positions/positions.json.gz')):
        if doc.get('scope')=='league' and doc.get('competition')=='Challenger Series TT':
            world['insert'](book,[challenger(doc)])


def challenger(doc):
    rows=[[rank,'ttcs-'+label,label,None,country] for rank,label,country in doc['rows']]
    return world['release']('TT-Challenger',doc['date'],doc['source'],rows)


def fifa_document(group, issue):
    if not re.fullmatch(r'id[0-9]+',issue['id']):raise ValueError('Unsupported date identifier')
    url='https://inside.fifa.com/api/ranking-overview?locale=en&dateId='+issue['id']
    results=json.loads(world['get'](url))['rankings']
    rows=[]
    for rec in results:
        if rec['lastUpdateDate'][:10]!=issue['date']:raise ValueError('Unexpected FIFA publication')
        v=rec['rankingItem']
        if not v.get('rank'):continue
        rows.append([int(v['rank']),'fifa-'+str(int(v['idTeam'])),v['name'],v['totalPoints'],v['countryCode']])
    if len(rows)<80 or min(r[0] for r in rows)!=1:raise ValueError('Short list')
    return world['release']('FB-'+group,issue['date'],url,rows)


def refresh(read_committed, budget=3, initial=False):
    def read(path, fallback):
        try:b=read_committed(path)
        except (FileNotFoundError, KeyError):return fallback
        return json.loads(gzip.decompress(b) if path.endswith('.gz') else b) if b else fallback
    changes={}
    state=read(BASE+'progress.json',{})
    deadline=time.monotonic()+(600 if initial else 32)
    today=str(TODAY)
    def attempt(fn, *args):
        nonlocal skipped
        if time.monotonic()>deadline or skipped:return
        try:return fn(*args)
        except Exception as exc:
            if isinstance(exc,HTTPError) and exc.code in {401,403,429}:skipped=True
            print('History retained',fn.__name__,type(exc).__name__,getattr(exc,'code',''),flush=True)
    for code in ('TT','RG','FB'):
        if time.monotonic()>deadline:break
        skipped=False
        name=BASE+code+'.json.gz'
        book=read(name,{})
        old=packed(book)
        if code!='TT' and not initial and state.get(code)==today:continue
        def rotate(items):
            boundary=state.get(code+'Before','')
            if not boundary:return items
            return [d for d in items if d<boundary]+[d for d in items if d>=boundary]
        existing=read('data/world-rank/'+code+'.json.gz',{}) if code!='TT' else {}
        if code=='TT':
            local_boards(book)
            # A day-specific SC board can support the following day's matches only.
            dates=set()
            for m in read('dist/center-feeds/TT.json.gz',{}).get('matches',[]):
                if (m.get('competition') or m.get('league'))=='Setka Cup' and m.get('status')=='completed':
                    dates.add(str(date.fromisoformat(m['date'])-timedelta(days=1)))
            for stamp in sorted(dates-set(book.get('TT-SCMS',{})),reverse=True)[:min(4,budget)]:
                item=attempt(setka,'MS',stamp)
                if item:world['insert'](book,[item])
            if state.get('ttcs')!=today:
                url=tt['HOME']+'wp-json/wp/v2/media?search=TTCS_Ranking&per_page=50'
                items=attempt(world['get'],url)
                if items:
                    rows=json.loads(items)
                    for item in rows[:min(budget+1,5)]:
                        url=item['source_url']
                        if not re.fullmatch(tt['PDF'],url):continue
                        if any(v['source']==url for v in book.get('TT-Challenger',{}).values()):continue
                        body=attempt(tt['get'],url)
                        doc=attempt(tt['challenger'],url,body) if body else None
                        if doc:world['insert'](book,[challenger(doc)])
                    state['ttcs']=today
        elif code=='RG':
            # Request editions for actual international rugby-union fixtures only.
            key='RG-men'
            target=TODAY-timedelta(days=TODAY.weekday())
            weeks=[target-timedelta(weeks=i) for i in range(955)]
            wanted=[str(d) for d in weeks if (d.month in (1,2,3) and (d.month!=1 or d.day>20)
                    or d.year in (2011,2015,2019,2023) and d.month in (9,10,11))]
            queue=[d for d in wanted if d not in book.get(key,{}) and d not in existing.get(key,{})]
            for d in rotate(queue)[:budget]:
                if skipped or time.monotonic()>deadline:break
                url='https://api.wr-rims-prod.pulselive.com/rugby/v3/rankings/mru?language=en&date='+d
                item=attempt(world['rugby'],url)
                state[code+'Before']=d
                if item and item['date']<=d and item['key']==key and len(item['rows'])>65:
                    world['insert'](book,[item])
                time.sleep(.7)
        else:
            for gender in ('men',):
                html=attempt(world['page'],'https://inside.fifa.com/fifa-world-ranking/'+gender)
                if not html or '"ranking":' not in html:continue
                doc=json.JSONDecoder().raw_decode(html.split('"ranking":',1)[1])[0]
                if doc.get('gender')!=(1 if gender=='men' else 2) or doc.get('footballType')!='football':continue
                key='FB-'+gender
                present=set(existing.get(key,{})) | set(book.get(key,{}))
                pending=[d for d in doc['allAvailableDates'] if d['date']<=today and
                         d['date'] not in present and re.fullmatch('id[0-9]+',d['id'])]
                by_date={e['date']:e for e in pending}
                for day in rotate(sorted(by_date,reverse=True))[:budget]:
                    issue=by_date[day]
                    if skipped or time.monotonic()>deadline:break
                    item=attempt(fifa_document,gender,issue)
                    state[code+'Before']=day
                    if item:world['insert'](book,[item])
                    time.sleep(.7)
        if code!='TT':state[code]=today
        if packed(book)!=old:changes[name]=packed(book)
        print('History editions',code,{k:len(v) for k,v in book.items()},flush=True)
    if state!=read(BASE+'progress.json',{}):changes[BASE+'progress.json']=json.dumps(state).encode()
    return changes


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--backfill',type=int,default=3)
    opt=parser.parse_args()
    for k,v in refresh(lambda p:(ROOT/p).read_bytes(),opt.backfill,True).items():
        path=ROOT/k
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(v)
