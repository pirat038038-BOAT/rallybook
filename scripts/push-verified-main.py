"""Preserve verified data commits despite a moving main ref.

Never force-push, resolve conflicts automatically or rerun data providers.
Retry only when the remote tip demonstrably advanced during a push,
or a fetch timed out before any rebase began.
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
        # Separate network fetch from local rebase. A timeout during a
        # combined pull can leave a partially started rebase; a fetch-only
        # timeout can be retried safely without touching tracked files.
        try:
            fetched=run(root,'fetch','--no-tags','origin','refs/heads/main',check=False)
        except subprocess.TimeoutExpired:
            if attempt+1>=attempts:
                raise RuntimeError('main fetch timed out; verified local commit retained')
            print('Main fetch timed out before rebase; retrying fetch only')
            delay(2**attempt)
            continue
        if fetched.returncode:
            raise RuntimeError('main fetch failed; retain verified local commit')
        r=run(root,'rebase','FETCH_HEAD',check=False)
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
    assert sum(x[0]=='fetch' for x in actions)==2
    assert actions.count(('rebase','FETCH_HEAD'))==2
    assert all('--force' not in x and '-f' not in x for x in actions)
    actions.clear()
    def conflict(root,*args,check=True):
        actions.append(args)
        return result(1) if args==('rebase','FETCH_HEAD') else result()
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
    actions.clear()
    def timeout_once(root,*args,check=True):
        actions.append(args)
        if args[0]=='fetch' and sum(x[0]=='fetch' for x in actions)==1:
            raise subprocess.TimeoutExpired(['git',*args],180)
        return result()
    push_verified(ROOT,delay=lambda _:None,run=timeout_once,tip=lambda _:'a')
    assert sum(x[0]=='fetch' for x in actions)==2
    assert actions.count(('rebase','FETCH_HEAD'))==1
    assert sum(x[0]=='push' for x in actions)==1
    actions.clear()
    def timeout_always(root,*args,check=True):
        actions.append(args)
        if args[0]=='fetch':raise subprocess.TimeoutExpired(['git',*args],180)
        return result()
    try:push_verified(ROOT,attempts=2,delay=lambda _:None,run=timeout_always,tip=lambda _:'a')
    except RuntimeError:pass
    else:raise AssertionError('fetch timeout ignored')
    assert sum(x[0]=='fetch' for x in actions)==2
    assert not any(x[0] in ('rebase','push') for x in actions)
    print('PASS bounded main push retry, conflict stop, auth stop and fetch-only timeout retry')

if __name__=='__main__':
    if '--self-test' in sys.argv:self_test()
    else:push_verified()
