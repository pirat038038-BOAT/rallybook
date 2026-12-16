"""Conservative, read-only preflight for future independent sports publication.

A pass is NOT publication authorization. Existing tennis proof and deployment
checks remain mandatory. No provider calls, uploads or archive writes.
"""
import argparse
import datetime as dt
import gzip
import json
import os
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo('Asia/Bangkok')
SPORTS = ('football','basketball','volleyball','badminton')

def recent(value, now):
    try:
        stamp = dt.datetime.fromisoformat(value)
        return stamp.tzinfo is not None and stamp.astimezone(TZ).date()==now.astimezone(TZ).date() and dt.timedelta(0)<=now-stamp<=dt.timedelta(minutes=60)
    except (TypeError,ValueError):
        return False

def rows_by_id(rows, day):
    if not isinstance(rows,list):
        raise ValueError('invalid_rows')
    out={}
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not row['id'] or row['id'] in out or row.get('date')!=day or not row.get('a') or not row.get('b'):
            raise ValueError('invalid_fixture_identity')
        out[row['id']]=row
    return out

def preflight(sport, day, now, meta, doc, detail, prior):
    blockers=[]
    try:
        rows=rows_by_id(doc.get('matches'),day)
    except ValueError:
        rows={}
        blockers.append('invalid_fixture_identity')
    entry=meta.get('dates',{}).get(day,{})
    if doc.get('sport')!=sport or doc.get('date')!=day or type(entry.get('matches')) is not int or entry['matches']!=len(rows):
        blockers.append('index_board_mismatch')
    if not recent(doc.get('attemptedAt'),now) or not recent(entry.get('checkedAt'),now) or doc.get('attemptedAt')!=entry.get('checkedAt'):
        blockers.append('stale_or_mismatched_attempt')
    # A dated positive receipt is necessary, not proof of worldwide coverage.
    def positive(s):
        return any(type(s.get(k)) is int and s[k]>0 for k in ('accepted','matches'))
    sources=[s for s in meta.get('sources',[]) if isinstance(s,dict) and s.get('date')==day and s.get('status')=='ok' and positive(s)]
    if not sources or doc.get('connectionStatus') not in ('ok','partial'):
        blockers.append('no_positive_dated_source_evidence')
    if not rows:
        blockers.append('empty_board_requires_review')
    if prior is None:
        blockers.append('baseline_unavailable')
    else:
        try:
            old=rows_by_id(prior.get('matches'),day)
            if prior.get('sport')!=sport or prior.get('date')!=day:
                raise ValueError('invalid_baseline')
            if old.keys()-rows.keys():
                blockers.append('previous_fixture_ids_missing')
            if any((old[k].get('a'),old[k].get('b'))!=(rows[k].get('a'),rows[k].get('b')) for k in old.keys() & rows.keys()):
                blockers.append('participant_identity_changed')
        except ValueError:
            blockers.append('invalid_baseline')
    targets={};unresolved=[]
    lookup=detail.get('lookup')
    if detail.get('sport')!=sport or not isinstance(detail.get('matches'),list) or not isinstance(lookup,dict):
        blockers.append('invalid_detail_archive')
    else:
        for row in detail['matches']:
            if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not row['id'] or row['id'] in targets:
                blockers.append('invalid_detail_identity')
                break
            targets[row['id']]=row
        unresolved=[]
        for mid in rows:
            target=lookup.get(mid)
            record=targets.get(target) if isinstance(target,str) else None
            if not record or record.get('date')!=day or (target!=mid and (not isinstance(record.get('aliasIds'),list) or mid not in record['aliasIds'])):
                unresolved.append(mid)
        if unresolved:blockers.append('unresolved_detail_route')
    return {'sport':sport,'matches':len(rows),'positiveDatedSources':len(sources),
            'state':'candidate_checks_passed' if not blockers else 'blocked',
            'blockers':blockers,'unresolvedDetailCount':len(unresolved),
            'unresolvedDetailSamples':unresolved[:20],'publicationAuthorized':False}

