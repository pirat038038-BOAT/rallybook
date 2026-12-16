"""Per-column availability audit for the existing volleyball daily table.
Missing and not applicable are intentionally separate. No prediction or fake ranks.
"""
from collections import Counter
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

SOURCE_ROUTES={
    'date':['Scores24','ESPN','Betapilive'], 'time':['Scores24','ESPN','Betapilive'],
    'country':['Scores24','API-Sports'], 'competition':['Scores24','ESPN','API-Sports'],
    'gender':['Scores24','ESPN','VolleyballAPI'], 'discipline':['Scores24','VolleyballAPI'], 'round':['Scores24','VolleyballAPI'],
    'a':['Scores24','ESPN','Betapilive'], 'b':['Scores24','ESPN','Betapilive'],
    'status':['Scores24','ESPN','Betapilive','VolleyballAPI'],
    'score':['Scores24','ESPN','VolleyballAPI'], 'periodScores':['Scores24','VolleyballAPI'],
    'rank':['Scores24','ESPN','AiScore','VolleyballAPI'], 'previousRank':['ESPN','previous league table archive'],
    'points':['Scores24','ESPN','AiScore','VolleyballAPI'], 'wins':['league table','verified match archive'],
    'losses':['league table','verified match archive'], 'price':['Scores24','MoviOdds','API-Sports'],
    'freshPrice':['Scores24','MoviOdds','API-Sports'], 'source':['original fixture provider']}

def normalized_token(value):
    return str(value or '').strip().casefold().replace('-','_').replace(' ','_')

def named_book(value):
    return isinstance(value,str) and normalized_token(value) not in (
        '', '_', '—', 'unknown', 'n/a', 'not_disclosed', 'none', 'null', 'tbd',
        'undefined', 'ไม่ระบุ_bookmaker', 'ไม่ระบุ', 'ไม่มีข้อมูล')

def valid_team_id(v):
    return (type(v) is int and v>0) or (isinstance(v,str) and v.strip()==v and present(v) and v not in ('0','-1','-2'))

def fresh_pair_reason(row,now):
    # Keep the exact availability predicate and expose one actionable reason
    # for each rejected observation. This does not make a new price quote.
    if row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('timeValid') is False:return 'fixture_conflict_or_unconfirmed'
    try:start=datetime.fromisoformat(row['start'].replace('Z','+00:00'))
    except (KeyError,TypeError,ValueError,AttributeError):return 'invalid_kickoff'
    if not start.tzinfo:return 'invalid_kickoff'
    q=row.get('priceInfo'); prices=row.get('prices')
    if not isinstance(q,dict) or not q or not isinstance(prices,list):return 'no_selected_quote'
    if q.get('market') not in (None,'match_winner') or q.get('period') not in (None,'match','match-inplay'):return 'wrong_market'
    if q.get('bookmakerStatus')=='not_disclosed':return 'bookmaker_not_disclosed'
    if 'rowBinding' in q:
        binding=q['rowBinding'];keys={'id','aId','bId','start'}
        if not isinstance(binding,dict) or set(binding) not in (keys,keys|{'provider'}):return 'identity_mismatch'
        if any(type(row.get(k)) is not type(v) or row.get(k)!=v for k,v in binding.items()):return 'identity_mismatch'
        if not all(valid_team_id(row.get(k)) for k in ('aId','bId')) or str(row['aId'])==str(row['bId']):return 'identity_mismatch'
        if not all(present(row.get(k)) for k in binding if k not in ('aId','bId')):return 'identity_mismatch'
    sides=q.get('sides')
    if not isinstance(sides,list) or len(prices)!=2 or not all(numeric(v) and 1<v<100000 for v in prices) or len(sides)!=2 or not all(isinstance(s,dict) for s in sides):return 'invalid_price_pair'
    book=sides[0].get('bookmaker')
    if not named_book(book) or book!=sides[1].get('bookmaker') or q.get('sameBookmaker') is False:return 'unnamed_or_mixed_bookmaker'
    if q.get('identityVerified') is False or q.get('sourceConflicts') or q.get('conflict') or [s.get('price') for s in sides]!=prices:return 'unverified_or_conflicting_quote'
    try:t=datetime.fromisoformat(q['checkedAt'].replace('Z','+00:00'))
    except (KeyError,TypeError,ValueError,AttributeError):return 'invalid_observation_time'
    if not t.tzinfo or t>now:return 'invalid_observation_time'
    if (now-t).total_seconds()>3600:return 'expired_quote'
    phase=normalized_token(q.get('phase')); stage=normalized_token(q.get('stage'))
    if {phase,stage}&{'open','opening','close','closing','previous','final','historical','history'} or normalized_token(q.get('observationBasis'))=='last_price_change':return 'historical_quote'
    live=bool({phase,stage}&{'live','inplay','in_play'}) or q.get('inPlay') is True
    pre=bool({phase,stage}&{'prematch','pre_match','pregame','pre_game'}) or q.get('inPlay') is False
    if q.get('period')=='match-inplay' and not live:return 'phase_mismatch'
    if not (live and pre) and ((row.get('status')=='live' and live and start<=t) or (row.get('status')=='scheduled' and not live and now<start)):return None
    return 'phase_mismatch'

