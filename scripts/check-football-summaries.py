"""Offline summary enrichment identity and request cap."""
import pathlib,runpy,datetime as dt
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/refresh-football-summaries.py'))
P=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))['football_match_lineups']
start='2026-11-29T12:00:00Z'
row={'id':'espn-football-42','provider':'ESPN','status':'completed','winner':1,'aId':'11','bId':'12','start':start,'score':['2','1'],'tableKeys':['ESPN|soccer/eng.1|2026']}
doc={'header':{'id':'42','competitions':[{'date':start,'status':{'type':{'completed':True}},'competitors':[{'homeAway':'away','team':{'id':'12'},'score':'1'},{'homeAway':'home','team':{'id':'11'},'score':'2'}]}]},'rosters':[{'team':{'id':'11'},'roster':[{'athlete':{'id':'7','displayName':'Player'},'starter':True}]}]}
item=M['normalize_summary'](doc,row,'soccer/eng.1','source','checked',P)
assert item['lineups'][0]['players'][0]['id']=='7'
cache={row['id']:item}
assert M['enrich'](row,cache)['lineupSource']=='source'
assert M['enrich']({**row,'score':['3','1']},cache) is None
assert M['enrich']({**row,'sourceConflicts':True},cache) is None
for bad in [{**doc,'header':{**doc['header'],'id':'99'}},{**doc,'rosters':[]}]:
    try:M['normalize_summary'](bad,row,'soccer/eng.1','source','checked',P)
    except ValueError:pass
    else:raise AssertionError('invalid summary accepted')
now=dt.datetime(2026,11,30,tzinfo=dt.timezone.utc)
rows=[{**row,'id':f'espn-football-{i}'} for i in range(1,30)]
assert len(M['select_jobs'](rows,{},now,99))==8
assert not M['select_jobs']([row],{'attempts':{row['id']:{'at':now.isoformat()}}},now)
assert M['feed_for']({**row,'tableKeys':['ESPN|soccer/eng.1|2026','ESPN|soccer/eng.2|2026']}) is None
print('PASS: summary identity, exact score and time, no false lineups, bounded retry queue')
