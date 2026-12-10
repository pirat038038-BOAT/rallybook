"""Bounded read-only Scores24 detail category review of one stored fixture."""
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
CATEGORY_FIELDS={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}
CATS=set(CATEGORY_FIELDS)
# Fixed field names only: count presence/shape, never expose raw values or
# interpret numeric enums, nested IDs, or arbitrary labels as categories.
MATCH_FIELDS=('type','category','discipline','gender','uniqueTournamentName','league','tournament','leagueSlug','sport','sportSlug')
TEAM_FIELDS=('gender','type','members','players')

def field_shape(value):
    if value is None:return 'null'
    if isinstance(value,str):return 'text' if value.strip() else 'empty_text'
    if isinstance(value,dict):return 'object'
    if isinstance(value,list):return 'list'
    if type(value) in (int,float):return 'number'
    return 'other'

def native_category(obj,normalized):
    genders={normalized['gender']} if normalized.get('gender') else set()
    disciplines={normalized['discipline']} if normalized.get('discipline') else set()
    direct=0
    for key,mapping,values in (
        ('gender',{'men':'men','male':'men','women':'women','female':'women','mixed':'mixed'},genders),
        ('discipline',{'singles':'singles','doubles':'doubles'},disciplines)):
        raw=obj.get(key)
        value=mapping.get(raw.strip().casefold()) if isinstance(raw,str) else None
        if value:values.add(value);direct+=1
    raw=obj.get('category')
    cat=raw.strip().upper() if isinstance(raw,str) else ''
    if cat in CATEGORY_FIELDS:
        g,d=CATEGORY_FIELDS[cat];genders.add(g);disciplines.add(d);direct+=1
    if len(genders)>1 or len(disciplines)>1 or (genders=={'mixed'} and disciplines=={'singles'}):
        return None,'native_category_conflict',direct
    # Both participant gender fields can supplement independently explicit
    # singles discipline, never a doubles or unknown discipline.
    if disciplines=={'singles'}:
        decode=lambda v: {'male':'men','female':'women','m':'men','f':'women','men':'men','women':'women'}.get(v.strip().casefold()) if isinstance(v,str) else None
        ga,gb=[decode(t.get('gender')) for t in obj['teams']]
        if ga and gb:
            if ga!=gb or genders and genders!={ga}:return None,'native_category_conflict',direct
            if not genders:genders.add(ga)
    cat=next((k for k,(g,d) in CATEGORY_FIELDS.items() if genders=={g} and disciplines=={d}),None)
    return cat,'explicit_category_candidate' if cat else 'category_incomplete',direct

def stamp(value):
    t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.utcoffset() is None:raise ValueError('missing_timezone')
    return t

def eligible(row,day,now):
    try:
        if row['provider']!='Scores24' or Q['Q']['game_category'](row) in CATS or row.get('sourceConflicts') or row.get('supplemental') or str(row.get('categoryBasis','')).startswith('conflicting_native_'):return False
        if not re.fullmatch(r'scores24-badminton-[A-Za-z0-9_-]{1,120}',row['id']):return False
        if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('aId','bId','a','b','competition')) or row['aId']==row['bId']:return False
        url=urlsplit(row['source'])
        if url.scheme!='https' or url.netloc!='scores24.live' or url.query or url.fragment or not re.fullmatch(r'/en/badminton/m-[A-Za-z0-9-]{1,240}',url.path):return False
        return stamp(row['start']).astimezone(BKK).date()==day and stamp(row['checkedAt'])<=now
    except (ValueError,TypeError,KeyError,AttributeError):return False

def plan(board,day,now):
    Q['audit'](board,None,day,now)
    rows=[r for r in board['matches'] if eligible(r,day,now)]
    # Prefer a fixture with one explicit partial category field; then stable
    # identity order. This is a single diagnostic, not a full crawl.
    rows.sort(key=lambda r:(not bool(r.get('gender') or r.get('discipline')),r['id']))
    return rows

