"""Bounded, opt-in ESPN league-specific fixture staging for Priority A.
No canonical writes. A provider calendar day is not proof of a complete Bangkok day.
"""
import argparse
import collections
import datetime as dt
import json
import re
import time
import urllib.request
import urllib.error
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
# Existing explicit league bindings in dist/football.js. Other IDs require review.
INITIAL={'FB0001':'soccer/eng.1','FB0002':'soccer/eng.w.1'}


def plan(master,today,days,limit,offset):
    leagues={l['id']:l for l in master if l.get('priority')=='A'}
    jobs=[]
    for i in range(days):
        day=today+dt.timedelta(days=i)
        for mid,feed in INITIAL.items():
            if mid in leagues:
                jobs.append(dict(leagueId=mid,feed=feed,providerDate=day.isoformat()))
    return jobs[offset:offset+limit]


def parse(doc,job,league,checked):
    feed=job['feed'];slug=feed.split('/')[1]
    if not isinstance(doc,dict) or not isinstance(doc.get('leagues'),list) or len(doc['leagues'])!=1 or not isinstance(doc['leagues'][0],dict) or doc['leagues'][0].get('slug')!=slug or not isinstance(doc.get('events'),list):
        raise ValueError('Unverified league response')
    events=doc['events']
    counts=collections.Counter(e.get('id') for e in events if isinstance(e,dict) and isinstance(e.get('id'),str))
    rows=[];rejected=0
    for e in events:
        try:
            mid=e['id']
            if not isinstance(mid,str) or not re.fullmatch(r'[1-9][0-9]*',mid) or counts[mid]!=1:raise ValueError()
            start=dt.datetime.fromisoformat(e['date'].replace('Z','+00:00'))
            if start.utcoffset() is None:raise ValueError()
            comps=e['competitions']
            if not isinstance(comps,list) or len(comps)!=1:raise ValueError()
            c=comps[0];people=c['competitors']
            if not isinstance(people,list) or len(people)!=2 or {p['homeAway'] for p in people}!={'home','away'}:raise ValueError()
            home,away=sorted(people,key=lambda p:p['homeAway'],reverse=True)
            ids=[p['id'] for p in (home,away)]
            if not all(isinstance(v,str) and re.fullmatch(r'[1-9][0-9]*',v) for v in ids) or ids[0]==ids[1]:raise ValueError()
            names=[p['team']['displayName'] for p in (home,away)]
            if not all(isinstance(v,str) and v.strip() for v in names) or any(p['team'].get('id') not in (None,p['id']) for p in (home,away)):raise ValueError()
            status=c.get('status',e.get('status',{})).get('type',{})
            if status.get('state')!='pre' or status.get('completed') is True or c.get('timeValid') is False or re.search(r'CANCEL|POSTPON|SUSPEND|TBD',str(status.get('name','')),re.I) or start<=checked:raise ValueError()
            year=e.get('season',{}).get('year') or doc['leagues'][0].get('season',{}).get('year')
            if type(year) is not int or not 1900<=year<=2200:raise ValueError()
            local=start.astimezone(TZ)
            # Provider calendar date may differ from Bangkok by one day; reject unrelated dates.
            if abs((local.date()-dt.date.fromisoformat(job['providerDate'])).days)>1:raise ValueError()
            rows.append(dict(leagueId=league['id'],id='espn-football-'+mid,provider='ESPN',feed=feed,seasonYear=year,
                date=local.date().isoformat(),time=local.strftime('%H:%M'),start=start.isoformat(),aId=ids[0],bId=ids[1],a=names[0],b=names[1],
                country=league['country'],competition=league['name'],gender=league['gender'].lower(),status='scheduled',checkedAt=checked.isoformat(),
                source='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/scoreboard?dates='+job['providerDate'].replace('-','')+'&limit=1000'))
        except (KeyError,TypeError,ValueError,AttributeError,OverflowError):rejected+=1
    return dict(rows=rows,rejected=rejected,observedEvents=len(events),possiblyTruncated=len(events)>=1000)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--days',type=int,choices=range(1,31),default=14)
    p.add_argument('--max-requests',type=int,choices=range(1,5),default=2)
    p.add_argument('--offset',type=int,default=0)
    p.add_argument('--execute',action='store_true',help='Explicitly enable bounded provider requests')
    a=p.parse_args()
    if a.offset<0:p.error('offset must be nonnegative')
    master=json.loads((ROOT/'dist/football-league-master.json').read_text())['competitions']
    leagues={l['id']:l for l in master}
    now=dt.datetime.now(dt.timezone.utc)
    jobs=plan(master,now.astimezone(TZ).date(),a.days,a.max_requests,a.offset)
    results=[];attempts=0
    if a.execute:
        for job in jobs:
            url='https://site.api.espn.com/apis/site/v2/sports/'+job['feed']+'/scoreboard?dates='+job['providerDate'].replace('-','')+'&limit=1000'
            attempts+=1
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Rallybook/1.0'}),timeout=9) as r:
                    payload=r.read(8*1024*1024+1)
                    if len(payload)>8*1024*1024:raise ValueError('Response too large')
                result=parse(json.loads(payload),job,leagues[job['leagueId']],dt.datetime.now(dt.timezone.utc))
                results.append(dict(job,status='observed',**result))
            except urllib.error.HTTPError as e:
                results.append(dict(job,status='httpError',httpStatus=e.code))
                if e.code in (401,403,429,503):break
            except (OSError,ValueError,TypeError,KeyError):
                results.append(dict(job,status='unavailable'))
            time.sleep(1)
    print(json.dumps(dict(mode='staging' if a.execute else 'planOnly',jobs=jobs,results=results,networkRequests=attempts,
        canonicalWrites=0,scope='two existing explicit ESPN bindings; provider-date samples only'),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
