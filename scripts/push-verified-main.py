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
MAX_ATTEMPTS=7

class ConcurrentPushExhausted(RuntimeError):
    """Only confirmed concurrent non-fast-forward races exhausted retries."""

def retry_delay(attempt):
    # Bounded exponential delay gives concurrent code writers time to settle.
    return min(2**attempt, 15)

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
        print(f'Verified main push attempt {attempt+1}/{attempts}',flush=True)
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
            delay(retry_delay(attempt))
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
        # Only retry a race, not auth, policy, transport or remote hook failures.
        error=p.stdout+'\n'+p.stderr
        if not any(x in error for x in ('(fetch first)','(non-fast-forward)','cannot lock ref')):
            raise RuntimeError('main push failed for a reason other than concurrent update')
        if after==before:
            raise RuntimeError('main push rejected without remote advancement; verified commit retained')
        if attempt+1>=attempts:
            raise ConcurrentPushExhausted('main push retry budget exhausted due to concurrent updates; verified commit retained')
        print(f'Concurrent main update detected; retry in {retry_delay(attempt)}s',flush=True)
        delay(retry_delay(attempt))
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
    actions.clear()
    delays=[]
    tips=iter([str(i) for i in range(13)])
    push_count=0
    def busy_main(root,*args,check=True):
        nonlocal push_count
        actions.append(args)
        if args[0]=='push':
            push_count+=1
            return result(1,stderr='[rejected] (fetch first)') if push_count<7 else result()
        return result()
    push_verified(ROOT,delay=delays.append,run=busy_main,tip=lambda _:next(tips))
    assert push_count==7 and delays==[1,2,4,8,15,15]
    assert all('--force' not in x and '-f' not in x for x in actions)
    actions.clear()
    try:push_verified(ROOT,delay=lambda _:None,run=lambda root,*args,check=True: result(1,stderr='[rejected] (fetch first)') if args[0]=='push' else result(),tip=lambda _:'unchanged')
    except RuntimeError as exc:assert 'without remote advancement' in str(exc)
    else:raise AssertionError('unchanged remote must not retry')
    # Only verified races may be deferred by the optional profile publisher.
    tips=iter(['a','b','b','c'])
    try:
        push_verified(ROOT,attempts=2,delay=lambda _:None,
            run=lambda root,*args,check=True: result(1,stderr='[rejected] (fetch first)') if args[0]=='push' else result(),
            tip=lambda _:next(tips))
    except ConcurrentPushExhausted:pass
    else:raise AssertionError('concurrent exhaustion was not distinguished')
    print('PASS bounded main push retry, six consecutive races, conflict stop, auth stop, race exhaustion and fetch-only timeout retry')

if __name__=='__main__':
    if '--self-test' in sys.argv:self_test()
    else:
        try:push_verified()
        except ConcurrentPushExhausted as exc:
            print(str(exc),file=sys.stderr,flush=True)
            sys.exit(75)
