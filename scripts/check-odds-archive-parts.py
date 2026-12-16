"""Offline regression tests for lossless staging, no network or live writes."""
import base64
import gzip
import json
import pathlib
import random
import runpy
import tempfile

m = runpy.run_path('scripts/prepare-odds-archive-parts.py')
package, restore = m['package'], m['restore']
limit = m['ASSET_LIMIT']
def archive(records):
    return gzip.compress(json.dumps({'sport':'tennis','date':'2026-11-27','records':records}, ensure_ascii=False).encode(), mtime=0)
def reject(call):
    try:
        call()
    except (ValueError, OSError, KeyError, TypeError):
        return
    raise AssertionError('Invalid package accepted')

with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    raw = archive([{'a':'ไทย','price':1.82}, {'a':'A','price':2.01}])
    target = root/'small'
    info = package(raw, target, part_bytes=13)
    assert info['recordCount']==2 and len(info['parts'])>1
    assert restore(target)==raw
    reject(lambda: package(raw,target))
    reject(lambda: package(raw,root/'zero',0))
    reject(lambda: package(b'not gzip',root/'bad'))
    assert not (root/'bad').exists()
    manifest=target/'manifest.json'
    original=manifest.read_bytes()
    doc=json.loads(original)
    first=target/doc['parts'][0]['file']
    saved=first.read_bytes()
    first.write_bytes(saved+b'x')
    reject(lambda: restore(target))
    first.unlink()
    reject(lambda: restore(target))
    first.write_bytes(saved)
    swapped=json.loads(original);swapped['parts'].reverse()
    manifest.write_text(json.dumps(swapped))
    reject(lambda: restore(target))
    swapped=json.loads(original);swapped['parts'][0]['file']='../secret.json'
    manifest.write_text(json.dumps(swapped))
    reject(lambda: restore(target))
    swapped=json.loads(original);swapped['archiveSha256']='0'*64
    manifest.write_text(json.dumps(swapped))
    reject(lambda: restore(target))
    swapped=json.loads(original);swapped['recordCount']=999
    manifest.write_text(json.dumps(swapped))
    reject(lambda: restore(target))
    manifest.write_bytes(original)
    assert restore(target)==raw
    # Deterministic high-entropy fixture larger than the actual 6 MiB limit.
    large=archive([{'synthetic':base64.b64encode(random.Random(42).randbytes(7*1024*1024)).decode()}])
    assert len(large)>6*1024*1024
    source=root/'source.json.gz';source.write_bytes(large)
    large_target=root/'large'
    info=package(source.read_bytes(),large_target)
    assert len(info['parts'])>=3
    assert all(p.stat().st_size<=limit for p in large_target.iterdir())
    assert restore(large_target)==source.read_bytes()==large
print('PASS: byte-exact small/oversize archive, bounded assets, no overwrite, corrupt/missing/reordered/traversal parts, invalid checksum and metadata.')


# Staged publication inventory: content-addressed parts first, manifest last.
stage = m['stage_publication']
logical = 'odds-history/tennis/2026-11-27.json.gz'
with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    raw = archive([{'a':'ไทย','price':1.82}])
    first = stage(raw, logical, root/'first', {})
    assert first['recordCount'] == 1
    assert first['expected'] == first['changed']
    assert first['expected'][-1][0] == logical[:-8]+'.parts/manifest.json'
    assert restore(root/'first') == raw
    remote = {k:{'sha256':sha,'size':n} for k,sha,n,_ in first['expected']}
    second = stage(raw, logical, root/'second', remote)
    assert not second['changed'] and len(second['expected']) == len(first['expected'])
    # An unchanged manifest does not exempt a missing or mismatched part.
    part = first['expected'][0][0]
    del remote[part]
    third = stage(raw, logical, root/'third', remote)
    assert [item[0] for item in third['changed']] == [part]
    remote[part] = {'sha256':first['expected'][0][1],'size':True}
    fourth = stage(raw, logical, root/'fourth', remote)
    assert [item[0] for item in fourth['changed']] == [part]
    for i,bad in enumerate(['../secret.json.gz','odds-history/football/2026-11-27.json.gz','odds-history/tennis/2026-11-28.json.gz','odds-history/tennis/2026-11-99.json.gz']):
        target=root/('invalid-'+str(i))
        reject(lambda: stage(raw,bad,target,{}))
        assert not target.exists()
    assert restore(root/'first') == raw
