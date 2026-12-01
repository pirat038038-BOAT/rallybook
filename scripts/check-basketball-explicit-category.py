"""Offline explicit basketball category evidence tests."""
import pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
def row(category,**kw):
 return dict({'id':'betapilive-basketball-123','provider':'Betapilive','competition':category,'source':'https://betapilive.com/basketball/match/example','checkedAt':'2026-12-01T01:50:00Z','aId':'10','bId':'11','gender':''},**kw)
class CategoryTest(unittest.TestCase):
 def test_exact(self):
  for name,gender in [('WNCAA','women'),('WNBA','women'),('NBA','men'),('NCAAM','men'),("Women's NCAA Basketball",'women'),("Israel Championship. Women",'women'),("Men's Cup",'men')]:
   r=row(name);self.assertTrue(F['explicit_category'](r),name);self.assertEqual(r['gender'],gender)
   self.assertEqual(r['fieldEvidence']['gender']['category'],name)
   self.assertFalse(F['explicit_category'](r))
 def test_unknown(self):
  for name in ['National Collegiate Athletic Association (NCAA)','NBA. G-League. Preliminary Round','Cup','Men and Women','Mixed Women','WNC AA Qualifiers']:
   r=row(name);self.assertFalse(F['explicit_category'](r),name);self.assertEqual(r['gender'],'')
  for kw in [{'sourceConflicts':[{}]},{'gender':'mixed'},{'id':'beta-football-x'},{'checkedAt':'bad'},{'source':'http://example.com'}]:
   self.assertFalse(F['explicit_category'](row('WNCAA',**kw)))
 def test_feed(self):
  ctx={'provider':'ESPN','teamIds':['10','11'],'feed':'basketball/womens-college-basketball'}
  r=row('NCAA',provider='ESPN',id='espn-basketball-123',sourceContexts=[ctx])
  self.assertTrue(F['explicit_category'](r));self.assertEqual(r['gender'],'women')
  self.assertEqual(r['fieldEvidence']['gender']['basis'],'explicit_source_feed')
  for bad in [dict(ctx,teamIds=['11','10']),dict(ctx,feed='basketball/all')]:
   self.assertFalse(F['explicit_category'](row('NCAA',provider='ESPN',sourceContexts=[bad])))
  self.assertFalse(F['explicit_category'](row('NBA',provider='ESPN',sourceContexts=[ctx])))
if __name__=='__main__':unittest.main(verbosity=2)
