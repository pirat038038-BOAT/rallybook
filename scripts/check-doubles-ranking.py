import pathlib,runpy
m=runpy.run_path(str(pathlib.Path(__file__).with_name('build-doubles.py')));fn=m['rank_for'];url='https://example.test/a/'
snaps={'women':{'2026-11-02':{'players':{url:{'rank':7}},'source':'te','complete':True}}};official={'2026-11-09':{'players':{url:{'rank':3,'date':'2026-11-09','source':'wta'}}}}
assert fn('2026-11-08',url,'women',snaps,official,'2026-11-10')['rank']==7
assert fn('2026-11-10',url,'women',snaps,official,'2026-11-10')['rank']==3
assert fn('2026-11-10','https://example.test/b/','women',snaps,official,'2026-11-10')['rank']==0
assert fn('2026-12-31',url,'women',snaps,official,'2026-12-31') is None
assert fn('2026-11-01',url,'women',snaps,official,'2026-11-10') is None
print('Doubles ranking uses publication dates, no future rank, no stale 2024/2025 substitution, no absence inferred from partial official ranks')

assert m['match_rank_day']('2026-11-09','02:00','2026-11-08')=='2026-11-08'
assert m['match_rank_day']('2026-11-10','05:00','2026-11-09')=='2026-11-09'
assert m['match_rank_day']('2026-11-10',None,'2026-11-10')=='2026-11-10'
print('Ranking publication guard survives Bangkok midnight rollover')
