"""Bounded football history recovery demand and native Scores24 page identity."""
import collections
import datetime as dt
import re
from zoneinfo import ZoneInfo

TZ=ZoneInfo('Asia/Bangkok')
WINDOWS=(5,10,15,20,25)
SCOPES=('overall','home','away')
BASIS='canonical_completed_archive_before_fixture_date'

def token(v):
    return type(v) in (str,int) and str(v).strip().casefold() not in ('','0','-1','-2','none','null','undefined','unknown','tbd','-')

def instant(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (AttributeError,TypeError,ValueError):return None

def valid_fixture(row):
    if not isinstance(row,dict) or row.get('sourceConflicts') or row.get('genderConflict') or row.get('supplemental') or row.get('kickoffConfirmed') is False:return False
    if not all(token(row.get(k)) for k in ('id','provider','aId','bId','a','b')) or str(row['aId'])==str(row['bId']) or str(row['a']).strip().casefold()==str(row['b']).strip().casefold():return False
    start=instant(row.get('start'))
    return bool(start and start.astimezone(TZ).date().isoformat()==row.get('date'))

def sample(v,n):
    return (isinstance(v,dict) and all(type(v.get(k)) is int and v[k]>=0 for k in ('played','wins','draws','losses'))
        and v['played']<=n and v['played']==sum(v[k] for k in ('wins','draws','losses')) and v.get('complete') is (v['played']==n))

def gaps(row,form):
    """30 independent team/scope/window cells; missing binding is not zero matches."""
    h=form.get('footballHistoryWindows') if isinstance(form,dict) else None
    teams=h.get('teams') if isinstance(h,dict) else None
    keys=form.get('keys') if isinstance(form,dict) else None
    bound=(valid_fixture(row) and isinstance(h,dict) and h.get('basis')==BASIS and h.get('cutoffDate')==row['date']
        and form.get('ids')==[row['aId'],row['bId']] and form.get('start')==row['start']
        and isinstance(keys,list) and len(keys)==2 and all(token(k) for k in keys) and keys[0]!=keys[1]
        and isinstance(teams,list) and len(teams)==2)
    out=collections.Counter(complete=0,partial=0,empty=0,unbound=0,invalid=0)
    cells={}
    for i in range(2):
        for scope in SCOPES:
            for n in WINDOWS:
                if not bound:category='unbound'
                else:
                    w=teams[i].get(scope) if isinstance(teams[i],dict) else None
                    v=w.get(str(n)) if isinstance(w,dict) else None
                    category='invalid' if not sample(v,n) else 'complete' if v['complete'] else 'partial' if v['played'] else 'empty'
                out[category]+=1
                cells[('A','B')[i]+'.'+scope+'.'+str(n)]=category
    return dict(out,missingCells=30-out['complete'],cells=cells)

def order(jobs,checks,forms,today):
    """3 demand-first slots then 1 oldest slot; other sports keep their existing order."""
    def old(j):
        return (checks.get(j[0]+'|'+j[2],{}).get('checkedAt') or '',abs((dt.date.fromisoformat(j[3]['date'])-today).days),j[2])
    def priority(j):
        row=j[3];offset=(dt.date.fromisoformat(row['date'])-today).days
        gap=gaps(row,forms.get(row['date'],{}).get(row['id'],{}))['missingCells']
        active=0<=offset<=2 and row.get('status') in ('scheduled','live')
        return (not(active and gap),-gap if active else 0,offset if active else 0,*old(j))
    urgent=sorted(jobs,key=priority);oldest=sorted(jobs,key=old)
    selected=set();out=[]
    from collections import deque
    queues=(deque(urgent),deque(oldest))
    while len(out)<len(jobs):
        q=queues[1 if len(out)%4==3 else 0]
        while q and q[0][2] in selected:q.popleft()
        if not q:break
        j=q.popleft();selected.add(j[2]);out.append(j)
    return out

def scores24_binding(row,url):
    if not valid_fixture(row) or not isinstance(url,str) or not re.fullmatch(r'https://scores24\.live/en/soccer/m-[A-Za-z0-9-]+',url):return None
    contexts=[c for c in row.get('sourceContexts',[]) if isinstance(c,dict) and c.get('provider')=='Scores24' and c.get('source')==url]
    if len(contexts)!=1:return None
    c=contexts[0];mid=c.get('providerMatchId');native=c.get('sourceTeamIds');ordered=c.get('teamIds')
    if not token(mid) or not isinstance(native,list) or len(native)!=2 or not all(token(v) for v in native) or str(native[0])==str(native[1]) or not isinstance(ordered,list) or len(ordered)!=2:return None
    native=list(map(str,native));ordered=list(map(str,ordered))
    if ordered not in (native,native[::-1]):return None
    if row['provider']=='Scores24':
        if row['id']!='scores24-football-'+str(mid) or row.get('source')!=url or ordered!=native or ordered!=[str(row['aId']),str(row['bId'])]:return None
    return dict(matchId=str(mid),native=native,ordered=ordered,reverse=ordered!=native)

def verify_main(row,url,main):
    binding=scores24_binding(row,url)
    if not binding or not isinstance(main,dict) or str(main.get('id'))!=binding['matchId'] or main.get('slug')!=url.rsplit('/m-',1)[-1] or main.get('sportSlug')!='soccer':return None
    teams=main.get('teams')
    if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(t,dict) and token(t.get('id')) and isinstance(t.get('name'),str) for t in teams):return None
    if [str(t['id']) for t in teams]!=binding['native'] or instant(main.get('matchDate'))!=instant(row['start']):return None
    names=[t['name'].strip().casefold() for t in teams]
    if binding['reverse']:names.reverse()
    if names!=[str(row[k]).strip().casefold() for k in ('a','b')]:return None
    return binding

