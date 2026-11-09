import importlib.util, copy
from pathlib import Path
spec=importlib.util.spec_from_file_location('refresh',Path(__file__).with_name('refresh-set-details.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def record():return {'score':[[6,4],[3,6],[6,2]],'periods':{'0':{'matchPoints':[{'n':3},{'n':2}]},'1':{'aces':[{'n':1},{'n':0}]},'2':{'matchPoints':[{'n':0},{'n':2}]},'3':{'matchPoints':[{'n':3},{'n':0}]}}}
r=m.enrich_match_points(record());assert r['periods']['0']['matchPointsSaved']==[{'n':2},{'n':2}];assert r['periods']['1']['matchPointsSaved']==[{'n':0},{'n':0}];assert r['periods']['2']['matchPointsSaved']==[{'n':2},{'n':0}];assert r['periods']['3']['matchPointsSaved']==[{'n':0},{'n':2}]
a=record();a['score'][-1]=[3,2];assert m.enrich_match_points(a)==a
b=record();b['periods']['0'].pop('matchPoints');assert m.enrich_match_points(b)==b
c=record();c['periods']['0']['matchPoints'][0]['n']=5;m.enrich_match_points(c);assert c['periods']['1']['matchPointsSaved'][1] is None
print('Match points: opportunity orientation, closing conversion, actual sets, inferred zero from full totals and missing-data checks passed')
