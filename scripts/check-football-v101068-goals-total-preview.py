import copy
import datetime as dt
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
M=runpy.run_path(str(ROOT/'scripts/free-odds-supplement.py'))
P=runpy.run_path(str(ROOT/'scripts/football-v101068-goals-total-preview.py'))
class Goals(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-10';self.now=dt.datetime.fromisoformat(self.day+'T12:00:00+07:00')
        self.row=dict(id='fixture',provider='Betapilive',date=self.day,status='scheduled',start=self.day+'T20:00:00+07:00',
            a='Alpha FC',b='Beta FC',aId='11',bId='22',competition='Example League')
        self.source=dict(id='101',sport='soccer',home='Alpha FC',away='Beta FC',league='Example League',
            kickoff_utc=self.row['start'],in_play=False,group_status={'50':{'polled_at':self.day+'T11:30:00+07:00'}})
    def pair(self,line=2.25,reverse=False,split=False):
        source=dict(self.source)
        if reverse:source.update(home='Beta FC',away='Alpha FC')
        _,links,_=M['resolve_board']([source],[self.row],'football',{})
        row=links['101'];out=[]
        for i,side in enumerate(('Over','Under'),1):
            q=dict(fixture_id='101',group_id='50',group_name='Goal Line',side=side,label=side,
                line='2,2.5' if split else line,handicap=line,sel_id=str(i),phase='prematch',
                ts=self.day+'T11:00:00+07:00',odds_dec=1.9,suspended=False)
            r=M['market_row'](q,source,row,'football',self.now)
            self.assertIsNotNone(r)
            proof=M['football_total_identity'](source,row,q,r)
            self.assertTrue(proof)
            r.update(proof);out.append(r)
        return out
    def preview(self,qs):
        board=dict(sport='football',date=self.day,matches=[self.row]);archive=dict(sport='football',date=self.day,records=qs)
        old=copy.deepcopy((board,archive))
        report=P['preview'](board,archive,self.day,self.now)
        self.assertEqual((board,archive),old)
        return report
    def test_lines(self):
        for line in (0,.5,1,1.5,2,2.25,2.5,2.75,3,3.5,4.25):
            for rev in (False,True):
                qs=self.pair(line,rev)
                self.assertEqual([q['selection'] for q in qs],['Over','Under'])
                self.assertTrue(all(q['line']==line for q in qs))
                self.assertEqual(self.preview(qs)['verifiedFixtures'],1)
        self.assertEqual(self.preview(self.pair(split=True))['verifiedLines'],1)
        self.assertEqual(self.preview(self.pair(2)+self.pair(2.5))['verifiedLines'],2)
    def test_bad_pair(self):
        for patch in ({'sourceTotalLine':3},{'sourceTotalSide':'Under'},{'sourceReversed':True},{'sourceMarketGroupId':'51'},
            {'sourceSelectionId':'2'},{'dailyBinding':None},{'sourceMatchId':'102'},{'identityVerified':False},
            {'checkedAt':self.day+'T10:59:59+07:00'},{'line':2.3},{'sourceMarketName':'team total'},{'period':'half-1-inplay'}):
            qs=self.pair();qs[0].update(patch)
            self.assertEqual(self.preview(qs)['verifiedFixtures'],0,patch)
        qs=self.pair()
        self.assertEqual(self.preview(qs[:1])['verifiedFixtures'],0)
        self.assertEqual(self.preview(qs+[dict(qs[0],price=2.1)])['verifiedFixtures'],0)
    def test_source_exclusions(self):
        _,links,_=M['resolve_board']([self.source],[self.row],'football',{})
        row=links['101']
        q=dict(fixture_id='101',group_id='50',group_name='Goal Line',side='Over',label='Over',
                line=2.25,handicap=2.25,sel_id='1',phase='prematch',ts=self.day+'T11:00:00+07:00',odds_dec=1.9)
        r=M['market_row'](q,self.source,row,'football',self.now)
        self.assertTrue(M['football_total_identity'](self.source,row,q,r))
        for patch in ({'group_name':'team total'},{'period':'half-1'},{'fixture_id':None},{'line':'2,2.5','handicap':2.5},{'label':'Under'}):
            self.assertEqual(M['football_total_identity'](self.source,row,dict(q,**patch),r),{},patch)
    def test_reschedule(self):
        qs=self.pair();self.row['start']=self.day+'T21:00:00+07:00'
        self.assertEqual(self.preview(qs)['verifiedFixtures'],0)
if __name__=='__main__':unittest.main()
