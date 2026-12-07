"""Offline international basketball matching evidence, not an auto-linker."""
import argparse, pathlib, runpy, json
from collections import Counter, defaultdict
from difflib import SequenceMatcher
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
M=B['M']; P=B['P']; I=B['I']
def key(v):return M['textkey'](v)
def score(v):
    if not isinstance(v,list) or len(v)!=2:return None
    if not all(type(x) is int or isinstance(x,str) and x.isascii() and x.isdecimal() and len(x)<5 for x in v):return None
    a,b=map(int,v)
    return (a,b) if 0<=a<10000 and 0<=b<10000 and a!=b else None
def league_gap_candidates(f,rows,t):
    """Bounded same-country, same-kickoff evidence for manual league review.
    Never infer a league or approve a mapping from team-name similarity.
    """
    source=[key(f.get(k)) for k in ('a','b')]
    country=M['country_key'](f.get('country'))
    if not country or not all(source) or source[0]==source[1]:return []
    result=[]
    for r,u in rows:
        if u!=t or M['country_key'](r.get('country'))!=country:continue
        target=[key(r.get(k)) for k in ('a','b')]
        if not all(target) or target[0]==target[1]:continue
        # Keep both side orientations; no score-based identity inference.
        options=[]
        for reversed_order in (False,True):
            ordered=target[::-1] if reversed_order else target
            ratios=[SequenceMatcher(None,a,b,autojunk=False).ratio() for a,b in zip(source,ordered)]
            prefix=sum(min(len(a),len(b))>=4 and (a.startswith(b) or b.startswith(a)) for a,b in zip(source,ordered))
            exact=sum(a==b for a,b in zip(source,ordered))
            if min(ratios)<0.40 and prefix<2 and exact==0:continue
            if min(ratios)<0.58 and prefix<2 and not (exact and min(ratios)>=0.40):continue
            options.append({'id':r['id'],'competition':r.get('competition'),'teams':[r.get('a'),r.get('b')],'gender':r.get('gender'),'start':r.get('start'),'status':r.get('status'),'score':r.get('score'),'exactTeams':exact,'prefixTeams':prefix,'similarity':round(min(ratios),3),'reversed':reversed_order})
        result.extend(options)
    result.sort(key=lambda x:(-x['exactTeams'],-x['prefixTeams'],-x['similarity'],x['id'],x['reversed']))
    return result

def missing_evidence(f,rows,t,day):
    """Separate missing board coverage from different kickoff and name evidence.
    These are diagnostics, not proof of a missing real-world fixture or a link.
    Country must be explicit; competition aliases must be scoped, not inferred.
    """
    country=M['country_key'](f.get('country'))
    if not country:return {'reason':'source_country_missing'}
    a,b=key(f.get('a')),key(f.get('b'))
    scope=(country,f.get('leagueId'),f.get('competition'))
    labels=I['BASKETBALL_SCOPED_LEAGUES'].get(scope,())
    league=M['league_key'](f.get('competition'),'basketball')
    country_rows=[];league_rows=[];pair_rows=[]
    for r,u in rows:
        if M['country_key'](r.get('country'))!=country:continue
        country_rows.append((r,u))
        x,y=key(r.get('a')),key(r.get('b'))
        if {a,b}=={x,y}:pair_rows.append((r,u))
        normalized={'country':f.get('country'),'league':f.get('competition')}
        if r.get('competition') in labels or I['basketball_country_qualified_league'](normalized,r) or league and league in M['league_keys'](r,'basketball'):
            league_rows.append((r,u))
    near=sorted(pair_rows,key=lambda q:(abs((q[1]-t).total_seconds()),q[0]['id']))
    if near:
        r,u=near[0]
        delta=int((u-t).total_seconds())
        reason='exact_pair_minute_offset_review' if abs(delta)<60 else 'exact_pair_other_kickoff_review'
        return {'reason':reason,'candidateCount':len(near),'nearestSeconds':delta,'candidateId':r['id'],'candidateStart':r.get('start'),'candidateCompetition':r.get('competition'),'countryRows':len(country_rows),'leagueRows':len(league_rows)}
    if not country_rows:reason='no_usable_country_rows'
    elif not league_rows:reason='no_recognized_league_rows'
    elif any(u==t for _,u in league_rows):reason='league_at_kickoff_no_team_identity'
    else:reason='league_present_other_kickoff'
    detail={'reason':reason,'countryRows':len(country_rows),'leagueRows':len(league_rows)}
    if reason in ('no_recognized_league_rows','league_at_kickoff_no_team_identity'):
        hints=league_gap_candidates(f,country_rows,t)
        detail['sameTimeLeagueLabels']=[{'competition':name,'count':n} for name,n in sorted(Counter(str(r.get('competition') or '') for r,u in country_rows if u==t).items(),key=lambda p:(-p[1],p[0]))[:12]]
        detail['nameReviewCandidateCount']=len(hints)
        detail['nameReviewCandidates']=hints[:3]
    return detail

def scoped_alias_pair(f,c):
    """Existing reviewed provider team-ID names only, never fuzzy aliases."""
    scope=(M['country_key'](f.get('country')),f.get('leagueId'),f.get('competition'))
    aliases=I['BASKETBALL_TEAM_ALIASES'].get(scope,{})
    if not aliases or c.get('competition') not in I['BASKETBALL_SCOPED_LEAGUES'].get(scope,()):return False
    if not I['basketball_special_scope']({'season':f.get('season')},c,scope):return False
    teams=c.get('teams')
    if not isinstance(teams,list) or len(teams)!=2:return False
    if c.get('reversed'):teams=teams[::-1]
    changed=False
    for side,target in zip(('a','b'),teams):
        name=key(f.get(side));target=key(target)
        if not name or not target:return False
        if name==target:continue
        tid=f.get(side+'Id')
        alias=aliases.get(tid) if type(tid) is int else None
        if not alias or (name,target)!=(key(alias[0]),key(alias[1])):return False
        changed=True
    return changed

FINAL_REFRESH_PRIORITIES=('exact_pair_refresh_priority','scoped_alias_refresh_priority')

