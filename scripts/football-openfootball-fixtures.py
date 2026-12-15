"""Read pinned current-season fixtures, separately from confirmed Bangkok boards."""
import argparse,collections,datetime as dt,gzip,hashlib,json,pathlib,re,runpy,tempfile
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-openfootball-stage.py'))
SCOPE=M['SCOPE'];SEASON='2026-27'
def inventory(snapshot,master,anchor,days=30):
    if type(days) is not int or not 1<=days<=30 or type(anchor) is not dt.date:raise ValueError('Invalid window')
    if snapshot.get('schema')!=1 or snapshot.get('repository')!=M['REPO'] or snapshot.get('season')!=SEASON or not re.fullmatch(r'[0-9a-f]{40}',snapshot.get('commit','')):raise ValueError('Invalid snapshot')
    sources=snapshot.get('sources')
    if not isinstance(sources,list) or len(sources)!=len(SCOPE) or {s['leagueId'] for s in sources}!=set(SCOPE):raise ValueError('Invalid source scope')
    registry={l['id']:l for l in master};rows=[];leagues=[];end=anchor+dt.timedelta(days=days-1)
    for s in sources:
        lid=s['leagueId'];code,title,country=SCOPE[lid];l=registry[lid]
        if l['priority']!='A' or l['gender']!='Men' or l['country']!=country or s['path']!=SEASON+'/'+code+'.json':raise ValueError('Invalid league')
        if M['blob_sha'](s['raw'])!=s['blobSha']:raise ValueError('Blob mismatch')
        doc=json.loads(s['raw'])
        if doc.get('name')!=title.replace('2025/26','2026/27') or not isinstance(doc.get('matches'),list):raise ValueError('Invalid native title')
        report=dict(leagueId=lid,sourceRows=len(doc['matches']),inWindow=0,accepted=0,withLocalTime=0,withoutLocalTime=0,scoredInWindow=0,invalid=0,duplicate=0)
        candidates=[]
        for m in doc['matches']:
            if not isinstance(m,dict):report['invalid']+=1;continue
            try:
                date=dt.date.fromisoformat(m.get('date',''))
                if date.isoformat()!=m['date'] or not dt.date(2026,7,1)<=date<=dt.date(2027,7,31):raise ValueError()
            except (ValueError,TypeError):report['invalid']+=1;continue
            if not anchor<=date<=end:continue
            report['inWindow']+=1
            if m.get('score') is not None:report['scoredInWindow']+=1;continue
            a,b=(m.get(k) for k in ('team1','team2'))
            if not all(isinstance(x,str) and x.strip() for x in (a,b)) or a.strip().casefold()==b.strip().casefold():report['invalid']+=1;continue
            tm=m.get('time');tm=tm if isinstance(tm,str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',tm) else None
            k=[lid,SEASON,date.isoformat(),a.strip(),b.strip()]
            sid=hashlib.sha256(json.dumps(k,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            candidates.append(dict(id='openfootball-'+sid,provider='OpenFootball',leagueId=lid,competition=l['name'],country=country,gender='men',season=SEASON,sourceDate=date.isoformat(),sourceLocalTime=tm,sourceTimezoneVerified=False,start=None,date=None,time=None,kickoffConfirmed=False,a=a.strip(),b=b.strip(),round=m.get('round') if isinstance(m.get('round'),str) else None,status='sourceFixtureUnverified',score=None,canonicalBinding=None,source='https://github.com/'+M['REPO']+'/blob/'+snapshot['commit']+'/'+s['path'],sourceBlobSha=s['blobSha']))
        counts=collections.Counter(r['id'] for r in candidates)
        # In a double round-robin league, repeated ordered opponents indicate conflicting schedule revisions.
        pairs=collections.Counter((r['a'].casefold(),r['b'].casefold()) for r in candidates)
        for r in candidates:
            if counts[r['id']]!=1 or pairs[(r['a'].casefold(),r['b'].casefold())]!=1:report['duplicate']+=1;continue
            rows.append(r);report['accepted']+=1;report['withLocalTime' if r['sourceLocalTime'] else 'withoutLocalTime']+=1
        leagues.append(report)
    rows.sort(key=lambda r:(r['sourceDate'],r['leagueId'],r['sourceLocalTime'] or '99:99',r['id']))
    daily=[dict(sourceDate=(anchor+dt.timedelta(days=i)).isoformat(),fixtures=sum(r['sourceDate']==(anchor+dt.timedelta(days=i)).isoformat() for r in rows)) for i in range(days)]
    windows={str(n):sum(r['sourceDate']<(anchor+dt.timedelta(days=n)).isoformat() for r in rows) for n in (7,14,30) if n<=days}
    report=dict(fromSourceDate=anchor.isoformat(),toSourceDate=end.isoformat(),days=days,totalRows=len(rows),windows=windows,leagues=leagues,daily=daily,withLocalTime=sum(l['withLocalTime'] for l in leagues),withoutLocalTime=sum(l['withoutLocalTime'] for l in leagues),sourceCommit=snapshot['commit'],confirmedBangkokFixtures=0,networkRequests=0,canonicalWrites=0,publicationAuthorized=False,note='Pinned source-date candidates, not live confirmed fixtures. No time conversion or canonical insertion.')
    return dict(schema=1,sport='football',provider='OpenFootball',season=SEASON,sourceCommit=snapshot['commit'],fromSourceDate=anchor.isoformat(),toSourceDate=end.isoformat(),matches=rows,publicationAuthorized=False),report
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--from-date',type=dt.date.fromisoformat,default=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date());p.add_argument('--days',type=int,choices=range(1,31),default=30);p.add_argument('--stage',action='store_true');args=p.parse_args()
    s=ROOT/'data/football-openfootball-2026-27.json';m=ROOT/'dist/football-league-master.json'
    sb,mb=s.read_bytes(),m.read_bytes()
    a,r=inventory(json.loads(sb),json.loads(mb)['competitions'],args.from_date,args.days)
    if s.read_bytes()!=sb or m.read_bytes()!=mb:raise ValueError('Input changed')
    if args.stage:
        path=pathlib.Path(tempfile.mkdtemp(prefix='rallybook-openfootball-fixtures-'))/'matches.json.gz'
        payload=gzip.compress(json.dumps(a,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
        path.write_bytes(payload)
        if json.loads(gzip.decompress(path.read_bytes()))!=a:raise ValueError('Readback failed')
        r['stagedFile']=str(path);r['sha256']=hashlib.sha256(payload).hexdigest()
    print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
