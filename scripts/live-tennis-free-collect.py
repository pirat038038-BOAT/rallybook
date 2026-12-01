"""Private diagnostic collector for Live Tennis API's direct FREE key.
Reference: https://docs.livetennisapi.com/reference.html
No paid endpoints, public writes, or automatic subscriptions.
"""
import datetime as dt
import json
import math
import os
import pathlib
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'live-tennis-private-output'
BASE='https://api.livetennisapi.com/api/public/v1'
TZ=ZoneInfo('Asia/Bangkok')
CAP=96
LIMIT=200

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def obj(x):return x if isinstance(x,dict) else {}
def integer(x):return type(x) is int and x>=0
def ident(x):return integer(x) and x>0
def named(x):return isinstance(x,str) and bool(x.strip())
def instant(x):
    try:
        if not isinstance(x,str):return None
        t=dt.datetime.fromisoformat(x.replace('Z','+00:00'))
        return t if t.tzinfo is not None else None
    except ValueError:return None

def usage(data):
    limits=obj(data.get('limits')); today=obj(data.get('today'))
    calls,errors,remaining=(today.get(k) for k in ('calls','errors','remaining_day'))
    if data.get('tier')!='free' or data.get('base_tier')!='free' or limits.get('per_day')!=100:
        raise ValueError('free tier not confirmed')
    if not all(integer(v) for v in (calls,errors,remaining)) or errors>calls or remaining!=max(0,100-(calls-errors)):
        raise ValueError('unknown daily balance')
    return {'servedToday':calls-errors,'providerRemaining':remaining,'safeRemaining':max(0,CAP-(calls-errors))}

def get(path,params,key,history_approved=False):
    # Only the separately approved free history sample is allowed beyond core FREE routes.
    if path not in ('/usage','/fixtures','/matches','/players','/tournaments') and not re.fullmatch(r'/(?:players|matches)/[1-9][0-9]*',path) and not (history_approved and path=='/history/matches'):
        raise ValueError('route not allowed')
    if path=='/history/matches' and (not history_approved or set(params)!={'from','to','limit','offset'} or params['limit']!=LIMIT or params['offset']!=0):raise ValueError('history sample not allowed')
    if path=='/matches' and params.get('status') not in ('live','upcoming'):raise ValueError('status not allowed')
    req=urllib.request.Request(BASE+path+('?' +urllib.parse.urlencode(params) if params else ''),
        headers={'X-API-Key':key,'Accept':'application/json'})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as r:
        raw=r.read(8_000_001)
    if len(raw)>8_000_000:raise ValueError('response too large')
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get('error'):raise ValueError('unexpected response')
    return data

def pagination(data):
    meta=obj(data.get('meta'))
    return {'pageCount':meta.get('count') if integer(meta.get('count')) else None,
            'providerTotal':meta.get('total') if integer(meta.get('total')) else None,
            'hasMore':meta.get('has_more') if type(meta.get('has_more')) is bool else None,
            'offset':meta.get('offset') if integer(meta.get('offset')) else None,
            'limit':meta.get('limit') if ident(meta.get('limit')) else None}

def next_page(data,requested_offset=0):
    p=pagination(data)
    if p['hasMore'] is True and p['offset']==requested_offset and p['limit']==LIMIT:
        return requested_offset+LIMIT
    return None

def unique_rows(data):
    rows=data.get('data')
    if not isinstance(rows,list):raise ValueError('missing list')
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and ident(r.get('id')))
    valid=[r for r in rows if isinstance(r,dict) and ident(r.get('id')) and ids[r['id']]==1]
    return valid,{'rowsReturned':len(rows),'validRows':len(valid),'rejectedRows':len(rows)-len(valid),**pagination(data)}

def fields_report(counts,fields,n):
    return {'fieldsPresent':{k:counts[k] for k in fields},'fieldsMissing':{k:n-counts[k] for k in fields},
            'coveragePct':{k:round(100*counts[k]/n,2) if n else None for k in fields}}

