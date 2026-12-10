import copy
import datetime as dt
import pathlib
import runpy
import tempfile
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
B=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
class Proof(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-10'
        self.now=dt.datetime.fromisoformat(self.day+'T12:00:00+07:00')
        self.row=dict(id='betapilive-football-example',provider='Betapilive',date=self.day,status='scheduled',
            start=self.day+'T20:00:00+07:00',a='Alpha FC',b='Beta FC',aId='11',bId='22',competition='Example League')
        self.source=dict(id='101',sport='soccer',home='Alpha FC',away='Beta FC',league='Example League',
            kickoff_utc=self.row['start'],in_play=False,group_status={'50':{'polled_at':self.day+'T11:30:00+07:00'}})
        self.quotes=[dict(fixture_id='101',group_id='50',group_name='Double Chance',label=k,n2=k,sel_id=str(i),
            phase='prematch',ts=self.day+'T11:00:00+07:00',odds_dec=v,suspended=False) for i,(k,v) in enumerate(zip(('1X','12','X2'),(1.4,1.5,1.6)),1)]
    def bound(self,source=None,row=None):
        s=source or self.source;r=row or self.row
        _,links,_=M['resolve_board']([s],[r],'football',{})
        return links.get('101')
    def proof(self,source=None,row=None,q=None):
        s=source or self.source;r=row or self.bound();q=q or self.quotes[0]
        record=M['market_row'](q,s,r,'football',self.now)
        if not record:return {}
        record['sourceMarketName']='double chance'
        return M['football_double_chance_identity'](s,r,q,record)
    def test_exact_and_reverse(self):
        r=self.bound()
        self.assertEqual(r['_movioddsMappingMode'],'exact')
        p=self.proof()
        self.assertIs(p['identityVerified'],True)
        self.assertFalse(p['sourceReversed'])
        self.assertEqual(p['dailyBinding']['aId'],'11')
        s=dict(self.source,home='Beta FC',away='Alpha FC')
        r=self.bound(s)
        self.assertTrue(self.proof(s,r)['sourceReversed'])
        record=M['market_row'](self.quotes[0],s,r,'football',self.now)
        self.assertEqual(record['selection'],'X2')
    def test_missing_or_conflicting_evidence(self):
        for patch in ({'aId':None},{'bId':'11'},{'kickoffConfirmed':False},{'sourceConflicts':True},{'start':self.day+'T20:00:30+07:00'},
                      {'_movioddsMappingMode':'reviewed_source_id'},{'_movioddsReversed':True},{'date':'2026-12-11'},{'status':'live'}):
            self.assertEqual(self.proof(row=dict(self.bound(),**patch)),{},patch)
        for patch in ({'fixture_id':None},{'sel_id':None},{'side':'H'},{'line':0.5},{'identityVerified':False}):
            self.assertEqual(self.proof(q=dict(self.quotes[0],**patch)),{},patch)
        self.assertEqual(self.proof(source=dict(self.source,group_status={})),{})
        self.assertEqual(M['resolve_board']([self.source,self.source],[self.row],'football',{})[1],{})
    def test_import_and_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=pathlib.Path(tmp)
            board=dict(sport='football',date=self.day,matches=[self.row])
            M['save'](d/'sports-daily/football'/(self.day+'.json.gz'),board)
            p=d/'odds-history/football'/(self.day+'.json.gz')
            M['import_board']({'matches':[dict(self.source,quotes=self.quotes)]},'football',self.now,d)
            records=M['read'](p,{})['records']
            self.assertEqual(len(records),3)
            self.assertTrue(all(q.get('identityVerified') is True for q in records))
            self.assertEqual(B['football_market_quotes']([self.row],records,self.now,strict_active_double_chance=True),{'doubleChance':1})
            M['import_board']({'matches':[dict(self.source,quotes=self.quotes)]},'football',self.now,d)
            self.assertEqual(M['read'](p,{})['records'],records)
if __name__=='__main__':unittest.main()
