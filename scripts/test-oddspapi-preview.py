"""Offline regression tests for the limited in-app preview."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import runpy
import unittest
from urllib.error import HTTPError

m=runpy.run_path(str(Path(__file__).with_name('oddspapi-preview.py')))
now=datetime(2026,12,31,12,tzinfo=m['BKK'])
key='test-preview-not-a-real-key'
env={'ODDSPAPI_FREE_KEY':key,'ODDSPAPI_SITE_SCHEDULE':'display'}
page='<html>Sports Center'+m['EMPTY']+'</html>'
row=dict(sportId=22,fixtureId='id543215',participant1Id=3,participant2Id=4,tournamentId=9,
         participant1Name='Team A',participant2Name='Team B',tournamentName='First & Second',
         statusId=0,startTime='2026-12-31T06:00:00Z',price=1111)
def run(rows=None,*,html=page,at=now,cfg=env,client=None,check=lambda *_:'eligible'):
    return m['update'](html,cfg,at,client or (lambda *_: rows),check)

class Tests(unittest.TestCase):
    def test_off_and_publication_veto(self):
        def never(*_):self.fail('credential used')
        for overrides in ({'ODDSPAPI_SITE_SCHEDULE':'off'},{'ODDSPAPI_SITE_SCHEDULE':''},
                          {'ODDSPAPI_PUBLICATION_APPROVED':'no'},{'ODDSPAPI_PUBLICATION_APPROVED':'yes'},
                          {'ODDSPAPI_FREE_KEY':''},{'RALLYBOOK_API_LIFECYCLE_JSON':'bad'},
                          {'RALLYBOOK_API_LIFECYCLE_JSON':'{"oddspapi":{"plan":"paid"}}'},
                          {'RALLYBOOK_API_LIFECYCLE_JSON':'{"oddspapi":{"enabled":false}}'}):
            self.assertEqual(run(cfg=dict(env,**overrides),client=never,check=never)[0],page)
        for err in ['quota_exhausted','expired','free_plan_unconfirmed','rate_limited']:
            self.assertEqual(run(check=lambda *_:err,client=never)[1]['state'],err)
    def test_one_call_two_thai_dates(self):
        calls=[]
        def client(*args):
            calls.append(args)
            return [row,dict(row,sportId=49,fixtureId='new',startTime='2026-12-31T17:00:00Z'),
                    dict(row,fixtureId='late',startTime='2027-01-01T17:00:00Z')]
        html,report=run(client=client)
        self.assertEqual(calls,[(key,'fixtures',{'from':'2026-12-30T17:00:00Z','to':'2027-01-01T16:59:59Z'})])
        self.assertEqual(report['upcoming'],{'2026-12-31':{'HB':1},'2027-01-01':{'BD':1}})
        self.assertIn('First &amp; Second',html)
        self.assertIn('00.00',html)
        for forbidden in [key,'id543215','1111','apiKey','tournamentId','https:','/fixtures']:
            self.assertNotIn(forbidden,html+json.dumps(report))
        self.assertEqual(run(html=html,at=now+timedelta(hours=5),client=client)[0],html)
        self.assertEqual(len(calls),1)
        self.assertNotIn('Team A',run([],html=html,at=now+timedelta(hours=6))[0])
    def test_invalid_and_duplicated_entries(self):
        bad=[None,{},dict(row,participant1Name='<script>'),dict(row,participant2Name='TBD'),
             dict(row,participant1Name='Team B'),dict(row,statusId=2),dict(row,sportId=31),
             dict(row,statusId=False),dict(row,participant1Id=4),dict(row,participant1Id='3'),
             dict(row,startTime='2026-12-31T13:00:00'),dict(row,startTime='2026-12-31T05:00:00Z')]
        for r in bad:self.assertNotIn('<p ',run([r])[0])
        self.assertEqual(run([row,dict(row,statusId=3)])[1]['displayed'],0)
        reverse=dict(row,fixtureId='rev',participant1Name='Team B',participant2Name='Team A')
        self.assertEqual(run([row,reverse])[1]['displayed'],1)
    def test_simulated_leagues_do_not_consume_preview_slots(self):
        synthetic=[dict(row,fixtureId=f'sim{i}',sportId=27,**{k:v}) for i,(k,v) in enumerate([
            ('tournamentName','Caribbean Premier League SRL'),('participant1Name','Alpha (srl)'),
            ('categoryName','Simulated Reality League'),('sportName','Virtual Cricket'),
            ('tournamentSlug','indian-premier-league-srl'),('participant2Name','CyberCup'),
            ('categorySlug','esports'),('tournamentName','E-Cricket League')])]
        real=dict(row,sportId=27,tournamentName='D3 Trophy T20')
        html,report=run(synthetic+[real])
        self.assertEqual(report['upcoming'],{'2026-12-31':{'CR':1}})
        self.assertIn('D3 Trophy T20',html)
        self.assertNotIn('SRL',html)

    def test_caps_and_sports(self):
        rows=[dict(row,sportId=s,participant2Name=f'Player {i}',fixtureId=f'e{s}p{i}') for s in m['SPORTS'] for i in range(10)]
        html,r=run(rows)
        self.assertEqual(html.count('<p '),24)
        self.assertEqual(r['displayed'],24)
        self.assertEqual(set(r['upcoming']['2026-12-31']),{'BD','BV','HB','CR','SN','MMA','BOX','CH'})
    def test_error_retains_old_checked_time_no_url_no_retry(self):
        html=run([row])[0]
        def error(*_):raise HTTPError('https://example.invalid/?apiKey='+key,429,key,{},None)
        for client in (error,lambda *_:{'error':key},lambda *_:[dict(row,tournamentName=key)]):
            later=now+timedelta(hours=6)
            after,report=run(html=html,at=later,client=client)
            self.assertIn(now.isoformat(),after)
            self.assertNotIn(key,after+json.dumps(report))
            self.assertEqual(run(html=after,at=later)[1]['state'],'not_due')
            self.assertNotIn('Team A',run(html=after,at=later,cfg={})[0])
    def test_production_wiring(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(len(m['TEMPLATE'].findall((root/'dist/center/program.html').read_text())),1)
        w=(root/'.github/workflows/hourly-tennis-data.yml').read_text()
        step=w.split('id: site_schedule')[1].split('  football_records:')[0]
        self.assertIn('secrets.ODDSPAPI_FREE_KEY || secrets.ODDSPAPI_API_KEY',step)
        self.assertIn('git add -- dist/center/program.html',step)
        self.assertNotIn('oddspapi.json',step)
        self.assertNotIn('git add -A',step)
        self.assertLess(step.index('unset ODDSPAPI_FREE_KEY'),step.index('git add'))
if __name__=='__main__':unittest.main()
