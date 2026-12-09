"""Build per-day reviewed fixture maps from reusable, explicitly approved side bindings."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
import tempfile

ROOT=pathlib.Path(__file__).resolve().parent
O=runpy.run_path(str(ROOT/'badmintonstatistics-daily-reference-overlay.py'))
P=O['P']
T=O['A']['T']
UTC=dt.timezone.utc

def build(board,registry,day,now=None,*,collect_unmapped=None,collect_partial=None):
    now=now or dt.datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None or type(day) is not dt.date:raise ValueError('invalid_scope')
    date=day.isoformat()
    if not isinstance(board,dict) or board.get('sport')!='badminton' or board.get('date')!=date or not isinstance(board.get('matches'),list):raise ValueError('invalid_board')
    if not isinstance(registry,dict) or registry.get('profile')!='reviewed-bstats-side-registry-v1' or not isinstance(registry.get('bindings'),list):raise ValueError('invalid_registry')
    lookup=collections.defaultdict(set)
    reverse=collections.defaultdict(set)
    def valid_id(v):
        return isinstance(v,str) and bool(v.strip()) and v==v.strip() and len(v)<=200
    for r in registry['bindings']:
        if not isinstance(r,dict) or not valid_id(r.get('provider')) or not valid_id(r.get('sideId')) or r.get('approved') is not True:
            raise ValueError('invalid_reviewed_binding')
        approved=O['A']['aware'](r['reviewedAt'])
        if approved>now:raise ValueError('future_review')
        if not isinstance(r.get('evidence'),str) or not r['evidence'].strip():raise ValueError('review_evidence_required')
        category,members=T['identity'](r['discipline'],r['sourceMemberIds'])
        key=(r['provider'],category,r['sideId'])
        lookup[key].add(members)
        reverse[(r['provider'],category,members)].add(r['sideId'])
    fixtures=[]
    seen=set()
    blockers=collections.Counter()
    sides={s:collections.Counter() for s in ('A','B')}
    categories=collections.Counter()
    unresolved=collections.Counter()
    for row in board['matches']:
        if not isinstance(row,dict) or row.get('date')!=date or not valid_id(row.get('id')) or row['id'] in seen:
            raise ValueError('invalid_board_row')
        seen.add(row['id'])
        cat=O['Q']['Q']['game_category'](row)
        category_ok=cat in T['CATS']
        reason=None
        if row.get('sourceConflicts') or row.get('supplemental') or str(row.get('categoryBasis','')).startswith('conflicting_native_'):reason='fixture_conflict_or_supplemental'
        elif not category_ok:reason='unknown_category'
        elif not all(k in row for k in O['FIELDS']):reason='missing_binding_fields'
        elif not valid_id(row.get('provider')):reason='invalid_provider'
        else:
            try:
                start=O['A']['aware'](row['start'])
                if start.astimezone(O['BKK']).date()!=day:raise ValueError('date_mismatch')
            except (ValueError,TypeError,KeyError):reason='invalid_kickoff'
        keys=[]
        causes=[]
        for side,field in (('A','aId'),('B','bId')):
            why=reason
            members=None
            if why is None:
                ident=row[field]
                if not valid_id(ident):why='invalid_side_id'
                else:
                    options=lookup.get((row['provider'],cat,ident),set())
                    if not options:why='unmapped_side'
                    elif len(options)!=1:why='ambiguous_side_mapping'
                    else:
                        members=next(iter(options))
                        if len(reverse[(row['provider'],cat,members)])!=1:why='ambiguous_reverse_mapping'
            keys.append(members);causes.append(why)
        if causes==[None,None] and not set(keys[0]).isdisjoint(keys[1]):
            causes=['overlapping_members','overlapping_members']
        for side,why,field in zip(('A','B'),causes,('aId','bId')):
            sides[side][why or 'mapped']+=1
            if why in ('unmapped_side','ambiguous_side_mapping','ambiguous_reverse_mapping'):
                unresolved[(row['provider'],cat,row[field],why)]+=1
        if causes!=[None,None]:
            # Only an entirely unmapped opposite side is eligible for the
            # separate one-sided review; ambiguous or overlapping bindings
            # remain blocked. Never emit partial entries into the full map.
            if collect_partial is not None and causes.count(None)==1 and causes.count('unmapped_side')==1 and row['aId']!=row['bId']:
                collect_partial.append(dict(fixtureId=row['id'],discipline=cat,
                    sourceMemberIdsA=list(keys[0]) if causes[0] is None else None,
                    sourceMemberIdsB=list(keys[1]) if causes[1] is None else None,
                    kickoff=row['start'],binding={k:row[k] for k in O['FIELDS']}))
            blockers['both_sides_unusable' if all(causes) else 'one_side_unusable']+=1
            continue
        fixtures.append(dict(fixtureId=row['id'],discipline=cat,sourceMemberIdsA=list(keys[0]),sourceMemberIdsB=list(keys[1]),
            kickoff=row['start'],binding={k:row[k] for k in O['FIELDS']}))
        categories[cat]+=1
    if collect_unmapped is not None:
        collect_unmapped.extend(dict(provider=p,discipline=c,sideId=i,reason=r,affectedSideOccurrences=n)
            for (p,c,i,r),n in sorted(unresolved.items()))
    n=len(seen)
    report=dict(status='private_daily_map_preview',date=date,fixtureRows=n,mappedFixtureRows=len(fixtures),
                fixtureMappingPct=round(100*len(fixtures)/n,2) if n else None,
                sideReasons={k:dict(v) for k,v in sides.items()},fixtureBlockers=dict(blockers),
                mappedByCategory={c:categories[c] for c in sorted(T['CATS'])},
                registryBindings=len(registry['bindings']),unresolvedDistinctKeys=len(unresolved),
                unresolvedSideOccurrences=sum(unresolved.values()),requestsAttempted=0,publicationEnabled=False,
                mappingIndependentlyVerified=False)
    return report,dict(profile='reviewed-bstats-member-map-v1',date=date,fixtures=fixtures)

def self_test():
    now=dt.datetime(2026,12,8,8,tzinfo=UTC)
    day=now.date()
    row=dict(id='fixture',date=day.isoformat(),provider='Scores24',aId='side-a',bId='side-b',
             start='2026-12-08T20:00:00+07:00',gender='men',discipline='doubles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    def binding(side,ids,**extra):
        return dict(dict(provider='Scores24',discipline='MD',sideId=side,sourceMemberIds=ids,approved=True,
                         reviewedAt=now.isoformat(),evidence='synthetic review'),**extra)
    def registry(*rows):return dict(profile='reviewed-bstats-side-registry-v1',bindings=list(rows))
    a,b=binding('side-a',['2','1']),binding('side-b',['3','4'])
    r,m=build(board,registry(a,b),day,now)
    assert r['fixtureMappingPct']==100 and m['fixtures'][0]['sourceMemberIdsA']==['1','2']
    assert r['mappedByCategory']['MD']==1
    missing=[]
    one_side=[]
    partial,_=build(board,registry(a),day,now,collect_unmapped=missing,collect_partial=one_side)
    assert len(one_side)==1 and one_side[0]['sourceMemberIdsA']==['1','2'] and one_side[0]['sourceMemberIdsB'] is None
    assert partial['mappedFixtureRows']==0
    assert partial['sideReasons']['B']=={'unmapped_side':1}
    assert partial['unresolvedDistinctKeys']==1 and partial['unresolvedSideOccurrences']==1
    assert missing==[dict(provider='Scores24',discipline='MD',sideId='side-b',reason='unmapped_side',affectedSideOccurrences=1)]
    assert build(board,registry(a,b,binding('side-a',['5','6'])),day,now)[0]['sideReasons']['A']=={'ambiguous_side_mapping':1}
    assert build(board,registry(a,b,binding('alias',['1','2'])),day,now)[0]['sideReasons']['A']=={'ambiguous_reverse_mapping':1}
    assert build(board,registry(a,binding('side-b',['2','3'])),day,now)[0]['sideReasons']['A']=={'overlapping_members':1}
    assert build(dict(board,matches=[dict(row,provider='Other')]),registry(a,b),day,now)[0]['mappedFixtureRows']==0
    assert 'side-a' not in json.dumps(r) and not r['mappingIndependentlyVerified']
    print('PASS: reusable reviewed source bindings, exact pair identity, provider scope and ambiguity quarantine')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--board',required=True)
    p.add_argument('--registry',required=True)
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--output-map',help='Optional new private file; default aggregate-only preview')
    p.add_argument('--output-unmapped',help='Optional new private unresolved-side review file')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        path=P['private_path'](a.registry)
        with path.open('rb') as f:raw=f.read(P['LIMIT']+1)
        if len(raw)>P['LIMIT']:raise ValueError('input_limit')
        unresolved=[]
        report,mapping=build(O['Q']['read'](pathlib.Path(a.board)),json.loads(raw),a.date,collect_unmapped=unresolved)
        outputs=[P['private_path'](x) for x in (a.output_map,a.output_unmapped) if x]
        if len(set(outputs))!=len(outputs) or any(x.exists() for x in outputs):raise ValueError('new_distinct_outputs_required')
        if a.output_map:
            out=P['private_path'](a.output_map)
            # Exclusive creation prevents overwriting registry or other input files.
            with out.open('x',encoding='utf-8') as f:json.dump(mapping,f,ensure_ascii=False,sort_keys=True)
        if a.output_unmapped:
            with P['private_path'](a.output_unmapped).open('x',encoding='utf-8') as f:
                json.dump(dict(profile='bstats-unresolved-side-review-v1',date=a.date.isoformat(),sides=unresolved),f,ensure_ascii=False,sort_keys=True)
        print(json.dumps(report,sort_keys=True))
        return 0
    except (OSError,ValueError,TypeError,KeyError,OverflowError):
        print('Private daily map builder unavailable')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
