"""Bounded historical private reference backfill using approved, as-of side bindings."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import pathlib
import runpy
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/badminton-private-reference-materialize.py'))
P=F['P'];Q=F['Q'];BKK=F['BKK'];A=F['A']

def recover(db,boards,registry,first,last,now=None):
    now=now or dt.datetime.now(BKK)
    if type(first) is not dt.date or type(last) is not dt.date or not 0<=(last-first).days<30 or last>=now.astimezone(BKK).date():
        raise ValueError('invalid_historical_window')
    if registry.get('profile')!='reviewed-bstats-side-registry-v1' or not isinstance(registry.get('bindings'),list):
        raise ValueError('invalid_registry')
    # Reject malformed or future approvals rather than silently filtering them.
    for b in registry['bindings']:
        if b.get('approved') is not True or A['aware'](b['reviewedAt'])>now:
            raise ValueError('invalid_reviewed_binding')
    if any(d<first or d>last for d in boards):raise ValueError('board_outside_window')
    results=[];totals=collections.Counter();columns=collections.defaultdict(collections.Counter)
    for offset in range((last-first).days+1):
        day=first+dt.timedelta(days=offset)
        if day not in boards:
            results.append(dict(date=day.isoformat(),status='stored_board_missing'))
            totals['missingDates']+=1
            continue
        board=boards[day]
        Q['audit'](board,None,day,now)
        # For retrospective backfill, require approval before the start of the
        # fixture date. This intentionally excludes same-day or later reviews.
        cutoff=dt.datetime.combine(day,dt.time.min,tzinfo=BKK)
        eligible=dict(registry,bindings=[b for b in registry['bindings'] if A['aware'](b['reviewedAt'])<cutoff])
        report,clone=F['materialize'](db,board,eligible,day,now)
        report.update(status='private_historical_reference_materialization',excludedLaterApprovals=len(registry['bindings'])-len(eligible['bindings']))
        results.append(dict(date=day.isoformat(),status=report['status'],report=report,
            originalBoardSha256=hashlib.sha256(json.dumps(board,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            board=clone))
        totals['inspectedDates']+=1
        totals['fixtureRows']+=report['fixtureRows']
        totals['filledPrivateReferenceCells']+=report['filledPrivateReferenceCells']
        totals['filledPrivateReferenceSides']+=report['filledPrivateReferenceSides']
        for field,counts in report['columns'].items():columns[field].update(counts)
    summary=dict(status='private_historical_reference_backfill',firstDate=first.isoformat(),lastDate=last.isoformat(),
        requestedDates=(last-first).days+1,inspectedDates=totals['inspectedDates'],missingDates=totals['missingDates'],
        fixtureRows=totals['fixtureRows'],filledPrivateReferenceCells=totals['filledPrivateReferenceCells'],
        filledPrivateReferenceSides=totals['filledPrivateReferenceSides'],columns={k:dict(v) for k,v in sorted(columns.items())},
        historicalApprovalPolicy='before_bangkok_fixture_date',archiveReadsAtomicAcrossDates=False,
        dateReports=[{k:v for k,v in r.items() if k not in ('board','originalBoardSha256')} for r in results],
        actualOfficialRankWrites=0,productionWrites=0,requestsAttempted=0,publicationEnabled=False)
    if sum(v['filled_private_reference'] for v in columns.values())!=totals['filledPrivateReferenceCells']:raise ValueError('fill_count_mismatch')
    return summary,results

def write_private(path,summary,results):
    path=P['private_path'](path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(dict(profile='private-bstats-historical-reference-backfill-v1',officialRankingVerified=False,
                summary=summary,dates=results),f,ensure_ascii=False,sort_keys=True)
    except BaseException:
        path.unlink(missing_ok=True);raise

def self_test():
    now=dt.datetime(2026,12,10,8,tzinfo=dt.timezone.utc)
    day=dt.date(2026,12,8);old=now-dt.timedelta(days=3)
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-08T20:00:00+07:00',gender='men',discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    registry=dict(profile='reviewed-bstats-side-registry-v1',bindings=[
        dict(provider='Scores24',discipline='MS',sideId='a',sourceMemberIds=['101'],approved=True,
            reviewedAt=old.isoformat(),evidence='synthetic review'),
        dict(provider='Scores24',discipline='MS',sideId='b',sourceMemberIds=['202'],approved=True,
            reviewedAt=now.isoformat(),evidence='synthetic later review')])
    html='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test Alpha</a></td><td>1</td><td>MS</td><td>0</td></tr><tr><td><a href="/Player?playerid=202">Test Beta</a></td><td>2</td><td>MS</td><td>100</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'archive.sqlite'
        A['H']['ingest'](db,html,'ranking',P['BASE']+'Rankings',old,now)
        A['H']['ingest'](db,html.replace('<td>1</td>','<td>9</td>'),'ranking',P['BASE']+'Rankings',now,now)
        before=db.read_bytes();original=json.dumps(board,sort_keys=True)
        r,results=recover(db,{day:board},registry,day,day+dt.timedelta(days=1),now)
        assert r['inspectedDates']==1 and r['missingDates']==1 and r['filledPrivateReferenceCells']==2
        assert results[0]['report']['excludedLaterApprovals']==1
        refs=results[0]['board']['matches'][0]['bstatsReferenceRanks']
        assert refs[0]['referenceRank']==1 and refs[0]['referencePoints']==0 and refs[1] is None
        assert recover(db,{day:board},dict(registry,bindings=registry['bindings'][1:]),day,day,now)[0]['filledPrivateReferenceCells']==0
        assert db.read_bytes()==before and json.dumps(board,sort_keys=True)==original
        path=pathlib.Path(td)/'recovery.json'
        write_private(path,r,results)
        assert json.loads(path.read_bytes())['summary']['filledPrivateReferenceCells']==2
        try:write_private(path,r,results)
        except FileExistsError:pass
        else:raise AssertionError('overwrote output')
    print('PASS: bounded historical dates, as-of source capture and approvals, missing dates, exclusive private output')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--first',type=dt.date.fromisoformat,required=True)
    p.add_argument('--last',type=dt.date.fromisoformat,required=True)
    p.add_argument('--db',required=True)
    p.add_argument('--registry',required=True)
    p.add_argument('--output-private')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    now=dt.datetime.now(BKK)
    if not 0<=(a.last-a.first).days<30 or a.last>=now.date():p.error('historical date range must contain 1-30 past dates')
    with P['private_path'](a.registry).open('rb') as f:raw=f.read(P['LIMIT']+1)
    if len(raw)>P['LIMIT']:raise ValueError('input_limit')
    root=ROOT/'dist/sports-daily/badminton'
    boards={}
    for i in range((a.last-a.first).days+1):
        day=a.first+dt.timedelta(days=i)
        path=root/(day.isoformat()+'.json.gz')
        if path.exists():boards[day]=Q['read'](path)
    summary,results=recover(a.db,boards,json.loads(raw),a.first,a.last,now)
    if a.output_private:write_private(a.output_private,summary,results)
    print(json.dumps(dict(summary,privateBackfillWritten=bool(a.output_private)),sort_keys=True))

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
