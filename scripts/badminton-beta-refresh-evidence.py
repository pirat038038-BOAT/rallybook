"""Reuse already decoded Betapilive refresh pages for category evidence, without I/O."""
import collections
import datetime as dt
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parent
T=runpy.run_path(str(ROOT/'badminton-beta-tournament-evidence.py'))
CATS=T['CATS']

def summarize(rows,loaded,day,retained_pages=()):
    day=dt.date.fromisoformat(day)
    unknown={k:r for k,r in rows.items() if (r.get('gender'),r.get('discipline')) not in CATS.values()}
    retained=set(retained_pages)
    observed=collections.defaultdict(list)
    shapes=collections.Counter()
    partial=collections.defaultdict(list)
    for page,(data,stamp) in sorted(loaded.items()):
        for group in data['stages']:
            for game in group['games']:
                if not isinstance(game,dict) or not isinstance(game.get('id'),str):continue
                mid='betapilive-badminton-'+game['id']
                if mid not in unknown:continue
                row=unknown[mid]
                if page in retained:
                    observed[mid].append(('retained_page_not_reviewed',None));continue
                if row.get('sourceConflicts') or str(row.get('categoryBasis','')).startswith('conflicting_native_'):
                    observed[mid].append(('native_category_conflict',None));continue
                stage=group.get('stage')
                if not isinstance(stage,dict) or not T['bind'](game,stage,row,day):
                    observed[mid].append(('native_binding_unconfirmed',None));continue
                if T['timestamp'](row['start']).astimezone(T['BKK']).date()!=day:
                    observed[mid].append(('outside_requested_bangkok_day',None));continue
                # The row may have been selected from a newer duplicate.
                # Do not use an older observation as fresh evidence.
                if stamp!=row.get('checkedAt'):
                    observed[mid].append(('observation_time_mismatch',None));continue
                for label,obj in (('outer',stage.get('tournament')),('inner',game['stage'].get('tournament'))):
                    if isinstance(obj,dict):
                        shapes[label+'TournamentObject']+=1
                        if type(obj.get('id')) in (str,int) and str(obj['id']).strip():shapes[label+'TournamentId']+=1
                        if any(T['claims'](obj)):shapes[label+'ExplicitCategoryClaim']+=1
                result=T['tournament_review'](game,stage,row)
                observed[mid].append(result)
                if result[0]=='category_incomplete':
                    # Reproduce the already validated linked claims, without
                    # inferring missing fields from a player's name.
                    genders=set();disciplines=set()
                    for obj in (stage['tournament'],game['stage']['tournament'],game,stage,game['stage']):
                        g,d=T['claims'](obj);genders.update(g);disciplines.update(d)
                    if row.get('gender') not in T['MISSING']:genders.add(row['gender'])
                    if row.get('discipline') not in T['MISSING']:disciplines.add(row['discipline'])
                    kind=('missing_discipline' if len(genders)==1 and not disciplines else
                        'missing_gender' if len(disciplines)==1 and not genders else 'other_incomplete')
                    partial[mid].append(kind)
    outcomes=collections.Counter();categories=collections.Counter();partial_gaps=collections.Counter()
    for mid in unknown:
        hits=observed[mid]
        if not hits:why='not_observed'
        elif len(set(hits))!=1:why='inconsistent_observations'
        else:
            why,cat=hits[0]
            if cat:categories[cat]+=1
            if why=='category_incomplete':
                kinds=set(partial[mid])
                partial_gaps[next(iter(kinds)) if len(kinds)==1 else 'other_incomplete']+=1
        outcomes[why]+=1
    return dict(status='refresh_tournament_evidence_review',scope='accepted_provider_rows_only',
        acceptedRows=len(rows),unknownCategoryRows=len(unknown),pagesInspected=len(loaded),
        retainedPagesExcluded=len(retained),outcomes=dict(outcomes),candidateCategories=dict(categories),
        candidateRows=sum(categories.values()),nativeTournamentShapeOccurrences=dict(shapes),
        partialCategoryGaps=dict(partial_gaps),
        automaticCategoryAssignment=False,actualCategoriesWritten=0,requestsAttempted=0,
        rawPayloadPersisted=False)

def self_test():
    day='2026-12-10';stamp='2026-12-10T13:00:00+07:00'
    row=dict(id='betapilive-badminton-123',provider='Betapilive',aId='a',bId='b',a='Test A',b='Test B',
        competition='Synthetic Open',source='https://stats.betapilive.com/badminton/match/test-123',
        start='2026-12-10T20:00:00+07:00',checkedAt=stamp,gender='',discipline='')
    stage=dict(id='stage',title='Synthetic Open',tournament=dict(id='event',category='WS'))
    game=dict(id='123',slug='test',sportId=16,startsAt=T['timestamp'](row['start']).timestamp(),
        home=dict(id='a',title='Test A'),away=dict(id='b',title='Test B'),stage=stage)
    def page(*games):return (dict(stages=[dict(stage=stage,games=list(games))]),stamp)
    rows={row['id']:row}
    r=summarize(rows,{1:page(game)},day)
    assert r['candidateCategories']=={'WS':1} and r['requestsAttempted']==0
    assert r['actualCategoriesWritten']==0 and r['unknownCategoryRows']==1
    assert summarize(rows,{1:page(game)},day,[1])['outcomes']=={'retained_page_not_reviewed':1}
    assert summarize(rows,{1:page(game,dict(game,category='MS'))},day)['outcomes']=={'inconsistent_observations':1}
    assert summarize(rows,{1:page(dict(game,stage=dict(stage,id='other')))},day)['candidateRows']==0
    assert summarize({}, {1:page(game)},day)['unknownCategoryRows']==0
    for title,expected in [('Synthetic Open, women','missing_discipline'),('Synthetic Open, doubles','missing_gender')]:
        partial_stage=dict(stage,tournament=dict(id='event',title=title))
        partial_game=dict(game,stage=partial_stage)
        loaded={1:(dict(stages=[dict(stage=partial_stage,games=[partial_game])]),stamp)}
        result=summarize(rows,loaded,day)
        assert result['partialCategoryGaps']=={expected:1}
        assert result['outcomes']=={'category_incomplete':1} and result['candidateRows']==0
    assert row['gender']=='' and 'Test A' not in str(r)
    print('PASS: reuse decoded pages, exact accepted row binding, retained/contradictory exclusion, zero requests and writes')

if __name__=='__main__':self_test()
