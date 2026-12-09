import copy
import datetime as dt
import pathlib
import runpy
import unittest
M=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v1096-recovery-monitor.py')))

class Monitor(unittest.TestCase):
    def setUp(self):
        self.day='2026-12-09'
        self.now=dt.datetime.fromisoformat(self.day+'T22:00:00+07:00')
        self.row=dict(id='betapilive-football-42',provider='Betapilive',date=self.day,
            start=self.day+'T23:00:00+07:00',checkedAt=self.day+'T21:30:00+07:00',
            a='Team A',b='Team B',aId='11',bId='22',
            competition='England. Premier League',gender='men',discipline='teams')
        self.board=dict(sport='football',date=self.day,matches=[self.row])
        self.bound={self.row['id']:dict(binding=M['R']['P']['B']['binding'](self.row),
            standings=[dict(provider='SportAPI.ai',source='https://sportapi.ai/',
                scope='English Premier League',season='2026/27',checkedAt=self.day+'T21:00:00+07:00',
                rank=i,played=10,wins=0,draws=2,losses=8,points=-1) for i in (1,2)])}
        self.form=dict(providerStandings=self.bound,
            rankRecovery=M['R']['build']([self.row],self.bound,self.day,self.now),
            statRecovery=M['S']['build']([self.row],self.bound,self.day,self.now))
    def report(self):
        return M['measure'](self.board,self.form,self.day,self.now)
    def test_exact_overlay(self):
        original=copy.deepcopy((self.board,self.form))
        r=self.report()
        self.assertEqual(len(r['columns']),16)
        self.assertEqual(sum(c['verifiedOverlay'] for c in r['columns'].values()),12)
        self.assertEqual(r['columns']['winsA']['availableWithVerifiedOverlay'],1)
        self.assertEqual(r['columns']['country']['missing'],1)
        self.assertEqual(r['freshness'],{'withinHour':1})
        self.assertEqual(r['columns'],r['byFixtureProvider']['Betapilive'])
        self.assertEqual((self.board,self.form),original)
    def test_rejected_and_missing(self):
        self.form['statRecovery'][self.row['id']]['changes'][0]['wins']=5
        r=self.report()
        self.assertEqual(sum(c['verifiedOverlay'] for c in r['columns'].values()),0)
        self.assertEqual(r['issues']['overlayRejectedRows'],1)
        self.form={}
        self.assertEqual(self.report()['columns']['rankA']['missing'],1)
    def test_duplicates_and_freshness(self):
        self.row['checkedAt']=self.day+'T19:00:00+07:00'
        self.assertEqual(self.report()['freshness'],{'olderThanHour':1})
        self.board['matches'].append(copy.deepcopy(self.row))
        r=self.report()
        self.assertEqual(r['evaluatedRows'],0)
        self.assertEqual(r['issues']['excludedRows'],2)
        self.assertIsNone(r['columns']['rankA']['storedPct'])
    def test_fallback_summary(self):
        health={'latestCheck':{'checkedAt':self.now.isoformat(),'rawTargetMissingFields':10,
            'targetMissingFields':4,'retainedFirstRouting':{'removedMissingFields':6}}}
        r=M['fallback_summary'](health,self.now)
        self.assertEqual(r['removedMissingFields'],6)
        self.assertFalse(r['olderThanHour'])
        health['latestCheck']['targetMissingFields']=5
        self.assertEqual(M['fallback_summary'](health,self.now)['status'],'unavailable_or_inconsistent')
    def test_hourly_retention(self):
        r=self.report()
        history=[]
        for i in range(180):
            time=self.now+dt.timedelta(hours=i)
            history=M['append'](history,r,time)
        self.assertEqual(len(history),168)
        self.assertEqual(M['append'](history,r,time),history)
        self.assertEqual(len({x['hour'] for x in history}),168)

if __name__=='__main__':unittest.main()
