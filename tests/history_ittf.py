"""Offline regression tests for the table-tennis history importer."""
import gzip
import json
import runpy
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
h = runpy.run_path(str(ROOT/'scripts/history_ittf.py'))
PDF = 'https://storage.googleapis.com/stupaprodsguscentral/ettu-website-wordpress/2026/02/Ranking_2026_February_WS.pdf'


class Tournament(unittest.TestCase):
    def setUp(self):
        self.event = (111, 'WTT example', date(2025,2,6),date(2025,2,12))
        self.players = []
        pair = []
        for n,name,team,rank,role in [('490','Alex Doe','USA',82,'H'),('491','Anne Poe','CAN',31,'A')]:
            self.players.append(dict(EventId=111,SubEventAgeCategory='SEN',SubEventCode='WS',
                ittfid=n,IndividualName=name,GenderValue='W',OrgCode=team,Status='Confirmed',
                CurrentRanking=rank,CurrentRankingPoints=413,Seed=1))
            pair.append(dict(competitorType=role,competitiorId=n,competitiorName=name,
                competitiorOrg=team,players=[dict(playerId=n)]))
        self.card = dict(eventId='111',documentCode='TTEWSINGLES-FNL',resultStatus='OFFICIAL',
            overallScores='3-1',resultOverallScores='3-1',matchConfig={'bestOfXGames':5},
            matchDateTime={'startDateUTC':'02/07/2025 18:15:00'},competitiors=pair)
        self.result = dict(iD=71,documentCode='TTEWSINGLES-FNL',eventId='111',fullResults='OFFICIAL',
                           subEventType='Women Singles',match_card=self.card)

    def rows(self):
        return h['match_rows'](self.event,self.players,[self.result])

    def test_rank_is_not_seed_and_date_is_in_bangkok(self):
        day,row = self.rows()[0]
        self.assertEqual(day,'2025-02-08')
        self.assertEqual(row,['Alex Doe','Anne Poe',82,31,'WS',111,'WTT example',
                              'ittf-490','ittf-491',3,1,'2025-02-07T18:15:00Z',71])
        self.players[0]['CurrentRanking'] = 0
        self.assertIsNone(self.rows()[0][1][2])
        self.players[1]['ProtectedRanking'] = 8
        self.assertEqual(self.rows(),[])

    def test_inconsistent_identifiers_or_discipline(self):
        self.card['competitiors'][0]['players'][0]['playerId']='494'
        self.assertEqual(self.rows(),[])
        self.card['competitiors'][0]['players'][0]['playerId']='490'
        self.players[1]['SubEventCode']='WD'
        self.assertEqual(self.rows(),[])

    def test_ambiguous_or_incomplete_match(self):
        self.assertEqual(h['match_rows'](self.event,self.players,[self.result]*2),[])
        self.assertEqual(h['match_rows'](self.event,self.players+self.players,[self.result]),[])
        self.card['resultOverallScores']='0-3'
        self.assertEqual(self.rows(),[])
        self.card['resultOverallScores']='3-1'
        self.result['fullResults']='PROVISIONAL'
        self.assertEqual(self.rows(),[])


class Releases(unittest.TestCase):
    def test_world_prior_rank_needs_publication_calendar(self):
        def feed(rows):
            return dict(Source='ITTF/WTT',StatusCode=200,Result=rows)
        dates=feed([dict(Status='Published',RankingYear=2025,RankingWeek=n,
                  CategoryCode='SEN',OrganizationCode='WTT',RankingStatusDate=f'01/{n*7:02d}/2025 00:00:00')
                  for n in [1,2]])
        rows=feed([dict(SubEventCode=k,RankingYear=2025,RankingWeek=2,CategoryCode='SEN',
                  PublishDate='01/14/2025 00:00:00',IttfId=str(i),PlayerName='Test Player '+str(i),
                  RankingPointsYTD=200-i,AssociationCountryCode='CAN',
                  CurrentRank=i,RankingPosition=i,PreviousRank=101-i)
                  for i in range(1,101) for k in ['MS','WS']])
        today,prior,*_ = list(h['published'](dates,rows,'SINGLES'))
        self.assertEqual(today['rows'][0][1],'ittf-1')
        self.assertTrue(prior['partial'])
        self.assertEqual(prior['rows'][0][1],'ittf-100')
        self.assertIsNone(prior['rows'][0][3])
        dates['Result'].pop(0)
        self.assertEqual(len(list(h['published'](dates,rows,'SINGLES'))),2)

    def test_european_releases_own_scope_exact_category_and_date(self):
        doc = f"<p>06 February 2025</p><a href=\"{PDF}\">Women’s Singles</a> European Ranking"
        self.assertEqual(list(h['european_calendar'](doc)),[('WS','2025-02-06',PDF)])
        self.assertEqual(list(h['european_calendar'](doc.replace('storage.googleapis.com','example.com'))),[])
        table = "EUROPEAN RANKING\nWOMEN'S SINGLES\nFEBRUARY 2025\n"
        data = table+''.join(f'{i} 0 Surname Player{i} CAN 1,5 2\n' for i in range(1,302) if i!=19)
        issue = h['european_issue']('WS','2025-02-06',PDF,data)
        self.assertTrue(issue['partial'])
        self.assertEqual(issue['key'],'TT-ETTUWS')
        self.assertEqual(issue['rows'][18][0],20)
        for key,d in [('MS','2025-02-06'),('WS','2025-01-06')]:
            with self.assertRaises(ValueError):h['european_issue'](key,d,PDF,data)

    def test_repeated_run_does_not_fetch_again(self):
        state = h['packed']({'checked':str(h['TODAY'])})
        with patch.dict(h['refresh'].__globals__,{'fetch':self.fail,'european':self.fail}):
            self.assertEqual(h['refresh'](lambda path:state),{})

    def test_archived_results_match_the_two_official_sources(self):
        folder=ROOT/h['BASE']
        if not (folder/'matches.json.gz').exists():
            self.skipTest('Archive not checked out')
        def read(name):
            with gzip.open(folder/name) as stream:
                return json.load(stream)
        book=read('TT.json.gz')
        europe=book['TT-ETTUWS']['2026-02-06']
        self.assertEqual(europe['source'],PDF)
        self.assertEqual([(r[2],r[0]) for r in europe['rows'] if r[0] in (1,3)],
                         [('WINTER Sabine',1),('SZOCS Bernadette',3)])
        fixtures=read('matches.json.gz')
        rows=[r for r in fixtures['2026-10-07'] if r[7:9]==['ittf-111066','ittf-111012']]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][2:6],[9,23,'WS',3249])
        self.assertEqual(rows[0][9:11],[3,1])


if __name__=='__main__':
    unittest.main()
