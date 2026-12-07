"""Offline SQLite ranking/history foundation: synthetic self-test only.

No collector, CLI import, network, trial retention, or public export.
Future licensed integration must establish storage rights, private persistent
storage, retention and deletion policy before using these primitives.
"""
import datetime as dt,json,pathlib,runpy,sqlite3,tempfile
from contextlib import closing
S=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-sportradar-schema.py')))
DDL="""
CREATE TABLE IF NOT EXISTS ranking_period (
 discipline TEXT NOT NULL CHECK(discipline IN ('MS','WS','MD','WD','XD')),
 year INTEGER NOT NULL, week INTEGER NOT NULL CHECK(week BETWEEN 1 AND 53),
 type_id INTEGER NOT NULL, ranking_name TEXT NOT NULL, gender TEXT NOT NULL,
 observed_at TEXT NOT NULL, PRIMARY KEY(discipline,year,week));
CREATE TABLE IF NOT EXISTS ranked_identity (
 discipline TEXT NOT NULL, year INTEGER NOT NULL, week INTEGER NOT NULL,
 provider_id TEXT NOT NULL, rank INTEGER NOT NULL CHECK(rank>0),
 points INTEGER NOT NULL CHECK(points>=0), name TEXT NOT NULL,
 abbreviation TEXT, country TEXT, country_code TEXT, birth_date TEXT,
 PRIMARY KEY(discipline,year,week,provider_id),
 FOREIGN KEY(discipline,year,week) REFERENCES ranking_period(discipline,year,week) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS ranked_member (
 discipline TEXT NOT NULL, year INTEGER NOT NULL, week INTEGER NOT NULL,
 pair_id TEXT NOT NULL, member_id TEXT NOT NULL CHECK(pair_id<>member_id),
 name TEXT NOT NULL, abbreviation TEXT, country TEXT, country_code TEXT, birth_date TEXT,
 PRIMARY KEY(discipline,year,week,pair_id,member_id),
 FOREIGN KEY(discipline,year,week,pair_id) REFERENCES ranked_identity(discipline,year,week,provider_id) ON DELETE CASCADE);
"""
def initialize(conn):
 conn.execute('PRAGMA foreign_keys=ON')
 conn.executescript(DDL)

def identity_values(c,discipline):
 return (c['sportradarId'],c['name'],c['abbreviation'],c['country'],c['countryCode'],c['birthDate'] if discipline in ('MS','WS') else None)

def snapshot_rows(g):
 rows=[];members=[]
 for r in g['rows']:
  c=r['competitor'];ident,name,ab,country,cc,birth=identity_values(c,g['discipline'])
  rows.append((ident,r['rank'],r['points'],name,ab,country,cc,birth))
  if c['membershipVerified']:
   for m in c['members']:
    members.append((ident,*identity_values(m,'MS')))
 return sorted(rows),sorted(members)

def store(conn,payload,observed_at,*,synthetic=False):
 """Synthetic fixture path only. Refuse any ordinary provider data import.
 No production enable flag. A separate licensed adapter review is required.
 Repeated identical periods are idempotent, divergent versions fail atomically.
 """
 if synthetic is not True:raise PermissionError('Production persistence not implemented')
 if not isinstance(observed_at,dt.datetime) or observed_at.tzinfo is None:raise ValueError('Offset-aware observation required')
 doc=S['normalize_rankings'](payload)
 if doc['unrecognizedGroups'] or not doc['groups']:raise ValueError('Unknown or empty ranking scope')
 stamp=observed_at.astimezone(dt.timezone.utc).isoformat()
 # Validate before writing; publication date is intentionally not inferred.
 for g in doc['groups']:
  if not g['rows']:raise ValueError('Empty group is not a snapshot')
  iso=observed_at.astimezone(dt.timezone.utc).date().isocalendar()
  if (g['year'],g['week'])>(iso.year,iso.week):raise ValueError('Future ranking period')
 with conn:
  conn.execute('BEGIN IMMEDIATE')
  inserted=0
  for g in doc['groups']:
   key=(g['discipline'],g['year'],g['week'])
   meta=(g['rankingTypeId'],g['rankingName'],g['gender'])
   rows,members=snapshot_rows(g)
   prev=conn.execute('SELECT type_id,ranking_name,gender FROM ranking_period WHERE discipline=? AND year=? AND week=?',key).fetchone()
   if prev is not None:
    old=conn.execute('SELECT provider_id,rank,points,name,abbreviation,country,country_code,birth_date FROM ranked_identity WHERE discipline=? AND year=? AND week=? ORDER BY provider_id',key).fetchall()
    old_m=conn.execute('SELECT pair_id,member_id,name,abbreviation,country,country_code,birth_date FROM ranked_member WHERE discipline=? AND year=? AND week=? ORDER BY pair_id,member_id',key).fetchall()
    if prev!=meta or old!=rows or old_m!=members:raise ValueError('Conflicting ranking period; no overwrite')
    continue
   conn.execute('INSERT INTO ranking_period VALUES(?,?,?,?,?,?,?)',(*key,*meta,stamp))
   conn.executemany('INSERT INTO ranked_identity VALUES(?,?,?,?,?,?,?,?,?,?,?)',[(*key,*row) for row in rows])
   conn.executemany('INSERT INTO ranked_member VALUES(?,?,?,?,?,?,?,?,?,?)',[(*key,*row) for row in members])
   inserted+=1
 return inserted

