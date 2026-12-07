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
  if (g['year'],g['week'])>(observed_at.date().isocalendar().year,observed_at.date().isocalendar().week):raise ValueError('Future ranking period')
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
 print('PASS: synthetic SQLite ranking history, distinct pair members, idempotence, atomic conflict rollback and cascading deletion')
if __name__=='__main__':self_test()
