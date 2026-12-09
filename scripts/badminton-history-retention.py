"""Conservative same-source history selection; canonical daily inputs untouched."""
import collections,copy,datetime as dt
def stamp(v):
    if not isinstance(v,str):return None
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.utcoffset() is not None else None
    except (ValueError,OverflowError):return None

def final_score(row):
    if row.get('status')!='completed' or row.get('sourceConflicts'):return None
    s=row.get('score');w=row.get('winner')
    if not isinstance(s,list) or len(s)!=2 or any(type(v) not in (str,int) or str(v) not in ('0','1','2') for v in s):return None
    s=tuple(map(int,s))
    return (s,w) if type(w) is int and w in (1,2) and s[w-1]==2 and s[2-w] in (0,1) else None

IDENTITY_FIELDS=('provider','source','date','start','aId','bId','gender','discipline')
def conflict_fields(batch):
    # Compare actual source evidence without exposing identifiers or names.
    fields=[]
    for k in IDENTITY_FIELDS:
        if any(r.get(k)!=batch[0].get(k) for r in batch[1:]):fields.append(k)
    if any(r.get('sourceConflicts') for r in batch):fields.append('existingConflict')
    return fields

def conflict_diagnostics(rows):
    groups=collections.defaultdict(list)
    for row in rows:groups[row['id']].append(row)
    counts=collections.Counter();patterns=collections.Counter();field_counts=collections.Counter()
    for batch in groups.values():
        if len(batch)<2:continue
        fields=conflict_fields(batch)
        if not fields:continue
        counts['groups']+=1
        counts['groupsWithCompletedObservation']+=any(r.get('status')=='completed' for r in batch)
        counts['groupsWithValidFinal']+=any(final_score(r) is not None for r in batch)
        patterns['+'.join(fields)]+=1
        for field in fields:field_counts[field]+=1
    return {'groups':counts['groups'],'groupsWithCompletedObservation':counts['groupsWithCompletedObservation'],
            'groupsWithValidFinal':counts['groupsWithValidFinal'],'fieldCounts':dict(sorted(field_counts.items())),
            'fieldPatterns':dict(sorted(patterns.items()))}

