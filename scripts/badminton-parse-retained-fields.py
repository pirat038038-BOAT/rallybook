"""Read-only, conservative historical field recovery preview for private Parse archives."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import sqlite3
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
G=runpy.run_path(str(ROOT/'badminton-parse-game-score.py'))
S=runpy.run_path(str(ROOT/'badminton-parse-match-staging.py'))
UTC=dt.timezone.utc
FIELDS=('discipline','round','completeScore')

def complete_score(value):
    status,games=G['parse_score'](value)
    if status!='parsed_candidate' or not all(g[2] for g in games):return False
    return max(sum(a>b for a,b,_ in games),sum(b>a for a,b,_ in games))==2

def present(row,field):
    value=row[field]
    if field=='discipline':return value in S['DISCIPLINES']
    if field=='completeScore':return complete_score(value)
    return isinstance(value,str) and bool(value.strip())

def preview(db,target,now=None,*,collect=None):
    now=now or dt.datetime.now(UTC)
    if type(target) is not dt.date or now.tzinfo is None or now.utcoffset() is None:raise ValueError('invalid_scope')
    db=S['private_path'](db)
    con=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=5)
    try:
        con.execute('BEGIN')
        scopes=collections.defaultdict(list)
        for code,stamp,count in con.execute('SELECT tournament_code,observed_at,row_count FROM match_candidate_snapshots WHERE requested_date=?',(target.isoformat(),)):
            observed=dt.datetime.fromisoformat(stamp)
            if observed.tzinfo is None or observed.utcoffset() is None or observed>now or type(count) is not int or count<1:raise ValueError('invalid_snapshot')
            scopes[code].append((observed,stamp,count))
        orphan=con.execute("""SELECT 1 FROM match_candidate_rows r WHERE requested_date=? AND NOT EXISTS
             (SELECT 1 FROM match_candidate_snapshots s WHERE s.tournament_code=r.tournament_code AND s.requested_date=r.requested_date AND s.observed_at=r.observed_at) LIMIT 1""",(target.isoformat(),)).fetchone()
        if orphan:raise ValueError('orphan_rows')
        metrics={f:collections.Counter() for f in FIELDS}
        totals=collections.Counter()
        for code,snapshots in scopes.items():
            snapshots.sort()
            if len({s[0] for s in snapshots})!=len(snapshots):raise ValueError('ambiguous_snapshot_time')
            history=collections.defaultdict(list)
            latest={}
            for _,stamp,count in snapshots:
                current={}
                for mid,match_code,category,a,b,score,round_text in con.execute("""SELECT match_id,match_code,discipline,player_a,player_b,score_text,round_text
                         FROM match_candidate_rows WHERE tournament_code=? AND requested_date=? AND observed_at=?""",(code,target.isoformat(),stamp)):
                    if mid in current or not a or not b or a==b:raise ValueError('invalid_candidate_identity')
                    row=dict(matchCode=match_code,discipline=category,participants=(a,b),completeScore=score,round=round_text,observedAt=stamp)
                    current[mid]=row
                    history[mid].append(row)
                if len(current)!=count:raise ValueError('snapshot_count_mismatch')
                latest=current
            totals['latestRows']+=len(latest)
            totals['priorOnlyRowsExcluded']+=len(history.keys()-latest.keys())
            for mid,row in latest.items():
                earlier=history[mid][:-1]
                identity_ok=all(p['participants']==row['participants'] for p in earlier)
                codes={p['matchCode'] for p in history[mid] if p['matchCode'] is not None}
                categories={p['discipline'] for p in history[mid] if p['discipline'] is not None}
                identity_ok=identity_ok and len(codes)<=1 and len(categories)<=1
                for field in FIELDS:
                    m=metrics[field]
                    m['eligible']+=1
                    if present(row,field):
                        m['presentBefore']+=1
                        continue
                    # No overwrite of any non-null field, even malformed or partial.
                    if row[field] is not None:
                        m['existingNonNullBlocked']+=1
                        continue
                    if not identity_ok:
                        m['identityConflictBlocked']+=1
                        continue
                    values={p[field] for p in earlier if p[field] is not None}
                    if len(values)>1:
                        m['historicalConflictBlocked']+=1
                    elif len(values)==1 and any(present(p,field) for p in earlier):
                        m['recoverableMissing']+=1
                        if collect is not None:
                            prior=next(p for p in reversed(earlier) if present(p,field))
                            collect.append((code,target.isoformat(),mid,row['observedAt'],field,prior['observedAt'],prior[field]))
                    else:
                        m['noUsableHistory']+=1
        out={}
        for field,m in metrics.items():
            n=m['eligible']
            after=m['presentBefore']+m['recoverableMissing']
            if sum(m[k] for k in ('presentBefore','recoverableMissing','existingNonNullBlocked','identityConflictBlocked','historicalConflictBlocked','noUsableHistory'))!=n:raise ValueError('coverage_partition_mismatch')
            out[field]={k:m[k] for k in ('eligible','presentBefore','recoverableMissing','existingNonNullBlocked','identityConflictBlocked','historicalConflictBlocked','noUsableHistory')}
            out[field].update(hypotheticalPresentAfter=after,coverageBeforePct=round(100*m['presentBefore']/n,2) if n else None,hypotheticalCoverageAfterPct=round(100*after/n,2) if n else None)
        return dict(status='retention_preview',requestedDate=target.isoformat(),latestRows=totals['latestRows'],priorOnlyRowsExcluded=totals['priorOnlyRowsExcluded'],
                    tournamentScopes=len(scopes),fields=out,requestsAttempted=0,sourceWrites=0,previewOnly=True,publicationEnabled=False,
                    scoreOrientationVerified=False,officialDataImported=False)
    finally:
        con.close()

def self_test():
    now=dt.datetime(2026,12,8,tzinfo=UTC)
    target=now.date()
    code='00000000-0000-4000-8000-00000000000A'
    def row(i,**changes):
        return dict(dict(match_id=i,player_1_name='Synthetic A',player_2_name='Synthetic B',score_string='21-10 21-15',round='Final',discipline='MS'),**changes)
    def stage(db,rows,stamp):
        S['stage'](db,dict(status='success',data=rows),code,target.isoformat(),stamp,stamp)
    with tempfile.TemporaryDirectory() as td:
        db=pathlib.Path(td)/'matches.sqlite'
        S['initialize'](db)
        assert preview(db,target,now)['fields']['round']['coverageBeforePct'] is None
        stage(db,[row(i) for i in range(1,6)],now)
        later=now+dt.timedelta(hours=1)
        stage(db,[row(1,score_string=None,round=None,discipline=None),
                  row(2,player_1_name='Different',round=None,score_string=None),
                  row(3,score_string='21-10 10-8'),row(4,round='Semi-final')],later)
        final=later+dt.timedelta(hours=1)
        stage(db,[row(1,score_string=None,round=None,discipline=None),
                  row(2,player_1_name='Different',round=None,score_string=None),
                  row(3,score_string='21-10 10-8'),row(4,round=None)],final)
        before=db.read_bytes()
        result=preview(db,target,final)
        assert result['latestRows']==4 and result['priorOnlyRowsExcluded']==1
        assert result['fields']['discipline']['recoverableMissing']==1
        assert result['fields']['round']['recoverableMissing']==1
        assert result['fields']['round']['historicalConflictBlocked']==1
        assert result['fields']['round']['identityConflictBlocked']==1
        assert result['fields']['completeScore']['recoverableMissing']==1
        assert result['fields']['completeScore']['existingNonNullBlocked']==1
        assert result['fields']['completeScore']['identityConflictBlocked']==1
        assert result['fields']['completeScore']['coverageBeforePct']==25.0
        assert result['fields']['completeScore']['hypotheticalCoverageAfterPct']==50.0
        assert db.read_bytes()==before and 'Synthetic A' not in json.dumps(result)
        records=[]
        assert preview(db,target,final,collect=records)==result
        assert len(records)==3 and {r[4] for r in records}==set(FIELDS)
        assert all(r[2]=='1' and r[3]>r[5] for r in records)
        assert db.read_bytes()==before
    print('PASS: historical retention preview, exact ordered identities, conflict quarantine, no writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--match-db',required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        print(json.dumps(preview(a.match_db,a.date),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,sqlite3.Error,KeyError):
        print('Private historical retention preview unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
