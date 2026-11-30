"""Offline regression for dated ranking evidence, identity and no future leakage."""
import pathlib,runpy,tempfile
R=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-ranking.py')))
key='Scores24|badminton|men|singles|1';other='Scores24|badminton|men|singles|2'
base=dict(publishedDate='2026-11-10',discipline='MS',bwfId='100',participantKey=key,rank='25',points='40000',source='https://example.invalid/test-fixture')
later=dict(base,publishedDate='2026-11-17',rank=20)
rows=R['combine']([base,later,base]);assert len(rows)==2
idx=R['rank_index'](rows)
assert R['as_of'](idx,key,'MS','2026-11-17')['rank']==25
assert R['as_of'](idx,key,'MS','2026-11-18')['rank']==20
assert R['as_of'](idx,key,'MS','2026-11-10') is None
assert R['as_of'](idx,key,'MS','2026-12-02') is None
assert R['as_of'](idx,key,'WS','2026-11-18') is None
assert R['as_of'](idx,other,'MS','2026-11-18') is None
r=R['match_ranks'](idx,dict(aKey=key,bKey=other,discipline='singles',gender='men',date='2026-11-18'))
assert r[0]['rank']==20 and r[1] is None
assert R['match_discipline'](dict(discipline='doubles',gender='mixed'))=='XD'
assert R['match_discipline'](dict(discipline='doubles',gender='')) is None
for bad in [dict(base,rank=0),dict(base,discipline='XX'),dict(base,publishedDate='2026-02-30'),dict(base,source='http://example.invalid')]:
 try:R['combine']([bad])
 except ValueError:pass
 else:raise AssertionError('Invalid snapshot accepted')
for bad in [dict(base,rank=26),dict(base,bwfId='200',publishedDate='2026-11-17')]:
 try:R['combine']([base,bad])
 except ValueError:pass
 else:raise AssertionError('Conflicting snapshot accepted')
with tempfile.TemporaryDirectory() as d:assert R['read'](pathlib.Path(d)/'missing.json')==[]
print('PASS: BWF identity, dated snapshots, stale cutoff and category separation')

assert R['combine']([dict(base,participantKey=''),later])[0]['participantKey']==key
assert len(R['combine']([dict(base,participantKey=''),base]))==1
try:R['combine']([base,dict(later,participantKey=other)])
except ValueError:pass
else:raise AssertionError('Multiple archive identities for one BWF ID')
print('PASS: later verified binding and identity collision protection')
