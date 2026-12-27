"""Independent archives and day index for the nine supplementary sports."""
from pathlib import Path
from collections import defaultdict
from datetime import datetime,date,timezone,timedelta
from concurrent.futures import ThreadPoolExecutor
import gzip,io,json,sys,shutil,tempfile,subprocess
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
GROUPS={'cue':('futsal','snooker','chess'),'combat':('mma','boxing','muaythai'),'field':('handball','rugby','cricket')}
IDS=[s for group in GROUPS.values() for s in group]
TZ=timezone(timedelta(hours=7))
LIMIT=18_000_000

def path(s):return 'center-feeds/EX-'+s+'.json.gz'
def instant(text):
    t=datetime.fromisoformat(text.replace('Z','+00:00'))
    if not t.tzinfo:raise ValueError('time without timezone')
    return t

def read(raw,s):
    if len(raw)>LIMIT:raise ValueError('oversized archive')
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        data=stream.read(180_000_001)
    if len(data)>180_000_000:raise ValueError('oversized data')
    doc=json.loads(data)
    if doc['sport']!=s or not isinstance(doc['matches'],list) or not doc['matches']:raise ValueError('empty/wrong sport')
    now=datetime.now(timezone.utc)+timedelta(minutes=5)
    if instant(doc['checkedAt'])>now:raise ValueError('future check')
    seen=set()
    for m in doc['matches']:
        def fail(reason):raise ValueError(f"{s} {m.get('id')} {reason}")
        if not all(isinstance(m.get(k),str) and m[k].strip() for k in ('id','a','b','competition','provider','source','checkedAt','date')):fail('identity')
        if m['id'] in seen or m['a']==m['b']:fail('duplicate')
        seen.add(m['id'])
        u=urlsplit(m['source'])
        if u.scheme!='https' or not u.hostname or u.username:fail('unsafe source')
        if instant(m['checkedAt'])>now:fail('future timestamp')
        day=date.fromisoformat(m['date'])
        if m.get('start') and instant(m['start']).astimezone(TZ).date()!=day:fail('date mismatch')
        if m['status'] not in ('scheduled','completed','live','postponed','cancelled','unconfirmed'):fail('status')
        w=m.get('winner')
        if w not in ('a','b','draw','nc',None) or w and m['status']!='completed':fail('winner')
        if m.get('score') is not None and (not isinstance(m['score'],list) or len(m['score'])!=2):fail('score')
        if m['status']=='completed' and (day>now.astimezone(TZ).date() or m.get('start') and instant(m['start'])>now):fail('future result')
    return doc

def validate(s,before,after):
    data=read(after,s)
    if before:
        old=read(before,s)
        if instant(old['checkedAt'])>instant(data['checkedAt']):raise ValueError('older archive')
        now={m['id']:m for m in data['matches']}
        for m in old['matches']:
            n=now.get(m['id'])
            if not n or any(m.get(k)!=n.get(k) for k in ('a','b','provider')):raise ValueError('missing or reassigned fixture')
            if m['status']=='completed' and (n['status']!='completed' or any(m.get(k) is not None and m[k]!=n.get(k) for k in ('score','winner'))):raise ValueError('conflicting final')
    return data

def stage(public):
    out={}
    for s in IDS:
        doc=read((public/path(s)).read_bytes(),s)
        days=defaultdict(list)
        for m in doc['matches']:days[m['date']].append(m)
        out[s]=dict(checkedAt=doc['checkedAt'],connectionStatus='partial',dates={
            d:dict(matches=len(g),tournaments=len({(m.get('country'),m['competition']) for m in g}),
                   checkedAt=max((m['checkedAt'] for m in g),key=instant)) for d,g in days.items()})
    target=public/'center/data/supplement.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(dict(sports=out),separators=(',',':'),sort_keys=True))
    return {s:sum(d['matches'] for d in v['dates'].values()) for s,v in out.items()}


def collect(group,read_committed):
    changes={}
    with tempfile.TemporaryDirectory(prefix='rallybook-extra-') as tmp:
        work=Path(tmp)
        for name in ('scripts','dist/center-feeds','data'):(work/name).mkdir(parents=True)
        script='scripts/extra-'+group+'.py'
        for name in (script,'scripts/nuxt-literal.py','data/sports-source-backoff.json'):
            if (ROOT/name).exists():shutil.copyfile(ROOT/name,work/name)
        prior={}
        for s in GROUPS[group]:
            f='dist/'+path(s)
            try:prior[s]=read_committed(f)
            except FileNotFoundError:continue
            (work/f).write_bytes(prior[s])
        try:
            subprocess.run([sys.executable,script,'--refresh'],cwd=work,timeout=115,check=True,stdin=subprocess.DEVNULL)
        except (OSError,subprocess.SubprocessError) as exc:
            print('::warning::Incomplete extra collector',group,type(exc).__name__)
        # Validate siblings separately so a failed sport never erases its archive.
        for s in GROUPS[group]:
            f='dist/'+path(s)
            try:
                if (work/f).stat().st_size>LIMIT:raise ValueError('size')
                raw=(work/f).read_bytes()
                if raw==prior.get(s):continue
                validate(s,prior.get(s),raw)
                changes[f]=raw
            except Exception as exc:
                print('::warning::Retaining extra sport',s,type(exc).__name__,str(exc)[:110])
    return changes

def refresh(read_committed):
    changes={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={g:pool.submit(collect,g,read_committed) for g in GROUPS}
        for group,job in jobs.items():
            try:changes.update(job.result())
            except Exception as exc:print('::warning::Retaining group',group,type(exc).__name__)
    return changes
