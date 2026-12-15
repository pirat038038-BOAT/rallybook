"""Keep authorized API-Basketball fixture coverage independently of cross-source joins.
Do not mix these source IDs with canonical matches or infer missing data.
"""
import datetime as dt
import pathlib,runpy,re,copy
from collections import Counter,defaultdict
from functools import lru_cache
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
G=runpy.run_path(str(ROOT/'scripts/api-basketball-games-recovery.py'))
I=G['I'];M=G['M'];F=G['F']
P=runpy.run_path(str(ROOT/'scripts/basketball-api-gap-priority.py'))
STATUS={'NS':'scheduled','Q1':'live','Q2':'live','Q3':'live','Q4':'live','OT':'live','BT':'live','HT':'live','FT':'completed','AOT':'completed','POST':'postponed','CANC':'cancelled','SUSP':'suspended','AWD':'unconfirmed','ABD':'abandoned'}
def string(v):
    return v.strip() if isinstance(v,str) and v.strip() else None
def integer(v):
    return v if type(v) is int and v>0 else None
def snapshot(games,rows,day,stamp):
    sources,raw_by_id,counts=I['basketball_games'](games,day)
    _,links,reasons=I['resolve_games'](sources,rows,'basketball')
    row_counts=Counter(r.get('id') for r in rows)
    scoped=M['mapping_index'](rows,'basketball')
    exact={}
    for row in rows:
        key=M['identity'](row.get('a'),row.get('b'),row.get('start'))
        if key:exact.setdefault(key,[]).append(row)
    out=[]
    for f in sources:
        sid=f['id'];raw=raw_by_id[sid];t=F['instant'](f['kickoff_utc']);r=links.get(sid)
        if r and (row_counts[r['id']]!=1 or r.get('sourceConflicts')):r=None;reasons[sid]='canonical_conflict'
        reason='matched' if r else reasons.get(sid) or M['mapping_rejection'](f,scoped,exact,'basketball')
        counts[reason]+=1
        raw_status=f['status'] if isinstance(f['status'],str) else None
        status=STATUS.get(raw_status,'unconfirmed')
        total,periods=G['score_parts'](raw)
        winner=None
        if status not in ('completed','live'):total=periods=None
        if status=='completed':
            if t>stamp or not total or total[0]==total[1]:status='unconfirmed';total=periods=None
            else:winner=1 if total[0]>total[1] else 2
        if status=='live' and t>stamp:status='unconfirmed';total=periods=None
        # NCAA men's regulation uses two halves, not four quarters.
        # Keep the provider's consistent slots as evidence, but never
        # publish a verified quarter-derived half from that format.
        ncaa_men=f['leagueId']=='116'
        halves=G['half_scores'](raw_status,total,periods) if status=='completed' and not ncaa_men else None
        period_basis=('provider_slots_unverified_format' if ncaa_men else 'provider_reported_slots') if periods is not None else None
        teamids=[integer(raw['teams'][k].get('id')) for k in ('home','away')]
        out.append({'id':'api-basketball-'+sid,'sourceMatchId':sid,'date':day,'time':t.astimezone(TZ).strftime('%H:%M'),'start':t.isoformat(),
         'a':f['home'],'b':f['away'],'aId':teamids[0],'bId':teamids[1],'competition':f['league'],'leagueId':f['leagueId'],'season':f['season'],
         'country':string(f.get('country')),'competitionType':string(raw['league'].get('type')),'round':string(raw.get('stage')),
         'week':string(raw.get('week')) if type(raw.get('week')) is not int else str(raw['week']),'venue':string(raw.get('venue')),
         'status':status,'sourceStatus':raw_status,'score':total,'scoreBasis':G['total_basis'](raw,total),'periodScores':periods,'periodScoreBasis':period_basis,'halfScores':halves,'halfScoreBasis':'verified_quarter_sum' if halves is not None else None,'winner':winner,'provider':'API-Basketball',
         'source':G['SOURCE'],'checkedAt':stamp.isoformat(),'canonicalId':r['id'] if r else None,'mappingStatus':reason})
    out.sort(key=lambda r:(r['start'],r['id']))
    return {'sport':'basketball','date':day,'provider':'API-Basketball','source':G['SOURCE'],'checkedAt':stamp.isoformat(),'sourceOnly':True,'sourceCount':len(games),'matches':out,'counts':dict(counts)}
def secondary_date(first,local_now):
    today=local_now.date()
    if first!=today.isoformat():return today.isoformat()
    # Reserve most unused second calls for tomorrow; rotate yesterday and the
    # next week to recover completed results and longer-range schedules.
    h=local_now.hour
    delta=-1 if h%6==0 else 2+h//4 if h%4==3 else 1
    return (today+dt.timedelta(days=delta)).isoformat()
def reserved_calendar_date(dist,first,local_now,attempts=None,blocked=None):
    """Use three existing second-request slots per day for calendar recovery.
    Yesterday gets one slot for final scores; the two future slots visit the
    least recently observed dates D+2 through D+7 at 11:00. At 19:00,
    alternate near and longer windows by Bangkok calendar date: D+8..14 on
    even days, D+15..30 on odd days. The 11:00 near slot remains protected.
    No additional request or assumed completeness.
    """
    today=local_now.date()
    blocked=blocked or ()
    if local_now.hour==3:
        day=(today-dt.timedelta(days=1)).isoformat()
        return day if day!=first and day not in blocked else None
    if local_now.hour not in (11,19):return None
    window=range(2,8) if local_now.hour==11 else range(8,15) if today.toordinal()%2==0 else range(15,31)
    eligible=[delta for delta in window if (today+dt.timedelta(days=delta)).isoformat() not in blocked]
    return calendar_choice(dist,first,local_now,attempts,eligible)

def spare_history_date(dist,first,local_now,attempts=None,blocked=None):
    """Only called after odds and metadata priorities leave a spare request.
    Protect today if the first request was tomorrow; keep yesterday's slot.
    Three existing spare slots sample distinct historical windows.
    """
    if first!=local_now.date().isoformat():return None
    windows={5:range(-7,-1),13:range(-14,-7),21:range(-30,-14)}
    window=windows.get(local_now.hour)
    if not window:return None
    # Reuse only this existing spare slot and its original date window.
    # Prefer independently mapped retries, then missing-source dates with
    # verified result gaps, then the existing calendar rotation.
    candidates=[];discovery=[]
    blocked=blocked or ()
    eligible=[]
    for delta in window:
        day=(local_now.date()+dt.timedelta(days=delta)).isoformat()
        if day==first or day in blocked:continue
        eligible.append(delta)
        count=historical_refresh_candidate_count(dist,day,local_now,attempts)
        attempted=F['instant'](attempts.get(day)) if isinstance(attempts,dict) else None
        if not attempted or attempted>local_now or (local_now-attempted).total_seconds()>=6*3600:
            # Use max rather than sum: a quarantined fixture can overlap the
            # existing lifecycle/completeness evidence.
            count=max(count,conflict_retry_count(dist,day,local_now))
            if not count:
                gaps=missing_snapshot_result_gap_count(dist,day,local_now)
                if gaps:
                    valid=attempted if attempted and attempted<=local_now else None
                    # Prefer never attempted, then oldest attempt to avoid
                    # starving a smaller gap; gap size breaks ties.
                    discovery.append((valid is None,-valid.timestamp() if valid else 0,gaps,day))
        if count:candidates.append((count,day))
    if candidates:return max(candidates)[1]
    if discovery:return max(discovery)[-1]
    return calendar_choice(dist,first,local_now,attempts,eligible)

def missing_snapshot_result_gap_count(dist,day,now):
    """A missing or old source date may deserve spare discovery.
    Count completed Betapilive or native Scores24 result gaps absent from
    the retained observation's kickoff times and canonical links.
    Not a confirmed API mapping or recovery candidate."""
    src,ss=P['read_input'](M['read'],dist/'basketball-api'/(day+'.json.gz'),day,'matches')
    occupied=set();observed_starts=set()
    if ss!='missing':
        # A nonempty date can also omit fixtures. Only use a fully validated
        # retained response older than six hours. Filtered or malformed
        # snapshots cannot establish absence. Any same-kickoff source row
        # vetoes discovery for that fixture; mapped retries are separate.
        at=F['instant'](src.get('checkedAt')) if ss=='ok' else None
        if not (ss=='ok' and src.get('provider')=='API-Basketball' and src.get('source')==G['SOURCE']
                and src.get('sourceOnly') is True and isinstance(src.get('matches'),list)
                and type(src.get('sourceCount')) is int and src['sourceCount']==len(src['matches'])
                and at and (now-at).total_seconds()>=6*3600):return 0
        seen=set()
        for f in src['matches']:
            if not isinstance(f,dict):return 0
            sid=f.get('sourceMatchId');start=F['instant'](f.get('start'));mid=f.get('canonicalId')
            if not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or sid in seen or f.get('id')!='api-basketball-'+sid or f.get('provider')!='API-Basketball' or f.get('source')!=G['SOURCE'] or f.get('date')!=day or F['instant'](f.get('checkedAt'))!=at or not start or start.astimezone(TZ).date().isoformat()!=day or (mid is not None and (not isinstance(mid,str) or not mid.strip())):return 0
            seen.add(sid);observed_starts.add(start)
            if mid:occupied.add(mid)
    board,cs=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
    if cs!='ok':return 0
    queue,qs=read_conflict_queue(dist,day)
    if qs not in ('ok','missing') or queue:return 0
    rows=board['matches'];ids=Counter(r['id'] for r in rows)
    eligible=[]
    for r in rows:
        provider=r.get('provider')
        if provider not in ('Betapilive','Scores24') or ids[r['id']]!=1 or r.get('date')!=day or r.get('discipline')=='ebasketball':continue
        mid=r['id'];url=r.get('source')
        if not isinstance(mid,str) or not isinstance(url,str):continue
        if provider=='Betapilive':
            if not mid.startswith('betapilive-basketball-') or not url.startswith('https://stats.betapilive.com/'):continue
        else:
            # Scores24 native fixture identity: exact source URL, ordered IDs
            # and league context, not an unbound name-only source row.
            if not re.fullmatch(r'scores24-basketball-[A-Za-z0-9_-]{1,120}',mid) or not re.fullmatch(r'https://scores24\.live/en/basketball/m-[A-Za-z0-9-]+',url):continue
            teams=[r.get('aId'),r.get('bId')]
            if any(not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',v) or v.casefold() in ('0','-1','-2','none','null','unknown','undefined') for v in teams) or teams[0]==teams[1]:continue
            contexts=r.get('sourceContexts')
            if not isinstance(contexts,list):continue
            native=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='Scores24' and c.get('providerMatchId')==mid.removeprefix('scores24-basketball-')]
            if len(native)!=1:continue
            c=native[0];slug=c.get('leagueSlug')
            if not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9-]+',slug) or c.get('tableKey')!='Scores24|basketball|'+slug or c.get('teamIds')!=teams or c.get('sourceTeamIds')!=teams or c.get('source')!=url or c.get('leagueName')!=r.get('competition'):continue
        if not all(isinstance(r.get(k),str) and r[k].strip() for k in ('a','b','competition')) or M['textkey'](r['a'])==M['textkey'](r['b']):continue
        start=F['instant'](r.get('start'));at=F['instant'](r.get('checkedAt'))
        if not start or not at or not start<=at<=now or start.astimezone(TZ).date().isoformat()!=day:continue
        if mid in occupied or start in observed_starts:continue
        eligible.append(r)
    counts=result_completeness(eligible,day)['counts']
    return counts.get('missing_or_invalid_periods',0)+counts.get('missing_halves',0)

