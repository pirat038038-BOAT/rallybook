"""Automatically plan retained football recovery from a prior Git snapshot.
Read-only: never modify canonical boards or call sports providers.
"""
import datetime as dt
import gzip
import json
import pathlib
import runpy
import subprocess

ROOT=pathlib.Path(__file__).resolve().parents[1]
V=runpy.run_path(str(ROOT/'scripts/football-v101093-recovery-verification.py'))
R=V['R']
A=V['A']

def git(*args):
    return subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)

def decode(raw,day):
    doc=json.loads(gzip.decompress(raw))
    if not isinstance(doc,dict) or doc.get('sport')!='football' or doc.get('date')!=day or not isinstance(doc.get('matches'),list):
        raise ValueError('Invalid snapshot: '+day)
    return doc

def snapshot_paths(now):
    return { (now.astimezone(A['TZ']).date()+dt.timedelta(days=i)).isoformat(): 'dist/sports-daily/football/'+(now.astimezone(A['TZ']).date()+dt.timedelta(days=i)).isoformat()+'.json.gz' for i in range(3)}

def plan(now):
    paths=snapshot_paths(now)
    current={day:(ROOT/p).read_bytes() for day,p in paths.items() if (ROOT/p).is_file()}
    after={day:decode(raw,day) for day,raw in current.items()}
    base={'checkedAt':now.isoformat(),'mode':'dry_run','networkRequests':0,'canonicalBoardsWritten':0,'currentDates':sorted(after)}
    commits=git('log','--first-parent','-n','12','--format=%H','HEAD','--',*paths.values())
    if commits.returncode!=0:
        return {**base,'status':'git_history_unavailable'}
    for sha in commits.stdout.decode('ascii').splitlines():
        before={}
        changed=False
        for day,p in paths.items():
            blob=git('show',sha+':'+p)
            if blob.returncode!=0:
                continue
            before[day]=decode(blob.stdout,day)
            if day in current and blob.stdout!=current[day]:
                changed=True
        if not changed:
            continue
        # A missing day could hide duplicate identities. Require the same dates.
        if set(before)!=set(after):
            continue
        proposals,report=R['recover'](before,after,now)
        hypothetical={day:{**board,'matches':[proposals[row['id']][1] if isinstance(row,dict) and row.get('id') in proposals and proposals[row['id']][0]==day else row for row in board['matches']]} for day,board in after.items()}
        proof=V['verified_cells'](after,hypothetical,now,proposals,report['rejectedCandidates'])
        return {**base,'status':'planned_not_applied','baselineCommit':sha,'baselineDates':sorted(before),'plan':report,'verification':proof,'safeForReview':proof['previouslyAvailableNowMissing']==0 and proof['verifiedRecoveredCells']==report['verifiedRecoveredCells'],'scope':'Exact retained fixture evidence only; hypothetical verification, not recovered production data'}
    return {**base,'status':'no_distinct_comparable_baseline','scope':'No eligible prior snapshot in bounded Git history; no recovery inferred'}

if __name__=='__main__':
    print(json.dumps(plan(dt.datetime.now(dt.timezone.utc)),ensure_ascii=False,indent=2))
