"""Private diagnostic collector for Live Tennis API's direct FREE key.
Reference: https://docs.livetennisapi.com/reference.html
No paid endpoints, public writes, or automatic subscriptions.
"""
import datetime as dt
import gzip
import hashlib
import json
import math
import os
import pathlib
import re
import runpy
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
# Reserve enough for 39 two-page fixture attempts in a provider day.
FIXTURE_RESERVE=78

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

def fixture_reserve(receipt,at,*,run_calls=0):
    """Release elapsed windows only with matching clock and provider-day evidence."""
    stamp=instant(receipt.get('as_of'))
    history=receipt.get('history')
    if (not stamp or stamp.utcoffset()!=dt.timedelta() or
            abs(stamp-at)>dt.timedelta(minutes=5) or stamp.date()!=at.astimezone(dt.timezone.utc).date()
            or not isinstance(history,list) or not history):
        return FIXTURE_RESERVE
    bucket=obj(history[-1])
    today=obj(receipt.get('today'))
    # The rolling history aggregate can lag the current balance by the
    # successful reads just made in this run. Do not relax the day, clock,
    # error count or the actual /usage balance. Never carry this across runs.
    if (bucket.get('day')!=stamp.date().isoformat() or
            not all(integer(x.get(k)) for x in (today,bucket) for k in ('calls','errors')) or
            bucket['errors']!=today['errors'] or bucket['calls']<bucket['errors'] or
            not 0<=today['calls']-bucket['calls']<=run_calls):
        return FIXTURE_RESERVE
    # Two pages per remaining 38-minute window and two extra attempts for
    # clock skew and Bangkok midnight. Only /usage can replenish the balance.
    midnight=stamp.replace(hour=0,minute=0,second=0,microsecond=0)+dt.timedelta(days=1)
    remaining=math.ceil((midnight-min(stamp,at))/dt.timedelta(minutes=38))
    return min(FIXTURE_RESERVE,2*(remaining+2))


def get(path,params,key,history_approved=False):
    # Only the separately approved free history sample is allowed beyond core FREE routes.
    if path not in ('/usage','/fixtures','/matches','/players','/tournaments') and not re.fullmatch(r'/(?:players|matches)/[1-9][0-9]*',path) and not (history_approved and path=='/history/matches'):
        raise ValueError('route not allowed')
    if path=='/history/matches' and (not history_approved or set(params)!={'from','to','limit','offset'} or params['limit']!=LIMIT or params['offset']!=0):raise ValueError('history sample not allowed')
    if path=='/matches' and params.get('status') not in ('live','upcoming'):raise ValueError('status not allowed')
    req=urllib.request.Request(BASE+path+('?' +urllib.parse.urlencode(params) if params else ''),
        headers={'Authorization':'Bearer '+key,'Accept':'application/json'})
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

MAX_OUTLOOK_DAYS = 90


def daily_projection(payload,at,day_offset=0):
    """Additive Bangkok-date fixture rows; never mapped to legacy tennis IDs."""
    if type(day_offset) is not int or not 0<=day_offset<=MAX_OUTLOOK_DAYS:raise ValueError('Invalid fixture horizon')
    rows,_=unique_rows(payload)
    today=(at.astimezone(TZ).date()+dt.timedelta(days=day_offset)).isoformat()
    checked=at.astimezone(dt.timezone.utc).isoformat()
    counts=Counter(r.get("match_id") for r in rows if ident(r.get("match_id")))
    # Conflicting fixture IDs for the same pair at one instant are not two
    # matches. Do not prefer a provisional row or infer a winner by ordering.
    def pair_key(r):
        a,b=r.get('player1_id'),r.get('player2_id')
        start=instant(r.get('start_time'))
        if start and ident(a) and ident(b):
            return start,frozenset((a,b))
    pairs=Counter(pair_key(r) for r in rows)
    out=[]
    for r in rows:
        start=instant(r.get('start_time'))
        pair=pair_key(r)
        if pair and (pairs[pair]!=1 or len(pair[1])!=2):continue
        mid=r.get('match_id')
        a=r.get('player1_name');b=r.get('player2_name')
        fixture_id=r.get('id')
        # A date in the provider's schedule is useful even without a clock.
        # It is explicitly not represented as a converted Bangkok start.
        date_only_fixture=r.get('start_time') is None and date_only(r.get('event_date'))==dt.date.fromisoformat(today)
        if ((start is None and not date_only_fixture) or
            (start is not None and start.astimezone(TZ).date().isoformat()!=today) or
            (ident(mid) and counts[mid]!=1) or (not ident(mid) and (mid is not None or not ident(fixture_id))) or
            not named(a) or not named(b)):
            continue
        match_key='lta-tennis-'+(str(mid) if ident(mid) else 'fixture-'+str(fixture_id))
        gender=str(r.get('gender') or '').strip().lower()
        gender='men' if gender in ('men','male','atp') else 'women' if gender in ('women','female','wta') else (
            'mixed' if gender in ('mixed','mixed doubles') and fixture_draw(r)=='doubles' else '')
        status={'scheduled':'scheduled','live':'live','completed':'completed','finished':'completed',
                'cancelled':'cancelled','canceled':'cancelled','postponed':'postponed',
                'retired':'retired','walkover':'walkover'}.get(str(r.get('status')).lower(),'unconfirmed')
        reason=str(r.get('reason') or '').strip().lower()
        if status in ('completed','cancelled') and reason in ('retired','walkover'):status=reason
        if start is None and status in ('scheduled','live'):status='unconfirmed'
        if status=='scheduled' and start is not None and start<=at:status='unconfirmed'
        if not ident(mid) and status in ('live','completed'):status='unconfirmed'
        qualifying=r.get('is_qualifying')
        draw_info={}
        if qualifying is True:
            label=r.get('round_label')
            draw_info={'isQualifying':True}
            if named(label) and len(label.strip())<=80 and not re.search(r'[\x00-\x1f\x7f]',label.strip()):
                draw_info['roundLabel']=label.strip()
        elif qualifying is False:
            draw_info={'isQualifying':False}
            code=r.get('round_code')
            if isinstance(code,str) and code in ROUND_CODES-{'Q','Q1','Q2','Q3','Q4'}:
                draw_info['roundCode']=code
        # A national tie is not a player fixture. Keep native team receipts
        # separate from the singles and doubles rubbers of the same event.
        if r.get('tour') in ('teams_men','teams_women','teams_mixed'):
            draw_info['contestKind']='team'
        out.append({'id':match_key,'date':today,'start':start.isoformat() if start else None,
                    'time':start.astimezone(TZ).strftime('%H:%M') if start else None,'competition':r.get('tournament') if named(r.get('tournament')) else 'ยังไม่ระบุรายการ',
                    'a':a.strip(),'b':b.strip(),'gender':gender,'surface':r.get('surface') if named(r.get('surface')) else '',
                    'status':status,'provider':'LiveTennisAPI','checkedAt':checked,**({'dateBasis':'provider_event_date'} if not start else {}),**draw_info})
    return sorted(out,key=lambda x:(x['time'] or '99:99',x['competition'],x['a'],x['b']))

def future_schedule(batch,at,horizon=30):
    if type(horizon) is not int or not 2<=horizon<=MAX_OUTLOOK_DAYS:
        raise ValueError('Invalid forward window')
    # Use only already downloaded fixtures with an explicit start instant.
    # Date-only fixtures cannot be assigned to a future Bangkok day.
    offsets={(start.astimezone(TZ).date()-at.astimezone(TZ).date()).days
             for raw in batch['data'] if isinstance(raw,dict) and (start:=instant(raw.get('start_time')))}
    boards={}
    for offset in sorted(d for d in offsets if 2<=d<=horizon):
        rows=[]
        previous=None
        for row in daily_projection(batch,at,offset):
            if (row['status'] not in ('scheduled','cancelled','postponed') or not row['start']
                    or row['competition']=='ยังไม่ระบุรายการ' or exact_title(row['a'])==exact_title(row['b'])):
                continue
            if row['status']!='scheduled' and not provider_match_key(row):
                # A cancelled provisional slot without a native match ID
                # can only withdraw the exact fixture we already stored.
                if previous is None:
                    try:
                        previous={r['id']:r for r in retained_board(row['date'])}
                    except (OSError,TypeError,ValueError,KeyError):
                        previous={}
                old=previous.get(row['id'])
                if not old or any(old.get(k)!=row.get(k) for k in (
                        'date','start','competition','gender','contestKind','a','b')):
                    continue
            rows.append(row)
        if rows:boards[rows[0]['date']]=rows
    return boards


def forward_field_queue(batch,boards,at):
    # Only enrich the near schedule from an already requested slate. This
    # queue does not participate in the decision to make a /matches request.
    today=at.astimezone(TZ).date()
    queue=[]
    for day,rows in boards.items():
        if not 2<=(dt.date.fromisoformat(day)-today).days<=7:continue
        eligible=[r for r in rows if r['status']=='scheduled' and provider_match_key(r)
                  and r.get('contestKind')!='team' and r['gender'] in ('men','women')]
        if eligible:
            retain_daily_fields(batch,eligible,day)
            queue.extend(r for r in eligible if missing_singles_rank(r))
    return queue


def provider_match_key(row):
    match=re.fullmatch(r'lta-tennis-([1-9][0-9]*)',str(row.get('id','')))
    return int(match[1]) if match else None


def fixture_draw(f):
    if f.get('tour') in ('teams_men','teams_women','teams_mixed'):return None
    # Fixtures normally do not carry a draw field. Require both doubles slots
    # to be named as teams before pursuing doubles score evidence.
    names=[f.get('player1_name'),f.get('player2_name')]
    teams=all(isinstance(x,str) and len(x.split('/'))==2 and all(p.strip() for p in x.split('/')) for x in names)
    draw='doubles' if teams else 'singles' if all(named(x) and '/' not in x for x in names) else None
    return draw if f.get('draw') in (None,draw) else None


def live_fixture_candidates(batch, rows):
    eligible={provider_match_key(row):row for row in rows
              if row['status'] in ('live','unconfirmed') and instant(row.get('start')) and provider_match_key(row)}
    raw,_=unique_rows(batch)
    return {r['match_id']:(r,eligible[r['match_id']]) for r in raw
            if ident(r.get('match_id')) and r['match_id'] in eligible and
            r.get('status') in ('scheduled','live') and fixture_draw(r) in ('singles','doubles') and
            ident(r.get('player1_id')) and ident(r.get('player2_id')) and
            r['player1_id']!=r['player2_id'] and named(r.get('tournament'))}


def matched_daily_fields(f,m,observed):
    """Only metadata attached to the exact already-requested match and sides."""
    draw=fixture_draw(f)
    start=instant(f.get('start_time'))
    outer=obj(m.get('players'))
    players=[obj(outer.get(k)) for k in ('p1','p2')]
    expected=[f.get('player1_id'),f.get('player2_id')]
    if (not start or draw is None or not ident(f.get('match_id')) or m.get('id')!=f['match_id'] or
        (draw=='singles' and any(p.get('is_doubles_team') is True for p in players)) or
        not all(ident(x) for x in expected) or expected[0]==expected[1] or
        not all(ident(p.get('id')) for p in players) or [p.get('id') for p in players]!=expected or m.get('draw')!=draw or
        m.get('gender')!=f.get('gender') or exact_title(m.get('tournament'))!=exact_title(f.get('tournament')) or
        instant(m.get('scheduled_time'))!=start):return None
    result={'draw':draw,'observedAt':observed.isoformat(),'binding':final_binding(f)}
    if m.get('surface') in ('hard','clay','grass'):
        result['surface']=m['surface']
    if type(m.get('indoor')) is bool:
        result['indoor']=m['indoor']
    tier=m.get('tier')
    if isinstance(tier,str) and re.fullmatch(r'(?:grand_slam|atp_(?:250|500|1000|finals)|wta_(?:125|250|500|1000|finals)|challenger_(?:50|75|100|125|175)|itf_(?:m(?:15|25)|w(?:15|25|35|40|50|60|75|80|100))|juniors|utr|exhibition)',tier):
        result['tier']=tier
    ranks=[]
    for p in players:
        t=instant(p.get('ranking_checked_at')); rank=p.get('ranking')
        ranks.append({'rank':rank,'checkedAt':t.isoformat()} if draw=='singles' and
                     p.get('ranking_status')=='ranked' and ident(rank) and rank<=10000 and t and
                     dt.timedelta(0)<=observed-t<=dt.timedelta(days=7) else None)
    if any(ranks):result['ranks']=ranks
    return result


def missing_singles_rank(row):
    proof=obj(row.get('matchFields'))
    return not proof or (proof.get('draw')=='singles' and
                         sum(bool(v) for v in proof.get('ranks',[]))<2)


