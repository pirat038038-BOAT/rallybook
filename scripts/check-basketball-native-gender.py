"""Offline regression for native Scores24 basketball scope evidence."""
import copy
import json
import runpy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
S=runpy.run_path(str(ROOT/'scripts/scores24-sports.py'))
g=S['basketball_native_gender']
assert g({}, {'name':'SLB'}, [{},{}])==('','native_gender_unreported')
assert g({}, {'name':"Women's League"}, [{},{}])[0]=='women'
assert g({}, {'name':'League'}, [{'gender':'male'},{'gender':'men'}])[0]=='men'
assert g({'gender':'female'}, {'name':'League'}, [{},{}])[0]=='women'
assert g({'gender':'women'}, {'name':'Men League'}, [{},{}])[1].startswith('conflicting_')
assert g({}, {'name':'League'}, [{'gender':'male'},{'gender':'female'}])[1].startswith('conflicting_')
assert g({}, {'name':'League'}, [{'gender':1},{'gender':1}])[0]==''
assert g({}, {'name':'League'}, [{'gender':'male'},{}])[0]==''
q=json.loads((ROOT/'data/scores24-fixtures/basketball.json').read_text())
group=q['state']['data']['data'][0]
raw=copy.deepcopy(group['matches'][0])
baseline=S['normalize'](raw,group['league'],'basketball','2026-11-17T00:00:00+07:00')
assert baseline['gender']=='' and baseline['genderBasis']=='native_gender_unreported'
raw['teams'][0]['gender']='male';raw['teams'][1]['gender']='male'
verified=S['normalize'](raw,group['league'],'basketball','2026-11-17T00:00:00+07:00')
assert verified['gender']=='men' and verified['fieldEvidence']['gender']['sourceMatchId']==verified['id']
assert verified['halfScores']==baseline['halfScores'] and verified['fieldEvidence']['halfScores']==baseline['fieldEvidence']['halfScores']
raw['teams'][1]['gender']='female'
conflict=S['normalize'](raw,group['league'],'basketball','2026-11-17T00:00:00+07:00')
assert conflict['gender']=='' and 'native_gender_conflict' in conflict['sourceConflicts']
print('PASS basketball gender scope evidence and conflict quarantine')