def final_sync_priority(f,c):
    """Read-only queue for independently checking stale canonical finals.
    A priority never authorizes a status change, result or price import.
    """
    if f.get('sourceStatus') not in ('FT','AOT') or c.get('status')!='scheduled':return None
    if f.get('scoreBasis')!='provider_reported' or score(f.get('score')) is None:return 'source_final_unverified'
    country=M['country_key'](f.get('country'))
    if not country or country!=M['country_key'](c.get('country')):return 'country_review'
    scope=(country,f.get('leagueId'),f.get('competition'))
    canonical={'country':c.get('country'),'competition':c.get('competition')}
    source={'country':f.get('country'),'league':f.get('competition'),'leagueId':f.get('leagueId'),'season':f.get('season')}
    explicit=c.get('competition') in I['BASKETBALL_SCOPED_LEAGUES'].get(scope,())
    if explicit and not I['basketball_special_scope'](source,c,scope):return 'scope_conflict_review'
    if not (explicit or I['basketball_country_qualified_league'](source,canonical) or c.get('sameLeague') is True):return 'league_review'
    exact=c.get('exactTeams')==2
    if not exact and not scoped_alias_pair(f,c):return 'team_identity_review'
    if not all(type(f.get(k)) is int and f[k]>0 for k in ('aId','bId')) or f['aId']==f['bId']:return 'source_team_id_review'
    if c.get('score') not in (None,[None,None]):return 'canonical_score_review'
    return 'exact_pair_refresh_priority' if exact else 'scoped_alias_refresh_priority'

def lifecycle_reason(f,c):
    """Explain an unresolved single candidate, without treating it as a link."""
    source_status=f.get('sourceStatus');canonical_status=c.get('status')
    if source_status in ('FT','AOT') and canonical_status=='completed':
        source_score=score(f.get('score')) if f.get('scoreBasis')=='provider_reported' else None
        canonical_score=score(c.get('score'))
        if source_score is None:return 'source_final_score_unverified'
        if canonical_score is None:return 'canonical_final_score_unverified'
        if source_score!=(canonical_score[::-1] if c.get('reversed') else canonical_score):return 'final_score_conflict'
        return 'other_identity_review'
    if source_status in ('FT','AOT') and canonical_status=='scheduled':return 'source_final_canonical_scheduled'
    if source_status=='NS' and canonical_status=='completed':return 'source_scheduled_canonical_final'
    if source_status not in ('FT','AOT','NS'):return 'source_other_lifecycle'
    if canonical_status not in ('completed','scheduled'):return 'canonical_other_lifecycle'
    return 'other_lifecycle_review'

def ncaa_name_review_key(name,gender):
    """Diagnostic only: remove the explicit trailing source women's marker."""
    if gender=='women' and isinstance(name,str) and name.endswith(' W'):name=name[:-2]
    return key(name)

def ncaa_review(src,can,day,links,limit=40):
    """Review unmatched NCAA separately, using verified ESPN gender/season context.
    Name similarity is a review hint only; no changes to the resolver or boards.
    """
    from zoneinfo import ZoneInfo
    tz=ZoneInfo('Asia/Bangkok')
    source=[r for r in src if isinstance(r,dict) and r.get('leagueId') in ('116','423')]
    ids=Counter(r.get('id') for r in can if isinstance(r,dict))
    contexts=defaultdict(list)
    for r in can:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or ids[r['id']]!=1 or r.get('date')!=day:continue
        context=I['basketball_espn_ncaa_context'](r)
        t=M['instant'](r.get('start'))
        names=[key(r.get(k)) for k in ('a','b')]
        if not context or not t or t.astimezone(tz).date().isoformat()!=day or not all(names) or names[0]==names[1]:continue
        team_ids=next(c['teamIds'] for c in r['sourceContexts'] if isinstance(c,dict) and c.get('provider')=='ESPN' and c.get('feed') in ('basketball/mens-college-basketball','basketball/womens-college-basketball'))
        contexts[context].append((r,t,names,team_ids))
    counts=defaultdict(Counter);examples=[]
    weak_counts=Counter();weak_examples=[]
    lifecycle=[]
    occupied={r['id'] for r in links.values() if isinstance(r,dict) and r.get('id')}
    source_ids=Counter(r.get('sourceMatchId') for r in source)
    for f in source:
        lid=f['leagueId'];gender='men' if lid=='116' else 'women';c=counts[gender];c['source']+=1
        sid=f.get('sourceMatchId')
        if sid in links:c['matched']+=1;continue
        scope=('US',lid,'NCAA' if lid=='116' else 'NCAA Women')
        t=M['instant'](f.get('start'));names=[key(f.get(k)) for k in ('a','b')]
        source_team_ids=[f.get(k) for k in ('aId','bId')]
        if not isinstance(sid,str) or not sid or source_ids[sid]!=1 or M['country_key'](f.get('country'))!='US' or f.get('competition')!=scope[2] or not t or t.astimezone(tz).date().isoformat()!=day or not all(names) or names[0]==names[1] or not all(type(v) is int and v>0 for v in source_team_ids) or source_team_ids[0]==source_team_ids[1]:
            c['invalid_source_identity']+=1;continue
        rows=contexts.get((gender,f.get('season')),[])
        if not rows:c['no_verified_espn_scope']+=1;continue
        candidates=[];other_time=[]
        for r,u,team_names,team_ids in rows:
            for reverse in (False,True):
                targets=team_names[::-1] if reverse else team_names
                ordered_ids=team_ids[::-1] if reverse else team_ids
                evidence=[]
                for name,tid,target,eid in zip(names,source_team_ids,targets,ordered_ids):
                    known=I['BASKETBALL_TEAM_ALIASES'].get(scope,{}).get(tid)
                    espn=I['BASKETBALL_ESPN_TEAM_ALIASES'].get(scope,{}).get(tid)
                    if name==target:level='exact'
                    elif known and (name,target)==(key(known[0]),key(known[1])):level='scoped_alias'
                    elif espn and (name,target)==(key(espn[0]),key(espn[1])) and (len(espn)==2 or espn[2]==eid):level='espn_alias'
                    else:level='unverified'
                    evidence.append(level)
                strong=sum(v!='unverified' for v in evidence)
                similarity=round(min(SequenceMatcher(None,a,b,autojunk=False).ratio() for a,b in zip(names,targets)),3)
                if strong!=2 and (u!=t or not strong and similarity<0.65):continue
                total=score(f.get('score')) if f.get('scoreBasis')=='provider_reported' else None
                final=score(r.get('score'))
                same_final=bool(total and final and f.get('sourceStatus') in ('FT','AOT') and r.get('status')=='completed' and total==(final[::-1] if reverse else final))
                item={'id':r['id'],'teams':[r.get('a'),r.get('b')],'espnTeamIds':team_ids,'start':r.get('start'),'status':r.get('status'),'score':r.get('score'),'strongTeams':strong,'teamEvidence':evidence,'similarity':similarity,'sameFinal':same_final,'bothScheduled':f.get('sourceStatus')=='NS' and r.get('status')=='scheduled','reversed':reverse}
                (candidates if u==t else other_time).append(item)
        candidates.sort(key=lambda e:(-e['strongTeams'],-int(e['sameFinal']),-int(e['bothScheduled']),-e['similarity'],e['id'],e['reversed']))
        if candidates:
            top=candidates[0]
            if len(candidates)>1:reason='ambiguous_same_time_review'
            elif top['sameFinal']:reason='unique_final_review'
            elif top['bothScheduled']:reason='unique_scheduled_review'
            else:reason='lifecycle_or_score_review'
        elif other_time:reason='known_pair_other_kickoff_review'
        elif any(u==t for _,u,_,_ in rows):
            reason='same_time_no_team_hint'
            # Keep this separate from established identity evidence. Stripping
            # the women's display suffix or recognizing a school-name prefix
            # is not sufficient to bind a fixture.
            weak=[];raw=[ncaa_name_review_key(f.get(k),gender) for k in ('a','b')]
            for r,u,team_names,team_ids in rows:
                if u!=t:continue
                for reverse in (False,True):
                    targets=team_names[::-1] if reverse else team_names
                    ratios=[SequenceMatcher(None,a,b,autojunk=False).ratio() for a,b in zip(raw,targets)]
                    prefix=sum(min(len(a),len(b))>=4 and (a.startswith(b) or b.startswith(a)) for a,b in zip(raw,targets))
                    if prefix<2 and min(ratios)<0.48:continue
                    if not prefix and min(ratios)<0.58:continue
                    final=score(r.get('score'))
                    total=score(f.get('score')) if f.get('scoreBasis')=='provider_reported' else None
                    equal_final=bool(total and final and f.get('sourceStatus') in ('FT','AOT') and r.get('status')=='completed' and total==(final[::-1] if reverse else final))
                    weak.append({'id':r['id'],'teams':[r.get('a'),r.get('b')],'espnTeamIds':team_ids,'start':r.get('start'),'status':r.get('status'),'score':r.get('score'),'prefixTeams':prefix,'similarity':round(min(ratios),3),'reversed':reverse,'sameFinal':equal_final,'occupied':r['id'] in occupied})
            weak.sort(key=lambda e:(e['occupied'],-int(e['sameFinal']),-e['prefixTeams'],-e['similarity'],e['id'],e['reversed']))
            category='no_weak_hint' if not weak else 'ambiguous_weak_hint' if len(weak)>1 else 'occupied_weak_hint' if weak[0]['occupied'] else 'unique_weak_hint'
            weak_counts[category]+=1
            if weak:weak_examples.append({'gender':gender,'reason':category,'source':{k:f.get(k) for k in ('sourceMatchId','leagueId','season','a','b','aId','bId','start','sourceStatus','score','scoreBasis')},'candidateCount':len(weak),'candidates':weak[:3]})
        else:reason='no_same_time_espn_fixture'
        c[reason]+=1
        if reason=='lifecycle_or_score_review':
            top=candidates[0]
            lifecycle.append({'sourceId':sid,'canonicalId':top['id'],'gender':gender,
                'sourceStatus':f.get('sourceStatus'),'canonicalStatus':top['status'],
                'strongTeams':top['strongTeams'],'occupied':top['id'] in occupied,
                'observedAt':f.get('checkedAt'),'kickoff':f.get('start'),'retainedCanonicalId':f.get('canonicalId'),
                'validFinal':B['F']['final'](next(r for r,_,_,_ in rows if r['id']==top['id'])) is not None})
        if candidates or other_time:
            examples.append({'gender':gender,'reason':reason,'source':{k:f.get(k) for k in ('sourceMatchId','leagueId','season','a','b','aId','bId','start','sourceStatus','score','scoreBasis')},'candidateCount':len(candidates or other_time),'candidates':(candidates or other_time)[:3]})
    priority={'unique_final_review':0,'unique_scheduled_review':1,'known_pair_other_kickoff_review':2,'lifecycle_or_score_review':3,'ambiguous_same_time_review':4}
    examples.sort(key=lambda e:(priority[e['reason']],-e['candidates'][0]['strongTeams'],e['source']['sourceMatchId']))
    lifecycle_audit=ncaa_lifecycle_audit(lifecycle)
    lifecycle_audit['countsReconciled']=lifecycle_audit['countsReconciled'] and lifecycle_audit['total']==sum(c.get('lifecycle_or_score_review',0) for c in counts.values())
    return {'reviewOnly':True,'lifecycleAudit':lifecycle_audit,'verifiedEspnRows':sum(len(v) for v in contexts.values()),'byGender':{k:dict(v) for k,v in sorted(counts.items())},'examples':examples[:limit],
        'weakNameReview':{'reviewOnly':True,'counts':dict(weak_counts),'examples':sorted(weak_examples,key=lambda e:(e['reason']!='unique_weak_hint',not e['candidates'][0]['sameFinal'],-e['candidates'][0]['prefixTeams'],e['source']['sourceMatchId']))[:limit]}}