def date_only(v):
    if not isinstance(v,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',v):return None
    try:return dt.date.fromisoformat(v)
    except ValueError:return None

ROUND_CODES=frozenset(('F','SF','QF','R16','R32','R64','R128','RR','BR','Q','Q1','Q2','Q3','Q4','ER'))

def round_evidence(row):
    q=row.get('is_qualifying')
    # Qualifying is published under main-draw round codes; don't turn a
    # main-draw-looking code into a confirmed qualifying round.
    if q is True:return named(row.get('round_label'))
    if q is False:return row.get('round_code') in ROUND_CODES
    return False

def fixtures(data):
    rows,report=unique_rows(data)
    fields=('tournament','round','round_code','round_label','surface','gender','is_qualifying','player1_id','player2_id','player1_name','player2_name','match_id','start_time','event_date','created_at','updated_at','reason')
    counts=Counter(); dates=Counter(); tours=Counter(); statuses=Counter(); source_dates=Counter(); reasons=Counter(); qualifying=Counter(); calendar_quality=Counter(); round_quality=Counter()
    for r in rows:
        start=instant(r.get('start_time'))
        dates[start.astimezone(TZ).date().isoformat() if start else 'unknown_local_date']+=1
        ed=date_only(r.get('event_date'))
        if ed:source_dates[ed.isoformat()]+=1
        if ed and not start:calendar_quality['dateOnly']+=1
        elif start and ed:
            if ed in (start.date(),start.astimezone(TZ).date()):calendar_quality['consistentDateAndStart']+=1
            elif abs((ed-start.date()).days)>1:calendar_quality['dateConflictOverOneDay']+=1
            else:calendar_quality['possibleVenueTimezoneDifference']+=1
        elif not ed and not start:calendar_quality['bothUnknown']+=1
        else:calendar_quality['startOnly']+=1
        q=r.get('is_qualifying');qualifying['qualifying' if q is True else 'main' if q is False else 'unknown']+=1
        round_quality['usableRound' if round_evidence(r) else 'unknownOrAmbiguousRound']+=1
        if q is True and not named(r.get('round_label')):round_quality['missingQualifyingLabel']+=1
        if q is None:round_quality['unknownDrawStage']+=1
        if r.get('reason') in ('walkover','retired','cancelled','default','postponed'):reasons[r['reason']]+=1
        if named(r.get('tour')):tours[r['tour']]+=1
        if r.get('status') in ('scheduled','live','finished','cancelled','postponed'):statuses[r['status']]+=1
        for k in fields:
            v=r.get(k)
            ok=ident(v) if k.endswith('_id') else type(v) is bool if k=='is_qualifying' else instant(v) is not None if k in ('start_time','created_at','updated_at') else ed is not None if k=='event_date' else named(v)
            if ok:counts[k]+=1
    return {**report,**fields_report(counts,fields,len(rows)),'byBangkokDate':dict(dates),'byRawTour':dict(tours),
            'statusCounts':dict(statuses),'bySourceEventDate':dict(source_dates),'qualifyingStates':dict(qualifying),'terminalReasons':dict(reasons),'calendarQuality':dict(calendar_quality),'roundQuality':dict(round_quality),'scope':'one_page; date_only_not_converted; no canonical mapping'}

def score_fields(score,at):
    s=obj(score)
    def pair(v):return isinstance(v,list) and len(v)==2 and all(integer(n) for n in v)
    sets=s.get('sets');games=s.get('games');points=s.get('points')
    valid_games=isinstance(games,list) and len(games)==2 and all(isinstance(g,list) and 1<=len(g)<=5 and all(integer(n) for n in g) for g in games) and len(games[0])==len(games[1])
    ts=instant(s.get('timestamp'))
    verdict=s.get('verdict')
    # A withheld or withdrawn score cannot be considered usable.
    usable=pair(sets) and valid_games and verdict is None
    return {'sets':pair(sets),'games':valid_games,'points':isinstance(points,list) and len(points)==2 and all(named(v) for v in points),
            'server':type(s.get('server')) is int and s['server'] in (1,2),
            'sequence':ident(s.get('sequence')),'usableScoreShape':usable,
            'sourceAssertedWithinHour':bool(usable and ts and 0<=(at-ts).total_seconds()<=3600)}

def matches(data,at=None):
    rows,report=unique_rows(data)
    at=at or dt.datetime.now(dt.timezone.utc)
    fields=('tournament','tier','surface','round_code','gender','draw','scheduled_time','score','is_qualifying','round_label','tournament_id','playerIDs','sets','games','points','server','sequence','usableScoreShape','sourceAssertedWithinHour')
    counts=Counter(); tiers=Counter(); dates=Counter(); live_quality=Counter(); season=Counter()
    for r in rows:
        start=instant(r.get('scheduled_time'))
        dates[start.astimezone(TZ).date().isoformat() if start else 'unknown_local_date']+=1
        if named(r.get('tier')):tiers[r['tier']]+=1
        if start:season[str(start.astimezone(TZ).year)]+=1
        if r.get('status')=='live':
            live_quality['eligibleLive']+=1
            s=obj(r.get('score'));sf=score_fields(s,at)
            if sf['usableScoreShape']:live_quality['usableShape']+=1
            if sf['sourceAssertedWithinHour']:live_quality['recentAssertion']+=1
            if sf['usableScoreShape'] and s.get('corroborated') is True:live_quality['corroborated']+=1
            if integer(s.get('sources_count')):
                live_quality['knownSourceCount']+=1
                if s['sources_count']>=2:live_quality['multipleRecentSources']+=1
                elif s['sources_count']==0:live_quality['noRecentSources']+=1
            if integer(s.get('changing_sources_count')) and s['changing_sources_count']==0:live_quality['noScoreChangingSources']+=1
            if sf['usableScoreShape'] and integer(s.get('observed_age_seconds')) and s['observed_age_seconds']<=120:live_quality['confirmedWithin120s']+=1
            if sf['sourceAssertedWithinHour'] and s.get('stale') is False and integer(s.get('sources_count')) and s['sources_count']>0 and integer(s.get('observed_age_seconds')) and s['observed_age_seconds']<=120:
                live_quality['strictUsableRecentScore']+=1
            if s.get('stale') is True and integer(s.get('observed_age_seconds')) and s['observed_age_seconds']<=120:live_quality['recentButMarkedStale']+=1
            if s.get('stale') is True:live_quality['providerStale']+=1
            if s.get('verdict') is not None:live_quality['verdictPresent']+=1
            if type(s.get('is_tiebreak')) is bool:live_quality['tiebreakFlagKnown']+=1
        for k in fields:
            v=r.get(k)
            if k=='scheduled_time':ok=start is not None
            elif k=='score':ok=isinstance(v,dict) and bool(v)
            elif k=='is_qualifying':ok=type(v) is bool
            elif k=='tournament_id':ok=named(v)
            elif k=='playerIDs':
                p=obj(r.get('players'));a,b=(obj(p.get(k)).get('id') for k in ('p1','p2'))
                ok=ident(a) and ident(b) and a!=b
            elif k in ('sets','games','points','server','sequence','usableScoreShape','sourceAssertedWithinHour'):ok=score_fields(r.get('score'),at)[k]
            else:ok=named(v)
            if ok:counts[k]+=1
    return {**report,**fields_report(counts,fields,len(rows)),'byTier':dict(tiers),'byBangkokDate':dict(dates),
            'byBangkokSeason':dict(season),'liveQuality':dict(live_quality),'scope':'one_page; score_presence_not_result_validation'}

def catalogue(data):
    rows=data.get('data')
    if not isinstance(rows,list):raise ValueError('missing catalogue')
    ids=Counter(r.get('id') for r in rows if isinstance(r,dict) and named(r.get('id')))
    valid=[r for r in rows if isinstance(r,dict) and named(r.get('id')) and ids[r['id']]==1]
    fields=('name','tour','country','city','surface','category','tier','tier_source','indoor')
    c=Counter(k for r in valid for k in fields if (type(r.get(k)) is bool if k=='indoor' else named(r.get(k))))
    tiers=Counter(r['tier'] for r in valid if named(r.get('tier')))
    return {'rowsReturned':len(rows),'validRows':len(valid),**pagination(data),**fields_report(c,fields,len(valid)),
            'currentSeasonTiers':dict(tiers),'scope':'catalogue_current_season_only; never copy tier onto past/future matches'}

def profile(data,pid):
    if not ident(data.get('id')) or data['id']!=pid:raise ValueError('player ID mismatch')
    checked=instant(data.get('ranking_checked_at'))
    birthday=data.get('birthday')
    try:birth_ok=isinstance(birthday,str) and dt.date.fromisoformat(birthday)<=dt.datetime.now(dt.timezone.utc).date()
    except ValueError:birth_ok=False
    ranked=data.get('ranking_status')=='ranked' and ident(data.get('ranking')) and checked is not None and checked<=dt.datetime.now(dt.timezone.utc)
    return {'playerIdentityConfirmed':True,'fieldPresence':{'name':named(data.get('name')),'country':named(data.get('country')),
            'birthday':birth_ok,'hand':data.get('hand') in ('R','L'),'backhand':type(data.get('backhand')) is int and data['backhand'] in (1,2),
            'verifiedCurrentRank':bool(ranked),'rankingPoints':bool(ranked and integer(data.get('ranking_points')))},
            'rankingStatus':data.get('ranking_status') if data.get('ranking_status') in ('ranked','unranked','unverified') else None,
            'scope':'last_checked_current_profile_only; height_and_doubles_rank_not_free'}

def roster_summary(data,at):
    rows,report=unique_rows(data)
    fields=('name','country','birthday','hand','backhand','profile_version','archive_player_id')
    counts=Counter();rank_status=Counter();bands={t:Counter() for t in ('atp','wta')}
    positions={t:set() for t in bands}
    eligible=0;teams=0;unknown=0;corrections=Counter()
    for r in rows:
        if r.get('is_doubles_team') is True:
            teams+=1;continue
        if r.get('is_doubles_team') is not False:
            unknown+=1;continue
        eligible+=1
        version=r.get('profile_version');restated=instant(r.get('profile_restated_at'))
        if version==1 and r.get('profile_restated_at') is None:corrections['original']+=1
        elif ident(version) and version>1 and restated and restated<=at:corrections['corrected']+=1
        else:corrections['unknownOrInconsistent']+=1
        for k,ok in (
            ('name',named(r.get('name'))),('country',named(r.get('country'))),
            ('birthday',bool(date_only(r.get('birthday')) and date_only(r['birthday'])<=at.date())),
            ('hand',r.get('hand') in ('R','L')),('backhand',type(r.get('backhand')) is int and r['backhand'] in (1,2)),
            ('profile_version',ident(r.get('profile_version'))),
            ('archive_player_id',ident(r.get('archive_player_id')))):
            if ok:counts[k]+=1
        state=r.get('ranking_status')
        rank_status[state if state in ('ranked','unranked','unverified') else 'unknown']+=1
        tour=r.get('tour');rank=r.get('ranking');checked=instant(r.get('ranking_checked_at'))
        if tour not in bands or state!='ranked' or not ident(rank) or not checked or checked>at:continue
        if at-checked>dt.timedelta(days=8):
            rank_status['ranked_check_older_than_8_days']+=1;continue
        if rank>1800:bands[tour]['above1800']+=1;continue
        positions[tour].add(rank)
        band=next(str(lo)+'-'+str(hi) for lo,hi in ((1,100),(101,300),(301,600),(601,1000),(1001,1500),(1501,1800)) if lo<=rank<=hi)
        bands[tour][band]+=1
    return {**report,'eligibleIndividualPlayers':eligible,'doublesTeams':teams,'unknownPlayerType':unknown,
            **fields_report(counts,fields,eligible),'rankingStatus':dict(rank_status),'profileCorrectionStates':dict(corrections),
            'recentCheckedRankBands':{t:dict(v) for t,v in bands.items()},
            'distinctRecentPositions1to1800':{t:len(v) for t,v in positions.items()},
            'scope':'sampled_roster_page_not_official_rank_list; ranks_not_at_match_date'}

def detail(data,mid,at=None):
    if not ident(data.get('id')) or data['id']!=mid:raise ValueError('match identity mismatch')
    r=matches({'data':[data]},at)
    r['status']=data.get('status') if data.get('status') in ('upcoming','live','completed','cancelled') else None
    r['scope']='single_match; score_shape_not_result_validation'
    return r

def fixture_match_audit(fixtures_payload, match_payloads):
    # Only explicit provider-local link IDs; never infer an identity
    # from a name, numeric coincidence or scheduled start time.
    fs,_=unique_rows(fixtures_payload)
    grouped={}
    for payload in match_payloads:
        rows,_=unique_rows(payload)
        for row in rows:grouped.setdefault(row['id'],[]).append(row)
    links=Counter(r['match_id'] for r in fs if ident(r.get('match_id')))
    counts=Counter()
    for f in fs:
        mid=f.get('match_id')
        if not ident(mid):counts['noExplicitMatchId']+=1;continue
        if links[mid]!=1:counts['ambiguousFixtureLink']+=1;continue
        matches_found=grouped.get(mid,[])
        if not matches_found:counts['notOnRetrievedMatchPages']+=1;continue
        if len(matches_found)!=1:counts['ambiguousMatchRows']+=1;continue
        m=matches_found[0];p=obj(m.get('players'))
        fa,fb=f.get('player1_id'),f.get('player2_id')
        ma,mb=(obj(p.get(k)).get('id') for k in ('p1','p2'))
        if not all(ident(i) for i in (fa,fb,ma,mb)) or fa==fb or ma==mb:
            counts['participantIdentityMissing']+=1;continue
        if (fa,fb)!=(ma,mb):
            counts['reversedParticipants' if (fa,fb)==(mb,ma) else 'participantConflict']+=1;continue
        counts['confirmedOrderedParticipants']+=1
        # Report possible enrichment only, without writing to either source.
        for k in ('surface','round_code','tournament','gender'):
            v,w=f.get(k),m.get(k)
            if not named(v) and named(w):counts['possibleFill_'+k]+=1
            elif named(v) and named(w) and v.strip().casefold()!=w.strip().casefold():counts['conflict_'+k]+=1
        v,w=f.get('is_qualifying'),m.get('is_qualifying')
        if type(v) is not bool and type(w) is bool:counts['possibleFill_is_qualifying']+=1
        elif type(v) is bool and type(w) is bool and v!=w:counts['conflict_is_qualifying']+=1
    return {'validFixtures':len(fs),'distinctMatchIdsOnRetrievedPages':len(grouped),
            'counts':dict(counts),'scope':'provider_local_explicit_links_only; review_not_import; retrieved_pages_only'}

def history_sample_params(at):
    # One previous completed UTC day; avoid partly settled current-day results.
    day=(at.astimezone(dt.timezone.utc).date()-dt.timedelta(days=1)).isoformat()
    return {'from':day,'to':day,'limit':LIMIT,'offset':0}

def history_summary(data,params):
    rows,report=unique_rows(data)
    fields=('winner','scoreShape','tapeMetadata','tier','surface','round','qualifying')
    counts=Counter();by_tier=Counter();by_date=Counter()
    for r in rows:
        start=instant(r.get('scheduled_time'))
        if r.get('status')!='completed' or not start or not params['from']<=start.astimezone(dt.timezone.utc).date().isoformat()<=params['to']:
            counts['outOfScope']+=1;continue
        counts['eligible']+=1
        by_date[start.astimezone(TZ).date().isoformat()]+=1
        if named(r.get('tier')):by_tier[r['tier']]+=1
        if type(r.get('winner')) is int and r['winner'] in (1,2):counts['winner']+=1
        if score_fields(r.get('score'),dt.datetime.now(dt.timezone.utc))['usableScoreShape']:counts['scoreShape']+=1
        if isinstance(r.get('tape'),dict) and r['tape']:counts['tapeMetadata']+=1
        for k,ok in [('tier',named(r.get('tier'))),('surface',named(r.get('surface'))),('round',named(r.get('round_code'))),('qualifying',type(r.get('is_qualifying')) is bool)]:
            if ok:counts[k]+=1
    return {**report,'eligibleCompleted':counts['eligible'],'outOfScope':counts['outOfScope'],
            **fields_report(counts,fields,counts['eligible']),'byTier':dict(by_tier),'byBangkokDate':dict(by_date),
            'scope':'one_manual_history_sample; no public import; score_shape_only'}

def sweep_summary(pages):
    # Offset pages are not an atomic snapshot. Reject repeated fixture IDs
    # across pages rather than counting duplicate rows as new coverage.
    rows=[r for p in pages for r in p.get('data',[])]
    report=fixtures({'data':rows})
    ids=Counter(r['id'] for r in rows if isinstance(r,dict) and ident(r.get('id')))
    report['distinctPositiveFixtureIds']=len(ids)
    report['duplicateFixtureIds']=sum(n>1 for n in ids.values())
    report['rowsWithDuplicateId']=sum(n for n in ids.values() if n>1)
    metas=[pagination(p) for p in pages]
    expected=list(range(0,LIMIT*len(pages),LIMIT))
    totals={m['providerTotal'] for m in metas}
    consistent=(len(totals)==1 and None not in totals and
                [m['offset'] for m in metas]==expected and
                all(m['limit']==LIMIT and m['pageCount']==len(p['data']) for m,p in zip(metas,pages)) and
                all(m['hasMore'] is True for m in metas[:-1]))
    total=next(iter(totals)) if consistent else None
    report.update(pages=len(pages),providerTotal=total,
                  pageMetadataConsistent=consistent,
                  allReportedRowsObserved=bool(consistent and metas[-1]['hasMore'] is False and report['validRows']==total),
                  scope='bounded_offset_sweep; not_atomic; no_canonical_mapping')
    # Round label is defined only for qualifying fixtures. Do not report
    # main-draw nulls as missing data.
    valid,_=unique_rows({'data':rows})
    qualifiers=[r for r in valid if r.get('is_qualifying') is True]
    label_count=sum(named(r.get('round_label')) for r in qualifiers)
    report['qualifyingRoundLabel']={'eligible':len(qualifiers),'present':label_count,
        'missing':len(qualifiers)-label_count,'coveragePct':round(100*label_count/len(qualifiers),2) if qualifiers else None}
    for key in ('fieldsPresent','fieldsMissing','coveragePct'):
        report[key].pop('round_label',None)
    return report

def exact_full_name(v):
    if not named(v):return ''
    words=v.casefold().split()
    # Do not expand initials, reorder names, remove accents or guess aliases.
    return ' '.join(words) if len(words)>=2 and all(len(w)>1 and not w.endswith('.') for w in words) else ''

def exact_title(v):
    return ' '.join(v.casefold().split()) if named(v) else ''

def player_review_keys(p):
    # Only generate surname + first initial from a supplied full name.
    # Existing abbreviations are candidates, never identity evidence.
    keys=set()
    for v in (p.get('name'),p.get('sourceName')):
        if not named(v):continue
        words=v.casefold().split()
        if len(words)>=2 and len(words[-1])==2 and words[-1].endswith('.') and words[-1][0].isalpha() and all(len(w)>1 and not w.endswith('.') for w in words[:-1]):
            keys.add((' '.join(words[:-1]),words[-1][0]))
        elif exact_full_name(v):
            keys.add((' '.join(words[1:]),words[0][0]))
    return keys

def review_name_pair(p1,p2,src):
    a,b=(exact_full_name(src.get(k)) for k in ('player1_name','player2_name'))
    if not a or not b or a==b:return False
    def compatible(p,name):
        full=exact_full_name(p.get('name'))
        if full:return full==name
        return (' '.join(name.split()[1:]),name[0]) in player_review_keys(p)
    direct=compatible(p1,a) and compatible(p2,b)
    reverse=compatible(p1,b) and compatible(p2,a)
    return direct != reverse

def candidate_title(v):
    # This intentionally removes only the display suffix, not location,
    # edition number, or gender. No broad "Futures 2026" inference.
    return re.sub(r'\\s+(?:challenger|itf|atp|wta)
    """Strict review candidates only; never save an identity map or publish."""
    if doc.get('date')!=day.isoformat() or not isinstance(doc.get('matches'),list):
        raise ValueError('canonical date mismatch')
    players=obj(doc.get('players'));events=obj(doc.get('events'))
    left={};right={};counts=Counter();gaps=Counter();available=Counter()
    for row in doc['matches']:
        if not isinstance(row,list) or len(row)<16 or row[10]!='singles' or row[5]!='scheduled':continue
        counts['scheduledSingles']+=1
        e=obj(events.get(row[2]))
        a,b=(exact_full_name(obj(players.get(k)).get('name')) for k in row[3:5])
        title=exact_title(e.get('title'));gender=row[15];clock=row[1]
        if not a or not b or a==b or not title or gender not in ('men','women') or not isinstance(clock,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock):
            counts['canonicalIdentityInsufficient']+=1;continue
        left.setdefault((gender,title,clock,*sorted((a,b))),[]).append(row)
    rows,_=unique_rows(payload)
    for row in rows:
        if row.get('status')!='scheduled':continue
        # Only explicit singles scope from the observed raw tour vocabulary.
        if row.get('tour') not in ('atp','wta','challenger','challenger_men','challenger_women','itf_men','itf_women'):continue
        if row.get('draw') not in (None,'singles'):continue
        a,b=(exact_full_name(row.get(k)) for k in ('player1_name','player2_name'))
        pa,pb=(row.get(k) for k in ('player1_id','player2_id'))
        start=instant(row.get('start_time'))
        if not start or start.astimezone(TZ).date()!=day:continue
        # Source calendar date may legitimately be UTC or local date. Reject
        # distant contradictions instead of quietly using a possibly old time.
        ed=date_only(row.get('event_date'))
        if not ed or ed not in (start.astimezone(dt.timezone.utc).date(),day):
            counts['providerDateConflict']+=1;continue
        title=exact_title(row.get('tournament'));gender=row.get('gender')
        if not a or not b or a==b or not ident(pa) or not ident(pb) or pa==pb or not title or gender not in ('men','women'):
            counts['providerIdentityInsufficient']+=1;continue
        key=(gender,title,start.astimezone(TZ).strftime('%H:%M'),*sorted((a,b)))
        right.setdefault(key,[]).append(row)
    for key,rr in left.items():
        if len(rr)!=1:
            counts['ambiguousCanonicalRows']+=len(rr);continue
        pp=right.get(key,[])
        if not pp:counts['noExactCandidateOnPage']+=1;continue
        if len(pp)!=1:counts['ambiguousProviderRows']+=1;continue
        row,src=rr[0],pp[0];event=obj(events.get(row[2]))
        counts['exactReviewCandidates']+=1
        for k,missing,present in (
            ('round',not named(row[9]),round_evidence(src)),
            ('surface',not named(event.get('surface')) or str(event.get('surface')).upper()=='MIXED',
             exact_title(src.get('surface')) in ('hard','clay','grass','carpet','indoor hard','indoor clay'))):
            if missing:
                gaps[k]+=1
                if present:available[k]+=1
    return {'scope':'strict_review_only; exact_names_title_minute; no_verified_crosswalk',
            'counts':dict(counts),'candidateMissingFields':dict(gaps),
            'candidateProviderFieldsPresent':dict(available),'expandedReview':candidate_lanes(doc,rows,day),'verifiedImports':0}

def review_canonical_day(payload,day):
    path=ROOT/'dist/daily/dates'/(day.isoformat()+'.json')
    try:
        if path.exists():doc=json.loads(path.read_text(encoding='utf-8'))
        else:
            import gzip
            with gzip.open(path.with_suffix('.json.gz'),'rt',encoding='utf-8') as f:doc=json.load(f)
        return {'status':'review_only',**canonical_fixture_audit(doc,payload,day)}
    except FileNotFoundError:return {'status':'canonical_day_missing'}
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):return {'status':'canonical_day_invalid'}

def review_canonical(payload,at):
    return review_canonical_day(payload,at.astimezone(TZ).date())

def review_future_days(payload,at):
    # Read existing day files only; absent future boards stay unknown.
    today=at.astimezone(TZ).date()
    rows,_=unique_rows(payload)
    days=sorted({start.astimezone(TZ).date() for row in rows
                 if (start:=instant(row.get('start_time'))) and today<start.astimezone(TZ).date()<=today+dt.timedelta(days=31)})
    return {day.isoformat():review_canonical_day(payload,day) for day in days[:7]}

def fixture_scope_plan(at):
    # Keep unsplit tour filters as well as narrower draw/gender slices.
    # Null and mixed records remain eligible in the unfiltered listing;
    # slices are diagnostic samples, not a disjoint partition of all tennis.
    scopes=[{'tour':tour} for tour in ('atp','wta','challenger','itf','juniors')]
    scopes.extend({'tour':tour,'gender':gender,'draw':draw}
                  for tour in ('challenger','itf') for gender in ('men','women') for draw in ('singles','doubles'))
    utc=at.astimezone(dt.timezone.utc)
    idx=(utc.date().toordinal()*16+(utc.hour//3)*2)%len(scopes)
    return [scopes[idx],scopes[(idx+1)%len(scopes)]]

def future_window(at):
    # Request genuinely future scheduled data, not a guessed annual calendar.
    day=at.astimezone(dt.timezone.utc).date()
    lo,hi=(1,14) if day.toordinal()%2==0 else (15,31)
    return {'status':'upcoming','from':(day+dt.timedelta(days=lo)).isoformat(),
            'to':(day+dt.timedelta(days=hi)).isoformat(),'limit':LIMIT,'offset':0}

def future_summary(data,params,at):
    rows,report=unique_rows(data)
    valid=[];outside=unknown=0
    for r in rows:
        start=instant(r.get('scheduled_time'))
        if not start:unknown+=1;continue
        day=start.astimezone(dt.timezone.utc).date().isoformat()
        if r.get('status')!='upcoming' or not params['from']<=day<=params['to']:
            outside+=1;continue
        valid.append(r)
    return {**matches({'data':valid},at),**report,'requestedUtcDates':[params['from'],params['to']],
            'eligibleUpcomingRows':len(valid),'outsideRequestedScope':outside,'unknownStart':unknown,
            'scope':'one future listing page; no annual completeness claim'}

def collect(key,manual=False,history=False,usage_only=False,sweep=False,at=None):
    at=at or dt.datetime.now(dt.timezone.utc)
    hour=at.astimezone(dt.timezone.utc).hour
    report={'status':'started','requests':0,'usageChecks':0,'endpoints':[],'publicationReady':False}
    report['startedAt']=at.isoformat()
    report['mode']='manual' if manual else 'hourly'
    # Usage calls are quota-exempt per provider. Recheck actual daily balance
    # before every data call, including when other clients use this key.
    def call(path,params,kind):
        if report['requests']>=4:raise RuntimeError('per-run data budget exhausted')
        report['usageChecks']+=1
        balance=usage(get('/usage',{},key))
        report['balance']=balance
        if balance['safeRemaining']<1:return None
        report['requests']+=1
        payload=get(path,params,key,history_approved=history and manual)
        summary=history_summary(payload,params) if kind=='history_sample' else future_summary(payload,params,at) if kind=='future_window' else fixtures(payload) if kind=='fixtures' else matches(payload) if kind in ('live','upcoming') else catalogue(payload) if kind=='tournaments' else roster_summary(payload,at) if kind=='roster' else detail(payload,int(path.rsplit('/',1)[-1])) if kind=='detail' else profile(payload,int(path.rsplit('/',1)[-1]))
        report['endpoints'].append({'family':kind,**summary,**({'filters':{k:params[k] for k in ('tour','gender','draw') if k in params}} if kind=='fixtures' else {})})
        return payload
    try:
        if usage_only:
            report['usageChecks']=1
            report['balance']=usage(get('/usage',{},key))
            report['status']='free_key_verified'
            return report
        # Four data calls per scheduled run maximum, 24 hourly runs normally.
        # The provider's hard daily cap is authoritative; no retry on refusal.
        if sweep and not manual:raise ValueError('fixture sweep requires explicit sample')
        if history:
            if not manual:raise ValueError('history requires manual approval')
            sample=call('/history/matches',history_sample_params(dt.datetime.now(dt.timezone.utc)),'history_sample')
            report['status']='observed' if sample is not None else 'quota_reserved'
            return report
        f=call('/fixtures',{'limit':LIMIT,'offset':0},'fixtures')
        if f is None:report['status']='quota_reserved';return report
        report['canonicalReview']=review_canonical(f,at)
        report['futureCanonicalReview']=review_future_days(f,at)
        if sweep:
            pages=[f]
            # At most four free requests, following only confirmed pagination.
            while len(pages)<4:
                offset=next_page(pages[-1],(len(pages)-1)*LIMIT)
                if offset is None:break
                page=call('/fixtures',{'limit':LIMIT,'offset':offset},'fixtures')
                if page is None:break
                pages.append(page)
                if pagination(page)['offset']!=offset:break
            report['fixtureSweep']=sweep_summary(pages)
            report['status']='observed' if report['fixtureSweep']['allReportedRowsObserved'] else 'partial'
            return report
        if manual:report['status']='observed';return report
        live=call('/matches',{'status':'live','limit':LIMIT,'offset':0},'live')
        if live is None:report['status']='partial';return report
        # Offset pagination in the actual sample duplicated many rows even
        # with consistent totals. Prefer smaller documented server-side
        # slices; never sum overlapping scopes into a coverage percentage.
        if hour%3==0 and next_page(f) is not None:
            report['mode']='hourly_fixture_slices'
            report['fixtureSlices']=[]
            for filters in fixture_scope_plan(at):
                page=call('/fixtures',{**filters,'limit':LIMIT,'offset':0},'fixtures')
                if page is None:break
                stats=sweep_summary([page])
                report['fixtureSlices'].append({'filters':filters,**stats,
                    'fixtureMatchAudit':fixture_match_audit(page,[live]),'canonicalReview':review_canonical(page,at)})
            report['status']='observed' if len(report['fixtureSlices'])==2 else 'partial'
            return report
        u=call('/matches',{'status':'upcoming','limit':LIMIT,'offset':0},'upcoming')
        if u is None:report['status']='partial';return report
        rows=f.get('data',[])
        report['fixtureMatchAudit']=fixture_match_audit(f,[live,u])
        # 'count' is page size, NOT the whole result set. Follow the
        # documented has_more flag; rotate which overflowing list gets
        # the existing fourth request so no extra quota is consumed.
        choices=[(path,params,kind,next_page(payload)) for path,params,kind,payload in (
            ('/fixtures',{},'fixtures',f),('/matches',{'status':'live'},'live',live),('/matches',{'status':'upcoming'},'upcoming',u))]
        choices=[x for x in choices if x[3] is not None]
        # Reserve enrichment opportunities even when the fixture list
        # always overflows. On the other hours prefer list pagination.
        if choices and hour%3!=1:
            path,params,kind,offset=choices[hour%len(choices)]
            extra=call(path,{**params,'limit':LIMIT,'offset':offset},kind)
            if extra is not None:
                if kind=='fixtures':
                    report['extraFixturePageAudit']=fixture_match_audit(extra,[live,u])
                else:report['fixtureMatchAudit']=fixture_match_audit(f,[live,u,extra])
        else:
            ids=sorted({r[k] for r in rows if isinstance(r,dict) for k in ('player1_id','player2_id') if ident(r.get(k))})
            live_rows,_=unique_rows(live)
            mids=sorted(r['id'] for r in live_rows if r.get('status')=='live')
            if hour==22:extra=call('/matches',future_window(at),'future_window')
            elif mids and hour%9 in (0,1):extra=call('/matches/'+str(mids[hour%len(mids)]),{},'detail')
            elif hour%9==4:
                params={'limit':LIMIT,'offset':0}
                if hour==13:params['restated_since']=(at-dt.timedelta(days=1)).isoformat()
                else:params['offset']=LIMIT*((at.date().toordinal()+hour//9)%9)
                extra=call('/players',params,'roster')
            elif ids and hour%9!=7:extra=call('/players/'+str(ids[hour%len(ids)]),{},'profile')
            else:extra=call('/tournaments',{'limit':LIMIT,'offset':0},'tournaments')
        report['status']='observed' if extra is not None else 'partial'
    except urllib.error.HTTPError as e:
        report.update(status='failed',httpStatus=e.code)
    except Exception as e:
        report.update(status='failed',errorType=type(e).__name__)
    return report

def main():
    key=os.environ.get('LIVE_TENNIS_API_FREE_KEY')
    if not key:report={'status':'disabled','reason':'missing_key','requests':0}
    elif os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise SystemExit('main workflow only')
    else:report=collect(key,os.environ.get('LIVE_TENNIS_MANUAL')=='true',os.environ.get('LIVE_TENNIS_HISTORY_SAMPLE')=='true',
                        os.environ.get('LIVE_TENNIS_USAGE_ONLY')=='true',os.environ.get('LIVE_TENNIS_FIXTURE_SWEEP')=='true')
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report))
    if report['status']=='failed':raise SystemExit(1)

def self_test():
    u={'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':10,'errors':2,'remaining_day':92}}
    assert usage(u)['safeRemaining']==88
    for bad in ({**u,'tier':'pro'},{**u,'today':{'calls':10,'errors':2,'remaining_day':99}}):
        try:usage(bad)
        except ValueError:pass
        else:raise AssertionError('unsafe quota accepted')
    row={'id':1,'start_time':'2026-12-01T18:00:00Z','is_qualifying':False,'player1_id':12,'player2_id':13,'surface':'hard'}
    f=fixtures({'data':[row,{'id':2,'start_time':None}]})
    assert f['byBangkokDate']=={'2026-12-02':1,'unknown_local_date':1}
    assert f['fieldsPresent']['is_qualifying']==1
    assert fixtures({'data':[row,row]})['validRows']==0
    assert matches({'data':[]})['coveragePct']['tier'] is None
    assert catalogue({'data':[{'id':'event','country':'THA'}]})['fieldsPresent']['country']==1
    assert profile({'id':1,'name':'Example'},1)['playerIdentityConfirmed']
    t=dt.datetime(2026,12,1,10,tzinfo=dt.timezone.utc)
    sc={'sets':[1,0],'games':[[6,3],[4,4]],'points':['0','0'],'server':1,'sequence':4,'timestamp':'2026-12-01T09:59:00Z'}
    assert score_fields(sc,t)['sourceAssertedWithinHour']
    assert not score_fields({**sc,'games':None},t)['usableScoreShape']
    assert not score_fields({**sc,'games':[[6,3],[4]]},t)['usableScoreShape']
    assert not score_fields({**sc,'verdict':{'kind':'withdrawn'}},t)['sourceAssertedWithinHour']
    assert not score_fields({**sc,'timestamp':None},t)['sourceAssertedWithinHour']
    assert not score_fields({**sc,'timestamp':'2026-12-01T11:00:00Z'},t)['sourceAssertedWithinHour']
    assert detail({'id':12,'status':'live','score':sc},12,t)['fieldsPresent']['usableScoreShape']==1
    try:detail({'id':13},12,t)
    except ValueError:pass
    else:raise AssertionError('wrong match')
    pr={'id':7,'birthday':'2000-01-01','ranking':10,'ranking_points':500,'ranking_status':'unranked','ranking_checked_at':'2026-11-30T00:00:00Z'}
    assert not profile(pr,7)['fieldPresence']['verifiedCurrentRank']
    assert profile({**pr,'ranking_status':'ranked'},7)['fieldPresence']['verifiedCurrentRank']
    pg={'data':[],'meta':{'count':200,'total':600,'has_more':True,'offset':0,'limit':200}}
    assert next_page(pg)==200
    assert next_page({'meta':{**pg['meta'],'has_more':False}}) is None
    assert next_page({'meta':{**pg['meta'],'offset':200}}) is None
    assert next_page({'meta':{'count':200,'total':600}}) is None
    hp=history_sample_params(t)
    assert hp['from']==hp['to']=='2026-11-30'
    hr=history_summary({'data':[{'id':12,'status':'completed','scheduled_time':'2026-11-30T18:00:00Z','winner':1,'tier':'utr','tape':{'coverage':'game'}},{'id':13,'status':'live','scheduled_time':'2026-11-30T18:00:00Z'}]},hp)
    assert hr['eligibleCompleted']==1 and hr['outOfScope']==1 and hr['byTier']=={'utr':1}
    assert hr['byBangkokDate']=={'2026-12-01':1} and hr['fieldsPresent']['winner']==1
    f={'data':[{'id':1,'match_id':7,'player1_id':12,'player2_id':13,'is_qualifying':None}]}
    m={'data':[{'id':7,'players':{'p1':{'id':12},'p2':{'id':13}},'surface':'hard','is_qualifying':False}]}
    j=fixture_match_audit(f,[m])['counts']
    assert j['confirmedOrderedParticipants']==1 and j['possibleFill_surface']==1 and j['possibleFill_is_qualifying']==1
    assert fixture_match_audit(f,[m,m])['counts']['ambiguousMatchRows']==1
    assert fixture_match_audit({'data':[{'id':1,'match_id':7,'player1_id':13,'player2_id':12}]},[m])['counts']['reversedParticipants']==1
    assert fixture_match_audit({'data':[{'id':7}]},[m])['counts']['noExplicitMatchId']==1
    # Exercise actual collector control flow without network or credentials.
    from unittest.mock import patch
    calls=[]
    def mock_get(path,params,key,history_approved=False):
        calls.append(path)
        if path=='/usage':return {'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':0,'errors':0,'remaining_day':100}}
        if path=='/fixtures':return {'data':[]}
        raise AssertionError('unexpected network route')
    with patch(__name__+'.get',side_effect=mock_get):
        check=collect('fake',usage_only=True)
        assert check['status']=='free_key_verified' and check['requests']==0 and calls==['/usage']
        calls.clear()
        check=collect('fake',manual=True)
        assert check['status']=='observed' and check['requests']==1 and calls==['/usage','/fixtures']
    calls.clear()
    with patch(__name__+'.get',return_value={'tier':'pro','base_tier':'pro'}) as request:
        check=collect('fake',manual=True)
        assert check['status']=='failed' and check['requests']==0 and request.call_count==1
    dates=fixtures({'data':[{'id':3,'event_date':'2026-12-02','start_time':None,'is_qualifying':None},{'id':4,'event_date':'2026-02-30','is_qualifying':False,'reason':'walkover'}]})
    assert dates['bySourceEventDate']=={'2026-12-02':1} and dates['byBangkokDate']=={'unknown_local_date':2}
    assert dates['qualifyingStates']=={'unknown':1,'main':1} and dates['terminalReasons']=={'walkover':1}
    page1={'data':[{'id':i,'is_qualifying':False} for i in range(1,201)],'meta':{'count':200,'total':201,'limit':200,'offset':0,'has_more':True}}
    page2={'data':[{'id':201,'is_qualifying':True,'round_label':'Qualifying: final round'}],'meta':{'count':1,'total':201,'limit':200,'offset':200,'has_more':False}}
    sw=sweep_summary([page1,page2])
    assert sw['allReportedRowsObserved'] and sw['validRows']==201 and sw['qualifyingRoundLabel']['coveragePct']==100
    assert not sweep_summary([page1])['allReportedRowsObserved']
    assert not sweep_summary([page1,{**page2,'data':[{'id':1}]}])['allReportedRowsObserved']
    assert not sweep_summary([page1,{**page2,'meta':{**page2['meta'],'total':202}}])['allReportedRowsObserved']
    calls=[]
    def sweep_get(path,params,key,history_approved=False):
        calls.append((path,params.get('offset')))
        if path=='/usage':return {'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':0,'errors':0,'remaining_day':100}}
        return page1 if params['offset']==0 else page2
    with patch(__name__+'.get',side_effect=sweep_get):
        sr=collect('fake',manual=True,sweep=True)
        assert sr['status']=='observed' and sr['requests']==2 and sr['fixtureSweep']['allReportedRowsObserved']
        assert calls==[('/usage',None),('/fixtures',0),('/usage',None),('/fixtures',200)]
    calls.clear()
    def hourly_get(path,params,key,history_approved=False):
        calls.append((path,params.get('offset')))
        if path=='/usage':return {'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':0,'errors':0,'remaining_day':100}}
        if path=='/matches':return {'data':[]}
        if 'tour' in params:return {'data':[],'meta':{'count':0,'total':0,'offset':0,'limit':200,'has_more':False}}
        return page1 if params['offset']==0 else page2
    with patch(__name__+'.get',side_effect=hourly_get):
        sr=collect('fake',at=t.replace(hour=9))
        assert sr['mode']=='hourly_fixture_slices' and sr['requests']==4 and len(sr['fixtureSlices'])==2
        assert all(s['allReportedRowsObserved'] for s in sr['fixtureSlices'])
        assert sr['fixtureSlices'][0]['filters']!=sr['fixtureSlices'][1]['filters']
        assert [p for p,_ in calls if p!='/usage']==['/fixtures','/matches','/fixtures','/fixtures']
    all_scopes={tuple(sorted(s.items())) for h in range(0,24,3) for s in fixture_scope_plan(t.replace(hour=h))}
    assert len(all_scopes)==13
    dup=sweep_summary([page1,{**page2,'data':[{'id':1}]}])
    assert dup['duplicateFixtureIds']==1 and dup['rowsWithDuplicateId']==2 and dup['distinctPositiveFixtureIds']==200
    calls.clear()
    with patch(__name__+'.get',side_effect=hourly_get):
        sr=collect('fake',at=t.replace(hour=10))
        assert sr['requests']==4 and sr['mode']=='hourly'
        assert [p for p,_ in calls if p!='/usage']==['/fixtures','/matches','/matches','/tournaments']
    day=dt.date(2026,12,1)
    row=['te-1','10:00','e','p1','p2','scheduled',None,'',[None,None],None,'singles','Thailand','2026-12-01',[],[],'men']
    doc={'date':day.isoformat(),'matches':[row],'players':{'p1':{'name':'John Example'},'p2':{'name':'Mark Sample'}},'events':{'e':{'title':'Test Open','surface':'MIXED'}}}
    src={'id':7,'tour':'challenger','status':'scheduled','gender':'men','is_qualifying':False,'draw':'singles','tournament':'Test Open','player1_name':'Mark Sample','player2_name':'John Example','player1_id':13,'player2_id':12,'start_time':'2026-12-01T03:00:00Z','event_date':'2026-12-01','round_code':'R32','surface':'hard'}
    rev=canonical_fixture_audit(doc,{'data':[src]},day)
    assert rev['counts']['exactReviewCandidates']==1 and rev['candidateProviderFieldsPresent']=={'round':1,'surface':1} and rev['verifiedImports']==0
    assert canonical_fixture_audit(doc,{'data':[src,src]},day)['counts']['noExactCandidateOnPage']==1
    assert canonical_fixture_audit(doc,{'data':[src,{**src,'id':8}]},day)['counts']['ambiguousProviderRows']==1
    assert canonical_fixture_audit(doc,{'data':[{**src,'event_date':'2026-12-27'}]},day)['counts']['providerDateConflict']==1
    assert canonical_fixture_audit(doc,{'data':[{**src,'player1_name':'Sample M.'}]},day)['counts']['providerIdentityInsufficient']==1
    assert canonical_fixture_audit(doc,{'data':[{**src,'tour':'challenger_doubles'}]},day)['counts']['noExactCandidateOnPage']==1
    rr=roster_summary({'data':[{'id':1,'is_doubles_team':False,'tour':'atp','ranking_status':'ranked','ranking':1800,'ranking_checked_at':t.isoformat()},
         {'id':2,'is_doubles_team':False,'tour':'wta','ranking_status':'unranked','ranking':1,'ranking_checked_at':t.isoformat()},
         {'id':3,'is_doubles_team':True,'tour':'atp','ranking':1},{'id':4}]},t)
    assert rr['eligibleIndividualPlayers']==2 and rr['doublesTeams']==1 and rr['unknownPlayerType']==1
    assert rr['distinctRecentPositions1to1800']=={'atp':1,'wta':0}
    assert rr['recentCheckedRankBands']['atp']=={'1501-1800':1}
    quality=matches({'data':[{'id':1,'status':'live','scheduled_time':'2027-01-01T00:00:00Z','score':{**sc,'observed_age_seconds':10,'corroborated':True,'is_tiebreak':False}},{'id':2,'status':'upcoming'}]},t)
    assert quality['liveQuality']['eligibleLive']==1 and quality['liveQuality']['confirmedWithin120s']==1
    assert quality['byBangkokSeason']=={'2027':1}
    assert catalogue({'data':[{'id':'event','indoor':False,'tier':'itf_w15'}]})['fieldsPresent']['indoor']==1
    assert fixtures({'data':[{'id':1,'event_date':'2026-12-27','start_time':'2026-10-21T12:00:00Z'}]})['calendarQuality']['dateConflictOverOneDay']==1
    assert fixtures({'data':[{'id':1,'event_date':'2026-12-02'}]})['calendarQuality']['dateOnly']==1
    fp={'from':'2026-12-31','to':'2027-01-14'}
    ff=future_summary({'data':[{'id':1,'status':'upcoming','scheduled_time':'2027-01-01T00:00:00Z'},{'id':2,'status':'live','scheduled_time':'2027-01-01T01:00:00Z'},{'id':3,'status':'upcoming','scheduled_time':None}]},fp,t)
    assert ff['eligibleUpcomingRows']==1 and ff['outsideRequestedScope']==1 and ff['unknownStart']==1 and ff['byBangkokSeason']=={'2027':1}
    assert future_window(t)['from']>t.date().isoformat()
    assert round_evidence({'is_qualifying':False,'round_code':'R32'})
    assert not round_evidence({'is_qualifying':None,'round_code':'R32'})
    assert not round_evidence({'is_qualifying':True,'round_code':'F'})
    assert round_evidence({'is_qualifying':True,'round_label':'Qualifying: final round'})
    assert not round_evidence({'is_qualifying':False,'round_code':'garbage'})
    qq=canonical_fixture_audit(doc,{'data':[dict(src,is_qualifying=True)]},day)
    assert qq['candidateProviderFieldsPresent']=={'surface':1}
    profiles=roster_summary({'data':[{'id':11,'is_doubles_team':False,'profile_version':1,'profile_restated_at':None},
        {'id':12,'is_doubles_team':False,'profile_version':2,'profile_restated_at':t.isoformat()},
        {'id':13,'is_doubles_team':False,'profile_version':2,'profile_restated_at':None}]},t)
    assert profiles['profileCorrectionStates']=={'original':1,'corrected':1,'unknownOrInconsistent':1}
    multi=matches({'data':[{'id':12,'status':'live','score':{**sc,'sources_count':2,'changing_sources_count':0}}]},t)
    assert multi['liveQuality']['multipleRecentSources']==1 and multi['liveQuality']['noScoreChangingSources']==1
    print('PASS Live Tennis FREE quota, pagination, history sample and schema checks')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:self_test()
    else:main()
