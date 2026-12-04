"""RC31: matched-input rebuild of football, volleyball, badminton in separate
temporary repository roots. No publishing or provider calls. Includes ranking
side outputs, not just history, to prevent accidental writes into real dist.
"""
import gzip,hashlib,json,pathlib,runpy,shutil,socket,subprocess,tempfile
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
SPORTS=('football','volleyball','badminton')
FILES=('data/sports-history.json.gz','data/sports-context.json.gz','data/previous-league-tables.json.gz','data/football-summary-cache.json.gz','data/badminton-ranking-snapshots.json','dist/badminton-season-calendar.json')
def inputs():
    paths=[ROOT/p for p in FILES if (ROOT/p).is_file()]
    paths.extend(p for s in SPORTS for p in (ROOT/'dist/sports-daily'/s).glob('*.gz'))
    paths.extend((ROOT/'data/badminton-ranking-inbox').glob('*.json'))
    return sorted(paths)
def digest(paths):
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def setup(target,paths):
    shutil.copytree(ROOT/'scripts',target/'scripts',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for p in paths:
        assert not p.is_symlink(),str(p)
        dest=target/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
def run(target,enabled):
    env=runpy.run_path(str(target/'scripts/build-sports-details.py'));build=env['build'];g=build.__globals__
    if not enabled:
        g['RFEF_SCOPE']['recover']=lambda r:False
        for key in ('BAD_SCOPE','VOL_SCOPE'):g[key]['plan']=lambda rows:({}, {})
    with patch.object(socket.socket,'connect',side_effect=AssertionError('Network prohibited')),patch.object(socket.socket,'connect_ex',side_effect=AssertionError('Network prohibited')),patch('socket.create_connection',side_effect=AssertionError('Network prohibited')):
        result=build(SPORTS)
    assert set(result)==set(SPORTS)
    return result
def confirmed(doc,by,ident,rev):
    r=by[doc['lookup'][ident]]
    if r.get('status')!='completed' or r.get('sourceConflicts') or r.get('winner') not in (1,2,'draw'):return None
    score=r.get('score')
    if not isinstance(score,list) or len(score)!=2:return None
    try:a,b=map(int,score)
    except (TypeError,ValueError):return None
    w=1 if a>b else 2 if b>a else 'draw'
    if w!=r['winner']:return None
    return (b,a,3-w if w!='draw' else w) if ident in rev else (a,b,w)
def compare(sport,base,recovery,b,a):
    rel=pathlib.Path('dist/sports-detail')/sport
    x=read(base/rel/'history.json.gz');y=read(recovery/rel/'history.json.gz')
    ids={r['id'] for p in (ROOT/'dist/sports-daily'/sport).glob('*.gz') for r in read(p)['matches']}
    assert ids and ids<=x['lookup'].keys() and ids<=y['lookup'].keys()
    assert b['missingDailyLinks']==a['missingDailyLinks']==0
    old={r['id']:r for r in x['matches']};new={r['id']:r for r in y['matches']}
    xr=set(x['reversedAliases']);yr=set(y['reversedAliases'])
    compared=changed=unconfirmed=0
    for ident in ids:
        v=confirmed(x,old,ident,xr);w=confirmed(y,new,ident,yr)
        if v is not None and w is not None:compared+=1;changed+=int(v!=w)
        elif v is not None:unconfirmed+=1
    assert compared>0
    for target in (base,recovery):
        assert (target/rel/'tables.json.gz').is_file()
        if sport=='badminton':
            assert (target/rel/'data-quality.json.gz').is_file()
            assert (target/'dist/badminton-ranking/index.json').is_file()
            assert (target/'dist/badminton-ranking/source-health.json').is_file()
        else:assert any((target/rel/'form').glob('*.json.gz'))
    impact=json.loads(subprocess.check_output(['node','scripts/research-rebuild-impact.cjs',str(base/rel/'history.json.gz'),str(recovery/rel/'history.json.gz'),'2026-12-03'],cwd=ROOT,text=True))
    report={'sport':sport,'baseline':b,'recovery':a,'dailyIds':len(ids),'confirmedCompared':compared,'confirmedChanged':changed,'becameUnconfirmed':unconfirmed,'impact':impact}
    # Emit diagnostic evidence before gating any unexpected regression.
    print('RC31 isolated multisport rebuild',json.dumps(report,ensure_ascii=False),flush=True)
    assert changed==0 and impact['aliases']['changedResultAliases']==0
    assert impact['aliases']['changedGenderAliases']==0 and impact['aliases']['changedDisciplineAliases']==0
    assert impact['accepted']['delta']>=0
    assert unconfirmed==0 and impact['aliases']['acceptedToRejectedAliases']==0
def main():
    paths=inputs();before=digest(paths)
    assert before and all(any(p.parent.name==s for p in paths) for s in SPORTS)
    with tempfile.TemporaryDirectory(prefix='rallybook-multisport-rebuild-') as tmp:
        base=pathlib.Path(tmp)/'baseline';recovery=pathlib.Path(tmp)/'recovery'
        setup(base,paths);setup(recovery,paths)
        b=run(base,False);a=run(recovery,True)
        for sport in SPORTS:compare(sport,base,recovery,b[sport],a[sport])
    assert digest(inputs())==before,'Original inputs changed'
    print('RC31 original source files unchanged',len(before))
if __name__=='__main__':main()
