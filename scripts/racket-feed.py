"""Read public dated ranking pages. Do not advance an edition when a page fails."""
import datetime as dt, gzip, json, re, runpy, time
from pathlib import Path
from urllib.request import Request,urlopen
from html import unescape

ROOT=Path(__file__).resolve().parents[1]
DIR='data/racket-ranks/'
BWF='https://extranet-lv.bwfbadminton.com/api/vue-ranking'
WTA='https://api.wtatennis.com/tennis/players/ranked?page={}&pageSize=100&type=rankSingles&sort=asc&metric=SINGLES'
def packed(doc):
    return gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
def read(url):
    with urlopen(Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=12) as r:
        if r.url!=url:raise ValueError('Unexpected ranking redirect')
        return json.loads(r.read(4000000))
def today():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
def badminton(archive):
    week=read(BWF+'week?rankId=2&catId=6')[0]
    day=week['date'][:10]
    if dt.date.fromisoformat(day)>today():raise ValueError('Future BWF edition')
    for cat,group in enumerate(('MS','WS','MD','WD','XD'),6):
        key='BD-'+group
        if day in archive.get(key,{}):continue
        doubles=cat>=8
        url=BWF+f'table?rankId=2&catId={cat}&publicationId={int(week["id"])}&doubles={str(doubles).lower()}&searchKey=&pageKey=500&page='
        rows=[];seen=set()
        for page in range(1,9):
            time.sleep(.7)
            result=read(url+str(page)+'&drawCount=1')['results']
            if result['current_page']!=page:raise ValueError('BWF page')
            for r in result['data']:
                if r['ranking_publication_id']!=week['id'] or r['ranking_category_id']!=cat:raise ValueError('BWF edition')
                members=[r['player1_model']]+([r['player2_model']] if doubles else [])
                if not all(p and p.get('id') and p.get('name_display_bold') for p in members):continue
                ids=[str(int(p['id'])) for p in members]
                if len(set(ids))!=len(ids):continue
                name=' / '.join(' '.join(unescape(re.sub('<[^>]*>','',p['name_display_bold'])).split()) for p in members)
                pid='bwf-'+'+'.join(sorted(ids))
                if pid in seen or not name or type(r['rank'])!=int or r['rank']<1:continue
                seen.add(pid)
                nation=' / '.join(dict.fromkeys((r.get(f'p{i+1}_country_model') or {}).get('name','') for i in range(len(ids))))
                rows.append([r['rank'],pid,name,float(r['points']),nation])
            if page==result['last_page']:break
        if page!=result['last_page'] or len(rows)<100 or rows[0][0]!=1 or any(a[0]>b[0] for a,b in zip(rows,rows[1:])):raise ValueError('BWF rankings')
        archive.setdefault(key,{})[day]=dict(key=key,date=day,mode='official',source=url+'1&drawCount=1',rows=rows)
        print('BWF',group,day,len(rows),flush=True)
    return archive

def tennis(day,rows,gender):
    players={}
    for rank,slug,name,country,points,*stamp in rows:
        if not slug or not name or type(rank)!=int or not 0<rank<=10000 or stamp and stamp[0]!=day:continue
        pid=slug if gender=='women' else 'https://www.tennisexplorer.com/player/'+slug+'/'
        value=[rank,name,points if type(points) in (int,float) else None,country or '']
        if pid in players and players[pid]!=value:players[pid]=None
        else:players[pid]=value
    players={k:v for k,v in players.items() if v}
    if len(players)<750 or min(v[0] for v in players.values())!=1 or dt.date.fromisoformat(day)>today():raise ValueError('Invalid tennis publication')
    return dict(date=day,players=players)
def women():
    rows=[]
    for page in range(26):
        if page:time.sleep(.8)
        batch=read(WTA.format(page))
        for r in batch:
            p=r['player']
            rows.append((r['ranking'],'wta-'+str(int(p['id'])),p['fullName'],p.get('countryCode'),r['points'],r['rankedAt'][:10]))
        if len(batch)<100:break
    else:raise ValueError('Partial WTA feed')
    return tennis(rows[0][-1],rows,'women')
def men(day):
    lib=runpy.run_path(str(ROOT/'scripts/tennis-net.py'))
    rows=[]
    for page in range(1,75):
        if page>1:time.sleep(1)
        raw=lib['fetch'](f'/ranking/atp-men/?date={day}&t=singles&page={page}')
        batch=lib['ranking_page'](raw,day,'singles')
        if rows and batch and rows[-1][0]>batch[0][0]:raise ValueError('ATP edition changed')
        rows.extend(batch)
        if len(batch)<50:break
    else:raise ValueError('Partial mens feed')
    return tennis(day,rows,'men')

def refresh(read_committed):
    updates={}
    def load(code):
        try:return json.loads(gzip.decompress(read_committed(DIR+code+'.json.gz')))
        except (KeyError,FileNotFoundError):return {}
    bd=load('BD');tn=load('TN')
    before=packed(bd)
    try:badminton(bd)
    except Exception as exc:print('::warning::BWF rank feed retained',type(exc).__name__)
    if packed(bd)!=before:updates[DIR+'BD.json.gz']=packed(bd)
    week=(today()-dt.timedelta(days=today().weekday())).isoformat()
    for sex in ('men','women'):
        if tn.get(sex,{}).get('date','')>=week:continue
        try:
            doc=men(week) if sex=='men' else women()
            if doc['date']>tn.get(sex,{}).get('date',''):
                tn[sex]=doc
                updates[DIR+'TN.json.gz']=packed(tn)
        except Exception as exc:print('::warning::Tennis ranks retained',sex,type(exc).__name__)
    return updates
