import pathlib,runpy
Q=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-data-quality.py')))
base=dict(id='a',date='2026-11-29',status='completed',winner=1,score=['2','0'],periodScores=[[21,22],[15,20]],prices=[1.8,2.1],priceInfo={'source':'https://example.invalid','checkedAt':'2026-11-29T00:00:00Z'},bwfRanks=[{'rank':12},{'rank':30}],competition='Open',country='THA',provider='test')
rows=[base,dict(base,id='b',date='2026-12-01',status='scheduled',prices=[None,None]),dict(base,id='c',date='2026-12-01',status='cancelled'),dict(base,id='d',status='completed',periodScores=[[21,21],[20,19]],sourceConflicts=True),dict(base,id='e',date='2026-11-01')]
doc=Q['build'](rows,{'alias','a','b','c','d'},{'alias':'a','a':'a','b':'b','c':'c','d':'d'},'2026-11-30','now')
assert doc['daily']['records']==4 and doc['archive']['records']==5
assert doc['daily']['eligibleOdds']==2 and doc['daily']['priced']==1
assert doc['daily']['confirmed']==1 and doc['daily']['validGames']==1 and doc['daily']['rankedBoth']==1
assert doc['events'][0]['dates']==[{'date':'2026-12-01','counts':{'scheduled':1,'cancelled':1}}]
assert not Q['valid_games'](dict(base,periodScores=[[21,21],[20,19]]))
assert not Q['valid_games'](dict(base,statusDetail='Retired'))
assert not Q['priced'](dict(base,prices=[float('inf'),2]))
assert not Q['priced'](dict(base,priceInfo=None))
assert Q['build']([],set(),{},'2026-11-30','now')['daily']['eligibleOdds']==0
print('PASS: observed coverage denominators, game validation, deduplication and calendar')
