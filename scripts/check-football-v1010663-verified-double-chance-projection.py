import copy
import datetime as dt
import pathlib
import runpy
import unittest
B=runpy.run_path(str(pathlib.Path(__file__).with_name('bridge-daily-odds.py')))
class Projection(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-10'
        self.now=dt.datetime.fromisoformat(self.day+'T12:00:00+07:00')
        self.row=dict(id='fixture',provider='Betapilive',date=self.day,status='scheduled',start=self.day+'T20:00:00+07:00',
                      a='Alpha',b='Beta',aId='11',bId='22')
        binding={k:self.row[k] for k in ('id','provider','aId','bId','start')}
        self.q=[dict(matchId='fixture',a='Alpha',b='Beta',market='doubleChance',period='match',unit='winner',
            line='',selection=k,price=v,provider='MoviOdds',bookmaker='bet365',source='https://moviodds.com/odds?sport=soccer',
            observationBasis='market_polled_at',sourceMatchId='101',checkedAt=self.day+'T11:30:00+07:00',
            phase='source_display',stage='prematch',identityVerified=True,dailyBinding=copy.deepcopy(binding),
            sourceIdentityBasis='unique_exact_league_team_kickoff',sourceMarketName='double chance',sourceReversed=False,
            sourceMarketGroupId='50',sourceSelectionId=str(i)) for i,(k,v) in enumerate(zip(('1X','12','X2'),(1.4,1.5,1.6)),1)]
    def project(self,quotes=None,prior=None):
        return B['verified_double_chance']([self.row],self.q if quotes is None else quotes,self.now,prior)
    def bridge(self,quotes=None):
        return B['bridge'](dict(sport='football',date=self.day,matches=[self.row]),
            dict(sport='football',date=self.day,records=self.q if quotes is None else quotes),'football',self.day,self.now)
    def test_attach_and_idempotence(self):
        old=copy.deepcopy(self.q)
        r=self.bridge()
        self.assertEqual(r['verifiedDoubleChance']['verifiedSelected'],1)
        self.assertEqual(r['verifiedDoubleChance']['evidenceAttached'],1)
        q=self.row['doubleChanceQuote']
        self.assertTrue(q['identityVerified'])
        self.assertEqual(q['sourceMarketGroupId'],'50')
        self.assertEqual(q['sourceSelectionIds'],{'1X':'1','12':'2','X2':'3'})
        self.assertEqual(q['prices'],{'1X':1.4,'12':1.5,'X2':1.6})
        self.assertEqual(self.bridge()['doubleChanceChanged'],0)
        self.assertEqual(self.q,old)
    def test_rejected_evidence(self):
        for patch in ({'dailyBinding':None},{'sourceReversed':True},{'sourceSelectionId':'2'},{'sourceMarketGroupId':'51'},
                      {'sourceMatchId':'102'},{'identityVerified':False},{'checkedAt':self.day+'T10:59:59+07:00'},{'sourceIdentityBasis':None}):
            qs=copy.deepcopy(self.q);qs[0].update(patch)
            self.assertEqual(self.project(qs)['verifiedSelected'],0,patch)
        self.assertEqual(self.project(self.q[:2])['verifiedSelected'],0)
        for patch in ({'price':1.9},{'sourceMatchId':'102'},{'sourceMarketGroupId':'51'}):
            self.assertEqual(self.project(self.q+[dict(self.q[0],**patch)])['verifiedSelected'],0,patch)
        self.row['start']=self.day+'T21:00:00+07:00'
        self.assertEqual(self.project()['verifiedSelected'],0)
    def test_legacy_and_newer(self):
        qs=[{k:v for k,v in q.items() if k not in ('dailyBinding','sourceIdentityBasis','identityVerified','sourceMarketGroupId','sourceReversed')} for q in self.q]
        self.assertEqual(self.bridge(qs)['verifiedDoubleChance']['verifiedSelected'],0)
        self.assertIn('doubleChanceQuote',self.row)
        self.assertNotIn('identityVerified',self.row['doubleChanceQuote'])
        self.row['doubleChanceQuote']['checkedAt']=self.day+'T11:45:00+07:00'
        self.assertEqual(self.project()['retainedNewerOrDifferent'],1)
        self.assertNotIn('identityVerified',self.row['doubleChanceQuote'])
        self.row['doubleChanceQuote']['checkedAt']=self.day+'T11:30:00+07:00'
        self.row['doubleChanceQuote']['prices']['1X']=1.9
        self.assertEqual(self.project()['retainedNewerOrDifferent'],1)
    def test_missing_and_old(self):
        self.assertEqual(self.project()['filled'],1)
        q=copy.deepcopy(self.row['doubleChanceQuote'])
        self.row.pop('doubleChanceQuote')
        self.assertEqual(self.project(prior={'fixture':q})['filled'],1)
        self.row.pop('doubleChanceQuote')
        q['checkedAt']=self.day+'T11:45:00+07:00'
        self.assertEqual(self.project(prior={'fixture':q})['verifiedSelected'],0)
    def test_retained_exact_and_coverage(self):
        old=[dict(q,checkedAt=self.day+'T08:00:00+07:00') for q in self.q]
        report=self.bridge(old)
        self.assertEqual(report['verifiedDoubleChance']['retainedPrematchSelected'],1)
        self.assertEqual(report['verifiedDoubleChance']['freshSelected'],0)
        self.assertTrue(self.row['doubleChanceQuote']['retainedPrematch'])
        self.assertEqual(B['R']['instant'](self.row['doubleChanceQuote']['checkedAt']),B['R']['instant'](old[0]['checkedAt']))
        demand=report['doubleChanceDemand']
        self.assertEqual((demand['eligible'],demand['verifiedRetained'],demand['verifiedFresh'],demand['freshTripletsTo90'],demand['storedTripletsTo90']),(1,1,0,1,0))
        self.assertEqual(self.bridge(old)['doubleChanceChanged'],0)
        report=self.bridge(self.q)
        self.assertEqual(report['doubleChanceDemand']['verifiedFresh'],1)
        self.assertNotIn('retainedPrematch',self.row['doubleChanceQuote'])
    def test_retained_never_overwrites_different_or_expired(self):
        old=[dict(q,checkedAt=self.day+'T08:00:00+07:00') for q in self.q]
        self.project()
        self.assertEqual(self.project(old)['verifiedSelected'],0)
        self.row.pop('doubleChanceQuote')
        expired=[dict(q,checkedAt='2026-12-09T11:59:59+07:00') for q in self.q]
        self.assertEqual(self.project(expired)['verifiedSelected'],0)
        self.assertEqual(self.project(old[:2])['verifiedSelected'],0)
        self.row.update(status='live',start=self.day+'T07:00:00+07:00')
        self.assertEqual(self.project(old)['verifiedSelected'],0)
    def test_same_clock_conflict_and_matching_book(self):
        wrong=copy.deepcopy(self.q[0]);wrong['dailyBinding']['bId']='99'
        self.assertEqual(self.project(self.q+[wrong])['verifiedSelected'],0)
        other=[dict(q,bookmaker='other') for q in self.q]
        self.assertEqual(self.project(self.q+other)['ambiguousLatest'],1)
        self.project()
        self.assertEqual(self.project(self.q+other)['verifiedSelected'],1)
        self.assertEqual(self.row['doubleChanceQuote']['bookmaker'],'bet365')
    def test_demand_excludes_invalid_and_duplicates(self):
        safeguard=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v10107-retained-market-safeguard.py')))
        demand=B['double_chance_demand']
        self.assertEqual(demand([self.row,self.row],self.now,safeguard['valid'])['eligible'],0)
        self.assertEqual(demand([dict(self.row,aId='0')],self.now,safeguard['valid'])['eligible'],0)
        self.assertEqual(demand([self.row],self.now,safeguard['valid'])['missing'],1)
if __name__=='__main__':unittest.main()
