"""Plan a narrow current-day recovery bundle against committed HEAD.

This is a dry run only. It never activates a website or commits data.
Existing detail routes must already exist in HEAD; no detail archive is
replaced. The shared index is merged by sport and date, not overwritten.
"""
import argparse
import copy
import datetime as dt
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
SPORTS=('football','basketball','volleyball','badminton')
P=runpy.run_path(str(ROOT/'scripts/preflight-independent-sports.py'))

def decode(raw, compressed=False):
    return json.loads(gzip.decompress(raw) if compressed else raw)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

# Preserve every previously recorded non-empty field, including scores,
# rankings, prices and source evidence. Only observation timestamps may
# change without a matching committed detail value.
OBSERVATION_FIELDS={'observedAt','checkedAt','lastSeenAt'}
def loss_paths(old,new,prefix=''):
    if old is None or old=='' or old==[] or old=={}:
        return []
    if isinstance(old,dict):
        if not isinstance(new,dict):
            return [prefix]
        return [p for k,v in old.items() if k not in OBSERVATION_FIELDS
                for p in loss_paths(v,new.get(k),prefix+'.'+k)]
    if old!=new or type(old)!=type(new):
        return [prefix]
    return []

def activation_blockers(prior,doc,detail):
    old={r['id']:r for r in prior['matches']}
    new={r['id']:r for r in doc['matches']}
    targets={r['id']:r for r in detail['matches']}
    blockers=[]
    for mid,row in new.items():
        if mid not in old:
            blockers.append('new_fixture_requires_full_detail_build')
            break
        if loss_paths(old[mid],row):
            blockers.append('existing_fixture_field_changed_or_lost')
            break
        # No changed score, winner, odds or status can be published against
        # a stale detail record. Require an exact canonical ID for activation.
        target=detail['lookup'].get(mid)
        if target!=mid:
            blockers.append('alias_requires_full_detail_build')
            break
        if any(row.get(k)!=targets[target].get(k) for k in ('date','a','b','status','score','winner','prices')):
            blockers.append('daily_detail_core_mismatch')
            break
    return blockers

def plan(old_index, new_index, day, now, read_old, read_new, activation_only=False):
    merged=copy.deepcopy(old_index)
    reports=[]
    assets={}
    for sport in SPORTS:
        path=f'sports-daily/{sport}/{day}.json.gz'
        detail_path=f'sports-detail/{sport}/history.json.gz'
        try:
            old_raw=read_old(path)
            new_raw=read_new(path)
            prior=decode(old_raw,True)
            doc=decode(new_raw,True)
            # Deliberately use committed details, not unverified working files.
            detail=decode(read_old(detail_path),True)
            meta=new_index['sports'][sport]
            report=P['preflight'](sport,day,now,meta,doc,detail,prior)
            if report['state']=='candidate_checks_passed':
                report['activationBlockers']=activation_blockers(prior,doc,detail)
                if activation_only and report['activationBlockers']:
                    report['blockers'].extend(report['activationBlockers'])
                    report['state']='blocked'
                elif len(new_raw)>4*1024*1024:
                    report['blockers'].append('candidate_asset_too_large')
                    report['state']='blocked'
                else:
                    old_meta=copy.deepcopy(merged['sports'][sport])
                    old_meta['dates'][day]=copy.deepcopy(meta['dates'][day])
                    # Only replace evidence for the reviewed day.
                    old_meta['sources']=[s for s in old_meta.get('sources',[]) if s.get('date')!=day]+[copy.deepcopy(s) for s in meta.get('sources',[]) if s.get('date')==day]
                    merged['sports'][sport]=old_meta
                    if old_raw!=new_raw:
                        assets[path]=new_raw
                    report['state']='staged_dry_run'
        except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError,subprocess.CalledProcessError):
            report={'sport':sport,'state':'blocked','blockers':['missing_or_invalid_committed_assets'],'publicationAuthorized':False}
        reports.append(report)
    if merged!=old_index:
        assets['sports-daily/index.json']=json.dumps(merged,ensure_ascii=False,separators=(',',':')).encode()
    # Keep the original shared update timestamp and all other dates intact.
    return merged,assets,reports

