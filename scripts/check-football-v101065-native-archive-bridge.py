import copy
import datetime as dt
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
D=runpy.run_path(str(ROOT/'scripts/football-v101061-odds-gap-diagnostics.py'))
class NativeBridge(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-10'
        self.now=dt.datetime.fromisoformat(self.day+'T12:00:00+07:00')
    def sample(self,provider):
        espn=provider=='ESPN'
        source='https://www.espn.com/soccer/match/_/gameId/101' if espn else 'https://scores24.live/en/soccer/m-test-football'
        row=dict(id=('espn' if espn else 'scores24')+'-football-101',provider=provider,date=self.day,status='scheduled',
            start=self.day+'T20:00:00+07:00',a='Alpha',b='Beta',aId='11',bId='22',source=source,prices=[None,None])
        context=dict(provider=provider,providerMatchId='101',teamIds=['11','22'],sourceTeamIds=['11','22'],source=source)
        if not espn:row['sourceContexts']=[context]
        binding={k:row[k] for k in ('id','provider','aId','bId','start')}
        qs=[dict(matchId=row['id'],a='Alpha',b='Beta',market='1x2',period='match',unit='winner',line='',selection=k,price=v,
            provider=provider,bookmaker='Book',source=source,observationBasis='market_polled_at',sourceMatchId='101',
            checkedAt=self.day+'T11:30:00+07:00',phase='current' if espn else 'source_display',stage='prematch',
            identityVerified=True,dailyBinding=copy.deepcopy(binding)) for k,v in zip(('A','X','B'),(2.1,3.2,3.0))]
        if not espn:
            for q in qs:q.update(teamIds=['11','22'],sourceTeamIds=['11','22'])
        return row,qs
    def run_bridge(self,row,qs):
        board=dict(sport='football',date=self.day,matches=[row])
        archive=dict(sport='football',date=self.day,records=qs)
        return B['bridge'](board,archive,'football',self.day,self.now)
    def test_valid_both_providers(self):
        for p in ('ESPN','Scores24'):
            row,qs=self.sample(p)
            board=dict(sport='football',date=self.day,matches=[row])
            archive=dict(sport='football',date=self.day,records=qs)
            before=copy.deepcopy(archive)
            d=D['diagnose'](board,archive,self.day,self.now)
            self.assertEqual(d['overall']['reasons']['fresh_archive_not_on_daily'],1)
            r=self.run_bridge(row,qs)
            self.assertEqual(r['updated'],1)
            self.assertEqual(r['completeRecentAfter'],1)
            self.assertEqual(r['updatedByProvider'],{p:1})
            self.assertEqual(row['prices'],[2.1,3.0])
            self.assertEqual(row['priceInfo']['draw'],3.2)
            self.assertEqual(row['priceInfo']['rowBinding'],qs[0]['dailyBinding'])
            self.assertEqual(B['R']['instant'](row['priceInfo']['checkedAt']),B['R']['instant'](qs[0]['checkedAt']))
            self.assertEqual(self.run_bridge(row,qs)['updated'],0)
            self.assertEqual(archive,before)
    def test_bad_legs(self):
        for p in ('ESPN','Scores24'):
            for patch in ({'dailyBinding':None},{'sourceMatchId':'102'},{'identityVerified':False},{'phase':'close'},
                          {'stage':None},{'bookmaker':'Other'},{'checkedAt':self.day+'T10:59:59+07:00'},
                          {'a':'Wrong'},{'source':'https://example.invalid/'}):
                row,qs=self.sample(p);qs[0].update(patch)
                self.assertEqual(self.run_bridge(row,qs)['updated'],0,(p,patch))
            row,qs=self.sample(p)
            self.assertEqual(self.run_bridge(row,qs+[dict(qs[0],price=7.0)])['updated'],0)
            row,qs=self.sample(p)
            self.assertEqual(self.run_bridge(row,qs[:2])['updated'],0)
            row,qs=self.sample(p);row['start']=self.day+'T21:00:00+07:00'
            self.assertEqual(self.run_bridge(row,qs)['updated'],0)
    def test_retained_exact_triplet(self):
        for p in ('ESPN','Scores24'):
            row,qs=self.sample(p)
            for q in qs:q['checkedAt']=self.day+'T09:00:00+07:00'
            original=copy.deepcopy(qs)
            self.assertFalse(B['native_football_leg'](row,qs[0],self.now))
            self.assertTrue(B['native_football_leg'](row,qs[0],self.now,allow_retained=True))
            r=self.run_bridge(row,qs)
            self.assertEqual(r['nativeRetainedPrematchFilled'],1)
            self.assertEqual(r['completeRecentAfter'],0)
            self.assertEqual(row['prices'],[2.1,3.0])
            self.assertEqual(row['priceInfo']['draw'],3.2)
            self.assertTrue(row['priceInfo']['retainedPrematch'])
            self.assertEqual(B['R']['instant'](row['priceInfo']['checkedAt']),B['R']['instant'](qs[0]['checkedAt']))
            self.assertEqual(qs,original)
            self.assertEqual(self.run_bridge(row,qs)['updated'],0)
    def test_retained_rejections(self):
        for p in ('ESPN','Scores24'):
            for patch in ({'prices':[2.1,None]},{'priceInfo':{'phase':'close'}},{'priceQuotes':[{'market':'match_winner'}]},{'kickoffConfirmed':False},{'status':'live'},{'supplemental':True}):
                row,qs=self.sample(p)
                for q in qs:q['checkedAt']=self.day+'T09:00:00+07:00'
                row.update(patch)
                self.assertEqual(self.run_bridge(row,qs)['updated'],0,(p,patch))
            for stamp in ('2026-12-09T11:59:59+07:00','2026-12-10T12:00:01+07:00'):
                row,qs=self.sample(p)
                for q in qs:q['checkedAt']=stamp
                self.assertEqual(self.run_bridge(row,qs)['updated'],0,(p,stamp))
            row,qs=self.sample(p)
            for q in qs:q['checkedAt']=self.day+'T09:00:00+07:00'
            self.assertEqual(self.run_bridge(row,qs+[dict(qs[0],price=9.0)])['updated'],0)
    def test_fresh_existing_and_scope(self):
        row,qs=self.sample('Scores24')
        self.assertEqual(self.run_bridge(row,qs)['updated'],1)
        row['priceInfo']['checkedAt']=self.day+'T11:45:00+07:00'
        self.assertEqual(self.run_bridge(row,qs)['updated'],0)
        for patch in ({'status':'live'},{'supplemental':True},{'sourceConflicts':True},{'kickoffConfirmed':False},{'provider':'ESPN'},{'sourceContexts':[]}):
            row,qs=self.sample('Scores24');row.update(patch)
            self.assertEqual(self.run_bridge(row,qs)['updated'],0,patch)
if __name__=='__main__':unittest.main()
