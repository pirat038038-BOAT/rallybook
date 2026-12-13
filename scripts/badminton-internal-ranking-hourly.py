"""Scheduler-ready offline ranking recovery from the Rallybook private archive.
No provider requests. Only new private copies; never publish or overwrite source boards.
"""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3

ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/badminton-private-reference-recovery.py'))
F=R['F']; P=R['P']; Q=R['Q']; BKK=R['BKK']

def run(db,registry,output_dir,*,today=None,board_dir=None,now=None,write=False):
    now=now or dt.datetime.now(BKK)
    if now.utcoffset() is None:raise ValueError('aware_clock_required')
    today=today or now.astimezone(BKK).date()
    db=P['private_path'](db)
    out=P['private_path'](output_dir)
    if not db.is_file() or not out.is_dir():raise ValueError('private_archive_or_output_missing')
    board_dir=pathlib.Path(board_dir or ROOT/'dist/sports-daily/badminton')
    reports=[]
    for offset in (-1,0,1,2):
        day=today+dt.timedelta(days=offset)
        result=dict(date=day.isoformat(),status='snapshot_unavailable',privateBoardWritten=False)
        path=board_dir/(day.isoformat()+'.json.gz')
        if not path.is_file():
            reports.append(result);continue
        try:
            board=Q['read'](path)
            summary,clone,report=R['reconcile'](db,board,registry,day,now=now)
            result.update(status='evaluated',rows=report['fixtureRows'],columns={})
            for col,m in report['columns'].items():
                n=m['eligible']; filled=m.get('filled_private_reference',0)
                result['columns'][col]=dict(eligible=n,newFilled=filled,
                    existingUnverified=m.get('preserved_non_null',0),
                    newlyFilledPct=round(100*filled/n,2) if n else None,
                    additionalTo90ExcludingUnverified=max(0,(9*n+9)//10-filled))
            dest=out/(day.isoformat()+'-'+R['digest']([board,clone])+'.json')
            if write:
                if dest.exists():
                    with dest.open('rb') as f:raw=f.read(R['LIMIT']+1)
                    if len(raw)>R['LIMIT']:raise ValueError('existing_output_limit')
                    saved=json.loads(raw)
                    if saved.get('profile')!='private-bstats-reference-board-v1' or saved.get('publicationEnabled') is not False or saved.get('officialRankingVerified') is not False or saved.get('originalBoardSha256')!=R['digest'](board) or saved.get('board')!=clone:
                        raise ValueError('existing_output_mismatch')
                    result['status']='private_copy_reused'
                else:
                    F['write_private'](dest,board,clone,report)
                    result.update(status='private_copy_written',privateBoardWritten=True)
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
            result.update(status='recovery_failed')
        reports.append(result)
    return dict(status='offline_internal_ranking_cycle',dates=reports,requestsAttempted=0,
                publicationEnabled=False,officialRankingVerified=False,schedulerInstalled=False)

def self_test():
    import gzip,tempfile
    now=dt.datetime(2026,12,13,8,tzinfo=dt.timezone.utc);day=now.astimezone(BKK).date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-13T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[
        dict(provider='Scores24',discipline='MS',sideId='a',sourceMemberIds=['101'],
             approved=True,reviewedAt=now.isoformat(),evidence='synthetic review')])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>100</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        root=pathlib.Path(td);db=root/'archive.sqlite';out=root/'out';out.mkdir()
        F['A']['H']['ingest'](db,html,'ranking',P['BASE']+'Rankings',now,now)
        path=root/(day.isoformat()+'.json.gz')
        with gzip.open(path,'wt',encoding='utf-8') as f:json.dump(board,f)
        before=(db.read_bytes(),path.read_bytes())
        r=run(db,registry,out,board_dir=root,now=now)
        assert r['dates'][1]['columns']['referenceRankA']['newFilled']==1 and not list(out.iterdir())
        r=run(db,registry,out,board_dir=root,now=now,write=True)
        assert r['dates'][1]['privateBoardWritten'] and len(list(out.iterdir()))==1
        r=run(db,registry,out,board_dir=root,now=now,write=True)
        assert r['dates'][1]['status']=='private_copy_reused'
        assert r['dates'][2]['status']=='snapshot_unavailable'
        assert before==(db.read_bytes(),path.read_bytes())
    print('PASS: offline rolling rank recovery, private output, repeat reuse and source protection')

def main():
    p=argparse.ArgumentParser()
    for key in ('db','registry','output-dir'):p.add_argument('--'+key,required=True)
    p.add_argument('--write-private',action='store_true')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        report=run(a.db,json.loads(raw),a.output_dir,write=a.write_private)
        print(json.dumps(report,sort_keys=True))
        return int(any(r['status']=='recovery_failed' for r in report['dates']))
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private offline ranking recovery unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
