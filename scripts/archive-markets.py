"""Pin verified MIT-licensed game and price data. Never treat a poll as a closing time."""
import csv,gzip,io,json,re,time,zipfile
from collections import defaultdict
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
BASE='data/season-gaps/'
USER='archangel0x01'
API='https://www.kaggle.com/api/v1/datasets/'
PAGE='https://www.kaggle.com/datasets/'+USER+'/'
TH=timezone(timedelta(hours=7))
SOURCES={
 'fb':'football-odds-movements-2018-2026',
 'italy':'italy-serie-a2-basketball-odds-and-box-scores',
 'wnba':'wnba-odds-movements-and-box-scores',
 'china':'china-cba-basketball-odds-and-box-scores',
 'eur':'european-club-basketball-results-and-odds',
 'nfl':'nfl-sportsbook-odds-and-results',
 'mlb':'mlb-sportsbook-odds-and-results',
 'mma':'ufc-fight-results-and-betting-props','na':'nba-nhl-and-college-basketball-results-and-odds'}
ROUTES={
 'ENG-PL':'FB-E0','ENG-CH':'FB-E1','FRA-L1':'FB-F1','ITA-SA':'FB-I1','ESP-LL':'FB-SP1',
 'GER-BL':'FB-D1','NED-ED':'FB-N1','POR-LP':'FB-P1','SCO-PR':'FB-SC0',
 'JPN-J1':'FB-G0103','JPN-J2':'FB-XFBA8C9EBE17','KOR-K1':'FB-FB0109','USA-MLS':'FB-G0185',
 'UEFA-CL':'FB-G0416','UEFA-EL':'FB-G0417','UEFA-ECL':'FB-G0418','UEFA-NL':'FB-G0509',
 'ENG-FAC':'FB-FAC','ENG-EFL':'FB-G0448','GER-DFB':'FB-G0456','ITA-CI':'FB-G0460','ESP-CDR':'FB-G0452',
 'ARG-PD':'FB-G0228','AUS-AL':'FB-G0254','CON-LIB':'FB-G0428','MEX-LMX':'FB-G0193','BRA-SA':'FB-G0221',
 'Italy Serie A2':'BB-XBB0222','WNBA':'BB-WNBA','China CBA':'BB-XBB7C0BF4CB7','Germany BBL':'BB-XBB52BCC0E4E','Spain ACB':'BB-XBB0037',
 'France Pro A':'BB-DBBD4F2F13A5','France Pro B':'BB-XBBAC20A9CEC','Italy Serie A':'BB-XBB0041',
 'EuroLeague':'BB-XBB0240','EuroCup':'BB-XBB0241','NBA':'BB-NBA','NHL':'IH-IHNHL',
 'nfl':'AF-AFNFL','mlb':'BS-BSMLB'}
PREFERENCE=['Pinnacle','Bet365','bet365','SBOBET','Singbet','ESPN BET','DraftKings','BetMGM','Unibet']

def rank(book):
    return PREFERENCE.index(book) if book in PREFERENCE else 99

def instant(v):
    if not v:return None
    d=datetime.fromisoformat(v.replace('Z','+00:00'))
    if not d.tzinfo:raise ValueError('timezone needed')
    return d

def prices(*raw):
    try:p=list(map(float,raw))
    except (TypeError,ValueError):return None
    if all(1<x<=10000 for x in p) and .9<=sum(1/x for x in p)<=1.55:return p

def season(label):
    if re.fullmatch(r'\d{4}',label):return label
    if re.fullmatch(r'\d{4}[-/](\d{2}|\d{4})',label) and int(label[-2:])==(int(label[:4])+1)%100:
        return label[:4]+'/'+label[-2:]

