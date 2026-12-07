"""Offline Sportradar Badminton v2 ranking/profile adapter.

Public documentation only; no real provider records in this module.
Pure transformations for synthetic tests and future authorized production
integration. No network, files, API key, publication, or BWF identity binding.
"""
import datetime as dt,re

SOURCE='Sportradar'
CATEGORIES={
 ('men','singles'):'MS',('women','singles'):'WS',
 ('men','doubles'):'MD',('women','doubles'):'WD',('mixed','doubles'):'XD'
}
PROFILE_FIELDS=('id','name','abbreviation','country','country_code','date_of_birth')

def obj(value):
 if not isinstance(value,dict):raise ValueError('Expected object')
 return value

def seq(value):
 if not isinstance(value,list):raise ValueError('Expected list')
 return value

def text(value,required=False):
 if value is None and not required:return None
 if not isinstance(value,str) or not value.strip() or len(value)>1024:raise ValueError('Invalid text')
 return value.strip()

def integer(value,minimum,maximum=None):
 if type(value) is not int or value<minimum or (maximum is not None and value>maximum):raise ValueError('Invalid integer')
 return value

def identifier(value,kind='competitor'):
 if not isinstance(value,str) or not re.fullmatch(r'sr:'+kind+r':[1-9][0-9]*',value):raise ValueError('Invalid provider identifier')
 return value

def date(value):
 if value is None:return None
 if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):raise ValueError('Invalid date')
 return dt.date.fromisoformat(value).isoformat()

def identity(raw):
 r=obj(raw)
 return {
  'sportradarId':identifier(r.get('id')),
  'name':text(r.get('name'),True),
  'abbreviation':text(r.get('abbreviation')),
  'country':text(r.get('country')),
  'countryCode':text(r.get('country_code')),
  'birthDate':date(r.get('date_of_birth')),
  # Provider identifiers must never be converted to BWF member IDs.
  'bwfId':None
 }

def competitor(raw,discipline=None):
 r=obj(raw);out=identity(r);members=None
 if r.get('players') is not None:
  # Expected JSON list; also accept an explicit player-list wrapper.
  p=r['players'];p=p.get('player') if isinstance(p,dict) else p
  members=[identity(v) for v in seq(p)]
  ids=[v['sportradarId'] for v in members]
  if len(ids)!=len(set(ids)):raise ValueError('Duplicate member ID')
  if any(i==out['sportradarId'] for i in ids) and len(ids)>1:raise ValueError('Pair/member identity collision')
  if len(ids)>2:raise ValueError('Unsupported member list')
 if discipline in ('MD','WD','XD') and members and len(members)!=2:raise ValueError('Invalid doubles membership')
 if discipline in ('MS','WS') and members and len(members)!=1:raise ValueError('Invalid singles membership')
 out['members']=members
 out['membershipVerified']=bool(discipline in ('MD','WD','XD') and members and len(members)==2)
 # Pair date_of_birth is never treated as a member's birth date.
 return out

def category(name,gender):
 tokens=set(name.lower().split('_'))
 if not {'bwf','world','ranking'}.issubset(tokens) or tokens&{'men','women','mixed'}!={gender}:return None
 kind='singles' if 'singles' in tokens and 'doubles' not in tokens else 'doubles' if 'doubles' in tokens and 'singles' not in tokens else None
 return CATEGORIES.get((gender,kind))

def normalize_rankings(payload):
 groups={};unknown=0
 for raw in seq(obj(payload).get('rankings')):
  g=obj(raw)
  name=text(g.get('name'),True);gender=text(g.get('gender'),True)
  d=category(name,gender)
  if not d:
   unknown+=1
   continue
  year=integer(g.get('year'),1,9999);week=integer(g.get('week'),1,53)
  dt.date.fromisocalendar(year,week,1)
  type_id=integer(g.get('type_id'),1)
  key=(d,year,week)
  if key in groups:raise ValueError('Ambiguous repeated ranking group')
  ids=set();rows=[]
  for item in seq(g.get('competitor_rankings')):
   r=obj(item);c=competitor(r.get('competitor'),d)
   if c['sportradarId'] in ids:raise ValueError('Duplicate ranked competitor')
   ids.add(c['sportradarId'])
   rows.append({'rank':integer(r.get('rank'),1),'points':integer(r.get('points'),0),'competitor':c})
  groups[key]={'discipline':d,'rankingName':name,'rankingTypeId':type_id,'gender':gender,'year':year,'week':week,'publishedDate':None,'rows':sorted(rows,key=lambda r:(r['rank'],r['competitor']['sportradarId']))}
 coverage={d:[] for d in CATEGORIES.values()}
 for (d,y,w),g in sorted(groups.items()):
  coverage[d].append({'year':y,'week':w,'rows':len(g['rows'])})
 complete_periods=[]
 for y,w in sorted({(y,w) for d,y,w in groups}):
  if all(groups.get((d,y,w),{}).get('rows') for d in CATEGORIES.values()):complete_periods.append({'year':y,'week':w})
 return {'schema':1,'provider':SOURCE,'scope':'normalized_not_publication_approved','groups':[groups[k] for k in sorted(groups)],'categoryCoverage':coverage,'completeCategoryPeriods':complete_periods,'unrecognizedGroups':unknown}

