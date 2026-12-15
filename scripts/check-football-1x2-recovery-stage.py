import datetime as dt
import pathlib
import runpy
import unittest
import copy
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-1x2-recovery-stage.py')))
NOW=dt.datetime(2026,12,14,5,tzinfo=dt.timezone.utc)
DAY='2026-12-14'
ROW=dict(id='espn-football-123',provider='ESPN',date=DAY,start='2026-12-14T15:00:00Z',aId='1',bId='2',a='Club A',b='Club B',status='scheduled',source='https://www.espn.com/soccer/match/_/gameId/123',prices=[None,None],score=[None,None])
def quotes(stamp='2026-12-14T04:30:00Z'):
    return [dict(matchId=ROW['id'],provider='ESPN',sourceMatchId='123',source=ROW['source'],a=ROW['a'],b=ROW['b'],dailyBinding={k:ROW[k] for k in ('id','provider','aId','bId','start')},identityVerified=True,market='1x2',period='match',unit='winner',selection=k,price=p,bookmaker='Example',checkedAt=stamp,phase='current',stage='prematch',observationBasis='market_polled_at') for k,p in zip(('A','X','B'),(1.8,3.2,4.1))]
def stage(q,rows=None):
    doc=dict(sport='football',date=DAY,matches=copy.deepcopy(rows if rows is not None else [ROW]))
    return M['stage'](doc,dict(sport='football',date=DAY,records=q),DAY,NOW)
class Tests(unittest.TestCase):
    def test_complete(self):
        out,r=stage(quotes())
        self.assertEqual(r['filled'],1)
        self.assertEqual(r['freshFilled'],1)
        self.assertEqual(r['after']['freshComplete'],1)
        self.assertEqual(out['matches'][0]['prices'],[1.8,4.1])
        self.assertEqual(out['matches'][0]['priceInfo']['draw'],3.2)
        self.assertEqual(out['matches'][0]['score'],ROW['score'])
        self.assertEqual(r['canonicalWrites'],0)
        self.assertEqual(stage(quotes(),out['matches'])[1]['filled'],0)
    def test_retained(self):
        _,r=stage(quotes('2026-12-13T22:00:00Z'))
        self.assertEqual(r['retainedFilled'],1)
        self.assertEqual(r['after']['freshComplete'],0)
        self.assertEqual(r['after']['retainedComplete'],1)
    def test_partial_conflict(self):
        self.assertEqual(stage(quotes()[:2])[1]['filled'],0)
        q=quotes();q.append({**q[0],'price':1.9})
        self.assertEqual(stage(q)[1]['conflictingGroups'],1)
        self.assertEqual(stage(q)[1]['filled'],0)
    def test_book_time_identity(self):
        for k,v in [('bookmaker','Different'),('checkedAt','2026-12-14T04:31:00Z'),('dailyBinding',{}),('sourceMatchId','999'),('phase','opening')]:
            q=quotes();q[2][k]=v
            self.assertEqual(stage(q)[1]['filled'],0)
    def test_protect(self):
        r={**ROW,'prices':[2.0,None]}
        self.assertEqual(stage(quotes(),[r])[0]['matches'][0],r)
        self.assertEqual(stage(quotes(),[ROW,ROW])[1]['filled'],0)
        self.assertEqual(stage(quotes('2026-12-12T04:30:00Z'))[1]['filled'],0)
    def test_bound_cross_provider(self):
        for provider,source,basis in [('MoviOdds','https://moviodds.com/odds?sport=soccer','market_polled_at'),('API-Football','https://www.api-football.com/','provider_snapshot_update')]:
            q=[{**v,'provider':provider,'source':source,'observationBasis':basis,'sourceMatchId':'456','phase':'source_display','sourceIdentityBasis':'unique_exact_league_team_kickoff','sourceReversed':False,'sourceMarketGroupId':'40','sourceSelectionId':str(i+1)} for i,v in enumerate(quotes())]
            _,r=stage(q)
            self.assertEqual(r['filled'],1)
            self.assertEqual(r['filledByProvider'],{provider:1})
            self.assertEqual(r['crossProviderLegsAccepted'],3)
            for change in ({'identityVerified':False},{'dailyBinding':{}},{'checkedAt':'2026-12-14T02:30:00Z'},{'phase':'opening'},{'sourceMatchId':'789'},{'sourceMarketGroupId':'99'}):
                altered=copy.deepcopy(q);altered[2].update(change)
                self.assertEqual(stage(altered)[1]['filled'],0)
            if provider=='MoviOdds':
                bad=copy.deepcopy(q);bad[2]['sourceSelectionId']=bad[0]['sourceSelectionId']
                self.assertEqual(stage(bad)[1]['filled'],0)
    def test_empty(self):
        self.assertIsNone(stage([],[])[1]['after']['freshCoveragePct'])
if __name__=='__main__':unittest.main()
