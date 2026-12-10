import copy
import datetime as dt
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
G=runpy.run_path(str(ROOT/'scripts/check-football-v101068-goals-total-preview.py'))
Q=runpy.run_path(str(ROOT/'scripts/football-v101071-api-quota-gate.py'))
A=runpy.run_path(str(ROOT/'scripts/api-football-supplement.py'))
class Gate(unittest.TestCase):
    def setUp(self):
        g=G['Goals']();g.setUp()
        self.day,self.now,self.row=g.day,g.now,g.row
        self.board=dict(sport='football',date=self.day,connectionStatus='ok',errors=[],attemptedAt=self.now.isoformat(),matches=[self.row])
        qs=g.pair();archive=dict(sport='football',date=self.day,records=qs)
        G['P']['apply'](self.board,archive,self.day,self.now)
        old=self.row['goalsTotalQuote']
        for market,(field,choices) in Q['S']['FIELDS'].items():
            quote={**old,'prices':{k:1.9 for k in choices},'sourceSelectionIds':{k:str(i+1) for i,k in enumerate(choices)}}
            if market=='doubleChance':quote.pop('line');quote.pop('sourceMarketName')
            elif market=='handicap':quote.update(line=-0.25,sourceMarketName='asian handicap')
            self.row[field]=quote
        self.row.update(prices=[1.9,2.1],priceInfo=dict(market='match_winner',sides=[dict(price=1.9,bookmaker='bet365'),dict(price=2.1,bookmaker='bet365')],draw=3.5,drawBookmaker='bet365',sameBookmaker=True,identityVerified=True,period='match',stage='prematch',phase='source_display',provider='ESPN',checkedAt=old['checkedAt'],observationBasis='market_polled_at',rowBinding=old['dailyBinding']))
    def test_complete(self):
        old=copy.deepcopy(self.board)
        result=Q['decide'](self.board,self.day,self.now)
        self.assertTrue(result['skip'],result)
        self.assertEqual(result['eligible'],1)
        self.assertEqual(self.board,old)
    def test_gaps(self):
        for market,(field,_) in Q['S']['FIELDS'].items():
            board=copy.deepcopy(self.board)
            board['matches'][0].pop(field)
            result=Q['decide'](board,self.day,self.now)
            self.assertFalse(result['skip']);self.assertEqual(result['missing'][market],1)
        self.row['priceInfo'].pop('rowBinding')
        self.assertEqual(Q['decide'](self.board,self.day,self.now)['missing']['1x2'],1)
    def test_fail_open(self):
        for patch in ({'connectionStatus':'partial'},{'errors':['bad']},{'attemptedAt':(self.now-dt.timedelta(hours=2)).isoformat()},{'matches':[]},{'matches':[self.row,self.row]}):
            self.assertFalse(Q['decide']({**self.board,**patch},self.day,self.now)['skip'],patch)
        for patch in ({'status':'unconfirmed'},{'kickoffConfirmed':False},{'supplemental':True},{'sourceConflicts':True}):
            self.assertFalse(Q['decide']({**self.board,'matches':[{**self.row,**patch}]},self.day,self.now)['skip'],patch)
        self.assertFalse(Q['decide'](self.board,self.day,self.now+dt.timedelta(minutes=31))['skip'])
    def test_private(self):
        self.assertFalse(A['daily_quota_gate'](self.now,False)['skip'])
        ledger={}
        self.assertEqual(A['plan_slots'](ledger,self.now,False),1)
        self.assertEqual(A['plan_slots'](ledger,self.now+dt.timedelta(hours=1),False),0)
if __name__=='__main__':unittest.main()