def merge_match_fields(row, fields):
    """Preserve a verified side when a later exact response omits its ranking."""
    old=obj(row.get('matchFields'))
    if old and (old['binding']!=fields['binding'] or old['draw']!=fields['draw'] or
                instant(old['observedAt'])>instant(fields['observedAt'])):
        return False
    seen=instant(fields['observedAt'])
    ranks=[]
    for i in (0,1):
        prior=old.get('ranks',[None,None])[i]
        fresh=fields.get('ranks',[None,None])[i]
        if prior and seen-instant(prior['checkedAt'])<=dt.timedelta(days=7):
            if not fresh or instant(prior['checkedAt'])>=instant(fresh['checkedAt']):
                fresh=prior
        ranks.append(fresh)
    merged={**old,**fields}
    merged.pop('ranks',None)
    if any(ranks):merged['ranks']=ranks
    row['matchFields']=merged
    return True


def player_label_agrees(label,name):
    label=exact_title(label)
    if label==exact_title(name):return True
    # A title, kickoff and provider match ID have already matched.
    # Compare every initial, including surname-first display forms.
    tokens=lambda text:re.findall(r"[^\W_]+",exact_title(text))
    left,right=tokens(label),tokens(name)
    if len(left)!=len(right) or len(left)<2:return False
    def variants(parts):
        yield parts
        if len(parts[0])>1:yield parts[1:]+parts[:1]
    return any(x[-1]==y[-1] and len(x[-1])>1 and all(
        a==b or min(len(a),len(b))==1 and a[0]==b[0] for a,b in zip(x[:-1],y[:-1]))
        for x in variants(left) for y in variants(right))


def upcoming_sides(fixture,match):
    """Reorient only pre-match profile metadata. Scores and results stay ordered."""
    if match.get('status')!='upcoming' or match.get('outcome') is not None:return None
    players=[obj(obj(match.get('players')).get(k)) for k in ('p1','p2')]
    ids=[p.get('id') for p in players]
    expected=[fixture.get(k) for k in ('player1_id','player2_id')]
    if not all(map(ident,ids+expected)) or ids[0]==ids[1]:return None
    if ids==expected:
        if match.get('draw')=='singles':
            for key,p in zip(('player1_name','player2_name'),players):
                if (len(exact_title(fixture.get(key)).split())>=2 and named(p.get('name'))
                        and not player_label_agrees(fixture[key],p['name'])):
                    return None
        return match
    if ids!=expected[::-1] or match.get('draw')!='singles':return None
    # The IDs alone do not explain contradictory provider names. Require both
    # labels to agree uniquely before accepting a reversed participant list.
    one,two=reversed(players)
    for key,player,other in [('player1_name',one,two),('player2_name',two,one)]:
        if (not named(player.get('name')) or
                not player_label_agrees(fixture.get(key),player['name']) or
                player_label_agrees(fixture.get(key),other.get('name'))):
            return None
    return dict(match,players={'p1':one,'p2':two})


def match_projection(m,at,observed,prior=None,audit=None):
    """Use a native FREE Match response as its own evidence, never a guessed fixture."""
    mid=m.get('id')
    start=instant(m.get('scheduled_time'))
    status=m.get('status')
    # A national tie can resemble a singles match. Never publish a team
    # participant or team rank as an individual player.
    if (m.get('tour') in ('teams_men','teams_women','teams_mixed')
            or re.search(r'\bteams?\b',exact_title(m.get('tournament')))
            or (prior and prior.get('contestKind')=='team')):
        return None
    # A native UTR match can have no gender or draw. Do not turn the
    # shape of a participant label into a published singles classification.
    unclassified=(m.get('tier')=='utr' and m.get('gender') is None and m.get('draw') is None)
    if (not ident(mid) or not start or not named(m.get('tournament')) or
            (not unclassified and (m.get('gender') not in ('men','women','mixed') or
                                   m.get('gender')=='mixed' and m.get('draw')!='doubles' or
                                   m.get('draw') not in ('singles','doubles'))) or
            status not in ('upcoming','live','completed') or
            (status=='upcoming' and start<=observed) or (status!='upcoming' and start>observed) or
            (status=='completed' and not prior)):
        return None
    offset=(start.astimezone(TZ).date()-at.astimezone(TZ).date()).days
    if offset not in (0,1):return None
    players=[obj(obj(m.get('players')).get(k)) for k in ('p1','p2')]
    if not all(ident(p.get('id')) and named(p.get('name')) for p in players):return None
    a,b=players
    if any(p.get('is_doubles_team') is True for p in players) and m.get('draw')!='doubles':return None
    if a['id']==b['id'] or exact_title(a['name'])==exact_title(b['name']):return None
    if status=='upcoming' and m.get('outcome') is not None:return None
    if prior and status=='upcoming' and m.get('draw')=='singles' and prior.get('matchFields'):
        # A retained native row stores the ordered ID binding, not raw IDs.
        # Restore its A/B order only if both labels agree. The full digest
        # (including tournament, gender and time) must still match below.
        if (player_label_agrees(prior['a'],b['name']) and player_label_agrees(prior['b'],a['name'])
                and not player_label_agrees(prior['a'],a['name']) and not player_label_agrees(prior['b'],b['name'])):
            a,b=b,a
            m=dict(m,players={'p1':a,'p2':b})
        if not player_label_agrees(prior['a'],a['name']) or not player_label_agrees(prior['b'],b['name']):
            return None
    f={k:m[k] for k in ('id','gender','draw','tournament','surface','round_code','round_label','is_qualifying') if k in m}
    f.update(match_id=mid,start_time=start.isoformat(),status='scheduled' if status=='upcoming' else status,
             player1_id=a['id'],player2_id=b['id'],player1_name=a['name'],player2_name=b['name'])
    row=daily_projection({'data':[f]},at,offset)[0]
    if unclassified:
        if m.get('outcome') is not None and not (status=='completed' and m['outcome']=='completed'):return None
        binding=hashlib.sha256(json.dumps([mid,a['id'],b['id'],start.isoformat(),
                                           exact_title(row['competition'])]).encode()).hexdigest()
        if prior and (prior.get('unclassifiedBinding')!=binding or prior['date']!=row['date'] or
                      prior['status']=='completed'):return None
        if status=='completed':
            # The provider confirms completion but not the format needed
            # to validate the winner and set rules.
            return dict(row,matchEndpoint='detail',unclassifiedBinding=binding,settlementPending=True)
        if status=='live' and not attach_live_score(f,row,m,observed):return None
        return dict(row,matchEndpoint=status,unclassifiedBinding=binding)
    fields=matched_daily_fields(f,m,observed)
    if not fields:return None
    if prior:
        if (prior['id']!=row['id'] or prior['gender']!=row['gender'] or instant(prior['start'])!=start
                or exact_title(prior['competition'])!=exact_title(row['competition'])
                or prior.get('finalResult') or prior['status'] in ('walkover','cancelled','retired','postponed')
                or prior['status']=='completed' and status!='completed'
                or prior['status']=='live' and status=='upcoming'):
            return None
        # Historical fixtures may predate ordered ID bindings. Require the
        # exact match key, event, gender, clock AND both ordered source labels.
        if prior.get('matchFields'):
            if prior['matchFields']['binding']!=fields['binding']:return None
            row['matchFields']=prior['matchFields']
        else:
            if not all(player_label_agrees(prior[k],row[k]) and not player_label_agrees(prior[k],row[other])
                       for k,other in [('a','b'),('b','a')]):return None
        for key in ('isQualifying','roundCode','roundLabel','surface'):
            if prior.get(key) not in (None,''):
                if row.get(key) not in (None,'',prior[key]):return None
                row[key]=prior[key]
    if not merge_match_fields(row,fields):return None
    if status=='completed':
        reason={}
        result=final_result(f,m,observed,reason)
        if result:
            row['finalResult']=result
        elif reason.get('reason') in ('settlement_not_completed','incomplete_final_evidence'):
            # The native lifecycle can be completed before settlement is
            # available. Do not infer a winner or scores from that status.
            if m.get('outcome') not in (None,'completed'):return None
            row['settlementPending']=True
        else:
            if audit is not None:audit['rejectedSettlement']=reason.get('reason')
            return None
    elif status=='live':
        if not add_live_snapshots({mid:(f,row)},{'data':[m]},observed):return None
    row['matchEndpoint']='detail' if prior else status
    return row


def retained_board(day):
    path=ROOT/'dist'/'live-tennis-daily'/'tennis'/(day+'.json.gz')
    if not path.is_file():return []
    worker=runpy.run_path(str(ROOT/'scripts'/'tennis-workers-sidecar.py'))
    return worker['validate'](path.read_bytes(),day)['matches']


def native_pair(m):
    ids=[obj(obj(m.get('players')).get(side)).get('id') for side in ('p1','p2')]
    start=instant(m.get('scheduled_time'))
    if start and all(map(ident,ids)):
        return start.astimezone(TZ).date(),frozenset(ids)


def priority_slate(status,at):
    # The first 200 unbounded matches may belong to later tournaments.
    # Use the existing FREE window syntax and filter the responses locally too.
    first=at.astimezone(TZ).replace(hour=0,minute=0,second=0,microsecond=0)
    last=first+dt.timedelta(days=2,seconds=-1)
    return {'status':status,'limit':LIMIT,'offset':0,
            'from':first.astimezone(dt.timezone.utc).isoformat(),
            'to':last.astimezone(dt.timezone.utc).isoformat()}


def recover_match_rows(report,batch,at,call,retained,upcoming=None,live_page=None,*,read_blocked=None):
    """Fill missing slates inside the same four-call ceiling and fixture reserve."""
    days={report['dailyDate']:report['dailyMatches'],report['dailyNextDate']:report['dailyNextMatches']}
    empty=not any(days.values())
    existing={r['id'] for rows in days.values() for r in rows}
    source_ids={r.get('match_id') for r in batch['data'] if isinstance(r,dict) and ident(r.get('match_id'))}
    # This is an exclusion key only. A provisional fixture ID and a native
    # match ID occupy different namespaces. Never assume equal numbers match.
    fixture_pairs=set()
    for raw in batch['data']:
        f=obj(raw)
        if not ident(f.get('player1_id')) or not ident(f.get('player2_id')):continue
        start=instant(f.get('start_time'))
        day=start.astimezone(TZ).date() if start else date_only(f.get('event_date'))
        fixture_pairs.add((day,frozenset((f['player1_id'],f['player2_id']))))
    # A native ID on both pages may have transitioned during collection.
    # Do not choose one or mix the two observations.
    supplied=[obj(m) for slate in (upcoming,live_page[0] if live_page else None)
              for m in obj(slate).get('data',[])]
    native_ids=Counter(m['id'] for m in supplied if ident(m.get('id')))
    native_pairs=Counter(native_pair(m) for m in supplied)
    pending={provider_match_key(r):r for r in retained.values()
             if r['date']==report['dailyDate'] and r['id'] not in existing and provider_match_key(r)
             and provider_match_key(r) not in source_ids and provider_match_key(r) not in native_ids
             and r.get('contestKind')!='team' and instant(r.get('start')) and instant(r['start'])<=at
             and r['status'] in ('live','scheduled','unconfirmed','completed') and not r.get('finalResult')}
    # /fixtures can be complete as a schedule feed but omit whole native
    # qualifying draws. Saved IDs prompt a check, never a status change.
    missing=sum(1 for r in retained.values() if r['date'] in days
                and r.get('matchEndpoint')=='upcoming' and r['status'] in ('scheduled','unconfirmed')
                and r['id'] not in existing and provider_match_key(r)
                and provider_match_key(r) not in source_ids and instant(r.get('start'))
                and instant(r['start'])>at)
    recent=sum(1 for r in pending.values() if r['status']!='completed'
               and at-instant(r['start'])<=dt.timedelta(hours=3))
    audit=report['matchRecovery']={'pending':len(pending),'missingUpcoming':missing,
                                  'recentStarts':recent,'accepted':0,'state':'checked'}
    def insert(row):
        if not row or row['id'] in existing:return
        prior=retained.get(row['id'])
        if prior and prior['date']!=row['date']:return
        for other in [*days[row['date']],*retained.values()]:
            if (other['id']!=row['id'] and instant(other.get('start'))==instant(row['start']) and
                    {exact_title(other[k]) for k in ('a','b')}=={exact_title(row[k]) for k in ('a','b')}):return
        days[row['date']].append(row)
        existing.add(row['id'])
        audit['accepted']+=1
    try:
        # Reuse the existing detail slot for a whole missing draw. During
        # play, give live scores a turn as the number of recent starts grows.
        # Never spend a second request on a page we already have.
        hour=at.astimezone(TZ).hour
        idle=not pending and live_page is None and report['requests']==1 and hour%2==0
        discover=not all(days.values()) and (bool(pending) or idle)
        bulk=missing>1
        turns=[]
        if not empty and upcoming is None and (bulk or discover):
            turns.append('upcoming')
        if not empty and live_page is None and recent>1:
            turns.insert(0 if recent>=missing else len(turns),'live')
        elif bulk and pending and turns:
            # While most of a draw is still ahead, recheck it twice per
            # rotation. Keep the third turn for individual settlements.
            turns.append('upcoming')
        if pending:
            turns.append('detail')
        preferred=turns[hour%len(turns)] if turns else None
        if preferred:
            audit['plannedTurn']=preferred
        def read_slate(status):
            page=call('/matches',priority_slate(status,at),status,reserve=FIXTURE_RESERVE)
            if page is None:
                audit['state']='quota_reserved'
                return None
            for match in page.get('data',[]):
                if ident(obj(match).get('id')):
                    native_ids[match['id']]+=1
                    native_pairs[native_pair(match)]+=1
            return page

        def optional_turn():
            nonlocal live_page,upcoming
            if preferred in ('upcoming','live') and report['requests']<4:
                page=read_slate(preferred)
                if page is None:return
                if preferred=='live':
                    live_page=page,dt.datetime.now(dt.timezone.utc)
                    audit['detailSlot']='recent_starts'
                else:
                    upcoming=page
                    audit['detailSlot']='priority_slate'
            elif pending and report['requests']<4:
                mid=next_pending(sorted(pending),at,interval_hours=len(turns))
                match=call('/matches/'+str(mid),{},'detail',reserve=FIXTURE_RESERVE)
                if match is None:
                    audit['state']='quota_reserved'
                    return
                old=pending[mid]
                projected=match_projection(match,at,dt.datetime.now(dt.timezone.utc),old,audit)
                audit['detailChecks']={'time':instant(match.get('scheduled_time'))==instant(old['start']),
                    'event':exact_title(match.get('tournament'))==exact_title(old['competition']),
                    'gender':match.get('gender')==old['gender'],'draw':match.get('draw') in ('singles','doubles'),
                    'hasNames':all(named(obj(obj(match.get('players')).get(k)).get('name')) for k in ('p1','p2')),
                    'accepted':bool(projected)}
                insert(projected)
        try:
            if read_blocked:
                audit['state']=read_blocked
            else:
                optional_turn()
        except (OSError,TypeError,ValueError,KeyError):
            # A failed optional read must not discard another validated page.
            audit['state']='unavailable'
        for status in ('upcoming','live'):
            slate=upcoming if status=='upcoming' else None
            seen=None
            if status=='live' and live_page is not None:
                slate,seen=live_page
            if slate is None:
                if not empty or report['requests']>=4 or audit['state']!='checked':continue
                slate=read_slate(status)
                if slate is None:return
            observations,meta=unique_rows(slate)
            audit[status]={'rows':meta['rowsReturned'],'rejected':meta['rejectedRows'],'hasMore':meta['hasMore']}
            seen=seen or dt.datetime.now(dt.timezone.utc)
            pairs=Counter(native_pair(m) for m in observations)
            for match in observations:
                if match.get('status')!=status or match['id'] in source_ids:continue
                pair=native_pair(match)
                if (not pair or pairs[pair]!=1 or pair in fixture_pairs or
                        native_ids[match['id']]>1 or native_pairs[pair]>1):continue
                prior=retained.get('lta-tennis-'+str(match['id']))
                row=match_projection(match,at,seen,prior)
                if not row:continue
                # Retention supplied an identity check, not a /matches/{id} read.
                row['matchEndpoint']=status
                if any(other['id'].startswith('lta-tennis-fixture-') and other['date']==row['date']
                       and exact_title(other['competition'])==exact_title(row['competition'])
                       and (not other.get('start') or instant(other['start'])==instant(row['start']))
                       for other in [*days[row['date']],*retained.values()]):
                    continue
                insert(row)
    except (OSError,TypeError,ValueError,KeyError):
        audit['state']='unavailable'
    finally:
        for rows in days.values():
            rows.sort(key=lambda r:(r['time'] or '99:99',r['competition'],r['a'],r['b']))


