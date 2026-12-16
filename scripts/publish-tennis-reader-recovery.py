"""Recover the tennis UI without refreshing or relabeling retained match data."""
import base64, gzip, hashlib, json, os, pathlib, re, runpy, subprocess, sys
P=runpy.run_path(str(pathlib.Path(__file__).with_name('publish-github-data.py')))
ROOT=P['ROOT']
READERS=('daily.js','career-high-resolver.js','profile.js','players-directory.js')
PROFILE='career-high.json.gz'
DAILY_PROFILE=P['PROFILE_DAILY']
DAILY_PROFILE_GZIP=P['PROFILE_DAILY_GZIP']
ALLOWED=set(READERS)|{PROFILE,DAILY_PROFILE,DAILY_PROFILE_GZIP}
LIMIT=4*1024*1024
def digest(raw):return hashlib.sha256(raw).hexdigest()
def payloads(read):
    out={path:read(path) for path in READERS}
    raw=read('career-high.json')
    data=json.loads(raw)
    if not isinstance(data,dict) or not any(isinstance(data.get(k),dict) and data[k] for k in ('players','atpPlayers','explorerPlayers','archiveBestPlayers')):
        raise RuntimeError('Invalid committed profile data')
    out[PROFILE]=gzip.compress(raw,compresslevel=9,mtime=0)
    out[DAILY_PROFILE]=P['daily_profile_bytes'](raw)
    out[DAILY_PROFILE_GZIP]=gzip.compress(out[DAILY_PROFILE],compresslevel=9,mtime=0)
    if any(not b or len(b)>LIMIT for b in out.values()):raise RuntimeError('Recovery asset exceeds safe size')
    return out
def plan(status,manifest,assets):
    rev=manifest.get('revision')
    proof=status.get('proof')
    if not rev or status.get('revision')!=rev or not isinstance(proof,dict) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(proof.get('verifiedThrough',''))) or not proof.get('sourceUpdatedAt'):
        raise RuntimeError('No consistent previously verified active snapshot')
    if set(assets)!=ALLOWED:raise RuntimeError('Recovery allowlist mismatch')
    old=manifest.get('files',{})
    if not isinstance(old,dict) or not old:raise RuntimeError('No previous manifest')
    return proof, {p:b for p,b in assets.items() if old.get(p,{}).get('sha256')!=digest(b)}
def recover(request,verify,read,commit):
    status=request('/api/updates/status')
    manifest=request('/api/updates/manifest')
    assets=payloads(read)
    proof,changed=plan(status,manifest,assets)
    old=manifest['files'];rev=manifest['revision']
    # Verify unchanged tennis fixture index before any activation.
    path='daily/index.json'
    expected=old.get(path,{}).get('sha256')
    if not re.fullmatch(r'[a-f0-9]{64}',str(expected)):raise RuntimeError('No verified fixture index to retain')
    verify(path,expected,rev)
    if changed:
        start=request('/api/updates/start',{'parent':rev,'commit':commit},True)
        new=start['revision']
        for i,(p,b) in enumerate(sorted(changed.items())):
            request('/api/updates/batch',{'revision':new,'index':i,'files':[{'path':p,'sha256':digest(b),'base64':base64.b64encode(b).decode()}]},True)
        active=request('/api/updates/activate',{'revision':new,'batches':len(changed),'fileCount':len(changed),'proof':proof},True)
        rev=active['revision']
    after=request('/api/updates/manifest');state=request('/api/updates/status')
    if after.get('revision')!=rev or state.get('revision')!=rev or state.get('proof')!=proof:raise RuntimeError('Recovery snapshot or prior provenance changed')
    expected_files={**old,**{p:{'sha256':digest(b),'size':len(b)} for p,b in changed.items()}}
    if after.get('files')!=expected_files:raise RuntimeError('Unexpected manifest change during reader recovery')
    for p,b in assets.items():verify(p,digest(b),rev)
    verify(path,expected,rev)
    return {'revision':rev,'commit':commit,'changedAssets':sorted(changed),'profileCompressedBytes':len(assets[PROFILE]),'profileCompressedSha256':digest(assets[PROFILE]),'retainedFixtureIndexSha256':expected,'retainedSourceProof':proof,'freshProviderData':False,'browserRenderingVerified':False}
def self_test():
    sample=json.dumps({'players':{'women:1':{'records':{'singles':{'rank':12}}}}}).encode()
    read=lambda p:sample if p=='career-high.json' else b'/* verified reader */'
    assets=payloads(read);assert gzip.decompress(assets[PROFILE])==sample
    assert gzip.decompress(assets[DAILY_PROFILE_GZIP])==assets[DAILY_PROFILE]
    assert json.loads(assets[DAILY_PROFILE])['players']['women:1']['records']['singles']['rank']==12
    old={'daily/index.json':{'sha256':'a'*64,'size':100},'daily/dates/2026-12-10.json.gz':{'sha256':'b'*64,'size':101}}
    proof={'verifiedThrough':'2026-12-10','sourceUpdatedAt':'2026-12-10T09:31:00Z','freshMatches':412}
    state={'revision':'old','proof':proof};manifest={'revision':'old','files':old.copy()}
    batches={};calls=[];checks=[]
    def req(path,body=None,auth=False):
        calls.append(path)
        if path=='/api/updates/status':return state
        if path=='/api/updates/manifest':return manifest
        assert auth
        if path.endswith('/start'):assert body['parent']=='old';return {'revision':'new'}
        if path.endswith('/batch'):
            for f in body['files']:
                b=base64.b64decode(f['base64']);assert digest(b)==f['sha256'];batches[f['path']]={'sha256':f['sha256'],'size':len(b)}
            return {}
        if path.endswith('/activate'):
            assert body['proof']==proof and set(batches)==ALLOWED and body['fileCount']==len(ALLOWED)
            state['revision']='new';manifest['revision']='new';manifest['files'].update(batches);return {'revision':'new'}
        raise AssertionError(path)
    result=recover(req,lambda *a:checks.append(a),read,'test')
    assert result['freshProviderData'] is False and result['retainedSourceProof']==proof
    assert manifest['files']['daily/dates/2026-12-10.json.gz']==old['daily/dates/2026-12-10.json.gz']
    assert checks[0]==('daily/index.json','a'*64,'old') and checks[-1]==('daily/index.json','a'*64,'new')
    calls.clear();result=recover(req,lambda *a:None,read,'test')
    assert not result['changedAssets'] and '/api/updates/start' not in calls
    for invalid in ({},dict(manifest,revision='wrong')):
        try:plan(state,invalid,assets)
        except RuntimeError:pass
        else:raise AssertionError('Missing/inconsistent prior snapshot accepted')
    try:plan(state,manifest,{**assets,'daily/index.json':b'bad'})
    except RuntimeError:pass
    else:raise AssertionError('Fixture replacement allowed')
    print('PASS retained-source recovery: narrow assets, exact old proof, no fixture changes, idempotency and strict verification')
def main():
    if os.environ.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook' or os.environ.get('GITHUB_REF')!='refs/heads/main':raise SystemExit('Authorized main runner only')
    # Read committed bytes, never partially changed provider-run worktree files.
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    read=lambda p:subprocess.check_output(['git','show',commit+':dist/'+p],cwd=ROOT)
    report=recover(P['request'],P['verify_asset'],read,commit)
    print(json.dumps(report,indent=2))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:f.write('### Tennis reader recovered with retained source proof (provider refresh failed)\n```json\n'+json.dumps(report,indent=2)+'\n```\n')
if __name__=='__main__':
    if '--self-test' in sys.argv:self_test()
    else:main()