def self_test():
    now=dt.datetime(2026,12,16,12,tzinfo=TZ);day='2026-12-16';stamp=now.isoformat()
    row={'id':'m1','date':day,'a':'A','b':'B'}
    for sport in SPORTS:
        doc={'sport':sport,'date':day,'attemptedAt':stamp,'connectionStatus':'partial','matches':[row]}
        meta={'dates':{day:{'matches':1,'checkedAt':stamp}},'sources':[{'date':day,'status':'ok','accepted':1}]}
        detail={'sport':sport,'matches':[row],'lookup':{'m1':'m1'}}
        def check(m=meta,d=doc,h=detail,p=doc):
            return preflight(sport,day,now,m,d,h,p)
        assert check()['state']=='candidate_checks_passed'
        assert check()['publicationAuthorized'] is False
        assert 'baseline_unavailable' in check(p=None)['blockers']
        assert 'no_positive_dated_source_evidence' in check(m=dict(meta,sources=[]))['blockers']
        assert 'invalid_fixture_identity' in check(d=dict(doc,matches=[row,row]))['blockers']
        assert 'stale_or_mismatched_attempt' in check(d=dict(doc,attemptedAt=(now-dt.timedelta(minutes=61)).isoformat()))['blockers']
        assert 'unresolved_detail_route' in check(h=dict(detail,lookup={}))['blockers']
        assert 'previous_fixture_ids_missing' in check(p=dict(doc,matches=[row,dict(row,id='m2')]))['blockers']
        assert 'participant_identity_changed' in check(p=dict(doc,matches=[dict(row,a='Other')]))['blockers']
        assert 'index_board_mismatch' in check(m=dict(meta,dates={}))['blockers']
        alias=dict(row,id='canonical',aliasIds=['m1','canonical'])
        aliased=dict(detail,matches=[alias],lookup={'m1':'canonical'})
        assert check(h=aliased)['state']=='candidate_checks_passed'
        assert check(h=dict(aliased,matches=[dict(alias,date='2026-12-15')]))['unresolvedDetailCount']==1
        assert check(h=dict(aliased,matches=[dict(alias,aliasIds=['canonical'])]))['unresolvedDetailSamples']==['m1']
    print('PASS: 52 independent candidate preflight assertions')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--self-test',action='store_true')
    if parser.parse_args().self_test:
        self_test()
        return
    now=dt.datetime.now(TZ);day=now.date().isoformat()
    base=ROOT/'dist/sports-daily'
    index=json.loads((base/'index.json').read_text())
    reports=[]
    for sport in SPORTS:
        rel=f'dist/sports-daily/{sport}/{day}.json.gz'
        try:
            doc=json.loads(gzip.decompress((ROOT/rel).read_bytes()))
            detail=json.loads(gzip.decompress((ROOT/'dist/sports-detail'/sport/'history.json.gz').read_bytes()))
            try:
                raw=subprocess.check_output(['git','show','HEAD:'+rel],cwd=ROOT,stderr=subprocess.DEVNULL)
                prior=json.loads(gzip.decompress(raw))
            except (OSError,ValueError,EOFError,subprocess.CalledProcessError):
                prior=None
            report=preflight(sport,day,now,index.get('sports',{}).get(sport,{}),doc,detail,prior)
        except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError):
            report={'sport':sport,'state':'blocked','blockers':['unreadable_candidate_assets'],'publicationAuthorized':False}
        reports.append(report)
    result={'day':day,'auditedAt':now.isoformat(),'baseline':'local_HEAD','mode':'read_only_preflight','sports':reports}
    print(json.dumps(result,ensure_ascii=False))
    summary=os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary,'a',encoding='utf-8') as f:
            f.write('\n## Independent publication candidate preflight (no activation)\n\n')
            for r in reports:
                f.write(f"- {r['sport']}: {r['state']} — {', '.join(r['blockers']) or 'no preflight blockers'}\n")
if __name__=='__main__':
    main()
