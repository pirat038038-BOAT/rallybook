"""Regression tests for the archive evidence merger, without network calls."""
import ast,pathlib,re
root=pathlib.Path(__file__).resolve().parents[1]
tree=ast.parse((root/'scripts/build-sports-details.py').read_text())
node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='badminton_game_evidence')
scope={'re':re}
exec(compile(ast.Module(body=[node],type_ignores=[]),str(root),'exec'),scope)
merge=scope[node.name]
a={'aKey':'A','status':'completed','periodScores':[[21,22],[15,20]]}
b={'aKey':'B','status':'completed','periodScores':[['15','20'],['21','22']]}
assert merge([a,b],a)['periodScores']==a['periodScores']
assert merge([a,dict(b,periodScores=[[15],[21]])],a)['periodScores']==a['periodScores']
assert merge([a,dict(b,periodScores=[[16,20],[21,22]])],a)['periodScoreConflict']
assert merge([a,dict(b,statusDetail='Retired')],a)['statusDetail']=='Retired'
assert merge([a,dict(b,status='scheduled',periodScores=[[16,20],[21,22]])],a)['periodScores']==a['periodScores']
assert merge([dict(a,periodScores=[[True,22],[15,20]])],a)=={}
assert merge([a,dict(b,periodScoreConflict=True)],a)['periodScoreConflict']
print('PASS: badminton archive evidence reconciliation')
