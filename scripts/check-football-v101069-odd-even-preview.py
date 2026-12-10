import copy
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
G=runpy.run_path(str(ROOT/'scripts/check-football-v101068-goals-total-preview.py'))
M=G['M']
P=runpy.run_path(str(ROOT/'scripts/football-v101069-odd-even-preview.py'))
class Parity(unittest.TestCase):
    def setUp(self):
        g=G['Goals']();g.setUp()
        self.day,self.now,self.row,self.source=g.day,g.now,g.row,g.source
    def pair(self,reverse=False,**patch):
        source=dict(self.source)
        if reverse:source.update(home='Beta FC',away='Alpha FC')
        _,links,_=M['resolve_board']([source],[self.row],'football',{})
        row=links['101'];out=[]
        for i,side in enumerate(('Odd','Even'),1):
            q=dict(fixture_id='101',group_id='50',group_name='Total Goals Odd/Even',label=side,side=side,
                sel_id=str(i),phase='prematch',ts=self.day+'T11:00:00+07:00',odds_dec=1.9,suspended=False)
            q.update(patch)
            r=M['market_row'](q,source,row,'football',self.now)
            if r:
                r.update(M['football_odd_even_identity'](source,row,q,r))
                out.append(r)
        return out
    def preview(self,qs):
        board=dict(sport='football',date=self.day,matches=[self.row]);archive=dict(sport='football',date=self.day,records=qs)
        old=copy.deepcopy((board,archive))
        report=P['preview'](board,archive,self.day,self.now)
        self.assertEqual((board,archive),old)
        return report
    def test_pair(self):
        for rev in (False,True):
            qs=self.pair(rev)
            self.assertEqual([q['selection'] for q in qs],['Odd','Even'])
            self.assertTrue(all(q.get('identityVerified') is True and q.get('unit')=='goals' for q in qs))
            self.assertEqual(self.preview(qs)['verifiedFixtures'],1)
        self.assertEqual(self.preview(self.pair(group_name='Goals Odd/Even'))['verifiedFixtures'],1)
    def test_source_exclusions(self):
        for patch in ({'group_name':'Odd/Even'},{'group_name':'Total Points Odd/Even'},{'group_name':'Half Goals Odd/Even'},
            {'period':'half-1'},{'line':2.5},{'handicap':.5},{'fixture_id':None},{'side':'unknown'},{'n2':'unknown'}):
            self.assertEqual(self.preview(self.pair(**patch))['verifiedFixtures'],0,patch)
    def test_conflicts(self):
        for patch in ({'sourceParitySide':'Even'},{'sourceReversed':True},{'sourceMarketGroupId':'51'},
            {'sourceSelectionId':'2'},{'dailyBinding':None},{'sourceMatchId':'102'},{'identityVerified':False},
            {'checkedAt':self.day+'T10:59:59+07:00'},{'unit':'winner'},{'period':'half-1-inplay'}):
            qs=self.pair();qs[0].update(patch)
            self.assertEqual(self.preview(qs)['verifiedFixtures'],0,patch)
        qs=self.pair()
        self.assertEqual(self.preview(qs[:1])['verifiedFixtures'],0)
        self.assertEqual(self.preview(qs+[dict(qs[0],price=2.1)])['verifiedFixtures'],0)
    def test_reschedule(self):
        qs=self.pair();self.row['start']=self.day+'T21:00:00+07:00'
        self.assertEqual(self.preview(qs)['verifiedFixtures'],0)
if __name__=='__main__':unittest.main()
