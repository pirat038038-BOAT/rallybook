"""Confirm historical review candidates against a newer explicit current-fixture observation."""
import argparse
import collections
import copy
import datetime as dt
import hashlib
import json
import os
import pathlib
import runpy
import tempfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
N=runpy.run_path(str(ROOT/'scripts/badminton-category-side-evidence.py'))
BKK=N['BKK']
CATS=N['CATS']
NATIVE={'explicit_native_match_category','explicit_native_stage_category','explicit_native_match_or_stage_fields'}

def digest(board):
    return hashlib.sha256(json.dumps(board,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def private_path(value):
    p=pathlib.Path(value).expanduser().resolve()
    if p==ROOT or ROOT in p.parents:raise ValueError('private_path_required')
    return p

def load_private(path):
    with private_path(path).open('rb') as f:raw=f.read(32_000_001)
    if len(raw)>32_000_000:raise ValueError('input_limit')
    return json.loads(raw)

def preview(board,observed,queue,day,now=None):
    now=now or dt.datetime.now(BKK)
    original=N['I']['audit'](board,day,now)
    N['I']['audit'](observed,day,now)
    if queue.get('profile')!='badminton-category-side-review-v1' or queue.get('date')!=day.isoformat() or queue.get('boardSha256')!=digest(board) or queue.get('approved') is not False:
        raise ValueError('queue_scope_or_digest_mismatch')
    def index(doc):
        result={}
        for row in doc['matches']:
            if row['id'] in result:raise ValueError('duplicate_fixture')
            result[row['id']]=row
        return result
    a,b=index(board),index(observed)
    candidates=queue['candidates']
    if not isinstance(candidates,list) or len(candidates)>original['fixtureCategories']['unknown']:raise ValueError('invalid_candidate_count')
    clone=copy.deepcopy(board)
    c=index(clone)
    seen=set();outcomes=collections.Counter();categories=collections.Counter()
    fields=('provider','competition','source','aId','bId','a','b','start')
    for candidate in candidates:
        mid=candidate['fixtureId'];cat=candidate['proposedCategory']
        if mid in seen or mid not in a or cat not in CATS or candidate.get('approved') is not False or candidate.get('requiresCurrentFixtureEvidence') is not True:raise ValueError('invalid_candidate')
        seen.add(mid);old=a[mid];new=b.get(mid)
        if N['Q']['Q']['game_category'](old)!='unknown' or any(candidate.get(k)!=old.get(k) for k in fields+('checkedAt',)):raise ValueError('candidate_binding_mismatch')
        ob=N['identity'](old,day,now)
        nb=N['identity'](new,day,now) if new is not None else None
        if not ob:reason='baseline_binding_unusable'
        elif new is None:reason='current_fixture_not_observed'
        elif not nb or any(old.get(k)!=new.get(k) for k in fields):reason='current_binding_changed_or_unusable'
        elif nb[2]<=ob[2]:reason='newer_observation_required'
        elif new.get('categoryBasis') not in NATIVE:reason='explicit_current_category_required'
        elif N['Q']['Q']['game_category'](new)!=cat:reason='current_category_disagrees'
        else:
            g,d=CATS[cat]
            missing=(None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
            if any(N['label'](old.get(k)) not in missing+(v,) or (old.get(k) is not None and not isinstance(old[k],str)) for k,v in (('gender',g),('discipline',d))):reason='baseline_category_conflict'
            else:
                reason='confirmed_by_newer_native_observation'
                # Produce a private preview only. Do not replace unrelated values,
                # advance the source row timestamp, or claim a refreshed board.
                c[mid]['gender']=g
                c[mid]['discipline']=d
                c[mid]['categoryBasis']='private_current_native_category_preview'
                c[mid]['categoryConfirmationPreview']=dict(source=new['source'],checkedAt=new['checkedAt'],nativeBasis=new['categoryBasis'])
                categories[cat]+=1
        outcomes[reason]+=1
    after=N['I']['audit'](clone,day,now)
    recovered=original['fixtureCategories']['unknown']-after['fixtureCategories']['unknown']
    if recovered!=outcomes['confirmed_by_newer_native_observation']:raise ValueError('coverage_mismatch')
    return dict(status='private_category_confirmation_preview',date=day.isoformat(),fixtureRows=len(a),
        candidateRows=len(candidates),outcomes=dict(outcomes),confirmedCategories=dict(categories),
        hypotheticalRecoveredCategories=recovered,hypotheticalKnownCategoryRows=len(a)-after['fixtureCategories']['unknown'],
        hypotheticalKnownCategoryPct=round(100*(len(a)-after['fixtureCategories']['unknown'])/len(a),2) if a else None,
        productionWrites=0,requestsAttempted=0,publicationEnabled=False),clone

def write_private(path,doc):
    path=private_path(path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(doc,f,sort_keys=True,ensure_ascii=False)
    except BaseException:
        path.unlink(missing_ok=True);raise

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,13,tzinfo=BKK)
    row=dict(id='one',date=day.isoformat(),provider='Scores24',competition='Synthetic Open',source='https://example.invalid/match',
        aId='a',bId='b',a='Test Alpha',b='Test Beta',start='2026-12-10T20:00:00+07:00',
        checkedAt='2026-12-10T12:00:00+07:00',gender=None,discipline='singles',priceA=1.5)
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    candidate=dict(row,fixtureId='one',proposedCategory='WS',approved=False,requiresCurrentFixtureEvidence=True)
    queue=dict(profile='badminton-category-side-review-v1',date=day.isoformat(),boardSha256=digest(board),approved=False,candidates=[candidate])
    newer=dict(row,gender='women',categoryBasis='explicit_native_match_category',checkedAt=now.isoformat(),priceA=1.7)
    observed=dict(board,matches=[newer])
    report,clone=preview(board,observed,queue,day,now)
    assert report['hypotheticalRecoveredCategories']==1 and report['productionWrites']==0
    assert clone['matches'][0]['priceA']==1.5 and clone['matches'][0]['checkedAt']==row['checkedAt'] and row['gender'] is None
    assert 'Test Alpha' not in json.dumps(report)
    def outcome(**changes):
        return preview(board,dict(observed,matches=[dict(newer,**changes)]),queue,day,now)[0]['outcomes']
    assert outcome(checkedAt=row['checkedAt'])=={'newer_observation_required':1}
    assert outcome(categoryBasis='inferred')=={'explicit_current_category_required':1}
    assert outcome(gender='men')=={'current_category_disagrees':1}
    assert outcome(aId='changed')=={'current_binding_changed_or_unusable':1}
    assert preview(board,dict(observed,matches=[]),queue,day,now)[0]['outcomes']=={'current_fixture_not_observed':1}
    try:preview(board,observed,dict(queue,boardSha256='wrong'),day,now)
    except ValueError:pass
    else:raise AssertionError('wrong board digest accepted')
    with tempfile.TemporaryDirectory() as td:
        path=pathlib.Path(td)/'preview.json'
        write_private(path,clone)
        try:write_private(path,clone)
        except FileExistsError:pass
        else:raise AssertionError('preview overwritten')
    print('PASS: newer native observation, exact binding, original digest, private preview and no production writes')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    for name in ('board','observed-board','queue'):p.add_argument('--'+name,required=True)
    p.add_argument('--output-preview')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        report,clone=preview(load_private(a.board),load_private(a.observed_board),load_private(a.queue),a.date)
        if a.output_preview:write_private(a.output_preview,clone);report['privatePreviewWritten']=True
        print(json.dumps(report,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        print('Private category confirmation preview unavailable or invalid')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