def review(html,row,day,now):
    if not eligible(row,day,now):raise ValueError('ineligible_fixture')
    if len(html.encode('utf-8'))>CAP:raise ValueError('size_limit')
    match=re.search(r'window\.__REACT_QUERY_STATE__=JSON\.parse\(("(?:[^"\\]|\\.)*")\)',html)
    if not match:return dict(status='detail_state_missing',exactIdentityObjects=0,categoryCandidate=None)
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
    if not exact:return dict(status='detail_identity_not_confirmed',exactIdentityObjects=0,categoryCandidate=None)
    outcomes=collections.Counter();categories=set()
    shapes=collections.defaultdict(collections.Counter)
    direct_objects=0
    base=P['D']['badminton_competition_key'](row['competition'])
    for obj in exact:
        for k in MATCH_FIELDS:
            if k in obj:shapes['match.'+k][field_shape(obj[k])]+=1
        for team in obj['teams']:
            for k in TEAM_FIELDS:
                if k in team:shapes['participant.'+k][field_shape(team[k])]+=1
        title=obj.get('uniqueTournamentName')
        if not isinstance(title,str) or not base or P['D']['badminton_competition_key'](title)!=base:
            outcomes['tournament_label_unconfirmed']+=1;continue
        try:normalized=S['normalize'](obj,{'name':title},'badminton',now.isoformat())
        except (ValueError,TypeError,KeyError,AttributeError,IndexError):
            outcomes['detail_shape_unconfirmed']+=1;continue
        if str(normalized.get('categoryBasis','')).startswith('conflicting_native_'):
            outcomes['native_category_conflict']+=1;continue
        cat,reason,direct=native_category(obj,normalized)
        direct_objects+=int(direct>0)
        if cat not in CATS:outcomes[reason]+=1;continue
        expected=dict(zip(('gender','discipline'),CATEGORY_FIELDS[cat]))
        if any(row.get(k) not in (None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล',expected[k]) for k in ('gender','discipline')):
            outcomes['current_category_conflict']+=1;continue
        categories.add(cat);outcomes['explicit_category_candidate']+=1
    # A contradictory or incomplete duplicate cannot silently confirm the
    # category. Source evidence remains a review candidate, not a write.
    candidate=next(iter(categories)) if len(categories)==1 and outcomes['explicit_category_candidate']==len(exact) else None
    return dict(status='detail_category_review_candidate' if candidate else 'detail_category_unconfirmed',
        exactIdentityObjects=len(exact),outcomes=dict(outcomes),categoryCandidate=candidate,
        directNativeCategoryFieldObjects=direct_objects,fieldShapes={k:dict(v) for k,v in sorted(shapes.items())},
        fieldShapeScope='exact_identity_objects_only_no_raw_values')

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def live(row,day,now):
    try:
        req=urllib.request.Request(row['source'],headers={'User-Agent':'Rallybook-source-diagnostic/1.0','Accept':'text/html'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as r:
            if r.status!=200 or r.geturl()!=row['source'] or r.headers.get_content_type()!='text/html':return dict(status='unexpected_response',categoryCandidate=None)
            raw=r.read(CAP+1)
            if len(raw)>CAP:return dict(status='response_too_large',categoryCandidate=None)
            enc=r.headers.get_content_charset() or 'utf-8'
        return review(raw.decode(enc),row,day,now)
    except urllib.error.HTTPError as e:return dict(status='http_error',httpStatus=e.code,categoryCandidate=None)
    except (OSError,ValueError,TypeError,KeyError,LookupError,OverflowError):return dict(status='fetch_or_validation_failed',categoryCandidate=None)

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
    partial=dict(obj,uniqueTournamentName='Synthetic Open 2026')
    r=review(html(dict(partial,category='WS')),row,day,now)
    assert r['categoryCandidate']=='WS' and r['directNativeCategoryFieldObjects']==1
    assert r['fieldShapes']['match.category']=={'text':1}
    assert review(html(dict(partial,gender='women',discipline='singles')),row,day,now)['categoryCandidate']=='WS'
    assert review(html(dict(obj,category='MS')),row,day,now)['categoryCandidate'] is None
    assert review(html(dict(partial,category=2,gender=1)),row,day,now)['categoryCandidate'] is None
    assert review(html(dict(partial,category={'code':'WS'})),row,day,now)['categoryCandidate'] is None
    assert review(html(dict(partial,category='WD')),row,day,now)['categoryCandidate'] is None
    assert review(html(dict(partial,category='WS',teams=[dict(id='a',name='Test A',gender='male'),dict(id='b',name='Test B',gender='male')])),row,day,now)['categoryCandidate'] is None
    assert not eligible(dict(row,source='https://example.invalid/en/badminton/m-test'),day,now)
    print('PASS: exact native match detail binding, explicit category, conflict and same-origin URL guards')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--live',action='store_true')
    a=p.parse_args()
    now=dt.datetime.now(BKK)
    board=Q['read'](ROOT.parent/'dist/sports-daily/badminton'/f'{a.date}.json.gz')
    rows=plan(board,a.date,now)
    report=dict(status='detail_plan',date=a.date.isoformat(),fixtureRows=len(board['matches']),boardAttemptedAt=board.get('attemptedAt'),eligibleDetailTargets=len(rows),requestsAttempted=0,actualCategoriesWritten=0,publicationEnabled=False)
    if a.live and rows:
        report.update(detail=live(rows[0],a.date,now),requestsAttempted=1,status='detail_diagnostic_complete')
    print(json.dumps(report,sort_keys=True))
    return 0

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