def games(src,records):
    for r in records:
        fb=src=='fb'
        div=ROUTES.get(r.get('comp_key') or r.get('competition') or src)
        year=season(r['season'])
        if not div or not year or r.get('status','Final')!='Final':continue
        a,b=r['home_team'],r['away_team']
        if src=='wnba':a,b=a.removesuffix(' W'),b.removesuffix(' W')
        if a==b or not a or not b or max(len(a),len(b))>125:continue
        try:
            x,y=[int(r['ft_'+k] if fb else r[k+'_score']) for k in ('home','away')]
            start=r.get('kickoff_utc') or r.get('start_time_utc') or None
            at=instant(start)
            day=at.astimezone(TH).date() if at else date.fromisoformat(r['date'])
        except (KeyError,ValueError,TypeError):continue
        if min(x,y)<0 or max(x,y)>300 or not int(year[:4])-1<=day.year<=int(year[:4])+1:continue
        if div[:2] in ('BB','BS','IH') and x==y:continue
        if div[:2]=='BB' and min(x,y)==0:continue
        stage=r.get('stage') or r.get('round') or r.get('season_type') or ''
        mid=r.get('match_id') or r['game_id']
        if mid.isdigit():
            row=[mid,div,year,str(day),start,a,b,x,y,stage,None]
            if src=='na' and div=='BB-NBA' and not r.get('avg_draw_odds'):
                boundary(row,'เฉลี่ยตามต้นทาง',None,prices(r['avg_home_odds'],r['avg_away_odds']))
            yield mid,row


def boundary(row,book,opening,closing,op=None,cl=None,last=None):
    # Only explicit close_time_utc can populate the closed-at column. A
    # matching final tick has a different meaning even at the same price.
    if not book or len(book)>75 or not closing:return
    try:
        kick=instant(row[4])
        times=[instant(t) for t in (op,cl,last) if t]
        if times!=sorted(times):return
        if times and (times[-1]>kick if kick else times[-1].date()>date.fromisoformat(row[3])+timedelta(days=1)):return
        if times and (date.fromisoformat(row[3])-times[0].date()).days>550:return
    except (TypeError,ValueError):return
    q=[book,opening,closing,op,cl,last]
    def order(v):
        return (not bool(v[3] and v[4]),not bool(v[3]),not bool(v[1]),rank(v[0]),v[0])
    if row[-1] is None or order(q)<order(row[-1]):row[-1]=q

def endpoints(stream):
    # Verify the source sequence for each game/book. A truncated sequence
    # cannot establish the price trajectory.
    header=next(stream).rstrip()
    if header!=b'match_id,bookmaker,ts_utc,seq,home,draw,away,phase':raise ValueError('unexpected market schema')
    state={}
    for line in stream:
        mid,book,t,seq,*_=line.split(b',',4)
        key=mid,book
        value=state.get(key)
        if value is None:state[key]=[line,line,int(seq),t]
        elif int(seq)>value[2] and value[3]<=t:
            value[1:]=line,int(seq),t
        else:raise ValueError('sequence conflict')
    for a,b,*_ in state.values():yield a,b

def football(data,ticks,quotes):
    check={}
    for a,b in ticks:
        mid,book,op,seq,*p,phase=a.decode().strip().split(',')
        end,name,last,step,*c,tag=b.decode().strip().split(',')
        if mid!=end or name!=book or seq!='0' or phase!='open' or tag!='prematch' or int(step)<1:continue
        check[mid,book]=prices(*p),prices(*c),op,last
    for r in quotes:
        mid,book=r['match_id'],r['bookmaker']
        if mid not in data:continue
        first,final=[prices(*(r[k+'_1x2_'+side] for side in ('home','draw','away'))) for k in ('open','close')]
        v=check.get((mid,book))
        if first and final and v and v[:2]==(first,final):
            boundary(data[mid],book,first,final,v[2],None,v[3])