print('PASS: staged publication paths, manifest last, remote reuse, mandatory full readback inventory, missing parts, invalid archive identity and no overwrite.')


# Exercise the actual publisher's offline multipart integration.
import hashlib
publisher = runpy.run_path('scripts/publish-github-data.py')
integrate = publisher['multipart_publication_plan']
def item(source, raw):
    source.write_bytes(raw)
    return (hashlib.sha256(raw).hexdigest(), len(raw), source)
with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    original = root/'archive.gz'
    logical = 'odds-history/tennis/2026-11-27.json.gz'
    original_item = item(original,large)
    base = {'index.html':{'sha256':'old'},logical:{'sha256':'old'}}
    inventory = {logical:original_item,'index.html':('new',100,None),'daily/index.json':('data',100,None)}
    result = integrate(base,{},inventory,root/'stage1',today='2026-11-29')
    assert not result['pendingHistoricalAssets']
    assert result['pendingNativeHtml'] == ['index.html']
    assert logical not in [x[0] for x in result['changed']]
    assert 'daily/index.json' in [x[0] for x in result['changed']]
    packed=result['multipartArchives'][logical]
    assert packed['archiveSha256'] == original_item[0]
    assert packed['archiveBytes'] == len(large)
    assert packed['recordCount'] == 1
    assert set(packed['readbackPaths']) == set(result['multipartReadback'])
    assert restore(root/'stage1'/'tennis'/'2026-11-27') == original.read_bytes() == large
    remote={k:{'sha256':sha,'size':n} for k,(sha,n,_) in result['multipartReadback'].items()}
    reused=integrate(base,remote,inventory,root/'stage2',today='2026-11-29')
    assert [x[0] for x in reused['changed']] == ['daily/index.json']
    assert set(reused['multipartReadback']) == set(remote)
    missing=next(k for k in remote if '/part-' in k)
    del remote[missing]
    retry=integrate(base,remote,inventory,root/'stage3',today='2026-11-29')
    assert {x[0] for x in retry['changed']} == {'daily/index.json',missing}
    # After rollout, a smaller archive must update the manifest, not silently
    # switch back to a legacy gzip hidden by the existing manifest.
    smaller=item(root/'small.gz',archive([{'a':'new'}]))
    shrunk=integrate(base,remote,{logical:smaller},root/'stage4',today='2026-11-29')
    assert logical in shrunk['multipartArchives']
    assert packed['manifestPath'] in [x[0] for x in shrunk['changed']]
    assert logical not in [x[0] for x in shrunk['changed']]
    assert restore(root/'stage4'/'tennis'/'2026-11-27') == (root/'small.gz').read_bytes()
    plain=integrate({}, {}, {logical:smaller}, root/'stage5',today='2026-11-29')
    assert not plain['multipartArchives'] and [x[0] for x in plain['changed']]==[logical]
    # Original tracked inventory cannot be silently replaced after hashing.
    reject(lambda: integrate(base,{}, {logical:('0'*64,len(large),original)},root/'bad',today='2026-11-29'))
    assert original.read_bytes()==large
    assert not (root/'bad').exists()
    try:
        integrate({}, {}, {'unrelated.json':original_item}, root/'unrelated',today='2026-11-29')
        raise AssertionError('Unrelated oversized file accepted')
    except RuntimeError as exc:
        assert 'safe batch size' in str(exc)
print('PASS: offline publisher multipart integration, full readback inventory, remote recovery, sticky manifest after shrink, unchanged original and existing guards.')


