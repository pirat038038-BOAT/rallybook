import pathlib,runpy,copy
ROOT=pathlib.Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'))
m={'id':'100','slug':'a-b','teams':[{'id':1,'name':'A','gender':'male'},{'id':2,'name':'B','gender':'M'}],'matchDate':'2026-12-09T10:00:00Z','status':{'name':'not started'}}
league={'name':'League','slug':'league','country':{'name':'Finland'}}
def parse(x=m,l=league,sport='volleyball'):
    return S['normalize'](x,l,sport,'2026-12-08T13:00:00Z')
row=parse()
assert row['gender']=='men' and row['fieldEvidence']['gender']['sourceTeamIds']==['1','2']
assert row['fieldEvidence']['gender']['sourceMatchId']=='scores24-volleyball-100'
for values in (('female','F'),('women','female')):
    x=copy.deepcopy(m)
    for t,v in zip(x['teams'],values):t['gender']=v
    assert parse(x)['gender']=='women'
for values in (('male','female'),('male',None),(None,None),('unknown','unknown'),(True,True)):
    x=copy.deepcopy(m)
    for t,v in zip(x['teams'],values):t['gender']=v
    assert parse(x)['gender']==''
x=copy.deepcopy(m);x['teams'][0]['name']='A (W)'
assert parse(x)['gender']==''
assert S['volleyball_native_gender'](m['teams'],'League Mixed') is None
assert parse(m,dict(league,name='League Women'))['gender']=='women'
# Basketball now has its own independent explicit native gender parser.
basketball=parse(m,league,'basketball')
assert basketball['gender']=='men'
assert basketball['fieldEvidence']['gender']['sourceMatchId']=='scores24-basketball-100'
assert basketball['fieldEvidence']['gender']['basis']=='explicit_native_gender_fields'
x=copy.deepcopy(m)
for t in x['teams']:t.pop('gender',None)
assert parse(x,league,'basketball')['gender']==''
print('PASS native volleyball gender, conflicts, unknown fields and other-sport isolation')