def normalize_profile(payload,expected_id):
 p=obj(payload);expected_id=identifier(expected_id)
 c=competitor(p.get('competitor'))
 if c['sportradarId']!=expected_id:raise ValueError('Profile ID mismatch')
 sport=p.get('sport')
 if sport is not None:
  sport=obj(sport)
  if sport.get('id')!='sr:sport:31':raise ValueError('Unexpected sport')
  sport={'id':sport['id'],'name':text(sport.get('name'))}
 cat=p.get('category')
 if cat is not None:
  cat=obj(cat)
  cat={'id':identifier(cat.get('id'),'category'),'name':text(cat.get('name')),'countryCode':text(cat.get('country_code'))}
 return {'schema':1,'provider':SOURCE,'scope':'normalized_not_publication_approved','competitor':c,'sport':sport,'category':cat}

def self_test():
 # Synthetic objects, not copied names, IDs, or values from real athletes.
 def person(n):return {'id':f'sr:competitor:{n}','name':f'Synthetic {n}','abbreviation':'SYN','country':'Test','country_code':'TST','date_of_birth':'2000-01-01'}
 def group(g,k,n):
  p=person(n)
  if k=='doubles':
   p.pop('date_of_birth');p['players']=[person(n+100),person(n+200)]
  return {'name':f'bwf_{g}_{k}_world_ranking','gender':g,'type_id':n,'year':2026,'week':49,'competitor_rankings':[{'rank':1,'points':100,'competitor':p}]}
 gs=[group(g,k,i+1) for i,(g,k) in enumerate(CATEGORIES)]
 result=normalize_rankings({'rankings':gs})
 assert len(result['groups'])==5 and result['completeCategoryPeriods']==[{'year':2026,'week':49}]
 assert all(g['publishedDate'] is None for g in result['groups'])
 assert all(r['competitor']['bwfId'] is None for g in result['groups'] for r in g['rows'])
 pair=next(g['rows'][0]['competitor'] for g in result['groups'] if g['discipline']=='XD')
 assert pair['membershipVerified'] and len(pair['members'])==2 and pair['birthDate'] is None
 mixed=normalize_rankings({'rankings':gs[:-1]+[dict(gs[-1],week=48)]})
 assert not mixed['completeCategoryPeriods']
 partial=normalize_rankings({'rankings':gs[:-1]+[dict(gs[-1],competitor_rankings=[])]})
 assert not partial['completeCategoryPeriods']
 unknown=normalize_rankings({'rankings':[dict(gs[0],name='other_ranking')]})
 assert unknown['unrecognizedGroups']==1 and not unknown['groups']
 profile=normalize_profile({'competitor':person(1),'sport':{'id':'sr:sport:31','name':'Badminton'},'category':{'id':'sr:category:1','name':'Synthetic'}},'sr:competitor:1')
 assert profile['competitor']['birthDate']=='2000-01-01' and profile['competitor']['members'] is None
 for bad in (
  {'rankings':gs+[gs[0]]},
  {'rankings':[dict(gs[0],week=True)]},
  {'rankings':[dict(gs[0],year=2025,week=53)]},
  {'rankings':[dict(gs[0],competitor_rankings=gs[0]['competitor_rankings']*2)]},
  {'rankings':[dict(gs[0],competitor_rankings=[{'rank':0,'points':1,'competitor':person(1)}])]},
  {'rankings':[dict(gs[-1],competitor_rankings=[{'rank':1,'points':1,'competitor':dict(person(1),players=[person(2),person(2)])}])]}
 ):
  try:normalize_rankings(bad)
  except ValueError:pass
  else:raise AssertionError('Invalid ranking data accepted')
 try:normalize_profile({'competitor':person(1)},'sr:competitor:2')
 except ValueError:pass
 else:raise AssertionError('Incorrect profile ID accepted')
 print('PASS: normalized ranking/profile fields, five categories, week alignment, distinct IDs, missing values and offline-only synthetic data')

if __name__=='__main__':self_test()
