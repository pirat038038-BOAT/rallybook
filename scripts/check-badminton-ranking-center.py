import datetime as dt,gzip,json,pathlib,runpy,tempfile
B=runpy.run_path(str(pathlib.Path(__file__).with_name('build-badminton-ranking-center.py')))
base=dict(discipline='MS',bwfId='1',participantKey='',source='https://example.invalid/fixture',name='Test',country='THA')
rows=[dict(base,publishedDate='2026-10-27',rank=30,points=100),dict(base,publishedDate='2026-11-17',rank=20,points=200),dict(base,publishedDate='2026-11-24',rank=10,points=300),dict(base,bwfId='2',publishedDate='2026-11-24',rank=15,points=250),dict(base,publishedDate='2026-12-01',rank=1,points=999)]
with tempfile.TemporaryDirectory() as d:
 out=pathlib.Path(d);index=B['build'](rows,out,dt.date(2026,11,30))
 assert len(index['categories'])==5 and index['categories']['WS']['latest'] is None
 assert index['categories']['MS']['latest']=='2026-11-24'
 doc=json.loads(gzip.decompress((out/'MS/2026-11-24.json.gz').read_bytes()))
 assert doc['previousDate']=='2026-11-17' and doc['monthlyDate']=='2026-10-27'
 assert doc['rows'][0]['weekChange']==10 and doc['rows'][0]['monthPoints']==200
 assert doc['rows'][1]['weekChange'] is None
 assert not (out/'MS/2026-12-01.json.gz').exists()
 assert json.loads((out/'index.json').read_text())==index
print('PASS: ranking center category, date, movement and future cutoff')
