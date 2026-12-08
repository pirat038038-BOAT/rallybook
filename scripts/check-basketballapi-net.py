"""Offline schema and coverage tests; no API requests."""
import pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/review-basketballapi-net.py'))
DAY='2026-12-08'
ROW={'date':DAY,'competition':'Example League','a':'Alpha','b':'Beta','start':'2026-12-08T12:00:00Z','status':'completed','score':['80','70'],'winner':1,'periodScores':[[],[]]}
G={'id':'gm_A1','competition':{'id':'cp_A1','name':'Example League'},'season':{'id':'ss_A1'},'home':{'id':'tm_A1','name':'Alpha'},'away':{'id':'tm_B1','name':'Beta'},'tip_off':ROW['start'],'status':'final','home_score':80,'away_score':70,'periods':{'home':[20,20,20,20],'away':[15,15,20,20]}}
class Review(unittest.TestCase):
 def test_candidates(self):
  review=M['review']
  self.assertEqual(review([G],[ROW],DAY)['completePeriodReviewCandidates'],1)
  self.assertEqual(review([G],[{**ROW,'a':'Beta','b':'Alpha','score':['70','80'],'winner':2}],DAY)['completePeriodReviewCandidates'],1)
  self.assertEqual(review([G,G],[ROW],DAY)['exactFinalReviewCandidates'],0)
  self.assertEqual(review([G,{**G,'id':'gm_A2'}],[ROW],DAY)['ambiguousCandidates'],1)
  self.assertEqual(review([G],[ROW,ROW],DAY)['ambiguousCandidates'],2)
  self.assertEqual(review([{**G,'home_score':81}],[ROW],DAY)['scoreMismatch'],1)
  self.assertEqual(review([{**G,'periods':None}],[ROW],DAY)['exactFinalReviewCandidates'],1)
  self.assertEqual(review([{**G,'periods':{'home':[20,20,20],'away':[15,15,20]}}],[ROW],DAY)['completePeriodReviewCandidates'],0)
  self.assertEqual(review([G],[{**ROW,'sourceConflicts':True}],DAY)['missingPeriodFixtures'],0)
  self.assertEqual(review([G],[{**ROW,'periodScores':[['40','40'],['35','35']]}],DAY)['missingPeriodFixtures'],0)
 def test_response(self):
  parse=M['parse']
  self.assertEqual(parse({'data':[G],'meta':{'plan':'Free key','next_page':2}}),([G],'ok',True))
  self.assertEqual(parse({'data':G,'meta':{'plan':'Free key'}},'gm_A1'),([G],'ok',False))
  self.assertEqual(parse({'data':G,'meta':{'plan':'Free key'}},'gm_A2')[1],'invalid_response')
  self.assertEqual(parse({'data':[G],'meta':{'plan':'Complete'}})[1],'plan_not_verified_free')
  self.assertEqual(parse({'data':[G]*51,'meta':{'plan':'Free key'}})[1],'invalid_response')
if __name__=='__main__':unittest.main(verbosity=2)
