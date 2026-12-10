"""Review Betapilive missing categories using authorized saved native day pages."""
import argparse
import collections
import datetime as dt
from html.parser import HTMLParser
import json
import pathlib
import re
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
P=runpy.run_path(str(ROOT/'scripts/badmintonstatistics-category-recovery-preview.py'))
N=runpy.run_path(str(ROOT/'scripts/nuxt-literal.py'))
Q=P['Q']
BKK=P['BKK']
CAP=8_000_000
CATS={'MS':('men','singles'),'WS':('women','singles'),'MD':('men','doubles'),'WD':('women','doubles'),'XD':('mixed','doubles')}
MISSING=(None,'','unknown','n/a','-','tbd','tba','none','null','ไม่ระบุ','ไม่มีข้อมูล')

class Hydration(HTMLParser):
    def __init__(self):
        super().__init__();self.active=False;self.parts=[];self.count=0
    def handle_starttag(self,tag,attrs):
        if tag=='script' and dict(attrs).get('id')=='__NUXT_DATA__' and dict(attrs).get('type')=='application/json':
            self.active=True;self.count+=1
    def handle_data(self,data):
        if self.active:self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=='script':self.active=False

def page_data(raw,day,page):
    if len(raw)>CAP or type(page) is not int or not 1<=page<=100:raise ValueError('invalid_page_input')
    h=Hydration();h.feed(raw.decode('utf-8-sig'));h.close()
    if h.count!=1:raise ValueError('hydration_missing_or_ambiguous')
    graph=N['decode_graph'](json.loads(''.join(h.parts)))
    data=graph['data'][f'site-day-16-{day.isoformat()}-{page}-en']
    if not isinstance(data,dict) or not isinstance(data.get('stages'),list):raise ValueError('invalid_page_scope')
    if type(data.get('pageCount')) is not int or not page<=data['pageCount']<=100:raise ValueError('invalid_page_count')
    return data

def timestamp(v):
    t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
    if t.utcoffset() is None:raise ValueError('missing_timezone')
    return t

def targets(board,day,now):
    Q['audit'](board,None,day,now)
    rows={}
    for r in board['matches']:
        if r.get('provider')!='Betapilive' or Q['Q']['game_category'](r) in CATS:continue
        try:
            if r.get('sourceConflicts') or r.get('supplemental') or str(r.get('categoryBasis','')).startswith('conflicting_native_'):continue
            if not all(isinstance(r.get(k),str) and r[k].strip() for k in ('id','a','b','competition','source')):continue
            if not r['id'].startswith('betapilive-badminton-') or not all(type(r.get(k)) in (str,int) and str(r[k]).strip() for k in ('aId','bId')) or str(r['aId'])==str(r['bId']):continue
            if timestamp(r['start']).astimezone(BKK).date()!=day or timestamp(r['checkedAt'])>now:continue
            if not re.fullmatch(r'https://stats\.betapilive\.com/badminton/match/[A-Za-z0-9_-]+',r['source']):continue
            rows[r['id']]=r
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return rows

def bind(game,stage,row,day):
    try:
        if type(game.get('sportId')) is not int or game['sportId']!=16 or type(game.get('id')) is not str or 'betapilive-badminton-'+game['id']!=row['id']:return False
        if not isinstance(game.get('slug'),str) or 'https://stats.betapilive.com/badminton/match/'+game['slug']+'-'+game['id']!=row['source']:return False
        if type(game.get('startsAt')) not in (int,float) or dt.datetime.fromtimestamp(game['startsAt'],dt.timezone.utc)!=timestamp(row['start']):return False
        a,b=game['home'],game['away']
        if any(type(s.get('id')) not in (int,str) for s in (a,b)):return False
        if [str(a['id']),str(b['id'])]!=[str(row['aId']),str(row['bId'])] or [a['title'],b['title']]!=[row['a'],row['b']]:return False
        if stage.get('title')!=row['competition']:return False
        inner=game.get('stage')
        if not isinstance(inner,dict) or inner.get('title')!=stage['title']:return False
        # Require a shared explicit native stage ID, not just a title.
        sid=stage.get('id')
        return type(sid) in (int,str) and bool(str(sid).strip()) and type(inner.get('id')) is type(sid) and inner['id']==sid
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,OSError):return False