,'',exact_title(v))

def candidate_lanes(doc,rows,day):
    players=obj(doc.get('players'));events=obj(doc.get('events'))
    counts=Counter();by_lane=Counter();ambiguities=Counter()
    left=[];right=[]
    for r in doc.get('matches',[]):
        if not isinstance(r,list) or len(r)<16 or r[10]!='singles' or r[5]!='scheduled':continue
        e=obj(events.get(r[2]));title=candidate_title(e.get('title'))
        clock=r[1];gender=r[15]
        if gender not in ('men','women') or not title or not isinstance(clock,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock):continue
        p1,p2=(obj(players.get(k)) for k in r[3:5])
        if not player_review_keys(p1) or not player_review_keys(p2):continue
        minute=int(clock[:2])*60+int(clock[3:])
        left.append((r[0],gender,title,minute,p1,p2))
    for r in rows:
        if r.get('status')!='scheduled' or r.get('tour') not in ('atp','wta','challenger','challenger_men','challenger_women','itf_men','itf_women') or r.get('draw') not in (None,'singles'):continue
        t=instant(r.get('start_time'));ed=date_only(r.get('event_date'))
        if not t or t.astimezone(TZ).date()!=day or ed not in (t.astimezone(dt.timezone.utc).date(),day):continue
        pa,pb=r.get('player1_id'),r.get('player2_id')
        if not ident(pa) or not ident(pb) or pa==pb:continue
        title=candidate_title(r.get('tournament'))
        if not title or r.get('gender') not in ('men','women'):continue
        clock=t.astimezone(TZ)
        right.append((r,r['gender'],title,clock.hour*60+clock.minute))
    edges={};reverse=Counter()
    for mid,gender,title,minute,p1,p2 in left:
        choices=[]
        for src,sg,st,sm in right:
            if gender!=sg or not review_name_pair(p1,p2,src):continue
            # Report separate diagnostic lanes; never import even if unique.
            same_title=title==st;delta=abs(minute-sm)
            lane='sameTitleSameMinute' if same_title and delta==0 else 'sameTitleWithin60Minutes' if same_title and delta<=60 else 'differentTitleSameMinute' if delta==0 else None
            if lane:
                choices.append((src['id'],lane));reverse[src['id']]+=1
        if choices:edges.setdefault(mid,[]).extend(choices)
    for mid,choices in edges.items():
        if len(choices)!=1:ambiguities['multipleCandidates']+=1;continue
        fid,lane=choices[0]
        if reverse[fid]!=1:ambiguities['sharedProviderCandidate']+=1;continue
        by_lane[lane]+=1
    counts['eligibleCanonicalRows']=len(left);counts['eligibleProviderRows']=len(right)
    return {'scope':'non_importable_review_candidates; exact_full_or_surname_initial; unique_both_directions',
            'counts':dict(counts),'candidateLanes':dict(by_lane),'ambiguities':dict(ambiguities),'verifiedImports':0}

