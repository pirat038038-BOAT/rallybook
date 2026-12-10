"""Read-only same-day native league cohort category evidence, never assign a category."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import runpy

ROOT=pathlib.Path(__file__).resolve().parent
D=runpy.run_path(str(ROOT/'badminton-scores24-detail-category.py'))
Q=D['Q']
BKK=D['BKK']
CATS={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}
MISSING=(None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')

def key(row,day,now):
    if row.get('provider')!='Scores24' or row.get('sourceConflicts') or row.get('supplemental') or str(row.get('categoryBasis','')).startswith('conflicting_native_'):return None
    try:
        if not re.fullmatch(r'scores24-badminton-[A-Za-z0-9_-]{1,120}',row['id']):return None
        if D['stamp'](row['start']).astimezone(BKK).date()!=day or D['stamp'](row['checkedAt'])>now:return None
        if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('aId','bId','a','b','competition','source')) or row['aId']==row['bId']:return None
        native=row['id'].removeprefix('scores24-badminton-')
        contexts=[c for c in row.get('sourceContexts',[]) if isinstance(c,dict) and c.get('provider')=='Scores24' and c.get('providerMatchId')==native]
        if not contexts:return None
        identities=set()
        for c in contexts:
            slug=c.get('leagueSlug')
            if not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,240}',slug):return None
            if c.get('source')!=row['source'] or c.get('sourceTeamIds')!=[row['aId'],row['bId']] or c.get('teamIds')!=[row['aId'],row['bId']] or c.get('leagueName')!=row['competition'] or c.get('tableKey')!='Scores24|badminton|'+slug:return None
            base=D['P']['D']['badminton_competition_key'](c['leagueName'])
            if not base:return None
            identities.add((slug,base))
        if len(identities)!=1:return None
        return next(iter(identities))
    except (TypeError,ValueError,KeyError,AttributeError):return None

def review(board,day,now):
    Q['audit'](board,None,day,now)
    cohorts=collections.defaultdict(list)
    for r in board['matches']:
        k=key(r,day,now)
        if k:cohorts[k].append(r)
    outcomes=collections.Counter();gap_counts=collections.Counter();candidate_cats=collections.Counter()
    known_groups=0
    for rows in cohorts.values():
        if any(Q['Q']['game_category'](r) in CATS for r in rows):known_groups+=1
    for row in board['matches']:
        if row.get('provider')!='Scores24' or Q['Q']['game_category'](row) in CATS:continue
        g=row.get('gender') in ('men','women','mixed')
        d=row.get('discipline') in ('singles','doubles')
        gap='both' if not g and not d else 'gender' if not g else 'discipline' if not d else 'unsupported_combination'
        gap_counts[gap]+=1
        k=key(row,day,now)
        if k is None:why='native_league_context_unusable'
        else:
            # Include all known categories in conflict checks, even if
            # they are not strong enough to act as positive witnesses.
            peers=[p for p in cohorts[k] if p['id']!=row['id']]
            known={Q['Q']['game_category'](p) for p in peers}&set(CATS)
            strong=[]
            for p in peers:
                cat=Q['Q']['game_category'](p)
                if cat not in CATS or p.get('categoryBasis')!='explicit_native_match_category':continue
                _,pg,pd=D['P']['D']['badminton_competition_key'](p['competition'],with_category=True)
                if (pg,pd)!=CATS[cat]:continue
                if D['stamp'](p['checkedAt'])>D['stamp'](row['checkedAt']):continue
                strong.append(p)
            if len(known)>1:why='cohort_category_conflict'
            elif not strong:why='no_explicit_category_peer'
            else:
                cat=next(iter(known))
                expected=CATS[cat]
                if any(row.get(f) not in MISSING+(v,) for f,v in zip(('gender','discipline'),expected)):
                    why='current_category_conflict'
                # Require two different matches and four distinct side IDs
                # not including the target sides; no propagation from one row.
                elif not any(len({a['aId'],a['bId'],b['aId'],b['bId'],row['aId'],row['bId']})==6 for i,a in enumerate(strong) for b in strong[i+1:]):
                    why='insufficient_distinct_peer_evidence'
                else:
                    why='native_league_cohort_review_candidate';candidate_cats[cat]+=1
        outcomes[why]+=1
    n=sum(gap_counts.values())
    assert sum(outcomes.values())==n
    return dict(status='stored_scores24_league_evidence',date=day.isoformat(),boardAttemptedAt=board.get('attemptedAt'),
        fixtureRows=len(board['matches']),scores24UnknownCategoryRows=n,targetsByGap=dict(gap_counts),
        verifiedContextCohorts=len(cohorts),cohortsWithKnownCategory=known_groups,
        outcomes=dict(outcomes),candidateRows=outcomes['native_league_cohort_review_candidate'],
        candidateCategories=dict(candidate_cats),automaticCategoryAssignment=False,actualCategoriesWritten=0,
        sameLeagueDoesNotProveCategory=True,publicationEnabled=False,requestsAttempted=0,sourceWrites=0)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,13,tzinfo=BKK)
    def row(n,cat=None,slug='test-open',base='Synthetic Open 2026'):
        ident=str(n);a='a'+ident;b='b'+ident;title=base+(', '+cat if cat else '')
        source='https://scores24.live/en/badminton/m-test-'+ident
        g,d=CATS[cat] if cat else (None,None)
        return dict(id='scores24-badminton-'+ident,date=day.isoformat(),provider='Scores24',aId=a,bId=b,a='Test '+a,b='Test '+b,
            start='2026-12-10T20:00:00+07:00',checkedAt=now.isoformat(),source=source,competition=title,gender=g,discipline=d,
            categoryBasis='explicit_native_match_category' if cat else '',
            sourceContexts=[dict(provider='Scores24',providerMatchId=ident,sourceTeamIds=[a,b],teamIds=[a,b],leagueName=title,leagueSlug=slug,tableKey='Scores24|badminton|'+slug,source=source)])
    a,b,c=row(1),row(2,'WS'),row(3,'WS')
    def go(*rows):return review(dict(sport='badminton',date=day.isoformat(),matches=list(rows)),day,now)
    assert go(a,b,c)['candidateCategories']=={'WS':1}
    assert go(a,b)['outcomes']=={'insufficient_distinct_peer_evidence':1}
    assert go(a,b,row(3,'MS'))['outcomes']=={'cohort_category_conflict':1}
    assert go(a,b,row(3,'WS',slug='other'))['candidateRows']==0
    assert go(a,b,row(3,'WS',base='Synthetic Open 2025'))['candidateRows']==0
    assert go(dict(a,gender='men'),b,c)['outcomes']=={'current_category_conflict':1}
    assert go(dict(a,sourceContexts=[]),b,c)['outcomes']=={'native_league_context_unusable':1}
    assert go(a,dict(b,checkedAt='2026-12-10T14:00:00+07:00'),c)['candidateRows']==0
    assert 'Synthetic Open' not in json.dumps(go(a,b,c))
    print('PASS: exact native league context, edition separation, distinct peers and category conflicts; review only')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    a=p.parse_args()
    board=Q['read'](ROOT.parent/'dist/sports-daily/badminton'/f'{a.date}.json.gz')
    print(json.dumps(review(board,a.date,dt.datetime.now(BKK)),sort_keys=True))
    return 0

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
