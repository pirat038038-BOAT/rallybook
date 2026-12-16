"""Bounded read-only Scores24 detail category or round review of one stored fixture."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import runpy
import urllib.error
import urllib.request
from urllib.parse import urlsplit

ROOT=pathlib.Path(__file__).resolve().parent
S=runpy.run_path(str(ROOT/'scores24-sports.py'))
P=runpy.run_path(str(ROOT/'badmintonstatistics-category-recovery-preview.py'))
Q=P['Q']
BKK=P['BKK']
CAP=4_000_000
CATS={'MS','WS','MD','WD','XD'}

def stamp(value):
    t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.utcoffset() is None:raise ValueError('missing_timezone')
    return t

def eligible(row,day,now,field='category'):
    try:
        if row['provider']!='Scores24' or row.get('sourceConflicts') or row.get('supplemental') or str(row.get('categoryBasis','')).startswith('conflicting_native_'):return False
        if field=='category':
            if Q['Q']['game_category'](row) in CATS:return False
        elif field=='round':
            # Only missing round cells; do not overwrite a stored value or
            # attempt to resolve a quarantined conflicting native claim.
            value=row.get('round')
            if value is not None and (not isinstance(value,str) or value.strip().casefold() not in ('','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')):return False
            if str(row.get('roundBasis','')).startswith('conflicting_native_'):return False
        else:raise ValueError('unsupported_field')
        if not re.fullmatch(r'scores24-badminton-[A-Za-z0-9_-]{1,120}',row['id']):return False
        if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('aId','bId','a','b','competition')) or row['aId']==row['bId']:return False
        url=urlsplit(row['source'])
        if url.scheme!='https' or url.netloc!='scores24.live' or url.query or url.fragment or not re.fullmatch(r'/en/badminton/m-[A-Za-z0-9-]{1,240}',url.path):return False
        return stamp(row['start']).astimezone(BKK).date()==day and stamp(row['checkedAt'])<=now
    except (ValueError,TypeError,KeyError,AttributeError):return False

def gap_kind(row):
    g=row.get('gender') in ('men','women','mixed')
    d=row.get('discipline') in ('singles','doubles')
    return 'both' if not g and not d else 'gender' if not g else 'discipline' if not d else 'unsupported_combination'

def plan(board,day,now,field='category'):
    Q['audit'](board,None,day,now)
    rows=[r for r in board['matches'] if eligible(r,day,now,field)]
    # Prefer a fixture with one explicit partial category field; then stable
    # identity order. This is a single diagnostic, not a full crawl.
    rows.sort(key=lambda r:(not bool(r.get('gender') or r.get('discipline')),r['id']))
    return rows

def plan_summary(rows):
    groups=collections.defaultdict(set)
    counts=collections.Counter()
    for row in rows:
        gap=gap_kind(row)
        counts[gap]+=1
        groups[gap].add(row['competition'])
    return dict(targetsByGap=dict(counts),distinctCompetitionLabelsByGap={k:len(v) for k,v in sorted(groups.items())})

def select_target(rows,gap,competition_index=0):
    # Select at most one row from a deterministic competition-label stratum.
    # Separate strata avoid repeatedly probing the first fixture of one event.
    groups=collections.defaultdict(list)
    for row in rows:
        if gap=='any' or gap_kind(row)==gap:
            groups[row['competition']].append(row)
    labels=sorted(groups)
    if type(competition_index) is not int or competition_index<0:raise ValueError('invalid_competition_index')
    if competition_index>=len(labels):return None,len(labels)
    return sorted(groups[labels[competition_index]],key=lambda r:r['id'])[0],len(labels)

def round_review(exact,row,now):
    # Exact native match objects are already bound to ID, both sides,
    # kickoff and URL. Also require the same tournament edition and no
    # contradictory category claims. Do not inherit a league round.
    outcomes=collections.Counter();rounds=set()
    base=P['D']['badminton_competition_key'](row['competition'])
    for obj in exact:
        title=obj.get('uniqueTournamentName')
        if not isinstance(title,str) or not base or P['D']['badminton_competition_key'](title)!=base:
            outcomes['tournament_label_unconfirmed']+=1;continue
        try:normalized=S['normalize'](obj,{'name':title},'badminton',now.isoformat())
        except (ValueError,TypeError,KeyError,AttributeError,IndexError):
            outcomes['detail_shape_unconfirmed']+=1;continue
        # Compare both stored and explicit title claims, including partial
        # categories. The exact native identity was checked above.
        claims=[set(),set()]
        for item in (row,normalized):
            _,g,d=P['D']['badminton_competition_key'](item['competition'],with_category=True)
            for i,(field,title_value,allowed) in enumerate((('gender',g,('men','women','mixed')),('discipline',d,('singles','doubles')))):
                raw=item.get(field)
                value=raw.strip().casefold() if isinstance(raw,str) else raw
                if value not in (None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล'):
                    claims[i].add(value if isinstance(value,str) and value in allowed else 'unsupported')
                if title_value:claims[i].add(title_value)
        if str(normalized.get('categoryBasis','')).startswith('conflicting_native_') or any(len(v)>1 or 'unsupported' in v for v in claims) or ('mixed' in claims[0] and 'singles' in claims[1]):
            outcomes['category_or_fixture_conflict']+=1;continue
        value,basis=S['badminton_native_round'](obj)
        if not value or normalized.get('round')!=value or basis!='explicit_native_round_fields':
            outcomes[basis or 'round_missing']+=1;continue
        rounds.add(value);outcomes['explicit_round_candidate']+=1
    candidate=next(iter(rounds)) if len(rounds)==1 and outcomes['explicit_round_candidate']==len(exact) and exact else None
    return dict(status='detail_round_review_candidate' if candidate else 'detail_round_unconfirmed',
        exactIdentityObjects=len(exact),outcomes=dict(outcomes),roundCandidate=candidate,
        actualRoundsWritten=0,publicationEnabled=False)

def review(html,row,day,now,field='category'):
    if not eligible(row,day,now,field):raise ValueError('ineligible_fixture')
    candidate_key='roundCandidate' if field=='round' else 'categoryCandidate'
    if len(html.encode('utf-8'))>CAP:raise ValueError('size_limit')
    match=re.search(r'window\.__REACT_QUERY_STATE__=JSON\.parse\(("(?:[^"\\]|\\.)*")\)',html)
    if not match:return dict(status='detail_state_missing',exactIdentityObjects=0,**{candidate_key:None})
    state=json.loads(json.loads(match[1]))
    if not isinstance(state,dict) or not isinstance(state.get('queries'),list):raise ValueError('invalid_state')
    stack=[q.get('state',{}).get('data') for q in state['queries'] if isinstance(q,dict) and isinstance(q.get('state'),dict)]
    count=0;exact=[];native_id=row['id'].removeprefix('scores24-badminton-')
    while stack:
        obj=stack.pop();count+=1
        if count>200_000:raise ValueError('state_node_limit')
        if isinstance(obj,list):stack.extend(obj)
        elif isinstance(obj,dict):
            stack.extend(obj.values())
            if type(obj.get('id')) not in (int,str) or str(obj['id'])!=native_id:continue
            teams=obj.get('teams')
            if not isinstance(teams,list) or len(teams)!=2 or not all(isinstance(t,dict) for t in teams):continue
            try:
                if any(type(t.get('id')) not in (int,str) for t in teams):continue
                if [str(t['id']) for t in teams]!=[row['aId'],row['bId']]:continue
                if [t.get('name') for t in teams]!=[row['a'],row['b']]:continue
                if stamp(obj['matchDate'])!=stamp(row['start']):continue
                if S['BASE']+'/en/badminton/m-'+obj['slug']!=row['source']:continue
            except (ValueError,TypeError,KeyError,AttributeError):continue
            exact.append(obj)
    if not exact:return dict(status='detail_identity_not_confirmed',exactIdentityObjects=0,**{candidate_key:None})
    if field=='round':return round_review(exact,row,now)
    outcomes=collections.Counter();categories=set();signals=collections.Counter()
    base=P['D']['badminton_competition_key'](row['competition'])
    for obj in exact:
        title=obj.get('uniqueTournamentName')
        if not isinstance(title,str) or not base or P['D']['badminton_competition_key'](title)!=base:
            outcomes['tournament_label_unconfirmed']+=1;continue
        try:normalized=S['normalize'](obj,{'name':title},'badminton',now.isoformat())
        except (ValueError,TypeError,KeyError,AttributeError,IndexError):
            outcomes['detail_shape_unconfirmed']+=1;continue
        if str(normalized.get('categoryBasis','')).startswith('conflicting_native_'):
            outcomes['native_category_conflict']+=1;continue
        # Report only aggregate shape counts from exact identity objects.
        # Native type, explicit title and participant gender are independent
        # observations; none implies category when the parser rejects it.
        signals['objectsWithSupportedNativeType']+=int(obj.get('type') in ('singles','doubles'))
        _,title_gender,title_discipline=P['D']['badminton_competition_key'](title,with_category=True)
        signals['objectsWithTerminalTitleGender']+=int(bool(title_gender))
        signals['objectsWithTerminalTitleDiscipline']+=int(bool(title_discipline))
        genders=[t.get('gender') for t in obj['teams']]
        signals['objectsWithBothExplicitParticipantGenderTokens']+=int(all(isinstance(v,str) and v.strip().casefold() in ('male','female','m','f','men','women') for v in genders))
        signals['objectsWithNormalizedGender']+=int(normalized.get('gender') in ('men','women','mixed'))
        signals['objectsWithNormalizedDiscipline']+=int(normalized.get('discipline') in ('singles','doubles'))
        cat=Q['Q']['game_category'](normalized)
        if cat not in CATS:outcomes['category_incomplete']+=1;continue
        if any(row.get(k) not in (None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล',normalized[k]) for k in ('gender','discipline')):
            outcomes['current_category_conflict']+=1;continue
        categories.add(cat);outcomes['explicit_category_candidate']+=1
    # A contradictory or incomplete duplicate cannot silently confirm the
    # category. Source evidence remains a review candidate, not a write.
    candidate=next(iter(categories)) if len(categories)==1 and outcomes['explicit_category_candidate']==len(exact) else None
    return dict(status='detail_category_review_candidate' if candidate else 'detail_category_unconfirmed',
        exactIdentityObjects=len(exact),outcomes=dict(outcomes),categorySignals=dict(signals),categoryCandidate=candidate)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def live(row,day,now,field='category'):
    candidate_key='roundCandidate' if field=='round' else 'categoryCandidate'
    try:
        req=urllib.request.Request(row['source'],headers={'User-Agent':'Rallybook-source-diagnostic/1.0','Accept':'text/html'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as r:
            if r.status!=200 or r.geturl()!=row['source'] or r.headers.get_content_type()!='text/html':return dict(status='unexpected_response',**{candidate_key:None})
            raw=r.read(CAP+1)
            if len(raw)>CAP:return dict(status='response_too_large',**{candidate_key:None})
            enc=r.headers.get_content_charset() or 'utf-8'
        return review(raw.decode(enc),row,day,now,field)
    except urllib.error.HTTPError as e:return dict(status='http_error',httpStatus=e.code,**{candidate_key:None})
    except (OSError,ValueError,TypeError,KeyError,LookupError,OverflowError):return dict(status='fetch_or_validation_failed',**{candidate_key:None})

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,12,tzinfo=BKK)
    row=dict(id='scores24-badminton-123',date=day.isoformat(),provider='Scores24',aId='a',bId='b',a='Test A',b='Test B',competition='Synthetic Open 2026',source='https://scores24.live/en/badminton/m-test',start='2026-12-10T20:00:00+07:00',checkedAt=now.isoformat(),gender=None,discipline='singles')
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    obj=dict(id=123,slug='test',teams=[dict(id='a',name='Test A'),dict(id='b',name='Test B')],matchDate=row['start'],uniqueTournamentName='Synthetic Open 2026, WS',type='singles')
    def html(*objs):
        return 'window.__REACT_QUERY_STATE__=JSON.parse('+json.dumps(json.dumps({'queries':[{'state':{'data':list(objs)}}]}))+')'
    assert len(plan(board,day,now))==1
    assert review(html(obj),row,day,now)['categoryCandidate']=='WS'
    assert review(html(dict(obj,matchDate='2026-12-10T21:00:00+07:00')),row,day,now)['status']=='detail_identity_not_confirmed'
    assert review(html(dict(obj,uniqueTournamentName='Synthetic Open 2025, WS')),row,day,now)['categoryCandidate'] is None
    assert review(html(obj,dict(obj,uniqueTournamentName='Synthetic Open 2026, MS')),row,day,now)['categoryCandidate'] is None
    assert review(html(obj,dict(obj,uniqueTournamentName='Synthetic Open 2026')),row,day,now)['categoryCandidate'] is None
    assert not eligible(dict(row,source='https://example.invalid/en/badminton/m-test'),day,now)
    assert plan_summary(plan(board,day,now))=={'targetsByGap':{'gender':1},'distinctCompetitionLabelsByGap':{'gender':1}}
    missing=dict(row,discipline=None)
    missing_obj=dict(obj,uniqueTournamentName='Synthetic Open 2026',type=None)
    incomplete=review(html(missing_obj),missing,day,now)
    assert incomplete['categoryCandidate'] is None
    assert incomplete['categorySignals']['objectsWithSupportedNativeType']==0
    assert incomplete['categorySignals']['objectsWithNormalizedGender']==0
    assert incomplete['categorySignals']['objectsWithNormalizedDiscipline']==0
    assert review(html(obj),row,day,now)['categorySignals']['objectsWithNormalizedDiscipline']==1
    assert gap_kind(missing)=='both'
    other=dict(row,id='scores24-badminton-456',competition='Z Synthetic Open')
    duplicate=dict(row,id='scores24-badminton-789')
    assert select_target([other,duplicate,row],'gender',0)==(row,2)
    assert select_target([other,duplicate,row],'gender',1)==(other,2)
    assert select_target([other,duplicate,row],'gender',2)==(None,2)
    assert select_target([row],'both',0)==(None,0)
    assert 'Test A' not in json.dumps(incomplete)
    # Round mode is independent of a missing category, but never overrides
    # an existing round or accepts conflicting/partial native evidence.
    rr=dict(row,gender='women',discipline='singles')
    ro=dict(obj,round='Quarterfinal')
    assert len(plan(dict(board,matches=[rr]),day,now,'round'))==1
    assert not plan(dict(board,matches=[rr]),day,now)
    assert review(html(ro),rr,day,now,'round')['roundCandidate']=='Quarter-final'
    assert review(html(ro,dict(ro,roundName='Quarter-final')),rr,day,now,'round')['roundCandidate']=='Quarter-final'
    assert review(html(ro,dict(ro,round='Final')),rr,day,now,'round')['roundCandidate'] is None
    assert review(html(ro,obj),rr,day,now,'round')['roundCandidate'] is None
    assert review(html(dict(ro,roundName='Final')),rr,day,now,'round')['roundCandidate'] is None
    assert review(html(dict(ro,uniqueTournamentName='Synthetic Open 2025, WS')),rr,day,now,'round')['roundCandidate'] is None
    assert review(html(dict(ro,uniqueTournamentName='Synthetic Open 2026, MS')),rr,day,now,'round')['roundCandidate'] is None
    assert review(html(dict(ro,matchDate='2026-12-10T21:00:00+07:00')),rr,day,now,'round')['roundCandidate'] is None
    assert not eligible(dict(rr,round='Final'),day,now,'round')
    assert not eligible(dict(rr,roundBasis='conflicting_native_round_fields'),day,now,'round')
    assert 'Test A' not in json.dumps(review(html(ro),rr,day,now,'round'))
    print('PASS: exact native match detail binding, explicit category and round, conflict and same-origin URL guards')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--live',action='store_true')
    p.add_argument('--field',choices=('category','round'),default='category')
    p.add_argument('--gap',choices=('any','both','gender','discipline','unsupported_combination'),default='any')
    p.add_argument('--competition-index',type=int,default=0)
    a=p.parse_args()
    if a.competition_index<0:p.error('competition index must be nonnegative')
    if a.field=='round' and a.gap!='any':p.error('round mode requires --gap any')
    now=dt.datetime.now(BKK)
    board=Q['read'](ROOT.parent/'dist/sports-daily/badminton'/f'{a.date}.json.gz')
    rows=plan(board,a.date,now,a.field)
    report=dict(status='detail_plan',date=a.date.isoformat(),fixtureRows=len(board['matches']),boardAttemptedAt=board.get('attemptedAt'),eligibleDetailTargets=len(rows),requestsAttempted=0,actualCategoriesWritten=0,publicationEnabled=False)
    report.update(field=a.field,actualRoundsWritten=0)
    if a.field=='category':report.update(plan_summary(rows))
    else:report.update(roundMissingEligibleTargets=len(rows),distinctCompetitionLabels=len({r['competition'] for r in rows}))
    targets=[r for r in rows if a.gap=='any' or gap_kind(r)==a.gap]
    target,strata=select_target(rows,a.gap,a.competition_index)
    report.update(selectedGap=a.gap,eligibleSelectedGapTargets=len(targets),
        eligibleCompetitionStrata=strata,selectedCompetitionIndex=a.competition_index,selectedTargetAvailable=target is not None)
    if a.live and target is not None:
        report.update(detail=live(target,a.date,now,a.field),requestsAttempted=1,status='detail_diagnostic_complete')
    print(json.dumps(report,sort_keys=True))
    return 0

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