def kickoff_review(rows):
    """Partition timestamp disagreements by evidence, not inferred correction."""
    groups=collections.defaultdict(list)
    for row in rows:groups[row['id']].append(row)
    reasons=collections.Counter();by_provider=collections.defaultdict(collections.Counter)
    gaps=collections.Counter();completed=collections.Counter()
    providers={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'}
    for batch in groups.values():
        fields=conflict_fields(batch)
        if 'start' not in fields:continue
        starts=[stamp(r.get('start')) for r in batch]
        days={r.get('date') for r in batch}
        p={r.get('provider') for r in batch}
        provider=next(iter(p)) if len(p)==1 and next(iter(p)) in providers else 'other'
        if any(t is None for t in starts):reason='timestamp_unconfirmed'
        elif any(t.astimezone(dt.timezone(dt.timedelta(hours=7))).date().isoformat()!=r.get('date') for t,r in zip(starts,batch)):reason='bangkok_date_mismatch'
        elif set(fields)-{'date','start'}:reason='additional_identity_conflict'
        elif len(set(starts))==1:reason='equivalent_timestamp_representation'
        elif len(days)>1:reason='different_bangkok_dates'
        else:reason='different_instants_same_date'
        reasons[reason]+=1;by_provider[provider][reason]+=1
        if all(t is not None for t in starts):
            seconds=(max(starts)-min(starts)).total_seconds()
            bucket='zero' if seconds==0 else 'up_to_5_min' if seconds<=300 else 'up_to_1_hour' if seconds<=3600 else 'up_to_6_hours' if seconds<=21600 else 'up_to_24_hours' if seconds<=86400 else 'over_24_hours'
        else:bucket='unknown'
        gaps[bucket]+=1
        if any(final_score(r) is not None for r in batch):completed[reason]+=1
    return {'groups':sum(reasons.values()),'reasons':dict(sorted(reasons.items())),
            'byProvider':{k:dict(sorted(v.items())) for k,v in sorted(by_provider.items())},
            'timeDifferenceBuckets':dict(sorted(gaps.items())),'validFinalByReason':dict(sorted(completed.items())),
            'automaticCorrections':0}

def result_recovery_review(rows,valid_games,preview=None):
    """Evaluate result evidence separately from disputed kickoff; never publish it."""
    grouped=collections.defaultdict(list)
    for row in rows:grouped[row['id']].append(row)
    reasons=collections.Counter();game_evidence=collections.Counter();scope=collections.Counter()
    for batch in grouped.values():
        fields=conflict_fields(batch)
        if 'start' not in fields:continue
        scope['groups']+=1
        finals=[r for r in batch if final_score(r) is not None]
        if not finals:
            reasons['no_valid_final']+=1
            continue
        scope['groupsWithValidFinal']+=1
        if set(fields)-{'date','start'}:
            reasons['additional_identity_conflict']+=1
            continue
        identity=('id','provider','source','aId','bId','gender','discipline','competition','a','b')
        if any(not isinstance(batch[0].get(k),str) or not batch[0][k].strip() or any(r.get(k)!=batch[0][k] for r in batch) for k in identity) or batch[0]['aId']==batch[0]['bId']:
            reasons['identity_unconfirmed']+=1
            continue
        if any(r.get('supplemental') or r.get('periodScoreConflict') or r.get('sourceConflicts') for r in batch):
            reasons['existing_conflict']+=1
            continue
        if len({final_score(r) for r in finals})!=1:
            reasons['contradictory_final']+=1
            continue
        # Unvalidated completed observations cannot corroborate a final.
        if any(r.get('status')=='completed' and final_score(r) is None for r in batch):
            reasons['unvalidated_completed_observation']+=1
            continue
        if any(r.get('status') in ('cancelled','postponed') for r in batch):
            reasons['terminal_status_conflict']+=1
            continue
        reason='same_day_consistent_final_candidate' if len({r.get('date') for r in batch})==1 else 'cross_day_consistent_final_candidate'
        reasons[reason]+=1
        games=[r for r in finals if valid_games(r)]
        if not games:game_evidence['no_valid_game_series']+=1
        elif len({tuple(tuple(map(int,s)) for s in r['periodScores']) for r in games})>1:game_evidence['conflicting_valid_game_series']+=1
        else:
            game_evidence['consistent_valid_game_series_candidate']+=1
            # Separate same-day result evidence from confirmed match fields.
            # No cross-day preview: even the result date remains disputed.
            if preview is not None and reason=='same_day_consistent_final_candidate':
                starts=[stamp(r.get('start')) for r in batch]
                checks=[stamp(r.get('checkedAt')) for r in finals]
                day=batch[0].get('date')
                tz=dt.timezone(dt.timedelta(hours=7))
                if all(t is not None and t.astimezone(tz).date().isoformat()==day for t in starts) and all(t is not None for t in checks):
                    totals,winner=final_score(finals[0])
                    preview[batch[0]['id']]={'scope':'same_day_source_result_review_only','date':day,
                        'score':list(totals),'winner':winner,'periodScores':[[int(v) for v in s] for s in games[0]['periodScores']],
                        'sourceObservations':len(finals),'checkedAt':max(checks).isoformat(),
                        'kickoffVerified':False,'confirmedResult':False}
    return {'groups':scope['groups'],'groupsWithValidFinal':scope['groupsWithValidFinal'],
            'reasons':dict(sorted(reasons.items())),'candidateGameEvidence':dict(sorted(game_evidence.items())),
            'automaticCorrections':0,'publicationEnabled':False}

def independent_kickoff_review(rows,valid_games,previews,evidence=None,include_reversed=False):
    """Review existing independent-source final observations; never select a corrected time."""
    providers={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'}
    tz=dt.timezone(dt.timedelta(hours=7))
    def binding(r):
        keys=('a','b','competition','gender','discipline')
        if any(not isinstance(r.get(k),str) or not r[k].strip() for k in keys):return None
        if r['a']==r['b'] or (r['gender'],r['discipline']) not in {('men','singles'),('women','singles'),('men','doubles'),('women','doubles'),('mixed','doubles')}:return None
        return tuple(r[k] for k in keys)
    def series(r):
        if final_score(r) is None or not valid_games(r):return None
        return tuple(tuple(map(int,s)) for s in r['periodScores'])
    def admissible(r):
        t=stamp(r.get('start'));checked=stamp(r.get('checkedAt'))
        return (r.get('provider') in providers and isinstance(r.get('id'),str) and bool(r['id']) and
                isinstance(r.get('source'),str) and r['source'].startswith('https://') and
                not any(r.get(k) for k in ('sourceConflicts','supplemental','periodScoreConflict')) and
                t is not None and checked is not None and checked>=t and t.astimezone(tz).date().isoformat()==r.get('date'))
    by_id=collections.defaultdict(list);index=collections.defaultdict(list)
    for r in rows:
        by_id[r['id']].append(r)
        key=binding(r)
        if key and admissible(r) and series(r) is not None:index[(r['date'],key)].append(r)
    reasons=collections.Counter();source_counts=collections.Counter();orientations=collections.Counter()
    for mid,preview in previews.items():
        batch=by_id[mid];first=batch[0];key=binding(first)
        if key is None or first.get('provider') not in providers:
            reasons['target_binding_unconfirmed']+=1;continue
        target_starts={stamp(r.get('start')) for r in batch}
        if None in target_starts or len(target_starts)<2:
            reasons['target_kickoff_unconfirmed']+=1;continue
        target_result=(tuple(preview['score']),preview['winner'])
        target_games=tuple(tuple(s) for s in preview['periodScores'])
        possible=list(index.get((preview['date'],key),[]))
        reversed_key=(key[1],key[0],*key[2:])
        if include_reversed:possible.extend(index.get((preview['date'],reversed_key),[]))
        candidates=[r for r in possible if r['provider']!=first['provider'] and r['source']!=first.get('source') and r['id']!=mid]
        def aligned(r):
            f=final_score(r);g=series(r);b=binding(r)
            if f is None or g is None:return None,None
            if b==key:return f,g
            if include_reversed and b==reversed_key:return (f[0][::-1],3-f[1]),g[::-1]
            return None,None
        if not candidates:
            reasons['no_independent_exact_candidate']+=1;continue
        # Exclude independent IDs with conflicting observations anywhere in the input.
        if any(conflict_fields(by_id[r['id']]) or any(x.get('sourceConflicts') or x.get('periodScoreConflict') or x.get('supplemental') or x.get('status')!='completed' or aligned(x)!=(target_result,target_games) for x in by_id[r['id']]) for r in candidates):
            reasons['independent_observations_conflict']+=1;continue
        if any(aligned(r)!=(target_result,target_games) for r in candidates):
            reasons['independent_result_conflict']+=1;continue
        instants={stamp(r['start']) for r in candidates}
        if len(instants)!=1:
            reasons['independent_kickoffs_conflict']+=1;continue
        if not instants<=target_starts:
            reasons['independent_kickoff_not_observed_in_target']+=1;continue
        # A separate review record, never a corrected kickoff or confirmed score.
        # A source label alone is not verified upstream independence.
        reasons['independent_exact_kickoff_candidate']+=1
        if include_reversed:
            modes={binding(r)==reversed_key for r in candidates}
            orientations['reversed_only' if modes=={True} else 'mixed' if len(modes)==2 else 'ordered_only']+=1
        names=sorted({r['provider'] for r in candidates})
        for provider in names:source_counts[provider]+=1
        if evidence is not None:
            evidence[mid]={'scope':'cross_provider_kickoff_candidate_only','date':preview['date'],
                'candidateStart':next(iter(instants)).astimezone(tz).isoformat(),
                'providers':names,'distinctSourceIds':len({(r['provider'],r['id']) for r in candidates}),
                'checkedAt':max(stamp(r['checkedAt']) for r in candidates).isoformat(),
                'kickoffVerified':False,'confirmedResult':False,'upstreamIndependenceVerified':False}
    result={'scope':'retained_same_day_independent_source_review_only','eligibleTargets':len(previews),
            'reasons':dict(sorted(reasons.items())),'candidateProviderCounts':dict(sorted(source_counts.items())),
            'automaticCorrections':0,'confirmedResultsAdded':0,'requestsAttempted':0}
    if include_reversed:
        result['scope']='retained_same_day_ordered_and_reversed_review_only'
        result['candidateOrientationCounts']=dict(sorted(orientations.items()))
    return result

def corroboration_gap_review(rows,valid_games,previews,baseline_evidence):
    """Diagnose why no ordered corroboration was found. No fuzzy binding or promotion."""
    providers={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'}
    tz=dt.timezone(dt.timedelta(hours=7))
    by_id=collections.defaultdict(list);by_date=collections.defaultdict(list)
    for row in rows:
        by_id[row['id']].append(row);by_date[row.get('date')].append(row)
    reasons=collections.Counter();provider_counts=collections.Counter()
    for mid,p in previews.items():
        if mid in baseline_evidence:continue
        target=by_id[mid][0];day=p['date']
        others=[r for r in by_date[day] if isinstance(r.get('provider'),str) and r['provider'] in providers and r['provider']!=target.get('provider') and r['id']!=mid and r.get('source')!=target.get('source')]
        for name in {r['provider'] for r in others}:provider_counts[name]+=1
        # All stages use exact strings. Names alone are diagnostic, not identity proof.
        names=[r for r in others if (r.get('a'),r.get('b')) in ((target.get('a'),target.get('b')),(target.get('b'),target.get('a')))]
        category=[r for r in names if all(r.get(k)==target.get(k) for k in ('gender','discipline'))]
        competition=[r for r in category if r.get('competition')==target.get('competition')]
        finals=[r for r in competition if final_score(r) is not None]
        games=[r for r in finals if valid_games(r)]
        def admissible(r):
            t=stamp(r.get('start'));checked=stamp(r.get('checkedAt'))
            return (isinstance(r.get('source'),str) and r['source'].startswith('https://') and
                    not any(r.get(k) for k in ('sourceConflicts','supplemental','periodScoreConflict')) and
                    t is not None and checked is not None and checked>=t and t.astimezone(tz).date().isoformat()==day)
        eligible=[r for r in games if admissible(r)]
        if not others:reason='no_other_provider_same_date'
        elif not names:reason='no_exact_participant_names'
        elif not category:reason='category_mismatch_or_missing'
        elif not competition:reason='competition_label_mismatch_or_missing'
        elif not finals:reason='no_valid_final'
        elif not games:reason='no_valid_game_series'
        elif not eligible:reason='source_or_time_evidence_unconfirmed'
        else:reason='further_identity_result_or_kickoff_review'
        reasons[reason]+=1
    return {'scope':'unresolved_ordered_corroboration_gap_review_only','targets':len(previews)-len(set(previews)&set(baseline_evidence)),
            'reasons':dict(sorted(reasons.items())),'sameDateProviderPresence':dict(sorted(provider_counts.items())),
            'requestsAttempted':0,'automaticCorrections':0,'confirmedResultsAdded':0}

def category_recovery_review(rows,valid_games,previews,baseline_evidence):
    """Identify missing-category review candidates without filling a category.
    
    Known contradictory category values are blockers. An exact match of names,
    competition, final scores and kickoff is still not a verified identity.
    """
    providers={'Scores24','Betapilive','AiScore','SportsAPI','Badminton API','BWF import'}
    tz=dt.timezone(dt.timedelta(hours=7))
    by_id=collections.defaultdict(list);by_date=collections.defaultdict(list)
    for row in rows:
        by_id[row['id']].append(row);by_date[row.get('date')].append(row)
    reasons=collections.Counter();dates=collections.Counter();provider_counts=collections.Counter()
    def missing(v):return v is None or isinstance(v,str) and v.strip().lower() in ('','unknown','unconfirmed')
    def aligned(r,t):
        f=final_score(r)
        if f is None or not valid_games(r):return None
        g=tuple(tuple(map(int,s)) for s in r['periodScores'])
        if (r.get('a'),r.get('b'))==(t['a'],t['b']):return f,g
        if (r.get('a'),r.get('b'))==(t['b'],t['a']):return (f[0][::-1],3-f[1]),g[::-1]
        return None
    for mid,p in previews.items():
        if mid in baseline_evidence:continue
        batch=by_id[mid];t=batch[0];day=p['date']
        others=[r for r in by_date[day] if isinstance(r.get('provider'),str) and r['provider'] in providers and r['provider']!=t.get('provider') and r['id']!=mid and r.get('source')!=t.get('source')]
        if not others:
            dates[day]+=1
            continue
        names=[r for r in others if (r.get('a'),r.get('b')) in ((t.get('a'),t.get('b')),(t.get('b'),t.get('a')))]
        if not names or any(all(r.get(k)==t.get(k) for k in ('gender','discipline')) for r in names):continue
        # Same population as the category blocker in corroboration_gap_review.
        for provider in {r['provider'] for r in names}:provider_counts[provider]+=1
        if (t.get('gender'),t.get('discipline')) not in {('men','singles'),('women','singles'),('men','doubles'),('women','doubles'),('mixed','doubles')}:
            reasons['target_category_unconfirmed']+=1;continue
        if any(any(not missing(r.get(k)) and r.get(k)!=t.get(k) for k in ('gender','discipline')) for r in names):
            reasons['known_category_conflict']+=1;continue
        compatible=[r for r in names if all(missing(r.get(k)) or r.get(k)==t.get(k) for k in ('gender','discipline')) and any(missing(r.get(k)) for k in ('gender','discipline'))]
        same_comp=[r for r in compatible if r.get('competition')==t.get('competition')]
        if not same_comp:
            reasons['competition_not_exact']+=1;continue
        target_result=((tuple(p['score']),p['winner']),tuple(tuple(s) for s in p['periodScores']))
        starts={stamp(r.get('start')) for r in batch}
        def admissible(r):
            start=stamp(r.get('start'));checked=stamp(r.get('checkedAt'))
            return (isinstance(r.get('source'),str) and r['source'].startswith('https://') and
                    start is not None and checked is not None and checked>=start and start.astimezone(tz).date().isoformat()==day and start in starts and
                    not any(r.get(k) for k in ('sourceConflicts','supplemental','periodScoreConflict')))
        if any(conflict_fields(by_id[r['id']]) or any(not admissible(x) or aligned(x,t)!=target_result or x.get('competition')!=t.get('competition') for x in by_id[r['id']]) for r in same_comp):
            reasons['result_identity_or_time_unconfirmed']+=1;continue
        if len({stamp(r['start']) for r in same_comp})!=1:
            reasons['kickoff_conflict']+=1;continue
        reasons['missing_category_review_candidate']+=1
    return {'scope':'unresolved_category_and_date_recovery_review_only','categoryTargets':sum(reasons.values()),
            'categoryReasons':dict(sorted(reasons.items())),'categoryProviderPresence':dict(sorted(provider_counts.items())),
            'noOtherProviderTargetsByDate':dict(sorted(dates.items())),'noOtherProviderTargets':sum(dates.values()),
            'requestsAttempted':0,'automaticCorrections':0,'confirmedResultsAdded':0}

def select(rows):
    """Return one existing representative and review reason per ID.

    Ambiguous cross-date observations must not become verified results or
    rank evidence. Preserve the valid final as representative when present,
    but quarantine disputed identity, without claiming to correct the date.
    """
    grouped=collections.defaultdict(list)
    for row in rows:grouped[row['id']].append(row)
    output={};counts=collections.Counter()
    for mid,batch in grouped.items():
        # Stable sorting even when date, provider timestamps tie.
        def key(r):
            t=stamp(r.get('checkedAt'))
            return (t is not None,t or dt.datetime.min.replace(tzinfo=dt.timezone.utc),str(r.get('date','')),str(r.get('start','')),str(r.get('provider','')),str(r.get('source','')))
        latest=max(batch,key=key)
        if len(batch)==1:
            output[mid]=copy.deepcopy(latest);continue
        dates={str(r.get('date','')) for r in batch}
        fields=conflict_fields(batch)
        compatible=not fields
        finals=[r for r in batch if final_score(r) is not None]
        best=max(finals,key=key) if finals else latest
        result=copy.deepcopy(best)
        if not compatible or any(r.get('sourceConflicts') for r in batch):
            reason='cross_date_identity_conflict' if len(dates)>1 else 'same_id_identity_conflict'
            result['sourceConflicts']=True
            result['historyIdentityReview']=reason
            result['historyConflictFields']=fields
            # No quote/rank transfer across mismatched identities.
            result['prices']=[None,None];result.pop('priceInfo',None)
            counts[reason]+=1
        elif len({final_score(r) for r in finals})>1:
            result['sourceConflicts']=True
            result['historyIdentityReview']='contradictory_final'
            result['prices']=[None,None];result.pop('priceInfo',None)
            counts['contradictory_final']+=1
        else:
            if finals and best is not latest:counts['retained_final_over_newer_observation']+=1
            # Only compatible observations can contribute context. Keep the
            # selected final's scores and time; don't copy newer price data.
            result['sourceContexts']=[copy.deepcopy(c) for r in batch for c in (r.get('sourceContexts') or [])]
        output[mid]=result
    return output,dict(sorted(counts.items()))
def self_test():
    a=dict(id='one',provider='Scores24',source='https://example.invalid/match',date='2026-12-08',start='2026-12-08T10:00:00+07:00',checkedAt='2026-12-08T12:00:00+07:00',aId='1',bId='2',gender='men',discipline='singles',status='completed',winner=1,score=['2','0'],prices=[1.5,2.5])
    b=dict(a,status='scheduled',winner=None,score=[None,None],checkedAt='2026-12-08T13:00:00+07:00')
    before=copy.deepcopy([a,b])
    out,counts=select([a,b])
    assert out['one']['status']=='completed' and counts=={'retained_final_over_newer_observation':1}
    assert [a,b]==before
    c=dict(b,date='2026-12-09',start='2026-12-09T10:00:00+07:00',status='cancelled')
    out,counts=select([a,c])
    assert out['one']['status']=='completed' and out['one']['sourceConflicts'] and out['one']['prices']==[None,None]
    assert counts=={'cross_date_identity_conflict':1}
    out,counts=select([a,dict(a,score=['0','2'],winner=2,checkedAt=b['checkedAt'])])
    assert out['one']['sourceConflicts'] and counts=={'contradictory_final':1}
    assert select([a,dict(a,aId='3')])[1]=={'same_id_identity_conflict':1}
    assert select([a])[1]=={}
    assert select([a,c])[0]==select([c,a])[0]
    d=conflict_diagnostics([a,c,dict(a,id='two'),dict(a,id='two',gender='women',sourceConflicts=True)])
    assert d['groups']==2 and d['groupsWithCompletedObservation']==2 and d['groupsWithValidFinal']==2
    assert d['fieldCounts']=={'date':1,'start':1,'gender':1,'existingConflict':1}
    assert d['fieldPatterns']=={'date+start':1,'gender+existingConflict':1}
    assert select([a,c])[0]['one']['historyConflictFields']==['date','start']
    assert conflict_diagnostics([a,b])['groups']==0
    equivalent=dict(a,start='2026-12-08T03:00:00Z')
    later=dict(a,start='2026-12-08T10:05:00+07:00')
    def k(x,y):return kickoff_review([x,y])
    assert k(a,equivalent)['reasons']=={'equivalent_timestamp_representation':1}
    assert k(a,equivalent)['timeDifferenceBuckets']=={'zero':1}
    assert k(a,later)['reasons']=={'different_instants_same_date':1}
    assert k(a,later)['timeDifferenceBuckets']=={'up_to_5_min':1}
    assert k(a,c)['reasons']=={'different_bangkok_dates':1}
    assert k(a,dict(later,aId='other'))['reasons']=={'additional_identity_conflict':1}
    assert k(a,dict(later,start='2026-12-08T10:05:00'))['reasons']=={'timestamp_unconfirmed':1}
    assert k(a,dict(later,date='2026-12-09'))['reasons']=={'bangkok_date_mismatch':1}
    assert k(a,later)['validFinalByReason']=={'different_instants_same_date':1}
    assert k(a,b)['groups']==0
    full=dict(a,competition='Synthetic Open',a='Synthetic A',b='Synthetic B',periodScores=[[21,21],[17,18]])
    later_full=dict(full,start='2026-12-08T11:00:00+07:00')
    check=lambda row:row.get('periodScores')==[[21,21],[17,18]]
    def recovery(x,y):return result_recovery_review([x,y],check)
    assert recovery(full,later_full)['reasons']=={'same_day_consistent_final_candidate':1}
    assert recovery(full,later_full)['candidateGameEvidence']=={'consistent_valid_game_series_candidate':1}
    assert recovery(full,dict(later_full,status='cancelled'))['reasons']=={'terminal_status_conflict':1}
    assert recovery(full,dict(later_full,score=['0','2'],winner=2))['reasons']=={'contradictory_final':1}
    assert recovery(full,dict(later_full,a='Different'))['reasons']=={'identity_unconfirmed':1}
    assert recovery(full,dict(later_full,periodScoreConflict=True))['reasons']=={'existing_conflict':1}
    assert recovery(full,dict(later_full,score=[None,None]))['reasons']=={'unvalidated_completed_observation':1}
    assert recovery(full,dict(later_full,date='2026-12-09',start='2026-12-09T11:00:00+07:00'))['reasons']=={'cross_day_consistent_final_candidate':1}
    preview={}
    result_recovery_review([full,later_full],check,preview)
    assert preview['one']['score']==[2,0] and preview['one']['periodScores']==[[21,21],[17,18]]
    assert preview['one']['confirmedResult'] is False and preview['one']['kickoffVerified'] is False
    assert preview['one']['date']==a['date']
    for other in (dict(later_full,date='2026-12-09',start='2026-12-09T11:00:00+07:00'),dict(later_full,start='2026-12-08T11:00:00'),dict(later_full,checkedAt='bad')):
        isolated={}
        result_recovery_review([full,other],check,isolated)
        assert not isolated
    ext=dict(full,id='external',provider='AiScore',source='https://example.invalid/independent')
    def independent(*others):
        return independent_kickoff_review([full,later_full,*others],check,preview)
    assert independent()['reasons']=={'no_independent_exact_candidate':1}
    assert independent(ext)['reasons']=={'independent_exact_kickoff_candidate':1}
    assert independent(ext)['candidateProviderCounts']=={'AiScore':1}
    assert independent(dict(ext,start='2026-12-08T10:30:00+07:00'))['reasons']=={'independent_kickoff_not_observed_in_target':1}
    assert independent(dict(ext,b='Other'))['reasons']=={'no_independent_exact_candidate':1}
    assert independent(ext,dict(ext,status='scheduled'))['reasons']=={'independent_observations_conflict':1}
    assert independent(ext,dict(ext,id='another',start=later_full['start']))['reasons']=={'independent_kickoffs_conflict':1}
    assert independent(ext)['confirmedResultsAdded']==0
    evidence={}
    independent_kickoff_review([full,later_full,ext],check,preview,evidence)
    assert evidence['one']['candidateStart']==full['start']
    assert evidence['one']['providers']==['AiScore'] and evidence['one']['distinctSourceIds']==1
    assert evidence['one']['kickoffVerified'] is False and evidence['one']['confirmedResult'] is False and evidence['one']['upstreamIndependenceVerified'] is False
    assert 'external' not in str(evidence['one']) and 'example.invalid' not in str(evidence['one'])
    rejected={}
    independent_kickoff_review([full,later_full,dict(ext,start='2026-12-08T10:30:00+07:00')],check,preview,rejected)
    assert not rejected
    rev=dict(ext,a=full['b'],b=full['a'],aId=ext['bId'],bId=ext['aId'],score=['0','2'],winner=2,periodScores=[[17,18],[21,21]])
    check_both=lambda row:row.get('periodScores') in ([[21,21],[17,18]],[[17,18],[21,21]])
    def expanded(*others):
        return independent_kickoff_review([full,later_full,*others],check_both,preview,include_reversed=True)
    assert independent_kickoff_review([full,later_full,rev],check_both,preview)['reasons']=={'no_independent_exact_candidate':1}
    assert expanded(rev)['reasons']=={'independent_exact_kickoff_candidate':1}
    assert expanded(rev)['candidateOrientationCounts']=={'reversed_only':1}
    assert expanded(ext,dict(rev,id='reverse2'))['candidateOrientationCounts']=={'mixed':1}
    assert expanded(dict(rev,score=['2','0'],winner=1))['reasons']=={'independent_observations_conflict':1}
    assert expanded(ext,dict(rev,id='reverse2',start=later_full['start']))['reasons']=={'independent_kickoffs_conflict':1}
    assert expanded(dict(rev,b='Other'))['reasons']=={'no_independent_exact_candidate':1}
    assert expanded(rev)['confirmedResultsAdded']==0
    def gap(*others):
        return corroboration_gap_review([full,later_full,*others],check_both,preview,{})
    assert gap()['reasons']=={'no_other_provider_same_date':1}
    assert gap(dict(ext,a='Other'))['reasons']=={'no_exact_participant_names':1}
    assert gap(dict(ext,gender='women'))['reasons']=={'category_mismatch_or_missing':1}
    assert gap(dict(ext,competition='Different'))['reasons']=={'competition_label_mismatch_or_missing':1}
    assert gap(dict(ext,status='scheduled'))['reasons']=={'no_valid_final':1}
    assert gap(dict(ext,periodScores=None))['reasons']=={'no_valid_game_series':1}
    assert gap(dict(ext,checkedAt='bad'))['reasons']=={'source_or_time_evidence_unconfirmed':1}
    assert gap(rev)['reasons']=={'further_identity_result_or_kickoff_review':1}
    assert gap(rev)['sameDateProviderPresence']=={'AiScore':1}
    assert corroboration_gap_review([full,later_full,ext],check_both,preview,evidence)['targets']==0
    def cat(*others):
        return category_recovery_review([full,later_full,*others],check_both,preview,{})
    assert cat()['noOtherProviderTargetsByDate']=={full['date']:1}
    assert cat(dict(ext,gender='women'))['categoryReasons']=={'known_category_conflict':1}
    assert cat(dict(ext,gender=None))['categoryReasons']=={'missing_category_review_candidate':1}
    assert cat(dict(rev,discipline='unknown'))['categoryReasons']=={'missing_category_review_candidate':1}
    assert cat(dict(ext,gender=None,competition='Other'))['categoryReasons']=={'competition_not_exact':1}
    assert cat(dict(ext,gender=None,checkedAt='bad'))['categoryReasons']=={'result_identity_or_time_unconfirmed':1}
    assert cat(dict(ext,gender=None),dict(ext,id='another',gender='women'))['categoryReasons']=={'known_category_conflict':1}
    assert cat(dict(ext,gender=None),dict(ext,id='another',gender=None,start=later_full['start']))['categoryReasons']=={'kickoff_conflict':1}
    assert cat(ext)['categoryTargets']==0
    assert cat(dict(ext,gender=None))['confirmedResultsAdded']==0
    print('PASS: same-ID final retention, cross-date quarantine, contradictory finals, no archive mutation')
if __name__=='__main__':self_test()
