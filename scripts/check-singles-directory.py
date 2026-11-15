import datetime as dt,gzip,json,pathlib,runpy
R=pathlib.Path(__file__).resolve().parents[1];D=R/'dist';M=runpy.run_path(str(R/'scripts/build-singles-directory.py'))
assert M['movement'](5,10,True)['delta']==5
assert M['movement'](10,5,True)['delta']==-5
assert M['movement'](5,5,True)['kind']=='same'
assert M['movement'](5,None,True)['kind']=='new'
assert M['movement'](None,5,True)['kind']=='out'
assert M['movement'](5,10,False)['delta'] is None
for g in ['men','women']:
 data=json.loads(gzip.decompress((D/'singles-data'/(g+'.json.gz')).read_bytes()));current=json.loads(gzip.decompress((D/'daily/rankings'/(data['rankDate']+'-'+g+'-singles.json.gz')).read_bytes()));previous=json.loads(gzip.decompress((D/'daily/rankings'/(data['previousDate']+'-'+g+'-singles.json.gz')).read_bytes()));assert (dt.date.fromisoformat(data['rankDate'])-dt.date.fromisoformat(data['previousDate'])).days==7
 assert len({p['id'] for p in data['players']})==len(data['players'])==data['total'];last=0;unranked=False
 for p in data['players']:
  r=current['players'].get(p['url']);old=previous['players'].get(p['url']);assert p['rank']==(r['rank'] if r else None);assert p['movement']==M['movement'](p['rank'],old['rank'] if old else None,True)
  if p['rank'] is None:unranked=True
  else:assert not unranked and p['rank']>=last;last=p['rank']
  assert p['hand'] in [None,'left','right']
  if p['stats']:assert p['stats']['played']==p['stats']['wins']+p['stats']['losses']
  if p['photo']:assert (D/p['photo']).is_file()
 print(g,data['total'],'directory identities and weekly rank deltas verified')
