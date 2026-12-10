"""Bounded private historical ranking page batch import; dry run by default."""
import argparse
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
C=runpy.run_path(str(ROOT/'badmintonstatistics-ranking-page-coverage.py'))
A=C['A']
P=C['P']
UTC=dt.timezone.utc
MAX_FILES=100

def batch(db,inputs,*,apply=False,now=None):
    now=now or dt.datetime.now(UTC)
    if now.utcoffset() is None:raise ValueError('invalid_clock')
    db=P['private_path'](db)
    paths=[P['private_path'](x) for x in inputs]
    if not 1<=len(paths)<=MAX_FILES or not db.parent.is_dir():raise ValueError('invalid_batch_scope')
    for i,p in enumerate(paths):
        if p.suffix.lower() not in ('.html','.htm') or p==db or p in paths[:i]:raise ValueError('distinct_html_inputs_required')
        for other in [db]+paths[:i]:
            if p.exists() and other.exists() and p.samefile(other):raise ValueError('distinct_inputs_required')
    def run(target):
        before=C['coverage'](target,now) if target.exists() else None
        outcomes=[]
        for i,p in enumerate(paths,1):
            # Validate input before touching storage. A storage or integrity
            # failure stops the batch rather than being treated as bad HTML.
            try:
                with p.open('rb') as f:raw=f.read(P['LIMIT']+1)
                if len(raw)>P['LIMIT']:raise ValueError('input_limit')
                html=raw.decode('utf-8-sig')
                preview,rows=P['preview'](html,'ranking',P['BASE']+'Rankings')
                scope=preview.get('rankingPageScope')
                if scope is None or not rows or preview['rejectedRows'] or dt.date.fromisoformat(scope['rankingPeriod'])>now.date():raise ValueError('invalid_scope')
                keys=[tuple(sorted(r['sourceMemberIds'])) for r in rows]
                if len(keys)!=len(set(keys)) or any(not r['name'].strip() for r in rows):raise ValueError('invalid_identity')
            except (OSError,ValueError,TypeError,KeyError,OverflowError):
                outcomes.append(dict(inputIndex=i,status='rejected_input',inserted=0))
                continue
            try:
                r=A['archive'](target,html,now)
                outcomes.append(dict(inputIndex=i,status=r['status'],scope=r['scope'],inserted=r['inserted']))
            except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
                outcomes.append(dict(inputIndex=i,status='storage_failed',inserted=0))
                break
        after=C['coverage'](target,now) if target.exists() and not any(r['status']=='storage_failed' for r in outcomes) else None
        rejected=sum(r['status']=='rejected_input' for r in outcomes)
        failed=sum(r['status']=='storage_failed' for r in outcomes)
        return dict(status='batch_storage_failed' if failed else 'batch_completed_with_rejections' if rejected else 'batch_completed',
            mode='apply' if apply else 'dry_run',inputFiles=len(paths),processedFiles=len(outcomes),
            unprocessedFiles=len(paths)-len(outcomes),rejectedFiles=rejected,storageFailures=failed,
            newPages=sum(r['status']=='private_scoped_page_archived' for r in outcomes),
            duplicatePages=sum(r['status']=='already_archived' for r in outcomes),
            insertedRows=sum(r['inserted'] for r in outcomes),
            committedRows=sum(r['inserted'] for r in outcomes) if apply else 0,
            projectedOnly=not apply,outcomes=outcomes,
            coverageBefore=before,coverageAfter=after,archiveWritesEnabled=apply,
            perPageTransactions=True,currentRankingEligible=False,officialRankingVerified=False,
            publicationEnabled=False,requestsAttempted=0)
    if apply:return run(db)
    # Preview against a disposable SQLite backup, never copy raw WAL files.
    with tempfile.TemporaryDirectory() as td:
        target=pathlib.Path(td)/'preview.sqlite'
        if db.exists():
            src=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=10)
            dst=sqlite3.connect(target)
            try:src.backup(dst)
            finally:dst.close();src.close()
        return run(target)

def self_test():
    now=dt.datetime(2026,12,10,4,tzinfo=UTC)
    def html(ident,rank):
        filters=''.join(f'<select id="{k}"><option selected="selected" value="{v}">{v}</option></select>' for k,v in (
            ('rankingPeriodType','unified'),('rankingPeriodsSelect','2025-05-05'),('categorySelect','MS'),('countrySelection','%'),('pageSizeSelect','25')))
        return filters+f'<input id="rankinglist_totalRows" value="2"><table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid={ident}">Test {ident}</a></td><td>{rank}</td><td>MS</td><td>100</td></tr></table>'
    with tempfile.TemporaryDirectory() as td:
        root=pathlib.Path(td)
        db=root/'pages.sqlite'
        a,b,c,d=[root/(x+'.html') for x in 'abcd']
        a.write_text(html('1',1));b.write_text(html('2',2));c.write_text(html('1',1));d.write_text('bad')
        r=batch(db,[a,b,c,d],now=now)
        assert not db.exists() and r['newPages']==2 and r['duplicatePages']==1 and r['rejectedFiles']==1
        assert r['committedRows']==0 and r['projectedOnly']
        assert r['coverageAfter']['groups'][0]['identityCoveragePct']==100
        r=batch(db,[a,b,c,d],apply=True,now=now)
        assert db.exists() and r['insertedRows']==2 and r['committedRows']==2 and r['status']=='batch_completed_with_rejections'
        before=db.read_bytes()
        r=batch(db,[a,b],now=now)
        assert r['newPages']==0 and r['duplicatePages']==2 and db.read_bytes()==before
        assert batch(db,[a,b],apply=True,now=now)['insertedRows']==0
        try:batch(db,[a,a],now=now)
        except ValueError:pass
        else:raise AssertionError('duplicate path accepted')
    print('PASS: bounded batch, dry-run backup, duplicate pages, partial rejection and reconciled coverage')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--db',required=True)
    p.add_argument('--input',nargs='+',required=True)
    p.add_argument('--apply',action='store_true',help='Commit validated pages individually; default dry run')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        r=batch(a.db,a.input,apply=a.apply)
        print(json.dumps(r,sort_keys=True))
        return 0 if r['status']=='batch_completed' else 1
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('Private historical batch unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
