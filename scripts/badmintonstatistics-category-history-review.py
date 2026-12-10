"""Review category gaps against bounded retained boards; never assign categories."""
import argparse
import collections
import datetime as dt
import json
import hashlib
import os
import tempfile
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
I=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-board-identity-readiness.py'))
Q=I['Q']
BKK=I['BKK']
CATS={'MS','WS','MD','WD','XD'}

def review(board,history,day,now=None,*,collect=None):
    now=now or dt.datetime.now(BKK)
    initial=I['audit'](board,day,now)
    def label(v):
        return ' '.join(v.split()).casefold() if isinstance(v,str) and v.strip() else None
    def binding(r):
        if r.get('sourceConflicts') or r.get('supplemental') or str(r.get('categoryBasis','')).startswith('conflicting_native_'):return None
        if not all(isinstance(r.get(k),str) and r[k].strip() for k in ('provider','aId','bId','a','b','competition','id','source')):return None
        if r['aId']==r['bId'] or label(r['a'])==label(r['b']):return None
        return (r['provider'],r['competition'],tuple(sorted(((r['aId'],label(r['a'])),(r['bId'],label(r['b']))))))
    index=collections.defaultdict(lambda:collections.defaultdict(set))
    scopes=set()
    side_index=collections.defaultdict(lambda:collections.defaultdict(set))
    evidence_rows={}
    candidate_categories=collections.Counter()
    for old in history:
        date=dt.date.fromisoformat(old['date'])
        if date>=day or (day-date).days>7 or date in scopes:raise ValueError('invalid_history_scope')
        I['audit'](old,date,now)
        scopes.add(date)
        for r in old['matches']:
            key=binding(r)
            cat=Q['Q']['game_category'](r)
            if key is None or cat not in CATS:continue
            try:
                t=dt.datetime.fromisoformat(r['checkedAt'].replace('Z','+00:00'))
                start=dt.datetime.fromisoformat(r['start'].replace('Z','+00:00'))
                if t.utcoffset() is None or start.utcoffset() is None or t>now or start.astimezone(BKK).date()!=date:continue
            except (ValueError,TypeError,KeyError,AttributeError):continue
            evidence_id=(date.isoformat(),r['id'])
            evidence_rows[evidence_id]=dict(date=date.isoformat(),fixtureId=r['id'],source=r['source'],
                checkedAt=t.isoformat(),category=cat,aId=r['aId'],bId=r['bId'],a=r['a'],b=r['b'])
            index[key][cat].add(evidence_id)
            # Different opponents are allowed only in this secondary review.
            # Preserve the exact provider, tournament edition, ID and label.
            for ident,name in key[2]:
                side_index[(key[0],key[1],ident,name)][cat].add(evidence_id)
    reasons=collections.Counter()
    groups=collections.defaultdict(collections.Counter)
    secondary=collections.Counter()
    secondary_providers=collections.defaultdict(collections.Counter)
    for r in board['matches']:
        if Q['Q']['game_category'](r) in CATS:continue
        key=binding(r)
        if key is None:reason='binding_unusable'
        else:
            possible=index.get(key,{})
            if not possible:
                reason='no_exact_historical_pair'
                evidence=[side_index.get((key[0],key[1],ident,name),{}) for ident,name in key[2]]
                if not all(evidence):outcome='missing_one_or_both_side_histories'
                elif any(len(e)!=1 for e in evidence):outcome='ambiguous_historical_side_category'
                elif set(evidence[0])!=set(evidence[1]):outcome='historical_sides_disagree'
                else:
                    cat=next(iter(evidence[0]))
                    g,d={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}[cat]
                    missing=(None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
                    if any(label(r.get(k)) not in missing+(v,) or (r.get(k) is not None and not isinstance(r[k],str)) for k,v in (('gender',g),('discipline',d))):
                        outcome='current_category_conflict'
                    elif not (evidence[0][cat]-evidence[1][cat] and evidence[1][cat]-evidence[0][cat]):
                        outcome='independent_prior_fixtures_unconfirmed'
                    else:
                        outcome='both_sides_agree_review_candidate'
                        candidate_categories[cat]+=1
                        if collect is not None:
                            support=[]
                            for (ident,name),e in zip(key[2],evidence):
                                support.append(dict(sideId=ident,normalizedName=name,
                                    observations=[evidence_rows[x] for x in sorted(e[cat])]))
                            collect.append(dict(fixtureId=r['id'],date=day.isoformat(),provider=r['provider'],
                                competition=r['competition'],source=r['source'],start=r.get('start'),
                                aId=r['aId'],bId=r['bId'],a=r['a'],b=r['b'],
                                currentGender=r.get('gender'),currentDiscipline=r.get('discipline'),
                                suggestedCategory=cat,suggestedGender=g,suggestedDiscipline=d,
                                evidence=support,approved=False,requiresIndependentReview=True))
                secondary[outcome]+=1
                secondary_providers[key[0]][outcome]+=1
            elif len(possible)>1:reason='historical_category_conflict'
            else:
                cat=next(iter(possible))
                g,d={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}[cat]
                missing=(None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')
                if any(label(r.get(k)) not in missing+(v,) or (r.get(k) is not None and not isinstance(r[k],str)) for k,v in (('gender',g),('discipline',d))):
                    reason='current_category_conflict'
                else:reason='consistent_history_review_candidate'
        reasons[reason]+=1
        groups[r.get('provider') if isinstance(r.get('provider'),str) and r['provider'].strip() else 'unknown'][reason]+=1
    return dict(status='stored_category_history_review',date=day.isoformat(),boardAttemptedAt=initial['boardAttemptedAt'],
        fixtureRows=initial['fixtureRows'],unknownCategoryRows=initial['fixtureCategories']['unknown'],
        retainedDaysInspected=len(scopes),outcomes=dict(reasons),
        providers=[dict(provider=p,outcomes=dict(v)) for p,v in sorted(groups.items())],
        candidateRows=reasons['consistent_history_review_candidate'],
        secondarySideHistory=dict(reviewedRows=sum(secondary.values()),outcomes=dict(secondary),
            providers=[dict(provider=p,outcomes=dict(v)) for p,v in sorted(secondary_providers.items())],
            candidateRows=secondary['both_sides_agree_review_candidate'],candidateCategories=dict(sorted(candidate_categories.items())),
            includedInExactPairCandidateRows=False,automaticCategoryAssignment=False),
        automaticCategoryAssignment=False,
        actualCoverageIncrease=None,sourceWrites=0,requestsAttempted=0,publicationEnabled=False)

def private_queue(path,board,report,candidates):
    path=pathlib.Path(path).expanduser().resolve()
    if path==ROOT or ROOT in path.parents:raise ValueError('private_output_must_be_outside_repository')
    if len(candidates)!=report['secondarySideHistory']['candidateRows']:raise ValueError('candidate_count_mismatch')
    digest=hashlib.sha256(json.dumps(board,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')).hexdigest()
    payload=dict(profile='badminton-category-history-unapproved-review-v1',date=report['date'],
        boardAttemptedAt=report['boardAttemptedAt'],boardSha256=digest,
        approved=False,requiresIndependentReview=True,automaticCategoryAssignment=False,
        publicationEnabled=False,candidates=candidates)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(payload,f,sort_keys=True,ensure_ascii=False)
    except BaseException:
        path.unlink(missing_ok=True)
        raise

def self_test():
    now=dt.datetime(2026,12,9,13,tzinfo=BKK)
    day=now.date()
    row=dict(id='one',date=day.isoformat(),provider='Scores24',source='https://example.invalid/match',
        aId='a',bId='b',a='Test A',b='Test B',competition='Synthetic Open 2026',
        start='2026-12-09T20:00:00+07:00',gender=None,discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    prior=dict(row,id='old',date='2026-12-08',start='2026-12-08T20:00:00+07:00',
        checkedAt='2026-12-08T21:00:00+07:00',gender='women')
    history=dict(board,date=prior['date'],matches=[prior])
    before=json.dumps([board,history],sort_keys=True)
    assert review(board,[history],day,now)['candidateRows']==1
    assert review(dict(board,matches=[dict(row,aId='other')]),[history],day,now)['candidateRows']==0
    assert review(dict(board,matches=[dict(row,competition='Synthetic Open 2025')]),[history],day,now)['candidateRows']==0
    assert review(dict(board,matches=[dict(row,discipline='doubles')]),[history],day,now)['outcomes']=={'current_category_conflict':1}
    assert review(dict(board,matches=[dict(row,categoryBasis='conflicting_native_match_category')]),[history],day,now)['outcomes']=={'binding_unusable':1}
    assert review(board,[dict(history,matches=[prior,dict(prior,id='other',gender='men')])],day,now)['outcomes']=={'historical_category_conflict':1}
    assert json.dumps([board,history],sort_keys=True)==before
    # Each side has separate same-edition prior evidence, but opponents differ.
    left=dict(prior,id='left',bId='c',b='Test C')
    right=dict(prior,id='right',aId='d',a='Test D')
    two=dict(history,matches=[left,right])
    v=review(board,[two],day,now)
    assert v['candidateRows']==0 and v['secondarySideHistory']['candidateRows']==1
    assert v['secondarySideHistory']['outcomes']=={'both_sides_agree_review_candidate':1}
    assert review(board,[dict(two,matches=[left])],day,now)['secondarySideHistory']['outcomes']=={'missing_one_or_both_side_histories':1}
    assert review(board,[dict(two,matches=[left,dict(right,gender='men')])],day,now)['secondarySideHistory']['outcomes']=={'historical_sides_disagree':1}
    assert review(board,[dict(two,matches=[left,right,dict(left,id='conflict',gender='men')])],day,now)['secondarySideHistory']['outcomes']=={'ambiguous_historical_side_category':1}
    assert review(dict(board,matches=[dict(row,discipline='doubles')]),[two],day,now)['secondarySideHistory']['outcomes']=={'current_category_conflict':1}
    assert review(dict(board,matches=[dict(row,a='Changed Name')]),[two],day,now)['secondarySideHistory']['candidateRows']==0
    assert review(board,[history],day,now)['secondarySideHistory']['reviewedRows']==0
    records=[]
    v=review(board,[two],day,now,collect=records)
    assert v['secondarySideHistory']['candidateCategories']=={'WS':1}
    assert len(records)==1 and records[0]['suggestedCategory']=='WS' and records[0]['approved'] is False
    assert {p['observations'][0]['fixtureId'] for p in records[0]['evidence']}=={'left','right'}
    assert 'Test A' not in json.dumps(v)
    with tempfile.TemporaryDirectory() as td:
        output=pathlib.Path(td)/'review.json'
        private_queue(output,board,v,records)
        original=output.read_bytes()
        assert json.loads(original)['candidates']==records
        assert len(json.loads(original)['boardSha256'])==64
        try:private_queue(output,board,v,records)
        except FileExistsError:pass
        else:raise AssertionError('existing output overwritten')
        assert output.read_bytes()==original
    try:private_queue(ROOT/'invalid.json',board,v,records)
    except ValueError:pass
    else:raise AssertionError('repo output permitted')
    print('PASS: exact provider-side pair and edition history, conflicts, no category assignment')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,default=dt.datetime.now(BKK).date())
    p.add_argument('--output-review',help='New private candidate JSON outside the repository')
    p.add_argument('--authorized-private-use',action='store_true')
    a=p.parse_args()
    if bool(a.output_review)!=a.authorized_private_use:p.error('private output requires explicit authorization')
    base=ROOT/'dist/sports-daily/badminton'
    try:
        board=Q['read'](base/(a.date.isoformat()+'.json.gz'))
        history=[]
        for offset in range(1,8):
            path=base/((a.date-dt.timedelta(days=offset)).isoformat()+'.json.gz')
            if path.exists():history.append(Q['read'](path))
        candidates=[]
        report=review(board,history,a.date,collect=candidates if a.output_review else None)
        if a.output_review:
            private_queue(a.output_review,board,report,candidates)
            report['privateQueueWritten']=True
        print(json.dumps(report,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        print(json.dumps(dict(status='stored_history_review_unavailable',date=a.date.isoformat(),requestsAttempted=0)))
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