def recent_result_retry_date(dist,first,local_now,attempts=None,blocked=None):
    """Automatically revisit the last two days or today in an unused second slot.
    Recompute from retained observations; do not clear a pending date merely
    because an HTTP attempt occurred. Respect a six-hour retry interval and
    never claim that an attempt means the result is complete.
    """
    blocked=blocked or ()
    attempts=attempts if isinstance(attempts,dict) else {}
    today=local_now.astimezone(TZ).date()
    candidates=[];discovery=[]
    for delta in (-2,-1,0):
        day=(today+dt.timedelta(days=delta)).isoformat()
        if day==first or day in blocked:continue
        attempted=F['instant'](attempts.get(day))
        if attempted and attempted<=local_now and (local_now-attempted).total_seconds()<6*3600:continue
        count=max(pending_result_count(dist,day,local_now),conflict_retry_count(dist,day,local_now))
        if count:
            # Never let a frequently unresolved date monopolize spare retries.
            # Prefer dates never attempted, then the oldest attempt, then
            # the largest pending count and most recent calendar date.
            valid_attempt=attempted if attempted and attempted<=local_now else None
            candidates.append((valid_attempt is None,-valid_attempt.timestamp() if valid_attempt else 0,count,day))
        else:
            # Discovery is strictly below existing independently mapped retries.
            gaps=missing_snapshot_result_gap_count(dist,day,local_now)
            if gaps:
                valid_attempt=attempted if attempted and attempted<=local_now else None
                discovery.append((valid_attempt is None,-valid_attempt.timestamp() if valid_attempt else 0,gaps,day))
    return max(candidates or discovery)[-1] if candidates or discovery else None

def pending_result_count(dist,day,now):
    """Read-only automatic retry evidence, not permission to overwrite scores.
    Track unique linked scheduled/live observations whose canonical event has
    a verified final, plus independently re-reviewed unlinked identities.
    A fresh final from the provider clears this lifecycle retry condition.
    """
    doc,ss=P['read_input'](M['read'],dist/'basketball-api'/(day+'.json.gz'),day,'matches')
    board,cs=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
    if ss!='ok' or cs!='ok' or doc.get('provider')!='API-Basketball' or doc.get('source')!=G['SOURCE'] or doc.get('sourceOnly') is not True:return 0
    stamp=F['instant'](doc.get('checkedAt'))
    if not stamp or stamp>now:return 0
    rows=doc['matches'];canonical=board['matches']
    if any(not isinstance(f.get('sourceMatchId'),str) or not re.fullmatch(r'[1-9][0-9]*',f['sourceMatchId']) or f.get('id')!='api-basketball-'+f['sourceMatchId'] or f.get('date')!=day or f.get('provider')!='API-Basketball' or f.get('source')!=G['SOURCE'] or F['instant'](f.get('checkedAt'))!=stamp or (f.get('canonicalId') is not None and not isinstance(f['canonicalId'],str)) for f in rows):return 0
    sources=Counter(f['sourceMatchId'] for f in rows)
    targets=Counter(f['canonicalId'] for f in rows if f.get('canonicalId'))
    can_counts=Counter(c['id'] for c in canonical)
    by_id={c['id']:c for c in canonical if can_counts[c['id']]==1}
    count=0
    for f in rows:
        mid=f.get('canonicalId');c=by_id.get(mid)
        if sources[f['sourceMatchId']]!=1 or not mid or targets[mid]!=1 or not c:continue
        if (f.get('sourceStatus')=='NS' and f.get('status')=='scheduled') or (f.get('sourceStatus') in ('Q1','Q2','Q3','Q4','HT','OT','BT','LIVE') and f.get('status')=='live'):
            if c.get('status')!='completed' or c.get('date')!=day or c.get('sourceConflicts') or F['final'](c) is None:continue
            start=F['instant'](f.get('start'))
            if not start or start!=F['instant'](c.get('start')) or start.astimezone(TZ).date().isoformat()!=day or start>now:continue
            # A provider observation in play must be after kickoff.
            if f.get('status')=='live' and stamp<start:continue
            count+=1
    # A refreshed source row may lose its canonicalId while the two
    # providers disagree on lifecycle. Re-evaluate strong NCAA identities
    # for retry selection only; do not recreate a link from this evidence.
    count+=unlinked_ncaa_pending_count(rows,canonical,day,stamp,now)
    count+=unlinked_international_pending_count(rows,canonical,day,stamp,now)
    count+=completeness_retry_count(rows,canonical,day,stamp,now)
    return count

@lru_cache(maxsize=1)
def ncaa_retry_reviewer():
    return runpy.run_path(str(ROOT/'scripts/review-api-basketball-international.py'))['ncaa_review']

def unlinked_ncaa_pending_count(rows,canonical,day,stamp,now):
    eligible=set()
    for f in rows:
        if f.get('canonicalId') is not None or f.get('leagueId') not in ('116','423'):continue
        start=F['instant'](f.get('start'))
        if not start or start>now or start.astimezone(TZ).date().isoformat()!=day:continue
        scheduled=f.get('sourceStatus')=='NS' and f.get('status')=='scheduled'
        live=f.get('sourceStatus') in ('Q1','Q2','Q3','Q4','HT','OT','BT','LIVE') and f.get('status')=='live' and stamp>=start
        if scheduled or live:eligible.add(f['sourceMatchId'])
    if not eligible:return 0
    # Existing retained targets are occupied, including non-NCAA links.
    # Review the entire source board to detect competing identities.
    retained={f['sourceMatchId']:{'id':f['canonicalId']} for f in rows if f.get('canonicalId')}
    # Load lazily to avoid a module-level circular dependency. The reviewer
    # is offline and returns evidence, not a mutating resolver.
    audit=ncaa_retry_reviewer()(rows,canonical,day,retained,limit=0)['lifecycleAudit']
    ids=audit.get('sourceRefreshCandidateIds')
    if audit.get('reviewOnly') is not True or audit.get('countsReconciled') is not True or not isinstance(ids,list) or len(ids)!=audit.get('sourceRefreshCandidateCount') or len(set(ids))!=len(ids):return 0
    return len(eligible.intersection(ids))