def ncaa_lifecycle_audit(rows):
    """Reconcile all unique lifecycle-review rows, not only displayed examples.
    Never approve a fixture link or treat a refresh candidate as recovered.
    """
    targets=Counter(r['canonicalId'] for r in rows)
    counts=Counter();groups=defaultdict(Counter);pairs=Counter();ids=[]
    observation=Counter();prior_links=Counter();priority_ids=[]
    for r in rows:
        ss=r['sourceStatus'];cs=r['canonicalStatus']
        if r['occupied'] or targets[r['canonicalId']]!=1:reason='occupied_or_competing_target'
        elif r['strongTeams']!=2:reason='identity_review'
        elif cs=='completed' and not r['validFinal']:reason='canonical_final_unverified'
        elif cs=='completed' and ss=='NS':reason='scheduled_source_refresh_candidate'
        elif cs=='completed' and ss in ('Q1','Q2','Q3','Q4','HT','OT','BT','LIVE'):reason='live_source_refresh_candidate'
        elif ss in ('FT','AOT') and cs in ('scheduled','live'):reason='canonical_refresh_review'
        elif ss in ('FT','AOT') and cs=='completed':reason='final_score_review'
        else:reason='other_lifecycle_review'
        counts[reason]+=1;groups[r['gender']][reason]+=1;pairs[(str(ss or 'unknown'),str(cs or 'unknown'))]+=1
        if reason in ('scheduled_source_refresh_candidate','live_source_refresh_candidate'):
            ids.append(r['sourceId'])
            observed=M['instant'](r.get('observedAt'));kickoff=M['instant'](r.get('kickoff'))
            if not observed or not kickoff:timing='unverified_observation'
            elif observed<kickoff:timing='pre_kickoff_observation'
            else:timing='at_or_after_kickoff_observation'
            observation[timing]+=1
            prior=r.get('retainedCanonicalId')
            if prior==r['canonicalId']:link='same_retained_target'
            elif prior is None:link='no_retained_target'
            else:link='different_retained_target'
            prior_links[link]+=1
            if ss=='NS' and timing=='pre_kickoff_observation' and link!='different_retained_target':
                priority_ids.append(r['sourceId'])
    return {'reviewOnly':True,'total':len(rows),'counts':dict(sorted(counts.items())),
        'byGender':{k:dict(sorted(v.items())) for k,v in sorted(groups.items())},
        'statusPairs':[{'sourceStatus':a,'canonicalStatus':b,'count':n} for (a,b),n in sorted(pairs.items())],
        'sourceRefreshCandidateIds':sorted(ids),'sourceRefreshCandidateCount':len(ids),
        'observationTiming':dict(sorted(observation.items())),'retainedTargetEvidence':dict(sorted(prior_links.items())),
        'preKickoffPriorityIds':sorted(priority_ids),'preKickoffPriorityCount':len(priority_ids),
        'countsReconciled':sum(counts.values())==sum(pairs.values())==len(rows) and sum(observation.values())==sum(prior_links.values())==len(ids)}