def canonical_fixture_audit(doc,payload,day):
    """Strict review candidates only; never save an identity map or publish."""
    if doc.get('date')!=day.isoformat() or not isinstance(doc.get('matches'),list):
        raise ValueError('canonical date mismatch')
    players=obj(doc.get('players'));events=obj(doc.get('events'))
    left={};right={};counts=Counter();gaps=Counter();available=Counter()
    for row in doc['matches']:
        if not isinstance(row,list) or len(row)<16 or row[10]!='singles' or row[5]!='scheduled':continue
        counts['scheduledSingles']+=1
        e=obj(events.get(row[2]))
        a,b=(exact_full_name(obj(players.get(k)).get('name')) for k in row[3:5])
        title=exact_title(e.get('title'));gender=row[15];clock=row[1]
        if not a or not b or a==b or not title or gender not in ('men','women') or not isinstance(clock,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock):
            counts['canonicalIdentityInsufficient']+=1;continue
        left.setdefault((gender,title,clock,*sorted((a,b))),[]).append(row)
    rows,_=unique_rows(payload)
    for row in rows:
        if row.get('status')!='scheduled':continue
        # Only explicit singles scope from the observed raw tour vocabulary.
        if row.get('tour') not in ('atp','wta','challenger','challenger_men','challenger_women','itf_men','itf_women'):continue
        if row.get('draw') not in (None,'singles'):continue
        a,b=(exact_full_name(row.get(k)) for k in ('player1_name','player2_name'))
        pa,pb=(row.get(k) for k in ('player1_id','player2_id'))
        start=instant(row.get('start_time'))
        if not start or start.astimezone(TZ).date()!=day:continue
        # Source calendar date may legitimately be UTC or local date. Reject
        # distant contradictions instead of quietly using a possibly old time.
        ed=date_only(row.get('event_date'))
        if not ed or ed not in (start.astimezone(dt.timezone.utc).date(),day):
            counts['providerDateConflict']+=1;continue
        title=exact_title(row.get('tournament'));gender=row.get('gender')
        if not a or not b or a==b or not ident(pa) or not ident(pb) or pa==pb or not title or gender not in ('men','women'):
            counts['providerIdentityInsufficient']+=1;continue
        key=(gender,title,start.astimezone(TZ).strftime('%H:%M'),*sorted((a,b)))
        right.setdefault(key,[]).append(row)
    for key,rr in left.items():
        if len(rr)!=1:
            counts['ambiguousCanonicalRows']+=len(rr);continue
        pp=right.get(key,[])
        if not pp:counts['noExactCandidateOnPage']+=1;continue
        if len(pp)!=1:counts['ambiguousProviderRows']+=1;continue
        row,src=rr[0],pp[0];event=obj(events.get(row[2]))
        counts['exactReviewCandidates']+=1
        for k,missing,present in (
            ('round',not named(row[9]),round_evidence(src)),
            ('surface',not named(event.get('surface')) or str(event.get('surface')).upper()=='MIXED',
             exact_title(src.get('surface')) in ('hard','clay','grass','carpet','indoor hard','indoor clay'))):
            if missing:
                gaps[k]+=1
                if present:available[k]+=1
    return {'scope':'strict_review_only; exact_names_title_minute; no_verified_crosswalk',
            'counts':dict(counts),'candidateMissingFields':dict(gaps),
            'candidateProviderFieldsPresent':dict(available),'verifiedImports':0}