def reconcile_daily_rows(report,retained):
    """A partial /fixtures page is not a withdrawal of an earlier /matches row."""
    worker=runpy.run_path(str(ROOT/'scripts'/'tennis-workers-sidecar.py'))
    days={report['dailyDate']:report['dailyMatches'],report['dailyNextDate']:report['dailyNextMatches']}
    observed=[r for rows in (*days.values(),*report['futureBoards'].values()) for r in rows]
    seen={r['id'] for r in observed}
    contests={worker['contest_key'](r) for r in observed}
    def possible_alias(row):
        # Exclusion only. Full-name /matches rows may reappear as a numbered
        # ITF fixture with shortened names. Never transfer ranks via this key.
        title=re.sub(r' (?:[1-9][0-9]{0,2}|\([^()]+\))$','',exact_title(row['competition']))
        def player(value):
            words=exact_title(value).split()
            return (words[0][0],words[-1]) if words else None
        return row['date'],title,frozenset(player(row[k]) for k in 'ab')
    aliases={possible_alias(r) for r in observed}
    scope=report['dailyScope']
    for day,rows in days.items():
        if not rows:continue  # No new observation. Leave the old file intact.
        for row in rows:
            old=retained.get(row['id'])
            if (not old or not old.get('start') or not row.get('start') or old['date']!=day
                    or old['status'] not in ('scheduled','unconfirmed') or row['status']!='scheduled'):
                continue
            updated=worker['forward_update'](row,old)
            if updated and 'originalStart' in updated:
                row.update(updated)
        for old in retained.values():
            if (old['date']!=day or old['id'] in seen or worker['contest_key'](old) in contests
                    or (old.get('matchEndpoint') and possible_alias(old) in aliases)
                    or not provider_match_key(old) or instant(old['checkedAt'])>=instant(report['dailyCheckedAt'])):
                continue
            rows.append(worker['retain_observation'](old))
            contests.add(worker['contest_key'](old))
        rows.sort(key=lambda r:(r['time'] or '99:99',r['competition'],r['a'],r['b']))
    for name,test in [('retainedRowsByDate',lambda r:r.get('retained') is True),
                      ('matchRowsByDate',lambda r:'matchEndpoint' in r and not r.get('retained'))]:
        counts={day:sum(test(r) for r in rows) for day,rows in days.items()}
        if any(counts.values()):scope[name]=counts


def upcoming_fields(batch,rows,slate,seen):
    # Reuse one quota-checked page across eligible Bangkok days. No name-only joins.
    fixtures,_=unique_rows(batch)
    details,_=unique_rows(slate)
    matches={r['id']:r for r in details if r.get('status')=='upcoming' and r.get('outcome') is None}
    counts=Counter(f.get('match_id') for f in fixtures if ident(f.get('match_id')))
    by_id={f['match_id']:f for f in fixtures if ident(f.get('match_id')) and counts[f['match_id']]==1}
    added=0
    for row in rows:
        mid=provider_match_key(row)
        fixture=by_id.get(mid)
        if (row['status']!='scheduled' or not fixture or mid not in matches or
            fixture.get('gender') not in ('men','women') or not named(fixture.get('tournament')) or
            not missing_singles_rank(row) or not instant(row.get('start')) or instant(row['start'])<=seen):
            continue
        aligned=upcoming_sides(fixture,matches[mid])
        if not aligned:continue
        proof=matched_daily_fields(fixture,aligned,seen)
        if proof and merge_match_fields(row,proof):
            added+=1
    return added


def retain_daily_fields(batch,rows,day):
    # A metadata observation must remain bound to the same provider ID,
    # same draw, same players, date, scheduled instant and event.
    try:
        worker=runpy.run_path(str(ROOT/'scripts'/'tennis-workers-sidecar.py'))
        raw=(ROOT/'dist'/'live-tennis-daily'/'tennis'/(day+'.json.gz')).read_bytes()
        old=worker['validate'](raw,day)
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return
    history={x['id']:x['matchFields'] for x in old['matches'] if 'matchFields' in x}
    originals,_=unique_rows(batch)
    inputs={x['match_id']:x for x in originals if ident(x.get('match_id'))}
    for r in rows:
        f=inputs.get(provider_match_key(r))
        fields=history.get(r['id'])
        if (f and fields and fixture_draw(f) and f.get('gender') in ('men','women','mixed') and
            all(ident(f.get(k)) for k in ('player1_id','player2_id')) and instant(f.get('start_time')) and
            final_binding(f)==fields['binding']):
            if dt.timedelta()<=instant(r['checkedAt'])-instant(fields['observedAt'])<=dt.timedelta(days=7):
                ranks=[p if p and instant(r['checkedAt'])-instant(p['checkedAt'])<=dt.timedelta(days=7)
                       else None for p in fields.get('ranks',[])]
                r['matchFields']={k:v for k,v in fields.items() if k!='ranks'}
                if any(ranks):r['matchFields']['ranks']=ranks


def attach_live_score(f,row,m,observed):
    score=obj(m.get('score'));stamp=instant(score.get('timestamp'))
    if (not score_fields(score,observed)['usableScoreShape'] or not stamp or
            stamp<instant(f.get('start_time')) or not 0<=(observed-stamp).total_seconds()<=120 or score.get('stale') is not False or
            not integer(score.get('observed_age_seconds')) or score['observed_age_seconds']>120 or
            not integer(score.get('sources_count')) or score['sources_count']<1 or
            any(n>99 for side in score['games'] for n in side) or any(n>3 for n in score['sets'])):return False
    row['status']='live'
    row['liveSnapshot']={'at':stamp.isoformat(),'observedAt':observed.isoformat(),
                         'sets':score['sets'],'games':score['games']}
    return True


def add_live_snapshots(candidates, payload, observed):
    live_rows,_=unique_rows(payload)
    count=0
    for m in live_rows:
        if m['id'] not in candidates or m.get('status')!='live' or m.get('outcome') is not None:continue
        f,row=candidates[m['id']]
        players=obj(m.get('players'))
        ids=tuple(obj(players.get(k)).get('id') for k in ('p1','p2'))
        if (not all(ident(x) for x in ids) or ids!=(f['player1_id'],f['player2_id']) or
                m.get('draw')!=fixture_draw(f) or m.get('gender')!=f.get('gender') or
                exact_title(m.get('tournament'))!=exact_title(f.get('tournament')) or
                instant(m.get('scheduled_time'))!=instant(f.get('start_time'))):continue
        fields=matched_daily_fields(f,m,observed)
        if fields:merge_match_fields(row,fields)
        if not attach_live_score(f,row,m,observed):continue
        count+=1
    return count


def final_fixture_candidates(batch, rows):
    wanted={provider_match_key(r):r for r in rows if r['status']=='completed' and provider_match_key(r)
            and instant(r.get('start')) and instant(r['start'])<=instant(r['checkedAt'])}
    raw,_=unique_rows(batch)
    return {f['match_id']:(f,wanted[f['match_id']]) for f in raw if ident(f.get('match_id')) and
            f['match_id'] in wanted and fixture_draw(f) in ('singles','doubles') and
            f.get('gender') in ('men','women','mixed') and named(f.get('tournament')) and
            ident(f.get('player1_id')) and ident(f.get('player2_id')) and f['player1_id']!=f['player2_id']}


def final_binding(f):
    # Include draw in the identity; the singles hash remains backward-compatible.
    bits=[f[k] for k in ('match_id','player1_id','player2_id','gender')]+[fixture_draw(f)]
    bits.extend([instant(f['start_time']).astimezone(dt.timezone.utc).isoformat(),exact_title(f['tournament'])])
    return hashlib.sha256(json.dumps(bits,separators=(',',':')).encode()).hexdigest()


def final_result(f, m, observed, audit=None):
    def reject(reason):
        if audit is not None:audit['reason']=reason
        return None
    if not ident(m.get('id')) or m['id']!=f['match_id']:return reject('match_id_mismatch')
    if m.get('status')!='completed' or m.get('outcome')!='completed':return reject('settlement_not_completed')
    if fixture_draw(f) is None or m.get('draw')!=fixture_draw(f):return reject('draw_not_confirmed')
    players=obj(m.get('players'))
    ids=[obj(players.get(k)).get('id') for k in ('p1','p2')]
    start=instant(f['start_time'])
    if (not all(ident(x) for x in ids) or ids!=[f['player1_id'],f['player2_id']] or start>observed or
            m.get('gender')!=f['gender'] or
            exact_title(m.get('tournament'))!=exact_title(f['tournament']) or instant(m.get('scheduled_time'))!=start):return reject('fixture_identity_mismatch')
    w,v=m.get('winner'),m.get('result_version')
    score=obj(m.get('score'))
    if type(w) is not int or w not in (1,2) or not ident(v) or not score_fields(score,observed)['usableScoreShape']:return reject('incomplete_final_evidence')
    sets,games=score['sets'],score['games']
    if max(sets) not in (2,3) or sets[w-1]<=sets[2-w] or any(n>99 for side in games for n in side):return reject('winner_score_conflict')
    played=list(zip(*games))
    if any(a==b for a,b in played) or sets!=[sum(a>b for a,b in played),sum(b>a for a,b in played)]:return reject('winner_score_conflict')
    def finished_set(i, pair):
        high,low=max(pair),min(pair)
        if (high==6 and low<=4) or (high==7 and low in (5,6)):return True
        # Some doubles matches play a deciding match tiebreak instead of set 3.
        if fixture_draw(f)=='doubles' and len(played)==3 and i==2 and (played[0][0]>played[0][1])!=(played[1][0]>played[1][1]):
            return (high==10 and low<=8) or (high>10 and high-low==2)
        # An explicitly completed advantage set must end at a two-game margin.
        return high>7 and high-low==2
    if not all(finished_set(i,p) for i,p in enumerate(played)):return reject('unfinished_set_score')
    return {'winnerSide':w,'sets':sets,'games':games,'observedAt':observed.isoformat(),
            'version':v,'binding':final_binding(f)}


