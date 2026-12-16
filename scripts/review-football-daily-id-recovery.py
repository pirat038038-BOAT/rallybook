"""Read-only football daily Match ID recovery review against committed HEAD.

A candidate is a review hint, not permission to merge, delete, or publish.
Only exact native identities or already committed detail aliases are used.
No fuzzy names, provider requests, or archive writes.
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

def valid_id(v):
    return type(v) in (str,int) and str(v).strip().casefold() not in ('','0','-1','-2','none','null','unknown','undefined')

def instant(v):
    try:
        t=dt.datetime.fromisoformat(v)
        return t.astimezone(dt.timezone.utc).isoformat() if t.tzinfo else None
    except (TypeError,ValueError,OverflowError):
        return None

def native_key(r):
    ids=(r.get('aId'),r.get('bId'))
    start=instant(r.get('start'))
    provider=r.get('provider')
    competition=r.get('competition')
    if (not isinstance(provider,str) or not provider or not valid_id(competition)
        or not all(valid_id(x) for x in ids) or str(ids[0])==str(ids[1])
        or not start or r.get('kickoffConfirmed') is False or r.get('sourceConflicts')):
        return None
    return (provider,str(competition),start,str(ids[0]),str(ids[1]))

def indexed(doc,day):
    if doc.get('sport')!='football' or doc.get('date')!=day or not isinstance(doc.get('matches'),list):
        raise ValueError('Invalid football board')
    rows={}
    for r in doc['matches']:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'] or r['id'] in rows or r.get('date')!=day:
            raise ValueError('Invalid or duplicate daily ID')
        rows[r['id']]=r
    return rows

def review(prior,candidate,detail,day):
    old=indexed(prior,day);new=indexed(candidate,day)
    if detail.get('sport')!='football' or not isinstance(detail.get('lookup'),dict) or not isinstance(detail.get('matches'),list):
        raise ValueError('Invalid committed detail')
    targets={}
    for r in detail['matches']:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or r['id'] in targets:
            raise ValueError('Invalid detail identity')
        targets[r['id']]=r
    lookup=detail['lookup']
    reversed_ids=set(detail.get('reversedAliases',[]))
    def alias(mid):
        target=lookup.get(mid)
        if isinstance(target,str) and target in targets and targets[target].get('date')==day and not targets[target].get('sourceConflicts'):
            return (target,mid in reversed_ids)
        return None
    native=defaultdict(list);aliases=defaultdict(list)
    for mid,row in new.items():
        k=native_key(row)
        if k:native[k].append(mid)
        k=alias(mid)
        if k:aliases[k].append(mid)
    counts=Counter();items=[];proposals={}
    for mid in sorted(old.keys()-new.keys()):
        row=old[mid];k=native_key(row);a=alias(mid)
        native_hits=set(native.get(k,[])) if k else set()
        alias_hits=set(aliases.get(a,[])) if a else set()
        hits=native_hits|alias_hits
        # Conflicting known team order, status, or score must be reviewed.
        if not hits:reason='no_exact_identity_candidate'
        elif len(hits)!=1:reason='ambiguous_identity_candidates'
        else:
            target=next(iter(hits));other=new[target]
            if (row.get('a'),row.get('b'))!=(other.get('a'),other.get('b')):
                reason='participant_names_changed'
            elif row.get('sourceConflicts') or other.get('sourceConflicts'):
                reason='source_conflict'
            elif row.get('status')=='completed' and (other.get('status')!='completed' or row.get('score')!=other.get('score') or row.get('winner')!=other.get('winner')):
                reason='completed_result_conflict'
            else:
                reason='exact_identity_review_candidate'
                proposals[mid]=target
        counts[reason]+=1
        items.append({'oldId':mid,'reason':reason,'candidateIds':sorted(hits)[:10],'candidateCount':len(hits)})
    collisions=Counter(proposals.values())
    for item in items:
        mid=item['oldId']
        if mid in proposals and collisions[proposals[mid]]>1:
            counts[item['reason']]-=1
            item['reason']='multiple_old_ids_share_candidate'
            counts[item['reason']]+=1
    changed=[mid for mid in sorted(old.keys()&new.keys()) if (old[mid].get('a'),old[mid].get('b'))!=(new[mid].get('a'),new[mid].get('b'))]
    unresolved=[mid for mid in sorted(new) if alias(mid) is None]
    return {'day':day,'baselineMatches':len(old),'candidateMatches':len(new),
            'missingOldIds':len(old.keys()-new.keys()),'newIds':len(new.keys()-old.keys()),
            'changedParticipantIds':len(changed),'unresolvedCommittedDetailRoutes':len(unresolved),
            'reasonCounts':{k:v for k,v in sorted(counts.items()) if v},
            'review':items[:100],'reviewTruncated':len(items)>100,
            'changedParticipantSamples':changed[:20],'unresolvedDetailSamples':unresolved[:20],
            'networkRequests':0,'archiveWrites':0,'publicationAuthorized':False}

def self_test():
    day='2026-12-16'
    row={'id':'old','date':day,'provider':'ESPN','competition':'en.1','aId':'1','bId':'2','a':'A','b':'B','start':day+'T10:00:00+07:00','status':'completed','score':[2,1],'winner':1}
    def board(rows):return {'sport':'football','date':day,'matches':rows}
    def check(new,lookup=None,old=None,reverse=None):
        detail={'sport':'football','matches':[row],'lookup':lookup or {},'reversedAliases':reverse or []}
        return review(board(old or [row]),board(new),detail,day)
    fresh=dict(row,id='new')
    assert check([fresh])['reasonCounts']=={'exact_identity_review_candidate':1}
    assert check([dict(fresh,start=day+'T03:00:00+00:00')])['reasonCounts']=={'exact_identity_review_candidate':1}
    assert check([dict(fresh,competition='other')])['reasonCounts']=={'no_exact_identity_candidate':1}
    assert check([dict(fresh,aId='0')])['reasonCounts']=={'no_exact_identity_candidate':1}
    assert check([dict(fresh,a='Other')])['reasonCounts']=={'participant_names_changed':1}
    assert check([dict(fresh,score=[0,1])])['reasonCounts']=={'completed_result_conflict':1}
    assert check([fresh,dict(fresh,id='new2')])['reasonCounts']=={'ambiguous_identity_candidates':1}
    assert check([dict(fresh,provider='Other')],{'old':'old','new':'old'})['reasonCounts']=={'exact_identity_review_candidate':1}
    assert check([dict(fresh,provider='Other')],{'old':'old','new':'old'},reverse=['new'])['reasonCounts']=={'no_exact_identity_candidate':1}
    assert check([fresh],old=[row,dict(row,id='old2')])['reasonCounts']=={'multiple_old_ids_share_candidate':2}
    assert check([dict(row,a='Other')])['changedParticipantIds']==1
    assert check([fresh])['unresolvedCommittedDetailRoutes']==1
    assert check([fresh],{'new':'old'})['unresolvedCommittedDetailRoutes']==0
    assert check([fresh])['publicationAuthorized'] is False
    print('PASS: 14 football Match ID review assertions')

def main():
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true')
    if p.parse_args().self_test:self_test();return
    day=dt.datetime.now(TZ).date().isoformat()
    path=f'dist/sports-daily/football/{day}.json.gz'
    def committed(p):return json.loads(gzip.decompress(subprocess.check_output(['git','show','HEAD:'+p],cwd=ROOT,stderr=subprocess.DEVNULL)))
    try:
        report=review(committed(path),json.loads(gzip.decompress((ROOT/path).read_bytes())),committed('dist/sports-detail/football/history.json.gz'),day)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError,subprocess.CalledProcessError):
        report={'day':day,'state':'review_unavailable','publicationAuthorized':False}
    print(json.dumps(report,ensure_ascii=False))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as f:
            f.write('\n## Football Match ID recovery review (read-only)\n\n')
            for key in ('baselineMatches','candidateMatches','missingOldIds','newIds','changedParticipantIds','unresolvedCommittedDetailRoutes','reasonCounts'):
                if key in report:f.write(f"- {key}: {report[key]}\n")
            f.write('No automatic ID replacement or publication.\n')
if __name__=='__main__':main()
