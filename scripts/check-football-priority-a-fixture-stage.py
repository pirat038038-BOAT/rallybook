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


    def test_reviewed_candidates(self):
        master=[LEAGUE,dict(id='FB0002',priority='A',country='England',name="Women's Super League (WSL)",gender='Women'),
                dict(id='FB0004',priority='A',country='Spain',name='Liga F',gender='Women'),
                dict(id='FB0005',priority='A',country='Italy',name='Serie A',gender='Men'),
                dict(id='FB0014',priority='A',country='Netherlands',name='Vrouwen Eredivisie',gender='Women')]
        self.assertEqual(len(M['bindings'](master)),2)
        self.assertEqual(len(M['bindings'](master,True)),5)
        self.assertEqual(M['plan'](master,NOW.date(),30,4,0,True,['FB0004'])[0]['feed'],'soccer/esp.w.1')
        self.assertEqual(len(M['plan'](master,NOW.date(),30,4,28,True,['FB0004'])),2)
        with self.assertRaises(ValueError):M['plan'](master,NOW.date(),14,4,0,False,['FB0004'])
        with self.assertRaises(ValueError):M['plan'](master,NOW.date(),14,4,0,True,['FB0003'])
        bad=[{**l,'gender':'Men'} if l['id']=='FB0004' else l for l in master]
        self.assertNotIn('FB0004',M['bindings'](bad,True))
    def test_reviewed_response_identity(self):
        league=dict(id='FB0004',priority='A',country='Spain',name='Liga F',gender='Women')
        job=dict(leagueId='FB0004',feed='soccer/esp.w.1',providerDate='2026-01-01')
        d=doc();d['leagues'][0].update(slug='esp.w.1',name='Spanish Liga F')
        rows=M['parse'](d,job,league,NOW)['rows']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['gender'],'women')
        self.assertEqual(rows[0]['leagueId'],'FB0004')
        d['leagues'][0]['name']='Spanish La Liga'
        with self.assertRaises(ValueError):M['parse'](d,job,league,NOW)
        d['leagues'][0]['name']='Spanish Liga F'
        with self.assertRaises(ValueError):M['parse'](d,job,{**league,'gender':'Men'},NOW)
    def test_disputed_season(self):
        d=doc();d['events'][0]['season']={'year':2026}
        self.assertEqual(M['parse'](d,JOB,LEAGUE,NOW)['rejected'],1)


    def test_consolidate(self):
        row=M['parse'](doc(),JOB,LEAGUE,NOW)['rows'][0]
        a=dict(status='observed',rows=[row])
        b=dict(status='observed',rows=[{**row,'checkedAt':'2026-01-01T01:00:00+00:00'}])
        merged=M['consolidate']([a,b])
        self.assertEqual(merged['acceptedMatches'],1)
        self.assertEqual(merged['identicalDuplicates'],1)
        self.assertEqual(merged['matches'][0]['checkedAt'],b['rows'][0]['checkedAt'])
        bad=dict(status='observed',rows=[{**row,'aId':'3'}])
        merged=M['consolidate']([a,bad])
        self.assertEqual(merged['acceptedMatches'],0)
        self.assertEqual(merged['conflictingMatches'],1)

if __name__=='__main__':unittest.main()
