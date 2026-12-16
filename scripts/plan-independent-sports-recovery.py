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

def basketball_alias_blocker(row,target,detail,form):
    """Use only the already committed alias and daily form identity proof."""
    mid=row['id']
    if not isinstance(target,dict) or not isinstance(target.get('aliasIds'),list) or mid not in target['aliasIds']:
        return 'alias_membership_unverified'
    if row.get('sourceConflicts') or target.get('sourceConflicts') or row.get('kickoffConfirmed') is False or target.get('kickoffConfirmed') is False:
        return 'alias_conflicting_evidence'
    reversed_ids=detail.get('reversedAliases',[])
    if not isinstance(reversed_ids,list) or detail['lookup'].get(target['id'])!=target['id']:
        return 'alias_membership_unverified'
    reverse=mid in reversed_ids
    def aligned(value):
        return value[::-1] if reverse and isinstance(value,list) and len(value)==2 else value
    keys=aligned([target.get('aKey'),target.get('bKey')])
    ids=[row.get('aId'),row.get('bId')]
    def known(v):
        return type(v) in (str,int) and str(v).strip().casefold() not in ('','0','-1','-2','none','null','unknown','undefined')
    binding=(form or {}).get('matches',{}).get(mid,{})
    if not all(known(v) for v in ids+keys) or str(ids[0])==str(ids[1]) or keys[0]==keys[1] or binding.get('ids')!=ids or binding.get('keys')!=keys or binding.get('start')!=row.get('start'):
        return 'alias_form_identity_unverified'
    if not row.get('start') or any(row.get(k)!=target.get(k) for k in ('date','start','status','gender','discipline','competition')):
        return 'alias_detail_context_mismatch'
    if [row.get('a'),row.get('b')]!=aligned([target.get('a'),target.get('b')]):
        return 'alias_participant_order_mismatch'
    winner=target.get('winner')
    if reverse and type(winner) is int and winner in (1,2):winner=3-winner
    if row.get('winner')!=winner or any(row.get(k)!=aligned(target.get(k)) for k in ('score','prices','periodScores')):
        return 'alias_result_or_price_mismatch'
    # Basketball halves are period-major pairs rather than side-major lists.
    halves=target.get('halfScores')
    if reverse and isinstance(halves,list):
        if not all(isinstance(p,list) and len(p)==2 for p in halves):return 'alias_result_or_price_mismatch'
        halves=[p[::-1] for p in halves]
    if row.get('halfScores')!=halves or row.get('halfScoreConflict') or target.get('halfScoreConflict') or row.get('periodScoreConflict') or target.get('periodScoreConflict'):
        return 'alias_result_or_price_mismatch'
    return None

def activation_review(prior,doc,detail,form=None):
    old={r['id']:r for r in prior['matches']}
    new={r['id']:r for r in doc['matches']}
    targets={r['id']:r for r in detail['matches']}
    counts={};samples={};verified_aliases=0
    def note(reason,mid):
        counts[reason]=counts.get(reason,0)+1
        if len(samples.setdefault(reason,[]))<10:samples[reason].append(mid)
    for mid,row in new.items():
        if mid not in old:
            note('new_fixture_requires_full_detail_build',mid)
            continue
        if loss_paths(old[mid],row):
            note('existing_fixture_field_changed_or_lost',mid)
            continue
        target=detail['lookup'].get(mid)
        if target!=mid:
            if detail.get('sport')!='basketball':
                note('alias_requires_full_detail_build',mid)
                continue
            reason=basketball_alias_blocker(row,targets.get(target),detail,form)
            if reason:note(reason,mid)
            else:verified_aliases+=1
            continue
        if target not in targets or any(row.get(k)!=targets[target].get(k) for k in ('date','a','b','status','score','winner','prices')):
            note('daily_detail_core_mismatch',mid)
    return {'blockers':list(counts),'counts':counts,'samples':samples,'verifiedBasketballAliases':verified_aliases}

