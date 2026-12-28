"""Budgeted, resumable updates for the reviewed no-key registry.

Default invocation only plans. Use --apply for a local update. No network
is used by planning, restoring a snapshot, validating it, or building the
19-sport coverage index.
"""
import argparse
import contextlib
import datetime as dt
import fcntl
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.parse import urlsplit

if __package__:
    from . import collector
else:
    import collector


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(collector.encode(value))
    tmp.replace(path)


def validated(folder):
    """Validate the entire baseline before spending requests or overwriting data."""
    doc = json.loads((folder/'sources.json').read_bytes())
    date = dt.date.fromisoformat(doc['date'])
    registry = {s['id']: s for s in collector.registry(date)}
    items = doc['sources']
    if (doc['schema'] != 1 or len(items) != len(registry)
            or {m['id'] for m in items} != set(registry)):
        raise ValueError('manifest does not cover its registry')
    old = {}
    for item in items:
        key = item['id']
        original = dt.date.fromisoformat(item.get('retainedFrom', doc['date']))
        if original > date:
            raise ValueError('invalid retained date')
        source = registry[key] if original == date else next(
            s for s in collector.registry(original) if s['id'] == key)
        blob = (folder/(key+'.json.gz')).read_bytes() if 'records' in source else None
        collector.verify(source, item, blob, original)
        old[key] = item, blob
    return doc['date'], old


def snapshot(folder, history, old):
    """A version id names the manifest. Each blob is digest-checked on restore."""
    manifest = folder/'sources.json'
    version = sha(manifest.read_bytes())[:24]
    path = history/version
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=history) as tmp:
            staging = Path(tmp)/'data'
            staging.mkdir()
            shutil.copyfile(manifest, staging/'sources.json')
            for key, (_, blob) in old.items():
                if blob:
                    (staging/(key+'.json.gz')).write_bytes(blob)
            staging.rename(path)
    if sha((path/'sources.json').read_bytes())[:24] != version:
        raise ValueError('invalid backup')
    validated(path)
    return version


def restore(folder, state, version):
    if not re.fullmatch(r'[0-9a-f]{24}', version):
        raise ValueError('invalid version')
    src = state/'versions'/version
    if sha((src/'sources.json').read_bytes())[:24] != version:
        raise ValueError('previous version does not match')
    date, sources = validated(src)
    _, old = validated(folder)
    if set(old) != set(sources):
        raise ValueError('cannot change registry membership on restore')
    previous = snapshot(folder, state/'versions', old)
    collector.publish(folder, dt.date.fromisoformat(date), list(sources.values()))
    return {'restored': version, 'previous': previous}


def identifiers(blob):
    if not blob:
        return set()
    data = json.loads(gzip.decompress(blob))
    i = data['columns'].index('id' if data['kind']=='scores' else 'qid')
    return {r[i] for r in data['rows']}