def self_test():
    now=dt.datetime(2026,12,16,12,tzinfo=ZoneInfo('Asia/Bangkok'))
    day=now.date().isoformat();stamp=now.isoformat()
    old={'updatedAt':'retained','sports':{}};new=copy.deepcopy(old)
    old_assets={};new_assets={}
    for sport in SPORTS:
        row={'id':sport+'1','date':day,'a':'A','b':'B'}
        board={'sport':sport,'date':day,'matches':[row],'attemptedAt':stamp,'connectionStatus':'partial'}
        path=f'sports-daily/{sport}/{day}.json.gz'
        old_assets[path]=gzip.compress(json.dumps(dict(board,attemptedAt='old')).encode())
        new_assets[path]=gzip.compress(json.dumps(board).encode())
        old_assets[f'sports-detail/{sport}/history.json.gz']=gzip.compress(json.dumps({'sport':sport,'matches':[row],'lookup':{row['id']:row['id']}}).encode())
        old['sports'][sport]={'dates':{day:{'matches':1,'checkedAt':'old'},'2026-12-15':{'matches':7}},'sources':[{'date':'2026-12-15','status':'ok'}],'lastAttemptAt':'retained'}
        new['sports'][sport]={'dates':{day:{'matches':1,'checkedAt':stamp}},'sources':[{'date':day,'status':'ok','matches':1}]}
    # Basketball candidate has no positive receipt; it must remain unchanged.
    new['sports']['basketball']['sources']=[]
    merged,assets,reports=plan(old,new,day,now,old_assets.__getitem__,new_assets.__getitem__)
    assert [r['state'] for r in reports]==['staged_dry_run','blocked','staged_dry_run','staged_dry_run']
    assert merged['sports']['basketball']==old['sports']['basketball']
    assert merged['updatedAt']=='retained'
    assert merged['sports']['football']['lastAttemptAt']=='retained'
    assert merged['sports']['football']['dates']['2026-12-15']=={'matches':7}
    assert len(assets)==4 and 'sports-daily/index.json' in assets
    assert all(r['publicationAuthorized'] is False for r in reports)
    assert all('sports-detail/' not in p and 'daily/tennis' not in p for p in assets)
    assert old['sports']['football']['dates'][day]['checkedAt']=='old'
    _,strict_assets,strict_reports=plan(old,new,day,now,old_assets.__getitem__,new_assets.__getitem__,activation_only=True)
    assert strict_assets==assets and strict_reports[1]['state']=='blocked'
    # New fixture without a committed detail route cannot be staged.
    path=f'sports-daily/football/{day}.json.gz'
    board=decode(new_assets[path],True)
    board['matches'].append(dict(board['matches'][0],id='new'))
    new_assets[path]=gzip.compress(json.dumps(board).encode())
    new['sports']['football']['dates'][day]['matches']=2
    _,assets,reports=plan(old,new,day,now,old_assets.__getitem__,new_assets.__getitem__)
    assert reports[0]['state']=='blocked' and path not in assets
    row={'id':'x','date':day,'a':'A','b':'B','status':'completed','score':[2,0],'winner':1,'prices':[1.5,2.5]}
    prior={'matches':[row]};detail={'matches':[row],'lookup':{'x':'x'}}
    assert not activation_blockers(prior,prior,detail)
    assert 'existing_fixture_field_changed_or_lost' in activation_blockers(prior,{'matches':[dict(row,prices=[None,None])]},detail)
    assert 'existing_fixture_field_changed_or_lost' in activation_blockers(prior,{'matches':[dict(row,score=[0,2])]},detail)
    assert 'daily_detail_core_mismatch' in activation_blockers(prior,prior,{'matches':[dict(row,winner=2)],'lookup':{'x':'x'}})
    assert 'alias_requires_full_detail_build' in activation_blockers(prior,prior,{'matches':[row],'lookup':{'x':'alias'}})
    assert 'new_fixture_requires_full_detail_build' in activation_blockers(prior,{'matches':[dict(row,id='new')]},detail)
    assert loss_paths({'rank':0},{'rank':None})==['.rank']
    assert not loss_paths({'observedAt':'old','rank':None},{'observedAt':'new','rank':2})
    print('PASS: 19 recovery bundle isolation and activation assertions')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--self-test',action='store_true')
    if parser.parse_args().self_test:
        self_test()
        return
    now=dt.datetime.now(ZoneInfo('Asia/Bangkok'));day=now.date().isoformat()
    def old(p):return subprocess.check_output(['git','show','HEAD:dist/'+p],cwd=ROOT,stderr=subprocess.DEVNULL)
    def new(p):return (ROOT/'dist'/p).read_bytes()
    _,assets,reports=plan(decode(old('sports-daily/index.json')),decode(new('sports-daily/index.json')),day,now,old,new)
    result={'mode':'dry_run','baseline':'local_HEAD','day':day,'publicationAuthorized':False,
            'sports':reports,'candidateAssets':{p:{'sha256':digest(b),'bytes':len(b)} for p,b in assets.items()}}
    print(json.dumps(result,ensure_ascii=False))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f:
            f.write('\n## Narrow independent recovery bundle (dry run only)\n\n')
            for r in reports:
                f.write(f"- {r['sport']}: {r['state']} — {', '.join(r['blockers']) or 'candidate ready for further review'}\n")
            f.write(f"Candidate assets: {len(assets)}; uploaded: 0.\n")
if __name__=='__main__':main()
