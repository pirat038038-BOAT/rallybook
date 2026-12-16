"""Decide whether a committed independent-site release needs deployment.

No provider requests. Only reads the public release identity. A failed
readback cannot be treated as proof that the current commit is deployed.
"""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import urllib.error
import urllib.request

ROOT=Path(__file__).resolve().parents[1]

def decision(commit,origin,status):
    if not re.fullmatch(r'[0-9a-f]{40}',commit):
        raise ValueError('Invalid local commit')
    if (isinstance(status,dict) and status.get('commit')==commit
            and status.get('site')==origin and status.get('engine')=='github-actions'
            and status.get('status')=='served' and status.get('workRequired') is False):
        return False,'same_verified_release_identity'
    return True,'release_missing_different_or_unverified'

def self_test():
    origin='https://rallybook-sports.example.workers.dev'
    commit='a'*40
    status={'commit':commit,'site':origin,'engine':'github-actions','status':'served','workRequired':False}
    assert decision(commit,origin,status)==(False,'same_verified_release_identity')
    for change in ({'commit':'b'*40},{'site':'https://other.example'},{'engine':'other'},
                   {'status':'invalid-release-metadata'},{'workRequired':True},{'workRequired':None}):
        assert decision(commit,origin,dict(status,**change))[0]
    for missing in (None,{},[]):
        assert decision(commit,origin,missing)[0]
    try:decision('invalid',origin,status)
    except ValueError:pass
    else:raise AssertionError('Invalid commit accepted')
    print('PASS: 11 independent deployment decision cases')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--self-test',action='store_true')
    if parser.parse_args().self_test:
        self_test()
        return
    origin=runpy.run_path(str(ROOT/'scripts/prepare-independent.py'))['site_url'](os.environ.get('RALLYBOOK_SITE_URL',''))
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    status=None
    try:
        req=urllib.request.Request(origin+'/api/updates/status?commit='+commit,headers={'Cache-Control':'no-cache','User-Agent':'Rallybook-Independent-Deploy/1'})
        with urllib.request.urlopen(req,timeout=20) as response:
            if response.url.startswith(origin+'/api/updates/status?'):
                status=json.load(response)
    except (OSError,ValueError,urllib.error.URLError):
        pass
    needed,reason=decision(commit,origin,status)
    print(json.dumps({'deploy':needed,'reason':reason,'commit':commit,'providerRequests':0}))
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as f:
        f.write('needed='+str(needed).lower()+'\n')
if __name__=='__main__':main()