@contextlib.contextmanager
def exclusive(state):
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    (state/'versions').mkdir(exist_ok=True)
    with (state/'quota.lock').open('a') as fd:
        fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def update(folder, state, day, *, apply=False, only=(), sport='', limit=4,
           daily=24, per_host=8, fetch=collector.get, pause=time.sleep):
    """Caller holds an exclusive state lock. Charge each attempt before fetching."""
    if min(limit,daily,per_host) < 1 or limit > daily:
        raise ValueError('positive limits required, run limit cannot exceed daily budget')
    folder, state = Path(folder), Path(state)
    if state.resolve().is_relative_to(folder.resolve()):
        raise ValueError('state must be outside the public catalogue')
    start, old = validated(folder)
    if start > day.isoformat():
        raise ValueError('future baseline')
    current = {s['id']:s for s in collector.registry(day)}
    if set(only)-set(old) or sport and sport not in {s['sport'] for s in current.values()}:
        raise ValueError('unknown source or sport')
    quota = state/'quota.json'
    ledger = json.loads(quota.read_bytes()) if quota.exists() else {}
    today = day.isoformat()
    used = ledger.setdefault(today, {'hosts':{}, 'attempted':[]})
    hosts, attempted = used['hosts'], used['attempted']
    # A full pass prioritizes the current registry's rolling endpoints. Advance
    # the registry date only when each changed URL can be attempted together.
    # A source-specific run never issues requests to other hosts.
    rolling = {key for key in old if key in current and
               (current[key]['url'] != old[key][0]['source'] or
                any(current[key][f] != old[key][0][f] for f in ('name','link','unit','note')))}
    if any(current[key][f]!=old[key][0][f] for key in current.keys() & old.keys()
           for f in ('provider','sport','unit')):
        raise ValueError('source identity changed, regenerate the full catalogue')
    planned = hosts.copy()
    for key in rolling:
        name=urlsplit(current[key]['url']).netloc
        planned[name]=planned.get(name,0)+1
    advance = (not sport and not only and set(current)==set(old)
               and len(rolling)<=min(limit,daily-len(attempted))
               and not rolling.intersection(attempted)
               and all(n<=per_host for n in planned.values()))
    cutoff = day if advance else dt.date.fromisoformat(start)
    refreshed = dict(old)
    result = {'day':today, 'registryDate':start, 'plan':[], 'skipped':{}, 'accepted':{}, 'failed':{}}
    ordered = sorted(old,key=lambda k:(k not in rolling, old[k][0]['checked'], k))
    for key in ordered:
        if only and key not in only:
            continue
        prior, original = old[key]
        item = current.get(key)
        if not item or sport and item['sport'] != sport:
            continue
        if key in rolling and not advance:
            result['skipped'][key]='requires-full-registry-refresh'
            continue
        host = urlsplit(item['url']).netloc
        if key in attempted:
            result['skipped'][key]='already-attempted'
            continue
        if len(result['plan'])>=limit or len(attempted)>=daily or hosts.get(host,0)>=per_host:
            result['skipped'][key]='quota'
            continue
        result['plan'].append(key)
        attempted.append(key)
        hosts[host]=hosts.get(host,0)+1
        if not apply:
            continue
        save(quota,ledger)
        if hosts[host]>1:
            pause(.6)
        try:
            meta,blob=collector.pack(item,fetch(item['url']))
            collector.verify(item,meta,blob,cutoff)
            before,after=identifiers(original),identifiers(blob)
            if collector.regressed(meta,prior) or before-after:
                raise ValueError('review deletions in a full refresh')
        except Exception as err:
            result['failed'][key]=type(err).__name__
            reason='download' if isinstance(err,OSError) else 'invalid'
            refreshed[key]=dict(prior,retainedFrom=prior.get('retainedFrom',start),
                                refreshError=reason),original
            continue
        refreshed[key]=meta,blob
        result['accepted'][key]={'old':prior['count'],'new':meta['count'],'newIds':len(after-before)}
    result['remaining']=max(0,daily-len(attempted))
    result['byHost']=hosts
    if apply and result['accepted']:
        if advance and rolling-set(result['plan']):
            raise ValueError('cannot advance the registry date with partial rolling inputs')
        result['registryDate']=cutoff.isoformat()
        result['previous']=snapshot(folder,state/'versions',old)
        with tempfile.TemporaryDirectory(dir=state) as tmp:
            collector.publish(Path(tmp),cutoff,list(refreshed.values()))
            validated(Path(tmp))
        collector.publish(folder,cutoff,list(refreshed.values()))
        result['version']=sha((folder/'sources.json').read_bytes())[:24]
    if apply:
        with (state/'runs.jsonl').open('ab') as log:
            log.write(collector.encode(result)+b'\n')
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=collector.OUT)
    parser.add_argument('--state',type=Path,default=collector.ROOT.parent/'.rallybook-research-state')
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--source',action='append',default=[])
    parser.add_argument('--sport',default='')
    parser.add_argument('--rollback')
    parser.add_argument('--limit',type=int,default=4)
    parser.add_argument('--daily',type=int,default=24)
    parser.add_argument('--per-host',type=int,default=8)
    args=parser.parse_args()
    if args.state.resolve().is_relative_to((collector.ROOT/'dist').resolve()) or args.state.resolve().is_relative_to(args.output.resolve()):
        parser.error('keep state outside published assets')
    if args.rollback and not args.apply:
        parser.error('a local rollback requires --apply')
    with exclusive(args.state):
        if args.rollback:
            report=restore(args.output,args.state,args.rollback)
        else:
            report=update(args.output,args.state,dt.datetime.now(collector.TH).date(),
                          apply=args.apply,only=args.source,sport=args.sport,limit=args.limit,
                          daily=args.daily,per_host=args.per_host)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        if report.get('failed'):
            raise SystemExit(1)


if __name__=='__main__':
    main()
