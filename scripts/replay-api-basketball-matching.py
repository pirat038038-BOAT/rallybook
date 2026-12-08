"""Replay retained source fixtures with the current matching rules; no API calls or writes."""
import pathlib,runpy,json,argparse,subprocess,copy,re,hashlib
from collections import Counter
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'));I=B['I'];M=B['M'];P=B['P']
def baseline_resolver(ref):
    if not re.fullmatch(r'[0-9a-f]{40}',ref):raise ValueError('baseline must be an exact commit SHA')
    path='scripts/api-sports-extra-import.py'
    code=subprocess.check_output(['git','show',ref+':'+path],cwd=ROOT,text=True)
    env={'__file__':str(ROOT/path),'__name__':'basketball_replay_baseline'}
    exec(compile(code,str(ROOT/path),'exec'),env)
    return env['resolve_games']
def fingerprint(rows):
    # Stable across JSON key ordering, intentionally sensitive to row order
    # and content. Not a freshness or completeness guarantee.
    return hashlib.sha256(json.dumps(rows,ensure_ascii=True,sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()

def replay(day,baseline=None):
    d=ROOT/'dist'
    src,ss=P['read_input'](M['read'],d/'basketball-api'/(day+'.json.gz'),day,'matches')
    can,cs=P['read_input'](M['read'],d/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
    if ss!='ok' or cs!='ok' or src.get('provider')!='API-Basketball' or src.get('sourceOnly') is not True:return {'date':day,'sourceStatus':ss,'canonicalStatus':cs}
    source=[]
    for r in src['matches']:
        source.append({'id':r['sourceMatchId'],'home':r['a'],'away':r['b'],'homeId':r.get('aId'),'awayId':r.get('bId'),'league':r['competition'],'leagueId':r['leagueId'],'season':r.get('season'),'country':r.get('country'),'kickoff_utc':r['start'],'status':r.get('sourceStatus'),'reportedTotal':r.get('score') if r.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']})
    _,links,reasons=I['resolve_games'](copy.deepcopy(source),copy.deepcopy(can['matches']),'basketball')
    prior={r['sourceMatchId']:r['canonicalId'] for r in src['matches'] if r.get('canonicalId')}
    new={sid:r['id'] for sid,r in links.items()}
    result={'date':day,'sourceRows':len(source),'canonicalRows':len(can['matches']),'previousSnapshotMatched':len(prior),'replayedMatched':len(new),'added':len(new.keys()-prior.keys()),'lost':len(prior.keys()-new.keys()),'changed':sum(new[sid]!=prior[sid] for sid in prior.keys()&new.keys()),'modes':dict(Counter(r['_movioddsMappingMode'] for r in links.values())),'newSourceIds':sorted(new.keys()-prior.keys())}
    # A code regression compares identical inputs; different snapshot
    # contents across runs are data drift, not automatically a regression.
    result['inputEvidence']={'sourceSha256':fingerprint(src['matches']),'canonicalSha256':fingerprint(can['matches']),'normalizedSourceSha256':fingerprint(source),'sourceCheckedAt':src.get('checkedAt'),'canonicalCheckedAt':can.get('checkedAt'),'sourceLifecycle':dict(Counter(str(r.get('status') or 'unknown') for r in source)),'canonicalLifecycle':dict(Counter(str(r.get('status') or 'unknown') for r in can['matches']))}
    by_id={r['sourceMatchId']:r for r in src['matches']}
    canonical_by_id={}
    for row in can['matches']:canonical_by_id.setdefault(row.get('id'),[]).append(row)
    def loss_evidence(sid,target):
        r=by_id[sid];candidates=canonical_by_id.get(target,[])
        return {'sourceId':sid,'priorCanonicalId':target,'sourceStatus':r.get('sourceStatus'),'sourceScore':r.get('score'),'sourceStart':r.get('start'),'resolverReason':reasons.get(sid) or 'no_explicit_resolver_reason','canonicalCount':len(candidates),'canonicalCandidates':[{k:c.get(k) for k in ('id','status','score','start','competition','gender','sourceConflicts')} for c in candidates[:3]]}
    result['snapshotLossEvidence']=[loss_evidence(sid,prior[sid]) for sid in sorted(prior.keys()-new.keys())[:50]]
    result['snapshotLossAudit']=snapshot_loss_audit(prior,new,src['matches'],can['matches'],reasons)
    result['retainedRefreshPriority']=retained_refresh_priority(day,src.get('checkedAt'),prior,new,src['matches'],can['matches'])
    # Reuse the same replayed links and inputs, never sum overlapping audits.
    review=runpy.run_path(str(ROOT/'scripts/review-api-basketball-international.py'))
    ncaa=review['ncaa_review'](src['matches'],can['matches'],day,links,limit=0)['lifecycleAudit']
    result['unifiedRefreshEvidence']=unified_refresh_evidence(day,result['retainedRefreshPriority'],ncaa,src['matches'])
    # Separate coverage by lifecycle; a live-state mismatch must not
    # be hidden by a high scheduled-fixture match rate.
    result['coverageByLifecycle']=coverage_breakdown(source,new,lambda row:str(row.get('status') or 'unknown'))
    result['coverageByGroup']=coverage_breakdown(source,new,lambda row:{'116':'NCAA Men','423':'NCAA Women'}.get(row.get('leagueId'),'International'))
    result['coverageByCountry']=coverage_breakdown(source,new,lambda row:row.get('country') or 'unknown')
    # Independently measure archived market completeness on eligible
    # canonical schedules, not on the fixture-identity coverage denominator.
    odds,os=P['read_input'](M['read'],d/'odds-history'/'basketball'/(day+'.json.gz'),day,'records')
    cutoff=P['instant'](src.get('checkedAt'))
    result['archivedMarketCoverage']={'reviewOnly':True,'inputStatus':os,'cutoff':src.get('checkedAt'),'basis':'retained_canonical_schedules_at_source_cutoff'}
    if os=='ok' and cutoff:
        result['archivedMarketCoverage'].update(archive_coverage(can['matches'],odds['records'],day,cutoff,new))
    elif not cutoff:result['archivedMarketCoverage']['cutoffStatus']='unavailable'
    result['sourceResultCoverage']=source_result_coverage(src['matches'])
    result['canonicalResultCompleteness']=B['result_completeness'](can['matches'],day)
    receipts,receipt_status=B['read_recovery_receipts'](d,day)
    result['crossRunIntegrity']=B['audit_recovery_receipts'](receipts,receipt_status,can['matches'],B['dt'].datetime.now(B['dt'].timezone.utc))
    result['matchedResultFieldAudit']=matched_result_field_audit(src['matches'],links)
    queue_state,queue_status=B['read_conflict_state'](d,day)
    queue=queue_state.get('entries',{})
    result['conflictQueue']=B['conflict_queue_summary'](queue,queue_status)
    result['conflictResolutionHistory']={'status':queue_status,'receiptCount':len(queue_state.get('resolutions',[])) if queue_status in ('ok','missing') else None,'reviewOnly':True}
    result['conflictRecheck']=B['conflict_recheck_report'](queue,queue_status,src,can['matches'],B['dt'].datetime.now(B['dt'].timezone.utc))
    result['retainedResultRecoveryPreview']=B['recover_retained_results'](copy.deepcopy(can),src,B['dt'].datetime.now(B['dt'].timezone.utc),set(queue)) if queue_status in ('ok','missing') else {'status':'conflict_queue_unavailable','changedFixtures':0,'changes':[]}
    scopes={}
    for r in source:
        key=(r.get('country') or 'unknown',r.get('leagueId') or '',r.get('league') or 'unknown')
        entry=scopes.setdefault(key,{'source':0,'matched':0})
        entry['source']+=1;entry['matched']+=int(r['id'] in new)
    result['unmatchedScopes']=[{'country':k[0],'leagueId':k[1],'league':k[2],**v,'unmatched':v['source']-v['matched']} for k,v in sorted(scopes.items(),key=lambda item:(-(item[1]['source']-item[1]['matched']),item[0])) if v['source']>v['matched']][:20]
    if baseline:
        _,old_links,_=baseline(copy.deepcopy(source),copy.deepcopy(can['matches']),'basketball')
        old={sid:(r['id'],r.get('_movioddsReversed')) for sid,r in old_links.items()}
        current={sid:(r['id'],r.get('_movioddsReversed')) for sid,r in links.items()}
        lost=sorted(old.keys()-current.keys());changed=sorted(sid for sid in old.keys()&current.keys() if old[sid]!=current[sid])
        result['controlledComparison']={'before':len(old),'after':len(current),'added':len(current.keys()-old.keys()),'lost':len(lost),'changedIdentityOrOrientation':len(changed),'lostSourceIds':lost,'changedSourceIds':changed}
        result['controlledComparison']['addedSourceIds']=sorted(current.keys()-old.keys())
        result['controlledComparison']['lostEvidence']=[loss_evidence(sid,old[sid][0]) for sid in lost[:50]]
        result['controlledComparison']['changedEvidence']=[{'sourceId':sid,'beforeCanonicalId':old[sid][0],'afterCanonicalId':current[sid][0],'beforeReversed':old[sid][1],'afterReversed':current[sid][1]} for sid in changed[:50]]

    return result
def snapshot_loss_audit(prior,current,source_rows,canonical_rows,reasons):
    """Review all lost retained links; never re-enable a stale identity.
    Lifecycle divergence is an observed condition, not proof of causation.
    """
    source_by_id={};canonical_by_id={}
    for row in source_rows:source_by_id.setdefault(row.get('sourceMatchId'),[]).append(row)
    for row in canonical_rows:canonical_by_id.setdefault(row.get('id'),[]).append(row)
    counts=Counter();pairs=Counter();scopes={}
    lost=sorted(prior.keys()-current.keys())
    live={'Q1','Q2','Q3','Q4','HT','OT','BT','LIVE'}
    for sid in lost:
        sr=source_by_id.get(sid,[]);cr=canonical_by_id.get(prior[sid],[])
        source=sr[0] if len(sr)==1 else {};canonical=cr[0] if len(cr)==1 else {}
        ss=str(source.get('sourceStatus') or 'unknown');cs=str(canonical.get('status') or 'unknown')
        pairs[(ss,cs)]+=1
        if len(sr)!=1:why='source_missing_or_duplicate'
        elif not cr:why='canonical_missing'
        elif len(cr)!=1:why='canonical_duplicate'
        elif canonical.get('sourceConflicts'):why='canonical_conflict'
        elif ss=='NS' and cs=='completed':why='scheduled_source_completed_canonical'
        elif ss in live and cs=='completed':why='live_source_completed_canonical'
        elif ss in ('FT','AOT') and cs in ('scheduled','live'):why='final_source_nonfinal_canonical'
        elif (ss=='NS' and cs=='live') or (ss in live and cs=='scheduled'):why='scheduled_live_divergence'
        elif ss in ('CANC','POST') or cs in ('cancelled','canceled','postponed'):why='cancelled_or_postponed_review'
        elif reasons.get(sid):why='explicit_resolver_rejection'
        else:why='other_unresolved'
        counts[why]+=1
        group={'116':'NCAA Men','423':'NCAA Women'}.get(source.get('leagueId'),'International' if source else 'unknown')
        scopes.setdefault(group,Counter())[why]+=1
    return {'reviewOnly':True,'basis':'all_prior_links_missing_in_current_replay','lostLinks':len(lost),
            'counts':dict(sorted(counts.items())),
            'lifecyclePairs':[{'sourceStatus':a,'canonicalStatus':b,'count':n} for (a,b),n in sorted(pairs.items())],
            'byGroup':{k:dict(sorted(v.items())) for k,v in sorted(scopes.items())},
            'countsReconciled':sum(counts.values())==sum(pairs.values())==len(lost)}

def retained_refresh_priority(day,checked_at,prior,current,source_rows,canonical_rows):
    """Review stale scheduled observations against independently completed fixtures.
    No network calls, no identity approvals and no guarantee of provider coverage.
    """
    stamp=P['instant'](checked_at)
    src={};can={}
    for row in source_rows:src.setdefault(row.get('sourceMatchId'),[]).append(row)
    for row in canonical_rows:can.setdefault(row.get('id'),[]).append(row)
    target_counts=Counter(prior.values())
    counts=Counter();groups=Counter();ids=[]
    lost=sorted(prior.keys()-current.keys())
    for sid in lost:
        sr=src.get(sid,[]);cr=can.get(prior[sid],[])
        if len(sr)!=1 or len(cr)!=1 or target_counts[prior[sid]]!=1:
            counts['ambiguous_or_missing_identity']+=1;continue
        f=sr[0];c=cr[0]
        if f.get('sourceStatus')!='NS' or c.get('status')!='completed':
            counts['other_lifecycle']+=1;continue
        if c.get('sourceConflicts') or c.get('date')!=day or B['F']['final'](c) is None:
            counts['canonical_final_or_scope_unverified']+=1;continue
        a=P['instant'](f.get('start'));b=P['instant'](c.get('start'))
        if not a or not b or a!=b:
            counts['kickoff_missing_or_mismatch']+=1;continue
        if not stamp:
            counts['observation_time_unverified']+=1;continue
        if stamp>=a:
            counts['observed_at_or_after_kickoff_review']+=1;continue
        counts['pre_kickoff_snapshot_refresh_candidate']+=1
        groups[{'116':'NCAA Men','423':'NCAA Women'}.get(f.get('leagueId'),'International')]+=1
        ids.append(sid)
    return {'reviewOnly':True,'date':day,'snapshotCheckedAt':checked_at,
            'lostLinks':len(lost),'counts':dict(sorted(counts.items())),
            'refreshCandidateCount':len(ids),'candidateSourceIds':ids,
            'candidateGroups':dict(sorted(groups.items())),
            'suggestedScope':{'endpoint':'games','date':day} if ids else None,
            'countsReconciled':sum(counts.values())==len(lost) and sum(groups.values())==len(ids)}

def unified_refresh_evidence(day,retained,ncaa,source_rows):
    """Deduplicate independently reported review candidates on the same day.
    Priority is review-only, not permission to link or spend quota.
    Reject the whole report if either input audit is inconsistent.
    """
    def invalid(reason):
        return {'date':day,'reviewOnly':True,'countsReconciled':False,'reason':reason,
                'refreshCandidateCount':0,'candidateSourceIds':[],'suggestedScope':None}
    if not all(isinstance(a,dict) and a.get('reviewOnly') is True and a.get('countsReconciled') is True for a in (retained,ncaa)) or retained.get('date')!=day:
        return invalid('unreconciled_input')
    prior=retained.get('candidateSourceIds');college=ncaa.get('preKickoffPriorityIds')
    if not all(isinstance(ids,list) and all(isinstance(i,str) and re.fullmatch(r'[1-9][0-9]*',i) for i in ids) and len(set(ids))==len(ids) for ids in (prior,college)):
        return invalid('invalid_candidate_ids')
    if len(prior)!=retained.get('refreshCandidateCount') or len(college)!=ncaa.get('preKickoffPriorityCount'):
        return invalid('candidate_count_mismatch')
    rows={}
    for row in source_rows:
        if isinstance(row,dict):rows.setdefault(row.get('sourceMatchId'),[]).append(row)
    a,b=set(prior),set(college)
    groups=Counter()
    for sid in a|b:
        entries=rows.get(sid,[])
        if len(entries)!=1:return invalid('missing_or_duplicate_source')
        f=entries[0];start=P['instant'](f.get('start'));observed=P['instant'](f.get('checkedAt'))
        if f.get('date')!=day or f.get('provider')!='API-Basketball' or f.get('sourceStatus')!='NS' or not start or not observed or not observed<start or start.astimezone(B['TZ']).date().isoformat()!=day:
            return invalid('invalid_source_scope_or_observation')
        lid=f.get('leagueId')
        if sid in b and lid not in ('116','423'):return invalid('invalid_ncaa_scope')
        groups[{'116':'NCAA Men','423':'NCAA Women'}.get(lid,'International')]+=1
    ids=sorted(a|b)
    return {'date':day,'reviewOnly':True,'countsReconciled':True,
        'retainedOnly':len(a-b),'ncaaOnly':len(b-a),'overlap':len(a&b),
        'retainedCandidateCount':len(a),'ncaaPriorityCount':len(b),
        'refreshCandidateCount':len(ids),'candidateSourceIds':ids,
        'candidateGroups':dict(sorted(groups.items())),
        'suggestedScope':{'endpoint':'games','date':day} if ids else None}

def budgeted_refresh_preview(replays,slots):
    """Rank date-level refresh candidates within a hypothetical request cap.
    A date is one proposed games scope, not a guarantee of one billed call.
    Exclude ambiguous cross-date source IDs and never execute any request.
    """
    if type(slots) is not int or not 0<=slots<=3:raise ValueError('preview slots must be 0..3')
    dates=Counter(r.get('date') for r in replays)
    scopes={};excluded=Counter()
    for r in replays:
        day=r.get('date');q=r.get('retainedRefreshPriority')
        if dates[day]!=1:
            excluded['duplicate_date_report']+=1;continue
        if not isinstance(q,dict) or q.get('countsReconciled') is not True or q.get('reviewOnly') is not True:
            excluded['missing_or_unreconciled_audit']+=1;continue
        ids=q.get('candidateSourceIds')
        if not isinstance(day,str) or not isinstance(ids,list) or any(not isinstance(i,str) or not re.fullmatch(r'[1-9][0-9]*',i) for i in ids) or len(set(ids))!=len(ids) or q.get('refreshCandidateCount')!=len(ids) or q.get('date')!=day:
            excluded['invalid_candidate_scope']+=1;continue
        if not ids:continue
        if q.get('suggestedScope')!={'endpoint':'games','date':day}:
            excluded['invalid_candidate_scope']+=1;continue
        scopes[day]=ids
    seen=Counter(i for ids in scopes.values() for i in ids)
    ambiguous=sorted(i for i,n in seen.items() if n>1)
    entries=[]
    for day,ids in scopes.items():
        unique=sorted(i for i in ids if seen[i]==1)
        if unique:entries.append({'date':day,'endpoint':'games','candidateCount':len(unique),'sourceIds':unique})
    entries.sort(key=lambda e:(e['candidateCount'],e['date']),reverse=True)
    selected=entries[:slots];deferred=entries[slots:]
    return {'reviewOnly':True,'hypotheticalDateSlots':slots,'selected':selected,'deferred':deferred,
            'selectedCandidateCount':sum(e['candidateCount'] for e in selected),
            'deferredCandidateCount':sum(e['candidateCount'] for e in deferred),
            'crossDateAmbiguousSourceIds':ambiguous,'excludedReports':dict(sorted(excluded.items())),
            'quotaVerified':False,'requestsExecuted':0}

def coverage_breakdown(source,links,group):
    totals={}
    for row in source:
        k=group(row)
        e=totals.setdefault(k,{'source':0,'matched':0})
        e['source']+=1;e['matched']+=int(row['id'] in links)
    return {k:{**e,'unmatched':e['source']-e['matched'],'coveragePct':round(100*e['matched']/e['source'],2)} for k,e in sorted(totals.items())}

def matched_result_field_audit(source,links):
    """Compare retained source fields with resolved canonical finals.
    Keep orientation explicit; never change scores or fill missing fields.
    """
    counts=Counter();groups={};examples=[]
    for f in source:
        if f.get('sourceStatus') not in ('FT','AOT'):continue
        group={'116':'NCAA Men','423':'NCAA Women'}.get(f.get('leagueId'),'International')
        c=groups.setdefault(group,Counter())
        sid=f.get('sourceMatchId');row=links.get(sid)
        total=f.get('score');periods=f.get('periodScores')
        reason=None
        if not row:reason='unmatched_final'
        elif row.get('status')!='completed':reason='canonical_not_completed'
        elif f.get('status')!='completed' or f.get('scoreBasis')!='provider_reported' or not isinstance(total,list) or len(total)!=2 or not all(type(v) is int and 0<=v<10000 for v in total) or total[0]==total[1]:reason='source_total_unverified'
        elif type(row.get('_movioddsReversed')) is not bool:reason='orientation_unverified'
        else:
            if row['_movioddsReversed']:
                total=total[::-1]
                if isinstance(periods,list):periods=periods[::-1]
            final=B['F']['final'](row)
            if final is None:reason='canonical_final_unverified'
            elif final!=total:reason='canonical_final_score_mismatch'
            else:
                halves=B['G']['half_scores'](f['sourceStatus'],total,periods)
                if halves is None:reason='source_periods_unverified'
                elif row.get('periodScoreConflict') or row.get('halfScoreConflict'):reason='canonical_field_conflict'
                else:
                    existing=B['F']['periods'](row,final)
                    prior=row.get('halfScores')
                    if existing is not None and existing!=periods:
                        # NCAA men can be represented by two regulation halves
                        # in ESPN and four provider slots in API-Basketball.
                        # Validate ESPN's actual feed, event, status and OT
                        # evidence via the existing format-aware helper. Never
                        # compare the two arrays as if they were quarters.
                        probe=copy.deepcopy(row)
                        probe['halfScores']=None
                        context=I['basketball_espn_ncaa_context'](row)
                        if group=='NCAA Men' and context and context[0]=='men' and B['F']['espn_regulation_halves'](probe) and probe.get('halfScoreBasis')=='reported_halves':
                            if probe['halfScores']!=halves:reason='canonical_halves_disagree'
                            elif prior in (None,[],[[],[]]):reason='missing_halves_review'
                            elif prior!=halves:reason='canonical_halves_disagree'
                            else:reason='consistent_halves_different_period_format'
                        elif len(existing[0])!=len(periods[0]):reason='period_format_review'
                        else:reason='canonical_periods_disagree'
                    elif existing is None:
                        partial=row.get('periodScores') or [[],[]]
                        compatible=isinstance(partial,list) and len(partial)==2 and all(isinstance(a,list) and len(a)<=len(b) and all(B['F']['points'](x)==y for x,y in zip(a,b)) for a,b in zip(partial,periods))
                        reason='missing_or_partial_periods_review' if compatible and prior in (None,[],[[],[]],halves) else 'canonical_field_conflict'
                    elif prior in (None,[],[[],[]]):reason='missing_halves_review'
                    elif prior!=halves:reason='canonical_halves_disagree'
                    else:reason='consistent_periods_and_halves'
        c[reason]+=1;counts[reason]+=1
        if reason in ('missing_or_partial_periods_review','missing_halves_review','canonical_periods_disagree','canonical_halves_disagree','canonical_field_conflict','period_format_review'):
            examples.append({'sourceId':sid,'canonicalId':row.get('id'),'group':group,'reason':reason,'competition':f.get('competition'),'teams':[f.get('a'),f.get('b')],'start':f.get('start')})
    return {'reviewOnly':True,'counts':dict(counts),'byGroup':{k:dict(v) for k,v in sorted(groups.items())},'examples':sorted(examples,key=lambda e:(e['reason'],str(e['sourceId'])))[:60]}

def source_result_coverage(rows):
    """Count retained provider fields, not official result verification.
    NCAA provider period slots may encode halves; never label these as
    verified regulation quarter scores.
    """
    totals={}
    for r in rows:
        if r.get('sourceStatus') not in ('FT','AOT'):continue
        group={'116':'NCAA Men','423':'NCAA Women'}.get(r.get('leagueId'),'International')
        e=totals.setdefault(group,{'finalStatusRows':0,'validFinalTotal':0,'providerReportedTotal':0,'derivedPeriodTotal':0,'consistentProviderPeriods':0,'verifiedHalfFields':0})
        e['finalStatusRows']+=1
        total=r.get('score')
        if r.get('status')!='completed' or not isinstance(total,list) or len(total)!=2 or not all(type(v) is int and 0<=v<10000 for v in total) or total[0]==total[1]:continue
        basis=r.get('scoreBasis')
        if basis not in ('provider_reported','complete_period_sum'):continue
        halves=B['G']['half_scores'](r['sourceStatus'],total,r.get('periodScores'))
        if basis=='complete_period_sum' and halves is None:continue
        e['validFinalTotal']+=1
        e['providerReportedTotal']+=int(basis=='provider_reported')
        e['derivedPeriodTotal']+=int(basis=='complete_period_sum')
        if halves is not None:
            e['consistentProviderPeriods']+=1
            # Legacy retained NCAA men's snapshots may contain a
            # quarter-derived label. Never count that as verified evidence.
            e['verifiedHalfFields']+=int(group!='NCAA Men' and r.get('halfScoreBasis')=='verified_quarter_sum' and r.get('halfScores')==halves)
    return {group:{**counts,'coveragePct':{k:round(100*v/counts['finalStatusRows'],2) for k,v in counts.items() if k!='finalStatusRows'}} for group,counts in sorted(totals.items())}

def archive_evidence_audit(rows,records,day,cutoff,graded):
    """Explain gaps without relaxing market validation or importing quotes.
    Counts are archive-record counts, except distinct fixture/market counts.
    Use disjoint first-failure categories for each eligible record.
    """
    fixtures=P['upcoming'](rows,day,cutoff)
    reasons=Counter();by_market={m:Counter() for m in P['EXPECTED']}
    groups={}
    fixture_reasons={}
    for q in records:
        if not isinstance(q,dict):reasons['malformed_record']+=1;continue
        mid=q.get('matchId')
        if type(mid) not in (str,int) or mid not in fixtures:reasons['outside_eligible_fixtures']+=1;continue
        market=q.get('market')
        if not isinstance(market,str) or market not in P['EXPECTED']:reasons['unsupported_market']+=1;continue
        c=by_market[market];r=fixtures[mid]
        if any(not isinstance(q.get(k),str) for k in ('market','selection','phase')) or any(q.get(k) is not None and not isinstance(q.get(k),str) for k in ('stage','observationBasis')) or (q.get('sourceMatchId') is not None and type(q.get('sourceMatchId')) not in (str,int)):
            why='malformed_fields'
        elif q.get('selection') not in P['EXPECTED'][market] or q.get('period')!='match':
            why='selection_or_period'
        elif q.get('a')!=r['a'] or q.get('b')!=r['b'] or q.get('identityVerified') is False:
            why='identity_mismatch'
        elif q.get('phase') not in ('source_display','current','prematch','pre_match') or q.get('inPlay') is True or str(q.get('stage') or '').strip().lower().replace('-','_').replace(' ','_') in ('live','inplay','in_play','open','opening','close','closing','previous','final'):
            why='non_current_phase'
        else:
            line=q.get('line');unit=q.get('unit')
            if market=='moneyline':line_ok=unit=='winner' and line in (None,'')
            elif market=='oddEven':line_ok=unit in ('points','winner') and line in (None,'')
            else:line_ok=unit=='points' and type(line) in (int,float) and -1000<line<1000 and (market!='totals' or line>=0)
            price=q.get('price');stamp=P['instant'](q.get('checkedAt'));book=q.get('bookmaker');provider=q.get('provider');source=q.get('source')
            if not line_ok:why='invalid_line_or_unit'
            elif type(price) not in (int,float) or not 1<price<100000:why='invalid_price'
            elif not stamp:why='missing_observation_time'
            elif stamp>cutoff:why='after_audit_cutoff'
            elif stamp>=P['instant'](r['start']):why='at_or_after_kickoff'
            elif not isinstance(book,str) or book.strip().casefold() in ('','unknown','not disclosed','not_disclosed','n/a','-','ไม่ระบุ bookmaker'):why='unverified_bookmaker'
            elif not isinstance(provider,str) or not provider.strip() or not isinstance(source,str) or not source.startswith('https://'):why='missing_provenance'
            else:
                why='eligible_observation'
                if market in ('moneyline','oddEven'):line=''
                k=(mid,market,line,provider,book.strip().casefold(),source,stamp,q.get('phase'),q.get('stage'),q.get('sourceMatchId'),q.get('observationBasis'))
                groups.setdefault(k,{}).setdefault(q['selection'],set()).add(price)
        reasons[why]+=1;c[why]+=1
        fixture_reasons.setdefault((mid,market),Counter())[why]+=1
    pair_states={m:Counter() for m in P['EXPECTED']}
    valid_pairs=set()
    for k,legs in groups.items():
        mid,market=k[:2]
        if any(len(v)!=1 for v in legs.values()):state='conflicting_prices'
        elif set(legs)!=P['EXPECTED'][market]:state='incomplete_pair'
        else:state='complete_pair';valid_pairs.add((mid,market))
        pair_states[market][state]+=1
    expected={(mid,m) for mid,v in graded.items() for m,g in v.items() if g in (0,1)}
    # Separate unique fixture gaps from repeated observations of the same
    # match. Historical-only evidence and unknown provenance remain distinct
    # from entirely absent market records.
    fixture_states={market:Counter() for market in P['EXPECTED']}
    provider_groups={market:Counter() for market in P['EXPECTED']}
    for k,legs in groups.items():
        if set(legs)==P['EXPECTED'][k[1]] and all(len(v)==1 for v in legs.values()):
            provider_groups[k[1]][k[3]]+=1
    league_counts={}
    for mid,grades in graded.items():
        row=fixtures[mid]
        scope=(str(row.get('country') or 'unknown'),str(row.get('competition') or 'unknown'))
        counts=league_counts.setdefault(scope,{'fixtures':0,'markets':{m:Counter() for m in P['EXPECTED']}})
        counts['fixtures']+=1
        for market,grade in grades.items():
            observed=fixture_reasons.get((mid,market),{})
            if grade==0:state='complete_fresh'
            elif grade==1:state='complete_stale_or_unconfirmed_age'
            elif not observed:state='no_market_records'
            elif observed.get('eligible_observation'):state='eligible_but_no_complete_pair'
            elif len(observed)==1 and 'non_current_phase' in observed:state='historical_or_non_current_only'
            elif len(observed)==1 and 'unverified_bookmaker' in observed:state='unverified_bookmaker_only'
            elif len(observed)==1 and 'after_audit_cutoff' in observed:state='after_cutoff_only'
            else:state='other_or_mixed_rejections'
            fixture_states[market][state]+=1
            counts['markets'][market][state]+=1
    league_summary=[{'country':scope[0],'competition':scope[1],'eligibleFixtures':v['fixtures'],'markets':{m:dict(c) for m,c in v['markets'].items()}} for scope,v in sorted(league_counts.items(),key=lambda p:(-p[1]['fixtures'],p[0]))]
    gap_breakdown={'marketFixtureStates':{m:dict(c) for m,c in fixture_states.items()},'completeObservationGroupsByProvider':{m:dict(c) for m,c in provider_groups.items()},'leagueCount':len(league_summary),'leagueExamples':league_summary[:25],'fixtureCountsReconciled':all(sum(c.values())==len(graded) for c in fixture_states.values())}

    return {'reviewOnly':True,'fixtureGapBreakdown':gap_breakdown,'recordReasons':dict(reasons),'marketRecordReasons':{m:dict(v) for m,v in by_market.items()},'observationGroupStates':{m:dict(v) for m,v in pair_states.items()},'completeFixtureMarketCount':len(valid_pairs),'validatorAgreement':valid_pairs==expected,'recordCountReconciled':sum(reasons.values())==len(records)}

def archive_coverage(rows,records,day,cutoff,links):
    """Read-only complete paired market evidence using the existing validator.
    A source timestamp is an audit cutoff, not evidence of the current time
    or a historical reconstruction of the canonical board.
    """
    graded=P['grades'](rows,records,day,cutoff)
    targets=set(links.values())
    matched={mid:v for mid,v in graded.items() if mid in targets}
    def summarize(group):
        n=len(group)
        return {'eligibleFixtures':n,'markets':{market:{**counts,'complete':counts['fresh']+counts['stale'],'completePct':round(100*(counts['fresh']+counts['stale'])/n,2) if n else None,'freshPct':round(100*counts['fresh']/n,2) if n else None} for market,counts in P['summarize'](group).items()}}
    return {'archiveRecords':len(records),'archiveSha256':fingerprint(records),'canonicalUpcoming':summarize(graded),'matchedUpcoming':summarize(matched),'evidenceAudit':archive_evidence_audit(rows,records,day,cutoff,graded)}

def self_test():
    source=[{'id':'a','status':'FT'},{'id':'b','status':'NS'},{'id':'c','status':'NS'},{'id':'d'}]
    links={'a':'canon-a','b':'canon-b'}
    result=coverage_breakdown(source,links,lambda r:r.get('status') or 'unknown')
    assert result=={'FT':{'source':1,'matched':1,'unmatched':0,'coveragePct':100.0},'NS':{'source':2,'matched':1,'unmatched':1,'coveragePct':50.0},'unknown':{'source':1,'matched':0,'unmatched':1,'coveragePct':0.0}}
    assert coverage_breakdown([],{},lambda r:'all')=={}
    assert fingerprint([{'a':1,'b':2}])==fingerprint([{'b':2,'a':1}])
    assert fingerprint([{'a':1}])!=fingerprint([{'a':2}])
    day='2026-12-05';cutoff=P['instant'](day+'T08:00:00+07:00')
    row={'id':'match','a':'Alpha','b':'Beta','date':day,'start':day+'T10:00:00+07:00','status':'scheduled'}
    base={'matchId':'match','a':'Alpha','b':'Beta','market':'moneyline','period':'match','unit':'winner','line':None,'phase':'prematch','checkedAt':day+'T07:30:00+07:00','price':1.9,'provider':'test','bookmaker':'Test Book','source':'https://example.com/test','observationBasis':'market_polled_at'}
    paired=[{**base,'selection':side} for side in ('A','B')]
    audit=archive_coverage([row],paired,day,cutoff,{'source':'match'})
    assert audit['canonicalUpcoming']['markets']['moneyline']['completePct']==100.0
    assert audit['matchedUpcoming']['markets']['moneyline']['freshPct']==100.0
    assert audit['canonicalUpcoming']['markets']['handicap']['missing']==1
    assert archive_coverage([row],paired[:1],day,cutoff,{})['canonicalUpcoming']['markets']['moneyline']['completePct']==0.0
    assert archive_coverage([row],paired,day,cutoff,{})['matchedUpcoming']['markets']['moneyline']['completePct'] is None
    assert archive_coverage([row],[{**q,'checkedAt':day+'T09:00:00+07:00'} for q in paired],day,cutoff,{})['canonicalUpcoming']['markets']['moneyline']['completePct']==0.0
    assert archive_coverage([{**row,'status':'completed'}],paired,day,cutoff,{})['canonicalUpcoming']['eligibleFixtures']==0
    assert archive_coverage([row,row],paired,day,cutoff,{})['canonicalUpcoming']['eligibleFixtures']==0
    evidence=audit['evidenceAudit']
    assert evidence['validatorAgreement'] and evidence['recordCountReconciled']
    assert evidence['recordReasons']=={'eligible_observation':2}
    assert evidence['observationGroupStates']['moneyline']=={'complete_pair':1}
    mixed=paired[:1]+[{**paired[1],'bookmaker':'Unknown'},{**paired[1],'checkedAt':day+'T09:00:00+07:00'},{**paired[1],'market':'other'},{**paired[1],'matchId':'outside'},None]
    diag=archive_coverage([row],mixed,day,cutoff,{})['evidenceAudit']
    assert diag['validatorAgreement'] and diag['recordCountReconciled']
    assert diag['recordReasons']=={'eligible_observation':1,'unverified_bookmaker':1,'after_audit_cutoff':1,'unsupported_market':1,'outside_eligible_fixtures':1,'malformed_record':1}
    assert diag['observationGroupStates']['moneyline']=={'incomplete_pair':1}
    conflict=archive_coverage([row],paired+[{**paired[0],'price':2.1}],day,cutoff,{})['evidenceAudit']
    assert conflict['validatorAgreement'] and conflict['observationGroupStates']['moneyline']=={'conflicting_prices':1}
    gaps=evidence['fixtureGapBreakdown']
    assert gaps['fixtureCountsReconciled']
    assert gaps['marketFixtureStates']['moneyline']=={'complete_fresh':1}
    assert gaps['marketFixtureStates']['totals']=={'no_market_records':1}
    assert gaps['completeObservationGroupsByProvider']['moneyline']=={'test':1}
    assert diag['fixtureGapBreakdown']['marketFixtureStates']['moneyline']=={'eligible_but_no_complete_pair':1}
    assert archive_coverage([row],[{**q,'bookmaker':'Unknown'} for q in paired],day,cutoff,{})['evidenceAudit']['fixtureGapBreakdown']['marketFixtureStates']['moneyline']=={'unverified_bookmaker_only':1}
    assert archive_coverage([row],[{**q,'phase':'opening'} for q in paired],day,cutoff,{})['evidenceAudit']['fixtureGapBreakdown']['marketFixtureStates']['moneyline']=={'historical_or_non_current_only':1}
    assert archive_coverage([row],[{**q,'checkedAt':day+'T09:00:00+07:00'} for q in paired],day,cutoff,{})['evidenceAudit']['fixtureGapBreakdown']['marketFixtureStates']['moneyline']=={'after_cutoff_only':1}
    print('PASS fixture market gap breakdown: disjoint reasons, provider groups and league denominators')
    print('PASS archive evidence audit: first-failure reasons and independent pair reconciliation')
    print('PASS archived market coverage: paired evidence, cutoff, denominator and duplicate guards')
    good={'leagueId':'116','sourceStatus':'FT','status':'completed','score':[80,70],'scoreBasis':'provider_reported','periodScores':[[0,40,0,40],[0,35,0,35]],'halfScores':[[40,35],[40,35]],'halfScoreBasis':'verified_quarter_sum'}
    fields=source_result_coverage([good,{**good,'periodScores':None},{**good,'score':[70,70]},{**good,'sourceStatus':'NS'}])['NCAA Men']
    assert fields['finalStatusRows']==3 and fields['validFinalTotal']==2 and fields['consistentProviderPeriods']==1 and fields['verifiedHalfFields']==0
    assert source_result_coverage([{**good,'scoreBasis':'complete_period_sum','periodScores':None}])['NCAA Men']['validFinalTotal']==0
    assert source_result_coverage([{**good,'leagueId':'423'}])['NCAA Women']['verifiedHalfFields']==1
    assert source_result_coverage([{**good,'leagueId':'116','halfScoreBasis':None,'halfScores':None}])['NCAA Men']['verifiedHalfFields']==0
    print('PASS retained result coverage: final validation, consistent provider slots and NCAA format exclusion')
    matched_good={**good,'sourceMatchId':'1','competition':'NCAA','a':'Alpha','b':'Beta','start':day+'T01:00:00Z'}
    final_row={'id':'canonical','status':'completed','winner':1,'score':['80','70'],'periodScores':[['0','40','0','40'],['0','35','0','35']],'halfScores':[[40,35],[40,35]],'_movioddsReversed':False}
    audit_fields=lambda f,r:matched_result_field_audit([f],{'1':r} if r else {})['counts']
    assert audit_fields(matched_good,final_row)=={'consistent_periods_and_halves':1}
    assert audit_fields(matched_good,None)=={'unmatched_final':1}
    assert audit_fields(matched_good,{**final_row,'halfScores':None})=={'missing_halves_review':1}
    assert audit_fields(matched_good,{**final_row,'periodScores':None,'halfScores':None})=={'missing_or_partial_periods_review':1}
    assert audit_fields(matched_good,{**final_row,'halfScoreConflict':True})=={'canonical_field_conflict':1}
    assert audit_fields(matched_good,{**final_row,'score':['70','80'],'winner':2,'periodScores':final_row['periodScores'][::-1],'halfScores':[[35,40],[35,40]],'_movioddsReversed':True})=={'consistent_periods_and_halves':1}
    assert audit_fields(matched_good,{**final_row,'halfScores':[[35,40],[45,30]]})=={'canonical_halves_disagree':1}
    assert audit_fields(matched_good,{**final_row,'winner':None})=={'canonical_final_unverified':1}
    assert audit_fields(matched_good,{**final_row,'winner':2})=={'canonical_final_unverified':1}
    assert audit_fields(matched_good,{**final_row,'score':['81','70']})=={'canonical_final_score_mismatch':1}
    espn_url='https://www.espn.com/mens-college-basketball/game/_/gameId/123'
    espn_context={'provider':'ESPN','leagueSlug':'mens-college-basketball','leagueName':"NCAA Men's Basketball",'feed':'basketball/mens-college-basketball','seasonYear':2027,'tableKey':'ESPN|basketball/mens-college-basketball|2027','teamIds':['11','12'],'source':espn_url}
    two_halves={**final_row,'id':'espn-basketball-123','provider':'ESPN','source':espn_url,'checkedAt':day+'T08:00:00+07:00','statusDetail':'Final','aId':'11','bId':'12','gender':'men','country':'USA','competition':"NCAA Men's Basketball",'sourceContexts':[espn_context],'periodScores':[['40','40'],['35','35']]}
    assert audit_fields(matched_good,two_halves)=={'consistent_halves_different_period_format':1}
    assert audit_fields(matched_good,{**two_halves,'halfScores':None})=={'missing_halves_review':1}
    assert audit_fields(matched_good,{**two_halves,'periodScores':[['41','39'],['35','35']]})=={'canonical_halves_disagree':1}
    assert audit_fields(matched_good,{**two_halves,'sourceContexts':[]})=={'period_format_review':1}
    assert audit_fields(matched_good,{**two_halves,'statusDetail':'Final/OT'})=={'period_format_review':1}
    print('PASS result audit: validated winner and format-aware NCAA halves')
    print('PASS matched result field audit: orientation, missing fields and conflicts')


    old_links={str(i):'c'+str(i) for i in range(60)}
    src=[{'sourceMatchId':str(i),'sourceStatus':'NS','leagueId':'116'} for i in range(60)]
    canon=[{'id':'c'+str(i),'status':'completed'} for i in range(59)]
    loss=snapshot_loss_audit(old_links,{'0':'c0'},src,canon,{})
    assert loss['lostLinks']==59 and loss['countsReconciled']
    assert loss['counts']=={'canonical_missing':1,'scheduled_source_completed_canonical':58}
    assert loss['byGroup']['NCAA Men']==loss['counts']
    assert snapshot_loss_audit({'1':'c1'},{},src,canon+[canon[1]],{})['counts']=={'canonical_duplicate':1}
    assert snapshot_loss_audit({'1':'c1'},{},src,[{**canon[1],'sourceConflicts':['test']}],{})['counts']=={'canonical_conflict':1}
    assert snapshot_loss_audit({'1':'c1'},{},[{**src[1],'sourceStatus':'FT'}],[{**canon[1],'status':'scheduled'}],{})['counts']=={'final_source_nonfinal_canonical':1}
    assert snapshot_loss_audit({'1':'c1'},{},src,[{**canon[1],'status':'scheduled'}],{'1':'test'})['counts']=={'explicit_resolver_rejection':1}
    assert snapshot_loss_audit({}, {}, [], [], {})['countsReconciled']
    print('PASS snapshot loss audit: full denominator, lifecycle and conflict isolation')
    f={'sourceMatchId':'10','sourceStatus':'NS','leagueId':'116','start':day+'T03:00:00Z'}
    c={'id':'c10','date':day,'status':'completed','score':['80','70'],'winner':1,'start':day+'T10:00:00+07:00'}
    old={'10':'c10'}
    checked=day+'T02:00:00Z'
    priority=lambda fs,cs,stamp=checked,prior=old,current={}:retained_refresh_priority(day,stamp,prior,current,fs,cs)
    q=priority([f],[c])
    assert q['countsReconciled'] and q['refreshCandidateCount']==1 and q['candidateGroups']=={'NCAA Men':1}
    assert q['suggestedScope']=={'endpoint':'games','date':day}
    assert priority([f],[c],day+'T03:00:00Z')['counts']=={'observed_at_or_after_kickoff_review':1}
    assert priority([f],[c],None)['counts']=={'observation_time_unverified':1}
    assert priority([f],[{**c,'start':day+'T03:01:00Z'}])['counts']=={'kickoff_missing_or_mismatch':1}
    assert priority([f],[{**c,'winner':2}])['counts']=={'canonical_final_or_scope_unverified':1}
    assert priority([f],[{**c,'sourceConflicts':['test']}])['refreshCandidateCount']==0
    assert priority([f],[c,c])['counts']=={'ambiguous_or_missing_identity':1}
    assert priority([f],[c],prior={'10':'c10','11':'c10'})['refreshCandidateCount']==0
    assert priority([f],[c],current=old)['suggestedScope'] is None
    print('PASS retained refresh priority: timestamp, exact kickoff, unique target and valid final')

    def candidate_report(day,ids):
        return {'date':day,'retainedRefreshPriority':{'date':day,'countsReconciled':True,'reviewOnly':True,'candidateSourceIds':ids,'refreshCandidateCount':len(ids),'suggestedScope':{'endpoint':'games','date':day}}}
    reports=[candidate_report('2026-12-05',['1','2','3']),candidate_report('2026-12-06',['4','5']),candidate_report('2026-12-07',['6','7'])]
    preview=budgeted_refresh_preview(reports,1)
    assert preview['selected'][0]['date']=='2026-12-05' and preview['selectedCandidateCount']==3 and preview['deferredCandidateCount']==4
    assert budgeted_refresh_preview(reports,2)['selected'][1]['date']=='2026-12-07'
    assert budgeted_refresh_preview(reports,0)['selected']==[]
    assert preview['requestsExecuted']==0 and preview['quotaVerified'] is False
    overlap=budgeted_refresh_preview([reports[0],candidate_report('2026-12-06',['3','4'])],3)
    assert overlap['crossDateAmbiguousSourceIds']==['3'] and overlap['selectedCandidateCount']==3
    assert budgeted_refresh_preview([reports[0],reports[0]],1)['selected']==[]
    assert budgeted_refresh_preview([candidate_report('2026-12-05',['1','1'])],1)['selected']==[]
    assert budgeted_refresh_preview([{'date':'2026-12-05'}],1)['excludedReports']=={'missing_or_unreconciled_audit':1}
    print('PASS budgeted refresh preview: cap, deterministic ranking and cross-date ambiguity')
    day='2026-12-06'
    base={'date':day,'provider':'API-Basketball','sourceStatus':'NS','start':day+'T10:00:00+07:00','checkedAt':day+'T09:00:00+07:00'}
    union_rows=[{**base,'sourceMatchId':i,'leagueId':lid} for i,lid in [('1','116'),('2','56'),('3','423')]]
    retained=candidate_report(day,['1','2'])['retainedRefreshPriority']
    college={'reviewOnly':True,'countsReconciled':True,'preKickoffPriorityIds':['1','3'],'preKickoffPriorityCount':2}
    u=unified_refresh_evidence(day,retained,college,union_rows)
    assert u['countsReconciled'] and u['refreshCandidateCount']==3 and u['overlap']==u['retainedOnly']==u['ncaaOnly']==1
    assert u['candidateGroups']=={'International':1,'NCAA Men':1,'NCAA Women':1}
    assert budgeted_refresh_preview([{'date':day,'retainedRefreshPriority':u}],1)['selectedCandidateCount']==3
    assert not unified_refresh_evidence(day,retained,college,union_rows+[union_rows[0]])['countsReconciled']
    assert not unified_refresh_evidence(day,retained,{**college,'preKickoffPriorityIds':['1','2']},union_rows)['countsReconciled']
    assert not unified_refresh_evidence(day,retained,{**college,'preKickoffPriorityCount':4},union_rows)['countsReconciled']
    assert not unified_refresh_evidence(day,retained,college,[{**union_rows[0],'checkedAt':base['start']},*union_rows[1:]])['countsReconciled']
    print('PASS unified refresh evidence: overlap, source scope, observation and strict reconciliation')

    print('PASS replay coverage breakdown and fingerprints')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline');parser.add_argument('--require-no-regression',action='store_true')
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--refresh-preview-slots',type=int,choices=range(4),default=1,help='Hypothetical date-scope cap; never makes API calls')
    args=parser.parse_args()
    if args.self_test:self_test();raise SystemExit(0)
    baseline=baseline_resolver(args.baseline) if args.baseline else None
    if args.require_no_regression and not baseline:parser.error('baseline required')
    self_test()
    compared=0;regressions=0;reports=[]
    for path in sorted((ROOT/'dist'/'basketball-api').glob('????-??-??.json.gz'))[-3:]:
        result=replay(path.name[:10],baseline)
        reports.append(result)
        print('BASKETBALL_REPLAY '+json.dumps(result,ensure_ascii=True),flush=True)
        comparison=result.get('controlledComparison')
        if comparison:
            compared+=1;regressions+=comparison['lost']+comparison['changedIdentityOrOrientation']
    print('BASKETBALL_REFRESH_PREVIEW '+json.dumps(budgeted_refresh_preview(reports,args.refresh_preview_slots),ensure_ascii=True),flush=True)
    unified=[{'date':r['date'],'retainedRefreshPriority':r.get('unifiedRefreshEvidence')} for r in reports]
    print('BASKETBALL_UNIFIED_REFRESH_PREVIEW '+json.dumps(budgeted_refresh_preview(unified,args.refresh_preview_slots),ensure_ascii=True),flush=True)
    if args.require_no_regression and (not compared or regressions):raise SystemExit('Basketball controlled replay did not preserve previous mappings')
