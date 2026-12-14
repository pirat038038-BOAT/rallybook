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
# Scope-reviewed against retained CI mapping report 49222157031 (artifact 16720608773).
# Candidates, not a declaration of live availability. Require explicit opt-in
# and a response league identity check before accepting any event.
REVIEWED={
    'FB0004':('soccer/esp.w.1','Spain','Liga F','Women',('liga f','spanish liga f','spanish primera división femenina','spanish primera division femenina','spanish primera division women')),
    'FB0005':('soccer/ita.1','Italy','Serie A','Men',('italian serie a','serie a')),
    'FB0014':('soccer/ned.w.1','Netherlands','Vrouwen Eredivisie','Women',('dutch vrouwen eredivisie','vrouwen eredivisie','dutch womens eredivisie','dutch women\'s eredivisie')),
}
def bindings(master,include_reviewed=False):
    found={l['id']:l for l in master if l.get('priority')=='A'}
    out={k:v for k,v in INITIAL.items() if k in found}
    if include_reviewed:
        for mid,(feed,country,name,gender,_) in REVIEWED.items():
            l=found.get(mid)
            if l and (l.get('country'),l.get('name'),l.get('gender'))==(country,name,gender):
                out[mid]=feed
    return out



def plan(master,today,days,limit,offset,include_reviewed=False,league_ids=None):
    eligible=bindings(master,include_reviewed)
    if league_ids is not None:
        if not set(league_ids)<=set(eligible):raise ValueError('Unreviewed or unavailable league ID')
        eligible={k:v for k,v in eligible.items() if k in league_ids}
    jobs=[]
    for i in range(days):
        day=today+dt.timedelta(days=i)
        for mid,feed in eligible.items():
            jobs.append(dict(leagueId=mid,feed=feed,providerDate=day.isoformat()))
    return jobs[offset:offset+limit]


def parse(doc,job,league,checked):
    feed=job['feed'];slug=feed.split('/')[1]
    if not isinstance(doc,dict) or not isinstance(doc.get('leagues'),list) or len(doc['leagues'])!=1 or not isinstance(doc['leagues'][0],dict) or doc['leagues'][0].get('slug')!=slug or not isinstance(doc.get('events'),list):
        raise ValueError('Unverified league response')
    if job['leagueId'] in REVIEWED:
        expected=REVIEWED[job['leagueId']]
        if feed!=expected[0] or (league.get('country'),league.get('name'),league.get('gender'))!=expected[1:4]:raise ValueError('Master scope mismatch')
        label=doc['leagues'][0].get('name')
        if not isinstance(label,str) or ' '.join(label.casefold().split()) not in expected[4]:raise ValueError('Unverified provider league name')
    if job['leagueId']!=league.get('id') or league.get('priority')!='A':raise ValueError('League identity mismatch')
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
            event_year=e.get('season',{}).get('year');league_year=doc['leagues'][0].get('season',{}).get('year')
            if event_year is not None and league_year is not None and event_year!=league_year:raise ValueError()
            year=event_year if event_year is not None else league_year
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


def consolidate(results):
    # The same event can appear in adjacent provider-date responses. Merge
    # identical identities only; conflicts are retained as review evidence.
    groups=collections.defaultdict(list)
    for result in results:
        if result.get('status')!='observed':continue
        for row in result.get('rows',[]):
            groups[row['id']].append(row)
    accepted=[];conflicts=[];duplicates=0
    for mid,rows in groups.items():
        signatures=set()
        for r in rows:
            stamp=dt.datetime.fromisoformat(r['start']).timestamp()
            signatures.add((r['leagueId'],r['feed'],r['seasonYear'],stamp,r['aId'],r['bId'],r['date'],r['status']))
        if len(signatures)!=1:
            conflicts.append(dict(matchId=mid,observations=rows));continue
        latest=max(rows,key=lambda r:dt.datetime.fromisoformat(r['checkedAt']))
        accepted.append(latest);duplicates+=len(rows)-1
    accepted.sort(key=lambda r:(dt.datetime.fromisoformat(r['start']).timestamp(),r['id']))
    return dict(matches=accepted,acceptedMatches=len(accepted),identicalDuplicates=duplicates,conflictingMatches=len(conflicts),conflicts=conflicts)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--days',type=int,choices=range(1,31),default=14)
    p.add_argument('--max-requests',type=int,choices=range(1,5),default=2)
    p.add_argument('--offset',type=int,default=0)
    p.add_argument('--include-reviewed',action='store_true',help='Include three retained-evidence candidates; responses require identity validation')
    p.add_argument('--league',action='append',help='Restrict to a specific reviewed League ID (repeatable)')
    p.add_argument('--execute',action='store_true',help='Explicitly enable bounded provider requests')
    a=p.parse_args()
    if a.offset<0:p.error('offset must be nonnegative')
    master=json.loads((ROOT/'dist/football-league-master.json').read_text())['competitions']
    leagues={l['id']:l for l in master}
    now=dt.datetime.now(dt.timezone.utc)
    try:jobs=plan(master,now.astimezone(TZ).date(),a.days,a.max_requests,a.offset,a.include_reviewed,a.league)
    except ValueError as e:p.error(str(e))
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
    print(json.dumps(dict(mode='staging' if a.execute else 'planOnly',jobs=jobs,results=results,consolidated=consolidate(results),networkRequests=attempts,
        canonicalWrites=0,scope='explicit existing bindings and opt-in retained-evidence candidates; provider-date samples only',candidateOptIn=a.include_reviewed,publicationAuthorized=False),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