def unlinked_international_pending_count(rows,canonical,day,stamp,now):
    """Exact country/league/team evidence for retry only; no fuzzy auto-links.
    Competing source rows and occupied or conflicting canonical targets veto
    a retry candidate. Never alter the existing resolver or published scores.
    """
    sources=Counter(f['sourceMatchId'] for f in rows)
    canonical_ids=Counter(c['id'] for c in canonical)
    occupied={f['canonicalId'] for f in rows if f.get('canonicalId')}
    by_time=defaultdict(list)
    for c in canonical:
        start=F['instant'](c.get('start'))
        if start and c.get('date')==day and start.astimezone(TZ).date().isoformat()==day:by_time[start].append(c)
    claims=defaultdict(set);proposals={}
    for f in rows:
        lid=f.get('leagueId')
        if lid in ('116','423'):continue
        sid=f['sourceMatchId'];start=F['instant'](f.get('start'))
        country=M['country_key'](f.get('country'));league=f.get('competition')
        if not start or start>now or start.astimezone(TZ).date().isoformat()!=day or not country or not all(isinstance(f.get(k),str) and f[k].strip() for k in ('competition','leagueId','season','a','b')):continue
        if not re.fullmatch(r'[1-9][0-9]*',lid):continue
        if not all(type(f.get(k)) is int and f[k]>0 for k in ('aId','bId')) or f['aId']==f['bId']:continue
        scope=(country,lid,league);aliases=I['BASKETBALL_TEAM_ALIASES'].get(scope,{})
        accepted=[]
        for side in ('a','b'):
            name=M['textkey'](f[side]);alias=aliases.get(f[side+'Id'])
            names={name}
            if alias and name==M['textkey'](alias[0]):names.add(M['textkey'](alias[1]))
            accepted.append(names)
        if any(not all(v) for v in accepted) or accepted[0]&accepted[1]:continue
        candidates=[]
        for c in by_time[start]:
            if M['country_key'](c.get('country'))!=country:continue
            x,y=(M['textkey'](c.get(k)) for k in ('a','b'))
            if not x or not y or x==y:continue
            forward=x in accepted[0] and y in accepted[1];reverse=y in accepted[0] and x in accepted[1]
            if forward==reverse:continue
            # Even a competing row with a different league label is a veto.
            candidates.append(c);claims[c['id']].add(sid)
        if len(candidates)!=1 or sources[sid]!=1 or f.get('canonicalId') is not None:continue
        c=candidates[0];mid=c['id']
        if mid in occupied or canonical_ids[mid]!=1 or c.get('sourceConflicts') or c.get('status')!='completed' or F['final'](c) is None:continue
        source={'country':f.get('country'),'league':league,'leagueId':lid,'season':f['season']}
        explicit=c.get('competition') in I['BASKETBALL_SCOPED_LEAGUES'].get(scope,())
        if not (explicit or I['basketball_country_qualified_league'](source,c)) or not I['basketball_special_scope'](source,c,scope):continue
        # Restrict this path to explicit men's/neutral league context. Women's
        # international categories require their own positively scoped review.
        if M['textkey'](c.get('gender')) not in ('','men','male','m'):continue
        labels=[M['textkey'](v) for v in (league,c.get('competition'),f['a'],f['b'],c.get('a'),c.get('b'))]
        if any('women' in v or 'female' in v or 'womens' in v or v.endswith(' w') for v in labels):continue
        if not M['compatible_context'](source,c):continue
        scheduled=f.get('sourceStatus')=='NS' and f.get('status')=='scheduled'
        live=f.get('sourceStatus') in ('Q1','Q2','Q3','Q4','HT','OT','BT','LIVE') and f.get('status')=='live' and stamp>=start
        if scheduled or live:proposals[sid]=mid
    return sum(len(claims[mid])==1 for mid in proposals.values())

def completeness_retry_count(rows,canonical,day,stamp,now):
    """Select missing result-detail observations, not ambiguous score conflicts.
    A provider final with incomplete breakdown may be rechecked using existing
    date slots. A usable retained breakdown should instead be applied offline.
    """
    if stamp>now:return 0
    sources=Counter(f['sourceMatchId'] for f in rows)
    targets=Counter(f['canonicalId'] for f in rows if f.get('canonicalId'))
    ids=Counter(c['id'] for c in canonical)
    by_id={c['id']:c for c in canonical if ids[c['id']]==1}
    count=0
    for f in rows:
        sid=f['sourceMatchId'];mid=f.get('canonicalId');c=by_id.get(mid)
        if sources[sid]!=1 or not mid or targets[mid]!=1 or not c:continue
        if f.get('leagueId')=='116' or f.get('sourceStatus') not in ('FT','AOT') or f.get('scoreBasis')!='provider_reported':continue
        total=F['final'](f);final=F['final'](c)
        if total is None or final is None or c.get('date')!=day or c.get('periodScoreConflict') or c.get('halfScoreConflict'):continue
        start=F['instant'](f.get('start'))
        if not start or start!=F['instant'](c.get('start')) or start.astimezone(TZ).date().isoformat()!=day or not start<stamp:continue
        if not all(type(f.get(k)) is int and f[k]>0 for k in ('aId','bId')) or f['aId']==f['bId']:continue
        # Revalidate the exact retained identity and orientation. No new alias
        # or fuzzy mapping is introduced in this first completeness path.
        a,b=(M['textkey'](f.get(k)) for k in ('a','b'));x,y=(M['textkey'](c.get(k)) for k in ('a','b'))
        if not a or not b or a==b:continue
        if (a,b)==(x,y):pass
        elif (a,b)==(y,x):total=total[::-1]
        else:continue
        if total!=final:continue
        if not M['country_key'](f.get('country')) or M['country_key'](f.get('country'))!=M['country_key'](c.get('country')):continue
        scope=(M['country_key'](f.get('country')),f.get('leagueId'),f.get('competition'))
        source={'country':f.get('country'),'league':f.get('competition'),'leagueId':f.get('leagueId'),'season':f.get('season')}
        if not (c.get('competition') in I['BASKETBALL_SCOPED_LEAGUES'].get(scope,()) or I['basketball_country_qualified_league'](source,c)):continue
        if not I['basketball_special_scope'](source,c,scope) or not M['compatible_context'](source,c) or not I['basketball_ncaa_gender_ok'](source,c):continue
        league=M['textkey'](c.get('competition'))
        if league in ('ncaamensbasketball','ncaamen','mensncaabasketball','ncaam') or (league=='ncaa' and M['textkey'](c.get('gender')) in ('men','male','m')):continue
        periods=F['periods'](c,final);halves=c.get('halfScores')
        if halves not in (None,[],[[],[]]):continue
        if periods is not None:
            if len(periods[0]) not in (4,5) or G['half_scores']('FT' if len(periods[0])==4 else 'AOT',final,periods) is None:continue
        elif c.get('periodScores') not in (None,[],[[],[]]):continue
        if G['half_scores'](f['sourceStatus'],F['final'](f),f.get('periodScores')) is not None:continue
        # Only genuinely absent source periods are a retryable gap. Invalid
        # nonempty breakdowns are review cases, not automatic retry priority.
        if f.get('periodScores') not in (None,[],[[],[]]):continue
        count+=1
    return count

def historical_refresh_candidate_count(dist,day,now,attempts=None):
    """Count stale pre-kickoff links and strong unlinked NCAA retry evidence.
    Prior links are hints, never authorizations to change canonical fields.
    A prior HTTP attempt after the observation pauses priority for six hours.
    Unresolved evidence is eligible again after the interval.
    """
    doc,ss=P['read_input'](M['read'],dist/'basketball-api'/(day+'.json.gz'),day,'matches')
    board,cs=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
    if ss!='ok' or cs!='ok' or doc.get('provider')!='API-Basketball' or doc.get('source')!=G['SOURCE'] or doc.get('sourceOnly') is not True:return 0
    stamp=F['instant'](doc.get('checkedAt'))
    if not stamp or stamp>now:return 0
    attempted=F['instant'](attempts.get(day)) if isinstance(attempts,dict) else None
    if attempted and stamp<=attempted<=now and (now-attempted).total_seconds()<6*3600:return 0
    rows=doc['matches'];canonical=board['matches']
    if any(not isinstance(f.get('sourceMatchId'),str) or not re.fullmatch(r'[1-9][0-9]*',f['sourceMatchId']) or f.get('id')!='api-basketball-'+f['sourceMatchId'] or f.get('date')!=day or f.get('provider')!='API-Basketball' or f.get('source')!=G['SOURCE'] or F['instant'](f.get('checkedAt'))!=stamp or (f.get('canonicalId') is not None and not isinstance(f['canonicalId'],str)) for f in rows):return 0
    sources=Counter(f['sourceMatchId'] for f in rows)
    targets=Counter(f['canonicalId'] for f in rows if f.get('canonicalId'))
    can_counts=Counter(c['id'] for c in canonical)
    by_id={c['id']:c for c in canonical if can_counts[c['id']]==1}
    count=0
    for f in rows:
        sid=f['sourceMatchId'];mid=f.get('canonicalId');c=by_id.get(mid)
        if sources[sid]!=1 or not mid or targets[mid]!=1 or not c:continue
        if f.get('sourceStatus')!='NS' or f.get('status')!='scheduled' or c.get('status')!='completed' or c.get('date')!=day or c.get('sourceConflicts') or F['final'](c) is None:continue
        start=F['instant'](f.get('start'))
        if not start or start!=F['instant'](c.get('start')) or start.astimezone(TZ).date().isoformat()!=day or not stamp<start<=now:continue
        count+=1
    return count+unlinked_ncaa_pending_count(rows,canonical,day,stamp,now)+unlinked_international_pending_count(rows,canonical,day,stamp,now)+completeness_retry_count(rows,canonical,day,stamp,now)

def calendar_choice(dist,first,local_now,attempts,window):
    today=local_now.date()
    attempts=attempts if isinstance(attempts,dict) else {}
    choices=[]
    for delta in window:
        day=(today+dt.timedelta(days=delta)).isoformat()
        if day==first:continue
        doc,status=P['read_input'](M['read'],dist/'basketball-api'/(day+'.json.gz'),day,'matches')
        checked=F['instant'](doc.get('checkedAt')) if status=='ok' and doc.get('provider')=='API-Basketball' and doc.get('sourceOnly') is True and doc.get('matches') else None
        if checked and checked>local_now:checked=None
        attempted=F['instant'](attempts.get(day))
        if attempted and attempted>local_now:attempted=None
        # An empty or failed response is an attempt, not a fresh snapshot.
        # Move on to other dates rather than spending both reserved slots on it.
        last=max((t for t in (checked,attempted) if t is not None),default=None)
        choices.append((last is not None,last.timestamp() if last else 0,delta,day))
    return min(choices)[-1] if choices else None

def record_calendar_attempt(attempts,day,stamp):
    """Private bounded attempt state; never change a published checkedAt."""
    today=stamp.astimezone(TZ).date()
    allowed={(today+dt.timedelta(days=i)).isoformat() for i in range(-30,31)}
    prior=attempts if isinstance(attempts,dict) else {}
    kept={k:v for k,v in prior.items() if k in allowed and (t:=F['instant'](v)) and t<=stamp}
    if day in allowed:kept[day]=stamp.isoformat()
    return kept

