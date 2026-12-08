"""Offline tests using fictional CBBD payloads; never call provider."""
import datetime as dt,pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/review-cbbd-basketball.py'))
DAY='2026-12-08'
ROW={'date':DAY,'competition':'NCAA Men','gender':'men','country':'USA','a':'Alpha University','b':'Beta College','start':'2026-12-08T12:00:00Z','status':'completed','score':['80','70'],'periodScores':[[],[]]}
G={'id':1,'season':2027,'startDate':ROW['start'],'startTimeTbd':False,'homeTeam':'Alpha University','awayTeam':'Beta College','homeTeamId':11,'awayTeamId':22,'status':'final','homePoints':80,'awayPoints':70,'homeWinner':True,'awayWinner':False,'homePeriodPoints':[40,40],'awayPeriodPoints':[30,40]}
R={'teamId':11,'team':'Alpha University','season':2027,'games':10,'wins':7,'losses':3}
class Probe(unittest.TestCase):
 def test_records(self):
  result=M['record_review']([R],[ROW],DAY)
  self.assertEqual(result['missingRecordSides'],2)
  self.assertEqual(result['uniqueNameReviewCandidates'],1)
  self.assertEqual(M['record_review']([R,R],[ROW],DAY)['uniqueNameReviewCandidates'],0)
  self.assertEqual(M['record_review']([R,{**R,'teamId':12}],[ROW],DAY)['ambiguousNames'],1)
  self.assertEqual(M['record_review']([{**R,'wins':9}],[ROW],DAY)['uniqueNameReviewCandidates'],0)
  self.assertEqual(M['record_review']([R],[{**ROW,'gender':'women'}],DAY)['eligibleFixtures'],0)
  self.assertEqual(M['record_review']([R],[{**ROW,'standings':[{'wins':7,'losses':3},None]}],DAY)['missingRecordSides'],1)
 def test_games(self):
  review=M['game_review']
  self.assertEqual(review([G],[ROW],DAY)['uniqueExactReviewCandidates'],1)
  self.assertEqual(review([G],[{**ROW,'a':ROW['b'],'b':ROW['a'],'score':['70','80']}],DAY)['uniqueExactReviewCandidates'],1)
  for patch in ({'homeWinner':False},{'startTimeTbd':True},{'homePeriodPoints':[39,40]},{'season':2026},{'homeTeamId':22},{'startDate':'2026-12-08T12:01:00Z'}):
   self.assertEqual(review([{**G,**patch}],[ROW],DAY)['uniqueExactReviewCandidates'],0,patch)
  self.assertEqual(review([G,G],[ROW],DAY)['uniqueExactReviewCandidates'],0)
  self.assertEqual(review([G,{**G,'id':2}],[ROW],DAY)['ambiguousCandidates'],1)
  self.assertEqual(review([G],[{**ROW,'score':['81','70']}],DAY)['uniqueExactReviewCandidates'],0)
  self.assertEqual(review([G],[{**ROW,'periodScores':[['40','40'],['30','40']]}],DAY)['missingPeriodSides'],0)
  self.assertEqual(review([G],[{**ROW,'sourceConflicts':True}],DAY)['eligibleFinals'],0)
 def test_local_demand(self):
  self.assertEqual(M['record_review']([],[ROW],DAY)['missingRecordSides'],2)
  self.assertEqual(M['record_review']([R],[{**ROW,'standings':[{'wins':7,'losses':3,'draws':1},None]}],DAY)['missingRecordSides'],2)
  self.assertEqual(M['record_review']([],[{**ROW,'competition':'NCAA Men’s Basketball'}],DAY)['eligibleFixtures'],1)
  for p in ([['40'],['30']],[['40','40'],['30','39']],[['40','40'],['30']],[[True,79],[30,40]]):
   result=M['game_review']([G],[{**ROW,'periodScores':p}],DAY)
   self.assertEqual(result['missingPeriodSides'],2,p)
   self.assertEqual(result['uniqueExactReviewCandidates'],1,p)
  self.assertEqual(M['game_review']([],[{**ROW,'periodScores':[['40','40'],['30','40']],'periodScoreConflict':True}],DAY)['missingPeriodSides'],2)
 def test_season(self):
  self.assertEqual(M['season_for'](dt.date(2026,6,30)),2026)
  self.assertEqual(M['season_for'](dt.date(2026,7,1)),2027)
if __name__=='__main__':unittest.main(verbosity=2)
