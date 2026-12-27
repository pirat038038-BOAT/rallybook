"""Bounded public ESPN matchup archive. No requests during staging."""
from pathlib import Path
from datetime import datetime,timezone
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit
import argparse,json,gzip,time
ROOT=Path(__file__).resolve().parents[1]
DST=ROOT/'data/primary-winner'
HOST='sports.core.api.espn.com'
def read(p):
    return json.loads(gzip.decompress(p.read_bytes())) if p.exists() else []
def prices(m,path,d):
    for item in d.get('items',[]):
        if str(item['provider']['id'])!='100' or item['provider']['name'].replace(' ','')!='DraftKings':continue
        if urlsplit(item['$ref']).path!=path+'/100':continue
        teams=[item['homeTeamOdds'],item['awayTeamOdds']]
        if not all(urlsplit(t['team']['$ref']).path.endswith('/teams/'+str(m[k+'Id'])) for k,t in zip('ab',teams)):continue
        a=[[t.get(phase,{}).get('moneyLine',{}).get('decimal') for t in teams] for phase in ('open','close')]
        if all(type(p) in (float,int) and 1<p<=1000 for pair in a for p in pair):return a

def collect(s,limit):
    p=DST/(s.lower()+'.json.gz');rows=read(p);seen={r['id']for r in rows}
    league={'IH':'hockey/leagues/nhl','BS':'baseball/leagues/mlb','AF':'football/leagues/nfl'}[s]
    if json.loads((ROOT/'data/sports-source-backoff.json').read_text()).get(HOST,{}).get('retryAfter',0)>time.time():return
    n=0
    for m in reversed(read(ROOT/('dist/center-feeds/'+s+'.json.gz'))['matches']):
        k=m['id']
        if k in seen or m.get('odds') or m['status']!='completed' or m['provider']!='ESPN':continue
        mid=k.split('-')[-1]
        if not mid.isdigit() or not k.startswith('espn-'+league.split('/')[0]+'-'):continue
        path=f'/v2/sports/{league}/events/{mid}/competitions/{mid}/odds'
        source='https://'+HOST+path
        n+=1
        try:
            time.sleep(.5)
            with urlopen(Request(source,headers={'User-Agent':'Rallybook/1.0'}),timeout=6) as res:
                if res.url!=source:break
                data=json.loads(res.read(1400000))
            pair=prices(m,path,data)
            if pair:
                for i,v in enumerate(pair):
                    rows.append(dict(id=k,start=m['start'],a=m['a'],b=m['b'],score=m['score'],provider='ESPN',book='DraftKings',source=source,checkedAt=datetime.now(timezone.utc).isoformat(timespec='seconds'),prices=v,phase=str(i),at=None))
        except HTTPError as e:
            if e.code in [401,403,429]:break
        except (ValueError,TypeError,OSError,KeyError,AttributeError):pass
        if n>=limit:break
    if rows:
        DST.mkdir(parents=True,exist_ok=True)
        p.write_bytes(gzip.compress(json.dumps(rows,separators=(',',':')).encode(),mtime=0))
    print(s,n,len(rows),flush=True)
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--sport',choices=['AF','BS','IH'],default='IH')
    arg.add_argument('--limit',type=int,default=12)
    opts=arg.parse_args()
    collect(opts.sport,min(opts.limit,100))
