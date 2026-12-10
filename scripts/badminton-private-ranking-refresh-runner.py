"""Scheduler-ready private ranking runner. Explicit opt-in; no installed schedule."""
import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import runpy
import tempfile
from email.message import Message

ROOT=pathlib.Path(__file__).resolve().parents[1]
W=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-weekly-ranking-cycle.py'))
R=runpy.run_path(str(ROOT/'scripts/badminton-private-reference-recovery.py'))
F=R['F'];P=W['P'];Q=F['Q'];BKK=F['BKK'];M=F['M']

def run(db,ledger,board,registry,day,output_dir,*,live=False,permission_confirmed=False,now=None,opener=None):
    clock=now or dt.datetime.now(BKK)
    if clock.utcoffset() is None or day!=clock.astimezone(BKK).date():raise ValueError('current_bangkok_date_required')
    db,ledger,output_dir=map(P['private_path'],(db,ledger,output_dir))
    if db==ledger or (db.exists() and ledger.exists() and db.samefile(ledger)):raise ValueError('distinct_paths_required')
    if not output_dir.is_dir():raise ValueError('private_output_directory_required')
    Q['audit'](board,None,day,clock)
    partial=[]
    mapping,full=M['build'](board,registry,day,clock,collect_partial=partial)
    eligible=mapping['mappedFixtureRows']+len(partial)
    result=dict(status='private_ranking_runner_preview',date=day.isoformat(),eligibleMappedFixtures=eligible,
        weeklyCycle=None,referenceRecovery=None,privateBoardWritten=False,requestsAttempted=0,
        schedulerInstalled=False,publicationEnabled=False,officialRankWrites=0,productionWrites=0)
    if live and not permission_confirmed:
        result['status']='permission_confirmation_required';return result
    if not eligible:
        result['status']='no_approved_fixture_mappings';return result
    fixtures=dict(profile=full['profile'],fixtures=[])
    if not live:
        result['weeklyCycle']=W['cycle'](db,ledger,fixtures,now=clock)
        if db.exists():
            result['referenceRecovery']=R['reconcile'](db,board,registry,day,now=clock)[0]
        return result
    # Serialize this runner across invocations sharing the ledger. Never
    # auto-remove an abandoned lock: an operator must verify no active run.
    lock=ledger.with_name(ledger.name+'.ranking-runner.lock')
    try:fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    except FileExistsError:
        result['status']='runner_locked';return result
    try:
        with os.fdopen(fd,'w') as stream:stream.write(str(os.getpid()))
        cycle=W['cycle'](db,ledger,fixtures,live=True,permission_confirmed=True,now=now,opener=opener)
        result['weeklyCycle']=cycle
        result['requestsAttempted']=cycle['requestsAttempted']
        if not db.exists():
            result['status']='ranking_archive_unavailable';return result
        checked=now or dt.datetime.now(BKK)
        if checked.astimezone(BKK).date()!=day:
            result['status']='bangkok_date_changed';return result
        report,clone,materialized=R['reconcile'](db,board,registry,day,now=checked)
        result['referenceRecovery']=report
        # Content-addressed new copies: unchanged inputs/results need no write.
        digest=hashlib.sha256(json.dumps([board,clone],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        path=output_dir/(day.isoformat()+'-'+digest+'.json')
        if path.exists():
            with path.open('rb') as f:raw=f.read(R['LIMIT']+1)
            if len(raw)>R['LIMIT']:raise ValueError('existing_output_limit')
            saved=json.loads(raw)
            if saved.get('profile')!='private-bstats-reference-board-v1' or saved.get('originalBoardSha256')!=R['digest'](board) or saved.get('board')!=clone or saved.get('officialRankingVerified') is not False or saved.get('publicationEnabled') is not False:
                raise ValueError('existing_output_mismatch')
            result['status']='private_reference_reused'
        else:
            F['write_private'](path,board,clone,materialized)
            result['status']='private_reference_written'
            result['privateBoardWritten']=True
        if cycle['status']=='ranking_refresh_stopped':
            result['status']='private_reference_evaluated_provider_failed'
        return result
    finally:lock.unlink(missing_ok=True)

def self_test():
    now=dt.datetime(2026,12,10,8,tzinfo=dt.timezone.utc);day=now.astimezone(BKK).date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-10T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[dict(provider='Scores24',
        discipline='MS',sideId='a',sourceMemberIds=['101'],approved=True,
        reviewedAt=now.isoformat(),evidence='synthetic review')])
    html=b'<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test Alpha</a></td><td>1</td><td>MS</td><td>0</td></tr></table>'
    calls=[]
    class Response:
        status=200
        def __init__(self,url):
            self.url=url;self.headers=Message();self.headers['Content-Type']='text/html'
        def geturl(self):return self.url
        def read(self,n):return html[:n]
        def __enter__(self):return self
        def __exit__(self,*args):pass
    def fake(req,timeout):
        calls.append(req.full_url);return Response(req.full_url)
    with tempfile.TemporaryDirectory() as td:
        root=pathlib.Path(td);db=root/'archive.sqlite';ledger=root/'ledger.sqlite'
        out=root/'outputs';out.mkdir()
        args=(db,ledger,board,registry,day,out)
        assert run(*args,now=now,opener=fake)['status']=='private_ranking_runner_preview'
        assert run(*args,now=now,live=True,opener=fake)['status']=='permission_confirmation_required'
        assert run(db,ledger,board,dict(registry,bindings=[]),day,out,now=now,live=True,permission_confirmed=True,opener=fake)['status']=='no_approved_fixture_mappings'
        assert not calls and not db.exists() and not list(out.iterdir())
        lock=ledger.with_name(ledger.name+'.ranking-runner.lock');lock.touch()
        assert run(*args,now=now,live=True,permission_confirmed=True,opener=fake)['status']=='runner_locked'
        lock.unlink()
        r=run(*args,now=now,live=True,permission_confirmed=True,opener=fake)
        assert r['privateBoardWritten'] and r['requestsAttempted']==1
        assert r['referenceRecovery']['currentMaterialization']['filledPrivateReferenceCells']==2
        saved=list(out.iterdir());assert len(saved)==1
        r=run(*args,now=now,live=True,permission_confirmed=True,opener=fake)
        assert r['status']=='private_reference_reused' and r['requestsAttempted']==0
        assert len(calls)==1 and list(out.iterdir())==saved and not lock.exists()
    print('PASS: opt-in serialized private ranking runner, weekly quota guard, no mapping no request, idempotent output')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','ledger','registry','output-dir'):p.add_argument('--'+k,required=True)
    p.add_argument('--live',action='store_true')
    p.add_argument('--permission-confirmed',action='store_true')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    day=dt.datetime.now(BKK).date()
    board=Q['read'](ROOT/'dist/sports-daily/badminton'/(day.isoformat()+'.json.gz'))
    with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
    if len(raw)>P['LIMIT']:raise ValueError('input_limit')
    print(json.dumps(run(a.db,a.ledger,board,json.loads(raw),day,a.output_dir,
        live=a.live,permission_confirmed=a.permission_confirmed),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
