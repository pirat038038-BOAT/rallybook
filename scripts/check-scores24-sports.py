import runpy,pathlib,json,copy
ROOT=pathlib.Path(__file__).resolve().parents[1];S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'));R=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))
for sport in ['badminton','volleyball','basketball']:
 q=json.loads((ROOT/'data/scores24-fixtures'/(sport+'.json')).read_text());wrapped='window.__REACT_QUERY_STATE__=JSON.parse('+json.dumps(json.dumps({'queries':[q]}))+');'
 groups=S['extract'](wrapped,sport,'2026-11-15');assert groups
 for g in groups:
  for row in g['matches']:
   m=S['normalize'](row,g['league'],sport,'2026-11-16T00:00:00+07:00');assert m['a']==row['teams'][0]['name'] and m['b']==row['teams'][1]['name'];assert m['source'].startswith('https://scores24.live/');assert m['countryBasis']=='league'
 try:S['extract'](wrapped,sport,'2026-11-14');raise AssertionError('Mismatched page date accepted')
 except ValueError:pass
q=json.loads((ROOT/'data/scores24-fixtures/badminton.json').read_text());g=q['state']['data']['data'][0];row=copy.deepcopy(g['matches'][0]);row['isFinished']=False;row['isLive']=False;row['status']={'code':'0','name':'not started'};row['resultScore']='0:0';m=S['normalize'](row,g['league'],'badminton','stamp');assert m['score']==[None,None] and m['winner'] is None
row['isFinished']=True;row['status']['name']='ended';row['resultScore']='1:0';assert S['normalize'](row,g['league'],'badminton','stamp')['status']=='unconfirmed'
a={'id':'a','date':'2026-11-15','time':'12:00','competition':'NBA','a':'Boston Celtics','b':'New York Knicks','provider':'ESPN','source':'one','checkedAt':'now','status':'completed','score':['100','90']};b={**a,'id':'b','provider':'Scores24','source':'two'};assert len(R['deduplicate']([a,b]))==1;assert len(R['deduplicate']([a,{**b,'competition':'Other League'}]))==1;assert len(R['deduplicate']([a,{**b,'a':'Another Team'}]))==2
print('PASS: three real public source fixtures; exact sport/date/participant proof; no page-script execution; terminal-score guards; conservative cross-provider deduplication')
