"""Attach previously unused, dated market fields to the original archive IDs.

The archive exposes BB average prices even when no complete bookmaker time
series exists. Last-listed MLB moneylines do not imply a closing quote or time.
"""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone,date
import csv,io,json,re,runpy,time,zipfile

HERE=Path(__file__).resolve().parent
BASE='data/history-markets/'
market=runpy.run_path(str(HERE/'archive-markets.py'))
util=runpy.run_path(str(HERE/'history-odds-source.py'))
SOURCES={'BB':('eur','china','wnba','italy'),'BS':('mlb',),'AF':('nfl',)}
ALL=sum(SOURCES.values(),())
read=util['read']

def candidates(src,load):
    rows={}
    bad=set()
    def add(mid,q):
        if mid in rows and rows[mid]!=q:bad.add(mid)
        rows[mid]=q
    if src in ('mlb','nfl'):
        quotes=defaultdict(dict)
        for row in load('bookmaker_odds'):
            if row['market']!='moneyline' or row['price_type']!='last_listed' or row['line']:continue
            book=row['bookmaker'].strip()
            q=market['prices'](row['home_odds'],row['away_odds'])
            if not book or len(book)>60 or not util['valid'](q,src):continue
            # Verify the listed American lines when both are present.
            if row.get('home_american') and row.get('away_american'):
                expected=util['american'](row['home_american'],row['away_american'])
                if not expected or any(abs(p-v)>.002 for p,v in zip(q,expected)):continue
            books=quotes[row['game_id']]
            if book in books and books[book]!=q:books[book]=None
            else:books[book]=q
        for mid,books in quotes.items():
            eligible=[b for b in books if books[b]]
            if not eligible:continue
            b=min(eligible,key=lambda b:(market['rank'](b),b))
            add(mid,[b,books[b]])
    else:
        for row in load('games'):
            q=market['prices'](row['avg_home_odds'],row['avg_away_odds'])
            if row.get('avg_draw_odds') or not util['valid'](q,src):continue
            add(row['game_id'],['เฉลี่ยหลายเจ้า',q])
    return {k:v for k,v in rows.items() if k not in bad}

def compile_prices(src,version,load,base):
    by_id=candidates(src,load)
    # Verify provider ID plus division, season, day, kickoff, teams and result.
    eligible={r[0]:r[1:9] for r in base if r[-1] is None and r[0] in by_id}
    hits={}
    seen=set()
    for mid,r in market['games'](src,load('games')):
        if mid in seen:
            hits.pop(mid,None)
            continue
        seen.add(mid)
        if eligible.get(mid)==r[1:9]:hits[mid]=r[1:9]+by_id[mid]
    return dict(version=version,rows=hits)

def apply(code,meta,records,now):
    count=0
    for src in SOURCES.get(code,()):
        packet=read(util['read_disk'],BASE+src+'.json.gz')
        if not packet:continue
        href=market['PAGE']+market['SOURCES'][src]+'/versions/'+str(packet['version'])
        prefix='market-'+src+'-'
        for uid,group in records.items():
            for r in group:
                if r.get('prices') or r.get('status')!='completed' or not r['id'].startswith(prefix):continue
                mid=r['id'][len(prefix):]
                saved=packet['rows'].get(mid)
                if not saved:continue
                div,season,day,start,a,b,x,y,book,odds=saved
                if (meta[uid]['division']!=div or meta[uid]['season']!=season or day!=r['date']
                    or start!=r.get('start') or a!=r['a'] or b!=r['b'] or a==b
                    or util['points'](r)!=(x,y) or x==y or r.get('winner')!=('a' if x>y else 'b')
                    or not util['valid'](odds,code) or not day<str(now.astimezone(market['TH']).date())):continue
                label=book+' · ล่าสุดที่บันทึก' if src in ('mlb','nfl') else book
                if util['attach'](r,href,'archangel0x01 · Kaggle',label,odds):
                    r['quoteKind']='lastListed' if src in ('mlb','nfl') else 'average'
                    count+=1
    if code=='BB':count+=nba_apply(meta,records,read(util['read_disk'],NBA_FILE))
    return count

