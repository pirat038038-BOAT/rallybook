"""Opt-in narrow recovery commit; never force-push or modify the worktree.

Only current-day assets accepted by the strict planner are eligible. A
separate Git index builds a child of HEAD, leaving failed refresh data and
quota state untouched. A concurrent main update rejects the push.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/plan-independent-sports-recovery.py'))

def git(root,*args,env=None,data=None):
    return subprocess.check_output(['git',*args],cwd=root,env=env,input=data,timeout=180)

def commit_bundle(root,base,day,assets):
    if not re.fullmatch(r'[0-9a-f]{40}',base):
        raise ValueError('Invalid baseline')
    allowed={'sports-daily/index.json'}|{f'sports-daily/{s}/{day}.json.gz' for s in P['SPORTS']}
    if not assets or not set(assets)<=allowed or 'sports-daily/index.json' not in assets or len(assets)<2:
        raise ValueError('No complete narrow recovery bundle')
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,GIT_INDEX_FILE=str(Path(tmp)/'index'))
        git(root,'read-tree',base,env=env)
        for path,raw in sorted(assets.items()):
            blob=git(root,'hash-object','-w','--stdin',data=raw).decode().strip()
            git(root,'update-index','--add','--cacheinfo','100644',blob,'dist/'+path,env=env)
        tree=git(root,'write-tree',env=env).decode().strip()
        changed=set(git(root,'diff-tree','--no-commit-id','--name-only','-r',base,tree).decode().splitlines())
        if changed!={'dist/'+p for p in assets}:
            raise ValueError('Unexpected recovery tree diff')
        commit=git(root,'commit-tree',tree,'-p',base,'-m','Recover strictly verified current-day sports fixtures').decode().strip()
        if git(root,'rev-parse','HEAD').decode().strip()!=base:
            raise RuntimeError('Local baseline moved; discard candidate')
        return commit

def self_test():
    day='2026-12-16'
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        git(root,'init','-q')
        git(root,'config','user.name','Test')
        git(root,'config','user.email','test@example.invalid')
        (root/'dist/sports-daily/football').mkdir(parents=True)
        (root/'dist/sports-daily/index.json').write_bytes(b'old')
        (root/f'dist/sports-daily/football/{day}.json.gz').write_bytes(b'old board')
        (root/'dist/tennis.json').write_bytes(b'tennis')
        git(root,'add','dist');git(root,'commit','-qm','baseline')
        base=git(root,'rev-parse','HEAD').decode().strip()
        (root/'dist/tennis.json').write_bytes(b'failed refresh')
        assets={'sports-daily/index.json':b'new','sports-daily/football/'+day+'.json.gz':b'new board'}
        commit=commit_bundle(root,base,day,assets)
        assert git(root,'rev-parse',commit+'^').decode().strip()==base
        assert git(root,'rev-parse','HEAD').decode().strip()==base
        assert git(root,'show',commit+':dist/tennis.json')==b'tennis'
        assert (root/'dist/tennis.json').read_bytes()==b'failed refresh'
        assert git(root,'show',commit+':dist/sports-daily/index.json')==b'new'
        assert not git(root,'diff','--cached','--name-only').strip()
        for bad in ({},dict(assets,**{'tennis.json':b'bad'}),{'sports-daily/index.json':b'new'}):
            try:commit_bundle(root,base,day,bad)
            except ValueError:pass
            else:raise AssertionError('Invalid scope accepted')
    print('PASS: 9 isolated recovery commit checks')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--self-test',action='store_true')
    if parser.parse_args().self_test:
        self_test();return
    if os.environ.get('RALLYBOOK_INDEPENDENT_RECOVERY_APPROVED')!='yes':
        print('Independent recovery activation disabled; no push');return
    if os.environ.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook' or os.environ.get('GITHUB_REF')!='refs/heads/main' or os.environ.get('GITHUB_ACTIONS')!='true':
        raise SystemExit('Authorized main workflow only')
    base=git(ROOT,'rev-parse','HEAD').decode().strip()
    now=dt.datetime.now(ZoneInfo('Asia/Bangkok'));day=now.date().isoformat()
    def old(p):return git(ROOT,'show',base+':dist/'+p)
    def new(p):return (ROOT/'dist'/p).read_bytes()
    _,assets,reports=P['plan'](P['decode'](old('sports-daily/index.json')),P['decode'](new('sports-daily/index.json')),day,now,old,new,activation_only=True)
    print(json.dumps({'mode':'strict_activation','sports':reports,'assets':list(assets)}))
    if not assets or len(assets)<2:
        print('No complete eligible bundle; retain main');return
    commit=commit_bundle(ROOT,base,day,assets)
    # Never rebase a candidate verified against a different baseline.
    remote=git(ROOT,'ls-remote','--exit-code','origin','refs/heads/main').decode().split()
    if remote!=[base,'refs/heads/main']:
        raise RuntimeError('Remote main moved; retain remote and retry next hour')
    git(ROOT,'push','origin',commit+':refs/heads/main')
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:
        f.write('commit='+commit+'\n')
    print('Narrow recovery commit pushed; deployment verification still required')

if __name__=='__main__':main()
