"""Fill missing daily tournament metadata, preserving edition and draw identity.
No inferred prizes or playing surfaces. Shared metadata is edition-specific; rounds
remain draw-specific. Can repair the full archive with --all.
"""
import concurrent.futures, datetime as dt, gzip, json, pathlib, runpy, sys, re
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
fetch=runpy.run_path(str(ROOT/'scripts/enrich-schedule.py'))['fetch']
FIELDS=('surface','prize','currency','venue','hostName','metadataSource','level')
def canonical(url):
    return url.split('?')[0].rstrip('/')+'/'
def enrich(documents, profiles=False):
    events={}; shared={}
    for d in documents:
        events.update(d.get('events',{}))
        for e in d.get('events',{}).values():
            if e.get('eventIdentity')=='unlinked_source_group':continue
            shared.setdefault(canonical(e['url']),{}).update({k:v for k,v in e.items() if k in FIELDS and v is not None and (k!='level' or v not in ('ATP','WTA','Challenger','ITF'))})
    known_file=ROOT/'dist/men-prizes.js'
    if known_file.exists():
        match=re.search(r'const mensTournamentPrizes=(.*?);',known_file.read_text())
        if match:
            for url,prize in json.loads(match[1]).items():
                e=shared.setdefault(canonical(url),{})
                if not e.get('prize') and prize[0]>0:
                    e.update(prize=prize[0],currency=prize[1],metadataSource=prize[2])
    overrides=ROOT/'scripts/event-metadata-overrides.json'
    if overrides.exists():
        for url,meta in json.loads(overrides.read_text()).items():
            shared.setdefault(canonical(url),{}).update({k:v for k,v in meta.items() if k in FIELDS})
    urls=sorted({canonical(e['url']) for e in events.values() if e.get('eventIdentity')!='unlinked_source_group' and 'tennisexplorer.com/' in e['url'] and (not shared.get(canonical(e['url']),{}).get('surface') or not shared.get(canonical(e['url']),{}).get('prize'))})
    failures=[]
    def retrieve(u):
        r=fetch(u,'event')
        if r.get('error'):r=fetch(u,'event')
        return r
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        for i,r in enumerate(pool.map(retrieve,urls)):
            if r.get('error'):failures.append(r['url']);continue
            shared.setdefault(canonical(r['url']),{}).update({k:v for k,v in r.items() if k in FIELDS and v is not None and (k!='level' or v not in ('ATP','WTA','Challenger','ITF'))})
            if r.get('surface') or r.get('prize'):shared[canonical(r['url'])]['metadataSource']=r.get('source',r['url'])
            if (i+1)%50==0:print('Tournament metadata',i+1,'/',len(urls),flush=True)
    changed=0
    for d in documents:
        for e in d.get('events',{}).values():
            if e.get('eventIdentity')=='unlinked_source_group':continue
            for k,v in shared.get(canonical(e['url']),{}).items():
                if e.get(k) is None or (k=='level' and e.get(k) in ('ATP','WTA','Challenger','ITF')):e[k]=v;changed+=1
    print('Metadata fields filled',changed,'fetch errors',len(failures),flush=True)
    if failures:print('Unresolved metadata URLs:',json.dumps(failures),flush=True)
    return changed
def enrich_rounds(documents):
    events={k:e for d in documents for k,e in d.get('events',{}).items()}
    keys={r[2] for d in documents for r in d.get('matches',[]) if not r[9] or r[9]=='-'}
    urls={events[k]['url'] for k in keys if k in events and events[k].get('eventIdentity')!='unlinked_source_group' and 'tennisexplorer.com/' in events[k]['url']}
    rounds={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for r in pool.map(lambda u:fetch(u,'event',True),sorted(urls)):
            rounds.update(r.get('rounds',{}))
    count=0
    for d in documents:
        for r in d.get('matches',[]):
            if (not r[9] or r[9]=='-') and rounds.get(r[0]) not in (None,'','-'):r[9]=rounds[r[0]];count+=1
    print('Match rounds filled',count,flush=True)

def enrich_players(documents, date, limit=24):
    """Verified birth dates/countries only; a current rank never fills a past rank."""
    players={}; keys=set()
    for d in documents:
        players.update(d.get('players',{}))
        for r in d.get('matches',[]):
            if r[10]=='singles':keys.update(r[3:5])
    jobs={players[k]['url']:k for k in keys if (not players[k].get('birthDate') or not players[k].get('country')) and players[k].get('profileChecked')!=date}
    # Prioritize profiles never checked, then retry incomplete bios after a week.
    jobs=dict(sorted(jobs.items(),key=lambda item:(players[item[1]].get('profileChecked',''),item[0])))
    cutoff=(dt.date.fromisoformat(date)-dt.timedelta(days=7)).isoformat()
    jobs={u:k for u,k in jobs.items() if not players[k].get('profileChecked') or players[k]['profileChecked']<=cutoff}
    if limit is not None:jobs=dict(list(jobs.items())[:limit])
    results={};bad=0
    def retrieve(u):
        r=fetch(u,'player')
        return fetch(u,'player') if r.get('error') else r
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for i,r in enumerate(pool.map(retrieve,jobs)):
            if r.get('error'):bad+=1;continue
            results[jobs[r['url']]]=r
            if (i+1)%100==0:print('Player profiles',i+1,'/',len(jobs),flush=True)
    changed=0
    for d in documents:
        for k,p in d.get('players',{}).items():
            r=results.get(k,{})
            if r:p['profileChecked']=date
            for field,value in [('birthDate',r.get('birthDate')),('country',r.get('countryName'))]:
                if not p.get(field) and value:p[field]=value;changed+=1
            if r.get('rank') and not p.get('rank'):
                p.update(rank=r['rank'],rankDate=date)
            if r.get('birthDate') or r.get('countryName'):p['profileSource']=r['url']
    print('Player fields filled',changed,'fetch errors',bad,flush=True)

if __name__=='__main__':
    out=ROOT/'dist/daily'; paths=sorted((out/'dates').glob('*.json.gz'))
    if '--all' not in sys.argv:
        today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()
        paths=[p for p in paths if p.name[:10]>=(today-dt.timedelta(days=2)).isoformat()]
    docs=[json.loads(gzip.decompress(p.read_bytes())) for p in paths]
    registry=out/'upcoming-registry.json';calendar=out/'tournaments.json'
    reg=json.loads(registry.read_text());cal=json.loads(calendar.read_text())
    holder={'events':{str(i):e for i,e in enumerate(cal['events'])}}
    enrich(docs+[reg,holder])
    for p,d in zip(paths,docs):p.write_bytes(gzip.compress(json.dumps(d,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
    registry.write_text(json.dumps(reg,ensure_ascii=False,separators=(',',':')))
    calendar.write_text(json.dumps(cal,ensure_ascii=False,separators=(',',':')))
    print('Repaired',len(paths),'date files',flush=True)
