"""Offline checks for basketball winner market recovery, no network calls."""
import runpy
import unittest
from pathlib import Path

P=runpy.run_path(str(Path(__file__).with_name('scores24-markets.py')))
STAMP='2026-12-16T10:00:00Z'
CTX={'provider':'Scores24','source':'https://scores24.live/en/basketball/m-example','providerMatchId':'game-1','sourceTeamIds':['1','2'],'teamIds':['1','2']}
ROW={'id':'match-1','status':'scheduled','start':'2026-12-16T11:00:00Z','date':'2026-12-16'}

def selection(side,price,book=None,**fields):
    return {'name':side,'value':price,**({'bookmaker':{'name':book}} if book else {}),**fields}

def raw(markets):
    return {'id':'game-1','slug':'example','sport_slug':'basketball','markets':markets}

def resolve(markets,row=ROW,ctx=CTX):
    return P['resolve_batch']([raw(markets)],'basketball',['example'],{'example':[(row,ctx)]},STAMP)[0][2:]

class Tests(unittest.TestCase):
    def test_unique_named_pair(self):
        markets=[selection('w1',1.8,'Book A'),selection('w2',2.1,'Book A'),selection('w1',1.9,'Book B')]
        q,check=resolve(markets)
        self.assertEqual(check['priceGapReason'],'named_same_bookmaker_pair')
        self.assertEqual([s['price'] for s in q['sides']],[1.8,2.1])
        self.assertIs(q['sameBookmaker'],True)
        q,_=resolve(markets,ctx={**CTX,'teamIds':['2','1']})
        self.assertEqual([s['price'] for s in q['sides']],[2.1,1.8])
        for extra in (selection('w2',2.0,'Book B'),selection('w1',1.7,'Book A'),selection('w1',1.7)):
            q,check=resolve(markets+[extra])
            self.assertIsNone(q)
            self.assertEqual(check['priceGapReason'],'conflicting_winner_selections')

    def test_market_scope(self):
        for fields in ({'period':'quarter1'},{'phase':'opening'},{'observationBasis':'last_price_change'},{'identityVerified':False},{'sourceConflicts':True}):
            q,check=resolve([selection('w1',1.8,'A',**fields),selection('w2',2.1,'A')])
            self.assertIsNone(q,fields)
            self.assertNotEqual(check['priceGapReason'],'named_same_bookmaker_pair')
        live=[selection('w1',1.8,'A',phase='live'),selection('w2',2.1,'A',phase='live')]
        self.assertEqual(resolve(live)[1]['status'],'stage_mismatch')
        live_row={**ROW,'status':'live','start':'2026-12-16T09:00:00Z'}
        self.assertTrue(resolve(live,live_row)[0]['inPlay'])
        self.assertIsNone(resolve([live[0],selection('w2',2.1,'A')],live_row)[0])
        self.assertIsNone(resolve(live,{**live_row,'start':'2026-12-16T10:30:00Z'})[0])

    def test_bookmaker_and_diagnostics(self):
        q,check=resolve([selection('w1',1.8),selection('w2',2.1)])
        self.assertEqual(q['bookmakerStatus'],'not_disclosed')
        self.assertEqual(check['priceGapReason'],'bookmaker_not_disclosed')
        q,check=resolve([selection('w1',1.8,bookmaker={'name':'A','id':1}),selection('w2',2.1,bookmaker={'name':'A','id':2})])
        self.assertIs(q['sameBookmaker'],False)
        self.assertEqual(check['priceGapReason'],'different_bookmakers')
        self.assertEqual(resolve([])[1]['priceGapReason'],'no_markets')
        self.assertEqual(resolve([selection('w1',1.8,'A')])[1]['priceGapReason'],'missing_winner_side')
        self.assertEqual(resolve([selection('w1',1.8,'A'),selection('w2',1,'A')])[1]['priceGapReason'],'invalid_winner_price')

if __name__=='__main__':
    unittest.main()