def filter_rows(rows,provider,ids,current_id,now):
    """Only completed, earlier, participant-linked records; conflicting duplicate IDs quarantined."""
    groups=collections.defaultdict(list)
    for r in rows:
        if not isinstance(r,dict) or not valid_fixture(r) or r.get('provider')!=provider or r.get('status')!='completed' or r['id']==current_id:continue
        if not set(map(str,ids))&{str(r['aId']),str(r['bId'])} or instant(r['start'])>=now:continue
        score=r.get('score')
        if not isinstance(score,list) or len(score)!=2 or not all(type(v) is int and 0<=v<=999 or isinstance(v,str) and re.fullmatch(r'[0-9]{1,3}',v) for v in score) or type(r.get('winner')) not in (str,int) or r['winner'] not in (1,2,'draw'):continue
        groups[r['id']].append(r)
    out=[]
    for group in groups.values():
        first=group[0]
        if all(all(r.get(k)==first.get(k) for k in ('start','aId','bId','score','winner','gender','competition')) for r in group):out.append(first)
    return out

def report(rows,forms,day):
    ids=collections.Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    fields=collections.defaultdict(collections.Counter);leagues=collections.defaultdict(collections.Counter)
    excluded=0;eligible=0
    for row in rows:
        if not valid_fixture(row) or not isinstance(row['id'],str) or ids[row['id']]!=1 or row['date']!=day:
            excluded+=1;continue
        eligible+=1
        gap=gaps(row,forms.get(row['id'],{}))
        league=tuple(str(row.get(k) or 'Unknown') for k in ('country','competition','gender'))
        leagues[league]['fixtures']+=1
        for field,category in gap['cells'].items():
            fields[field][category]+=1;leagues[league][category]+=1
    def summary(c,n):
        complete=c['complete']
        return dict(eligible=n,complete=complete,partial=c['partial'],empty=c['empty'],unbound=c['unbound'],invalid=c['invalid'],
            coveragePct=round(100*complete/n,2) if n else None,missingTo90=max(0,(9*n+9)//10-complete) if n else None)
    columns={side+'.'+scope+'.'+str(n):summary(fields[side+'.'+scope+'.'+str(n)],eligible)
        for side in ('A','B') for scope in SCOPES for n in WINDOWS}
    by_league=[dict(country=k[0],competition=k[1],gender=k[2],fixtures=c['fixtures'],**summary(c,30*c['fixtures'])) for k,c in leagues.items()]
    by_league.sort(key=lambda x:(-x['missingTo90'],-x['fixtures'],x['country'],x['competition'],x['gender']))
    return dict(date=day,inputRows=len(rows),eligibleFixtures=eligible,excluded=excluded,columns=columns,byLeague=by_league,
        networkRequests=0,canonicalWrites=0,basis='Stored bound form windows; partial and empty samples are not complete. League aggregate is cell coverage, not a per-column pass.')

def main():
    import argparse,gzip,json,pathlib
    root=pathlib.Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--date',required=True)
    day=dt.date.fromisoformat(p.parse_args().date).isoformat()
    def read(path):return json.loads(gzip.decompress(path.read_bytes()))
    board=read(root/'dist/sports-daily/football'/(day+'.json.gz'))
    if board.get('sport')!='football' or board.get('date')!=day:raise ValueError('Daily board identity mismatch')
    path=root/'dist/sports-detail/football/form'/(day+'.json.gz')
    forms=read(path).get('matches',{}) if path.exists() else {}
    print(json.dumps(report(board['matches'],forms,day),ensure_ascii=False))
if __name__=='__main__':main()