def snapshot_write_decision(old,new,stamp):
    """Protect a verified prior snapshot when a replacement is visibly partial.
    Do not infer that missing games were cancelled, or refresh old timestamps.
    A clean nonempty response may legitimately change the fixture list.
    """
    if not new['matches']:return 'empty_or_invalid'
    old_stamp=F['instant'](old.get('checkedAt'))
    if old.get('provider')!='API-Basketball' or old.get('sourceOnly') is not True or not old_stamp or not old.get('matches'):
        return 'new_snapshot'
    if old_stamp>stamp:return 'newer_snapshot_retained'
    old_ids={r.get('sourceMatchId') for r in old['matches'] if isinstance(r.get('sourceMatchId'),str)}
    new_ids={r['sourceMatchId'] for r in new['matches']}
    # Validation rejects count source rows, not mapping failures. Unmatched
    # valid source games still belong in the independent snapshot.
    rejected=sum(new['counts'].get(k,0) for k in ('duplicateSourceId','invalidIdentity','wrongDate','timestampConflict'))
    if rejected and old_ids-new_ids:return 'partial_response_retained'
    return 'replace_snapshot'

def mapping_diagnostics(matches,rows,day):
    """Private aggregate review hints only, never create links or prices."""
    pairs=defaultdict(list);by_team=defaultdict(list);by_league=defaultdict(list)
    def names(a,b):
        a,b=M['textkey'](a),M['textkey'](b)
        return tuple(sorted((a,b))) if a and b and a!=b else None
    for row in rows:
        if row.get('date')!=day or row.get('sourceConflicts'):continue
        pair=names(row.get('a'),row.get('b'));start=F['instant'](row.get('start'))
        if not pair or not start or start.astimezone(TZ).date().isoformat()!=day:continue
        country=M['country_key'](row.get('country'))
        league=M['league_key'](row.get('competition'),'basketball')
        item=(start,country,league)
        pairs[pair].append(item)
        for team in pair:by_team[team].append(item)
        if league:by_league[(country,league)].append(item)
    counts=Counter()
    for m in matches:
        if m.get('canonicalId') is not None:counts['matched']+=1;continue
        pair=names(m.get('a'),m.get('b'));start=F['instant'](m.get('start'))
        if not pair or not start:counts['invalid_source_identity']+=1;continue
        country=M['country_key'](m.get('country'))
        league=M['league_key'](m.get('competition'),'basketball')
        exact=pairs.get(pair,[])
        if any(t==start for t,_,_ in exact):reason='same_teams_exact_time_review'
        elif any(abs((t-start).total_seconds())<60 for t,_,_ in exact):reason='same_teams_minute_rounding_review'
        elif exact:reason='same_teams_other_time_review'
        elif country and any(c==country and abs((t-start).total_seconds())<60 for team in pair for t,c,_ in by_team.get(team,[])):
            reason='one_team_same_country_time_review'
        elif country and league and any(abs((t-start).total_seconds())<60 for t,_,_ in by_league.get((country,league),[])):
            reason='same_league_country_time_review'
        else:reason='no_exact_identity_candidate'
        counts[reason]+=1
    return {'canonicalRows':len(rows),'sourceRows':len(matches),'counts':dict(counts),'reviewOnly':True}

def observation_conflicts(old,new,stamp):
    """Compare verified retained finals with a new response without guessing.
    A missing match or missing breakdown alone is not a contradiction.
    The veto applies to enrichment in this run, not to source observations.
    """
    counts=Counter();examples=[];blocked=[];reasons_by_id={};evidence_by_id={}
    def report():
        return {'reviewOnly':True,'counts':dict(sorted(counts.items())),
                'blockedSourceIds':sorted(blocked),'blockedCount':len(blocked),
                'reasonsBySourceId':reasons_by_id,
                'evidenceBySourceId':evidence_by_id,
                'examples':examples[:30],'countsReconciled':sum(counts.values())==len(blocked)}
    if not isinstance(old,dict) or old.get('provider')!='API-Basketball' or old.get('source')!=G['SOURCE'] or old.get('sourceOnly') is not True or old.get('date')!=new.get('date'):return report()
    prior_stamp=F['instant'](old.get('checkedAt'))
    if not prior_stamp or prior_stamp>stamp:return report()
    before=old.get('matches')
    if not isinstance(before,list) or any(not isinstance(f,dict) for f in before):return report()
    ids=Counter(f.get('sourceMatchId') for f in before if isinstance(f.get('sourceMatchId'),str))
    prior={f['sourceMatchId']:f for f in before if isinstance(f.get('sourceMatchId'),str) and ids[f['sourceMatchId']]==1}
    for f in new['matches']:
        sid=f['sourceMatchId'];p=prior.get(sid)
        if not p or p.get('id')!='api-basketball-'+sid or p.get('date')!=new['date'] or p.get('provider')!='API-Basketball' or p.get('source')!=G['SOURCE'] or F['instant'](p.get('checkedAt'))!=prior_stamp:continue
        old_total=F['final'](p);kickoff=F['instant'](p.get('start'))
        if old_total is None or p.get('sourceStatus') not in ('FT','AOT') or p.get('scoreBasis')!='provider_reported' or not kickoff or kickoff>=prior_stamp:continue
        if not all(type(p.get(k)) is int and p[k]>0 for k in ('aId','bId')) or p['aId']==p['bId']:continue
        reason=None
        if any(p.get(k)!=f.get(k) for k in ('aId','bId','leagueId','season')) or kickoff!=F['instant'](f.get('start')):
            reason='source_identity_changed'
        elif f.get('sourceStatus') in ('NS','Q1','Q2','Q3','Q4','HT','OT','BT','LIVE','POST','CANC','SUSP','ABD'):
            reason='final_lifecycle_regression'
        elif f.get('sourceStatus') in ('FT','AOT') and f.get('scoreBasis')=='provider_reported':
            total=F['final'](f)
            if total is not None and old_total!=total:reason='final_total_changed'
            elif total is not None:
                a=G['half_scores'](p['sourceStatus'],old_total,p.get('periodScores'))
                b=G['half_scores'](f['sourceStatus'],total,f.get('periodScores'))
                if a is not None and b is not None and p.get('periodScores')!=f.get('periodScores'):
                    reason='verified_breakdown_changed'
        if reason:
            counts[reason]+=1;blocked.append(sid);reasons_by_id[sid]=reason
            keys=('aId','bId','leagueId','season','start','checkedAt','sourceStatus','status','score','scoreBasis','periodScores','winner')
            evidence_by_id[sid]={'prior':{k:p.get(k) for k in keys},'current':{k:f.get(k) for k in keys}}
            examples.append({'sourceId':sid,'reason':reason,'priorStatus':p.get('sourceStatus'),
                             'currentStatus':f.get('sourceStatus'),'priorCheckedAt':p.get('checkedAt'),
                             'currentCheckedAt':f.get('checkedAt')})
    return report()

CONFLICT_REASONS={'source_identity_changed','final_lifecycle_regression','final_total_changed','verified_breakdown_changed'}

def conflict_queue_path(dist,day):
    # Private tracked runtime state, not a public match board.
    if not isinstance(day,str) or dt.date.fromisoformat(day).isoformat()!=day:raise ValueError('invalid conflict date')
    return dist.parent/'data'/'basketball-observation-conflicts'/(day+'.json')

def read_conflict_state(dist,day):
    path=conflict_queue_path(dist,day)
    try:doc=M['read'](path,None)
    except (OSError,ValueError,EOFError):return {},'unreadable'
    if doc is None:return ({},'invalid') if path.exists() else ({},'missing')
    if not isinstance(doc,dict) or doc.get('version')!=1 or doc.get('date')!=day or not isinstance(doc.get('entries'),dict):return {},'invalid'
    entries=doc['entries']
    for sid,e in entries.items():
        if not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or not isinstance(e,dict):return {},'invalid'
        first=F['instant'](e.get('firstDetectedAt'));last=F['instant'](e.get('lastDetectedAt'))
        reasons=e.get('reasons')
        if not first or not last or last<first or not isinstance(reasons,list) or not reasons or any(not isinstance(v,str) or v not in CONFLICT_REASONS for v in reasons) or len(reasons)!=len(set(reasons)):return {},'invalid'
    receipts=doc.get('resolutions',[])
    if not isinstance(receipts,list):return {},'invalid'
    for receipt in receipts:
        if not isinstance(receipt,dict) or not isinstance(receipt.get('sourceId'),str) or not re.fullmatch(r'[1-9][0-9]*',receipt['sourceId']) or receipt.get('policy')!='original_final_independent_scores24_v1' or not F['instant'](receipt.get('resolvedAt')) or not isinstance(receipt.get('originalConflict'),dict):return {},'invalid'
    return doc,'ok'

def read_conflict_queue(dist,day):
    state,status=read_conflict_state(dist,day)
    return state.get('entries',{}),status

def update_conflict_queue(dist,day,conflicts,stamp):
    """Durable quarantine. A subsequent identical response is not proof that
    a previously contradictory final was corrected. Keep entries until a
    separately verified resolution succeeds. Never erase corrupt state.
    """
    state,status=read_conflict_state(dist,day)
    entries=state.get('entries',{})
    if status not in ('ok','missing'):return entries,status
    if not conflicts['blockedCount']:return entries,status
    # The audit examples are bounded, but every detected ID must be queued.
    reasons=conflicts['reasonsBySourceId']
    for sid,reason in reasons.items():
        prior=entries.get(sid)
        if prior:
            if F['instant'](prior['lastDetectedAt'])>stamp:continue
            entries[sid]={**prior,'lastDetectedAt':stamp.isoformat(),'reasons':sorted(set(prior['reasons'])|{reason}),'lastEvidence':conflicts['evidenceBySourceId'][sid]}
        else:entries[sid]={'firstDetectedAt':stamp.isoformat(),'lastDetectedAt':stamp.isoformat(),'reasons':[reason],
                           'firstEvidence':conflicts['evidenceBySourceId'][sid],'lastEvidence':conflicts['evidenceBySourceId'][sid]}
    # Write the quarantine before replacing the source snapshot, so that an
    # interrupted run cannot lose the only evidence of a contradiction.
    M['save'](conflict_queue_path(dist,day),{**state,'version':1,'date':day,'entries':entries})
    return entries,'ok'

