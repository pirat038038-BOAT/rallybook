import copy
import pathlib
import runpy
import unittest

ROOT=pathlib.Path(__file__).resolve().parent
N=runpy.run_path(str(ROOT/'football-native-context.py'))
S=runpy.run_path(str(ROOT/'football-native-context-stage.py'))
URL='https://www.espn.com/soccer/match/_/gameId/123'
KEY='ESPN|soccer/eng.1|2026'
CTX=dict(provider='ESPN',teamIds=['1','2'],leagueName='English Premier League',leagueSlug='eng.1',seasonYear=2026,feed='soccer/eng.1',tableKey=KEY,source=URL)
ROW=dict(id='espn-football-123',provider='ESPN',aId='1',bId='2',start='2026-12-12T12:00:00Z',status='completed',score=[1,0],winner=1,tableKeys=[KEY],source=URL,prices=[1.5,3.0])
def observation(**kwargs):return {**copy.deepcopy(ROW),'sourceContexts':[copy.deepcopy(CTX)],**kwargs}

class ContextTests(unittest.TestCase):
    def test_projection(self):
        r=copy.deepcopy(ROW)
        self.assertTrue(N['project'](r,observation()))
        self.assertEqual(r['sourceContexts'],[CTX])
        self.assertEqual(r['prices'],ROW['prices'])
        self.assertFalse(N['project'](r,observation()))
    def test_duplicate_scope(self):
        self.assertEqual(len(N['native_contexts'](observation(sourceContexts=[CTX,copy.deepcopy(CTX)]))),1)
    def test_no_alias_or_inferred_season(self):
        for change in ({'id':'espn-football-124'},{'aId':'2','bId':'1'},{'score':[2,0]},{'provider':'Other'},{'start':'2026-12-12T13:00:00Z'}):
            self.assertFalse(N['project'](copy.deepcopy(ROW),observation(**change)))
        for change in ({'seasonYear':None},{'source':'https://www.espn.com/'},{'tableEligible':False},{'teamIds':['2','1']},{'feed':'soccer/all'}):
            self.assertFalse(N['project'](copy.deepcopy(ROW),observation(sourceContexts=[{**CTX,**change}])))
    def test_stage(self):
        a={'sport':'football','matches':[copy.deepcopy(ROW)]}
        result,r=S['recover'](a,[('raw',observation())])
        self.assertEqual(r['recovered'],1)
        self.assertEqual(result['matches'][0]['sourceContexts'],[CTX])
        self.assertEqual(r['networkRequests'],0)
        self.assertEqual(r['canonicalWrites'],0)
        self.assertEqual(a['matches'],[ROW])
        self.assertEqual(S['recover'](result,[('raw',observation())])[1]['recovered'],0)
    def test_disputed(self):
        a={'sport':'football','matches':[copy.deepcopy(ROW)]}
        _,r=S['recover'](a,[('raw',observation()),('other',observation(score=[2,0]))])
        self.assertEqual(r['recovered'],0)
        self.assertEqual(r['conflicting'],1)
        _,r=S['recover'](a,[('raw',observation(sourceContexts=[]))])
        self.assertEqual(r['unavailable'],1)
        _,r=S['recover']({'sport':'football','matches':[ROW,ROW]},[('raw',observation())])
        self.assertEqual(r['recovered'],0)
    def test_context_key_conflict(self):
        self.assertFalse(N['project']({**ROW,'tableKeys':['ESPN|soccer/eng.w.1|2026']},observation()))
        self.assertFalse(N['project'](copy.deepcopy(ROW),observation(sourceContexts=[CTX,{**CTX,'tableEligible':False}])))

if __name__=='__main__':unittest.main()
