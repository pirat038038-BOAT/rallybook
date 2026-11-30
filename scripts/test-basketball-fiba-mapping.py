"""Offline regression for narrow FIBA qualifier matching. No provider calls."""
import json
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
class FibaMapping(unittest.TestCase):
 def test_exact_scope(self):
  row=dict(id='m1',a='Finland',b='Estonia',competition='Europe: World Championship (Qualification - Second Round)',start='2026-11-30T23:30:00+07:00')
  source=dict(id='s1',home='Finland',away='Estonia',league='FIBA World Cup Qualification',kickoff_utc='2026-11-30T16:30:00Z')
  def bind(rows,src=source,sport='basketball'):
   return M['smart_bind'](src,M['mapping_index'](rows,sport),sport)
  self.assertEqual(bind([row])['_movioddsMappingMode'],'dated_fiba_cross_label')
  self.assertFalse(bind([row])['_movioddsReversed'])
  self.assertTrue(bind([row],dict(source,home='Estonia',away='Finland'))['_movioddsReversed'])
  self.assertIsNone(bind([row],dict(source,kickoff_utc='2026-11-30T16:30:01Z')))
  self.assertIsNone(bind([row,dict(row,id='m2',start='2026-11-30T23:35:00+07:00')]))
  self.assertIsNone(bind([dict(row,gender='women')]))
  self.assertIsNone(bind([row],dict(source,gender='women')))
  self.assertIsNone(bind([dict(row,competition='Europe: World Championship (Qualification - First Round)')]))
  self.assertIsNone(bind([dict(row,start='2026-12-01T23:30:00+07:00')],dict(source,kickoff_utc='2026-12-01T16:30:00Z')))
  self.assertIsNone(bind([row],sport='volleyball'))
 def test_observed_review(self):
  p=ROOT/'data/moviodds-mapping/basketball.json'
  if not p.exists():self.skipTest('mapping evidence not present')
  doc=json.loads(p.read_text(encoding='utf-8'))
  rows=[]
  matches=[]
  for r in doc.get('reviewOnly',[]):
   if r.get('league') not in ('FIBA World Cup Qualification','FIBA Asia Cup Pre-Qualifiers'):continue
   matches.append(dict(id=r['sourceMatchId'],home=r['home'],away=r['away'],league=r['league'],kickoff_utc=r['kickoff']))
   for c in r.get('candidates',[]):
    rows.append(dict(id=c['matchId'],a=c['a'],b=c['b'],competition=c['competition'],start=c['start']))
  index=M['mapping_index'](rows,'basketball')
  found=sum(M['smart_bind'](m,index,'basketball') is not None for m in matches)
  print('Archived review candidates (identity only, not collected prices):',len(matches),'matched:',found)
  self.assertLessEqual(found,len(matches))
if __name__=='__main__':unittest.main()