def refresh(read_committed):
    # Run only after the existing licensed fixtures importer pins a new edition.
    ids=read(read_committed,market['BASE']+'market-index.json')['versions']
    state=read(read_committed,BASE+'checkpoint.json')
    now=int(time.time())
    if state.get('next',0)>now:return {}
    policies=read(read_committed,'data/sports-source-backoff.json')
    if any(policies.get(k,{}).get('retryAfter',0)>now for k in ('www.kaggle.com','storage.googleapis.com')):return {}
    for src in ALL:
        path=BASE+src+'.json.gz'
        old=read(read_committed,path)
        if ids[src]<=old.get('version',0):continue
        result={BASE+'checkpoint.json':json.dumps({'next':now+86400}).encode()}
        try:
            detail=json.loads(market['download'](src))
            if (detail.get('ref')!=market['USER']+'/'+market['SOURCES'][src] or detail.get('licenseName')!='MIT'
                    or ids[src]!=detail.get('currentVersionNumber')):continue
            files={}
            def load(name):
                if name not in files:files[name]=market['download'](src,name)
                return csv.DictReader(io.TextIOWrapper(io.BytesIO(files[name]),encoding='utf-8-sig'))
            base=read(read_committed,market['path'](src))
            proposal=compile_prices(src,ids[src],load,base)
            # Keep the earlier evidence if any quote is missing without a replacement.
            covered={row[0] for row in base if row[-1]}
            if not set(old.get('rows',{})).issubset(covered|set(proposal['rows'])):return result
            result[path]=util['packed'](proposal)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            print('Retaining historical prices',src,type(exc).__name__)
        return result
    # The NBA archive has no new moneylines after 2022 in the initial
    # release. Check for historical additions at most once a week.
    result={BASE+'checkpoint.json':json.dumps({'next':now+7*86400}).encode()}
    try:
        info=json.loads(util['download'](util['KAGGLE']+'view/'+NBA,1_000_000))
        old=read(read_committed,NBA_FILE)
        ver=info.get('currentVersionNumber')
        if (info.get('ref')==NBA and info.get('licenseName')=='CC0: Public Domain'
                and type(ver)==int and ver>old.get('version',0)):
            proposal=nba_compile(util['download'](util['KAGGLE']+'download/'+NBA+'?datasetVersionNumber='+str(ver),5_000_000),ver)
            kept={tuple(r[:6]) for r in proposal['rows']}
            if kept and all(tuple(r[:6]) in kept for r in old.get('rows',[])):
                result[NBA_FILE]=util['packed'](proposal)
    except (ValueError,OSError,KeyError,zipfile.BadZipFile) as e:
        print('Keeping NBA prices',type(e).__name__)
    return result

# Both archives use the present-day franchise name for the older NBA seasons.
# No joins to other competitions, and no extrapolation from spreads or totals.
NBA='cviaxmiwnptr/nba-betting-data-october-2007-to-june-2024'
NBA_FILE=BASE+'nba.json.gz'
CLUBS=dict(zip(
    'atl bkn bos cha chi cle dal den det gs hou ind lac lal mem mia mil min no ny okc orl phi phx por sa sac tor utah wsh'.split(),
    ('Atlanta Hawks|Brooklyn Nets|Boston Celtics|Charlotte Hornets|Chicago Bulls|Cleveland Cavaliers|Dallas Mavericks|Denver Nuggets|Detroit Pistons|Golden State Warriors|Houston Rockets|Indiana Pacers|Los Angeles Clippers|Los Angeles Lakers|Memphis Grizzlies|Miami Heat|Milwaukee Bucks|Minnesota Timberwolves|New Orleans Pelicans|New York Knicks|Oklahoma City Thunder|Orlando Magic|Philadelphia 76ers|Phoenix Suns|Portland Trail Blazers|San Antonio Spurs|Sacramento Kings|Toronto Raptors|Utah Jazz|Washington Wizards').split('|'),strict=True))

def nba_compile(raw,version):
    output=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        candidates=[v for v in z.infolist() if re.fullmatch(r'nba_2008-20\d\d\.csv',v.filename)]
        if len(candidates)!=1 or candidates[0].file_size>12_000_000:raise ValueError('Unexpected NBA file')
        with z.open(candidates[0]) as stream:
            for r in csv.DictReader(io.TextIOWrapper(stream,encoding='utf-8-sig')):
                q=util['american'](r['moneyline_home'],r['moneyline_away'])
                if not q or (r['regular']=='True')==(r['playoffs']=='True'):continue
                a,b=CLUBS.get(r['home']),CLUBS.get(r['away'])
                if not a or not b or a==b:continue
                x,y=int(r['score_home']),int(r['score_away'])
                if min(x,y)<1 or x==y:continue
                day=date.fromisoformat(r['date'])
                output.append([str(day),int(r['season']),a,b,x,y,q])
    return dict(version=version,rows=output)

def nba_apply(meta,records,doc):
    from datetime import timedelta
    if not doc:return 0
    index=defaultdict(list)
    for day,year,a,b,x,y,q in doc['rows']:
        if util['valid'](q,'BB'):
            index[year,a,b].append((date.fromisoformat(day),x,y,q))
    targets=defaultdict(list)
    for uid,rows in records.items():
        if meta[uid]['division']!='BB-NBA':continue
        year=int(meta[uid]['season'][:4])+1
        for r in rows:
            if (r.get('status')!='completed' or r.get('dateBasis')!='source' or r.get('start')
                or not r['id'].startswith('market-na-')):continue
            # The NBA odds archive uses US dates, our source dates can be the
            # following day. Disallow a repeated matchup anywhere in this window.
            day=date.fromisoformat(r['date'])
            key=(year,r['a'],r['b'])
            options=[t for t in index.get(key,()) if t[0] in (day,day-timedelta(days=1))]
            if len(options)!=1:continue
            d,x,y,q=options[0]
            if util['points'](r)!=(x,y) or r.get('winner')!=('a' if x>y else 'b'):continue
            targets[key,d].append((r,q))
    href='https://www.kaggle.com/datasets/'+NBA+'/versions/'+str(doc['version'])
    return sum(util['attach'](r,href,'cviaxmiwnptr · CC0','NBA · Moneyline',q)
               for games in targets.values() if len(games)==1 for r,q in games)