def coverage_audit(source,canonical,usable,day,links,reasons):
    """Read-only source coverage by country and league, independent of fuzzy hints.
    Distinguish absent country rows from invalid/conflicting canonical records.
    A gap is a board coverage observation, not proof a fixture does not exist.
    """
    raw=defaultdict(list);clean=defaultdict(list)
    canonical_ids=Counter(r.get('id') for r in canonical if isinstance(r,dict) and isinstance(r.get('id'),str))
    for r in canonical:
        if isinstance(r,dict):raw[M['country_key'](r.get('country'))].append(r)
    for r,t in usable:clean[M['country_key'](r.get('country'))].append((r,t))
    scopes=defaultdict(list)
    for f in source:
        if isinstance(f,dict):
            scopes[(M['country_key'](f.get('country')),str(f.get('leagueId') or ''),str(f.get('competition') or ''))].append(f)
    totals=Counter();result=[]
    for (country,lid,league),fixtures in scopes.items():
        labels=I['BASKETBALL_SCOPED_LEAGUES'].get((country,lid,league),())
        lk=M['league_key'](league,'basketball')
        rows=clean[country] if country else []
        league_rows=[(r,t) for r,t in rows if r.get('competition') in labels or I['basketball_country_qualified_league']({'country':fixtures[0].get('country'),'league':league},r) or lk and lk in M['league_keys'](r,'basketball')]
        times={t for _,t in league_rows}
        counts=Counter();resolver=Counter()
        for f in fixtures:
            sid=f.get('sourceMatchId')
            if sid in links:counts['matched']+=1;continue
            resolver[str(reasons.get(sid) or 'no_explicit_resolver_reason')]+=1
            if not country:kind='missing_source_country'
            elif not raw[country]:kind='country_absent_from_board'
            elif not rows:kind='country_rows_all_unusable'
            elif not league_rows:kind='league_not_recognized'
            elif M['instant'](f.get('start')) not in times:kind='league_kickoff_gap'
            else:kind='league_at_kickoff_unmatched'
            counts[kind]+=1
        totals.update(counts)
        excluded=Counter()
        for r in raw[country] if country else []:
            if r.get('date')!=day:why='different_date'
            elif r.get('sourceConflicts'):why='source_conflict'
            elif not isinstance(r.get('id'),str) or not r['id']:why='invalid_id'
            elif canonical_ids[r['id']]!=1:why='duplicate_id'
            elif not M['instant'](r.get('start')):why='invalid_kickoff'
            elif not key(r.get('a')) or not key(r.get('b')) or key(r.get('a'))==key(r.get('b')):why='invalid_teams'
            else:continue
            excluded[why]+=1
        result.append({'country':country,'leagueId':lid,'league':league,'source':len(fixtures),'matched':counts['matched'],'unmatched':len(fixtures)-counts['matched'],'rawCountryRows':len(raw[country]) if country else 0,'usableCountryRows':len(rows),'recognizedLeagueRows':len(league_rows),'excludedCountryRows':dict(excluded),'counts':dict(counts),'resolverReasons':dict(resolver),'boardLeagueLabels':[{'competition':name,'count':n} for name,n in sorted(Counter(str(r.get('competition') or '') for r,t in rows).items(),key=lambda p:(-p[1],p[0]))[:12]]})
    result.sort(key=lambda e:(-e['unmatched'],e['country'],e['leagueId'],e['league']))
    return {'reviewOnly':True,'counts':dict(totals),'scopeCount':len(result),'scopes':result[:40]}

