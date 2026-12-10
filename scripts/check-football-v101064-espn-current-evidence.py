import copy
import datetime as dt
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
C=runpy.run_path(str(ROOT/'scripts/sports-context.py'))
D=runpy.run_path(str(ROOT/'scripts/football-v101062-native-odds-evidence.py'))
class Current(unittest.TestCase):
    def setUp(self):
        self.checked='2026-12-10T10:00:00Z'
        self.start='2026-12-10T13:00:00Z'
        self.source='https://www.espn.com/soccer/match/_/gameId/101'
        self.book=dict(provider=dict(name='Book'),moneyline={s:{'current':{'odds':p}} for s,p in [('home','+110'),('draw','+220'),('away','+200')]})
        self.comp=dict(id='101',date=self.start,timeValid=True,status=dict(type=dict(state='pre',completed=False,name='STATUS_SCHEDULED')),
            competitors=[dict(id='11',homeAway='home',team=dict(id='11',displayName='Alpha')),dict(id='22',homeAway='away',team=dict(id='22',displayName='Beta'))],odds=[self.book])
        self.event=dict(id='101',date=self.start,competitions=[self.comp])
    def row(self):
        return dict(id='espn-football-101',provider='ESPN',date='2026-12-10',status='scheduled',start=self.start,checkedAt=self.checked,
            kickoffConfirmed=True,a='Alpha',b='Beta',aId='11',bId='22',source=self.source,priceQuotes=C['espn_quotes'](self.comp,self.source,self.checked,'football'))
    def test_current(self):
        row=self.row()
        self.assertEqual(C['bind_espn_football_current'](row,self.event,self.comp),1)
        q=row['priceQuotes'][0]
        self.assertEqual(q['checkedAt'],self.checked)
        self.assertEqual(q['sourceMatchId'],'101')
        self.assertEqual(q['rowBinding']['start'],self.start)
        self.assertEqual(D['quote_status'](row,q,dt.datetime.fromisoformat(self.checked)),'verified_fresh')
    def test_historical_and_incomplete(self):
        for phase in ('close','open'):
            self.comp['odds']=[dict(provider=dict(name='Book'),moneyline={s:{phase:{'odds':'+200'}} for s in ('home','draw','away')})]
            row=self.row()
            self.assertEqual(C['bind_espn_football_current'](row,self.event,self.comp),0)
            self.assertEqual(row['priceQuotes'][0]['phase'],phase)
            self.assertNotIn('identityVerified',row['priceQuotes'][0])
        self.comp['odds']=[dict(provider=dict(name='Book'),moneyline={s:{'current':{'odds':'+200'}} for s in ('home','away')})]
        self.assertEqual(C['bind_espn_football_current'](self.row(),self.event,self.comp),0)
    def test_binding_and_conflict(self):
        for patch in ({'aId':'22'},{'kickoffConfirmed':False},{'source':'https://www.espn.com/'},{'status':'live'},{'checkedAt':self.start}):
            self.assertEqual(C['bind_espn_football_current'](dict(self.row(),**patch),self.event,self.comp),0)
        bad=copy.deepcopy(self.book);bad['moneyline']['draw']['current']['odds']='+300'
        self.comp['odds'].append(bad)
        self.assertEqual(C['bind_espn_football_current'](self.row(),self.event,self.comp),0)
        self.comp['odds']=[self.book]
        self.book['moneyline']['draw']['current']['stage']='live'
        self.assertEqual(C['bind_espn_football_current'](self.row(),self.event,self.comp),0)
if __name__=='__main__':unittest.main()