def conflict_queue_summary(entries,status):
    counts=Counter(reason for e in entries.values() for reason in e['reasons'])
    return {'status':status,'activeCount':len(entries) if status in ('ok','missing') else None,
            'reasonCounts':dict(sorted(counts.items())),'releasePolicy':'restored_original_final_with_independent_evidence_or_verified_review',
            'enrichmentBlocked':bool(entries) or status not in ('ok','missing'),
            'allEnrichmentBlocked':status not in ('ok','missing')}

def conflict_recheck_report(entries,status,doc,canonical,now):
    """Re-evaluate every quarantined source ID without releasing it.
    A later coherent observation plus an independent canonical result is
    review evidence only; it is not permission to rewrite a final.
    """
    counts=Counter();examples=[];ids=[]
    if status not in ('ok','missing'):
        return {'status':status,'reviewOnly':True,'activeCount':None,'counts':{},'retryCandidateCount':0,'examples':[]}
    if not entries:return {'status':'ok','reviewOnly':True,'activeCount':0,'counts':{},'retryCandidateCount':0,'retryCandidateSourceIds':[],'examples':[],'countsReconciled':True}
    rows=doc.get('matches',[])
    if not isinstance(rows,list) or any(not isinstance(f,dict) or not isinstance(f.get('sourceMatchId'),str) or (f.get('canonicalId') is not None and not isinstance(f['canonicalId'],str)) for f in rows):rows=[]
    source_ids=Counter(f.get('sourceMatchId') for f in rows)
    by_source={f['sourceMatchId']:f for f in rows if isinstance(f.get('sourceMatchId'),str) and source_ids[f['sourceMatchId']]==1}
    targets=Counter(f.get('canonicalId') for f in rows if f.get('canonicalId'))
    can_ids=Counter(c['id'] for c in canonical)
    by_can={c['id']:c for c in canonical if can_ids[c['id']]==1}
    checked=F['instant'](doc.get('checkedAt'))
    valid_doc=doc.get('provider')=='API-Basketball' and doc.get('source')==G['SOURCE'] and doc.get('sourceOnly') is True and checked and checked<=now
    for sid,e in sorted(entries.items()):
        f=by_source.get(sid);last=F['instant'](e['lastDetectedAt'])
        proof=e.get('firstEvidence')
        prior=proof.get('prior') if isinstance(proof,dict) else None
        reason='awaiting_fresh_observation'
        if not isinstance(prior,dict) or not last or last>now:
            reason='queue_evidence_review'
        elif valid_doc and checked>last and f:
            start=F['instant'](f.get('start'));total=F['final'](f)
            mid=f.get('canonicalId');c=by_can.get(mid)
            if f.get('id')!='api-basketball-'+sid or f.get('provider')!='API-Basketball' or f.get('source')!=G['SOURCE'] or f.get('date')!=doc.get('date') or F['instant'](f.get('checkedAt'))!=checked:
                reason='source_scope_review'
            elif any(prior.get(k)!=f.get(k) for k in ('aId','bId','leagueId','season')) or not start or F['instant'](prior.get('start'))!=start:
                reason='identity_still_conflicting'
            elif total is None or f.get('sourceStatus') not in ('FT','AOT') or f.get('scoreBasis')!='provider_reported' or start>=checked:
                reason='awaiting_verified_final'
            elif not c or targets[mid]!=1 or c.get('date')!=doc.get('date') or F['instant'](c.get('start'))!=start or c.get('provider') not in ('ESPN','Scores24','AiScore','Betapilive'):
                reason='canonical_evidence_review'
            else:
                a,b=(M['textkey'](f.get(k)) for k in ('a','b'));x,y=(M['textkey'](c.get(k)) for k in ('a','b'))
                periods=f.get('periodScores')
                if a and b and a!=b and (a,b)==(y,x):
                    total=total[::-1];periods=periods[::-1] if isinstance(periods,list) else periods
                elif not a or not b or a==b or (a,b)!=(x,y):
                    reason='identity_still_conflicting'
                if reason!='identity_still_conflicting':
                    final=F['final'](c)
                    if final!=total:reason='canonical_final_disagreement'
                    elif f.get('leagueId')=='116' or c.get('periodScoreConflict') or c.get('halfScoreConflict'):
                        reason='canonical_format_or_conflict_review'
                    elif G['half_scores'](f['sourceStatus'],total,periods) is None:
                        reason='awaiting_verified_breakdown'
                    elif F['periods'](c,final)!=periods:
                        reason='canonical_breakdown_review'
                    elif not isinstance(c.get('fieldEvidence'),(dict,type(None))) or (c.get('fieldEvidence') or {}).get('periodScores'):
                        reason='independent_period_evidence_review'
                    else:reason='corroborated_review_candidate'
        counts[reason]+=1
        if reason in ('awaiting_fresh_observation','awaiting_verified_final','awaiting_verified_breakdown','canonical_final_disagreement','canonical_breakdown_review','identity_still_conflicting'):ids.append(sid)
        if len(examples)<30:examples.append({'sourceId':sid,'reason':reason})
    return {'status':'ok','reviewOnly':True,'activeCount':len(entries),'counts':dict(sorted(counts.items())),
            'retryCandidateCount':len(ids),'retryCandidateSourceIds':ids,'examples':examples,
            'countsReconciled':sum(counts.values())==len(entries)}

def resolve_verified_lifecycle_conflicts(dist,day,doc,canonical,stamp,blocked_now):
    """Release only a restored original final with fresh independent evidence.
    Changed identities/finals/periods remain quarantined. A repeated API
    response alone never authorizes release. Persist a receipt atomically
    with removal from active entries before permitting fresh enrichment.
    """
    state,status=read_conflict_state(dist,day)
    entries=state.get('entries',{})
    if status!='ok' or not entries:return entries,status,[]
    if doc.get('date')!=day or doc.get('sport')!='basketball' or doc.get('provider')!='API-Basketball' or doc.get('source')!=G['SOURCE'] or doc.get('sourceOnly') is not True or F['instant'](doc.get('checkedAt'))!=stamp:return entries,status,[]
    source=doc['matches'];source_ids=Counter(f['sourceMatchId'] for f in source)
    targets=Counter(f.get('canonicalId') for f in source if f.get('canonicalId'))
    canonical_ids=Counter(c['id'] for c in canonical)
    by_can={c['id']:c for c in canonical if canonical_ids[c['id']]==1}
    receipts=[]
    for f in source:
        sid=f['sourceMatchId'];entry=entries.get(sid)
        if not entry or sid in blocked_now or entry['reasons']!=['final_lifecycle_regression'] or source_ids[sid]!=1:continue
        last=F['instant'](entry['lastDetectedAt'])
        if not last or stamp<=last:continue
        proof=entry.get('firstEvidence');prior=proof.get('prior') if isinstance(proof,dict) else None
        if not isinstance(prior,dict) or F['final'](prior) is None:continue
        fields=('aId','bId','leagueId','season','sourceStatus','score','scoreBasis','periodScores','winner')
        if any(prior.get(k)!=f.get(k) for k in fields) or f.get('leagueId')=='116' or f.get('sourceStatus') not in ('FT','AOT') or f.get('scoreBasis')!='provider_reported':continue
        start=F['instant'](f.get('start'));observed=F['instant'](prior.get('checkedAt'))
        if not start or start!=F['instant'](prior.get('start')) or start.astimezone(TZ).date().isoformat()!=day or not observed or not start<observed<=last<stamp:continue
        if not all(type(f.get(k)) is int and f[k]>0 for k in ('aId','bId')) or f['aId']==f['bId']:continue
        if f.get('id')!='api-basketball-'+sid or f.get('date')!=day or f.get('provider')!='API-Basketball' or f.get('source')!=G['SOURCE'] or F['instant'](f.get('checkedAt'))!=stamp:continue
        mid=f.get('canonicalId');c=by_can.get(mid)
        if not c or targets[mid]!=1 or c.get('provider')!='Scores24' or c.get('date')!=day or F['instant'](c.get('start'))!=start or c.get('periodScoreConflict') or c.get('halfScoreConflict'):continue
        # Require native result provenance from the independent source.
        checked=F['instant'](c.get('checkedAt'));url=c.get('source')
        ctxs=c.get('sourceContexts')
        if not checked or not last<checked<=stamp or not isinstance(url,str) or not re.fullmatch(r'https://scores24\.live/en/basketball/m-[A-Za-z0-9-]+',url) or not isinstance(ctxs,list):continue
        contexts=[v for v in ctxs if isinstance(v,dict) and v.get('provider')=='Scores24']
        if len(contexts)!=1:continue
        ctx=contexts[0];team_ids=[c.get('aId'),c.get('bId')]
        if not all(isinstance(v,str) and v for v in team_ids) or team_ids[0]==team_ids[1]:continue
        if ctx.get('source')!=url or ctx.get('teamIds')!=team_ids or ctx.get('sourceTeamIds')!=team_ids or ctx.get('leagueName')!=c.get('competition') or mid!='scores24-basketball-'+str(ctx.get('providerMatchId')):continue
        evidence=c.get('fieldEvidence')
        if evidence is not None and (not isinstance(evidence,dict) or any(k in evidence for k in ('score','winner','periodScores'))):continue
        country=M['country_key'](f.get('country'));scope=(country,f.get('leagueId'),f.get('competition'))
        identity={'country':f.get('country'),'league':f.get('competition'),'leagueId':f.get('leagueId'),'season':f.get('season')}
        if not country or country!=M['country_key'](c.get('country')):continue
        if not (c.get('competition') in I['BASKETBALL_SCOPED_LEAGUES'].get(scope,()) or I['basketball_country_qualified_league'](identity,c)):continue
        if not I['basketball_special_scope'](identity,c,scope) or not I['basketball_ncaa_gender_ok'](identity,c) or not M['compatible_context'](identity,c):continue
        a,b=(M['textkey'](f.get(k)) for k in ('a','b'));x,y=(M['textkey'](c.get(k)) for k in ('a','b'))
        if not a or not b or a==b:continue
        total=F['final'](f);periods=f.get('periodScores')
        if total is None or G['half_scores'](f['sourceStatus'],total,periods) is None:continue
        if (a,b)==(y,x):total=total[::-1];periods=periods[::-1]
        elif (a,b)!=(x,y):continue
        if F['final'](c)!=total or F['periods'](c,total)!=periods:continue
        halves=G['half_scores'](f['sourceStatus'],total,periods)
        if c.get('halfScores') not in (None,[],[[],[]],halves):continue
        receipts.append({'sourceId':sid,'canonicalId':mid,'policy':'original_final_independent_scores24_v1',
                         'resolvedAt':stamp.isoformat(),'sourceCheckedAt':f['checkedAt'],'canonicalCheckedAt':c['checkedAt'],
                         'canonicalSource':url,'score':total,'periodScores':periods,'originalConflict':entry})
    if not receipts:return entries,status,[]
    released={v['sourceId'] for v in receipts}
    remaining={sid:e for sid,e in entries.items() if sid not in released}
    M['save'](conflict_queue_path(dist,day),{**state,'entries':remaining,'resolutions':state.get('resolutions',[])+receipts})
    return remaining,'ok',sorted(released)

