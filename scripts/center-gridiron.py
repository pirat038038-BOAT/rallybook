"""Adapt nflverse game records, licensed CC BY 4.0, with historical US lines
converted to decimal prices. Source https://github.com/nflverse/nflverse-data
Does not infer a quote time or a bookmaker from the kickoff.
"""
from pathlib import Path
from datetime import datetime,timezone,timedelta
from urllib.request import Request,urlopen
from zoneinfo import ZoneInfo
import argparse,csv,gzip,io,json,math,os,re

OUT=Path(__file__).resolve().parents[1]/'dist/center-feeds'
URL='https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv'
ET=ZoneInfo('America/New_York')
BKK=ZoneInfo('Asia/Bangkok')
UTC=timezone.utc
def iso(t):return t.astimezone(UTC).isoformat(timespec='seconds').replace('+00:00','Z')
def load(p):return json.loads(gzip.decompress(p.read_bytes()))
def number(v):
    try:
        n=float(v)
        if math.isfinite(n) and abs(n)<100000:return n
    except (ValueError,TypeError):pass

def decimal(v):
    n=number(v)
    if n and abs(n)>=100:return round(1+(n/100 if n>0 else -100/n),4)
def prices(row):
    v=[None]*9
    a,b=decimal(row.get('home_moneyline')),decimal(row.get('away_moneyline'))
    if a and b:v[0],v[2]=a,b
    a,b=decimal(row.get('home_spread_odds')),decimal(row.get('away_spread_odds'))
    spread=number(row.get('spread_line'))
    if a and b and spread is not None and abs(spread)<70:v[3:6]=[-spread,a,b]
    a,b=decimal(row.get('over_odds')),decimal(row.get('under_odds'))
    total=number(row.get('total_line'))
    if a and b and total and 0<total<150:v[6:9]=[a,b,total]
    return v if any(v) else None

def adapt(row,names,t):
    season=row['season']
    if not re.fullmatch(r'20\d\d',season) or not row['gametime']:return
    kickoff=datetime.fromisoformat(row['gameday']+'T'+row['gametime']).replace(tzinfo=ET)
    # The schedule includes a running score with no final flag. Keep recent
    # games on ESPN until the archive has had a full day to settle.
    if kickoff+timedelta(days=1)>t or not all(row[k+'_score'].isdigit() for k in ('home','away')):return
    teams=[row[k+'_team'] for k in ('home','away')]
    if not re.fullmatch(r'\d{4}_\d{2}_\w{2,3}_\w{2,3}',row['game_id']) or not row['game_id'].endswith(teams[1]+'_'+teams[0]):return
    name=dict(names,LA='Los Angeles Rams',OAK='Oakland Raiders',STL='St. Louis Rams',SD='San Diego Chargers',
              WAS='Washington Redskins' if season<'2020' else 'Washington Football Team' if season<'2022' else 'Washington Commanders')
    if teams[0]==teams[1] or not all(k in name for k in teams):return
    result=dict(id='nflverse-'+row['game_id'],provider='nflverse',source=URL,competition='NFL',country='USA',
                season=season,gender='Men',date=kickoff.astimezone(BKK).date().isoformat(),start=iso(kickoff),
                aId=teams[0],bId=teams[1],a=name[teams[0]],b=name[teams[1]],status='completed',checkedAt=iso(t),
                score=[int(row['home_score']),int(row['away_score'])],stadium=row['stadium'],referee=row['referee'],
                knockout=row['game_type']!='REG',stage=row['game_type'],round='Week '+row['week'],
                homeAwayVerified=row['location']=='Home',neutral=row['location']=='Neutral',espnId=row.get('espn'))
    q=prices(row)
    if q:result['odds']=[{'nflverse':q},{}]
    if row.get('home_qb_name') and row.get('away_qb_name'):
        result['startingQBs']=[row['home_qb_name'],row['away_qb_name']]
    return result

def refresh(full):
    target=OUT/'AF-history.json.gz'
    t=datetime.now(UTC)
    last=load(target) if target.exists() else {}
    if not full and last and t-datetime.fromisoformat(last['checkedAt'].replace('Z','+00:00'))<timedelta(hours=8):return
    saved={g['id']:g for g in last.get('matches',[])}
    names={v['abbreviation']:k for k,v in load(OUT/'AF.json.gz')['teams'].items()}
    with urlopen(Request(URL,headers={'User-Agent':'Rallybook/1.0'}),timeout=25) as fp:
        payload=fp.read(8_000_001)
        if len(payload)>8_000_000 or not fp.geturl().startswith('https://'):raise ValueError('unexpected schedule')
    checked=0
    for row in csv.DictReader(io.StringIO(payload.decode('utf-8-sig'))):
        try:g=adapt(row,names,t)
        except (ValueError,TypeError,KeyError,AttributeError):continue
        if not g:continue
        checked+=1
        old=saved.get(g['id'])
        if old:
            if any(old[k]!=g[k] for k in ('aId','bId','score','start')):continue
            if old.get('odds'):g['odds']=old['odds']
            if {**old,'checkedAt':g['checkedAt']}==g:continue
        saved[g['id']]=g
    if checked<5500:raise ValueError('Incomplete schedule')
    rows=sorted(saved.values(),key=lambda x:x['start'])
    print(len(rows),'NFL results',sum('odds' in x for x in rows),'with price records')
    obj=dict(sport='AF',checkedAt=iso(t),matches=rows,teams={},license='https://creativecommons.org/licenses/by/4.0/',credit='nflverse · times converted to Bangkok, US prices converted to decimal')
    temp=target.with_suffix('.tmp')
    temp.write_bytes(gzip.compress(json.dumps(obj,separators=(',',':')).encode(),mtime=0))
    os.replace(temp,target)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--backfill',action='store_true')
    mode.add_argument('--refresh',action='store_true')
    refresh(parser.parse_args().backfill)