def history(conn,discipline,provider_id):
 if discipline not in S['CATEGORIES'].values():raise ValueError('Invalid discipline')
 S['identifier'](provider_id)
 return [{'year':y,'week':w,'rank':r,'points':p,'observedAt':a,'publishedDate':None} for y,w,r,p,a in conn.execute(
 'SELECT i.year,i.week,i.rank,i.points,g.observed_at FROM ranked_identity i JOIN ranking_period g USING(discipline,year,week) WHERE i.discipline=? AND i.provider_id=? ORDER BY i.year,i.week',(discipline,provider_id))]

def coverage(conn):
 return [{'discipline':d,'year':y,'week':w,'rows':n,'verifiedPairs':pairs} for d,y,w,n,pairs in conn.execute("""
 SELECT g.discipline,g.year,g.week,COUNT(i.provider_id),
 (SELECT COUNT(*) FROM (SELECT pair_id FROM ranked_member m WHERE m.discipline=g.discipline AND m.year=g.year AND m.week=g.week GROUP BY pair_id HAVING COUNT(*)=2))
 FROM ranking_period g JOIN ranked_identity i USING(discipline,year,week)
 GROUP BY g.discipline,g.year,g.week ORDER BY g.year,g.week,g.discipline
 """)]

def profile_candidates(conn,year,week,top=100):
 """Read-only, exact-week profile gap inventory for offline planning.
 Ranking observations already contain many profile fields; never buy a
 duplicate profile request just because an athlete appears in another
 category. Missing optional fields are not guaranteed to be available.
 Only documented profile fields and pair membership can create jobs.
 """
 S['integer'](year,1,9999);S['integer'](week,1,53)
 dt.date.fromisocalendar(year,week,1)
 S['integer'](top,1,1800)
 fields=('abbreviation','country','countryCode','birthDate')
 seen={}
 def add(ident,kind,rank,discipline,values,selected,members=None):
  item=seen.setdefault(ident,{'kinds':set(),'ranks':[],'disciplines':set(),'selected':False,'values':{k:set() for k in fields},'members':set()})
  item['kinds'].add(kind);item['ranks'].append(rank);item['disciplines'].add(discipline)
  item['selected']|=selected
  for k,v in zip(fields,values):
   if v is not None:item['values'][k].add(v)
  if members:item['members'].add(tuple(sorted(members)))
 # All observations in this exact week can fill gaps for selected top-N
 # identities; rank scope only controls which identities become candidates.
 for disc,ident,rank,ab,country,cc,birth in conn.execute(
  'SELECT discipline,provider_id,rank,abbreviation,country,country_code,birth_date FROM ranked_identity WHERE year=? AND week=?',(year,week)):
  pair=disc in ('MD','WD','XD')
  members=()
  if pair:
   members=conn.execute('SELECT member_id,abbreviation,country,country_code,birth_date FROM ranked_member WHERE discipline=? AND year=? AND week=? AND pair_id=?',(disc,year,week,ident)).fetchall()
  add(ident,'pair' if pair else 'player',rank,disc,(ab,country,cc,None if pair else birth),rank<=top,[m[0] for m in members] if len(members)==2 else None)
  for member_id,mab,mc,mcc,mbirth in members:
   add(member_id,'player',rank,disc,(mab,mc,mcc,mbirth),rank<=top)
 jobs=[];conflicts=[];complete=0
 for ident,item in sorted(seen.items()):
  if not item['selected']:continue
  if len(item['kinds'])!=1:
   conflicts.append({'resource':ident,'reason':'player_pair_identity_collision'})
   continue
  kind=next(iter(item['kinds']))
  applicable=fields if kind=='player' else fields[:-1]
  if any(len(item['values'][k])>1 for k in applicable) or len(item['members'])>1:
   conflicts.append({'resource':ident,'reason':'conflicting_profile_observation'})
   continue
  missing=[k for k in applicable if not item['values'][k]]
  if kind=='pair' and not item['members']:missing.append('members')
  if not missing:
   complete+=1
   continue
  jobs.append({'module':kind+'_profile','resource':ident,'rankPriority':min(item['ranks']),'disciplines':sorted(item['disciplines']),'missingFields':missing})
 jobs.sort(key=lambda j:(j['rankPriority'], -len(j['missingFields']),j['resource']))
 return {'year':year,'week':week,'top':top,'jobs':jobs,'complete':complete,'conflicts':conflicts,'selectedIdentities':complete+len(jobs)+len(conflicts),'scope':'offline_gap_inventory_not_api_availability'}

