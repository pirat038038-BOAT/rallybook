"""Verify every annual detail reference and recompute its outcome totals."""
import gzip,json,pathlib,runpy
D=pathlib.Path(__file__).resolve().parents[1]/'dist';M=runpy.run_path(str(D.parent/'scripts/build-careers.py'));ident=M['ident'];totals=M['totals'];primary={}
for file in (D/'daily/dates').glob('*.gz'):
 doc=json.loads(gzip.decompress(file.read_bytes()))
 for row in doc['matches']:
  sides=[]
  for key in row[3:5]:
   p=doc['players'][key];sides.append({ident(m['url']) for m in p.get('members',[p]) if m.get('url')})
  primary[row[0]]=(doc['date'],row[10],row[5],row[6],row[7],sides)
checked=0
for detailfile in (D/'careers/details').glob('*/*.gz'):
 year=detailfile.parent.name;details=json.loads(gzip.decompress(detailfile.read_bytes()));annual={}
 for pid,entries in details.items():
  prefix=pid[:2]
  if prefix not in annual:annual[prefix]=json.loads(gzip.decompress((D/'careers'/year/(prefix+'.json.gz')).read_bytes()))
  groups={g['event']+':'+g['discipline']+':'+g['gender']:g for g in annual[prefix][pid]}
  for key,refs in entries.items():
   records=[]
   for ref in refs:
    if isinstance(ref,list):
     day,discipline,status,winner,score,sides=primary[ref[0]];assert day==ref[1] and discipline==groups[key]['discipline'],ref
     own=[i for i,s in enumerate(sides) if pid in s];assert len(own)==1,(pid,ref)
     played=status in ['completed','retired','live'] or bool(score) and status not in ['scheduled','cancelled','postponed','walkover']
     records.append({'status':status,'winner':None if winner not in [1,2] else winner==own[0]+1,'played':played})
    else:
     assert ref['source'].startswith('https://');records.append(ref)
    checked+=1
   for k,v in totals(records).items():assert groups[key][k]==v,(pid,key,k,groups[key][k],v)
print('All match references, selected-person membership and source-based win/loss totals verified:',checked)