def compile_records(src,read,ticks=None):
    if src=='mma':
        chosen={}
        for r in read('fights'):
            if r['result'] not in ('fighter_1','fighter_2') or r[r['result']]!=r['winner']:continue
            chosen[r['fight_id']]=[r['fight_id'],'MMA',r['date'][:4],r['date'],None,r['fighter_1'],r['fighter_2'],r['winner'],None,'',None]
        for q in read('odds'):
            row=chosen.get(q['fight_id'])
            if (not row or q['market']!='moneyline' or q['line'] or q['selection_1']!=row[5] or q['selection_2']!=row[6]):continue
            values=prices(q['odds_1'],q['odds_2'])
            if values and (not row[-1] or rank(q['bookmaker'])<rank(row[-1][0])):
                row[-1]=[q['bookmaker'],'archive',values]
        return [x for x in chosen.values() if x[-1]]
    data=dict(games(src,read('matches' if src=='fb' else 'games')))
    if src=='fb':
        football(data,ticks,read('match_closing'))
    elif src in ('eur','china','wnba','italy'):
        for r in read('odds_open_close'):
            row=data.get(r['game_id'])
            if not row or r['market']!='moneyline' or not r['open_time_utc'] or not r['close_time_utc']:continue
            a,b=[prices(r[k+'_home_odds'],r[k+'_away_odds']) for k in ('open','close')]
            if a and b:boundary(row,r['bookmaker'],a,b,r['open_time_utc'],r['close_time_utc'])
    elif src in ('mlb','nfl'):
        pairs=defaultdict(dict)
        for r in read('bookmaker_odds'):
            if r['market']=='moneyline' and r['price_type'] in ('open','close'):
                pairs[r['game_id'],r['bookmaker']][r['price_type']]=prices(r['home_odds'],r['away_odds'])
        for (mid,book),pair in pairs.items():
            if mid in data and pair.get('close'):boundary(data[mid],book,pair.get('open'),pair['close'])
    elif src=='na':
        for r in read('closing_odds'):
            row=data.get(r['game_id'])
            if not row or r['market']!='moneyline' or r['draw_odds'] or r['line_active']=='False':continue
            boundary(row,r['bookmaker'],None,prices(r['home_odds'],r['away_odds']),last=r['last_update_utc'] or None)
    return list(data.values())

def packed(rows):
    return gzip.compress(json.dumps(rows,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),compresslevel=5,mtime=0)
def path(src):return BASE+'market-'+src+'.json.gz'

def download(src,kind=None):
    url=API+('view/' if not kind else 'download/')+USER+'/'+SOURCES[src]+('/'+kind+'.csv' if kind else '')
    request=Request(url,headers={'User-Agent':'Rallybook/1.0 (sports archive verification)'})
    with urlopen(request,timeout=60) as response:
        host=urlsplit(response.geturl())
        if host.scheme!='https' or host.hostname not in ('www.kaggle.com','storage.googleapis.com'):raise ValueError('invalid archive host')
        maximum=(820_000_000 if kind=='odds_1x2' else 60_000_000 if kind else 600_000)
        raw=response.read(maximum+1)
        if len(raw)>maximum:raise ValueError('size limit')
        return raw

def refresh(read_committed):
    statefile=BASE+'market-index.json'
    state=json.loads(read_committed(statefile))
    now=int(time.time())
    if now<state['next']:return {}
    gates=json.loads(read_committed('data/sports-source-backoff.json'))
    if any(float(gates.get(host,{}).get('retryAfter',0))>now for host in ('www.kaggle.com','storage.googleapis.com')):return {}
    src=list(SOURCES)[state['turn']%len(SOURCES)]
    state.update(next=now+86400,turn=state['turn']+1)
    changes={}
    try:
        info=json.loads(download(src))
        if info['licenseName']!='MIT' or info['ref']!=USER+'/'+SOURCES[src]:raise ValueError('metadata')
        version=int(info['currentVersionNumber'])
        if version>state['versions'][src]:
            def read(name):
                return csv.DictReader(io.TextIOWrapper(io.BytesIO(download(src,name)),encoding='utf-8-sig'))
            ticks=endpoints(io.BytesIO(download(src,'odds_1x2'))) if src=='fb' else None
            proposal=compile_records(src,read,ticks)
            previous=json.loads(gzip.decompress(read_committed(path(src))))
            index={tuple(row[1:4]+row[5:9]):row[-1] for row in proposal}
            for row in previous:
                replacement=index[tuple(row[1:4]+row[5:9])]
                old=row[-1]
                if old and (not replacement or any(old[i] and not replacement[i] for i in range(1,5))):
                    raise ValueError('incomplete quote')
            if proposal!=previous:changes[path(src)]=packed(proposal)
            state['versions'][src]=version
    except Exception as err:print('Retaining verified market archive',src,type(err).__name__)
    changes[statefile]=json.dumps(state,sort_keys=True).encode()
    return changes
