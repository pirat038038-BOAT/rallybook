"""Import pinned public-domain league results as a separate, date-only source archive."""
import argparse,collections,datetime as dt,gzip,hashlib,json,pathlib,re,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
REPO='openfootball/football.json'
SEASON='2025-26'
SCOPE={
 'FB0001':('en.1','English Premier League 2025/26','England'),
 'FB0003':('es.1','Spain Primera División 2025/26','Spain'),
 'FB0005':('it.1','Italian Serie A 2025/26','Italy'),
 'FB0007':('de.1','Deutsche Bundesliga 2025/26','Germany'),
 'FB0009':('fr.1','French Ligue 1 2025/26','France'),
 'FB0013':('nl.1','Netherlands Eredivisie 2025/26','Netherlands'),
}
def blob_sha(raw):
    b=raw.encode('utf-8');return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def pair(v):
    return v if isinstance(v,list) and len(v)==2 and all(type(x) is int and 0<=x<=100 for x in v) else None
def parse(snapshot,master,season=SEASON,*,scope=None):
    scope=SCOPE if scope is None else scope
    if season not in ('2024-25','2025-26','2026-27'):raise ValueError('Unsupported season')
    year=int(season[:4])
    if snapshot.get('schema')!=1 or snapshot.get('repository')!=REPO or snapshot.get('season')!=season or not re.fullmatch(r'[0-9a-f]{40}',snapshot.get('commit','')):raise ValueError('Invalid source snapshot')
    registry={l['id']:l for l in master};sources=snapshot['sources']
    if len(sources)!=len(scope) or {s['leagueId'] for s in sources}!=set(scope):raise ValueError('Incomplete or duplicate source list')
    rows=[];reports=[]
    for s in sources:
        lid=s['leagueId'];code,title,country=scope[lid];l=registry[lid]
        if l['priority']!='A' or l['gender']!='Men' or l['country']!=country or s['path']!=season+'/'+code+'.json':raise ValueError('Unexpected league scope')
        raw=s['raw']
        if blob_sha(raw)!=s['blobSha']:raise ValueError('Upstream blob mismatch: '+lid)
        doc=json.loads(raw)
        if doc.get('name')!=title.replace('2025/26',f'{year}/{(year+1)%100:02d}') or not isinstance(doc.get('matches'),list):raise ValueError('Unexpected native title')
        source='https://github.com/'+REPO+'/blob/'+snapshot['commit']+'/'+s['path']
        r=dict(leagueId=lid,source=source,sourceRows=len(doc['matches']),accepted=0,completed=0,unscored=0,halfTime=0,localTime=0,invalid=0,duplicate=0)
        accepted=[]
        for m in doc['matches']:
            if not isinstance(m,dict):r['invalid']+=1;continue
            try:
                day=dt.date.fromisoformat(m.get('date',''))
                if day.isoformat()!=m['date'] or not dt.date(year,7,1)<=day<=dt.date(year+1,7,31):raise ValueError()
            except (TypeError,ValueError):r['invalid']+=1;continue
            a,b=(m.get(k) for k in ('team1','team2'))
            if not all(isinstance(x,str) and x.strip() for x in (a,b)) or a.strip().casefold()==b.strip().casefold():r['invalid']+=1;continue
            score=m.get('score');ft=pair(score.get('ft') if isinstance(score,dict) else score)
            if score not in (None,{}) and ft is None:r['invalid']+=1;continue
            ht=pair(score.get('ht')) if isinstance(score,dict) else None
            if ht is not None and (ft is None or any(h>f for h,f in zip(ht,ft))):ht=None
            tm=m.get('time');tm=tm if isinstance(tm,str) and re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',tm) else None
            key=[lid,season,day.isoformat(),a.strip(),b.strip()]
            identity=hashlib.sha256(json.dumps(key,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            accepted.append(dict(id='openfootball-'+identity,provider='OpenFootball',leagueId=lid,competition=l['name'],country=country,gender='men',season=season,sourceDate=day.isoformat(),sourceLocalTime=tm,start=None,kickoffConfirmed=False,a=a.strip(),b=b.strip(),round=m.get('round') if isinstance(m.get('round'),str) else None,status='completed' if ft is not None else 'unconfirmed',score=ft,halfTimeScore=ht,secondHalfScore=[f-h for f,h in zip(ft,ht)] if ht is not None else None,winner=(1 if ft[0]>ft[1] else 2 if ft[0]<ft[1] else 'draw') if ft is not None else None,source=source,sourceBlobSha=s['blobSha'],canonicalBinding=None))
        counts=collections.Counter(x['id'] for x in accepted)
        for x in accepted:
            if counts[x['id']]!=1:r['duplicate']+=1;continue
            rows.append(x);r['accepted']+=1;r['completed']+=int(x['score'] is not None);r['unscored']+=int(x['score'] is None);r['halfTime']+=int(x['halfTimeScore'] is not None);r['localTime']+=int(x['sourceLocalTime'] is not None)
        reports.append(r)
    return dict(schema=1,sport='football',provider='OpenFootball',season=season,sourceCommit=snapshot['commit'],matches=rows,publicationAuthorized=False),dict(leagues=reports,totalRows=len(rows),completed=sum(r['completed'] for r in reports),halfTime=sum(r['halfTime'] for r in reports),localTime=sum(r['localTime'] for r in reports),unscored=sum(r['unscored'] for r in reports),networkRequests=0,canonicalWrites=0,publicationAuthorized=False,note='Separate source archive. Local time is not confirmed Bangkok kickoff. No canonical identity merge or new-match claim.')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',action='store_true');args=p.parse_args()
    s=ROOT/'data/football-openfootball-2025-26.json';m=ROOT/'dist/football-league-master.json'
    sb,mb=s.read_bytes(),m.read_bytes()
    archive,report=parse(json.loads(sb),json.loads(mb)['competitions'])
    if s.read_bytes()!=sb or m.read_bytes()!=mb:raise ValueError('Input changed')
    if args.stage:
        path=pathlib.Path(tempfile.mkdtemp(prefix='rallybook-openfootball-'))/'matches.json.gz'
        payload=gzip.compress(json.dumps(archive,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
        path.write_bytes(payload)
        if json.loads(gzip.decompress(path.read_bytes()))!=archive:raise ValueError('Readback failed')
        report['stagedFile']=str(path);report['sha256']=hashlib.sha256(payload).hexdigest()
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
