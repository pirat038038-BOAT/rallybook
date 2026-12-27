"""Isolated rotations for international league feeds, public archives and tables."""
from pathlib import Path
import gzip,json,subprocess,shutil,tempfile,time,sys
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[1]
# Steps inside a lane run sequentially to avoid concurrent calls to a shared provider.
LANES={
 'espn':[
    ('center-global.py',[],('AF-global','IH-global','BS-global'),90,'site.api.espn.com'),
    ('center-tables.py',[],('tables',),75,'site.api.espn.com')],
 'mlb':[('center-baseball.py',[],('BS-minors',),110,'statsapi.mlb.com')],
 'nfl':[('center-gridiron.py',[],('AF-history',),45,'github.com')],
 'international':[
    ('center-international.py',['--sport','TT'],('TT-international',),110,'www.ttbl.de'),
    ('center-hockey.py',[],('IH-intl',),75,'www.aiscore.com')],
 'beach':[('center-international.py',['--sport','BV'],('BV-international',),110,'en.wikipedia.org')]
}

def verify_tables(before,after):
    new=json.loads(gzip.decompress(after))['tables']
    if not new:raise ValueError('empty tables')
    old=json.loads(gzip.decompress(before))['tables'] if before else {}
    for code,seasons in old.items():
        for y,entry in seasons.items():
            updated=new[code][y]
            if updated['checkedAt']<entry['checkedAt'] or not updated['groups']:raise ValueError('table regressed')
    return after

def lane(name,read_committed,validate,verified=None):
    out={}
    runs=LANES[name]
    files=set(stem for _,_,parts,_,_ in runs for stem in parts)
    deps={'center-americas.py','center-international.py','nuxt-literal.py'}
    if name=='espn':files.update(['AF','BS','IH'])
    if name=='nfl':files.add('AF')
    policy=ROOT/'data/sports-source-backoff.json'
    blocked=json.loads(policy.read_bytes()) if policy.is_file() else {}
    with tempfile.TemporaryDirectory(prefix='rallybook-international-') as tmp:
        work=Path(tmp)
        folder=work/'dist/center-feeds'
        folder.mkdir(parents=True)
        (work/'scripts').mkdir()
        (work/'data').mkdir()
        (work/'data/sports-source-backoff.json').write_text(json.dumps(blocked))
        for script in deps.union(r[0] for r in runs):
            shutil.copyfile(ROOT/'scripts'/script,work/'scripts'/script)
        prior={}
        for stem in files:
            path='dist/center-feeds/'+stem+'.json.gz'
            try:raw=(verified or {}).get(path) or read_committed(path)
            except FileNotFoundError:raw=None
            prior[stem]=(path,raw)
            if raw:(work/path).write_bytes(raw)
        if name=='international':
            # An AiScore limit on either sport is binding on both.
            for _,raw in prior.values():
                if not raw:continue
                for host,until in json.loads(gzip.decompress(raw)).get('providerBackoff',{}).items():
                    if until>time.time() and until>blocked.get(host,{}).get('retryAfter',0):
                        blocked[host]={'retryAfter':until}
            (work/'data/sports-source-backoff.json').write_text(json.dumps(blocked))
        for script,args,outputs,seconds,host in runs:
            if blocked.get(host,{}).get('retryAfter',0)>time.time():continue
            # These two historical sources change slowly.
            if name in ('nfl','beach') and prior[outputs[0]][1]:
                before=json.loads(gzip.decompress(prior[outputs[0]][1]))
                delta=datetime.now(timezone.utc)-datetime.fromisoformat(before['checkedAt'].replace('Z','+00:00'))
                if delta.total_seconds()<(8 if name=='nfl' else 24)*3600:continue
            try:
                subprocess.run([sys.executable,'scripts/'+script,'--refresh',*args],cwd=work,
                               timeout=seconds,check=True,stdin=subprocess.DEVNULL)
            except (OSError,subprocess.SubprocessError) as err:
                print('::warning::Collector skipped',script,type(err).__name__)
                continue
            for stem in outputs:
                path,raw=prior[stem]
                try:
                    file=work/path
                    if not file.exists():continue
                    if file.stat().st_size>18_000_000:raise ValueError('too large')
                    after=file.read_bytes()
                    if raw==after:continue
                    updated=verify_tables(raw,after) if stem=='tables' else validate(stem[:2],raw,after)
                    if updated:out[path]=updated
                except (OSError,TypeError,ValueError,KeyError,EOFError) as err:
                    print('::warning::Retained',stem,type(err).__name__)
        return out
