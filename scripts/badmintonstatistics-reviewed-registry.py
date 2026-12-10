"""Apply explicit independent identity review decisions to a NEW private registry."""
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
P=I['P']
T=I['T']
UTC=dt.timezone.utc

def apply(db,board,registry,decisions,day,now=None):
    now=now or dt.datetime.now(UTC)
    if not isinstance(decisions,dict) or decisions.get('profile')!='bstats-independent-identity-decisions-v1' or decisions.get('date')!=day.isoformat() or not isinstance(decisions.get('decisions'),list):raise ValueError('invalid_decisions')
    candidates=[]
    report=I['suggest'](db,board,registry,day,now,collect=candidates)
    def key(r):return (r['provider'],r['discipline'],r['sideId'])
    current={key(r):r for r in candidates}
    seen=set()
    additions=[]
    rejected=0
    for d in decisions['decisions']:
        if not isinstance(d,dict):raise ValueError('invalid_decision')
        k=key(d)
        if k in seen:raise ValueError('duplicate_decision')
        seen.add(k)
        c=current.get(k)
        if c is None or d.get('sourceMemberIds')!=c['sourceMemberIds'] or d.get('observedAt')!=c['observedAt']:raise ValueError('stale_or_changed_candidate')
        if d.get('decision')=='reject':
            rejected+=1
            continue
        if d.get('decision')!='approve' or d.get('independentReviewConfirmed') is not True:raise ValueError('explicit_independent_approval_required')
        reviewed=M['O']['A']['aware'](d['reviewedAt'])
        if not M['O']['A']['aware'](c['observedAt'])<=reviewed<=now:raise ValueError('invalid_review_time')
        evidence=d.get('evidence')
        if not isinstance(evidence,str) or not evidence.strip() or len(evidence)>2000:raise ValueError('review_evidence_required')
        additions.append(dict(provider=k[0],discipline=k[1],sideId=k[2],
            sourceMemberIds=c['sourceMemberIds'],approved=True,reviewedAt=d['reviewedAt'],evidence=evidence))
    updated=dict(profile=registry['profile'],bindings=registry['bindings']+additions)
    before=report['mappingReport']
    after,_=M['build'](board,updated,day,now)
    if after['mappedFixtureRows']<before['mappedFixtureRows']:raise ValueError('mapping_regression')
    return dict(status='private_review_decisions_applied',date=day.isoformat(),
        candidateCount=len(candidates),explicitApprovals=len(additions),explicitRejections=rejected,
        unreviewedCandidates=len(candidates)-len(seen),mappedFixturesBefore=before['mappedFixtureRows'],
        mappedFixturesAfter=after['mappedFixtureRows'],sideReasonsBefore=before['sideReasons'],
        sideReasonsAfter=after['sideReasons'],registryBindings=len(updated['bindings']),
        automaticApprovalEnabled=False,independentReviewAssertionChecked=True,
        independentEvidenceExternallyVerified=False,officialRankingVerified=False,
        publicationEnabled=False,requestsAttempted=0,sourceWrites=0),updated

def self_test():
    now=dt.datetime(2026,12,9,8,tzinfo=UTC)
    day=now.date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',a='Test A',b='Test B',
        start='2026-12-09T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr>'
    for i,name in [('101','Test A'),('202','Test B')]:
        html+=f'<tr><td><a href="/Player?playerid={i}">{name}</a></td><td>1</td><td>MS</td><td>100</td></tr>'
    html+='</table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        T['H']['ingest'](db,html,'ranking',P['BASE']+'Rankings',now,now)
        before=db.read_bytes()
        records=[]
        I['suggest'](db,board,registry,day,now,collect=records)
        def decision(c):
            return dict(c,decision='approve',independentReviewConfirmed=True,reviewedAt=now.isoformat(),evidence='synthetic independent review')
        def bundle(*d):return dict(profile='bstats-independent-identity-decisions-v1',date=day.isoformat(),decisions=list(d))
        r,updated=apply(db,board,registry,bundle(decision(records[0])),day,now)
        assert r['explicitApprovals']==1 and r['mappedFixturesAfter']==0
        assert r['sideReasonsAfter']['A']=={'mapped':1}
        r,updated=apply(db,board,registry,bundle(*map(decision,records)),day,now)
        assert r['mappedFixturesAfter']==1 and len(updated['bindings'])==2
        for bad in (dict(decision(records[0]),independentReviewConfirmed=False),
                    dict(decision(records[0]),observedAt='2025-01-01T00:00:00+00:00'),
                    dict(decision(records[0]),sourceMemberIds=['999'])):
            try:apply(db,board,registry,bundle(bad),day,now)
            except ValueError:pass
            else:raise AssertionError('unverified or stale decision accepted')
        assert registry['bindings']==[] and db.read_bytes()==before
    print('PASS: explicit independent decisions, current candidate revalidation, partial and full reviewed registry, no automatic approvals')

def main():
    p=argparse.ArgumentParser()
    for k in ('db','board','registry','decisions','output-registry'):p.add_argument('--'+k,required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        db,reg,dec,out=map(P['private_path'],(a.db,a.registry,a.decisions,a.output_registry))
        board=pathlib.Path(a.board).resolve()
        paths=[db,reg,dec,out,board]
        if len(set(paths))!=len(paths) or out.exists() or not out.parent.is_dir():raise ValueError('distinct_new_output_required')
        for i,x in enumerate(paths):
            for y in paths[:i]:
                if x.exists() and y.exists() and x.samefile(y):raise ValueError('distinct_paths_required')
        def read(p):
            with p.open('rb') as f:raw=f.read(P['LIMIT']+1)
            if len(raw)>P['LIMIT']:raise ValueError('input_limit')
            return json.loads(raw)
        report,updated=apply(db,M['O']['Q']['read'](board),read(reg),read(dec),a.date)
        with out.open('x',encoding='utf-8') as f:json.dump(updated,f,sort_keys=True)
        print(json.dumps(report,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError,sqlite3.Error):
        print('Private reviewed registry unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
