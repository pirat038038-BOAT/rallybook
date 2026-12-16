"""Volleyball daily detail recovery preview against committed history.

No network, no file writes, no automatic identity merges. A missing lookup
can be proposed only for a pre-existing exact native history record with
matching result and committed form binding.
"""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import gzip
import json
import os
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')

def known(v):
    return type(v) in (str,int) and str(v).strip().casefold() not in ('','0','-1','-2','none','null','unknown','undefined','tbd','-')

def aware(v):
    try:return dt.datetime.fromisoformat(v).utcoffset() is not None
    except (TypeError,ValueError,OverflowError):return False

def exact(row,record,form):
    if row.get('sourceConflicts') or record.get('sourceConflicts') or row.get('kickoffConfirmed') is False or record.get('kickoffConfirmed') is False:
        return False
    required=('id','date','provider','aId','bId','a','b','competition','start')
    if not all(known(row.get(k)) for k in required) or not aware(row.get('start')):
        return False
    if str(row['aId'])==str(row['bId']) or row.get('status') not in ('scheduled','live','completed','cancelled','postponed'):return False
    if dt.datetime.fromisoformat(row['start']).astimezone(TZ).date().isoformat()!=row['date']:return False
    fields=required+('gender','discipline','status','score','winner','prices','periodScores')
    if any(row.get(k)!=record.get(k) or type(row.get(k))!=type(record.get(k)) for k in fields):return False
    if row.get('status')=='completed':
        score=row.get('score')
        if not isinstance(score,list) or len(score)!=2 or not all(type(v) is int and 0<=v<=3 for v in score):return False
        w=row.get('winner')
        if type(w) is not int or w not in (1,2) or score[w-1]!=3 or score[2-w]>=3:return False
    keys=[record.get('aKey'),record.get('bKey')]
    return (all(known(k) for k in keys) and keys[0]!=keys[1] and isinstance(form,dict)
            and form.get('ids')==[row['aId'],row['bId']] and form.get('keys')==keys and form.get('start')==row['start'])

