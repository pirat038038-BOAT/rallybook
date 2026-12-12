import copy
import datetime as dt
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/football-v10109-final-quality-validation.py'))
class Quality(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-10';self.now=dt.datetime.fromisoformat(self.day+'T12:00:00+07:00')
        self.row=dict(id='football-1',provider='ESPN',date=self.day,start=self.day+'T14:00:00+07:00',time='14:00',checkedAt=self.now.isoformat(),status='scheduled',a='Alpha',b='Beta',aId='11',bId='22',competition='League',country='Example',gender='men',standings=[dict(rank=1,points=6,played=2,wins=2,draws=0,losses=0),dict(rank=2,points=3,played=2,wins=1,draws=0,losses=1)])
    def audit(self,rows):
        board=dict(sport='football',date=self.day,matches=rows)
        old=copy.deepcopy(board)
        result=M['audit'](board,self.day,self.now)
        self.assertEqual(board,old)
        self.assertEqual(result['canonicalWrites'],0)
        return result
    def test_missing_not_invalid(self):
        r=self.audit([self.row])
        self.assertEqual(r['reviewRows'],0)
        self.assertEqual(r['missingByColumn']['priceX'],1)
        self.assertEqual(r['nonterminalFixtureFreshness'],{'within_hour':1})
    def test_identity_and_counts(self):
        r=self.audit([self.row,{**self.row,'aId':'22','date':'2026-12-11'},None])
        self.assertEqual(r['reviewRows'],3)
        self.assertEqual(r['issues']['duplicate_fixture_id'],2)
        self.assertEqual(r['issues']['invalid_ordered_team_ids'],1)
        self.assertEqual(r['issues']['wrong_fixture_date'],1)
    def test_stale_and_binding(self):
        row=copy.deepcopy(self.row)
        row['checkedAt']=(self.now-dt.timedelta(hours=2)).isoformat()
        row['standings'][0]['played']=3
        row['standings'][1]['views']={'overall':{'rank':3,'for':10,'against':7,'difference':2}}
        row['priceInfo']={'checkedAt':row['checkedAt'],'rowBinding':{'id':'other'}}
        row['goalsTotalQuote']={'checkedAt':row['checkedAt'],'prices':{'Over':1.9,'Under':2.0},'bookmaker':'Example','period':'match','stage':'prematch','line':2.5}
        r=self.audit([row])
        for code in ('standing_record_arithmeticA','standing_view_conflictB','standing_goal_arithmeticB','price_older_than_hour','price_binding_mismatch','goalsTotalQuote_older_than_hour'):
            self.assertIn(code,r['issues'])
        self.assertEqual(r['reviewRows'],1)
        self.assertEqual(r['nonterminalFixtureFreshness'],{'older_than_hour':1})
    def test_terminal_score(self):
        row={**self.row,'status':'completed','score':['1','1'],'winner':1}
        self.assertNotIn('score_winner_review',self.audit([row])['issues'])
        row['score']=['2','1'];row['winner']=2
        self.assertIn('score_winner_review',self.audit([row])['issues'])
if __name__=='__main__':unittest.main()
