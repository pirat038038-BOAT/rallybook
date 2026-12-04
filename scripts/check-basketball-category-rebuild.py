"""RC22: rebuild the actual basketball history twice in isolated output directories.
No network, no edits to source archives, no deployment, same deduplication in both runs.
"""
import collections
import gzip
import hashlib
import json
import pathlib
import runpy
import socket
import subprocess
import tempfile
import unittest.mock
ROOT=pathlib.Path(__file__).resolve().parents[1]
SOURCE=ROOT/'dist/sports-detail'
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def input_digest():
    paths=sorted((ROOT/'dist/sports-daily/basketball').glob('*.json.gz'))
    for name in ('sports-history.json.gz','sports-context.json.gz','previous-league-tables.json.gz'):
        p=ROOT/'data'/name
        if p.exists():paths.append(p)
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
def run(target,enabled):
    env=runpy.run_path(str(ROOT/'scripts/build-sports-details.py'))
    build=env['build'];g=build.__globals__
    write=g['save']
    outputs=set()
    def redirected(p,data):
        rel=pathlib.Path(p).relative_to(SOURCE)
        assert rel.parts[0]=='basketball',str(rel)
        assert rel not in outputs, str(rel)
        outputs.add(rel)
        write(target/rel,data)
    g['save']=redirected
    if not enabled:
        # Disable only RC21 recovery for the matched-input control. This also
        # disables recovery inside Scores24 normalize for standings history.
        f=lambda row:False
        g['S']['recover_basketball_category']=f
        g['S']['normalize'].__globals__['recover_basketball_category']=f
    with unittest.mock.patch.object(socket.socket,'connect',side_effect=AssertionError('Network prohibited')), unittest.mock.patch('socket.create_connection',side_effect=AssertionError('Network prohibited')):
        result=build(('basketball',))
    assert set(result)=={'basketball'}
    assert result['basketball']['missingDailyLinks']==0
    assert pathlib.Path('basketball/history.json.gz') in outputs
    assert pathlib.Path('basketball/tables.json.gz') in outputs
    return result['basketball'],read(target/'basketball/history.json.gz'),outputs
def index(doc):
    matches=doc['matches'];by={r['id']:r for r in matches}
    assert len(by)==len(matches)
    assert all(v in by for v in doc['lookup'].values())
    assert all(doc['lookup'].get(r['id'])==r['id'] for r in matches)
    assert all(a in doc['lookup'] for a in doc['reversedAliases'])
    return by
def final(doc,by,ident,reverse):
    r=by[doc['lookup'][ident]]
    if r['status']!='completed' or r.get('sourceConflicts') or r.get('winner') not in (1,2):return None
    if not isinstance(r.get('score'),list) or len(r['score'])!=2:return None
    try:a,b=map(int,r['score'])
    except (ValueError,TypeError):return None
    if a==b or r['winner']!=(1 if a>b else 2):return None
    return (b,a,3-r['winner']) if ident in reverse else (a,b,r['winner'])
def acceptance(path):
    # The production JavaScript research gate, not an approximate Python copy.
    code="""const fs=require('node:fs'),z=require('node:zlib'),P=require('./dist/sports-research-performance.js');
const doc=JSON.parse(z.gunzipSync(fs.readFileSync(process.argv[1]))),p=P.fromSports(doc,'basketball');
process.stdout.write(JSON.stringify({accepted:p.rows.length,excluded:p.excluded,duplicates:p.duplicates,acceptedByProvider:p.quality.map(v=>({provider:v.provider,accepted:v.accepted,scopeRejected:v.reasons.scope||0}))}));"""
    return json.loads(subprocess.check_output(['node','-e',code,str(path)],cwd=ROOT,text=True))
def main():
    hashes=input_digest()
    assert hashes,'No real source fixtures'
    with tempfile.TemporaryDirectory(prefix='rallybook-basketball-rebuild-') as tmp:
        root=pathlib.Path(tmp)
        b,old,old_outputs=run(root/'baseline',False)
        a,new,new_outputs=run(root/'recovery',True)
        old_by=index(old);new_by=index(new)
        daily_ids=set()
        daily_dates=set()
        for p in (ROOT/'dist/sports-daily/basketball').glob('*.json.gz'):
            doc=read(p)
            for r in doc['matches']:
                daily_ids.add(r['id']);daily_dates.add(r['date'])
        assert daily_ids and daily_ids<=old['lookup'].keys() and daily_ids<=new['lookup'].keys()
        old_rev=set(old['reversedAliases']);new_rev=set(new['reversedAliases'])
        compared=changed=became_unconfirmed=0
        for ident in sorted(daily_ids):
            f=final(old,old_by,ident,old_rev);g=final(new,new_by,ident,new_rev)
            if f is not None and g is not None:
                compared+=1;changed+=int(f!=g)
            elif f is not None and g is None:became_unconfirmed+=1
        assert compared>0
        assert changed==0, f'Confirmed daily results changed: {changed}'
        # New deduplication may quarantine conflicting reports; count, never
        # present these as automatically recovered valid matches.
        proofs=collections.Counter()
        for r in new['matches']:
            p=(r.get('fieldEvidence') or {}).get('gender')
            if not isinstance(p,dict) or p.get('basis')!='exact_scores24_basketball_category':continue
            assert r['provider']==p['provider']=='Scores24'
            assert r['id']==p['sourceMatchId'] and r['source']==p['source']
            assert r['gender']=={'nba':'men','wnba':'women'}[p['category'].strip().casefold()]
            proofs[r['gender']]+=1
        forms=0
        for date in sorted(daily_dates):
            rel=pathlib.Path('basketball/form')/(date+'.json.gz')
            assert rel in old_outputs and rel in new_outputs
            before=read(root/'baseline'/rel)['matches'];after=read(root/'recovery'/rel)['matches']
            for ident,v in after.items():
                assert ident in new['lookup']
                assert len(v['keys'])==2 and v['keys'][0]!=v['keys'][1]
                assert len(v['records'])==2 and all(len(n)==3 and all(type(x) is int and x>=0 for x in n) for n in v['records'])
            forms+=len(after)
        p=pathlib.Path('basketball/history.json.gz')
        x=acceptance(root/'baseline'/p);y=acceptance(root/'recovery'/p)
        assert x['accepted']+x['excluded']+x['duplicates']==len(old['matches'])
        assert y['accepted']+y['excluded']+y['duplicates']==len(new['matches'])
        assert input_digest()==hashes,'Raw input was modified'
        impact=json.loads(subprocess.check_output(['node','scripts/research-rebuild-impact.cjs',str(root/'baseline'/p),str(root/'recovery'/p),'2026-12-03'],cwd=ROOT,text=True))
        assert impact['accepted']=={'baseline':x['accepted'],'recovery':y['accepted'],'delta':y['accepted']-x['accepted']}
        print('RC23 rebuild impact',json.dumps(impact,ensure_ascii=False))
        print('RC22 isolated basketball rebuild',json.dumps({'baseline':b,'recovery':a,'baselineGate':x,'recoveryGate':y,'acceptedDelta':y['accepted']-x['accepted'],'confirmedDailyCompared':compared,'changedConfirmedDaily':changed,'becameUnconfirmed':became_unconfirmed,'dailyIds':len(daily_ids),'formRows':forms,'proofs':dict(proofs),'sourceFilesUnchanged':len(hashes)},ensure_ascii=False))
if __name__=='__main__':main()
