"""Import an authorized saved ranking page and generate a private identity review queue."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
I=runpy.run_path(str(ROOT/'badmintonstatistics-identity-candidates.py'))
M=I['M']
H=I['T']['H']
P=I['P']
UTC=dt.timezone.utc

def bootstrap(db,html,observed,board,registry,day,now=None,*,collect=None):
    now=now or dt.datetime.now(UTC)
    db=P['private_path'](db)
    if not db.parent.is_dir():raise ValueError('private_parent_required')
    if observed.utcoffset() is None or now.utcoffset() is None or observed>now:raise ValueError('invalid_observation')
    # Validate the actual board and registry before committing a source capture.
    mapping,_=M['build'](board,registry,day,now)
    capture=H['ingest'](db,html,'ranking',P['BASE']+'Rankings',observed,now)
    result=dict(status='private_capture_not_accepted',date=day.isoformat(),capture=capture,
        fixtureRows=mapping['fixtureRows'],identityReview=None,queueWritten=False,
        automaticApprovalEnabled=False,officialRankingVerified=False,publicationEnabled=False,requestsAttempted=0)
    if capture['status'] not in ('staged_private_candidates','already_staged'):return result
    # Capture remains committed if the subsequent diagnostic fails.
    candidates=[]
    try:
        review=I['suggest'](db,board,registry,day,now,collect=candidates)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        result['status']='private_capture_staged_review_unavailable'
        return result
    result['identityReview']=review
    result['status']='private_capture_and_identity_review_complete'
    if collect is not None:collect.extend(candidates)
    return result

def distinct(paths):
    for i,x in enumerate(paths):
        for y in paths[:i]:
            if x==y or (x.exists() and y.exists() and x.samefile(y)):raise ValueError('distinct_paths_required')

def read_input(path):
    with path.open('rb') as f:raw=f.read(P['LIMIT']+1)
    if len(raw)>P['LIMIT']:raise ValueError('input_limit')
    return raw.decode('utf-8-sig')

def self_test():
    now=dt.datetime(2026,12,9,8,tzinfo=UTC)
    day=now.date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        a='Test A',b='Test B',start='2026-12-09T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>100</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        records=[]
        try:bootstrap(db,html,now,dict(board,sport='other'),registry,day,now)
        except ValueError:pass
        else:raise AssertionError('invalid board accepted')
        assert not db.exists()
        r=bootstrap(db,html,now,board,registry,day,now,collect=records)
        assert r['status']=='private_capture_and_identity_review_complete'
        assert r['capture']['inserted']==1 and r['identityReview']['candidateCount']==1
        assert records[0]['approved'] is False and records[0]['requiresIndependentReview']
        assert bootstrap(db,html,now,board,registry,day,now)['capture']['status']=='already_staged'
        before=db.read_bytes()
        conflict=bootstrap(db,html.replace('100</td>','200</td>'),now,board,registry,day,now)
        assert conflict['status']=='private_capture_not_accepted' and conflict['identityReview'] is None
        assert db.read_bytes()==before
        assert bootstrap(db,html,now,board,registry,day,now+dt.timedelta(days=8))['identityReview']['candidateCount']==0
    print('PASS: saved page import, initial identity review, duplicate and conflict guards, stale observations')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','input','board','observed-at','output-review'):p.add_argument('--'+k,required=True)
    p.add_argument('--registry',help='Existing private approved registry; omit for an empty bootstrap registry')
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        db,src,out=map(P['private_path'],(a.db,a.input,a.output_review))
        board_path=pathlib.Path(a.board).resolve()
        reg=P['private_path'](a.registry) if a.registry else None
        distinct([db,src,out,board_path]+([reg] if reg else []))
        if out.exists() or not out.parent.is_dir():raise ValueError('new_private_output_required')
        registry=json.loads(read_input(reg)) if reg else dict(profile='reviewed-bstats-side-registry-v1',bindings=[])
        records=[]
        report=bootstrap(db,read_input(src),dt.datetime.fromisoformat(a.observed_at.replace('Z','+00:00')),
            M['O']['Q']['read'](board_path),registry,a.date,collect=records)
        if report['status']=='private_capture_and_identity_review_complete':
            try:
                with out.open('x',encoding='utf-8') as f:
                    json.dump(dict(profile='bstats-identity-candidates-v1',date=a.date.isoformat(),candidates=records),f,sort_keys=True)
                report['queueWritten']=True
            except OSError:
                report['status']='private_capture_staged_queue_write_failed'
        print(json.dumps(report,sort_keys=True))
        return 0 if report['queueWritten'] else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private ranking bootstrap unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