def review_canonical_day(payload,day):
    path=ROOT/'dist/daily/dates'/(day.isoformat()+'.json')
    try:
        if path.exists():doc=json.loads(path.read_text(encoding='utf-8'))
        else:
            import gzip
            with gzip.open(path.with_suffix('.json.gz'),'rt',encoding='utf-8') as f:doc=json.load(f)
        return {'status':'review_only',**canonical_fixture_audit(doc,payload,day)}
    except FileNotFoundError:return {'status':'canonical_day_missing'}
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):return {'status':'canonical_day_invalid'}

def review_canonical(payload,at):
    return review_canonical_day(payload,at.astimezone(TZ).date())

def review_future_days(payload,at):
    # Read existing day files only; absent future boards stay unknown.
    today=at.astimezone(TZ).date()
    rows,_=unique_rows(payload)
    days=sorted({start.astimezone(TZ).date() for row in rows
                 if (start:=instant(row.get('start_time'))) and today<start.astimezone(TZ).date()<=today+dt.timedelta(days=31)})
    return {day.isoformat():review_canonical_day(payload,day) for day in days[:7]}

def fixture_scope_plan(at):
    # Keep unsplit tour filters as well as narrower draw/gender slices.
    # Null and mixed records remain eligible in the unfiltered listing;
    # slices are diagnostic samples, not a disjoint partition of all tennis.
    scopes=[{'tour':tour} for tour in ('atp','wta','challenger','itf','juniors')]
    scopes.extend({'tour':tour,'gender':gender,'draw':draw}
                  for tour in ('challenger','itf') for gender in ('men','women') for draw in ('singles','doubles'))
    utc=at.astimezone(dt.timezone.utc)
    idx=(utc.date().toordinal()*16+(utc.hour//3)*2)%len(scopes)
    return [scopes[idx],scopes[(idx+1)%len(scopes)]]

def future_window(at):
    # Request genuinely future scheduled data, not a guessed annual calendar.
    day=at.astimezone(dt.timezone.utc).date()
    lo,hi=(1,14) if day.toordinal()%2==0 else (15,31)
    return {'status':'upcoming','from':(day+dt.timedelta(days=lo)).isoformat(),
            'to':(day+dt.timedelta(days=hi)).isoformat(),'limit':LIMIT,'offset':0}

def future_summary(data,params,at):
    rows,report=unique_rows(data)
    valid=[];outside=unknown=0
    for r in rows:
        start=instant(r.get('scheduled_time'))
        if not start:unknown+=1;continue
        day=start.astimezone(dt.timezone.utc).date().isoformat()
        if r.get('status')!='upcoming' or not params['from']<=day<=params['to']:
            outside+=1;continue
        valid.append(r)
    return {**matches({'data':valid},at),**report,'requestedUtcDates':[params['from'],params['to']],
            'eligibleUpcomingRows':len(valid),'outsideRequestedScope':outside,'unknownStart':unknown,
            'scope':'one future listing page; no annual completeness claim'}

def collect(key,manual=False,history=False,usage_only=False,sweep=False,at=None):
    at=at or dt.datetime.now(dt.timezone.utc)
    hour=at.astimezone(dt.timezone.utc).hour
    report={'status':'started','requests':0,'usageChecks':0,'endpoints':[],'publicationReady':False}
    report['startedAt']=at.isoformat()
    report['mode']='manual' if manual else 'hourly'
    # Usage calls are quota-exempt per provider. Recheck actual daily balance
    # before every data call, including when other clients use this key.
    def call(path,params,kind):
        if report['requests']>=4:raise RuntimeError('per-run data budget exhausted')
        report['usageChecks']+=1
        balance=usage(get('/usage',{},key))
        report['balance']=balance
        if balance['safeRemaining']<1:return None
        report['requests']+=1
        payload=get(path,params,key,history_approved=history and manual)
        summary=history_summary(payload,params) if kind=='history_sample' else future_summary(payload,params,at) if kind=='future_window' else fixtures(payload) if kind=='fixtures' else matches(payload) if kind in ('live','upcoming') else catalogue(payload) if kind=='tournaments' else roster_summary(payload,at) if kind=='roster' else detail(payload,int(path.rsplit('/',1)[-1])) if kind=='detail' else profile(payload,int(path.rsplit('/',1)[-1]))
        report['endpoints'].append({'family':kind,**summary,**({'filters':{k:params[k] for k in ('tour','gender','draw') if k in params}} if kind=='fixtures' else {})})
        return payload
    try:
        if usage_only:
            report['usageChecks']=1
            report['balance']=usage(get('/usage',{},key))
            report['status']='free_key_verified'
            return report
        # Four data calls per scheduled run maximum, 24 hourly runs normally.
        # The provider's hard daily cap is authoritative; no retry on refusal.
        if sweep and not manual:raise ValueError('fixture sweep requires explicit sample')
        if history:
            if not manual:raise ValueError('history requires manual approval')
            sample=call('/history/matches',history_sample_params(dt.datetime.now(dt.timezone.utc)),'history_sample')
            report['status']='observed' if sample is not None else 'quota_reserved'
            return report
        f=call('/fixtures',{'limit':LIMIT,'offset':0},'fixtures')
        if f is None:report['status']='quota_reserved';return report
        report['canonicalReview']=review_canonical(f,at)
        report['futureCanonicalReview']=review_future_days(f,at)
        if sweep:
            pages=[f]
            # At most four free requests, following only confirmed pagination.
            while len(pages)<4:
                offset=next_page(pages[-1],(len(pages)-1)*LIMIT)
                if offset is None:break
                page=call('/fixtures',{'limit':LIMIT,'offset':offset},'fixtures')
                if page is None:break
                pages.append(page)
                if pagination(page)['offset']!=offset:break
            report['fixtureSweep']=sweep_summary(pages)
            report['status']='observed' if report['fixtureSweep']['allReportedRowsObserved'] else 'partial'
            return report
        if manual:report['status']='observed';return report
        live=call('/matches',{'status':'live','limit':LIMIT,'offset':0},'live')
        if live is None:report['status']='partial';return report
        # Offset pagination in the actual sample duplicated many rows even
        # with consistent totals. Prefer smaller documented server-side
        # slices; never sum overlapping scopes into a coverage percentage.
        if hour%3==0 and next_page(f) is not None:
            report['mode']='hourly_fixture_slices'
            report['fixtureSlices']=[]
            for filters in fixture_scope_plan(at):
                page=call('/fixtures',{**filters,'limit':LIMIT,'offset':0},'fixtures')
                if page is None:break
                stats=sweep_summary([page])
                report['fixtureSlices'].append({'filters':filters,**stats,
                    'fixtureMatchAudit':fixture_match_audit(page,[live]),'canonicalReview':review_canonical(page,at)})
            report['status']='observed' if len(report['fixtureSlices'])==2 else 'partial'
            return report
        u=call('/matches',{'status':'upcoming','limit':LIMIT,'offset':0},'upcoming')
        if u is None:report['status']='partial';return report
        rows=f.get('data',[])
        report['fixtureMatchAudit']=fixture_match_audit(f,[live,u])
        # 'count' is page size, NOT the whole result set. Follow the
        # documented has_more flag; rotate which overflowing list gets
        # the existing fourth request so no extra quota is consumed.
        choices=[(path,params,kind,next_page(payload)) for path,params,kind,payload in (
            ('/fixtures',{},'fixtures',f),('/matches',{'status':'live'},'live',live),('/matches',{'status':'upcoming'},'upcoming',u))]
        choices=[x for x in choices if x[3] is not None]
        # Reserve enrichment opportunities even when the fixture list
        # always overflows. On the other hours prefer list pagination.
        if choices and hour%3!=1:
            path,params,kind,offset=choices[hour%len(choices)]
            extra=call(path,{**params,'limit':LIMIT,'offset':offset},kind)
            if extra is not None:
                if kind=='fixtures':
                    report['extraFixturePageAudit']=fixture_match_audit(extra,[live,u])
                else:report['fixtureMatchAudit']=fixture_match_audit(f,[live,u,extra])
        else:
            ids=sorted({r[k] for r in rows if isinstance(r,dict) for k in ('player1_id','player2_id') if ident(r.get(k))})
            live_rows,_=unique_rows(live)
            mids=sorted(r['id'] for r in live_rows if r.get('status')=='live')
            if hour==22:extra=call('/matches',future_window(at),'future_window')
            elif mids and hour%9 in (0,1):extra=call('/matches/'+str(mids[hour%len(mids)]),{},'detail')
            elif hour%9==4:
                params={'limit':LIMIT,'offset':0}
                if hour==13:params['restated_since']=(at-dt.timedelta(days=1)).isoformat()
                else:params['offset']=LIMIT*((at.date().toordinal()+hour//9)%9)
                extra=call('/players',params,'roster')
            elif ids and hour%9!=7:extra=call('/players/'+str(ids[hour%len(ids)]),{},'profile')
            else:extra=call('/tournaments',{'limit':LIMIT,'offset':0},'tournaments')
        report['status']='observed' if extra is not None else 'partial'
    except urllib.error.HTTPError as e:
        report.update(status='failed',httpStatus=e.code)
    except Exception as e:
        report.update(status='failed',errorType=type(e).__name__)
    return report

def main():
    key=os.environ.get('LIVE_TENNIS_API_FREE_KEY')
    if not key:report={'status':'disabled','reason':'missing_key','requests':0}
    elif os.environ.get('GITHUB_ACTIONS')!='true' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise SystemExit('main workflow only')
    else:report=collect(key,os.environ.get('LIVE_TENNIS_MANUAL')=='true',os.environ.get('LIVE_TENNIS_HISTORY_SAMPLE')=='true',
                        os.environ.get('LIVE_TENNIS_USAGE_ONLY')=='true',os.environ.get('LIVE_TENNIS_FIXTURE_SWEEP')=='true')
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report))
    if report['status']=='failed':raise SystemExit(1)

def self_test():
    u={'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':10,'errors':2,'remaining_day':92}}
    assert usage(u)['safeRemaining']==88
    for bad in ({**u,'tier':'pro'},{**u,'today':{'calls':10,'errors':2,'remaining_day':99}}):
        try:usage(bad)
        except ValueError:pass
        else:raise AssertionError('unsafe quota accepted')
    row={'id':1,'start_time':'2026-12-01T18:00:00Z','is_qualifying':False,'player1_id':12,'player2_id':13,'surface':'hard'}
    f=fixtures({'data':[row,{'id':2,'start_time':None}]})
    assert f['byBangkokDate']=={'2026-12-02':1,'unknown_local_date':1}
    assert f['fieldsPresent']['is_qualifying']==1
    assert fixtures({'data':[row,row]})['validRows']==0
    assert matches({'data':[]})['coveragePct']['tier'] is None
    assert catalogue({'data':[{'id':'event','country':'THA'}]})['fieldsPresent']['country']==1
    assert profile({'id':1,'name':'Example'},1)['playerIdentityConfirmed']
    t=dt.datetime(2026,12,1,10,tzinfo=dt.timezone.utc)
    sc={'sets':[1,0],'games':[[6,3],[4,4]],'points':['0','0'],'server':1,'sequence':4,'timestamp':'2026-12-01T09:59:00Z'}
    assert score_fields(sc,t)['sourceAssertedWithinHour']
    assert not score_fields({**sc,'games':None},t)['usableScoreShape']
    assert not score_fields({**sc,'games':[[6,3],[4]]},t)['usableScoreShape']
    assert not score_fields({**sc,'verdict':{'kind':'withdrawn'}},t)['sourceAssertedWithinHour']
    assert not score_fields({**sc,'timestamp':None},t)['sourceAssertedWithinHour']
    assert not score_fields({**sc,'timestamp':'2026-12-01T11:00:00Z'},t)['sourceAssertedWithinHour']
    assert detail({'id':12,'status':'live','score':sc},12,t)['fieldsPresent']['usableScoreShape']==1
    try:detail({'id':13},12,t)
    except ValueError:pass
    else:raise AssertionError('wrong match')
    pr={'id':7,'birthday':'2000-01-01','ranking':10,'ranking_points':500,'ranking_status':'unranked','ranking_checked_at':'2026-11-30T00:00:00Z'}
    assert not profile(pr,7)['fieldPresence']['verifiedCurrentRank']
    assert profile({**pr,'ranking_status':'ranked'},7)['fieldPresence']['verifiedCurrentRank']
    pg={'data':[],'meta':{'count':200,'total':600,'has_more':True,'offset':0,'limit':200}}
    assert next_page(pg)==200
    assert next_page({'meta':{**pg['meta'],'has_more':False}}) is None
    assert next_page({'meta':{**pg['meta'],'offset':200}}) is None
    assert next_page({'meta':{'count':200,'total':600}}) is None
    hp=history_sample_params(t)
    assert hp['from']==hp['to']=='2026-11-30'
    hr=history_summary({'data':[{'id':12,'status':'completed','scheduled_time':'2026-11-30T18:00:00Z','winner':1,'tier':'utr','tape':{'coverage':'game'}},{'id':13,'status':'live','scheduled_time':'2026-11-30T18:00:00Z'}]},hp)
    assert hr['eligibleCompleted']==1 and hr['outOfScope']==1 and hr['byTier']=={'utr':1}
    assert hr['byBangkokDate']=={'2026-12-01':1} and hr['fieldsPresent']['winner']==1
    f={'data':[{'id':1,'match_id':7,'player1_id':12,'player2_id':13,'is_qualifying':None}]}
    m={'data':[{'id':7,'players':{'p1':{'id':12},'p2':{'id':13}},'surface':'hard','is_qualifying':False}]}
    j=fixture_match_audit(f,[m])['counts']
    assert j['confirmedOrderedParticipants']==1 and j['possibleFill_surface']==1 and j['possibleFill_is_qualifying']==1
    assert fixture_match_audit(f,[m,m])['counts']['ambiguousMatchRows']==1
    assert fixture_match_audit({'data':[{'id':1,'match_id':7,'player1_id':13,'player2_id':12}]},[m])['counts']['reversedParticipants']==1
    assert fixture_match_audit({'data':[{'id':7}]},[m])['counts']['noExplicitMatchId']==1
    # Exercise actual collector control flow without network or credentials.
    from unittest.mock import patch
    calls=[]
    def mock_get(path,params,key,history_approved=False):
        calls.append(path)
        if path=='/usage':return {'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':0,'errors':0,'remaining_day':100}}
        if path=='/fixtures':return {'data':[]}
        raise AssertionError('unexpected network route')
    with patch(__name__+'.get',side_effect=mock_get):
        check=collect('fake',usage_only=True)
        assert check['status']=='free_key_verified' and check['requests']==0 and calls==['/usage']
        calls.clear()
        check=collect('fake',manual=True)
        assert check['status']=='observed' and check['requests']==1 and calls==['/usage','/fixtures']
    calls.clear()
    with patch(__name__+'.get',return_value={'tier':'pro','base_tier':'pro'}) as request:
        check=collect('fake',manual=True)
        assert check['status']=='failed' and check['requests']==0 and request.call_count==1
    dates=fixtures({'data':[{'id':3,'event_date':'2026-12-02','start_time':None,'is_qualifying':None},{'id':4,'event_date':'2026-02-30','is_qualifying':False,'reason':'walkover'}]})
    assert dates['bySourceEventDate']=={'2026-12-02':1} and dates['byBangkokDate']=={'unknown_local_date':2}
    assert dates['qualifyingStates']=={'unknown':1,'main':1} and dates['terminalReasons']=={'walkover':1}
    page1={'data':[{'id':i,'is_qualifying':False} for i in range(1,201)],'meta':{'count':200,'total':201,'limit':200,'offset':0,'has_more':True}}
    page2={'data':[{'id':201,'is_qualifying':True,'round_label':'Qualifying: final round'}],'meta':{'count':1,'total':201,'limit':200,'offset':200,'has_more':False}}
    sw=sweep_summary([page1,page2])
    assert sw['allReportedRowsObserved'] and sw['validRows']==201 and sw['qualifyingRoundLabel']['coveragePct']==100
    assert not sweep_summary([page1])['allReportedRowsObserved']
    assert not sweep_summary([page1,{**page2,'data':[{'id':1}]}])['allReportedRowsObserved']
    assert not sweep_summary([page1,{**page2,'meta':{**page2['meta'],'total':202}}])['allReportedRowsObserved']
    calls=[]
    def sweep_get(path,params,key,history_approved=False):
        calls.append((path,params.get('offset')))
        if path=='/usage':return {'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':0,'errors':0,'remaining_day':100}}
        return page1 if params['offset']==0 else page2
    with patch(__name__+'.get',side_effect=sweep_get):
        sr=collect('fake',manual=True,sweep=True)
        assert sr['status']=='observed' and sr['requests']==2 and sr['fixtureSweep']['allReportedRowsObserved']
        assert calls==[('/usage',None),('/fixtures',0),('/usage',None),('/fixtures',200)]
    calls.clear()
    def hourly_get(path,params,key,history_approved=False):
        calls.append((path,params.get('offset')))
        if path=='/usage':return {'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':0,'errors':0,'remaining_day':100}}
        if path=='/matches':return {'data':[]}
        if 'tour' in params:return {'data':[],'meta':{'count':0,'total':0,'offset':0,'limit':200,'has_more':False}}
        return page1 if params['offset']==0 else page2
    with patch(__name__+'.get',side_effect=hourly_get):
        sr=collect('fake',at=t.replace(hour=9))
        assert sr['mode']=='hourly_fixture_slices' and sr['requests']==4 and len(sr['fixtureSlices'])==2
        assert all(s['allReportedRowsObserved'] for s in sr['fixtureSlices'])
        assert sr['fixtureSlices'][0]['filters']!=sr['fixtureSlices'][1]['filters']
        assert [p for p,_ in calls if p!='/usage']==['/fixtures','/matches','/fixtures','/fixtures']
    all_scopes={tuple(sorted(s.items())) for h in range(0,24,3) for s in fixture_scope_plan(t.replace(hour=h))}
    assert len(all_scopes)==13
    dup=sweep_summary([page1,{**page2,'data':[{'id':1}]}])
    assert dup['duplicateFixtureIds']==1 and dup['rowsWithDuplicateId']==2 and dup['distinctPositiveFixtureIds']==200
    calls.clear()
    with patch(__name__+'.get',side_effect=hourly_get):
        sr=collect('fake',at=t.replace(hour=10))
        assert sr['requests']==4 and sr['mode']=='hourly'
        assert [p for p,_ in calls if p!='/usage']==['/fixtures','/matches','/matches','/tournaments']
    day=dt.date(2026,12,1)
    row=['te-1','10:00','e','p1','p2','scheduled',None,'',[None,None],None,'singles','Thailand','2026-12-01',[],[],'men']
    doc={'date':day.isoformat(),'matches':[row],'players':{'p1':{'name':'John Example'},'p2':{'name':'Mark Sample'}},'events':{'e':{'title':'Test Open','surface':'MIXED'}}}
    src={'id':7,'tour':'challenger','status':'scheduled','gender':'men','is_qualifying':False,'draw':'singles','tournament':'Test Open','player1_name':'Mark Sample','player2_name':'John Example','player1_id':13,'player2_id':12,'start_time':'2026-12-01T03:00:00Z','event_date':'2026-12-01','round_code':'R32','surface':'hard'}
    rev=canonical_fixture_audit(doc,{'data':[src]},day)
    assert rev['counts']['exactReviewCandidates']==1 and rev['candidateProviderFieldsPresent']=={'round':1,'surface':1} and rev['verifiedImports']==0
    assert canonical_fixture_audit(doc,{'data':[src,src]},day)['counts']['noExactCandidateOnPage']==1
    assert canonical_fixture_audit(doc,{'data':[src,{**src,'id':8}]},day)['counts']['ambiguousProviderRows']==1
    assert canonical_fixture_audit(doc,{'data':[{**src,'event_date':'2026-12-27'}]},day)['counts']['providerDateConflict']==1
    assert canonical_fixture_audit(doc,{'data':[{**src,'player1_name':'Sample M.'}]},day)['counts']['providerIdentityInsufficient']==1
    assert canonical_fixture_audit(doc,{'data':[{**src,'tour':'challenger_doubles'}]},day)['counts']['noExactCandidateOnPage']==1
    rr=roster_summary({'data':[{'id':1,'is_doubles_team':False,'tour':'atp','ranking_status':'ranked','ranking':1800,'ranking_checked_at':t.isoformat()},
         {'id':2,'is_doubles_team':False,'tour':'wta','ranking_status':'unranked','ranking':1,'ranking_checked_at':t.isoformat()},
         {'id':3,'is_doubles_team':True,'tour':'atp','ranking':1},{'id':4}]},t)
    assert rr['eligibleIndividualPlayers']==2 and rr['doublesTeams']==1 and rr['unknownPlayerType']==1
    assert rr['distinctRecentPositions1to1800']=={'atp':1,'wta':0}
    assert rr['recentCheckedRankBands']['atp']=={'1501-1800':1}
    quality=matches({'data':[{'id':1,'status':'live','scheduled_time':'2027-01-01T00:00:00Z','score':{**sc,'observed_age_seconds':10,'corroborated':True,'is_tiebreak':False}},{'id':2,'status':'upcoming'}]},t)
    assert quality['liveQuality']['eligibleLive']==1 and quality['liveQuality']['confirmedWithin120s']==1
    assert quality['byBangkokSeason']=={'2027':1}
    assert catalogue({'data':[{'id':'event','indoor':False,'tier':'itf_w15'}]})['fieldsPresent']['indoor']==1
    assert fixtures({'data':[{'id':1,'event_date':'2026-12-27','start_time':'2026-10-21T12:00:00Z'}]})['calendarQuality']['dateConflictOverOneDay']==1
    assert fixtures({'data':[{'id':1,'event_date':'2026-12-02'}]})['calendarQuality']['dateOnly']==1
    fp={'from':'2026-12-31','to':'2027-01-14'}
    ff=future_summary({'data':[{'id':1,'status':'upcoming','scheduled_time':'2027-01-01T00:00:00Z'},{'id':2,'status':'live','scheduled_time':'2027-01-01T01:00:00Z'},{'id':3,'status':'upcoming','scheduled_time':None}]},fp,t)
    assert ff['eligibleUpcomingRows']==1 and ff['outsideRequestedScope']==1 and ff['unknownStart']==1 and ff['byBangkokSeason']=={'2027':1}
    assert future_window(t)['from']>t.date().isoformat()
    assert round_evidence({'is_qualifying':False,'round_code':'R32'})
    assert not round_evidence({'is_qualifying':None,'round_code':'R32'})
    assert not round_evidence({'is_qualifying':True,'round_code':'F'})
    assert round_evidence({'is_qualifying':True,'round_label':'Qualifying: final round'})
    assert not round_evidence({'is_qualifying':False,'round_code':'garbage'})
    qq=canonical_fixture_audit(doc,{'data':[dict(src,is_qualifying=True)]},day)
    assert qq['candidateProviderFieldsPresent']=={'surface':1}
    profiles=roster_summary({'data':[{'id':11,'is_doubles_team':False,'profile_version':1,'profile_restated_at':None},
        {'id':12,'is_doubles_team':False,'profile_version':2,'profile_restated_at':t.isoformat()},
        {'id':13,'is_doubles_team':False,'profile_version':2,'profile_restated_at':None}]},t)
    assert profiles['profileCorrectionStates']=={'original':1,'corrected':1,'unknownOrInconsistent':1}
    multi=matches({'data':[{'id':12,'status':'live','score':{**sc,'sources_count':2,'changing_sources_count':0}}]},t)
    assert multi['liveQuality']['multipleRecentSources']==1 and multi['liveQuality']['noScoreChangingSources']==1
    import copy
    short=copy.deepcopy(doc);short['players']['p1']['name']='Example J.'
    short['events']['e']['title']='Test Open challenger'
    rr=canonical_fixture_audit(short,{'data':[src]},day)
    assert rr['counts']['canonicalIdentityInsufficient']==1
    assert rr['expandedReview']['candidateLanes']=={'sameTitleSameMinute':1} and rr['verifiedImports']==0
    shifted={**src,'start_time':'2026-12-01T03:30:00Z'}
    assert candidate_lanes(short,[shifted],day)['candidateLanes']=={'sameTitleWithin60Minutes':1}
    assert candidate_lanes(short,[src,{**src,'id':99}],day)['ambiguities']=={'multipleCandidates':1}
    bad=copy.deepcopy(short);bad['players']['p1']['name']='James Example'
    assert not candidate_lanes(bad,[src],day)['candidateLanes']
    stale=matches({'data':[{'id':1,'status':'live','score':{**sc,'stale':True,'sources_count':2,'observed_age_seconds':10}}]},t)
    assert stale['liveQuality']['recentButMarkedStale']==1 and 'strictUsableRecentScore' not in stale['liveQuality']
    good=matches({'data':[{'id':1,'status':'live','score':{**sc,'stale':False,'sources_count':2,'observed_age_seconds':10}}]},t)
    assert good['liveQuality']['strictUsableRecentScore']==1
    print('PASS Live Tennis FREE quota, pagination, history sample and schema checks')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:self_test()
    else:main()