def self_test():
 def person(n):
  return {'id':f'sr:competitor:{n}','name':f'Synthetic {n}','date_of_birth':'2000-01-01'}
 def group(g,k,n,week=48,rank=1):
  p=person(n)
  if k=='doubles':p['players']=[person(n+100),person(n+200)]
  return {'name':f'bwf_{g}_{k}_world_ranking','gender':g,'type_id':n,'year':2026,'week':week,'competitor_rankings':[{'rank':rank,'points':100,'competitor':p}]}
 gs=[group(g,k,i+1) for i,(g,k) in enumerate(S['CATEGORIES'])]
 now=dt.datetime(2026,12,7,3,tzinfo=dt.timezone.utc)
 with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(pathlib.Path(tmp)/'synthetic.sqlite')) as conn:
  initialize(conn)
  try:store(conn,{'rankings':gs},now)
  except PermissionError:pass
  else:raise AssertionError('Unauthorized import')
  assert store(conn,{'rankings':gs},now,synthetic=True)==5
  assert store(conn,{'rankings':gs},now,synthetic=True)==0
  assert len(coverage(conn))==5 and sum(r['verifiedPairs'] for r in coverage(conn))==3
  assert conn.execute("SELECT birth_date FROM ranked_identity WHERE discipline='XD'").fetchone()==(None,)
  assert conn.execute("SELECT COUNT(*) FROM ranked_member").fetchone()==(6,)
  new=group('men','singles',1,49,2)
  conflict=group('women','singles',2,48,9)
  try:store(conn,{'rankings':[new,conflict]},now,synthetic=True)
  except ValueError:pass
  else:raise AssertionError('Conflict overwritten')
  assert len(history(conn,'MS','sr:competitor:1'))==1
  assert store(conn,{'rankings':[new]},now,synthetic=True)==1
  h=history(conn,'MS','sr:competitor:1')
  assert [r['rank'] for r in h]==[1,2] and all(r['publishedDate'] is None for r in h)
  assert not history(conn,'WS','sr:competitor:1')
  assert not history(conn,'XD','sr:competitor:105')
  with conn:conn.execute("DELETE FROM ranking_period WHERE discipline='XD'")
  assert conn.execute("SELECT COUNT(*) FROM ranked_member").fetchone()==(4,)
 # Dedicated fixture: one individual appears in singles and two pairs.
 # A missing abbreviation in singles is already supplied by a pair member.
 def rich(n):
  return dict(person(n),abbreviation='SYN',country='Test',country_code='TST')
 def gap_group(g,k,n,p,rank=1):
  r=group(g,k,n)
  r['competitor_rankings']=[{'rank':rank,'points':100,'competitor':p}]
  return r
 single=rich(1);single.pop('abbreviation')
 pair=rich(8);pair.pop('date_of_birth');pair['players']=[rich(1),person(9)]
 other=rich(10);other.pop('date_of_birth');other['players']=[rich(1),person(9)]
 with closing(sqlite3.connect(':memory:')) as conn:
  initialize(conn)
  store(conn,{'rankings':[gap_group('men','singles',1,single),gap_group('men','doubles',8,pair),gap_group('mixed','doubles',10,other)]},now,synthetic=True)
  gaps=profile_candidates(conn,2026,48)
  assert gaps['selectedIdentities']==4 and gaps['complete']==3
  assert len(gaps['jobs'])==1 and gaps['jobs'][0]['resource']=='sr:competitor:9'
  assert gaps['jobs'][0]['module']=='player_profile'
  assert gaps['jobs'][0]['missingFields']==['abbreviation','country','countryCode']
  assert gaps['jobs'][0]['disciplines']==['MD','XD']
  assert not profile_candidates(conn,2026,47)['jobs']
  # An exact same-week conflicting observation must not be auto-merged.
  bad=rich(1);bad['country']='Other'
  store(conn,{'rankings':[gap_group('women','singles',2,bad)]},now,synthetic=True)
  gaps=profile_candidates(conn,2026,48)
  assert gaps['conflicts']==[{'resource':'sr:competitor:1','reason':'conflicting_profile_observation'}]
  assert len(gaps['jobs'])==1
 print('PASS: synthetic ranking storage, atomic conflicts, exact-week deduplicated profile gaps and existing-field reuse')
if __name__=='__main__':self_test()