def fresh_pair(row,now):
    return fresh_pair_reason(row,now) is None

def price_monitor_row(row,reason,now):
    """Record selected-quote freshness without modifying observations."""
    def label(value):return value.strip() if present(value) else "unknown"
    q=row.get("priceInfo")
    q=q if isinstance(q,dict) else {}
    try:
        t=datetime.fromisoformat(q["checkedAt"].replace("Z","+00:00"))
        age=(now-t).total_seconds() if t.utcoffset() is not None else None
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):age=None
    if age is None:band="missing_or_invalid_time"
    elif age<0:band="future_timestamp"
    elif age<=900:band="0_15_minutes"
    elif age<=1800:band="15_30_minutes"
    elif age<=3600:band="30_60_minutes"
    else:band="over_60_minutes"
    actions={
        "no_selected_quote":"review_existing_source_availability",
        "expired_quote":"review_last_successful_observation",
        "bookmaker_not_disclosed":"review_source_bookmaker_evidence",
        "unnamed_or_mixed_bookmaker":"review_source_bookmaker_evidence",
        "identity_mismatch":"review_fixture_binding",
        "unresolved_team":"review_fixture_identity",
        "fixture_conflict_or_unconfirmed":"review_fixture_identity",
        "invalid_kickoff":"review_fixture_time",
        "phase_mismatch":"review_match_status_and_quote_phase",
        "historical_quote":"keep_historical_only",
        "wrong_market":"review_market_scope",
        "invalid_price_pair":"review_pair_completeness",
        "unverified_or_conflicting_quote":"review_quote_conflict",
        "invalid_observation_time":"review_source_timestamp",
    }
    return {"matchId":row["id"],"fixtureProvider":label(row.get("provider")),
            "quoteProvider":label(q.get("provider")),"country":label(row.get("country")),
            "competition":label(row.get("competition")),"gender":label(row.get("gender")),
            "status":row.get("status"),"reason":reason or "fresh",
            "ageSeconds":round(age,3) if age is not None else None,"ageBand":band,
            "action":actions.get(reason,"none" if reason is None else "review_evidence")}

