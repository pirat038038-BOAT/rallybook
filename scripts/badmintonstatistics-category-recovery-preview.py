"""Measure missing category recovery using existing explicit source-title rules."""
import argparse
import ast
import collections
import copy
import datetime as dt
import json
import pathlib
import runpy
import re
import unicodedata

ROOT=pathlib.Path(__file__).resolve().parents[1]
I=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-board-identity-readiness.py'))
# Match the repository's existing AST-based regression-test pattern:
# load only the pure production category functions, not provider adapters
# (which import lxml and initialize caches at module load time).
def category_rules():
    path=ROOT/'scripts/refresh-sports-daily.py'
    wanted={'identity','badminton_competition_key','badminton_category_recovery'}
    tree=ast.parse(path.read_text(encoding='utf-8'),filename=str(path))
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in wanted]
    if len(nodes)!=len(wanted) or {n.name for n in nodes}!=wanted:
        raise ValueError('category_rule_definitions_missing_or_ambiguous')
    scope={'dt':dt,'re':re,'unicodedata':unicodedata}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),scope)
    return scope

D=category_rules()
Q=I['Q']
BKK=I['BKK']

def preview(board,day,now=None):
    now=now or dt.datetime.now(BKK)
    before=I['audit'](board,day,now)
    clone=copy.deepcopy(board)
    groups=collections.defaultdict(collections.Counter)
    reasons=collections.Counter()
    fills=collections.Counter()
    for old,new in zip(board['matches'],clone['matches']):
        if Q['Q']['game_category'](old)!='unknown':continue
        provider=old.get('provider')
        provider=provider if isinstance(provider,str) and provider.strip() else 'unknown'
        group=groups[provider]
        group['unknownBefore']+=1
        if old.get('sourceConflicts') or old.get('supplemental'):
            reason='fixture_conflict_or_supplemental'
        else:
            key,g,d=D['badminton_competition_key'](old.get('competition'),with_category=True)
            result=D['badminton_category_recovery']([new],now)
            fills.update(result)
            if result['conflictingRows']:reason='explicit_category_conflict'
            elif result['unverifiedRows']:reason='source_evidence_unverified'
            elif Q['Q']['game_category'](new)!='unknown':reason='full_category_recoverable'
            elif result['genderFilled'] or result['disciplineFilled']:reason='partial_category_recoverable'
            elif not key or not (g or d):reason='no_explicit_title_category'
            else:reason='remaining_category_unknown'
        reasons[reason]+=1
        group[reason]+=1
    after=I['audit'](clone,day,now)
    n=before['fixtureRows']
    recovered=before['fixtureCategories']['unknown']-after['fixtureCategories']['unknown']
    if recovered!=reasons['full_category_recoverable']:raise ValueError('recovery_count_mismatch')
    return dict(status='stored_category_recovery_preview',date=day.isoformat(),
        boardAttemptedAt=before['boardAttemptedAt'],fixtureRows=n,
        knownCategoryBefore=n-before['fixtureCategories']['unknown'],
        unknownCategoryBefore=before['fixtureCategories']['unknown'],
        hypotheticallyRecoveredCategories=recovered,
        hypotheticalUnknownAfter=after['fixtureCategories']['unknown'],
        hypotheticalKnownCategoryPct=round(100*(n-after['fixtureCategories']['unknown'])/n,2) if n else None,
        eligibleSidesBefore=before['eligibleSideOccurrences'],
        hypotheticalEligibleSidesAfter=after['eligibleSideOccurrences'],
        hypotheticalDistinctKeysAfter=after['distinctProviderCategorySideKeys'],
        fieldRecoveryCounts=dict(fills),outcomes=dict(reasons),
        providers=[dict(provider=p,**dict(v)) for p,v in sorted(groups.items())],
        hypotheticalOnly=True,sourceWrites=0,requestsAttempted=0,
        publicationEnabled=False,actualMappingCoveragePct=None)

def self_test():
    now=dt.datetime(2026,12,9,13,tzinfo=BKK)
    day=now.date()
    row=dict(id='one',date=day.isoformat(),provider='Scores24',aId='a',bId='b',
        start='2026-12-09T20:00:00+07:00',gender=None,discipline=None,
        competition='Synthetic Open, WD',source='https://example.invalid',checkedAt=now.isoformat())
    board=dict(sport='badminton',date=day.isoformat(),matches=[
        row,dict(row,id='two',competition='Synthetic Open'),
        dict(row,id='three',gender='men'),dict(row,id='four',competition='Synthetic Open, women'),
        dict(row,id='five',sourceConflicts=['conflict']),
        dict(row,id='six',checkedAt='2026-12-09T14:00:00+07:00'),
        dict(row,id='seven',gender='women',discipline='doubles')])
    original=json.dumps(board,sort_keys=True)
    r=preview(board,day,now)
    assert r['hypotheticallyRecoveredCategories']==1 and r['hypotheticalEligibleSidesAfter']==4
    assert r['outcomes']==dict(full_category_recoverable=1,no_explicit_title_category=1,
        explicit_category_conflict=1,partial_category_recoverable=1,fixture_conflict_or_supplemental=1,source_evidence_unverified=1)
    assert r['hypotheticalUnknownAfter']==5 and json.dumps(board,sort_keys=True)==original
    print('PASS: existing category recovery rules, partial and conflicting evidence, read-only preview')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,default=dt.datetime.now(BKK).date())
    a=p.parse_args()
    try:
        board=Q['read'](ROOT/'dist/sports-daily/badminton'/(a.date.isoformat()+'.json.gz'))
        print(json.dumps(preview(board,a.date),sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        print(json.dumps(dict(status='stored_category_preview_unavailable',date=a.date.isoformat(),requestsAttempted=0)))
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