# Rollout gate and verification inventory, exercised without network.
select = publisher['select_publication_plan']
readback_hashes = publisher['publication_readback_hashes']
with tempfile.TemporaryDirectory() as tmp:
    root=pathlib.Path(tmp)
    logical='odds-history/tennis/2026-11-27.json.gz'
    reader=item(root/'reader.js',b'verified reader')
    source=item(root/'archive.gz',archive([{'a':'one'}]))
    inventory={logical:source,'hub-core.js':reader,'index.html':('new',100,None)}
    calls=[]
    def verify(path,sha,revision):
        calls.append((path,sha,revision))
    remote={'revision':'verified-revision','files':{}}
    legacy=select({},remote,inventory,root/'legacy',today='2026-11-29',approved=False,verify=verify)
    assert not calls and not legacy['multipartArchives']
    assert logical in readback_hashes(inventory,{logical},legacy)
    assert not (root/'legacy').exists()
    manifest=logical[:-8]+'.parts/manifest.json'
    remote['files'][manifest]={'sha256':'old','size':100}
    try:
        select({},remote,inventory,root/'unsafe',today='2026-11-29',approved=False,verify=verify)
        raise AssertionError('Silent legacy rollback allowed')
    except RuntimeError as exc:
        assert 'verified migration' in str(exc)
    assert not calls
    def unavailable(*args):
        raise RuntimeError('Public reader not ready')
    try:
        select({},remote,inventory,root/'blocked',today='2026-11-29',approved=True,verify=unavailable)
        raise AssertionError('Publication without public reader allowed')
    except RuntimeError as exc:
        assert 'Public reader not ready' in str(exc)
    assert not (root/'blocked').exists()
    plan=select({},remote,inventory,root/'approved',today='2026-11-29',approved=True,verify=verify)
    assert calls==[('hub-core.js',reader[0],'verified-revision')]
    hashes=readback_hashes(inventory,{logical,'hub-core.js','index.html'},plan)
    assert logical not in hashes and 'index.html' not in hashes
    assert hashes['hub-core.js']==reader[0]
    assert set(hashes)=={'hub-core.js'}|set(plan['multipartReadback'])
    remote['files'].update({k:{'sha256':sha,'size':n} for k,(sha,n,_) in plan['multipartReadback'].items()})
    calls.clear()
    reused=select({},remote,inventory,root/'reuse',today='2026-11-29',approved=True,verify=verify)
    assert not any('.parts/' in x[0] for x in reused['changed'])
    assert {x[0] for x in calls}=={'hub-core.js'}|set(plan['multipartReadback'])
    assert readback_hashes(inventory,{logical},reused)=={k:v[0] for k,v in plan['multipartReadback'].items()}
print('PASS: default legacy plan, explicit opt-in, public reader verification, reused-part readback, no silent rollback, multipart receipt hashes.')


# Full publisher transaction with an in-memory public Site, never real network/Git.
import datetime as dt
import os
import shutil
from zoneinfo import ZoneInfo
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import redirect_stdout
import io