def price_monitor(rows,now):
    """Summarize active stored fixtures. Quote age alone cannot establish validity."""
    def summary(items):
        n=len(items);a=sum(r["reason"]=="fresh" for r in items)
        return {"applicable":n,"fresh":a,"missing":n-a,
                "coveragePct":round(100*a/n,2) if n else None,
                "additionalNeeded":max(0,(9*n+9)//10-a),
                "reasons":dict(sorted(Counter(r["reason"] for r in items).items())),
                "ageBands":dict(sorted(Counter(r["ageBand"] for r in items).items()))}
    def grouped(fields):
        groups={}
        for r in rows:groups.setdefault(tuple(r[k] for k in fields),[]).append(r)
        result=[{**dict(zip(fields,key)),**summary(items)} for key,items in groups.items()]
        return sorted(result,key=lambda r:(-r["additionalNeeded"],-r["missing"],*(r[k] for k in fields)))
    return {"version":"6.27","checkedAt":now.isoformat(),"maxAgeSeconds":3600,"targetPct":90,
            **summary(rows),"byFixtureProvider":grouped(("fixtureProvider",)),
            "byQuoteProvider":grouped(("quoteProvider",)),
            "byCompetition":grouped(("country","competition","gender")),
            "byStatus":grouped(("status",)),
            "reviewWorklist":sorted((r for r in rows if r["reason"]!="fresh"),key=lambda r:(r["action"],r["country"],r["competition"],r["matchId"])),
            "note":"Stored scheduled/live rows only. A missing quote is not proof of provider failure. Read-only monitoring; no extra requests or inferred prices."}


def numeric(v):
    return type(v) in (int,float) and 0<=v<float("inf")

def count(v):
    return numeric(v) and v<1e9 and int(v)==v

def side_value(values,i,kind):
    return values[i] if isinstance(values,list) and len(values)>i and isinstance(values[i],kind) else kind()

def score_value(v):
    return (type(v) is int and v>=0) or (isinstance(v,str) and re.fullmatch(r"[0-9]{1,3}",v) is not None)

def present(v):
    return isinstance(v,str) and v.strip().casefold() not in ("","-","—","unknown","n/a","tbd","none","null","undefined","ไม่ระบุ","ยังไม่ยืนยัน","ไม่มีข้อมูล")

def kickoff_fields(row):
    date=row.get("date")
    try: valid_date=isinstance(date,str) and datetime.strptime(date,"%Y-%m-%d").date().isoformat()==date
    except (ValueError,TypeError):valid_date=False
    time=row.get("time")
    valid_time=isinstance(time,str) and re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",time.strip()) is not None
    if row.get("sourceConflicts") or row.get("timeValid") is False or row.get("kickoffConfirmed") is False:valid_time=False
    try:
        start=datetime.fromisoformat(row["start"].replace("Z","+00:00"))
        if not start.tzinfo:valid_time=False
        else:
            local=start.astimezone(ZoneInfo("Asia/Bangkok"))
            if valid_date and local.date().isoformat()!=date:valid_date=False;valid_time=False
            if valid_time and local.strftime("%H:%M")!=time.strip():valid_time=False
    except (KeyError,ValueError,TypeError,AttributeError):valid_time=False
    return valid_date,valid_time

# Exact retained provider fingerprints for the four already reviewed
# cross-provider CEV aliases. Never promote a fuzzy or changed identity.
CEV_FINAL_REVIEW_BINDINGS={
    "scores24-volleyball-77236466":("Berlin RV","Volley Ljubljana","23705","25986","https://scores24.live/en/volleyball/m-09-12-2026-berlin-rv-volley-ljubljana","CLVM 21","Pool A"),
    "betapilive-volleyball-6b0f7ba3cdd963bcfc47fde5":("Berlin Recycling","ACH Volley Ljubljana","5ab12771494765f3ca242622","5ab29edc494765f3ca376105","https://stats.betapilive.com/volleyball/match/berlin-recycling-ach-volley-ljubljana-6b0f7ba3cdd963bcfc47fde5","CLVM 21","Pool A"),
    "scores24-volleyball-76807122":("SVG Lüneburg","CEZ Karlovarsko","170854","161184","https://scores24.live/en/volleyball/m-09-12-2026-svg-luneburg-vk-cez-karlovarsko","CLVM 46","Pool C"),
    "betapilive-volleyball-6b0f7ba3cdd963bcfc47fde6":("SVG Luneburg","Karlovarsko","5ab29e80494765f3ca375bd1","5ab11e6d494765f3ca2364c1","https://stats.betapilive.com/volleyball/match/svg-luneburg-karlovarsko-6b0f7ba3cdd963bcfc47fde6","CLVM 46","Pool C"),
    "scores24-volleyball-76807096":("Perugia Umbria Volley","CS Dinamo Bucuresti","78583","43357","https://scores24.live/en/volleyball/m-09-12-2026-perugia-volley-cs-dinamo-bucuresti","CLVM 33","Pool B"),
    "betapilive-volleyball-6b0f7ba3cdd963bcfc47fde8":("Sir Susa Scai Perugia","Dinamo Bucuresti","5ab12771494765f3ca242618","5ab11e94494765f3ca2370b5","https://stats.betapilive.com/volleyball/match/sir-susa-scai-perugia-dinamo-bucuresti-6b0f7ba3cdd963bcfc47fde8","CLVM 33","Pool B"),
    "scores24-volleyball-76807206":("Verona Volley","Tours Volley-Ball","24223","38858","https://scores24.live/en/volleyball/m-09-12-2026-volley-verona-tours-volley-ball","CLVM 70","Pool E"),
    "betapilive-volleyball-6b0f7ba3cdd963bcfc47fde7":("Verona","Tours","5ab12796494765f3ca242988","5ab2acf4494765f3ca382c15","https://stats.betapilive.com/volleyball/match/verona-tours-6b0f7ba3cdd963bcfc47fde7","CLVM 70","Pool E"),
}

def reviewed_final_candidates(rows,duplicate_review,now):
    """Propose only, never copy a result or alter a provider observation."""
    if not isinstance(now,datetime) or now.utcoffset() is None:return []
    index={r['id']:r for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str)}
    candidates=[]
    def stamp(v):
        try:
            t=datetime.fromisoformat(v.replace('Z','+00:00'))
            return t if t.utcoffset() is not None else None
        except (ValueError,TypeError,AttributeError):return None
    for pair in duplicate_review['fixtures']:
        if pair['reason']!='status_mismatch':continue
        group=[index[o['matchId']] for o in pair['observations']]
        if any(CEV_FINAL_REVIEW_BINDINGS.get(r['id'])!=tuple(r.get(k) for k in ('a','b','aId','bId','source'))+(pair['officialMatchCode'],pair['round']) for r in group):continue
        finals=[r for r in group if r.get('status')=='completed']
        stale=[r for r in group if r.get('status')=='scheduled']
        if len(finals)!=1 or len(stale)!=1:continue
        final,old=finals[0],stale[0]
        kickoff=stamp(final.get('start'));observed=stamp(final.get('checkedAt'));prior=stamp(old.get('checkedAt'))
        if not kickoff or not observed or not prior or not prior<kickoff<=observed<=now:continue
        if old.get('score') not in (None,[],[None,None]) or old.get('periodScores') not in (None,[],[[],[]]) or old.get('winner') is not None:continue
        score=final.get('score');parts=final.get('periodScores')
        if not isinstance(score,list) or len(score)!=2 or not all(score_value(v) for v in score):continue
        score=list(map(int,score))
        if max(score)!=3 or min(score)>=3 or not isinstance(parts,list) or len(parts)!=2 or not all(isinstance(p,list) and len(p)==sum(score) for p in parts):continue
        wins=[0,0];valid=True
        for i,(x,y) in enumerate(zip(*parts),1):
            if not score_value(x) or not score_value(y):valid=False;break
            x,y=int(x),int(y);target=15 if i==5 else 25
            if max(wins)>=3 or max(x,y)<target or abs(x-y)<2 or (max(x,y)>target and abs(x-y)!=2):valid=False;break
            wins[int(y>x)]+=1
        winner=1 if score[0]>score[1] else 2
        if not valid or wins!=score or final.get('winner') not in (None,winner) or isinstance(final.get('winner'),bool):continue
        candidates.append({'officialMatchCode':pair['officialMatchCode'],'targetMatchId':old['id'],'resultMatchId':final['id'],'resultProvider':final['provider'],'resultSource':final['source'],'resultCheckedAt':final['checkedAt'],'priorCheckedAt':old['checkedAt'],'proposedScore':score,'proposedPeriodScores':[list(map(int,p)) for p in parts],'proposedWinner':winner,'policy':'review_only_no_result_transfer'})
    return candidates

