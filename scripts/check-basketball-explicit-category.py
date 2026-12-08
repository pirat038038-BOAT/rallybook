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

 def test_ncaa_country(self):
  import datetime as dt
  feed='basketball/womens-college-basketball';slug=feed.split('/')[1]
  source='https://www.espn.com/'+slug+'/game/_/gameId/123'
  c={'provider':'ESPN','source':source,'teamIds':['10','11'],'feed':feed,'leagueSlug':slug,'seasonYear':2027,'tableKey':'ESPN|'+feed+'|2027'}
  r=row("NCAA Women's Basketball",provider='ESPN',id='espn-basketball-123',source=source,sourceContexts=[c],gender='women',country='',countryBasis='venue')
  import copy
  check=F['ncaa_league_country'];now=dt.datetime.fromisoformat('2026-12-08T13:00:00+00:00')
  for change in ({'country':'Canada'},{'gender':'men'},{'competition':'NBA'},{'sourceConflicts':[{}]},{'sourceContexts':[c,c]},{'sourceContexts':[{**c,'teamIds':['11','10']}]},{'sourceContexts':[{**c,'feed':'basketball/nba'}]},{'checkedAt':'2027-01-01T00:00:00Z'},{'fieldEvidence':{'country':{}}}):
   original={**r,**change};candidate=copy.deepcopy(original);self.assertFalse(check(candidate,now));self.assertEqual(candidate,original)
  self.assertTrue(check(r,now));self.assertEqual(r['country'],'United States');self.assertEqual(r['countryBasis'],'league')
  self.assertEqual(r['fieldEvidence']['country']['basis'],'reviewed_league_jurisdiction_not_venue')
  self.assertFalse(check(r,now))
 def test_retained_country_preview(self):
  import datetime as dt,gzip,json,copy
  from zoneinfo import ZoneInfo
  now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(ZoneInfo('Asia/Bangkok')).date()
  report=[]
  for offset in (-2,-1,0,1,2):
   day=(today+dt.timedelta(days=offset)).isoformat()
   p=ROOT/'dist/sports-daily/basketball'/(day+'.json.gz')
   if not p.exists():continue
   rows=json.loads(gzip.decompress(p.read_bytes()))['matches'];before=sum(bool(r.get('country')) for r in rows);count=0
   for original in rows:
    r=copy.deepcopy(original);changed=F['ncaa_league_country'](r,now);count+=int(changed)
    self.assertEqual({k:v for k,v in r.items() if k not in ('country','countryBasis','fieldEvidence')},{k:v for k,v in original.items() if k not in ('country','countryBasis','fieldEvidence')})
    if not changed:self.assertEqual(r,original)
   report.append({'date':day,'rows':len(rows),'before':before,'proposed':before+count,'additional':count})
  print('BASKETBALL_NCAA_COUNTRY_PREVIEW '+json.dumps(report),flush=True)
if __name__=='__main__':unittest.main(verbosity=2)
