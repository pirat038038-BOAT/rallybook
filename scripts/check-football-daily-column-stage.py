import copy
import datetime as dt
import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-daily-column-stage.py')))
NOW=dt.datetime(2026,12,14,5,tzinfo=dt.timezone.utc)
ROW=dict(id='espn-football-123',provider='ESPN',aId='1',bId='2',a='Club A',b='Club B',date='2026-12-14',time='22:00',start='2026-12-14T15:00:00Z',competition='Test League',status='scheduled',checkedAt='2026-12-14T04:00:00Z',source='https://www.espn.com/soccer/match/_/gameId/123',kickoffConfirmed=True,prices=[None,None],score=[None,None])
def stage(peers,rows=None):
    return M['stage'](dict(sport='football',date=ROW['date'],matches=copy.deepcopy(rows if rows is not None else [ROW])),peers,NOW)
class Tests(unittest.TestCase):
    def test_fill(self):
        p={**ROW,'country':'England','countryBasis':'league','round':'Round 10'}
        out,r=stage([p])
        a=out['matches'][0]
        self.assertEqual(a['country'],'England')
        self.assertEqual(a['round'],'Round 10')
        self.assertEqual(a['discipline'],'teams')
        self.assertEqual(a['score'],ROW['score'])
        self.assertEqual(a['prices'],ROW['prices'])
        self.assertEqual(r['fields']['country']['filled'],1)
        self.assertEqual(r['fields']['round']['after'],1)
        self.assertEqual(a['fieldEvidence']['country']['sourceMatchId'],ROW['id'])
        self.assertEqual(stage([p],out['matches'])[1]['fields']['country']['filled'],0)
    def test_conflicts(self):
        p={**ROW,'country':'England','countryBasis':'league'}
        _,r=stage([p,{**p,'country':'France'}])
        self.assertEqual(r['fields']['country']['conflicting'],1)
        self.assertEqual(r['fields']['country']['filled'],0)
        self.assertEqual(stage([{**ROW,'round':'Final','roundConflict':True}])[1]['fields']['round']['filled'],0)
    def test_identity(self):
        p={**ROW,'country':'England','countryBasis':'league'}
        for change in ({'aId':'2','bId':'1'},{'id':'espn-football-124'},{'checkedAt':'2026-12-15T00:00:00Z'},{'start':'2026-12-14T16:00:00Z'},{'provider':'Scores24'}):
            self.assertEqual(stage([{**p,**change}])[1]['fields']['country']['filled'],0)
    def test_protect(self):
        p={**ROW,'country':'England','countryBasis':'league'}
        a={**ROW,'country':'France','countryBasis':'league'}
        self.assertEqual(stage([p],[a])[0]['matches'][0]['country'],'France')
        self.assertEqual(stage([p],[ROW,ROW])[1]['eligible'],0)
        self.assertEqual(stage([p],[{**ROW,'supplemental':True}])[1]['eligible'],0)
    def test_empty(self):
        self.assertEqual(stage([],[])[1]['fields']['round']['eligible'],0)
if __name__=='__main__':unittest.main()