def claims(obj):
    genders=set();disciplines=set()
    if not isinstance(obj,dict):return genders,disciplines
    for field,mapping,out in (('gender',{'men':'men','women':'women','male':'men','female':'women','mixed':'mixed'},genders),
                              ('discipline',{'singles':'singles','doubles':'doubles'},disciplines)):
        v=obj.get(field)
        if isinstance(v,str) and v.strip().casefold() in mapping:out.add(mapping[v.strip().casefold()])
    v=obj.get('category')
    if isinstance(v,str) and v.strip().upper() in CATS:
        g,d=CATS[v.strip().upper()];genders.add(g);disciplines.add(d)
    _,g,d=P['D']['badminton_competition_key'](obj.get('title'),with_category=True)
    if g:genders.add(g)
    if d:disciplines.add(d)
    return genders,disciplines

def tournament_review(game,stage,row):
    outer=stage.get('tournament');inner=game['stage'].get('tournament')
    if not isinstance(outer,dict) or not isinstance(inner,dict):return 'tournament_link_missing',None
    ident=outer.get('id')
    if type(ident) not in (str,int) or not str(ident).strip() or type(inner.get('id')) is not type(ident) or inner['id']!=ident:return 'tournament_link_unconfirmed',None
    g1,d1=claims(outer);g2,d2=claims(inner)
    if not (g1 or d1) or (g1,d1)!=(g2,d2):return 'tournament_category_absent_or_unconfirmed',None
    genders=set(g1);disciplines=set(d1)
    for obj in (game,stage,game['stage']):
        g,d=claims(obj);genders.update(g);disciplines.update(d)
    if row.get('gender') not in MISSING:genders.add(row['gender'])
    if row.get('discipline') not in MISSING:disciplines.add(row['discipline'])
    if len(genders)>1 or len(disciplines)>1 or (genders=={'mixed'} and disciplines=={'singles'}):return 'category_conflict',None
    cat=next((k for k,(g,d) in CATS.items() if genders=={g} and disciplines=={d}),None)
    if cat is None:return 'category_incomplete',None
    return 'tournament_category_review_candidate',cat

def review(board,day,now,pages=()):
    rows=targets(board,day,now)
    unknown=sum(r.get('provider')=='Betapilive' and Q['Q']['game_category'](r) not in CATS for r in board['matches'])
    hits=collections.defaultdict(list);seen=set();totals=set()
    for page,data in pages:
        if type(page) is not int or page in seen or not 1<=page<=data['pageCount']<=100:raise ValueError('duplicate_or_invalid_page')
        seen.add(page);totals.add(data['pageCount'])
        for group in data['stages']:
            stage=group['stage']
            for game in group['games']:
                if not isinstance(game,dict) or not isinstance(game.get('id'),str):continue
                mid='betapilive-badminton-'+game['id']
                if mid not in rows:continue
                hits[mid].append(tournament_review(game,stage,rows[mid]) if bind(game,stage,rows[mid],day) else ('native_binding_unconfirmed',None))
    if len(totals)>1:raise ValueError('conflicting_page_count')
    outcomes=collections.Counter();cats=collections.Counter()
    for mid in rows:
        values=hits[mid]
        if not values:why='not_observed_in_saved_pages'
        elif len(set(values))!=1:why='contradictory_native_observations'
        else:
            why,cat=values[0]
            if cat:cats[cat]+=1
        outcomes[why]+=1
    if sum(outcomes.values())!=len(rows):raise ValueError('denominator_mismatch')
    return dict(status='stored_beta_tournament_review' if seen else 'stored_beta_tournament_plan',date=day.isoformat(),
        boardAttemptedAt=board.get('attemptedAt'),fixtureRows=len(board['matches']),betaUnknownCategoryRows=unknown,
        eligibleTargets=len(rows),ineligibleTargets=unknown-len(rows),savedPagesInspected=len(seen),
        reportedPageCount=next(iter(totals)) if totals else None,outcomes=dict(outcomes),candidateCategories=dict(cats),
        candidateRows=sum(cats.values()),tournamentCategoryDoesNotProveMatchCategory=True,
        automaticCategoryAssignment=False,actualCategoriesWritten=0,sourceWrites=0,requestsAttempted=0,publicationEnabled=False)