def retain_daily_finals(candidates, day):
    try:
        worker=runpy.run_path(str(ROOT/'scripts'/'tennis-workers-sidecar.py'))
        raw=(ROOT/'dist'/'live-tennis-daily'/'tennis'/(day+'.json.gz')).read_bytes()
        old=worker['validate'](raw,day)
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return 0
    count=0
    for p in old['matches']:
        if 'finalResult' not in p:continue
        pair=candidates.get(provider_match_key(p))
        if not pair:continue
        f,row=pair
        if p['finalResult']['binding']==final_binding(f):
            row['finalResult']=p['finalResult']
            count+=1
    return count


def workers_fixture_batch(first, read_second):
    """Prefer first-page evidence; a drifting or missing second page is not an empty day."""
    initial, first_meta = unique_rows(first)
    scope = {'endpoint':'/fixtures','offset':0,'limit':LIMIT,
             'pagesRead':1,'rowsReturned':first_meta['rowsReturned'],
             'providerTotal':first_meta['providerTotal'],'hasMore':first_meta['hasMore'],
             'overlapRowsSkipped':0,'continuation':'unconfirmed'}
    if first_meta['hasMore'] is False:
        scope['continuation']='not_needed'
    offset=next_page(first)
    if offset is None or first_meta['rowsReturned']!=LIMIT or first_meta['pageCount']!=LIMIT:
        return first,scope
    try:
        second=read_second(offset)
        if second is None:
            scope['continuation']='quota_reserved'
            return first,scope
        more, meta = unique_rows(second)
    except (OSError, ValueError):
        scope['continuation']='fetch_failed'
        return first,scope
    if (meta['offset']!=offset or meta['limit']!=LIMIT or
            not 0<meta['rowsReturned']<=LIMIT or meta['pageCount']!=meta['rowsReturned']):
        scope['continuation']='invalid_page'
        return first,scope
    # Keep the first page unchanged. The offset boundary can move between
    # requests. Reject repeated fixture/match IDs instead of double counting.
    ids={r.get('id') for r in first['data'] if isinstance(r,dict) and ident(r.get('id'))}
    match_ids={r.get('match_id') for r in first['data'] if isinstance(r,dict) and ident(r.get('match_id'))}
    added=[]; overlap=0
    for r in more:
        mid=r.get('match_id')
        if r['id'] in ids or (ident(mid) and mid in match_ids):
            overlap+=1
            continue
        ids.add(r['id'])
        if ident(mid):match_ids.add(mid)
        added.append(r)
    scope.update(pagesRead=2,rowsReturned=first_meta['rowsReturned']+meta['rowsReturned'],
                 providerTotal=meta['providerTotal'] if meta['providerTotal']==first_meta['providerTotal'] else None,
                 hasMore=meta['hasMore'], overlapRowsSkipped=overlap,continuation='observed')
    return {'data':initial+added},scope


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
    return re.sub(r'\s+(?:challenger|itf|atp|wta)$','',exact_title(v))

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
            'candidateProviderFieldsPresent':dict(available),'expandedReview':candidate_lanes(doc,rows,day),'verifiedImports':0}

def live_recovery_review(doc,fixture_payload,live_payload,at):
    """Count exact cross-source live candidates, without importing any rows."""
    day=at.astimezone(TZ).date()
    if doc.get('date')!=day.isoformat() or not isinstance(doc.get('matches'),list):
        raise ValueError('canonical date mismatch')
    players=obj(doc.get('players'));events=obj(doc.get('events'))
    left={};right={};counts=Counter()
    canonical_ids=Counter(r[0] for r in doc['matches'] if isinstance(r,list) and r and isinstance(r[0],str))
    for r in doc['matches']:
        if not isinstance(r,list) or len(r)<16 or r[10]!='singles' or r[5] not in ('scheduled','live','unconfirmed'):continue
        counts['pendingCanonicalSingles']+=1
        if not isinstance(r[0],str) or canonical_ids[r[0]]!=1 or obj(r[16] if len(r)>16 else None).get('sourceConflicts'):continue
        a,b=(exact_full_name(obj(players.get(k)).get('name')) for k in r[3:5])
        title=exact_title(obj(events.get(r[2])).get('title'));clock=r[1];gender=r[15]
        if not a or not b or a==b or not title or gender not in ('men','women') or not isinstance(clock,str) or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock):continue
        left.setdefault((gender,title,clock,*sorted((a,b))),[]).append((a,b))
    fixtures_rows,_=unique_rows(fixture_payload)
    live_rows,_=unique_rows(live_payload)
    matches_by_id={r['id']:r for r in live_rows}
    links=Counter(r['match_id'] for r in fixtures_rows if ident(r.get('match_id')))
    for f in fixtures_rows:
        if f.get('draw')!='singles' or f.get('status') not in ('scheduled','live'):continue
        start=instant(f.get('start_time'));ed=date_only(f.get('event_date'))
        if not start or start.astimezone(TZ).date()!=day or ed not in (start.astimezone(dt.timezone.utc).date(),day):continue
        a,b=(exact_full_name(f.get(k)) for k in ('player1_name','player2_name'))
        pa,pb=f.get('player1_id'),f.get('player2_id')
        gender=f.get('gender');title=exact_title(f.get('tournament'));mid=f.get('match_id')
        if not a or not b or a==b or not ident(pa) or not ident(pb) or pa==pb or gender not in ('men','women') or not title:continue
        key=(gender,title,start.astimezone(TZ).strftime('%H:%M'),*sorted((a,b)))
        # Keep every structurally eligible fixture in ambiguity checks,
        # including one without a linked live match.
        right.setdefault(key,[]).append((f,a,b,pa,pb,mid,start))
    for key,rr in left.items():
        if len(rr)!=1:counts['ambiguousCanonicalRows']+=len(rr);continue
        pp=right.get(key,[])
        if len(pp)!=1:
            counts['ambiguousProviderFixtures' if pp else 'noExactFixtureCandidate']+=1;continue
        f,a,b,pa,pb,mid,start=pp[0]
        if not ident(mid) or links[mid]!=1:counts['missingOrAmbiguousProviderLink']+=1;continue
        m=matches_by_id.get(mid)
        if not m or m.get('status')!='live':counts['noLinkedLiveMatch']+=1;continue
        p=obj(m.get('players'));ma,mb=(obj(p.get(k)).get('id') for k in ('p1','p2'))
        if (ma,mb)!=(pa,pb) or m.get('draw')!='singles' or m.get('gender')!=f.get('gender') or exact_title(m.get('tournament'))!=key[1] or instant(m.get('scheduled_time'))!=start:
            counts['providerIdentityConflict']+=1;continue
        counts['exactLinkedLiveCandidates']+=1
        counts['reversedCanonicalSides' if rr[0]!=(a,b) else 'sameCanonicalSides']+=1
        score=obj(m.get('score'))
        if (score_fields(score,at)['sourceAssertedWithinHour'] and score.get('stale') is False
            and integer(score.get('sources_count')) and score['sources_count']>0
            and integer(score.get('observed_age_seconds')) and score['observed_age_seconds']<=120):
            counts['recentScoreReviewCandidates']+=1
        else:counts['scoreNotRecentlyVerified']+=1
    return {'status':'review_only','date':day.isoformat(),'counts':dict(counts),
            'scope':'retrieved_fixture_and_live_pages_only; exact_name_title_minute_and_provider_link',
            'verifiedImports':0,'publicationReady':False,'worldwideCoveragePct':None}

def review_live_canonical(fixtures_payload,live_payload,at):
    day=at.astimezone(TZ).date()
    path=ROOT/'dist/daily/dates'/(day.isoformat()+'.json.gz')
    try:
        import gzip
        with gzip.open(path,'rt',encoding='utf-8') as f:doc=json.load(f)
        return live_recovery_review(doc,fixtures_payload,live_payload,at)
    except FileNotFoundError:return {'status':'canonical_day_missing','verifiedImports':0}
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):return {'status':'canonical_day_invalid','verifiedImports':0}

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
    # Two existing fourth-call slots per day cover four smaller windows
    # across two UTC days. Smaller windows reduce the risk of a 200-row cap.
    windows=((1,7),(8,14),(15,21),(22,31))
    slot=0 if at.astimezone(dt.timezone.utc).hour<22 else 1
    lo,hi=windows[(day.toordinal()%2)*2+slot]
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
    complete=(report['hasMore'] is False and report['offset']==params.get('offset',0)==0
        and report['limit']==params.get('limit',LIMIT) and report['pageCount']==report['rowsReturned']
        and report['providerTotal']==len(valid)==report['rowsReturned'])
    return {**matches({'data':valid},at),**report,'requestedUtcDates':[params['from'],params['to']],
            'eligibleUpcomingRows':len(valid),'outsideRequestedScope':outside,'unknownStart':unknown,
            'allReportedFutureRowsObserved':complete,
            'scope':'one future listing page; no annual completeness claim'}

