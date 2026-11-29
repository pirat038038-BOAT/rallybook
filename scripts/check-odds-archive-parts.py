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
