"""Offline regression for the exception slot reservation and gain reporting."""
import ast,pathlib
p=pathlib.Path(__file__).with_name('refresh-wikidata-tennis-physical.py')
tree=ast.parse(p.read_text())
names={'prioritize_tour','exception_batch_report'}
ns={}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),str(p),'exec'),ns)
choose=ns['prioritize_tour']; report=ns['exception_batch_report']
jobs=[(str(i),{},'men') for i in range(24)]
attempts={'23':1}
gaps={str(i):['heightCm','weightKg'] for i in range(24)}
exceptions={str(i):{'dropout':i==22,'types':['men-singles']} for i in range(16,24)}
priority=lambda j:(j[0] in attempts,int(j[0]))
got=choose(jobs,priority,gaps,attempts,exceptions)
assert len(got)==15 and len({j[0] for j in got})==15
assert got[0][0]=='22'
assert sum(j[0] in exceptions for j in got)==5
assert all(j[0]!='23' for j in got)
assert choose(jobs,priority,gaps,attempts,{})==sorted(jobs,key=priority)[:15]
assert choose(jobs,priority,{},attempts,exceptions)==sorted(jobs,key=priority)[:15]
r=report(got,exceptions,gaps,None)
assert r['selectedProfiles']==5 and r['newlyAvailableFields'] is None
after={**gaps,'22':['weightKg']}
r=report(got,exceptions,gaps,after,{'22':{'heightCm':{'value':180}}})
assert r['newlyAvailableFields']=={'heightCm':1,'weightKg':0}
assert r['acceptedMeasurementProfiles']==1
assert r['byDiscipline']['men-singles']['selectedProfiles']==5
assert r['byDiscipline']['women-singles']['selectedProfiles']==0
print('Wikidata exception reservation and validated gains fixtures passed')