def conflict_retry_count(dist,day,now):
    entries,status=read_conflict_queue(dist,day)
    if not entries or status!='ok':return 0
    doc,ss=P['read_input'](M['read'],dist/'basketball-api'/(day+'.json.gz'),day,'matches')
    board,cs=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
    return conflict_recheck_report(entries,status,doc if ss=='ok' else {},board.get('matches',[]) if cs=='ok' else [],now)['retryCandidateCount']

def preview_canonical_standings(dist,board,doc,now,blocked_source_ids=()):
    """Read-only current-table candidates for scheduled canonical fixtures.
    Re-resolve the whole source board, respect orientation and quarantine;
    never reinterpret latest standings as ranks at the historical kickoff.
    """
    counts=Counter();candidates=[]
    def report(status):
        return {'status':status,'reviewOnly':True,'counts':dict(counts),'candidates':candidates}
    if not isinstance(board,dict) or not isinstance(doc,dict):return report('invalid_input')
    day=board.get('date')
    if board.get('sport')!='basketball' or doc.get('sport')!='basketball' or not day or doc.get('date')!=day or doc.get('provider')!='API-Basketball' or doc.get('source')!=G['SOURCE'] or doc.get('sourceOnly') is not True:return report('invalid_scope')
    stamp=F['instant'](doc.get('checkedAt'))
    if not stamp or not stamp<=now or (now-stamp).total_seconds()>86400:return report('source_snapshot_stale_or_invalid')
    rows=board.get('matches');source=doc.get('matches')
    if not isinstance(rows,list) or not isinstance(source,list) or any(not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'] for r in rows):return report('invalid_rows')
    normalized=[];by_id={}
    for f in source:
        if not isinstance(f,dict):return report('invalid_source_rows')
        sid=f.get('sourceMatchId');t=F['instant'](f.get('start'))
        if not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or sid in by_id or f.get('id')!='api-basketball-'+sid or f.get('provider')!='API-Basketball' or f.get('source')!=G['SOURCE'] or f.get('date')!=day or F['instant'](f.get('checkedAt'))!=stamp or not t or t.astimezone(TZ).date().isoformat()!=day:return report('invalid_source_identity')
        if not all(isinstance(f.get(k),str) and f[k].strip() for k in ('a','b','competition','leagueId','season')) or not re.fullmatch(r'[1-9][0-9]*',f['leagueId']) or not M['identity'](f['a'],f['b'],f['start']):return report('invalid_source_fields')
        by_id[sid]=f
        normalized.append({'id':sid,'home':f['a'],'away':f['b'],'homeId':f.get('aId'),'awayId':f.get('bId'),'league':f['competition'],'leagueId':f['leagueId'],'season':f['season'],'country':f.get('country'),'kickoff_utc':f['start'],'status':f.get('sourceStatus'),'reportedTotal':f.get('score') if f.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']})
    _,links,_=I['resolve_games'](normalized,rows,'basketball')
    ids=Counter(r['id'] for r in rows)
    canonical={r['id']:r for r in rows if ids[r['id']]==1}
    project=runpy.run_path(str(ROOT/'scripts/api-basketball-standings.py'))['project_fixture_standings']
    standings_cache={}
    verified=runpy.run_path(str(ROOT/'scripts/sports-statistics.py'))['basketball_verified_record']
    for sid,f in by_id.items():
        if f.get('sourceStatus')!='NS' or f.get('status')!='scheduled' or F['instant'](f['start'])<=now:continue
        counts['scheduledSourceRows']+=1
        if sid in blocked_source_ids:counts['quarantined']+=1;continue
        bound=links.get(sid)
        if not bound:counts['unmatched']+=1;continue
        row=canonical.get(bound['id'])
        if not row or row.get('date')!=day or row.get('status')!='scheduled' or row.get('sourceConflicts') or type(bound.get('_movioddsReversed')) is not bool or F['instant'](row.get('start'))!=F['instant'](f['start']) or f.get('canonicalId') not in (None,row['id']):counts['identity_review']+=1;continue
        counts['matchedScheduledRows']+=1
        pair=project(dist,f,now,standings_cache)
        if bound['_movioddsReversed']:pair=pair[::-1]
        old=row.get('standings') or [None,None]
        if not isinstance(old,list) or len(old)!=2:counts['invalid_canonical_standings']+=1;continue
        for i,s in enumerate(pair):
            if not s:counts['no_scoped_table_side']+=1;continue
            prior=old[i] if isinstance(old[i],dict) else {}
            fields=[]
            if not (type(prior.get('rank')) in (int,float) and prior['rank']>0 and prior['rank']<1e9 and int(prior['rank'])==prior['rank']) and s.get('rank') is not None:fields.append('rank')
            if not verified(prior) and s.get('winPct') is not None:fields.append('record')
            if fields:
                counts.update('candidate_'+k for k in fields)
                candidates.append({'canonicalId':row['id'],'sourceMatchId':sid,'side':i,'fields':fields,'standing':s})
    return report('ok')

def recover_retained_results(board,doc,now,blocked_source_ids=()):
    """Recover only independently corroborated missing result fields.
    Re-resolve the whole retained response; never trust stale canonical IDs
    or mark old observations as fresh. Caller controls persistence.
    """
    counts=Counter();changes=[]
    def report(status):
        return {'status':status,'counts':dict(counts),'changedFixtures':len(changes),'changes':changes}
    if not isinstance(board,dict) or not isinstance(doc,dict):return report('invalid_input')
    day=board.get('date')
    if board.get('sport')!='basketball' or doc.get('sport')!='basketball' or not day or doc.get('date')!=day or doc.get('provider')!='API-Basketball' or doc.get('source')!=G['SOURCE'] or doc.get('sourceOnly') is not True:return report('invalid_scope')
    stamp=F['instant'](doc.get('checkedAt'))
    if not stamp or stamp>now:return report('invalid_snapshot_time')
    rows=board.get('matches');source=doc.get('matches')
    if not isinstance(rows,list) or not isinstance(source,list) or not source:return report('invalid_rows')
    if any(not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'] for r in rows):return report('invalid_canonical_rows')
    normalized=[];by_id={}
    for f in source:
        if not isinstance(f,dict):return report('invalid_source_rows')
        sid=f.get('sourceMatchId');t=F['instant'](f.get('start'))
        if not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or sid in by_id or f.get('id')!='api-basketball-'+sid or f.get('provider')!='API-Basketball' or f.get('source')!=G['SOURCE'] or f.get('date')!=day or F['instant'](f.get('checkedAt'))!=stamp or not t or t.astimezone(TZ).date().isoformat()!=day:return report('invalid_source_identity')
        if not all(isinstance(f.get(k),str) and f[k].strip() for k in ('a','b','competition','leagueId','season')) or not re.fullmatch(r'[1-9][0-9]*',f['leagueId']) or not M['identity'](f['a'],f['b'],f['start']):return report('invalid_source_fields')
        by_id[sid]=f
        normalized.append({'id':sid,'home':f['a'],'away':f['b'],'homeId':f.get('aId'),'awayId':f.get('bId'),'league':f['competition'],'leagueId':f['leagueId'],'season':f['season'],'country':f.get('country'),'kickoff_utc':f['start'],'status':f.get('sourceStatus'),'reportedTotal':f.get('score') if f.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']})
    _,links,_=I['resolve_games'](normalized,rows,'basketball')
    ids=Counter(r['id'] for r in rows)
    canonical={r['id']:r for r in rows if ids[r['id']]==1}
    for sid,f in by_id.items():
        if f.get('sourceStatus') not in ('FT','AOT'):continue
        counts['finalSourceRows']+=1
        if sid in blocked_source_ids:counts['observation_conflict_deferred']+=1;continue
        if f['leagueId']=='116':counts['ncaa_men_format_excluded']+=1;continue
        bound=links.get(sid)
        if not bound:counts['unmatched']+=1;continue
        row=canonical.get(bound['id'])
        if not row or row.get('date')!=day or row.get('status')!='completed' or row.get('sourceConflicts') or type(bound.get('_movioddsReversed')) is not bool or F['instant'](row.get('start'))!=F['instant'](f['start']) or f.get('canonicalId') not in (None,row['id']):counts['canonical_identity_or_lifecycle_review']+=1;continue
        total=f.get('score');periods=f.get('periodScores')
        if f.get('status')!='completed' or f.get('scoreBasis')!='provider_reported' or F['final'](f)!=total or F['instant'](f['start'])>=stamp or not all(type(f.get(k)) is int and f[k]>0 for k in ('aId','bId')) or f['aId']==f['bId'] or G['half_scores'](f['sourceStatus'],total,periods) is None:counts['source_evidence_review']+=1;continue
        if bound['_movioddsReversed']:total=total[::-1];periods=periods[::-1]
        proof={'provider':'API-Basketball','source':G['SOURCE'],'checkedAt':f['checkedAt'],'sourceMatchId':sid,'basis':'authorized_exact_fixture','recoveryMode':'retained_source_snapshot'}
        updated=G['recover_result_fields'](row,sid,total,periods,f['sourceStatus'],proof,f['scoreBasis'])
        if updated:
            counts.update(updated)
            changes.append({'sourceId':sid,'canonicalId':row['id'],'fields':sorted(updated)})
        else:counts['unchanged_or_conflict']+=1
    return report('ok')

def result_completeness(rows,day):
    """Measure completed canonical result fields, not total fixture coverage.
    Read-only, disjoint completeness states; never guess regulation format.
    """
    counts=Counter();groups=defaultdict(Counter);providers=defaultdict(Counter);pending=[]
    ids=Counter(r.get('id') for r in rows)
    for r in rows:
        if r.get('status')!='completed':continue
        mid=r.get('id')
        league=M['textkey'](r.get('competition'));gender=M['textkey'](r.get('gender'))
        ncaa_men=league in ('ncaamensbasketball','ncaamen','mensncaabasketball','ncaam') or (league=='ncaa' and gender in ('men','male','m'))
        group='NCAA Men' if ncaa_men else 'Other'
        total=F['final'](r)
        if not isinstance(mid,str) or not mid or ids[mid]!=1 or r.get('date')!=day:reason='identity_review'
        elif r.get('sourceConflicts') or r.get('periodScoreConflict') or r.get('halfScoreConflict'):reason='conflict_review'
        elif total is None:reason='invalid_final'
        else:
            periods=F['periods'](r,total)
            halves=r.get('halfScores')
            # The existing ESPN format verifier also validates multiple
            # overtimes for NBA, WNBA and women's NCAA. Do not treat a
            # confirmed multi-OT game as an unknown competition format.
            probe={**r,'halfScores':None,'fieldEvidence':dict(r.get('fieldEvidence') or {})} if isinstance(r.get('fieldEvidence'),(dict,type(None))) and isinstance(r.get('sourceContexts'),list) else None
            verified=probe is not None and F['espn_regulation_halves'](probe)
            if verified and (not ncaa_men or probe.get('halfScoreBasis')=='reported_halves'):
                expected=probe.get('halfScores')
                reason='complete' if halves==expected else 'missing_halves' if halves in (None,[],[[],[]]) else 'conflict_review'
            elif ncaa_men:reason='format_unverified'
            elif periods is None:reason='missing_or_invalid_periods'
            elif len(periods[0]) not in (4,5):reason='format_unverified'
            else:
                expected=G['half_scores']('FT' if len(periods[0])==4 else 'AOT',total,periods)
                if expected is None:reason='format_unverified'
                elif halves in (None,[],[[],[]]):reason='missing_halves'
                elif halves!=expected:reason='conflict_review'
                else:reason='complete'
        provider=r.get('provider')
        if provider not in ('ESPN','Scores24','AiScore','Betapilive','API-Basketball'):provider='Other/unknown'
        counts[reason]+=1;groups[group][reason]+=1;providers[provider][reason]+=1
        if reason!='complete' and isinstance(mid,str) and mid and ids[mid]==1:
            pending.append({'canonicalId':mid,'reason':reason,'group':group})
    denominator=sum(counts.values())
    return {'status':'ok','reviewOnly':True,'date':day,'completedRows':denominator,
            'completeRows':counts['complete'],'incompleteOrReviewRows':denominator-counts['complete'],
            'completePct':round(100*counts['complete']/denominator,2) if denominator else None,
            'counts':dict(sorted(counts.items())),'groups':{k:dict(sorted(v.items())) for k,v in sorted(groups.items())},
            'providerGroups':{k:dict(sorted(v.items())) for k,v in sorted(providers.items())},
            'pendingExamples':sorted(pending,key=lambda e:(e['reason'],e['canonicalId']))[:30],
            'countsReconciled':denominator==sum(sum(v.values()) for v in groups.values())}

RECOVERY_FIELDS=('country','round','periodScores','halfScores')

def verify_recovery_delta(before,after,fresh,retained,stamp,prior_stamp,blocked):
    """Validate the complete proposed canonical write, not just a counter.
    Every changed field must have corresponding source provenance and the
    reported recovery count. All other fields and fixture order are frozen.
    """
    if {k:v for k,v in before.items() if k!='matches'}!={k:v for k,v in after.items() if k!='matches'}:return False
    old=before.get('matches',[]);new=after.get('matches',[])
    if len(old)!=len(new):return False
    ids=Counter(r['id'] for r in old)
    retained_actual=Counter();fresh_actual=Counter();seen_retained=set()
    retained_targets={}
    for change in retained.get('changes',[]):
        mid=change['canonicalId']
        if mid in retained_targets:return False
        retained_targets[mid]=change
    for prior,row in zip(old,new):
        if prior==row:continue
        mid=prior['id']
        if ids[mid]!=1 or row.get('id')!=mid:return False
        fields={k for k in RECOVERY_FIELDS if prior.get(k)!=row.get(k)}
        if not fields:return False
        permitted=fields|{'fieldEvidence'}
        if 'country' in fields:permitted.add('countryBasis')
        if 'halfScores' in fields:permitted.add('halfScoreBasis')
        if {k:v for k,v in prior.items() if k not in permitted}!={k:v for k,v in row.items() if k not in permitted}:return False
        previous=prior.get('fieldEvidence') or {};current=row.get('fieldEvidence')
        if not isinstance(previous,dict) or not isinstance(current,dict):return False
        if {k:v for k,v in previous.items() if k not in fields}!={k:v for k,v in current.items() if k not in fields}:return False
        if 'country' in fields and (prior.get('country') or row.get('countryBasis')!='league'):return False
        if 'round' in fields and prior.get('round'):return False
        if 'periodScores' in fields and F['periods'](prior,F['final'](prior)) is not None:return False
        if 'halfScores' in fields and (prior.get('halfScores') not in (None,[],[[],[]]) or row.get('halfScoreBasis')!='verified_quarter_sum'):return False
        if fields&{'periodScores','halfScores'}:
            final=F['final'](row);periods=F['periods'](row,final)
            if not periods or len(periods[0]) not in (4,5):return False
            if 'periodScores' in fields:
                if not G['compatible_period_prefix'](prior,periods):return False
            halves=G['half_scores']('FT' if len(periods[0])==4 else 'AOT',final,periods)
            if halves is None or row.get('halfScores')!=halves:return False
        observed_retained=set()
        for k in fields:
            proof=current.get(k)
            if not isinstance(proof,dict) or proof.get('provider')!='API-Basketball' or proof.get('source')!=G['SOURCE'] or proof.get('basis')!='authorized_exact_fixture':return False
            sid=proof.get('sourceMatchId')
            if not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or sid in blocked:return False
            observed=F['instant'](proof.get('checkedAt'))
            if proof.get('recoveryMode')=='retained_source_snapshot':
                target=retained_targets.get(mid)
                if k not in ('periodScores','halfScores') or not target or target['sourceId']!=sid or observed!=prior_stamp or not observed or observed>stamp:return False
                observed_retained.add(k);retained_actual[k]+=1
            elif proof.get('recoveryMode') is None and observed==stamp:fresh_actual[k]+=1
            else:return False
        if observed_retained!=set(retained_targets.get(mid,{}).get('fields',[])):return False
        if observed_retained:seen_retained.add(mid)
    if retained.get('changedFixtures',0)!=len(retained_targets) or seen_retained!=set(retained_targets):return False
    return all(fresh_actual[k]==fresh.get(k,0) and retained_actual[k]==retained.get('counts',{}).get(k,0) for k in RECOVERY_FIELDS)

def recovery_receipt_path(dist,day):
    if not isinstance(day,str) or dt.date.fromisoformat(day).isoformat()!=day:raise ValueError('invalid receipt date')
    return dist.parent/'data'/'basketball-recovery-receipts'/(day+'.json')

def read_recovery_receipts(dist,day):
    path=recovery_receipt_path(dist,day)
    try:state=M['read'](path,None)
    except (OSError,ValueError,EOFError):return {},'unreadable'
    if state is None:return {},'invalid' if path.exists() else 'missing'
    if not isinstance(state,dict) or state.get('version')!=1 or state.get('date')!=day or not isinstance(state.get('fixtures'),dict):return {},'invalid'
    for mid,entry in state['fixtures'].items():
        if not isinstance(mid,str) or not mid or not isinstance(entry,dict) or not isinstance(entry.get('identity'),dict) or not isinstance(entry.get('fields'),dict) or not entry['fields']:return {},'invalid'
        for k,field in entry['fields'].items():
            if k not in RECOVERY_FIELDS or not isinstance(field,dict) or 'value' not in field or not isinstance(field.get('evidence'),dict) or not F['instant'](field.get('verifiedAt')):return {},'invalid'
            proof=field['evidence'];sid=proof.get('sourceMatchId')
            if proof.get('provider')!='API-Basketball' or proof.get('source')!=G['SOURCE'] or proof.get('basis')!='authorized_exact_fixture' or not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or not F['instant'](proof.get('checkedAt')):return {},'invalid'
    return state['fixtures'],'ok'

def receipt_identity(row):
    return {k:row.get(k) for k in ('date','start','a','b','competition','gender','aId','bId','status','score','winner')}

def audit_recovery_receipts(receipts,status,rows,now):
    """Read-only persistence audit; a missing or changed field is not a
    license to restore stale evidence or overwrite an independent result.
    """
    if status not in ('ok','missing'):return {'status':status,'reviewOnly':True,'trackedFields':None,'counts':{},'examples':[]}
    ids=Counter(r.get('id') for r in rows)
    by_id={r['id']:r for r in rows if ids[r['id']]==1}
    counts=Counter();examples=[]
    for mid,entry in sorted(receipts.items()):
        row=by_id.get(mid)
        for k,field in sorted(entry['fields'].items()):
            if F['instant'](field['verifiedAt'])>now:reason='future_receipt_review'
            elif ids[mid]>1:reason='duplicate_fixture_review'
            elif not row:reason='fixture_missing'
            elif receipt_identity(row)!=entry['identity'] or row.get('sourceConflicts') or row.get('periodScoreConflict') or row.get('halfScoreConflict'):reason='identity_or_result_review'
            elif row.get(k) in (None,'',[],[[],[]]):reason='field_missing'
            elif row.get(k)!=field['value']:reason='field_changed_review'
            elif not isinstance(row.get('fieldEvidence'),dict) or row['fieldEvidence'].get(k)!=field['evidence']:reason='provenance_changed_review'
            elif k=='halfScores' and row.get('halfScoreBasis')!='verified_quarter_sum':reason='provenance_changed_review'
            elif k=='country' and row.get('countryBasis')!='league':reason='provenance_changed_review'
            else:reason='retained'
            counts[reason]+=1
            if reason!='retained' and len(examples)<30:examples.append({'canonicalId':mid,'field':k,'reason':reason})
    total=sum(len(e['fields']) for e in receipts.values())
    return {'status':'ok','reviewOnly':True,'trackedFixtures':len(receipts),'trackedFields':total,
            'retainedFields':counts['retained'],'reviewFields':total-counts['retained'],
            'counts':dict(sorted(counts.items())),'examples':examples,'countsReconciled':sum(counts.values())==total}

def record_verified_recovery_receipts(dist,day,before,after,stamp):
    """Called only after protected-field validation and exact readback.
    Do not erase prior evidence when a later observation disagrees.
    """
    receipts,status=read_recovery_receipts(dist,day)
    if status not in ('ok','missing'):return receipts,status,0
    added=0
    for prior,row in zip(before['matches'],after['matches']):
        mid=row['id'];identity=receipt_identity(row)
        entry=receipts.get(mid)
        if entry and entry['identity']!=identity:continue
        for k in RECOVERY_FIELDS:
            if prior.get(k)==row.get(k):continue
            proof=(row.get('fieldEvidence') or {}).get(k)
            if not isinstance(proof,dict) or proof.get('provider')!='API-Basketball':continue
            if not entry:entry={'identity':identity,'fields':{}};receipts[mid]=entry
            if k in entry['fields']:continue
            entry['fields'][k]={'value':copy.deepcopy(row[k]),'evidence':copy.deepcopy(proof),'verifiedAt':stamp.isoformat()}
            added+=1
    if added:
        M['save'](recovery_receipt_path(dist,day),{'version':1,'date':day,'fixtures':receipts})
        status='ok'
    return receipts,status,added

def publish(dist,games,day,stamp):
    p=dist/'sports-daily'/'basketball'/(day+'.json.gz')
    board,input_status=P['read_input'](M['read'],p,day,'matches')
    rows=board.get('matches',[])
    doc=snapshot(games,rows,day,stamp)
    # Expose independent source standings, never canonical match-time ranks.
    standing_module=runpy.run_path(str(ROOT/'scripts/api-basketball-standings.py'))
    standings=standing_module['project_fixture_standings']
    historical=standing_module['historical_fixture_standings']
    ranked=records=0
    standings_cache={}
    historical_cache={}
    historical_eligible=historical_ranked=historical_pairs=0
    for fixture in doc['matches']:
        pair=standings(dist,fixture,stamp,standings_cache)
        if any(pair):fixture['sourceStandings']=pair
        ranked+=sum(bool(r and r.get('rank')) for r in pair)
        records+=sum(bool(r and r.get('winPct') is not None) for r in pair)
        # Independent pre-kickoff evidence only; never modify canonical ranks.
        if fixture.get('status')=='completed':
            historical_eligible+=2
            try:
                pre=historical(dist,fixture,stamp,historical_cache)
            except (OSError,ValueError,TypeError,KeyError,EOFError):
                pre=[None,None]
            if any(pre):fixture['historicalRanks']=pre
            historical_ranked+=sum(v is not None for v in pre)
            historical_pairs+=int(all(pre))
    doc['historicalStandingCoverage']={'eligibleSides':historical_eligible,'rankedSides':historical_ranked,'bothRankedFixtures':historical_pairs,'basis':'observed_native_standings_before_kickoff','maxAgeHours':24}
    doc['sourceStandingCoverage']={'eligibleSides':2*len(doc['matches']),'rankedSides':ranked,'recordSides':records,'basis':'latest_source_only_table_not_at_kickoff'}
    # Retain prior good snapshots on an empty/invalid response, not a fabricated
    # new checkedAt. A nonempty successful source board is independent evidence.
    out=dist/'basketball-api'/(day+'.json.gz')
    old,old_status=P['read_input'](M['read'],out,day,'matches')
    decision=snapshot_write_decision(old if old_status=='ok' else {},doc,stamp)
    saved=decision in ('new_snapshot','replace_snapshot')
    conflicts=observation_conflicts(old if old_status=='ok' else {},doc,stamp)
    queue,queue_status=update_conflict_queue(dist,day,conflicts,stamp)
    queue_ok=queue_status in ('ok','missing')
    blocked=set(conflicts['blockedSourceIds'])|set(queue)
    # Fail closed on corrupt state: retaining the source keeps the original
    # comparison available, and neither enrichment path may bypass quarantine.
    if not queue_ok:saved=False;decision='conflict_queue_unavailable'
    released=[]
    if saved:
        M['save'](out,doc)
        if queue_ok and input_status=='ok':
            queue,queue_status,released=resolve_verified_lifecycle_conflicts(dist,day,doc,rows,stamp,set(conflicts['blockedSourceIds']))
            queue_ok=queue_status in ('ok','missing')
            blocked=set(conflicts['blockedSourceIds'])|set(queue)
    before=copy.deepcopy(board)
    receipts,receipt_status=read_recovery_receipts(dist,day)
    integrity_before=audit_recovery_receipts(receipts,receipt_status,rows,stamp) if input_status=='ok' else {'status':'canonical_unavailable','reviewOnly':True}
    receipt_added=0
    recovery=G['apply'](board,games,stamp,blocked) if rows and queue_ok and decision!='newer_snapshot_retained' else {}
    # Fresh validated fields take precedence. A previous independent source
    # observation can fill still-missing fields when the canonical final is
    # now available, even if the newest provider response omits that match.
    # Preserve its original observation time and re-resolve the identity.
    retained_recovery={'status':'not_available','changedFixtures':0,'counts':{}}
    if queue_ok and input_status=='ok' and old_status=='ok':
        retained_recovery=recover_retained_results(board,old,stamp,blocked|set(released))
    proposed=any(recovery.get(k,0) for k in RECOVERY_FIELDS) or retained_recovery.get('changedFixtures',0) or before!=board
    verification={'status':'no_change','protectedFieldsVerified':None,'readbackVerified':None,'canonicalSaved':False}
    if proposed:
        valid=verify_recovery_delta(before,board,recovery,retained_recovery,stamp,F['instant'](old.get('checkedAt')),blocked)
        verification['protectedFieldsVerified']=valid
        if not valid:
            verification['status']='protected_field_validation_failed'
            board=before;rows=board.get('matches',[])
        else:
            M['save'](p,board)
            persisted,readback_status=P['read_input'](M['read'],p,day,'matches')
            verified=readback_status=='ok' and persisted==board
            verification.update(status='verified' if verified else 'canonical_readback_failed',readbackVerified=verified,canonicalSaved=verified)
            if verified:
                receipts,receipt_status,receipt_added=record_verified_recovery_receipts(dist,day,before,persisted,stamp)
            if not verified:
                # Report only the actual persisted board, never proposed values.
                input_status=readback_status
                board=persisted;rows=board.get('matches',[])
    integrity_after=audit_recovery_receipts(receipts,receipt_status,rows,stamp) if input_status=='ok' else {'status':'canonical_unavailable','reviewOnly':True}
    integrity={'before':integrity_before,'after':integrity_after,'newReceiptFields':receipt_added,'receiptInputStatus':receipt_status}
    recheck=conflict_recheck_report(queue,queue_status,doc if saved else old,rows,stamp)
    completeness=result_completeness(rows,day) if input_status=='ok' else {'status':'canonical_unavailable','reviewOnly':True,'completePct':None}
    return {'sourceCount':doc['sourceCount'],'normalized':len(doc['matches']),'matched':doc['counts'].get('matched',0),'reasons':doc['counts'],'saved':saved,'sourceSnapshotStatus':decision,'previousSourceInputStatus':old_status,'canonicalInputStatus':input_status,'gameRecovery':recovery,'retainedRecovery':retained_recovery,'recoveryVerification':verification,'crossRunIntegrity':integrity,'observationConflicts':{k:v for k,v in conflicts.items() if k!='evidenceBySourceId'},'conflictQueue':conflict_queue_summary(queue,queue_status),'conflictRecheck':recheck,'conflictResolution':{'releasedCount':len(released),'releasedSourceIds':released,'policy':'original_final_independent_scores24_v1'},'resultCompleteness':completeness,'mappingDiagnostics':mapping_diagnostics(doc['matches'],rows,day) if input_status=='ok' else {'status':'canonical_unavailable','reviewOnly':True}}