def effective_result_view(doc,now):
    """Read-only reconciled result view, preserving source fixture identities.
    Suppress a reviewed stale alias only in the analysis view. Never use this
    projection as a provider observation, odds binding or historical archive.
    """
    from copy import deepcopy
    rows=doc.get('matches') if isinstance(doc,dict) else None
    empty={'matches':[],'sourceRows':0,'analysisRows':0,'resolvedAliases':[],'policy':'analysis_only_keep_raw_source_rows'}
    if not isinstance(rows,list) or any(not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'] for r in rows):return empty
    if len({r['id'] for r in rows})!=len(rows):return empty
    review=reviewed_cev_duplicate_groups(rows)
    candidates=reviewed_final_candidates(rows,review,now)
    suppressed={r['targetMatchId']:r for r in candidates}
    by_result={r['resultMatchId']:r for r in candidates}
    output=[]
    for row in rows:
        if row['id'] in suppressed:continue
        record=deepcopy(row)
        candidate=by_result.get(row['id'])
        if candidate:
            # Keep native final representation and source evidence; only
            # add the explicit reviewed association for the analysis consumer.
            record['analysisAliasReview']={
                'matchId':candidate['targetMatchId'],
                'officialMatchCode':candidate['officialMatchCode'],
                'priorCheckedAt':candidate['priorCheckedAt'],
                'basis':'reviewed_stale_scheduled_alias',
            }
        output.append(record)
    return {'matches':output,'sourceRows':len(rows),'analysisRows':len(output),'resolvedAliases':[
        {'aliasMatchId':r['targetMatchId'],'retainedMatchId':r['resultMatchId'],'officialMatchCode':r['officialMatchCode']}
        for r in candidates],'policy':'analysis_only_keep_raw_source_rows'}

def analysis_board_summary(view):
    """Expose an explicit analysis selection and league/status totals.
    Consumers must join exact match IDs to the same raw daily snapshot.
    """
    from collections import Counter
    rows=view['matches']
    leagues={}
    status_counts=Counter()
    for row in rows:
        status=row.get('status')
        status=status.strip() if isinstance(status,str) and status.strip() else 'unknown'
        status_counts[status]+=1
        scope=tuple(row[k].strip() if isinstance(row.get(k),str) and row[k].strip() else 'unknown' for k in ('country','competition','gender'))
        group=leagues.setdefault(scope,{'matches':0,'statuses':Counter(),'firstStart':None,'lastStart':None})
        group['matches']+=1;group['statuses'][status]+=1
        if row.get('kickoffConfirmed') is False or row.get('timeValid') is False or row.get('sourceConflicts') or status in ('postponed','cancelled','abandoned','walkover'):continue
        try:
            start=datetime.fromisoformat(row['start'].replace('Z','+00:00'))
            if start.utcoffset() is None or start.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=row.get('date'):continue
            start=start.astimezone(timezone.utc)
        except (KeyError,ValueError,TypeError,AttributeError,OverflowError):continue
        if group['firstStart'] is None or start<group['firstStart']:group['firstStart']=start
        if group['lastStart'] is None or start>group['lastStart']:group['lastStart']=start
    groups=[]
    for (country,competition,gender),group in sorted(leagues.items()):
        groups.append({'country':country,'competition':competition,'gender':gender,'matches':group['matches'],'statuses':dict(sorted(group['statuses'].items())),
            **{k:group[k].astimezone(ZoneInfo('Asia/Bangkok')).isoformat() if group[k] is not None else None for k in ('firstStart','lastStart')}})
    return {**{k:v for k,v in view.items() if k!='matches'},'matchIds':[r['id'] for r in rows],'statuses':dict(sorted(status_counts.items())),'byLeague':groups,'timeZone':'Asia/Bangkok'}

def reviewed_cev_duplicate_groups(rows):
    """Diagnostic only: preserve every provider row and flag reviewed aliases.
    Require the two existing CEV metadata proofs to agree, not fuzzy names.
    """
    from collections import defaultdict
    groups=defaultdict(list)
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or ids[row['id']]!=1 or row.get('sourceConflicts') or row.get('gender')!='men':continue
        provider=row.get('provider')
        if provider not in ('Scores24','Betapilive'):continue
        if row.get('kickoffConfirmed') is False or row.get('timeValid') is False:continue
        if not all(valid_team_id(row.get(k)) for k in ('aId','bId')) or str(row['aId'])==str(row['bId']):continue
        proof=row.get('fieldEvidence')
        if not isinstance(proof,dict):continue
        a,b=proof.get('gender'),proof.get('round')
        if not isinstance(a,dict) or a!=b or a.get('provider')!='CEV' or a.get('identityBasis')!='exact_reviewed_cev_dec10_cl_provider_fixture':continue
        code=a.get('officialMatchCode')
        if not isinstance(code,str) or not re.fullmatch(r'CLVM [0-9]+',code) or a.get('season')!='2027' or a.get('verifiedDate')!=row.get('date') or a.get('source')!='https://www-old.cev.eu/Competition-Area/CompetitionView.aspx?ID=1947':continue
        try:
            start=datetime.fromisoformat(row['start'].replace('Z','+00:00'))
            official=datetime.fromisoformat(a['officialStart'].replace('Z','+00:00'))
            if start.utcoffset() is None or official.utcoffset() is None or start!=official:continue
            if start.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=row['date']:continue
        except (KeyError,TypeError,ValueError,AttributeError):continue
        if not isinstance(row.get('round'),str) or not re.fullmatch(r'Pool [A-E]',row['round']):continue
        groups[(a['season'],code,start.isoformat() if start.utcoffset().total_seconds()==0 else start.astimezone(timezone.utc).isoformat(),row['round'])].append(row)
    pairs=[]
    for (season,code,start,round_name),group in sorted(groups.items()):
        if len(group)!=2 or {r['provider'] for r in group}!={'Scores24','Betapilive'}:continue
        observations=[]
        for r in sorted(group,key=lambda r:r['provider']):
            score=r.get('score')
            final=r.get('status')=='completed' and isinstance(score,list) and len(score)==2 and all(score_value(v) for v in score)
            observations.append({'matchId':r['id'],'provider':r['provider'],'status':r.get('status'),'finalScore':list(map(int,score)) if final else None})
        finals=[r['finalScore'] for r in observations if r['finalScore'] is not None]
        reason='conflicting_final_scores' if len(finals)==2 and finals[0]!=finals[1] else 'status_mismatch' if observations[0]['status']!=observations[1]['status'] else 'reviewed_alias_pair'
        pairs.append({'season':season,'officialMatchCode':code,'start':start,'round':round_name,'observations':observations,'reason':reason})
    return {'groups':len(pairs),'providerRows':2*len(pairs),'statusMismatches':sum(r['reason']=='status_mismatch' for r in pairs),'conflictingFinalScores':sum(r['reason']=='conflicting_final_scores' for r in pairs),'fixtures':pairs,'policy':'review_only_no_automatic_merge'}

def overdue_status_review(rows, candidates, now):
    """Identify stale scheduled observations without declaring a result."""
    from collections import Counter
    from datetime import timedelta
    result={'count':0,'byProvider':{},'byReason':{},'fixtures':[],'graceMinutes':120,'policy':'review_only_no_automatic_result'}
    if not isinstance(now,datetime) or now.utcoffset() is None:return result
    ids=Counter(r['id'] for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    proposed={r['targetMatchId']:r for r in candidates}
    def stamp(value):
        try:
            t=datetime.fromisoformat(value.replace('Z','+00:00'))
            return t if t.utcoffset() is not None else None
        except (ValueError,TypeError,AttributeError,OverflowError):return None
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or ids[row['id']]!=1 or row.get('status')!='scheduled':continue
        if row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('timeValid') is False:continue
        start=stamp(row.get('start')); checked=stamp(row.get('checkedAt'))
        if start is None or now-start<timedelta(minutes=120):continue
        if start.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()!=row.get('date'):continue
        if checked is None or checked>now:reason='invalid_observation_time'
        elif row['id'] in proposed:reason='validated_final_candidate'
        elif checked<start:reason='last_observation_before_kickoff'
        else:reason='scheduled_after_kickoff'
        candidate=proposed.get(row['id'])
        record={'matchId':row['id'],'provider':row.get('provider') if present(row.get('provider')) else 'unknown','competition':row.get('competition'),'start':row['start'],'checkedAt':row.get('checkedAt'),'minutesSinceKickoff':int((now-start).total_seconds()//60),'reason':reason}
        if candidate and reason=='validated_final_candidate':record['resultMatchId']=candidate['resultMatchId']
        result['fixtures'].append(record)
    priority={'validated_final_candidate':0,'last_observation_before_kickoff':1,'scheduled_after_kickoff':2,'invalid_observation_time':3}
    result['fixtures'].sort(key=lambda r:(priority[r['reason']],-r['minutesSinceKickoff'],r['matchId']))
    result['count']=len(result['fixtures'])
    result['byProvider']=dict(sorted(Counter(r['provider'] for r in result['fixtures']).items()))
    result['byReason']=dict(sorted(Counter(r['reason'] for r in result['fixtures']).items()))
    return result

def set_recovery_priority(rows,gaps,now):
    """Read-only work queue: prioritize independently verifiable completed sets.
    Never mark a live score as a final or use a disputed fixture for recovery.
    """
    index={}
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str))
    for r in rows:
        if isinstance(r,dict) and isinstance(r.get('id'),str) and ids[r['id']]==1:index[r['id']]=r
    def instant(v):
        try:
            t=datetime.fromisoformat(v.replace('Z','+00:00'))
            return t if t.utcoffset() is not None else None
        except (TypeError,ValueError,AttributeError,OverflowError):return None
    result={'count':0,'byPriority':{},'fixtures':[],'policy':'review_only_no_automatic_result'}
    if not isinstance(now,datetime) or now.utcoffset() is None:return result
    for gap in gaps:
        r=index.get(gap['matchId'])
        if not r:continue
        start,observed=instant(r.get('start')),instant(r.get('checkedAt'))
        valid=(start is not None and observed is not None and start<=observed<=now
               and start.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()==r.get('date')
               and r.get('kickoffConfirmed') is not False and r.get('timeValid') is not False
               and not r.get('sourceConflicts') and all(valid_team_id(r.get(k)) for k in ('aId','bId'))
               and str(r.get('aId'))!=str(r.get('bId')) and all(present(r.get(k)) for k in ('a','b','provider','source','competition','country')))
        score=r.get('score')
        final=(isinstance(score,list) and len(score)==2 and all(score_value(v) for v in score)
               and max(map(int,score)) in (2,3) and min(map(int,score))<max(map(int,score))
               and type(r.get('winner')) is int and r['winner']==(1 if int(score[0])>int(score[1]) else 2))
        if not valid or gap['reason']=='source_conflict':priority='identity_or_observation_review'
        elif r.get('status')=='completed' and final:priority='completed_verified_total'
        elif r.get('status')=='live':priority='live_observation_only'
        else:priority='final_total_review'
        result['fixtures'].append({**gap,'priority':priority,'a':r.get('a'),'b':r.get('b'),'start':r.get('start'),'checkedAt':r.get('checkedAt'),'finalScore':list(map(int,score)) if valid and final and r.get('status')=='completed' else None})
    order={'completed_verified_total':0,'final_total_review':1,'live_observation_only':2,'identity_or_observation_review':3}
    result['fixtures'].sort(key=lambda r:(order[r['priority']],r['matchId']))
    result['count']=len(result['fixtures'])
    result['byPriority']=dict(sorted(Counter(r['priority'] for r in result['fixtures']).items()))
    return result

def audit(doc,form_doc,now=None):
    now=now or datetime.now(timezone.utc)
    counts=Counter()
    by_provider={}
    by_competition={}
    gaps=[]
    unresolved_teams=[]
    set_gaps=[]
    price_gaps=[]
    price_monitor_rows=[]
    # Attribution of already populated metadata, separate from candidate
    # routes. A recovery count is not the same as a new available field.
    metadata_sources=Counter()
    record_sources=Counter()
    for row in doc["matches"]:
        missing=[]
        provider=row.get("provider")
        provider=provider.strip() if present(provider) else "unknown"
        provider_counts=by_provider.setdefault(provider,Counter())
        scope=(provider,*(row[k].strip() if present(row.get(k)) else 'unknown' for k in ('country','competition','gender')))
        scoped=by_competition.setdefault(scope,Counter())
        scoped[('matches','count')]+=1
        forms=form_doc.get("matches")
        f=forms.get(row["id"]) if isinstance(forms,dict) else None
        ids=[row.get("aId"),row.get("bId")]
        valid_ids=all(valid_team_id(v) for v in ids) and str(ids[0])!=str(ids[1])
        if not isinstance(f,dict) or not valid_ids or not row.get("start") or f.get("start")!=row.get("start") or f.get("ids")!=ids or row.get("sourceConflicts"): f={}
        def mark(k,available,applicable=True):
            state="notApplicable" if not applicable else "available" if available else "missing"
            counts[(k,state)]+=1
            provider_counts[(k,state)]+=1
            scoped[(k,state)]+=1
            if state=="missing": missing.append(k)
        valid_date,valid_time=kickoff_fields(row)
        mark("date",valid_date)
        mark("time",valid_time,row.get("status") not in ("postponed","cancelled","abandoned","walkover"))
        # ESPN uses negative team IDs for unresolved bracket slots. Display
        # labels may be nonempty but do not establish a real team identity.
        unresolved=[side for side in ('a','b') if row.get('provider')=='ESPN' and isinstance(row.get('id'),str) and row['id'].startswith('espn-volleyball-') and str(row.get(side+'Id')) in ('-1','-2')]
        if unresolved:
            unresolved_teams.append({'matchId':row['id'],'competition':row.get('competition'),'sides':unresolved,'reason':'espn_unresolved_bracket_slot'})
        for k in ("competition","country","gender","discipline","round","a","b"):
            mark(k,present(row.get(k)) and k not in unresolved)
            if k in ("gender","round") and present(row.get(k)):
                evidence=row.get("fieldEvidence")
                proof=evidence.get(k) if isinstance(evidence,dict) else None
                source=proof.get("provider") if isinstance(proof,dict) else None
                if isinstance(proof,dict) and proof.get("identityBasis")=="exact_reviewed_cev_dec9_provider_fixture" and source=="CEV":
                    bucket="CEV reviewed fixture"
                elif isinstance(proof,dict) and proof.get("basis") in ("reviewed_exact_india_prime_mens_league_scope","reviewed_exact_pvl_postponed_gender_only"):
                    bucket="PVL reviewed league"
                else:
                    bucket=source.strip() if present(source) else "no field-level provenance"
                metadata_sources[k,bucket]+=1
        mark("status",present(row.get("status")) and row.get("status")!="unconfirmed")
        score=row.get("score") or []
        score_known=isinstance(score,list) and len(score)==2 and all(score_value(v) for v in score)
        completed=row.get("status")=="completed"
        if completed and score_known:
            a,b=map(int,score)
            # Volleyball finals cannot tie. Keep alternate formats (e.g. best-of-three)
            # eligible instead of assuming all matches require three set wins.
            winner=row.get("winner")
            score_known=a!=b and (winner is None or (type(winner) is int and winner==(1 if a>b else 2)))
        mark("score",not row.get("sourceConflicts") and score_known,row.get("status") in ("live","completed"))
        parts=row.get("periodScores") or []
        parts_known=isinstance(parts,list) and len(parts)==2 and all(isinstance(p,list) and p for p in parts) and len(parts[0])==len(parts[1]) and all(score_value(v) for p in parts for v in p)
        if completed:
            parts_known=parts_known and score_known and len(parts[0])==sum(int(v) for v in score)
            if parts_known:
                pairs=[(int(x),int(y)) for x,y in zip(*parts)]
                wins=[sum(x>y for x,y in pairs),sum(y>x for x,y in pairs)]
                # A tied set or a different set-win count is not complete evidence.
                parts_known=all(abs(x-y)>=2 for x,y in pairs) and wins==list(map(int,score))
                # In a completed set-based match, the eventual winner must win
                # the final played set; otherwise the sequence extends past
                # the deciding set. This also works for alternate formats.
                if parts_known:
                    parts_known=(pairs[-1][0]>pairs[-1][1])==(int(score[0])>int(score[1]))
        mark("periodScores",not row.get("sourceConflicts") and parts_known,row.get("status") in ("live","completed"))
        if row.get("status") in ("live","completed") and (row.get("sourceConflicts") or not parts_known):
            if row.get("sourceConflicts"):reason="source_conflict"
            elif not score_known and completed:reason="invalid_final_score"
            elif not isinstance(parts,list) or len(parts)!=2 or not all(isinstance(p,list) for p in parts):reason="invalid_set_structure"
            elif not any(parts):reason="no_set_scores"
            elif len(parts[0])!=len(parts[1]):reason="unequal_side_lengths"
            elif not all(score_value(v) for p in parts for v in p):reason="invalid_set_score"
            elif completed and len(parts[0])!=sum(map(int,score)):reason="set_count_mismatch"
            else:reason="set_sequence_mismatch"
            set_gaps.append({"matchId":row["id"],"provider":provider,"competition":row.get("competition"),"status":row.get("status"),"reason":reason})
        for i,side in enumerate(("A","B")):
            s=side_value(row.get("standings"),i,dict) if valid_ids and not row.get("sourceConflicts") else {}
            p=side_value(f.get("previous"),i,dict)
            rec=side_value(f.get("records"),i,list)
            views=s.get("views")
            overall=views.get("overall") if isinstance(views,dict) else None
            overall=overall if isinstance(overall,dict) else {}
            mark("rank"+side,count(s.get("rank")) and s["rank"]>0)
            mark("previousRank"+side,count(p.get("rank")) and p["rank"]>0)
            mark("points"+side,count(s.get("points")))
            for k,j in (("wins",0),("losses",2)):
                v=overall.get(k)
                if v is None:v=s.get(k)
                standing_known=count(v)
                form_known=(len(rec)==3 and all(count(x) for x in rec) and rec[1]==0 and sum(rec)>0 and all(overall.get(t) is None and s.get(t) is None for t in ("wins","draws","losses")))
                mark(k+side,standing_known or form_known)
                # Keep the legacy display-availability metric, but expose
                # its distinct bases: a form window is not a season total.
                bucket="standing_count" if standing_known else "history_form_count" if form_known else "missing"
                record_sources[k+side,bucket]+=1
            mark("draws"+side,False,False)
            prices=row.get("prices")
            info=row.get("priceInfo")
            mark("price"+side,isinstance(info,dict) and bool(info) and isinstance(prices,list) and len(prices)>i and numeric(prices[i]) and 1<prices[i]<100000)
        active=row.get("status") in ("scheduled","live")
        price_reason=('unresolved_team' if unresolved else fresh_pair_reason(row,now)) if active else None
        mark("freshPrice",active and price_reason is None,active)
        if active:price_monitor_rows.append(price_monitor_row(row,price_reason,now))
        if active and price_reason is not None:
            price_gaps.append({"matchId":row["id"],"provider":provider,"competition":row.get("competition"),"status":row.get("status"),"reason":price_reason})
        mark("source",bool(row.get("provider") and row.get("source") and row.get("checkedAt")))
        mark("prediction",False,False) # Not an upstream fact; requires a validated model.
        if missing:gaps.append({"matchId":row["id"],"competition":row.get("competition"),"missing":missing})
    reviewed=reviewed_cev_duplicate_groups(doc['matches'])
    final_candidates=reviewed_final_candidates(doc['matches'],reviewed,now)
    keys=sorted({k for k,_ in counts})
    return {"columns":{k:{s:counts[k,s] for s in ("available","missing","notApplicable")} for k in keys},
            "columnsByProvider":{p:{k:{s:c[k,s] for s in ("available","missing","notApplicable")} for k in keys} for p,c in sorted(by_provider.items())},
            "columnsByCompetition":[{"provider":scope[0],"country":scope[1],"competition":scope[2],"gender":scope[3],"matches":c["matches","count"],"columns":{k:{s:c[k,s] for s in ("available","missing","notApplicable")} for k in keys}} for scope,c in sorted(by_competition.items())],
            "metadataProvenance":{k:{source:n for (field,source),n in sorted(metadata_sources.items()) if field==k} for k in ("gender","round")},
            "winLossAvailabilityBasis":{k:{b:record_sources[k,b] for b in ("standing_count","history_form_count","missing")} for k in ("winsA","lossesA","winsB","lossesB")},
            "gaps":gaps,"matches":len(doc["matches"]),
            "freshPriceGaps":{"count":len(price_gaps),"byReason":dict(sorted(Counter(r["reason"] for r in price_gaps).items())),"byProvider":dict(sorted(Counter(r["provider"] for r in price_gaps).items())),"fixtures":price_gaps},
            "freshPriceMonitor":price_monitor(price_monitor_rows,now),
            "setRecoveryPriority":set_recovery_priority(doc["matches"],set_gaps,now),
            "setScoreGaps":{"count":len(set_gaps),"byReason":dict(sorted(Counter(r["reason"] for r in set_gaps).items())),"byProvider":dict(sorted(Counter(r["provider"] for r in set_gaps).items())),"fixtures":set_gaps},
            "reviewedCevDuplicates":reviewed,
            "reviewedFinalCandidates":{"count":len(final_candidates),"fixtures":final_candidates},
            "overdueStatusReview":overdue_status_review(doc["matches"],final_candidates,now),
            "effectiveResultView":analysis_board_summary(effective_result_view(doc,now)),
            "unresolvedTeams":{"matches":len(unresolved_teams),"sides":sum(len(r["sides"]) for r in unresolved_teams),"fixtures":unresolved_teams},
            "sourceRoutes":{k:SOURCE_ROUTES.get(k, SOURCE_ROUTES.get(k[:-1],[])) for k in keys if counts[k,"missing"]},
            "checkedAt":now.isoformat()}