def review(board,history,form,meta,day):
    if board.get('sport')!='volleyball' or board.get('date')!=day or history.get('sport')!='volleyball':
        raise ValueError('Invalid volleyball assets')
    rows=board['matches'];records=history['matches'];lookup=history['lookup']
    if not isinstance(rows,list) or not isinstance(records,list) or not isinstance(lookup,dict):raise ValueError('Invalid asset shape')
    by_id={};alias_owners=defaultdict(set)
    for r in records:
        mid=r['id']
        if not isinstance(mid,str) or not mid or mid in by_id:raise ValueError('Duplicate or invalid history ID')
        by_id[mid]=r
        aliases=r.get('aliasIds',[])
        if not isinstance(aliases,list) or any(not isinstance(a,str) or not a for a in aliases):raise ValueError('Invalid alias IDs')
        for a in aliases:alias_owners[a].add(mid)
    bindings=form.get('matches',{})
    if not isinstance(bindings,dict):raise ValueError('Invalid form bindings')
    counts=Counter();samples=defaultdict(list);proposed={};seen=set()
    for row in rows:
        mid=row['id']
        if not isinstance(mid,str) or not mid or mid in seen or row.get('date')!=day:raise ValueError('Invalid daily ID')
        seen.add(mid)
        target=lookup.get(mid)
        record=by_id.get(target) if isinstance(target,str) else None
        if record and record.get('date')==day and (target==mid or mid in record.get('aliasIds',[])) and alias_owners[mid]<={target}:
            reason='existing_route'
        elif mid in lookup:
            reason='existing_lookup_conflict'
        elif mid in by_id:
            if alias_owners[mid]-{mid} or mid in history.get('reversedAliases',[]):
                reason='ambiguous_or_reversed_identity'
            elif exact(row,by_id[mid],bindings.get(mid)):
                reason='exact_self_route_recovery_candidate'
                proposed[mid]=mid
            else:reason='native_record_identity_or_form_mismatch'
        elif alias_owners[mid]:
            reason='alias_requires_full_detail_build'
        else:reason='new_fixture_requires_full_detail_build'
        counts[reason]+=1
        if len(samples[reason])<20:samples[reason].append(mid)
    receipts=Counter()
    for s in meta.get('sources',[]):
        if not isinstance(s,dict) or s.get('date')!=day:continue
        status=s.get('status')
        positive=any(type(s.get(k)) is int and s[k]>0 for k in ('matches','accepted'))
        category='positive_ok' if status=='ok' and positive else 'ok_no_positive_count' if status=='ok' else status if status in ('partial','failed','deferred') else 'other'
        receipts[category]+=1
    total=len(rows);linked=counts['existing_route'];recoverable=len(proposed)
    return {'day':day,'matches':total,'existingRoutes':linked,'missingOrInvalidRoutes':total-linked,
            'routeCoveragePct':round(100*linked/total,2) if total else None,
            'additionalRoutesTo90':max(0,(9*total+9)//10-linked) if total else None,
            'candidateSelfRoutes':recoverable,'previewRouteCoveragePct':round(100*(linked+recoverable)/total,2) if total else None,
            'reasonCounts':dict(counts),'samples':dict(samples),'proposedLookupAdditions':proposed,
            'datedSourceReceipts':dict(receipts),'positiveSourceEvidence':receipts['positive_ok']>0,
            'publicationAuthorized':False,'providerRequests':0,'archiveWrites':0}

def self_test():
    day='2026-12-16'
    row={'id':'m','date':day,'provider':'ESPN','aId':'1','bId':'2','a':'A','b':'B','competition':'League','start':day+'T10:00:00+07:00','gender':'men','discipline':'teams','status':'completed','score':[3,1],'winner':1,'prices':[1.5,2.5],'periodScores':[[25,25,23,25],[20,22,25,21]]}
    record=dict(row,aKey='keyA',bKey='keyB',aliasIds=['m'])
    binding={'ids':['1','2'],'keys':['keyA','keyB'],'start':row['start']}
    board={'sport':'volleyball','date':day,'matches':[row]}
    hist={'sport':'volleyball','matches':[record],'lookup':{},'reversedAliases':[]}
    form={'matches':{'m':binding}}
    meta={'sources':[{'date':day,'status':'ok','matches':1},{'date':day,'status':'ok','accepted':0},{'date':day,'status':'failed'},{'date':'2026-12-15','status':'ok','matches':9}]}
    def check(b=board,h=hist,f=form,m=meta):return review(b,h,f,m,day)
    r=check()
    assert r['proposedLookupAdditions']=={'m':'m'} and r['previewRouteCoveragePct']==100
    assert r['routeCoveragePct']==0 and r['additionalRoutesTo90']==1
    assert r['datedSourceReceipts']=={'positive_ok':1,'ok_no_positive_count':1,'failed':1}
    assert r['publicationAuthorized'] is False and hist['lookup']=={}
    assert check(h=dict(hist,lookup={'m':'m'}))['existingRoutes']==1
    assert check(h=dict(hist,lookup={'m':'missing'}))['reasonCounts']=={'existing_lookup_conflict':1}
    assert check(f={})['reasonCounts']=={'native_record_identity_or_form_mismatch':1}
    assert check(h=dict(hist,matches=[dict(record,score=[1,3])]))['candidateSelfRoutes']==0
    assert check(h=dict(hist,matches=[dict(record,periodScores=None)]))['candidateSelfRoutes']==0
    assert check(h=dict(hist,matches=[dict(record,sourceConflicts=True)]))['candidateSelfRoutes']==0
    assert check(h=dict(hist,reversedAliases=['m']))['reasonCounts']=={'ambiguous_or_reversed_identity':1}
    assert check(h=dict(hist,matches=[dict(record,id='other')]))['reasonCounts']=={'alias_requires_full_detail_build':1}
    assert check(h=dict(hist,matches=[]))['reasonCounts']=={'new_fixture_requires_full_detail_build':1}
    assert check(h=dict(hist,matches=[record,dict(record,id='other')]))['reasonCounts']=={'ambiguous_or_reversed_identity':1}
    assert not check(m={'sources':[{'date':day,'status':'partial','matches':5}]})['positiveSourceEvidence']
    assert check(b=dict(board,matches=[]))['routeCoveragePct'] is None
    assert check(b=dict(board,matches=[dict(row,winner=True)]))['candidateSelfRoutes']==0
    assert check(b=dict(board,matches=[dict(row,status=None)]),h=dict(hist,matches=[dict(record,status=None)]))['candidateSelfRoutes']==0
    next_day='2026-12-17T10:00:00+07:00'
    assert check(b=dict(board,matches=[dict(row,start=next_day)]),h=dict(hist,matches=[dict(record,start=next_day)]),f={'matches':{'m':dict(binding,start=next_day)}})['candidateSelfRoutes']==0
    try:check(b=dict(board,matches=[row,row]))
    except ValueError:pass
    else:raise AssertionError('Duplicate accepted')
    print('PASS: 20 volleyball detail recovery preview cases')

def main():
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    if p.parse_args().self_test:self_test();return
    day=dt.datetime.now(TZ).date().isoformat()
    def old(path):return json.loads(gzip.decompress(subprocess.check_output(['git','show','HEAD:dist/'+path],cwd=ROOT,stderr=subprocess.DEVNULL)))
    try:
        board=json.loads(gzip.decompress((ROOT/f'dist/sports-daily/volleyball/{day}.json.gz').read_bytes()))
        meta=json.loads((ROOT/'dist/sports-daily/index.json').read_text())['sports']['volleyball']
        try:form=old(f'sports-detail/volleyball/form/{day}.json.gz')
        except (OSError,ValueError,EOFError,subprocess.CalledProcessError):form={}
        report=review(board,old('sports-detail/volleyball/history.json.gz'),form,meta,day)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError,subprocess.CalledProcessError):
        report={'day':day,'state':'review_unavailable','publicationAuthorized':False}
    print(json.dumps(report,ensure_ascii=False))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f:
            f.write('\n## Volleyball daily detail recovery preview (no publication)\n\n')
            for k in ('matches','existingRoutes','missingOrInvalidRoutes','routeCoveragePct','additionalRoutesTo90','candidateSelfRoutes','previewRouteCoveragePct','reasonCounts','datedSourceReceipts','positiveSourceEvidence','state'):
                if k in report:f.write(f'- {k}: {report[k]}\n')
if __name__=='__main__':main()