def self_test():
    day=dt.date(2026,12,10);now=dt.datetime(2026,12,10,13,tzinfo=BKK)
    row=dict(id='betapilive-badminton-123',date=day.isoformat(),provider='Betapilive',aId='a',bId='b',a='Test A',b='Test B',competition='Synthetic Open 2026',source='https://stats.betapilive.com/badminton/match/test-123',start='2026-12-10T20:00:00+07:00',checkedAt=now.isoformat(),gender=None,discipline=None)
    board=dict(sport='badminton',date=day.isoformat(),matches=[row])
    stage=dict(id='stage',title=row['competition'],tournament=dict(id='event',title='Synthetic Open 2026, WS'))
    game=dict(id='123',slug='test',sportId=16,startsAt=timestamp(row['start']).timestamp(),home=dict(id='a',title='Test A'),away=dict(id='b',title='Test B'),stage=stage)
    def data(*games):return dict(pageCount=2,stages=[dict(stage=stage,games=list(games))])
    assert review(board,day,now)['eligibleTargets']==1
    r=review(board,day,now,[(1,data(game))])
    assert r['candidateCategories']=={'WS':1} and r['actualCategoriesWritten']==0
    assert review(board,day,now,[(1,data(dict(game,category='MS')))])['outcomes']=={'category_conflict':1}
    assert review(board,day,now,[(1,data(dict(game,stage=dict(stage,id='other'))))])['outcomes']=={'native_binding_unconfirmed':1}
    assert review(board,day,now,[(1,data(dict(game,stage=dict(stage,tournament=dict(id='other',title='Synthetic Open 2026, WS')))))])['candidateRows']==0
    assert review(board,day,now,[(1,data(game)),(2,data(dict(game,category='MS')))])['candidateRows']==0
    assert 'Test A' not in json.dumps(r)
    # Exercise real Nuxt indexed-graph parser with a synthetic page.
    nodes=[]
    def encode(v):
        i=len(nodes);nodes.append(None)
        nodes[i]={k:encode(x) for k,x in v.items()} if isinstance(v,dict) else [encode(x) for x in v] if isinstance(v,list) else v
        return i
    encode({'data':{f'site-day-16-{day.isoformat()}-1-en':data(game)}})
    raw=('<script id="__NUXT_DATA__" type="application/json">'+json.dumps(nodes)+'</script>').encode()
    assert review(board,day,now,[(1,page_data(raw,day,1))])['candidateRows']==1
    print('PASS: saved Nuxt page scope, exact match/stage/tournament binding, category conflicts and aggregate-only review')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--date',type=dt.date.fromisoformat,required=True)
    p.add_argument('--saved-page',nargs=2,metavar=('NUMBER','HTML'),action='append',default=[])
    p.add_argument('--authorized-private-use',action='store_true')
    a=p.parse_args()
    if a.saved_page and not a.authorized_private_use:p.error('saved pages require authorized private use')
    now=dt.datetime.now(BKK)
    board=Q['read'](ROOT/'dist/sports-daily/badminton'/f'{a.date}.json.gz')
    pages=[]
    for n,name in a.saved_page:
        path=pathlib.Path(name).expanduser().resolve()
        if path==ROOT or ROOT in path.parents:raise ValueError('private_input_required')
        with path.open('rb') as f:raw=f.read(CAP+1)
        pages.append((int(n),page_data(raw,a.date,int(n))))
    print(json.dumps(review(board,a.date,now,pages),sort_keys=True))
    return 0

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