def next_pending(pending, at, interval_hours=1):
    # Advance one slot per detail turn even when the queue length is even.
    return pending[int(at.timestamp() // (3600*interval_hours)) % len(pending)]


def collect(key,manual=False,history=False,usage_only=False,sweep=False,at=None,daily_only=False,live_extra=False):
    at=at or dt.datetime.now(dt.timezone.utc)
    hour=at.astimezone(dt.timezone.utc).hour
    report={'status':'started','requests':0,'usageChecks':0,'endpoints':[],'publicationReady':False}
    report['startedAt']=at.isoformat()
    report['mode']='manual' if manual else 'hourly'
    # Usage calls are quota-exempt per provider. Recheck actual daily balance
    # before every data call, including when other clients use this key.
    minimum_served=0
    day_proof=None
    def call(path,params,kind,reserve=0):
        nonlocal minimum_served,day_proof
        if report['requests']>=4:raise RuntimeError('per-run data budget exhausted')
        report['usageChecks']+=1
        receipt=get('/usage',{},key)
        balance=usage(receipt)
        report['balance']=balance
        used=balance['servedToday']
        if daily_only and live_extra:
            protected=fixture_reserve(receipt,at)
            if protected<FIXTURE_RESERVE and day_proof is None:
                # Keep the FIRST confirmed balance. Two consecutive /usage
                # reads may still show 22 before 24 appears after two calls.
                day_proof=(used,report['requests'])
            elif protected==FIXTURE_RESERVE and day_proof:
                # Allow lag only after a fully corroborated bucket this run,
                # and only within the number of successful data requests.
                start_used,start_count=day_proof
                reads=report['requests']-start_count
                if 0<=used-start_used<=reads:
                    protected=fixture_reserve(receipt,at,run_calls=reads)
            if reserve:
                reserve=protected
                report['fixtureReserve']=reserve
                report.setdefault('reserveChecks',[]).append(dict(kind=kind,reserve=reserve,served=used))
        # Never spend the same unit twice if /usage itself is cached.
        if max(minimum_served,used)>=CAP or balance['safeRemaining']<=reserve:return None
        if day_proof and CAP-minimum_served<=reserve:return None
        minimum_served=max(minimum_served,used)+1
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
        report['dailyDate']=at.astimezone(TZ).date().isoformat()
        report['dailyCheckedAt']=at.astimezone(dt.timezone.utc).isoformat()
        report['dailyMatches']=daily_projection(f,at)
        if daily_only:
            batch, scope=workers_fixture_batch(f,lambda offset:call('/fixtures',{'limit':LIMIT,'offset':offset},'fixtures'))
            report['dailyScope']=scope
            report['dailyMatches']=daily_projection(batch,at)
            report['dailyNextDate']=(at.astimezone(TZ).date()+dt.timedelta(days=1)).isoformat()
            report['dailyNextMatches']=daily_projection(batch,at,day_offset=1)
            report['futureBoards']=future_schedule(batch,at,MAX_OUTLOOK_DAYS)
            retain_daily_fields(batch,report['dailyMatches'],report['dailyDate'])
            retain_daily_fields(batch,report['dailyNextMatches'],report['dailyNextDate'])
            forward=forward_field_queue(batch,report['futureBoards'],at)
            # Optional FREE live slate: same quota window as fixtures. No
            # per-match bursts, retries, or borrowing from the fixture reserve.
            candidates=live_fixture_candidates(batch,report['dailyMatches'])
            report['liveScoreSupplement']={'candidates':len(candidates),'published':0,'state':'not_needed' if live_extra else 'disabled_for_trigger'}
            extras = live_extra and scope['continuation'] not in ('fetch_failed','quota_reserved')
            queue=[r for r in report['dailyMatches']+report['dailyNextMatches']
                   if r['status']=='scheduled' and provider_match_key(r) and missing_singles_rank(r)]
            retained={r['id']:r for d in (report['dailyDate'],report['dailyNextDate']) for r in retained_board(d)}
            # Preserve a slot for checking a missing native qualifying draw
            # even during a live or settlement turn. Never read it twice.
            fixture_ids={obj(r).get('match_id') for r in batch['data'] if ident(obj(r).get('match_id'))}
            absent=[r for r in retained.values() if r.get('matchEndpoint')=='upcoming'
                    and r['status'] in ('scheduled','unconfirmed') and instant(r.get('start'))
                    and provider_match_key(r) and provider_match_key(r) not in fixture_ids]
            draw_gap=sum(instant(r['start'])>at for r in absent)>1
            check_first=draw_gap and bool(candidates)
            def read_upcoming():
                check={'candidates':len(queue),'priorityDrawGap':draw_gap,'published':0,'state':'fixture_quota_reserved'}
                report['upcomingFields']=check
                try:
                    params=priority_slate('upcoming',at)
                    if forward and not draw_gap and report['dailyMatches'] and report['dailyNextMatches']:
                        # Continue reusing one unbounded slate for days 2–7
                        # when both priority dates already have fixtures.
                        params={'status':'upcoming','limit':LIMIT,'offset':0}
                    slate=call('/matches',params,'upcoming',reserve=FIXTURE_RESERVE)
                    if slate is not None:
                        seen=dt.datetime.now(dt.timezone.utc)
                        check.update(state='first_page',published=upcoming_fields(batch,queue,slate,seen))
                        if forward:
                            check.update(forwardCandidates=len(forward),forwardPublished=upcoming_fields(batch,forward,slate,seen))
                except (OSError,ValueError,TypeError,KeyError):
                    check['state']='unavailable'
                return slate if check['state']=='first_page' else None
            # The fixture list may carry just two live matches while omitting
            # dozens of qualifying matches. Read the two-day draw first.
            slate=None
            if check_first and extras:
                slate=read_upcoming()
                extras=slate is not None
            live_page=None
            if candidates and extras and report['requests'] < 4:
                info=report['liveScoreSupplement']
                try:
                    live=call('/matches',{'status':'live','limit':LIMIT,'offset':0},'live',reserve=FIXTURE_RESERVE)
                    if live is None:info['state']='fixture_quota_reserved'
                    else:
                        info['state']='first_page'
                        live_page=live,dt.datetime.now(dt.timezone.utc)
                        info['published']=add_live_snapshots(candidates,*live_page)
                except (OSError,ValueError,TypeError,KeyError):
                    info['state']='unavailable'
            finals=final_fixture_candidates(batch,report['dailyMatches'])
            kept=retain_daily_finals(finals,report['dailyDate']) if finals else 0
            pending=sorted(mid for mid,(_,row) in finals.items() if 'finalResult' not in row)
            audit={'candidates':len(finals),'retained':kept,'published':0,'state':'not_needed' if live_extra else 'disabled_for_trigger'}
            report['finalResultSupplement']=audit
            extras = extras and report['liveScoreSupplement']['state'] not in ('unavailable','fixture_quota_reserved')
            if pending and extras and report['requests'] < 4:
                # Rotate among unfinished confirmations so one unavailable detail cannot block the queue.
                mid=next_pending(pending, at)
                try:
                    match=call('/matches/'+str(mid),{},'detail',reserve=FIXTURE_RESERVE)
                    if match is None:audit['state']='fixture_quota_reserved'
                    else:
                        f,row=finals[mid]
                        observed=dt.datetime.now(dt.timezone.utc)
                        fields=matched_daily_fields(f,match,observed)
                        if fields:merge_match_fields(row,fields)
                        result=final_result(f,match,observed,audit)
                        audit['state']='confirmed' if result else 'not_confirmed'
                        if result:
                            row['finalResult']=result
                            audit['published']=1
                except (OSError,ValueError,TypeError,KeyError):
                    audit['state']='unavailable'
            # A still-unconfirmed final must not starve the entire scheduled slate.
            # Use at most one remaining free slot, never after a refusal or failed read.
            share=draw_gap and any(instant(r['start'])<=at for r in absent)
            if (not check_first and (queue or share) and extras and report['requests']<4
                    and audit['state'] not in ('unavailable','fixture_quota_reserved')):
                slate=read_upcoming()
            blocked=next((s for s in (report['liveScoreSupplement']['state'],audit['state'],
                                     report.get('upcomingFields',{}).get('state'))
                          if s in ('unavailable','fixture_quota_reserved')),None)
            # A refused read cannot invalidate a page already fetched.
            if (extras and not blocked) or live_page is not None or slate is not None:
                recover_match_rows(report,batch,at,call,retained,slate,live_page,read_blocked=blocked)
            reconcile_daily_rows(report,retained)
            report['mode']='hourly_daily_projection'
            report['status']='observed'
            return report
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
        report['liveCanonicalRecoveryReview']=review_live_canonical(f,live,at)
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
            if hour in (16,22):extra=call('/matches',future_window(at),'future_window')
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
                        os.environ.get('LIVE_TENNIS_USAGE_ONLY')=='true',os.environ.get('LIVE_TENNIS_FIXTURE_SWEEP')=='true',daily_only=os.environ.get('LIVE_TENNIS_WORKERS_DAILY')=='true',
                        live_extra=os.environ.get('GITHUB_EVENT_NAME') in ('schedule','workflow_run','push'))
    OUT.mkdir(parents=True,exist_ok=True)
    future=report.pop('futureBoards',{})
    if future:report['upcomingCounts']={day:len(rows) for day,rows in future.items()}
    (OUT/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    if report.get('mode')=='hourly_daily_projection' and (report.get('dailyMatches') or report.get('dailyNextMatches')):
        scope=report['dailyScope']
        report['publishedProjections']={}
        for day, rows in [(report['dailyDate'],report['dailyMatches']), (report['dailyNextDate'],report['dailyNextMatches']), *future.items()]:
            if not rows:continue # An incomplete first page is not evidence of an empty day.
            target=ROOT/'dist'/'live-tennis-daily'/'tennis'/(day+'.json.gz')
            target.parent.mkdir(parents=True,exist_ok=True)
            body={'schema':1,'sport':'tennis','provider':'LiveTennisAPI','date':day,
                  'checkedAt':report['dailyCheckedAt'],'scope':scope,'matches':rows}
            target.write_bytes(gzip.compress(json.dumps(body,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=9,mtime=0))
            report['publishedProjections'][day]={'path':str(target.relative_to(ROOT)),'matches':len(rows)}
    print(json.dumps({k:v for k,v in report.items() if k not in ('dailyMatches','dailyNextMatches')}))
    if report['status']=='failed':raise SystemExit(1)

def self_test():
    u={'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':10,'errors':2,'remaining_day':92}}
    assert usage(u)['safeRemaining']==88
    noon=dt.datetime(2026,12,1,12,tzinfo=dt.timezone.utc)
    proof=dict(u,as_of=noon.isoformat(),history=[dict(day='2026-12-01',calls=10,errors=2)])
    assert fixture_reserve(proof,noon)==42
    lagged=dict(proof,history=[dict(day='2026-12-01',calls=9,errors=2)])
    assert fixture_reserve(lagged,noon)==78 and fixture_reserve(lagged,noon,run_calls=1)==42
    for used,errors in [(8,2),(11,2),(9,1),(9,3)]:
        bucket=dict(day='2026-12-01',calls=used,errors=errors)
        assert fixture_reserve(dict(proof,history=[bucket]),noon,run_calls=1)==78
    for bad_clock in (u,dict(proof,as_of='bad'),dict(proof,history=[]),
                      dict(proof,history=[dict(day='2026-12-01',calls=10,errors=1)]),
                      dict(proof,history=[dict(day='2026-11-30',calls=10,errors=2)])):
        assert fixture_reserve(bad_clock,noon)==78
    assert fixture_reserve(proof,noon+dt.timedelta(minutes=6))==78
    assert fixture_reserve(dict(proof,as_of='2026-12-01T00:00:00Z'),noon.replace(hour=0))==78
    assert fixture_reserve(dict(proof,as_of='2026-12-01T23:59:00Z'),noon.replace(hour=23,minute=59))==6
    print('PASS guarded fixture reserve, clock boundaries and stale usage fallback')
    for bad in ({**u,'tier':'pro'},{**u,'today':{'calls':10,'errors':2,'remaining_day':99}}):
        try:usage(bad)
        except ValueError:pass
        else:raise AssertionError('unsafe quota accepted')
    row={'id':1,'start_time':'2026-12-01T18:00:00Z','is_qualifying':False,'player1_id':12,'player2_id':13,'surface':'hard'}
    f=fixtures({'data':[row,{'id':2,'start_time':None}]})
    assert f['byBangkokDate']=={'2026-12-02':1,'unknown_local_date':1}
    assert f['fieldsPresent']['is_qualifying']==1
    assert fixtures({'data':[row,row]})['validRows']==0
    now=dt.datetime.fromisoformat('2026-12-01T10:00:00+00:00')
    fwd=dict(id=13,match_id=77,tournament='Open',player1_name='One',player2_name='Two',status='scheduled')
    horizon=future_schedule({'data':[dict(fwd,start_time='2026-12-02T17:00:00Z'),
        dict(fwd,id=14,match_id=78,start_time='2026-12-31T17:00:00Z'),
        dict(fwd,id=15,match_id=79,start_time=None,event_date='2026-12-05'),
        dict(fwd,id=16,match_id=80,start_time='2026-12-30T17:00:00Z',status='live')]},now)
    assert list(horizon)==['2026-12-03'] and horizon['2026-12-03'][0]['time']=='00:00'
    team=dict(fwd,tour='teams_men',match_id=None)
    extended=future_schedule({'data':[
        dict(team,start_time='2026-12-31T17:00:00Z'),
        dict(team,id=20,start_time='2027-03-01T16:59:00Z'),
        dict(team,id=21,start_time='2027-03-01T17:00:00Z'),
        dict(team,id=22,start_time=None,event_date='2027-01-03'),
        dict(team,id=23,start_time='2027-02-01T12:30:00Z',status='cancelled')
    ]},now,MAX_OUTLOOK_DAYS)
    assert fixture_draw(team) is None
    assert list(extended)==['2027-01-01','2027-03-01']
    assert extended['2027-01-01'][0]['contestKind']=='team'
    assert extended['2027-03-01'][0]['id']=='lta-tennis-fixture-20'
    projection=daily_projection({'data':[{'id':1,'match_id':901,'start_time':'2026-12-01T18:00:00Z','tournament':'Example Open','player1_name':'A One','player2_name':'B Two','gender':'women','surface':'hard'},{'id':2,'match_id':902,'start_time':'2026-12-01T16:59:00Z','tournament':'Previous day','player1_name':'C','player2_name':'D'}]},dt.datetime(2026,12,1,18,tzinfo=dt.timezone.utc))
    assert len(projection)==1 and projection[0]['id']=='lta-tennis-901' and projection[0]['date']=='2026-12-02' and projection[0]['gender']=='women'
    ts=dt.datetime(2026,12,1,18,tzinfo=dt.timezone.utc)
    base={'id':1,'match_id':901,'start_time':'2026-12-01T19:00:00Z','tournament':'Example Open','player1_name':'A','player2_name':'B'}
    for raw,expected in [('finished','completed'),('cancelled','cancelled'),('live','live'),('scheduled','scheduled'),(None,'unconfirmed')]:
        row=daily_projection({'data':[{**base,'status':raw}]},ts)[0]
        assert row['status']==expected and 'score' not in row and 'prices' not in row
    assert daily_projection({'data':[base,{**base,'id':2}]},ts)==[]
    tomorrow_row={**base,'start_time':'2026-12-02T17:01:00Z','status':'scheduled'}
    assert daily_projection({'data':[tomorrow_row]},ts)==[]
    assert daily_projection({'data':[tomorrow_row]},ts,1)[0]['date']=='2026-12-03'
    pending=daily_projection({'data':[{**tomorrow_row,'match_id':None}]},ts,1)[0]
    assert pending['id']=='lta-tennis-fixture-1' and pending['status']=='scheduled'
    untimed={**base,'match_id':None,'start_time':None,'event_date':'2026-12-02','status':'scheduled'}
    pending=daily_projection({'data':[untimed]},ts)[0]
    assert pending['start'] is None and pending['time'] is None and pending['dateBasis']=='provider_event_date'
    assert pending['status']=='unconfirmed'
    assert not live_fixture_candidates({'data':[untimed]},[pending])
    assert not daily_projection({'data':[{**untimed,'start_time':'broken'}]},ts)
    assert not daily_projection({'data':[{**untimed,'event_date':'2026-12-01'}]},ts)
    assert daily_projection({'data':[{**untimed,'status':'finished'}]},ts)[0]['status']=='unconfirmed'
    assert daily_projection({'data':[{**base,'status':'scheduled','start_time':ts.isoformat()}]},ts)[0]['status']=='unconfirmed'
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
    f={'data':[{**base,'start_time':(t-dt.timedelta(minutes=20)).isoformat(),'status':'live',
                'gender':'women','draw':'singles','player1_id':31,'player2_id':32}]}
    live={'id':901,'status':'live','outcome':None,'draw':'singles','gender':'women','tournament':'Example Open',
          'scheduled_time':f['data'][0]['start_time'],'players':{'p1':{'id':31},'p2':{'id':32}},
          'score':{**sc,'stale':False,'observed_age_seconds':20,'sources_count':1}}
    ranked={**live,'tier':'wta_125','surface':'hard','indoor':False,'players':{'p1':{'id':31,'ranking':17,'ranking_status':'ranked','ranking_checked_at':t.isoformat()},'p2':{'id':32,'ranking':234,'ranking_status':'unverified','ranking_checked_at':t.isoformat()}}}
    future={**f['data'][0],'status':'scheduled','start_time':'2026-12-01T18:00:00Z'}
    pre={**ranked,'status':'upcoming','scheduled_time':future['start_time']}
    batch={'data':[future]}
    scheduled=daily_projection(batch,t,1)
    assert upcoming_fields(batch,scheduled,{'data':[pre,pre]},t)==0
    assert upcoming_fields(batch,scheduled,{'data':[dict(pre,outcome='cancelled')]},t)==0
    assert upcoming_fields(batch,scheduled,{'data':[{**pre,'gender':'men'}]},t)==0
    assert upcoming_fields(batch,scheduled,{'data':[pre]},t)==1 and scheduled[0]['matchFields']['ranks'][0]['rank']==17
    proof=matched_daily_fields(f['data'][0],ranked,t)
    assert proof['tier']=='wta_125' and proof['indoor'] is False and proof['ranks'][0]['rank']==17 and proof['ranks'][1] is None
    assert matched_daily_fields(f['data'][0],{**ranked,'id':902},t) is None
    assert matched_daily_fields(f['data'][0],{**ranked,'scheduled_time':'2026-12-01T09:30:00Z'},t) is None
    for patch,expected in [({},1),({'outcome':'completed'},0),({'players':{'p1':{'id':32},'p2':{'id':31}}},0),
            ({'score':{**live['score'],'verdict':{'kind':'withdrawn'}}},0),({'score':{**live['score'],'observed_age_seconds':121}},0)]:
        rows=daily_projection(f,t)
        assert add_live_snapshots(live_fixture_candidates(f,rows),{'data':[{**live,**patch}]},t)==expected
        assert ('liveSnapshot' in rows[0])==bool(expected) and not {'score','winner','prices'} & rows[0].keys()
    terminal={**f['data'][0],'status':'finished'}
    results={**live,'status':'completed','outcome':'completed','winner':1,'result_version':1,
             'score':{'sets':[2,0],'games':[[6,7],[4,5]],'verdict':None}}
    assert final_result(terminal,results,t)['winnerSide']==1
    # A disappearing /fixtures row still has a stable, free match-detail ID.
    players={'p1':dict(ranked['players']['p1'],name='Anna One'),
             'p2':dict(ranked['players']['p2'],name='Beth Two',ranking_status='ranked')}
    nxt=dict(pre,players=players)
    rev=dict(nxt,players={'p1':players['p2'],'p2':players['p1']})
    day_batch={'data':[dict(future,player1_name='A. One',player2_name='B. Two')]}
    ordered=daily_projection(day_batch,t,1)
    assert upcoming_fields(day_batch,ordered,{'data':[rev]},t)==1
    assert [v['rank'] for v in ordered[0]['matchFields']['ranks']]==[17,234]
    assert ordered[0]['a']=='A. One' and rev['players']['p1']['id']==32
    again=match_projection(rev,t,t,match_projection(nxt,t,t))
    assert again['a']=='Anna One' and [v['rank'] for v in again['matchFields']['ranks']]==[17,234]
    for bad in ({'id':33},{'name':'Alex Two'},{'name':'Beth One'},{'name':None},{'is_doubles_team':True}):
        changed=dict(rev,players={**rev['players'],'p1':dict(rev['players']['p1'],**bad)})
        assert not upcoming_fields(day_batch,daily_projection(day_batch,t,1),{'data':[changed]},t)
    wrong=dict(nxt,players={'p1':dict(players['p1'],name='Alex Wrong'),'p2':players['p2']})
    assert not upcoming_fields(day_batch,daily_projection(day_batch,t,1),{'data':[wrong]},t)
    assert not match_projection(wrong,t,t,again)
    assert not match_projection(dict(nxt,outcome='cancelled'),t,t)
    assert not match_projection(dict(rev,players={'p1':dict(players['p2'],id=33),'p2':players['p1']}),t,t,again)
    print('PASS reversed upcoming ranks, retained A/B, mismatched identities and side-specific metadata')
    direct={**results,'players':players,'tier':'wta_125'}
    prior=dict(daily_projection(f,t)[0],a='A. One',b='B. Two')
    native=match_projection(direct,t,t,prior)
    assert native['finalResult']['winnerSide']==1 and native['matchEndpoint']=='detail'
    assert [p['rank'] for p in native['matchFields']['ranks']]==[17,234]
    for patch in [dict(id=902),dict(tournament='Other Open'),dict(gender='men'),dict(draw='doubles'),
                  dict(players={'p2':players['p1'],'p1':players['p2']}),dict(scheduled_time=t.isoformat())]:
        assert match_projection(dict(direct,**patch),t,t,prior) is None
    assert match_projection(direct,t,t) is None
    assert match_projection(dict(pre,players=players),t,t)['date']=='2026-12-02'
    assert match_projection(dict(pre,players=players,scheduled_time='2026-12-02T17:00:00Z'),t,t) is None
    fields=native['matchFields']
    assert merge_match_fields(native,dict(fields,ranks=[None,fields['ranks'][1]]))
    assert native['matchFields']['ranks'][0]['rank']==17
    assert not merge_match_fields(native,dict(fields,binding='c'*64))
    assert native['matchFields']['binding']==native['finalResult']['binding']
    utr=dict(live,players=players,gender=None,draw=None,tier='utr')
    unknown=match_projection(utr,t,t)
    assert unknown['gender']=='' and 'matchFields' not in unknown and unknown['liveSnapshot'] and unknown['unclassifiedBinding']
    end=match_projection(dict(utr,status='completed',outcome='completed'),t,t,unknown)
    assert end['status']=='completed' and end['settlementPending'] and 'finalResult' not in end
    assert not match_projection(dict(utr,score=dict(utr['score'],stale=True)),t,t)
    assert not match_projection(dict(utr,players={'p2':players['p1'],'p1':players['p2']}),t,t,unknown)
    pending=match_projection(dict(direct,outcome=None,score=None),t,t,prior)
    assert pending['settlementPending'] and 'finalResult' not in pending
    assert not match_projection(dict(direct,winner=2),t,t,prior)
    assert match_projection(direct,t,t,dict(prior,a='One A.',b='Two B.'))
    print('PASS native matches, both ranks, retained sides, title/clock/orientation conflicts and Bangkok boundaries')

    no_draw={k:v for k,v in terminal.items() if k!='draw'}
    candidate_rows=daily_projection({'data':[no_draw]},t)
    assert set(final_fixture_candidates({'data':[no_draw]},candidate_rows))=={901}
    assert final_result(no_draw,results,t)['binding']==final_result(terminal,results,t)['binding']
    for unknown in (None,'doubles'):
        why={}
        assert final_result(no_draw,{**results,'draw':unknown},t,why) is None and why['reason']=='draw_not_confirmed'
    assert not final_fixture_candidates({'data':[{**no_draw,'draw':'doubles'}]},candidate_rows)
    double_fixture={**no_draw,'player1_name':'A One/B Two','player2_name':'C Three/D Four'}
    double_result={**results,'draw':'doubles','score':{'sets':[2,1],'games':[[6,3,10],[4,6,7]]}}
    double_rows=daily_projection({'data':[double_fixture]},t)
    assert set(final_fixture_candidates({'data':[double_fixture]},double_rows))=={901}
    assert final_result(double_fixture,double_result,t)['winnerSide']==1
    assert final_binding(double_fixture)!=final_binding(no_draw)
    assert final_result(double_fixture,results,t) is None
    assert final_result(double_fixture,{**double_result,'score':{'sets':[2,1],'games':[[6,3,10],[4,6,9]]}},t) is None
    assert final_result(no_draw,{**results,'score':{'sets':[2,0],'games':[[1,2],[0,0]]}},t) is None
    assert final_result(double_fixture,{**double_result,'players':{'p1':{'id':32},'p2':{'id':31}}},t) is None
    slate_no_draw={**f,'data':[{k:v for k,v in f['data'][0].items() if k!='draw'}]}
    slate_rows=daily_projection(slate_no_draw,t)
    assert add_live_snapshots(live_fixture_candidates(slate_no_draw,slate_rows),{'data':[live]},t)==1
    slate_rows=daily_projection(slate_no_draw,t)
    assert add_live_snapshots(live_fixture_candidates(slate_no_draw,slate_rows),{'data':[{**live,'draw':None}]},t)==0
    for patch in ({'winner':2},{'status':'live'},{'outcome':'retired'},{'result_version':None},
                  {'players':{'p1':{'id':32},'p2':{'id':31}}},{'score':{'sets':[2,0],'games':[[6,4],[4,6]]}}):
        assert final_result(terminal,{**results,**patch},t) is None
    for n in (2,4,5):
        assert len({next_pending(list(range(n)),t+dt.timedelta(hours=h)) for h in range(n)}) == n
    saved_get=globals()['get']
    try:
        for allow,remaining,wants_result in ((True,83,True),(True,82,False),(False,100,False)):
            calls=[]
            def fake_end(path,params,key,**kwargs):
                calls.append(path)
                if path=='/usage':return {**u,'today':{'calls':100-remaining,'errors':0,'remaining_day':remaining}}
                if path=='/fixtures':return {'data':[no_draw],'meta':{'total':1,'has_more':False}}
                assert path=='/matches/901'
                return results
            globals()['get']=fake_end
            logged=collect('mock',at=t,daily_only=True,live_extra=allow)
            assert ('/matches/901' in calls)==wants_result
            assert ('finalResult' in logged['dailyMatches'][0])==wants_result
        for refused in (False,True):
            calls=[]
            def mixed_slate(path,params,key,**kwargs):
                if path=='/usage':return {**u,'today':{'calls':5,'errors':0,'remaining_day':95}}
                calls.append(path)
                if path=='/fixtures':
                    return {'data':[no_draw,{**future,'id':998,'match_id':902}],'meta':{'total':2,'has_more':False}}
                if path=='/matches/901':
                    if refused:raise OSError('provider refused')
                    return results
                assert path=='/matches' and params['status']=='upcoming'
                return {'data':[]}
            globals()['get']=mixed_slate
            trial=collect('mock',at=t,daily_only=True,live_extra=True)
            assert calls==['/fixtures','/matches/901']+([] if refused else ['/matches']),calls
            assert trial['requests']==len(calls)
    finally:globals()['get']=saved_get
    assert not live_fixture_candidates(f,[{**rows[0],'status':'cancelled'}])
    fetch_saved=globals()['get']
    try:
        for remaining,expected in [(83,['/usage','/fixtures','/usage','/matches']),(82,['/usage','/fixtures','/usage'])]:
            trace=[]
            def fake(path,params,key,**kwargs):
                trace.append(path)
                if path=='/usage':return {**u,'today':{'calls':100-remaining,'errors':0,'remaining_day':remaining}}
                return {**f,'meta':{'total':1,'has_more':False}} if path=='/fixtures' else {'data':[]}
            globals()['get']=fake
            trial=collect('mock',at=t,daily_only=True,live_extra=True)
            # Local cap holds a four-call cushion on top of the reserve.
            assert trace==expected and trial['dailyMatches']
    finally:globals()['get']=fetch_saved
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
    class FixedTime(dt.datetime):
        @classmethod
        def now(cls,tz=None):return t.astimezone(tz)
    bounds=priority_slate('upcoming',t)
    assert bounds['from']=='2026-11-30T17:00:00+00:00' and bounds['to']=='2026-12-02T16:59:59+00:00'
    assert len({next_pending([1,2,3,4],t+dt.timedelta(hours=h),2) for h in (0,2,4,6)})==4
    # A partial /fixtures response containing only today can otherwise
    # consume every discretionary slot on old detail checks.
    def priority_replay(remaining, *, backlog=True):
        at=t+dt.timedelta(hours=1)
        class ReplayTime(dt.datetime):
            @classmethod
            def now(cls,tz=None):return at.astimezone(tz)
        existing=dict(prior,id='lta-tennis-900')
        attempts=[]
        def limited(path,params,key,**kwargs):
            if path=='/usage':return dict(u,today=dict(calls=100-remaining,errors=0,remaining_day=remaining))
            attempts.append(path)
            if path=='/fixtures':
                return {'data':[dict(future,id=505,match_id=505,status='cancelled',start_time=t.isoformat())]}
            assert path=='/matches' and params==bounds
            return {'data':[nxt,dict(nxt,id=902,scheduled_time='2026-12-02T17:00:00Z')]}
        with patch.object(dt,'datetime',ReplayTime),patch(__name__+'.get',side_effect=limited),patch(__name__+'.retained_board',return_value=[existing] if backlog else []):
            res=collect('mock',at=at,daily_only=True,live_extra=True)
        assert res['requests']==len(attempts)<=2
        validator=runpy.run_path(str(ROOT/'scripts'/'tennis-workers-sidecar.py'))['validate_document']
        for day,entries in ((res['dailyDate'],res['dailyMatches']),(res['dailyNextDate'],res['dailyNextMatches'])):
            if entries:
                validator(dict(schema=1,sport='tennis',provider='LiveTennisAPI',date=day,matches=entries,
                               scope=res['dailyScope'],checkedAt=res['dailyCheckedAt']),day)
        return res
    picked=priority_replay(100)
    assert picked['matchRecovery']['detailSlot']=='priority_slate'
    assert len(picked['dailyNextMatches'])==1 and picked['dailyNextMatches'][0]['date']=='2026-12-02'
    assert [v['rank'] for v in picked['dailyNextMatches'][0]['matchFields']['ranks']]==[17,234]
    idle=priority_replay(100,backlog=False)
    assert idle['requests']==2 and idle['dailyNextMatches']==picked['dailyNextMatches']
    reserved=priority_replay(82)
    assert reserved['requests']==1 and reserved['matchRecovery']['state']=='quota_reserved'
    print('PASS partial priority day, bounded Bangkok window, shared detail slot and quota reserve')
    # A complete fixture response can omit a whole native draw. Recheck
    # upcoming matches even on an odd hour, then test the live turn.
    def missing_draw(in_play=False, *, refuse=False, offline=False, automatic=True,settle=False,lag=False):
        now=t+dt.timedelta(hours=int(in_play))
        previous=now-dt.timedelta(hours=1)
        class ReplayClock(dt.datetime):
            @classmethod
            def now(cls,tz=None):return now.astimezone(tz)
        checked=now.isoformat()
        rows,archive,attempts=[],[],[]
        for i in range(3):
            competitors={k:dict(p,id=p['id']+i*2,name=p['name']+chr(65+i),
                                ranking_checked_at=previous.isoformat()) for k,p in players.items()}
            start=now+dt.timedelta(minutes=-20 if in_play else 10+i)
            before=dict(nxt,id=990+i,players=competitors,scheduled_time=start.isoformat())
            archive.append(match_projection(before,previous,previous))
            rows.append(dict(before,status='live',score=dict(live['score'],timestamp=checked)) if in_play else before)
        rows[-1]=dict(rows[-1],gender='men')  # conflicting evidence
        if settle:
            archive.append(match_projection(dict(nxt,id=997,
                scheduled_time=(now-dt.timedelta(minutes=25)).isoformat()),previous,previous))
        def read(path,params,key,**kwargs):
            if path=='/usage':
                n=18 if refuse and attempts else len(attempts)
                if settle:
                    n+=21  # Static reserve would suppress both native reads.
                    return dict(u,today=dict(calls=n,errors=0,remaining_day=100-n),as_of=checked,
                                history=[dict(day=now.date().isoformat(),calls=21 if lag else n,errors=0)])
                return dict(u,today=dict(calls=n,errors=0,remaining_day=100-n))
            attempts.append(path)
            if settle and path=='/matches/997':
                raise OSError('optional detail unavailable')
            if path=='/fixtures':
                return {'data':[dict(future,id=500,match_id=500,player1_id=1,player2_id=2,
                                     player1_name='Other One',player2_name='Other Two',
                                     status='cancelled',start_time=checked)]}
            assert path=='/matches' and params==priority_slate('live' if in_play else 'upcoming',now)
            if offline:raise OSError('offline')
            return {'data':rows}
        def prior_rows(day):
            return archive if day==archive[0]['date'] else []
        with patch.object(dt,'datetime',ReplayClock),patch(__name__+'.get',side_effect=read),patch(__name__+'.retained_board',side_effect=prior_rows):
            replay=collect('mock',at=now,daily_only=True,live_extra=automatic)
        assert replay['requests']==len(attempts)==(1 if refuse or not automatic else 2+int(settle))
        if settle:
            assert attempts==['/fixtures','/matches','/matches/997']
            assert replay['upcomingFields']['priorityDrawGap'] and replay['fixtureReserve']<78
        assert replay['status']=='observed' and len(replay['dailyMatches'])==4+int(settle)
        doc=dict(schema=1,sport='tennis',provider='LiveTennisAPI',date=replay['dailyDate'],
                 matches=replay['dailyMatches'],scope=replay['dailyScope'],checkedAt=replay['dailyCheckedAt'])
        runpy.run_path(str(ROOT/'scripts'/'tennis-workers-sidecar.py'))['validate_document'](doc,doc['date'])
        matched={row['id']:row for row in replay['dailyMatches']}
        for i,old in enumerate(archive):
            row=matched[old['id']]
            if refuse or offline or not automatic or i>=2:
                assert row['retained'] and row['status']=='unconfirmed' and row['checkedAt']==previous.isoformat()
            else:
                assert row['status']==('live' if in_play else 'scheduled')
                assert row['checkedAt']==checked and row['matchFields']['binding']==old['matchFields']['binding']
                assert ('liveSnapshot' in row)==in_play
        return replay.get('matchRecovery')
    shared=missing_draw(settle=True)
    assert shared['accepted']==2 and shared['state']=='unavailable'
    assert missing_draw(settle=True,lag=True)==shared
    print('PASS verified provider day survives in-run history lag within measured usage')
    assert missing_draw()['missingUpcoming']==3
    assert missing_draw(True)['recentStarts']==3
    assert missing_draw(refuse=True)['state']=='quota_reserved'
    assert missing_draw(offline=True)['state']=='unavailable'
    assert missing_draw(automatic=False) is None
    # A busy day must still leave a turn for final settlement, even if
    # both native pages keep reporting gaps. No requests at the run cap.
    missing={}
    for i in range(6):
        when=t+dt.timedelta(hours=5 if i<3 else -1)
        row=dict(prior,id='lta-tennis-'+str(800+i),start=when.isoformat(),
                 status='unconfirmed',matchEndpoint='upcoming',date='2026-12-01')
        missing[row['id']]=row
    plan=[]
    for hour in (0,1,2):
        report=dict(dailyDate='2026-12-01',dailyNextDate='2026-12-02',dailyMatches=[prior],
                    dailyNextMatches=[],requests=4)
        def blocked(*a,**kwargs):
            raise AssertionError('Excess request')
        recover_match_rows(report,{'data':[]},t+dt.timedelta(hours=hour),blocked,missing)
        plan.append(report['matchRecovery']['plannedTurn'])
    assert sorted(plan)==['detail','live','upcoming']
    print('PASS missing upcoming and live draws, conflicts, manual dispatch, failure and quota retention')

    challenger=dict(live,id=920,gender='men',tournament='Example Challenger',tier='challenger_75',
                    players={side:dict(value,id=value['id']+10) for side,value in players.items()})
    # Replay a delayed balance update seen during an omitted draw. Only
    # two successful reads separate 22 from 24. Deny 25 on the same trace.
    def busy_day(current):
        attempts=[]
        slate=[]
        for idx in range(2):
            competitors={side:dict(p,id=p['id']+200+idx*2,name=p['name']+chr(65+idx))
                         for side,p in players.items()}
            slate.append(dict(nxt,id=1500+idx,players=competitors,is_qualifying=True,
                              scheduled_time=(t+dt.timedelta(minutes=40+idx)).isoformat()))
        old=[match_projection(m,t,t) for m in slate]
        def read(path,params,key,**kwargs):
            if path=='/usage':
                used=22 if len(attempts)<2 else current
                return dict(u,today=dict(calls=used,errors=0,remaining_day=100-used),
                            as_of=t.isoformat(),history=[dict(day=t.date().isoformat(),calls=22,errors=0)])
            attempts.append((path,params.get('status')))
            if path=='/fixtures':return {'data':[no_draw|{'status':'live'}]}
            if params.get('status')=='upcoming':
                assert params==priority_slate('upcoming',t)
                return {'data':slate}
            return {'data':[live]}
        with patch.object(dt,'datetime',FixedTime),patch(__name__+'.get',side_effect=read),patch(__name__+'.retained_board',return_value=old):
            report=collect('mock',at=t,daily_only=True,live_extra=True)
        assert attempts==[('/fixtures',None),('/matches','upcoming')]+([('/matches','live')] if current==24 else [])
        assert report['matchRecovery']['accepted']==2
        assert report['requests']==len(attempts) and report['usageChecks']==3
        assert report['reserveChecks'][-1]['reserve']==(50 if current==24 else FIXTURE_RESERVE)
        assert report['liveScoreSupplement']['state']==('first_page' if current==24 else 'fixture_quota_reserved')
    busy_day(24)
    busy_day(25)
    print('PASS qualifying draw before live, batched 22/22/24 receipts and unexplained usage refusal')
    def reuse_page(page,extra=(),saved=(),refuse_next=False):
        calls=[]
        def offline(path,params,key,**kwargs):
            if path=='/usage' and refuse_next and len(calls)==2:
                return dict(u,today=dict(calls=96,errors=0,remaining_day=4))
            if path=='/usage':return dict(u,today=dict(calls=0,errors=0,remaining_day=100))
            calls.append((path,params.get('status')))
            if path=='/fixtures':return {'data':[no_draw|{'status':'live'},*extra]}
            return {'data':[live,*page]}
        with patch.object(dt,'datetime',FixedTime),patch(__name__+'.get',side_effect=offline),patch(__name__+'.retained_board',return_value=saved):
            report=collect('mock',at=t,daily_only=True,live_extra=True)
        assert calls==[('/fixtures',None),('/matches','live')] and report['requests']==2
        return report
    qualifier=dict(future,id=1766,match_id=1766,player1_id=1767,player2_id=1768,
                   player1_name='New One',player2_name='New Two',is_qualifying=True)
    limited=reuse_page([challenger],[qualifier],refuse_next=True)
    assert limited['upcomingFields']['state']=='fixture_quota_reserved'
    assert limited['matchRecovery']['state']=='fixture_quota_reserved'
    assert limited['matchRecovery']['accepted']==1 and limited['usageChecks']==3
    print('PASS preserve native live rows when further reads are blocked')
    recovered=reuse_page([challenger])
    assert recovered['matchRecovery']['accepted']==1
    found=next(r for r in recovered['dailyMatches'] if r['id']=='lta-tennis-920')
    assert reuse_page([challenger],saved=[found])['matchRecovery']['accepted']==1
    reversed_live=dict(challenger,players=dict(p1=challenger['players']['p2'],p2=challenger['players']['p1']))
    saved=dict(found,checkedAt=(t-dt.timedelta(minutes=1)).isoformat())
    rejected=reuse_page([reversed_live],saved=[saved])
    assert rejected['matchRecovery']['accepted']==0
    kept=next(r for r in rejected['dailyMatches'] if r['id']==saved['id'])
    assert kept['retained'] and kept['checkedAt']==saved['checkedAt'] and kept['a']==saved['a']
    assert kept['status']=='unconfirmed' and 'liveSnapshot' not in kept
    # A later page omitting an upcoming row preserves it, even with zero new native matches.
    omitted=dict(saved,status='scheduled',start=(t+dt.timedelta(minutes=10)).isoformat(),
                 time=(t+dt.timedelta(minutes=10)).astimezone(TZ).strftime('%H:%M'),matchEndpoint='upcoming')
    omitted.pop('liveSnapshot',None)
    partial=reuse_page([],saved=[omitted])
    assert partial['matchRecovery']['accepted']==0
    restored=next(r for r in partial['dailyMatches'] if r['id']==omitted['id'])
    assert restored['retained'] and restored['checkedAt']==omitted['checkedAt'] and restored['status']=='unconfirmed'
    assert partial['dailyScope']['retainedRowsByDate'][partial['dailyDate']]==1
    duplicate=dict(omitted,id='lta-tennis-930')
    duplicate['a'],duplicate['b']=duplicate['b'],duplicate['a']
    compare=dict(partial,dailyMatches=[duplicate],dailyScope={})
    reconcile_daily_rows(compare,{omitted['id']:omitted})
    assert compare['dailyMatches']==[duplicate]
    alias=dict(duplicate,a='A. Example',b='B. Player',competition='M15 Example 4')
    compare=dict(partial,dailyMatches=[alias],dailyScope={})
    full=dict(omitted,a='Alan Example',b='Ben Player',competition='M15 Example (Country)')
    reconcile_daily_rows(compare,{full['id']:full})
    assert compare['dailyMatches']==[alias]
    later=dict(omitted,start=(t+dt.timedelta(minutes=50)).isoformat(),checkedAt=t.isoformat())
    compare=dict(partial,dailyMatches=[later],dailyScope={})
    reconcile_daily_rows(compare,{omitted['id']:{k:v for k,v in omitted.items() if k!='matchFields'}})
    assert later['originalStart']==omitted['start'] and later['originalStartCheckedAt']==omitted['checkedAt']
    print('PASS omitted native match, reversed duplicate and same-day verified reschedule')
    assert found['matchEndpoint']=='live' and [r['rank'] for r in found['matchFields']['ranks']]==[17,234]
    validate=runpy.run_path(str(ROOT/'scripts'/'tennis-workers-sidecar.py'))['validate']
    doc=dict(schema=1,sport='tennis',provider='LiveTennisAPI',date=recovered['dailyDate'],
             matches=recovered['dailyMatches'],scope=recovered['dailyScope'],checkedAt=recovered['dailyCheckedAt'])
    assert validate(gzip.compress(json.dumps(doc).encode()),doc['date'])['matches']==doc['matches']
    for page in ([challenger,challenger], [challenger,dict(challenger,id=921)],
                 [dict(challenger,players={'p1':players['p2'],'p2':players['p1']})],
                 [dict(challenger,tour='teams_men')], [dict(challenger,tournament='Cup Teams')],
                 [dict(challenger,score=dict(challenger['score'],stale=True))]):
        assert reuse_page(page)['matchRecovery']['accepted']==0
    provisional=dict(no_draw,id=920,match_id=None,player1_id=42,player2_id=41)
    assert reuse_page([challenger],[provisional])['matchRecovery']['accepted']==0
    print('PASS shared live page, native Challenger ranks, identity collisions and Workers readback')
    # Near schedules reuse only an already-requested FREE /matches page.
    # The day-seven cutoff applies to metadata, not the fixture calendar.
    def replay_forward(include_near=True):
        calls=[]
        # Keep a current fixture so the existing empty-day fallback is not needed.
        cues=[] if include_near else [dict(future,status='cancelled')]
        details=[]
        for offset in (1,2,7,8):
            if offset==1 and not include_near:continue
            start=(t+dt.timedelta(days=offset)).isoformat()
            title='M15 Example' if offset<=2 else 'Example Challenger'
            cues.append(dict(future,id=100+offset,match_id=1000+offset,start_time=start,
                             tournament=title,gender='men',player1_id=41,player2_id=42))
            details.append(dict(challenger,id=1000+offset,status='upcoming',scheduled_time=start,
                                tournament=title,tier='itf_m15' if offset<=2 else 'challenger_75',score=None))
        def offline(path,params,key,**kwargs):
            if path=='/usage':return dict(u,today=dict(calls=0,errors=0,remaining_day=100))
            calls.append((path,params.get('status')))
            if path=='/fixtures':return {'data':cues}
            assert path=='/matches' and params['status']=='upcoming'
            return {'data':details}
        with patch.object(dt,'datetime',FixedTime),patch(__name__+'.get',side_effect=offline),patch(__name__+'.retained_board',return_value=[]):
            report=collect('mock',at=t,daily_only=True,live_extra=True)
        assert calls==[('/fixtures',None)]+([('/matches','upcoming')] if include_near else [])
        return report
    window=replay_forward()
    assert window['upcomingFields']['forwardPublished']==2 and window['requests']==2
    for day,rows in window['futureBoards'].items():
        row=rows[0]
        if day=='2026-12-09':
            assert 'matchFields' not in row
        else:
            assert [r['rank'] for r in row['matchFields']['ranks']]==[17,234]
            assert row['matchFields']['tier']==('itf_m15' if day=='2026-12-03' else 'challenger_75')
        payload=dict(schema=1,sport='tennis',provider='LiveTennisAPI',date=day,matches=rows,
                     scope=window['dailyScope'],checkedAt=window['dailyCheckedAt'])
        assert validate(gzip.compress(json.dumps(payload).encode()),day)['matches']==rows
    assert all('matchFields' not in r for rows in replay_forward(False)['futureBoards'].values() for r in rows)
    event=dict(fwd,start_time='2026-12-02T17:00:00Z',player1_id=100,player2_id=101)
    for status in ('cancelled','postponed'):
        stopped=dict(event,status=status)
        board=future_schedule({'data':[stopped]},t)
        assert board['2026-12-03'][0]['status']==status and not forward_field_queue({'data':[stopped]},board,t)
        assert not future_schedule({'data':[dict(stopped,start_time=None,event_date='2026-12-03')]},t)
        assert not future_schedule({'data':[event,dict(stopped,id=14,match_id=88,player1_id=101,player2_id=100)]},t)
        slot=dict(stopped,match_id=None)
        old=daily_projection({'data':[dict(slot,status='scheduled')]},t,2)[0]
        with patch(__name__+'.retained_board',return_value=[old]):
            assert future_schedule({'data':[slot]},t)['2026-12-03'][0]['status']==status
            assert not future_schedule({'data':[dict(slot,player1_name='Other')]},t)
    print('PASS timed withdrawals, duplicated opponents, ITF and Challenger A/B through day 7 on one shared page')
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
        check=collect('fake',daily_only=True)
        assert check['status']=='observed' and check['mode']=='hourly_daily_projection' and check['requests']==1 and calls==['/usage','/fixtures']
        assert 'dailyNextDate' in check and isinstance(check['dailyNextMatches'],list)
    calls.clear()
    with patch(__name__+'.get',return_value={'tier':'pro','base_tier':'pro'}) as request:
        check=collect('fake',manual=True)
        assert check['status']=='failed' and check['requests']==0 and request.call_count==1
    dates=fixtures({'data':[{'id':3,'event_date':'2026-12-02','start_time':None,'is_qualifying':None},{'id':4,'event_date':'2026-02-30','is_qualifying':False,'reason':'walkover'}]})
    assert dates['bySourceEventDate']=={'2026-12-02':1} and dates['byBangkokDate']=={'unknown_local_date':2}
    assert dates['qualifyingStates']=={'unknown':1,'main':1} and dates['terminalReasons']=={'walkover':1}
    page1={'data':[{'id':i,'is_qualifying':False} for i in range(1,201)],'meta':{'count':200,'total':201,'limit':200,'offset':0,'has_more':True}}
    page2={'data':[{'id':201,'is_qualifying':True,'round_label':'Qualifying: final round'}],'meta':{'count':1,'total':201,'limit':200,'offset':200,'has_more':False}}
    batch,scope=workers_fixture_batch(page1,lambda offset: page2 if offset==200 else None)
    assert len(batch['data'])==201 and scope['pagesRead']==2 and scope['hasMore'] is False
    _,scope=workers_fixture_batch(page1,lambda _:None)
    assert scope['pagesRead']==1 and scope['continuation']=='quota_reserved'
    _,scope=workers_fixture_batch(page1,lambda _:page1)
    assert scope['pagesRead']==1 and scope['continuation']=='invalid_page'
    overlap={**page2,'data':[{'id':200}]}
    batch,scope=workers_fixture_batch(page1,lambda _:overlap)
    assert len(batch['data'])==200 and scope['overlapRowsSkipped']==1
    calls.clear()
    test_day=dt.datetime(2026,12,17,10,tzinfo=dt.timezone.utc)
    real_second={**page2,'data':[{'id':201,'match_id':901,'player1_name':'A','player2_name':'B',
                 'start_time':'2026-12-17T17:00:00Z','status':'scheduled','is_qualifying':True,
                 'round_label':'Qualifying: final round','round_code':'F'}]}
    def collect_pages(path,params,key,history_approved=False):
        calls.append((path,params.get('offset')))
        if path=='/usage':return {'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':0,'errors':0,'remaining_day':100}}
        return real_second if params.get('offset')==200 else page1
    with patch(__name__+'.get',side_effect=collect_pages):
        check=collect('fake',at=test_day,daily_only=True)
        assert check['dailyMatches']==[] and check['dailyNextMatches'][0]['id']=='lta-tennis-901'
        assert check['dailyNextMatches'][0]['date']=='2026-12-18'
        qrow=check['dailyNextMatches'][0]
        assert qrow['isQualifying'] is True and qrow['roundLabel']=='Qualifying: final round' and 'roundCode' not in qrow
        for flag, code, expected in [(False,'Q1',None),(False,'SF','SF'),(None,'Q1',None)]:
            payload={'data':[{**real_second['data'][0],'is_qualifying':flag,'round_code':code}]}
            row=daily_projection(payload,test_day,1)[0]
            assert row.get('roundCode')==expected and 'roundLabel' not in row
            assert row.get('isQualifying') is flag
        assert check['dailyScope']['pagesRead']==2 and check['requests']==2 and check['usageChecks']==2
        assert calls==[('/usage',None),('/fixtures',0),('/usage',None),('/fixtures',200)]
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
    live_score={**sc,'stale':False,'sources_count':2,'observed_age_seconds':30}
    live_fixture=dict(src,match_id=99)
    live_match={'id':99,'status':'live','draw':'singles','gender':'men','tournament':'Test Open',
        'scheduled_time':src['start_time'],'players':{'p1':{'id':13},'p2':{'id':12}},'score':live_score}
    def review(f=live_fixture,m=live_match,d=doc):
        return live_recovery_review(d,{'data':[f]},{'data':[m]},t)
    lr=review()
    assert lr['counts']['exactLinkedLiveCandidates']==1 and lr['counts']['recentScoreReviewCandidates']==1
    assert lr['counts']['reversedCanonicalSides']==1 and lr['verifiedImports']==0 and not lr['publicationReady']
    assert review(m=dict(live_match,score=dict(live_score,stale=True)))['counts']['scoreNotRecentlyVerified']==1
    assert review(m=dict(live_match,score=dict(live_score,observed_age_seconds=121)))['counts']['scoreNotRecentlyVerified']==1
    assert review(m=dict(live_match,players={'p1':{'id':12},'p2':{'id':13}}))['counts']['providerIdentityConflict']==1
    assert review(m=dict(live_match,scheduled_time='2026-12-01T04:00:00Z'))['counts']['providerIdentityConflict']==1
    assert review(f=dict(live_fixture,match_id=None))['counts']['missingOrAmbiguousProviderLink']==1
    assert review(d=dict(doc,matches=[row,row]))['counts'].get('exactLinkedLiveCandidates',0)==0
    assert live_recovery_review(doc,{'data':[live_fixture,dict(live_fixture,id=8,match_id=100)]},{'data':[live_match]},t)['counts']['ambiguousProviderFixtures']==1
    assert review(f=dict(live_fixture,draw=None))['counts']['noExactFixtureCandidate']==1
    assert review(d=dict(doc,matches=[row[:5]+['completed']+row[6:]]))['counts'].get('exactLinkedLiveCandidates',0)==0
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
    assert not ff['allReportedFutureRowsObserved']
    complete_page={'data':[{'id':1,'status':'upcoming','scheduled_time':'2027-01-01T00:00:00Z'}],
        'meta':{'count':1,'total':1,'offset':0,'limit':LIMIT,'has_more':False}}
    assert future_summary(complete_page,fp,t)['allReportedFutureRowsObserved']
    assert not future_summary({**complete_page,'meta':{**complete_page['meta'],'has_more':True}},fp,t)['allReportedFutureRowsObserved']
    assert not future_summary({**complete_page,'meta':{**complete_page['meta'],'total':2}},fp,t)['allReportedFutureRowsObserved']
    assert not future_summary({**complete_page,'data':[{'id':1,'status':'live','scheduled_time':'2027-01-01T00:00:00Z'}]},fp,t)['allReportedFutureRowsObserved']

    assert future_window(t)['from']>t.date().isoformat()
    # Both slots already reserve enrichment even if all lists overflow.
    base=dt.datetime(2026,12,1,tzinfo=dt.timezone.utc)
    observed_windows=set()
    for offset in (0,1):
        for hour in (16,22):
            at=base+dt.timedelta(days=offset,hours=hour)
            params=future_window(at)
            lo=(dt.date.fromisoformat(params['from'])-at.date()).days
            hi=(dt.date.fromisoformat(params['to'])-at.date()).days
            observed_windows.add((lo,hi))
            assert params['offset']==0 and params['limit']==LIMIT and params['status']=='upcoming'
    assert observed_windows=={(1,7),(8,14),(15,21),(22,31)}
    assert (dt.date.fromisoformat(future_window(base.replace(hour=22))['to'])-
            dt.date.fromisoformat(future_window(base.replace(hour=22))['from'])).days<=9
    # Cross-year windows must retain real calendar dates.
    late=dt.datetime(2026,12,31,22,tzinfo=dt.timezone.utc)
    assert future_window(late)['from'].startswith('2027-')
    for hour in (16,22):
        calls.clear()
        def future_get(path,params,key,history_approved=False):
            calls.append((path,dict(params)))
            if path=='/usage':return {'tier':'free','base_tier':'free','limits':{'per_day':100},'today':{'calls':0,'errors':0,'remaining_day':100}}
            return {'data':[], 'meta':{'count':0,'total':201,'limit':200,'offset':0,'has_more':True}}
        with patch(__name__+'.get',side_effect=future_get):
            sr=collect('fake',at=base.replace(hour=hour))
            assert sr['requests']==4 and sr['usageChecks']==4
            assert sr['endpoints'][-1]['family']=='future_window'
            assert calls[-1]==('/matches',future_window(base.replace(hour=hour)))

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