def review(src,can,day,limit=50):
    source=[r for r in src if isinstance(r,dict) and r.get('leagueId') not in ('116','423')]
    normalized=[{'id':r['sourceMatchId'],'home':r['a'],'away':r['b'],'homeId':r.get('aId'),'awayId':r.get('bId'),'league':r['competition'],'leagueId':r['leagueId'],'season':r.get('season'),'country':r.get('country'),'kickoff_utc':r['start'],'status':r.get('sourceStatus'),'reportedTotal':r.get('score') if r.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']} for r in src if isinstance(r,dict) and all(isinstance(r.get(k),str) and r[k] for k in ('sourceMatchId','a','b','competition','leagueId','start'))]
    _,links,resolver_reasons=I['resolve_games'](normalized,can,'basketball')
    by_time=defaultdict(list); usable=[]
    ids=Counter(r.get('id') for r in can if isinstance(r,dict) and isinstance(r.get('id'),str))
    for r in can:
        if not isinstance(r,dict) or r.get('date')!=day or r.get('sourceConflicts') or not isinstance(r.get('id'),str) or ids[r['id']]!=1:continue
        t=M['instant'](r.get('start'))
        a,b=key(r.get('a')),key(r.get('b'))
        if t and a and b and a!=b:
            by_time[t].append(r);usable.append((r,t))
    counts=Counter(); scopes=defaultdict(Counter);examples=[]
    missing_counts=Counter();missing_scopes=defaultdict(Counter);missing_examples=[]
    gap_review_counts=Counter();gap_review_examples=[]
    lifecycle_counts=Counter();lifecycle_scopes=defaultdict(Counter)
    final_counts=Counter();final_scopes=defaultdict(Counter);final_examples=[]
    occupied={row['id'] for row in links.values()}
    target_sources=defaultdict(set);stale_gap_examples=[]
    source_ids=Counter(r.get('sourceMatchId') for r in source)
    source_pairs=Counter(M['identity'](r.get('a'),r.get('b'),r.get('start')) for r in source)
    for f in source:
        scope=(str(f.get('country') or ''),str(f.get('leagueId') or ''),str(f.get('competition') or ''))
        scopes[scope]['source']+=1
        if f.get('sourceMatchId') in links:
            counts['matched']+=1;scopes[scope]['matched']+=1;continue
        t=M['instant'](f.get('start'));a,b=key(f.get('a')),key(f.get('b'))
        if not t or not a or not b or a==b:counts['invalid_identity']+=1;continue
        country=M['country_key'](f.get('country'));league=M['league_key'](f.get('competition'),'basketball')
        total=score(f.get('score')) if f.get('scoreBasis')=='provider_reported' else None
        candidates=[]
        for r in by_time.get(t,[]):
            x,y=key(r.get('a')),key(r.get('b'))
            same_country=bool(country and country==M['country_key'](r.get('country')))
            same_league=bool(league and league in M['league_keys'](r,'basketball'))
            for reverse,(u,v) in enumerate(((x,y),(y,x))):
                exact=int(a==u)+int(b==v)
                similarity=min(SequenceMatcher(None,a,u,autojunk=False).ratio(),SequenceMatcher(None,b,v,autojunk=False).ratio())
                final=score(r.get('score'))
                same_final=bool(total and final and f.get('sourceStatus') in ('FT','AOT') and r.get('status')=='completed' and total==(final[::-1] if reverse else final))
                scheduled=f.get('sourceStatus')=='NS' and r.get('status')=='scheduled'
                # Score alone is never identity; do not use fuzzy hints outside a
                # known country and league. Exact pairs can expose label mismatch.
                if not (exact==2 or same_country and (exact==1 or same_league and similarity>=0.60)):continue
                candidates.append({'id':r['id'],'teams':[r.get('a'),r.get('b')],'country':r.get('country'),'competition':r.get('competition'),'gender':r.get('gender'),'status':r.get('status'),'score':r.get('score'),'exactTeams':exact,'sameCountry':same_country,'sameLeague':same_league,'sameFinal':same_final,'bothScheduled':scheduled,'similarity':round(similarity,3),'reversed':bool(reverse)})
        candidates.sort(key=lambda c:(-c['exactTeams'],-int(c['sameFinal']),-int(c['sameCountry']),-int(c['sameLeague']),-c['similarity'],c['id'],c['reversed']))
        for candidate in candidates:target_sources[candidate['id']].add(f.get('sourceMatchId'))
        if not candidates:
            kind='no_exact_time_identity_hint'
            detail=missing_evidence(f,usable,t,day)
            missing_counts[detail['reason']]+=1;missing_scopes[scope][detail['reason']]+=1
            evidence={'sourceId':f.get('sourceMatchId'),'leagueId':f.get('leagueId'),'country':f.get('country'),'competition':f.get('competition'),'teams':[f.get('a'),f.get('b')],'start':f.get('start'),**detail}
            if len(missing_examples)<100:missing_examples.append(evidence)
            # Count every gap, not just the first 20 displayed source rows.
            hints=detail.get('nameReviewCandidates',[])
            count=detail.get('nameReviewCandidateCount',0)
            if count:
                for hint in hints:target_sources[hint['id']].add(f.get('sourceMatchId'))
                candidate=hints[0]
                final=score(candidate.get('score'))
                ids=[f.get('aId'),f.get('bId')]
                if not f.get('sourceMatchId') or source_ids[f['sourceMatchId']]!=1 or source_pairs[M['identity'](f.get('a'),f.get('b'),f.get('start'))]!=1 or not all(type(v) is int and v>0 for v in ids) or ids[0]==ids[1]:
                    reason='source_identity_review'
                elif count!=1:reason='ambiguous_name_review'
                elif candidate['id'] in occupied:reason='occupied_candidate_review'
                elif total and final and f.get('sourceStatus') in ('FT','AOT') and candidate.get('status')=='completed' and total==(final[::-1] if candidate['reversed'] else final):
                    reason='matching_final_review'
                elif f.get('sourceStatus')=='NS' and candidate.get('status')=='scheduled' and f.get('score') is None and candidate.get('score') in (None,[None,None]):
                    reason='scheduled_name_review'
                else:reason='lifecycle_or_score_review'
                if reason=='lifecycle_or_score_review' and total and f.get('sourceStatus') in ('FT','AOT') and candidate.get('status')=='scheduled' and candidate.get('score') in (None,[None,None]):
                    stale_gap_examples.append({'sourceId':f.get('sourceMatchId'),'canonicalId':candidate['id'],'country':scope[0],'leagueId':scope[1],'league':scope[2],'teams':[f.get('a'),f.get('b')],'canonicalTeams':candidate['teams'],'canonicalCompetition':candidate['competition'],'start':f.get('start'),'sourceScore':f.get('score'),'sourceTeamIds':ids,'season':f.get('season'),'priority':'unverified_name_refresh_review'})
                gap_review_counts[reason]+=1
                gap_review_examples.append({**evidence,'reviewReason':reason,'sourceTeamIds':ids,'season':f.get('season'),'sourceStatus':f.get('sourceStatus'),'sourceScore':f.get('score'),'scoreBasis':f.get('scoreBasis')})
        elif len(candidates)>1:kind='ambiguous_candidates'
        elif candidates[0]['sameFinal']:kind='unique_final_score_review'
        elif candidates[0]['bothScheduled']:kind='unique_scheduled_review'
        else:
            kind='lifecycle_or_score_review'
            reason=lifecycle_reason(f,candidates[0])
            candidates[0]['lifecycleReason']=reason
            if reason=='source_final_canonical_scheduled':
                sync=final_sync_priority(f,candidates[0])
                if sync in FINAL_REFRESH_PRIORITIES and (not f.get('sourceMatchId') or source_ids[f.get('sourceMatchId')]!=1 or source_pairs[M['identity'](f.get('a'),f.get('b'),f.get('start'))]!=1):
                    sync='duplicate_source_identity_review'
                final_counts[sync]+=1;final_scopes[scope][sync]+=1
                candidates[0]['finalSyncPriority']=sync
                final_examples.append({'priority':sync,'sourceId':f.get('sourceMatchId'),'canonicalId':candidates[0]['id'],'country':scope[0],'leagueId':scope[1],'league':scope[2],'teams':[f.get('a'),f.get('b')],'start':f.get('start')})

            lifecycle_counts[reason]+=1;lifecycle_scopes[scope][reason]+=1
        counts[kind]+=1;scopes[scope][kind]+=1
        if candidates:
            examples.append({'kind':kind,'source':{k:f.get(k) for k in ('sourceMatchId','leagueId','season','country','competition','a','b','aId','bId','start','sourceStatus','score','scoreBasis')},'candidateCount':len(candidates),'candidates':candidates[:3]})
    # Use every retained candidate, including ambiguous lists and name-gap
    # hints, not only the stale-final subset. Occupied targets cannot be
    # refresh priorities for a different source event.
    targets=Counter(e['canonicalId'] for e in final_examples)
    for e in final_examples:
        old=e['priority']
        if old not in FINAL_REFRESH_PRIORITIES:continue
        if e['canonicalId'] in occupied:new='occupied_candidate_review'
        elif targets[e['canonicalId']]!=1 or len(target_sources[e['canonicalId']])!=1:new='competing_source_candidate_review'
        else:continue
        scope=(e['country'],e['leagueId'],e['league'])
        final_counts[old]-=1;final_counts[new]+=1
        final_scopes[scope][old]-=1;final_scopes[scope][new]+=1
        e['priority']=new
    final_counts=+final_counts
    for scope in final_scopes:final_scopes[scope]=+final_scopes[scope]
    downgraded={(e['sourceId'],e['canonicalId']):e['priority'] for e in final_examples}
    for e in examples:
        for c in e['candidates']:
            if 'finalSyncPriority' in c:c['finalSyncPriority']=downgraded[(e['source']['sourceMatchId'],c['id'])]
    priority={'unique_final_score_review':0,'unique_scheduled_review':1,'lifecycle_or_score_review':2,'ambiguous_candidates':3}
    examples.sort(key=lambda e:(priority[e['kind']],-e['candidates'][0]['exactTeams'],e['source']['sourceMatchId'] or ''))
    return {'date':day,'reviewOnly':True,'sourceRows':len(source),'canonicalRows':len(can),'counts':dict(counts),'scopes':[{'country':k[0],'leagueId':k[1],'league':k[2],**v} for k,v in sorted(scopes.items(),key=lambda p:(-(p[1]['source']-p[1]['matched']),p[0]))][:25],'examples':examples[:limit],
        'ncaaReview':ncaa_review(src,can,day,links),
        'coverageAudit':coverage_audit(source,can,usable,day,links,resolver_reasons),
        'staleNameRefreshReview':{'reviewOnly':True,'count':len(stale_gap_examples),'examples':sorted(({**e,'priority':'occupied_candidate_review' if e['canonicalId'] in occupied else 'competing_source_candidate_review' if len(target_sources[e['canonicalId']])!=1 else e['priority']} for e in stale_gap_examples),key=lambda e:(e['priority'],e['sourceId'] or ''))[:50]},
        'finalSyncReview':{'reviewOnly':True,'counts':dict(final_counts),'scopes':[{'country':k[0],'leagueId':k[1],'league':k[2],'count':sum(v.values()),'reasons':dict(v)} for k,v in sorted(final_scopes.items(),key=lambda p:(-sum(p[1][k] for k in FINAL_REFRESH_PRIORITIES),-sum(p[1].values()),p[0]))][:25],
        'examples':sorted(final_examples,key=lambda e:(e['priority'] not in FINAL_REFRESH_PRIORITIES,e['sourceId'] or ''))[:50]},
        'lifecycleEvidence':{'counts':dict(lifecycle_counts),'scopes':[{'country':k[0],'leagueId':k[1],'league':k[2],'count':sum(v.values()),'reasons':dict(v)} for k,v in sorted(lifecycle_scopes.items(),key=lambda p:(-sum(p[1].values()),p[0]))][:25]},
        'leagueGapReview':{'reviewOnly':True,'counts':dict(gap_review_counts),'examples':sorted(gap_review_examples,key=lambda e:({'matching_final_review':0,'scheduled_name_review':1}.get(e['reviewReason'],2),e['sourceId'] or ''))[:50]},
        'missingEvidence':{'counts':dict(missing_counts),'scopes':[{'country':k[0],'leagueId':k[1],'league':k[2],'count':sum(v.values()),'reasons':dict(v)} for k,v in sorted(missing_scopes.items(),key=lambda p:(-sum(p[1].values()),p[0]))][:25],
        'examples':sorted(missing_examples,key=lambda e:(not e['reason'].startswith('exact_pair'),e['sourceId'] or ''))[:20]}}
def self_test():
    day='2026-12-05';start=day+'T08:00:00+07:00'
    f={'sourceMatchId':'1','leagueId':'999','competition':'Source League','season':'2026','country':'France','a':'Alpha','b':'Beta','aId':11,'bId':12,'start':start,'sourceStatus':'FT','score':[80,70],'scoreBasis':'provider_reported'}
    r={'id':'test','date':day,'start':start,'country':'France','competition':'Other League','a':'Beta','b':'Alpha','status':'completed','score':['70','80']}
    x=review([f],[r],day)
    assert x['counts']=={'unique_final_score_review':1} and x['examples'][0]['candidates'][0]['reversed']
    assert review([f],[r,{**r,'id':'test2'}],day)['counts']=={'ambiguous_candidates':1}
    assert review([f],[{**r,'score':[71,80]}],day)['counts']=={'lifecycle_or_score_review':1}
    assert review([f],[{**r,'a':'Unrelated','b':'Unknown'}],day)['counts']=={'no_exact_time_identity_hint':1}
    assert review([f],[{**r,'sourceConflicts':['bad']}],day)['counts']=={'no_exact_time_identity_hint':1}
    assert review([{**f,'leagueId':'116'}],[r],day)['sourceRows']==0
    def reasons(rows):return review([f],rows,day)['missingEvidence']['counts']
    assert reasons([])=={'no_usable_country_rows':1}
    audit=lambda rows:review([f],rows,day)['coverageAudit']
    assert audit([])['counts']=={'country_absent_from_board':1}
    conflict={**r,'sourceConflicts':['bad']}
    assert audit([conflict])['counts']=={'country_rows_all_unusable':1}
    assert audit([conflict])['scopes'][0]['excludedCountryRows']=={'source_conflict':1}
    assert audit([r,r])['scopes'][0]['excludedCountryRows']=={'duplicate_id':2}
    assert audit([r])['counts']=={'league_not_recognized':1}
    eligible={**r,'competition':'France. Source League','a':'Other A','b':'Other B'}
    assert audit([eligible])['counts']=={'league_at_kickoff_unmatched':1}
    assert audit([{**eligible,'start':day+'T09:00:00+07:00'}])['counts']=={'league_kickoff_gap':1}
    assert audit([eligible])['scopes'][0]['recognizedLeagueRows']==1
    assert coverage_audit([f],[r],[(r,M['instant'](start))],day,{'1':r},{})['counts']=={'matched':1}
    assert coverage_audit([f],[r],[(r,M['instant'](start))],day,{}, {'1':'test_veto'})['scopes'][0]['resolverReasons']=={'test_veto':1}
    print('PASS country coverage audit: absent, excluded, league, kickoff, matched and resolver evidence')

    assert reasons([{**r,'country':'Germany','a':'Gamma','b':'Delta'}])=={'no_usable_country_rows':1}
    other={**r,'a':'Gamma','b':'Delta'}
    assert reasons([other])=={'no_recognized_league_rows':1}
    other['competition']='France. Source League'
    assert reasons([other])=={'league_at_kickoff_no_team_identity':1}
    other['start']=day+'T09:00:00+07:00'
    assert reasons([other])=={'league_present_other_kickoff':1}
    assert reasons([{**r,'start':day+'T08:00:30+07:00'}])=={'exact_pair_minute_offset_review':1}
    assert reasons([{**r,'start':day+'T09:00:00+07:00'}])=={'exact_pair_other_kickoff_review':1}
    assert reasons([{**r,'sourceConflicts':['bad']}])=={'no_usable_country_rows':1}
    gap_source={**f,'a':'North City','b':'South Town','aId':111,'bId':222}
    gap_row={**r,'a':'North City Eagles','b':'South Town Bears','competition':'France. Other League'}
    t=M['instant'](start)
    hints=league_gap_candidates(gap_source,[(gap_row,t)],t)
    assert len(hints)==1 and hints[0]['prefixTeams']==2 and hints[0]['reversed'] is False
    assert league_gap_candidates(gap_source,[({**gap_row,'country':'Spain'},t)],t)==[]
    assert league_gap_candidates(gap_source,[(gap_row,M['instant'](day+'T09:00:00+07:00'))],t)==[]
    reversed_gap={**gap_row,'a':gap_row['b'],'b':gap_row['a']}
    assert league_gap_candidates(gap_source,[(reversed_gap,t)],t)[0]['reversed'] is True
    out=review([gap_source],[gap_row],day)
    assert out['counts']=={'no_exact_time_identity_hint':1}
    assert out['missingEvidence']['examples'][0]['nameReviewCandidateCount']==1
    assert out['leagueGapReview']['counts']=={'lifecycle_or_score_review':1}
    corroborated={**gap_row,'score':[80,70]}
    assert review([gap_source],[corroborated],day)['leagueGapReview']['counts']=={'matching_final_review':1}
    assert review([{**gap_source,'aId':None}],[corroborated],day)['leagueGapReview']['counts']=={'source_identity_review':1}
    assert review([gap_source],[corroborated,{**corroborated,'id':'second'}],day)['leagueGapReview']['counts']=={'ambiguous_name_review':1}
    upcoming={**gap_source,'sourceStatus':'NS','score':None,'scoreBasis':None}
    scheduled_gap={**gap_row,'status':'scheduled','score':[None,None]}
    assert review([upcoming],[scheduled_gap],day)['leagueGapReview']['counts']=={'scheduled_name_review':1}

    assert out['missingEvidence']['examples'][0]['sameTimeLeagueLabels']==[{'competition':'France. Other League','count':1}]
    assert review([gap_source],[{**gap_row,'sourceConflicts':['bad']}],day)['missingEvidence']['examples'][0].get('nameReviewCandidateCount',0)==0
    print('PASS league gap evidence: bounded same-country same-time hints, both orientations, no automatic links')

    assert review([f],[{**r,'score':[71,80]}],day)['lifecycleEvidence']['counts']=={'final_score_conflict':1}
    assert review([f],[{**r,'score':[None,None]}],day)['lifecycleEvidence']['counts']=={'canonical_final_score_unverified':1}
    assert review([{**f,'scoreBasis':None}],[r],day)['lifecycleEvidence']['counts']=={'source_final_score_unverified':1}
    assert review([f],[{**r,'status':'scheduled'}],day)['lifecycleEvidence']['counts']=={'source_final_canonical_scheduled':1}
    assert review([{**f,'sourceStatus':'NS'}],[r],day)['lifecycleEvidence']['counts']=={'source_scheduled_canonical_final':1}
    assert review([{**f,'sourceStatus':'Q2'}],[r],day)['lifecycleEvidence']['counts']=={'source_other_lifecycle':1}
    assert review([f],[{**r,'status':'postponed'}],day)['lifecycleEvidence']['counts']=={'canonical_other_lifecycle':1}
    scheduled={**r,'competition':'France. Source League','status':'scheduled','score':[None,None]}
    check=lambda src,rows:review([src],rows,day)['finalSyncReview']['counts']
    assert check(f,[scheduled])=={'exact_pair_refresh_priority':1}
    stale_gap={**gap_row,'status':'scheduled','score':[None,None]}
    stale_report=review([gap_source],[stale_gap],day)['staleNameRefreshReview']
    assert stale_report['count']==1 and stale_report['examples'][0]['priority']=='unverified_name_refresh_review'
    assert review([gap_source],[{**stale_gap,'status':'completed'}],day)['staleNameRefreshReview']['count']==0
    assert review([{**gap_source,'aId':None}],[stale_gap],day)['staleNameRefreshReview']['count']==0
    # A scheduled source with the same canonical candidate is a competing
    # claim even when it is not itself in the stale-final refresh queue.
    competing={**f,'sourceMatchId':'other','a':'Other Team','aId':999,'sourceStatus':'NS','score':None,'scoreBasis':None}
    contested=review([f,competing],[scheduled],day)['finalSyncReview']['counts']
    assert contested=={'competing_source_candidate_review':1},contested

    assert check(f,[{**scheduled,'competition':'Other League'}])=={'league_review':1}
    assert check({**f,'aId':None},[scheduled])=={'source_team_id_review':1}
    assert check({**f,'scoreBasis':None},[scheduled])=={'source_final_unverified':1}
    assert check(f,[{**scheduled,'score':[20,30]}])=={'canonical_score_review':1}
    assert check(f,[{**scheduled,'a':'Other Team'}])=={'team_identity_review':1}
    assert check(f,[scheduled,{**scheduled,'id':'duplicate'}])=={}
    assert check(f,[{**scheduled,'sourceConflicts':['bad']}])=={}
    assert check(f,[r])=={}
    tr={**f,'country':'Turkey','leagueId':'102','competition':'TBL','season':'2026-2027','a':'CO Basket','aId':3191,'b':'Buyukcekmece','bId':1268}
    tr_row={**scheduled,'country':'Turkey','competition':'Turkey. TBL','a':'Cedi Osman BK','b':'Buyukcekmece','gender':'men'}
    assert check(tr,[tr_row])=={'scoped_alias_refresh_priority':1}
    assert check(tr,[{**tr_row,'a':'Buyukcekmece','b':'Cedi Osman BK'}])=={'scoped_alias_refresh_priority':1}
    assert check({**tr,'aId':99999},[tr_row])=={'team_identity_review':1}
    assert check(tr,[{**tr_row,'gender':'women'}])=={'scope_conflict_review':1}
    assert check({**tr,'season':'2025-2026'},[tr_row])=={'scope_conflict_review':1}
    assert check(tr,[{**tr_row,'competition':'Turkey. TB2L'}])=={'league_review':1}
    assert review([tr,tr],[tr_row],day)['finalSyncReview']['counts']=={'duplicate_source_identity_review':2}
    competing={**tr,'sourceMatchId':'2','a':'Cedi Osman BK'}
    assert review([tr,competing],[tr_row],day)['finalSyncReview']['counts']=={'competing_source_candidate_review':2}
    print('PASS scoped alias final refresh review: exact known team IDs, reversed orientation, duplicate and competing source vetoes')
    nc={**f,'country':'USA','leagueId':'116','competition':'NCAA','season':'2026-2027','a':'Dayton','aId':184,'b':'Alpha','bId':9999,'sourceStatus':'NS','score':None,'scoreBasis':None}
    name="NCAA Men's Basketball";slug='mens-college-basketball'
    nc_row={**scheduled,'competition':name,'country':None,'gender':'men','a':'Dayton Flyers','b':'Alpha','sourceContexts':[{'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'leagueName':name,'seasonYear':2027,'tableKey':'ESPN|basketball/'+slug+'|2027','teamIds':['2168','9999']}]}
    def nc_check(source,rows,links=None):return ncaa_review(source,rows,day,links or {})['byGender']['men']
    assert nc_check([nc],[nc_row])=={'source':1,'unique_scheduled_review':1}
    assert nc_check([nc],[nc_row],{'1':nc_row})=={'source':1,'matched':1}
    assert nc_check([nc],[{**nc_row,'start':day+'T09:00:00+07:00'}])=={'source':1,'known_pair_other_kickoff_review':1}
    assert nc_check([nc],[{**nc_row,'gender':'women'}])=={'source':1,'no_verified_espn_scope':1}
    assert nc_check([nc],[{**nc_row,'sourceConflicts':['bad']}])=={'source':1,'no_verified_espn_scope':1}
    assert nc_check([{**nc,'season':'2025-2026'}],[nc_row])=={'source':1,'no_verified_espn_scope':1}
    assert nc_check([nc],[nc_row,{**nc_row,'id':'second'}])=={'source':1,'ambiguous_same_time_review':1}
    assert nc_check([{**nc,'aId':None}],[nc_row])=={'source':1,'invalid_source_identity':1}
    weak_src={**nc,'a':'North City','b':'South Town','aId':9991,'bId':9992}
    weak_row={**nc_row,'a':'North City Mountain Eagles','b':'South Town Valley Bears'}
    weak_out=ncaa_review([weak_src],[weak_row],day,{})
    assert weak_out['byGender']['men']=={'source':1,'same_time_no_team_hint':1}
    assert weak_out['weakNameReview']['counts']=={'unique_weak_hint':1}
    assert ncaa_review([weak_src],[weak_row,{**weak_row,'id':'other'}],day,{})['weakNameReview']['counts']=={'ambiguous_weak_hint':1}
    assert ncaa_review([weak_src],[weak_row],day,{'occupied':weak_row})['weakNameReview']['counts']=={'occupied_weak_hint':1}
    assert ncaa_review([weak_src],[{**weak_row,'gender':'women'}],day,{})['weakNameReview']['counts']=={}
    assert ncaa_name_review_key('North City W','women')==key('North City')
    assert ncaa_name_review_key('North City W','men')==key('North City W')

    base={'gender':'men','sourceStatus':'NS','canonicalStatus':'completed','strongTeams':2,'occupied':False,'validFinal':True}
    life=[{**base,'sourceId':str(i),'canonicalId':'c'+str(i)} for i in range(65)]
    audit=ncaa_lifecycle_audit(life)
    assert audit['total']==audit['sourceRefreshCandidateCount']==65 and audit['countsReconciled']
    assert audit['counts']=={'scheduled_source_refresh_candidate':65}
    variants=[{**life[0],'occupied':True},{**life[1],'strongTeams':1},{**life[2],'validFinal':False},{**life[3],'sourceStatus':'Q2'},{**life[4],'sourceStatus':'FT'},{**life[5],'sourceStatus':'FT','canonicalStatus':'scheduled'},{**life[6],'canonicalId':'shared'},{**life[7],'canonicalId':'shared'}]
    audit=ncaa_lifecycle_audit(variants)
    assert audit['counts']=={'canonical_final_unverified':1,'canonical_refresh_review':1,'final_score_review':1,'identity_review':1,'live_source_refresh_candidate':1,'occupied_or_competing_target':3}
    assert audit['sourceRefreshCandidateIds']==['3'] and audit['countsReconciled']
    start=day+'T10:00:00+07:00';before=day+'T09:00:00+07:00'
    evidence=[{**life[0],'kickoff':start,'observedAt':before,'retainedCanonicalId':'c0'},
        {**life[1],'kickoff':start,'observedAt':before,'retainedCanonicalId':'different'},
        {**life[2],'kickoff':start,'observedAt':start},
        {**life[3],'kickoff':start,'observedAt':before}]
    audit=ncaa_lifecycle_audit(evidence)
    assert audit['preKickoffPriorityIds']==['0','3'] and audit['countsReconciled']
    assert audit['observationTiming']=={'at_or_after_kickoff_observation':1,'pre_kickoff_observation':3}
    assert audit['retainedTargetEvidence']=={'different_retained_target':1,'no_retained_target':2,'same_retained_target':1}
    assert ncaa_review([nc],[nc_row],day,{})['lifecycleAudit']['total']==0
    completed={**nc_row,'status':'completed','score':['80','60'],'winner':1}
    audit=ncaa_review([nc],[completed],day,{},limit=0)['lifecycleAudit']
    assert audit['total']==1 and audit['countsReconciled'] and audit['sourceRefreshCandidateCount']==1
    print('PASS NCAA lifecycle audit: all rows, unique target, final validation and refresh-only separation')
    print('PASS NCAA review: verified ESPN scope, known alias, missing kickoff, ambiguity and gender/season isolation')
    print('PASS final sync review: priority requires exact team IDs, league, time and independently reported final; no automatic links')
    print('PASS lifecycle review: delayed final, conflicting scores, missing final and unsupported states')
    print('PASS missing evidence categories: country, league, team identity, kickoff and conflicting rows')
    print('PASS international review: final orientation, ambiguity, score conflict, unrelated team and NCAA exclusion')
def main():
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');args=p.parse_args()
    if args.self_test:self_test();return
    d=ROOT/'dist'
    for path in sorted((d/'basketball-api').glob('????-??-??.json.gz'))[-3:]:
        day=path.name[:10]
        src,ss=P['read_input'](M['read'],path,day,'matches')
        can,cs=P['read_input'](M['read'],d/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
        if ss!='ok' or cs!='ok' or src.get('provider')!='API-Basketball' or src.get('sourceOnly') is not True:continue
        print('INTERNATIONAL_BASKETBALL_REVIEW '+json.dumps(review(src['matches'],can['matches'],day),ensure_ascii=True),flush=True)
if __name__=='__main__':main()
