"""Bounded ESPN roster refresh: preserve last good snapshot and publish scoped coverage."""
import pathlib,json,gzip,datetime,urllib.request,concurrent.futures,re
R=pathlib.Path(__file__).resolve().parents[1];D=R/'dist';P=D/'football-rosters.json.gz'
LIMIT=16

def valid_id(value):
    return bool(re.fullmatch(r'[0-9]+',str(value))) and int(value)>0

def collect_jobs(tables):
    candidates={}
    for t in tables:
        m=re.fullmatch(r'ESPN\|(soccer/[a-zA-Z0-9._-]+)\|[0-9]{4}',str(t.get('key')))
        if not m or t.get('provider')!='ESPN':continue
        feed=m.group(1)
        for r in t.get('rows',[]):
            tid=str(r.get('teamId'));key=r.get('teamKey')
            if not valid_id(tid) or not isinstance(key,str) or not re.fullmatch(r'ESPN\|football\|[^|]*\|\|'+re.escape(tid),key):continue
            if not r.get('name'):continue
            candidates.setdefault(feed+'|'+tid,{})[key]=(feed,tid,r['name'])
    return ({k:next(iter(v.values())) for k,v in candidates.items() if len(v)==1},
            sum(len(v)>1 for v in candidates.values()))

def valid_record(k,record):
    return isinstance(record,dict) and k==record.get('feed','')+'|'+str(record.get('teamId')) and isinstance(record.get('players'),list) and bool(record['players'])

def select_jobs(jobs,old,limit=LIMIT):
    limit=max(0,min(LIMIT,limit))
    def order(k):
        return (old.get('attempts',{}).get(k,{}).get('attemptedAt') or '',k)
    missing=sorted((k for k in jobs if not valid_record(k,old.get('teams',{}).get(k))),key=order)
    existing=sorted((k for k in jobs if valid_record(k,old.get('teams',{}).get(k))),key=order)
    # Reserve one quarter for existing teams so a large backlog cannot starve updates.
    keep=min(len(existing),limit//4) if missing else min(len(existing),limit)
    chosen=missing[:limit-keep]+existing[:keep]
    remaining=limit-len(chosen)
    if remaining:
        chosen+=sorted(set(jobs)-set(chosen),key=order)[:remaining]
    return chosen

def normalize_roster(data,feed,tid,name,url,now):
    if str(data.get('team',{}).get('id'))!=tid:raise ValueError('Team identity not confirmed')
    players=[];seen=set()
    for group in data.get('athletes',[]):
        for p in group.get('items',[group]):
            pid=str(p.get('id'))
            if not valid_id(pid) or not isinstance(p.get('displayName'),str) or not p['displayName'].strip():continue
            if pid in seen:raise ValueError('Ambiguous duplicate player identity')
            seen.add(pid)
            players.append({k:p.get(k) for k in ['displayName','jersey','dateOfBirth','displayHeight','displayWeight']}|{'id':pid,'position':(p.get('position') or {}).get('displayName'),'nationality':p.get('citizenship'),'source':url})
    if not players:raise ValueError('No confirmed roster returned')
    return {'teamId':tid,'name':name,'feed':feed,'players':players,'source':url,'checkedAt':now}

def coverage(jobs,old,ambiguous,selected,ok,now):
    verified=sum(valid_record(k,old.get('teams',{}).get(k)) for k in jobs)
    return {'eligibleTeams':len(jobs),'verifiedTeams':verified,'missingTeams':len(jobs)-verified,
            'excludedAmbiguous':ambiguous,'attempted':len(selected),'succeeded':ok,'failed':len(selected)-ok,
            'lastAttemptAt':now,'scope':'unique ESPN feed/team registrations in retained standings'}

def refresh():
    old=json.loads(gzip.decompress(P.read_bytes())) if P.exists() else {'teams':{},'attempts':{}}
    old.setdefault('teams',{});old.setdefault('attempts',{})
    tables=json.loads(gzip.decompress((D/'sports-detail/football/tables.json.gz').read_bytes()))['tables']
    jobs,ambiguous=collect_jobs(tables)
    selected=select_jobs(jobs,old)
    def fetch(k):
        feed,tid,name=jobs[k];url='https://site.api.espn.com/apis/site/v2/sports/'+feed+'/teams/'+tid+'/roster'
        now=datetime.datetime.now(datetime.timezone.utc).isoformat()
        try:
            with urllib.request.urlopen(url,timeout=12) as response:d=json.load(response)
            return k,normalize_roster(d,feed,tid,name,url,now),{'attemptedAt':now,'status':'ok'}
        except Exception as e:return k,None,{'attemptedAt':now,'status':'failed','error':str(e),'source':url}
    ok=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for k,data,status in ex.map(fetch,selected):
            old['attempts'][k]=status
            if data:old['teams'][k]=data;ok+=1
    old['coverage']=coverage(jobs,old,ambiguous,selected,ok,datetime.datetime.now(datetime.timezone.utc).isoformat())
    tmp=P.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(old,ensure_ascii=False,separators=(',',':')).encode(),mtime=0));tmp.replace(P)
    print(json.dumps(old['coverage'],ensure_ascii=False))
if __name__=='__main__':refresh()
