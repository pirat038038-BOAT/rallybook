import datetime as dt
import runpy
import unittest
from pathlib import Path

M=runpy.run_path(str(Path(__file__).with_name('football-priority-a-fixture-stage.py')))
NOW=dt.datetime(2026,1,1,tzinfo=dt.timezone.utc)
LEAGUE=dict(id='FB0001',priority='A',country='England',name='Premier League',gender='Men')
JOB=dict(leagueId='FB0001',feed='soccer/eng.1',providerDate='2026-01-01')

def doc():
    return dict(leagues=[dict(slug='eng.1',season=dict(year=2025))],events=[
        dict(id='123',date='2026-01-01T20:30:00Z',competitions=[dict(
            timeValid=True,status=dict(type=dict(state='pre',name='STATUS_SCHEDULED')),
            competitors=[dict(id='2',homeAway='away',team=dict(id='2',displayName='Away')),
                         dict(id='1',homeAway='home',team=dict(id='1',displayName='Home'))])])])

class Check(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(len(M['plan']([LEAGUE],NOW.date(),14,2,0)),2)
        self.assertEqual(M['plan']([LEAGUE],NOW.date(),14,2,0)[1]['providerDate'],'2026-01-02')
    def test_extended_plan(self):
        self.assertEqual(M['plan']([LEAGUE],NOW.date(),30,2,29)[0]['providerDate'],'2026-01-30')
    def test_unrelated_date(self):
        d=doc();d['events'][0]['date']='2026-01-09T20:30:00Z'
        self.assertFalse(M['parse'](d,JOB,LEAGUE,NOW)['rows'])
    def test_fixture(self):
        row=M['parse'](doc(),JOB,LEAGUE,NOW)['rows'][0]
        self.assertEqual((row['aId'],row['bId'],row['date'],row['time']),('1','2','2026-01-02','03:30'))
    def test_wrong_feed(self):
        d=doc();d['leagues'][0]['slug']='eng.w.1'
        with self.assertRaises(ValueError):M['parse'](d,JOB,LEAGUE,NOW)
    def test_duplicates(self):
        d=doc();d['events']*=2
        self.assertEqual(M['parse'](d,JOB,LEAGUE,NOW)['rejected'],2)
    def test_postponement(self):
        d=doc();d['events'][0]['competitions'][0]['status']['type']['name']='STATUS_POSTPONED'
        self.assertFalse(M['parse'](d,JOB,LEAGUE,NOW)['rows'])
    def test_naive_time(self):
        d=doc();d['events'][0]['date']='2026-01-01T20:30:00'
        self.assertFalse(M['parse'](d,JOB,LEAGUE,NOW)['rows'])

if __name__=='__main__':unittest.main()