def simulate_publication(mode):
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp)
        (root/'scripts').mkdir()
        shutil.copyfile('scripts/prepare-odds-archive-parts.py',root/'scripts/prepare-odds-archive-parts.py')
        (root/'data').mkdir()
        today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date().isoformat()
        now=today+'T00:00:00+07:00'
        logical='odds-history/tennis/2026-11-27.json.gz'
        local={}
        def asset(path,raw):
            source=root/'dist'/path
            source.parent.mkdir(parents=True,exist_ok=True)
            local[path]=item(source,raw)
        def document(path,obj):
            asset(path,json.dumps(obj).encode())
        document('daily/index.json',{'verifiedThrough':today,'lastSuccessAt':now})
        document('daily/reconciliation-report.json',{
            'startedAt':now, 'sourcePages':[{'sourceDate':today,'matches':1}],
            'freshMatches':1, 'sourceFailures':[],
        })
        document('daily/last-attempt.json',{
            'startedAt':now, 'finishedAt':now, 'status':'updated',
            'freshMatches':0 if mode=='unverified-source' else 1,
        })
        document('daily/update-health.json',{})
        document('sports-daily/index.json',{'updatedAt':now})
        asset('daily/dates/'+today+'.json.gz',gzip.compress(b'{}'))
        for sport in ('football','basketball','volleyball','badminton'):
            asset('sports-daily/'+sport+'/'+today+'.json.gz',gzip.compress(b'{"matches":[]}'))
        for path in ('odds-history/update-health.json','markets/index.json','odds-history/free-quota-plan.json'):
            document(path,{})
        asset('hub-core.js',b'verified reader')
        asset('sports-daily.js',b"shown.length?table(shown,sport):;u.searchParams.delete('view');async function start(){syncContinuousDailyShell(document);")
        asset('index.html',b'new HTML')
        asset(logical,large)
        old_bytes=archive([{'price':1.5}])
        public={logical:old_bytes,'hub-core.js':b'verified reader'}
        manifest_path=logical[:-8]+'.parts/manifest.json'
        if mode=='missing-source':
            public[manifest_path]=b'old manifest'
            del local[logical]
        remote={'revision':'old','files':{k:{'sha256':hashlib.sha256(v).hexdigest(),'size':len(v)} for k,v in public.items()}}
        calls=[]
        uploaded={}
        batches=[]
        git=[]
        active=False
        def request(path,data=None,auth=False):
            nonlocal active
            calls.append(path)
            if path=='/api/updates/manifest':
                return remote
            if path=='/api/updates/start':
                assert auth and data['parent']=='old' and not active
                return {'revision':'new'}
            if path=='/api/updates/batch':
                assert auth and data['revision']=='new' and data['index']==len(batches)
                if mode=='upload-failure':
                    raise RuntimeError('Simulated upload failure')
                for entry in data['files']:
                    raw=base64.b64decode(entry['base64'],validate=True)
                    assert hashlib.sha256(raw).hexdigest()==entry['sha256']
                    assert entry['path'] not in uploaded and entry['path']!=logical
                    assert not entry['path'].endswith('.html')
                    uploaded[entry['path']]=raw
                batches.append(data['index'])
                return {}
            if path=='/api/updates/activate':
                assert auth and data['batches']==len(batches) and data['fileCount']==len(uploaded)
                assert data['proof']['verifiedThrough']==today
                public.update(uploaded)
                active=True
                return {'revision':'new','activatedAt':now}
            if path=='/api/updates/status':
                return {'revision':'new' if active else 'old'}
            raise AssertionError('Unexpected request: '+path)
        verified=[]
        def verify(path,sha,revision):
            assert revision==('new' if active else 'old')
            if mode=='reader-failure' and not active and path=='hub-core.js':
                raise RuntimeError('Simulated reader failure')
            if mode=='readback-failure' and active and '/part-' in path:
                raise RuntimeError('Simulated readback failure')
            assert hashlib.sha256(public[path]).hexdigest()==sha
            verified.append((revision,path))
        def git_run(args,**kwargs):
            git.append(args)
        fake_git=SimpleNamespace(check_output=lambda *a,**k:'a'*40+'\n',run=git_run)
        publish=publisher['publish']
        overrides={'ROOT':root,'inventory':lambda:({},local),'request':request,'verify_asset':verify,'subprocess':fake_git}
        env={'GITHUB_REPOSITORY':'pirat038038-BOAT/rallybook','GITHUB_REF':'refs/heads/main','GITHUB_RUN_ID':'test','RALLYBOOK_MULTIPART_PUBLICATION_APPROVED':'true'}
        receipt=root/'data/github-readback.json'
        with patch.dict(publish.__globals__,overrides),patch.dict(os.environ,env,clear=True),redirect_stdout(io.StringIO()):
            if mode=='success':
                publish(root/'stage')
            else:
                try:
                    publish(root/'stage')
                    raise AssertionError('Expected publication failure: '+mode)
                except RuntimeError as exc:
                    assert any(reason in str(exc) for reason in ('Simulated', 'source missing', 'collection evidence mismatch'))
        if mode=='success':
            assert active and receipt.exists() and len(git)==3
            assert git==[['git','add','data/github-readback.json'],['git','commit','-m','Record verified Rallybook live data readback'],['python3','scripts/push-verified-main.py']]
            report=json.loads(receipt.read_text())
            assert report['dataPublicationVerified'] and report['currentDayPublicationVerified']
            assert report['pendingNativeHtml']==['index.html']
            layout=report['sportsDailyLayout']
            assert layout['assetReadbackVerified'] and layout['continuousTableCodePresent'] and layout['legacyShellAdapterPresent']
            assert not layout['nativeHtmlPending'] and not layout['browserRenderingVerified']
            assert ('new','sports-daily.js') in verified
            assert not report['pendingHistoricalAssets']
            packed=report['multipartArchives'][logical]
            assert packed['archiveSha256']==hashlib.sha256(large).hexdigest()
            manifest=json.loads(public[manifest_path])
            restored=b''.join(base64.b64decode(json.loads(public[logical[:-8]+'.parts/'+p['file']])['base64']) for p in manifest['parts'])
            assert restored==large and public[logical]==old_bytes
            assert all(('new',path) in verified for path in packed['readbackPaths'])
            assert report['readbackFiles']==len({path for rev,path in verified if rev=='new'})
        else:
            assert not receipt.exists() and not git
            if mode in ('reader-failure','missing-source','unverified-source'):
                assert '/api/updates/start' not in calls and not active
            if mode=='unverified-source':
                assert not calls
            if mode=='upload-failure':
                assert not active and '/api/updates/activate' not in calls
            if mode=='readback-failure':
                assert active and '/api/updates/status' not in calls
        assert (root/'dist'/logical).read_bytes()==large

