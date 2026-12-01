"""Preserve verified data commits despite a moving main ref.

Never force-push, resolve conflicts automatically or rerun data providers.
Retry only when the remote tip demonstrably advanced during a push.
"""
import pathlib
import subprocess
import sys
import time

ROOT=pathlib.Path(__file__).resolve().parents[1]
MAX_ATTEMPTS=4

def git(root,*args,check=True):
    return subprocess.run(['git',*args],cwd=root,text=True,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,check=check,timeout=180)

def remote_tip(root):
    p=git(root,'ls-remote','--exit-code','origin','refs/heads/main')
    parts=p.stdout.strip().split()
    if len(parts)!=2 or parts[1]!='refs/heads/main' or len(parts[0])!=40:
        raise RuntimeError('unexpected remote main ref')
    return parts[0]

def push_verified(root=ROOT,attempts=MAX_ATTEMPTS,delay=time.sleep,run=git,tip=remote_tip):
    if run(root,'status','--porcelain','--untracked-files=no').stdout.strip():
        raise RuntimeError('tracked worktree changes must be committed before publication')
    for attempt in range(attempts):
        before=tip(root)
        # Fetch the current history before rebasing; never auto-resolve.
        r=run(root,'pull','--rebase','origin','main',check=False)
        if r.returncode:
            run(root,'rebase','--abort',check=False)
            raise RuntimeError('rebase failed; retain remote data; inspect conflicts')
        p=run(root,'push','origin','HEAD:main',check=False)
        if not p.returncode:
            print('Verified data commit pushed to main without force')
            return
        after=tip(root)
        if after==before or attempt+1>=attempts:
            raise RuntimeError('main push rejected; no safe retry remains')
        # Only retry a race, not auth, policy, transport or remote hook failures.
        error=p.stdout+'\n'+p.stderr
        if not any(x in error for x in ('(fetch first)','(non-fast-forward)','cannot lock ref')):
            raise RuntimeError('main push failed for a reason other than concurrent update')
        print('Concurrent main update detected; rebasing verified commits again')
        delay(2**attempt)
    raise RuntimeError('retry limit exceeded')

def self_test():
    from types import SimpleNamespace
    def result(code=0,stdout='',stderr=''):return SimpleNamespace(returncode=code,stdout=stdout,stderr=stderr)
    actions=[]
    tips=iter(['a','b','b'])
    pushes=iter([result(1,stderr='[rejected] (fetch first)'),result()])
    def mock(root,*args,check=True):
        actions.append(args)
        return next(pushes) if args[0]=='push' else result()
    push_verified(ROOT,delay=lambda _:None,run=mock,tip=lambda _:next(tips))
    assert sum(x[0]=='push' for x in actions)==2
    assert sum(x[0]=='pull' for x in actions)==2
    assert all('--force' not in x and '-f' not in x for x in actions)
    actions.clear()
    def conflict(root,*args,check=True):
        actions.append(args)
        return result(1) if args[0]=='pull' else result()
    try:push_verified(ROOT,run=conflict,tip=lambda _:'a')
    except RuntimeError:pass
    else:raise AssertionError('conflict was ignored')
    assert ('rebase','--abort') in actions and not any(x[0]=='push' for x in actions)
    actions.clear()
    def denied(root,*args,check=True):
        actions.append(args)
        return result(1,stderr='authentication failed') if args[0]=='push' else result()
    tips=iter(['a','b'])
    try:push_verified(ROOT,run=denied,tip=lambda _:next(tips))
    except RuntimeError:pass
    else:raise AssertionError('auth failure ignored')
    assert sum(x[0]=='push' for x in actions)==1
    print('PASS bounded main push retry, conflict stop and auth stop')

if __name__=='__main__':
    if '--self-test' in sys.argv:self_test()
    else:push_verified()