def activation_blockers(prior,doc,detail,form=None):
    return activation_review(prior,doc,detail,form)['blockers']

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
                form=None
                if sport=='basketball':
                    try:form=decode(read_old(f'sports-detail/{sport}/form/{day}.json.gz'),True)
                    except (OSError,ValueError,TypeError,KeyError,EOFError,subprocess.CalledProcessError):pass
                review=activation_review(prior,doc,detail,form)
                report['activationBlockers']=review['blockers']
                report['activationReview']=review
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
    # Existing basketball alias may be used only with committed form identity.
    daily=dict(row,aId='a1',bId='b1',start=day+'T12:00:00+07:00',
               gender='men',discipline='teams',competition='League',periodScores=[[1,1],[0,0]],halfScores=[[1,0],[1,0]])
    canonical=dict(daily,id='canonical',aKey='keyA',bKey='keyB',aliasIds=['x','canonical'])
    history={'sport':'basketball','matches':[canonical],'lookup':{'x':'canonical','canonical':'canonical'},'reversedAliases':[]}
    form={'matches':{'x':{'ids':['a1','b1'],'keys':['keyA','keyB'],'start':daily['start']}}}
    board={'matches':[daily]}
    def check(h=history,f=form,d=board,p=board):
        return activation_review(p,d,h,f)
    assert check()['blockers']==[] and check()['verifiedBasketballAliases']==1
    assert check(f=None)['blockers']==['alias_form_identity_unverified']
    assert check(h=dict(history,lookup={'x':'canonical'}))['blockers']==['alias_membership_unverified']
    assert check(h=dict(history,matches=[dict(canonical,aliasIds=['canonical'])]))['blockers']==['alias_membership_unverified']
    assert check(h=dict(history,matches=[dict(canonical,sourceConflicts=True)]))['blockers']==['alias_conflicting_evidence']
    assert check(h=dict(history,matches=[dict(canonical,competition='Other')]))['blockers']==['alias_detail_context_mismatch']
    assert check(h=dict(history,matches=[dict(canonical,a='Other')]))['blockers']==['alias_participant_order_mismatch']
    assert check(h=dict(history,matches=[dict(canonical,prices=[1.6,2.5])]))['blockers']==['alias_result_or_price_mismatch']
    assert check(h=dict(history,matches=[dict(canonical,halfScores=[[0,1],[1,0]])]))['blockers']==['alias_result_or_price_mismatch']
    reverse=dict(canonical,a='B',b='A',aKey='keyB',bKey='keyA',score=[0,2],winner=2,prices=[2.5,1.5],periodScores=[[0,0],[1,1]],halfScores=[[0,1],[0,1]])
    assert check(h=dict(history,matches=[reverse],reversedAliases=['x']))['verifiedBasketballAliases']==1
    assert check(h=dict(history,matches=[reverse]))['blockers']==['alias_form_identity_unverified']
    assert check(d={'matches':[dict(daily,score=[0,2])]})['blockers']==['existing_fixture_field_changed_or_lost']
    assert check(d={'matches':[daily,dict(daily,id='new')]})['counts']=={'new_fixture_requires_full_detail_build':1}
    assert check(d={'matches':[dict(daily,score=[0,2]),dict(daily,id='new')]})['counts']=={'existing_fixture_field_changed_or_lost':1,'new_fixture_requires_full_detail_build':1}
    assert check(h=dict(history,sport='volleyball'))['blockers']==['alias_requires_full_detail_build']
    print('PASS: 34 recovery bundle isolation and activation assertions')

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
                if r.get('unresolvedDetailCount'):
                    f.write(f"  - Unresolved committed detail routes: {r['unresolvedDetailCount']}\n")
                if r.get('activationReview'):
                    review=r['activationReview']
                    f.write(f"  - Activation blockers: {review['counts']}; verified basketball aliases: {review['verifiedBasketballAliases']}\n")
            f.write(f"Candidate assets: {len(assets)}; uploaded: 0.\n")
if __name__=='__main__':main()
