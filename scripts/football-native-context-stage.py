"""Offline native context recovery from retained football observations into a separate archive."""
import collections
import copy
import gzip
import hashlib
import json
import pathlib
import runpy
import tempfile
import argparse

ROOT=pathlib.Path(__file__).resolve().parents[1]
N=runpy.run_path(str(ROOT/'scripts/football-native-context.py'))

def recover(archive,raw):
    if archive.get('sport')!='football' or not isinstance(archive.get('matches'),list):raise ValueError('Invalid archive')
    rows=archive['matches']
    counts=collections.Counter(r.get('id') for r in rows if isinstance(r,dict))
    by_id=collections.defaultdict(list)
    for origin,r in raw:
        if isinstance(r,dict) and isinstance(r.get('id'),str) and r.get('provider')=='ESPN':by_id[r['id']].append((origin,r))
    result=copy.deepcopy(archive)
    report=dict(totalRows=len(rows),missingNativeContext=0,matchedRaw=0,recovered=0,conflicting=0,unavailable=0,networkRequests=0,canonicalWrites=0,evidence=[])
    for row in result['matches']:
        if not isinstance(row,dict) or not N['identity'](row) or not N['completed_score'](row) or row.get('sourceContexts') or counts[row['id']]!=1:continue
        report['missingNativeContext']+=1
        observed=by_id.get(row['id'],[])
        if observed:report['matchedRaw']+=1
        verified=[]
        disputed=False
        for origin,r in observed:
            if N['identity'](r)!=N['identity'](row) or (r.get('status')=='completed' and N['completed_score'](r)!=N['completed_score'](row)):
                disputed=True;continue
            if r.get('status')!='completed' or not r.get('sourceContexts'):continue
            cs=N['native_contexts'](r)
            if not cs:
                # An explicitly disputed or ambiguous native context is not ignored.
                if any(isinstance(c,dict) and c.get('provider')=='ESPN' for c in r['sourceContexts']):disputed=True
                continue
            verified.append((origin,r,cs[0]))
        sig={(c['tableKey'],c['leagueName'].strip().casefold()) for _,_,c in verified}
        if disputed or len(sig)>1:
            report['conflicting']+=1;continue
        if not verified:
            report['unavailable']+=1;continue
        origin,source,context=verified[0]
        if not N['project'](row,source):
            report['conflicting']+=1;continue
        report['recovered']+=1
        report['evidence'].append(dict(matchId=row['id'],sourceFile=origin,tableKey=context['tableKey'],source=context['source'],sourceCheckedAt=source.get('checkedAt')))
    if len(result['matches'])!=len(rows):raise ValueError('Row count changed')
    for before,after in zip(rows,result['matches']):
        if not isinstance(before,dict):continue
        if {k:v for k,v in before.items() if k not in ('sourceContexts','tableKeys')}!={k:v for k,v in after.items() if k not in ('sourceContexts','tableKeys')}:raise ValueError('Unexpected row mutation')
    return result,report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',action='store_true');args=p.parse_args()
    archive_path=ROOT/'dist/sports-detail/football/history.json.gz'
    inputs={}
    def read(path):
        b=path.read_bytes();inputs[path]=hashlib.sha256(b).hexdigest()
        return json.loads(gzip.decompress(b))
    archive=read(archive_path);raw=[]
    extra=ROOT/'data/sports-history.json.gz'
    if extra.exists():
        x=read(extra)
        raw.extend((str(extra.relative_to(ROOT)),r) for r in x.get('matches',{}).get('football',{}).values())
    for path in sorted((ROOT/'dist/sports-daily/football').glob('*.json.gz')):
        b=read(path);date=path.name.removesuffix('.json.gz')
        if b.get('sport')=='football' and b.get('date')==date:
            raw.extend((str(path.relative_to(ROOT)),r) for r in b.get('matches',[]) if isinstance(r,dict) and r.get('date')==date)
    result,report=recover(archive,raw)
    for path,sha in inputs.items():
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:raise ValueError('Input changed: '+path.name)
    report['inputFilesVerified']=len(inputs);report['rawObservations']=len(raw)
    if args.stage:
        out=pathlib.Path(tempfile.mkdtemp(prefix='rallybook-football-native-'))/'history.json.gz'
        tmp=out.with_suffix('.tmp');tmp.write_bytes(gzip.compress(json.dumps(result,ensure_ascii=False,separators=(',',':')).encode(),mtime=0));tmp.replace(out)
        report['stagedFile']=str(out)
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
