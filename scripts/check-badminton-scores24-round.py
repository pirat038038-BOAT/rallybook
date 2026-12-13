"""Offline regression for Scores24 match-level round extraction."""
import copy,json,pathlib,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'))
parse=S['badminton_native_round']
for value,expected in [('Final','Final'),('Quarterfinal','Quarter-final'),('Semi-finals','Semi-final'),('Round of 16','Round of 16'),('Qualifying round 2','Qualification round 2'),('Group stage','Group stage')]:
    assert parse({'round':value})==(expected,'explicit_native_round_fields')
assert parse({'round':{'name':'Quarterfinal'},'roundName':'Quarter-final'})[0]=='Quarter-final'
assert parse({'round':'Final','roundName':'Semi-final'})==(None,'conflicting_native_round_fields')
for value in (42,True,{},'unknown','Round of 15'):
    assert parse({'round':value})[0] is None
assert parse({'round':'Final','roundName':42})[0] is None
assert parse({})==(None,None)
q=json.loads((ROOT/'data/scores24-fixtures/badminton.json').read_text())
g=q['state']['data']['data'][0]
raw=copy.deepcopy(g['matches'][0])
raw.pop('round',None);raw.pop('roundName',None)
# Controlled consistent category to isolate round behavior.
raw['type']='singles'
raw['uniqueTournamentName']='Synthetic Open, MS'
for t in raw['teams']:t.pop('gender',None)
league=dict(g['league'],name='Synthetic Open, MS')
stamp='2026-11-16T00:00:00+07:00'
row=S['normalize'](dict(raw,round='Final'),league,'badminton',stamp)
assert row['round']=='Final'
assert row['fieldEvidence']['round']['sourceMatchId']==row['id']
assert row['fieldEvidence']['round']['checkedAt']==stamp
assert 'round' not in S['normalize'](raw,dict(league,round='Final'),'badminton',stamp)
bad=S['normalize'](dict(raw,round='Final',roundName='Semi-final'),league,'badminton',stamp)
assert 'round' not in bad and bad['roundBasis']=='conflicting_native_round_fields'
assert 'round' not in S['normalize'](dict(raw,round='Final',uniqueTournamentName='Synthetic Open, WS'),league,'badminton',stamp)
print('PASS: native Scores24 badminton round, source proof, missing fields and conflict quarantine')

# Match-level category tokens supplement only compatible source claims.
for code,g,d in [('MS','men','singles'),('WS','women','singles'),('MD','men','doubles'),('WD','women','doubles'),('XD','mixed','doubles')]:
    native=dict(raw,type=None,uniqueTournamentName='Synthetic Open',category=code)
    native.pop('gender',None);native.pop('discipline',None)
    result=S['normalize'](native,dict(league,name='Synthetic Open'),'badminton',stamp)
    assert (result['gender'],result['discipline'])==(g,d)
    assert result['categoryBasis']=='explicit_native_match_category'
base=dict(raw,type=None,uniqueTournamentName='Synthetic Open',category=None,gender='female',discipline='singles')
result=S['normalize'](base,dict(league,name='Synthetic Open'),'badminton',stamp)
assert (result['gender'],result['discipline'])==('women','singles')
result=S['normalize'](dict(base,category='MD'),dict(league,name='Synthetic Open'),'badminton',stamp)
assert not result['gender'] and not result['discipline'] and result['categoryBasis'].startswith('conflicting_native_')
result=S['normalize'](dict(base,gender=None,discipline=None,category=2),dict(league,name='Synthetic Open'),'badminton',stamp)
assert not result['gender'] and not result['discipline']
print('PASS: explicit native category tokens, five disciplines, conflicts and unknown numeric enum')