for mode in ('success','reader-failure','missing-source','unverified-source','upload-failure','readback-failure'):
    simulate_publication(mode)
print('PASS: full simulated publisher transaction and receipt; failed reader, missing source, failed upload, failed readback never report success.')


# Automatic rollout needs the exact live reader, native bridge and both consumer routes.
resolve=publisher['resolve_multipart_approval']
verify_routes=publisher['verify_native_reader_routes']
bridge=b'actual bridge'
local={'hub-core.js':('reader-sha',100,None),'runtime-data.js':(hashlib.sha256(bridge).hexdigest(),len(bridge),None),'odds-history/tennis/2026-11-27.json.gz':('archive',7*1024*1024,None)}
remote={'revision':'current','files':{}}
def html(consumer):
    return ('<script src="/runtime-data.js?v=old"></script><script src="/api/data/hub-core.js"></script><script src="/api/data/'+consumer+'"></script>').encode()
pages={'runtime-data.js':bridge,'odds-history.html':html('odds-history.js'),'sports-match.html':html('sports-match.js')}
events=[]
def fetch(path,revision):
    assert revision=='current'
    events.append(path)
    return pages[path]
def readcheck(path,sha,revision):
    assert (path,sha,revision)==('hub-core.js','reader-sha','current')
    events.append(path)
def routes(files,revision):
    verify_routes(files,revision,fetch=fetch)
assert resolve('auto',{},remote,local,verify=readcheck,verify_routes=routes)==(True,'verified_auto')
assert events==['hub-core.js','runtime-data.js','odds-history.html','sports-match.html']
events.clear()
assert resolve('false',{},remote,local,verify=readcheck,verify_routes=routes)==(False,'disabled')
assert not events
assert resolve('auto',{},remote,{},verify=readcheck,verify_routes=routes)==(False,'not_needed')
assert not events
assert resolve('true',{},remote,local,verify=readcheck,verify_routes=routes)==(True,'explicit_approval')
assert not events
for path,broken in [('runtime-data.js',b'wrong bridge'),('odds-history.html',b'<script src="/api/data/odds-history.js"></script>'),('sports-match.html',b'<script src="/api/data/sports-match.js"></script><script src="/runtime-data.js"></script><script src="/api/data/hub-core.js"></script>'),('sports-match.html',b'<script async src="/runtime-data.js"></script><script src="/api/data/hub-core.js"></script><script src="/api/data/sports-match.js"></script>')]:
    old=pages[path];pages[path]=broken
    assert resolve('auto',{},remote,local,verify=readcheck,verify_routes=routes)==(False,'reader_not_ready')
    pages[path]=old
def bad_reader(*args):raise RuntimeError('reader hash mismatch')
assert resolve('auto',{},remote,local,verify=bad_reader,verify_routes=routes)==(False,'reader_not_ready')
assert resolve('auto',{}, {'revision':None,'files':{}},local,verify=readcheck,verify_routes=routes)==(False,'reader_not_ready')
# Failed auto readiness after activation must not silently downgrade.
remote['files']['odds-history/tennis/2026-11-27.parts/manifest.json']={'sha256':'old','size':1}
approved,status=resolve('auto',{},remote,local,verify=bad_reader,verify_routes=routes)
try:
    select({},remote,local,pathlib.Path('/tmp/unused'),today='2026-11-30',approved=approved,verify=readcheck)
    raise AssertionError('Silent downgrade permitted')
except RuntimeError as exc:
    assert 'verified migration' in str(exc)
print('PASS: guarded automatic rollout, native route and bridge verification, operator override, no silent downgrade.')
