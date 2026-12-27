"""Offline unit and shipped snapshot checks. Run python3 -m unittest scripts.research_sources.test_deep_main."""
from collections import Counter
import gzip
import json
from pathlib import Path
import tempfile
import unittest

if __package__:
    from . import deep_main as deep
else:
    import deep_main as deep


class QuoteTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(id='m1', date='2026-12-01', start='2026-12-01T12:00:00Z', a='Alpha', b='Beta',
                        ak='a1', bk='b1', quotes=[])
        self.leg = dict(matchId='m1', a='Alpha', b='Beta', market='1x2', period='match',
                        unit='winner', bookmaker='Book', provider='Origin', line='',
                        checkedAt='2026-12-01T18:59:00+07:00', phase='source_display')

    def legs(self, **changes):
        quote = {**self.leg,**changes}
        labels = deep.LEGS[deep.MARKETS[quote['market']]]
        return [dict(quote,selection=k,price=v) for k,v in zip(labels,[1.7,2.1,4.3])]

    def quotes(self, raw, sport='football'):
        row = {**self.row,'quotes':[]}
        deep.attach(sport,[row],raw,{})
        return row['quotes']

    def test_selection_order_and_scope(self):
        raw = self.legs()+self.legs(market='doubleChance',period='half-1')
        raw += self.legs(market='totals',period='half-2',unit='goals',line=2.75)
        raw += self.legs(market='handicap',unit='goals',line=-0.25,sourceMarketName='asian handicap')
        q = {q['market']:q for q in self.quotes(raw[::-1])}
        self.assertEqual(q['1x2']['prices'],[1.7,2.1,4.3])
        self.assertEqual(q['dc']['prices'],[1.7,2.1,4.3])
        self.assertEqual(q['dc']['period'],'h1')
        self.assertEqual(q['ou']['period'],'h2')
        self.assertEqual(q['ou']['line'],2.75)
        self.assertEqual(q['ah']['line'],-0.25)
        self.assertEqual(q['ah']['prices'],[1.7,2.1])
        self.assertEqual(q['ah']['at'],'2026-12-01T11:59:00Z')
        self.assertEqual(q['ah']['phase'],'snapshot')

    def test_no_stitching(self):
        for patch in [dict(bookmaker='Different'),dict(provider='Other'),dict(phase='close'),
                      dict(checkedAt='2026-12-01T11:55Z'),dict(sourceMatchId='wrong'),
                      dict(price=1),dict(price=None),dict(price=True),dict(price=float('nan'))]:
            a,x,b = self.legs()
            with self.subTest(patch=patch):
                self.assertEqual(self.quotes([a,x,{**b,**patch}]),[])
        a,x,b = self.legs()
        self.assertEqual(self.quotes([a,x,b,dict(x,price=2.2)]),[])
        self.assertEqual(len(self.quotes([a,a,b,b,x,x])),1)

    def test_reject_invalid_bindings_and_times(self):
        for patch in [dict(matchId='different'),dict(a='Beta',b='Alpha'),dict(identityVerified=False),
                      dict(dailyBinding={'id':'different'}),dict(phase='live'),dict(stage='inplay'),
                      dict(checkedAt=self.row['start']),dict(checkedAt='2026-12-01T07:00'),
                      dict(period='match-inplay'),dict(downloadedAt='2026-12-01T12:01:00Z'),
                      dict(quotedAt='2026-12-01T12:02Z'),dict(bookmaker='ไม่ระบุ Bookmaker'),
                      dict(sameBookmaker=False),dict(sourceConflicts=['review'])]:
            with self.subTest(patch=patch):
                self.assertEqual(self.quotes(self.legs(**patch)),[])

    def test_handicap_requires_a_specific_market_and_valid_unit(self):
        for patch in [dict(market='handicap',unit='goals',line=1),
                      dict(market='totals',unit='goals',line=-1),
                      dict(market='totals',unit='goals',line=2.4),
                      dict(market='totals',unit='points',line=3),
                      dict(market='doubleChance',unit='goals')]:
            with self.subTest(patch=patch):
                self.assertEqual(self.quotes(self.legs(**patch)),[])
        self.row.update(ak='player/alpha',bk='player/beta')
        records = self.legs(market='gameHandicap',unit='games',line='-3.5',
                            a='https://www.tennisexplorer.com/player/alpha/',
                            b='https://www.tennisexplorer.com/player/beta/')
        self.assertEqual(self.quotes(records,'tennis')[0]['unit'],'GAMES')
        self.row.update(ak='player/beta',bk='player/alpha')
        self.assertEqual(self.quotes(records,'tennis'),[])

    def test_open_close_never_assumed(self):
        records = []
        for hour in (10,8,11,9):
            records.extend(self.legs(checkedAt=f'2026-12-01T{hour:02}:00Z'))
        chosen = self.quotes(records)
        self.assertEqual([q['phase'] for q in chosen],['snapshot','snapshot'])
        self.assertEqual([q['at'][11:13] for q in chosen],['08','11'])

    def test_home_and_season_require_metadata(self):
        fixture = dict(start=self.row['start'],date=self.row['date'],provider='ESPN',
                       id='espn-football-42',aKey='a1',bKey='b1',aId='1',bId='2',
                       tableKeys=['ESPN|soccer/eng.1|2027'])
        score_row = ['','','','',2,1,'a1','b1']
        self.assertEqual(deep.team_meta(fixture,score_row)['home'],'unknown')
        fixture['matchMetadata'] = dict(provider='ESPN',eventId='42',teamIds=['1','2'],
                start=self.row['start'],homeAwayVerified=True,
                regulationHalves={'periods':[1,2],'scores':[[0,2],[1,0]]})
        result = deep.team_meta(fixture,score_row)
        self.assertEqual((result['home'],result['detail'],result['season']),('a','0-1 2-0','2027'))
        fixture['matchMetadata']['neutralSite'] = True
        self.assertEqual(deep.team_meta(fixture,score_row)['home'],'neutral')
        fixture['matchMetadata']['teamIds'].reverse()
        fixture['tableKeys'].append('ESPN|soccer/eng.2|2027')
        result = deep.team_meta(fixture,score_row)
        self.assertEqual((result['home'],result['season']),('unknown',''))
        self.assertNotIn('detail',result)

    def test_tennis_retained_snapshot_uses_original_time(self):
        self.row.update(ak='player/alpha',bk='player/beta')
        item = dict(id='m1',provider='Archive',checkedAt='2026-12-01T15:00:00Z',
            participantProof=[['https://www.tennisexplorer.com/player/'+side+'/'] for side in ('alpha','beta')],
            retainedMarkets={'moneyline':{'checkedAt':'2026-12-01T10:00:00Z'}},
            markets={'moneyline':[dict(period='match',unit='winner',line='',
                bookmakers=[dict(name='Book',selections={'A':{'price':2.2},'B':{'price':1.7}})])]})
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'markets.json.gz'
            doc = {'date':self.row['date'],'matches':{'m1':item}}
            path.write_bytes(gzip.compress(json.dumps(doc).encode()))
            quotes = self.quotes(deep.tennis_markets(path,self.row['date']),'tennis')
            self.assertEqual(quotes[0]['at'],'2026-12-01T10:00:00Z')

    def test_archive_scope(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'snapshot.gz'
            doc = {'sport':'football','date':self.row['date'],'records':self.legs()}
            path.write_bytes(gzip.compress(json.dumps(doc,separators=(',',':')).encode()))
            self.assertEqual(list(deep.records(path,'football',self.row['date'])),doc['records'])
            with self.assertRaises(ValueError):
                list(deep.records(path,'basketball',self.row['date']))
            with self.assertRaises(ValueError):
                list(deep.records(path,'football','2026-12-02'))


class VenueTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(provider='ESPN', id='espn-basketball-42', date='2026-10-02',
                        start='2026-10-01T18:00:00Z', league='NBA', gender='men',
                        a='Alpha', b='Beta', score=[100,98],
                        periods=[[25,25],[25,25],[25,25],[25,23]], home='unknown')
        self.game = dict(id='NBA/2026/2',code='NBA',season='2026',eventRef='NBA:42',
                         home='Alpha',away='Beta',date='2026-10-02',utc='2026-10-02T01:00:00+07:00',
                         ft=self.row['score'],periods=self.row['periods'])
        self.detail = dict(self.game,stadium='Arena',neutral=False)

    def proof(self):
        return deep.venue_proof(self.row,self.game,self.detail,'NBA','2026')

    def test_venue_orientation_and_neutral(self):
        self.assertEqual(self.proof(),'a')
        self.row.update(provider='Scores24',a='Beta',b='Alpha',score=[98,100],
                        periods=[v[::-1] for v in self.row['periods']])
        self.assertEqual(self.proof(),'b')
        self.detail['neutral'] = True
        self.assertIsNone(self.proof())
        self.game['neutral'] = True
        self.assertEqual(self.proof(),'neutral')

    def test_unknown_on_missing_or_conflicting_evidence(self):
        for changes in [dict(neutral=None),dict(stadium=''),dict(stadium='TBD'),
                        dict(utc='2026-10-01T19:00:00Z'),dict(ft=[99,98]),
                        dict(periods=[]),dict(home='other'),dict(id='NBA/2026/7')]:
            with self.subTest(changes=changes):
                self.assertIsNone(deep.venue_proof(self.row,self.game,dict(self.detail,**changes),'NBA','2026'))
        for changes in [dict(gender='women'),dict(a='Alpha II'),dict(score=[98,100]),
                        dict(league='WNBA'),dict(periods=[[50,51],[50,47]]),dict(id='espn-basketball-56')]:
            with self.subTest(changes=changes):
                self.assertIsNone(deep.venue_proof(dict(self.row,**changes),self.game,self.detail,'NBA','2026'))

    def test_verified_league_label_only_fills_missing_seasons(self):
        with tempfile.TemporaryDirectory() as d:
            public = Path(d)
            for label, prior, expected in [('2026/27','','2026/27'), ('2026/27','2027','2027'),
                                           ('2025/26','',''), ('','','')]:
                for folder,doc in [('league',dict(code='NBA',season='2026',label=label,rows=[self.game])),
                                   ('details',dict(games={self.detail['id']:self.detail}))]:
                    path = public/'center/data'/folder/'NBA'/'2026.json.gz'
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_bytes(gzip.compress(json.dumps(doc).encode()))
                row = dict(self.row,season=prior)
                deep.attach_venues(public,'basketball',[row],[])
                self.assertEqual(row['season'],expected)

    def test_ambiguous_games_not_attached(self):
        with tempfile.TemporaryDirectory() as d:
            public = Path(d)
            for folder,doc in [('league',dict(code='NBA',season='2026',rows=[self.game,self.game])),
                               ('details',dict(games={self.detail['id']:self.detail}))]:
                path = public/'center/data'/folder/'NBA'/'2026.json.gz'
                path.parent.mkdir(parents=True)
                path.write_bytes(gzip.compress(json.dumps(doc).encode()))
            deep.attach_venues(public,'basketball',[self.row],[])
            self.assertEqual(self.row['home'],'unknown')


class CalendarSeasonTests(unittest.TestCase):
    def test_only_one_confirmed_edition_and_no_overwrite(self):
        event = dict(id='open-2026', name='2026 Korea Open', provider='Badminton API',
                     status='finished',dateStatus='confirmed_range',country='KOR',
                     **{'from':'2026-11-03','to':'2026-11-08'})
        fixture = dict(date='2026-11-03',league='Korea Open, Mixed Doubles',country='Korea',season='')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def check(events,**changes):
                doc = dict(schema=1,seasons={'2026':dict(events=events)})
                (root/'badminton-season-calendar.json').write_text(json.dumps(doc))
                row = dict(fixture,**changes)
                deep.attach_badminton_seasons(root,[row],[dict(note='source')])
                return row['season']

            self.assertEqual(check([event]),'2026')
            self.assertEqual(check([event],league='Korea Open, MS',country='World'),'2026')
            self.assertEqual(check([event],season='other'),'other')
            self.assertEqual(check([event],date='2026-11-09'),'')
            self.assertEqual(check([event],country='India'),'')
            self.assertEqual(check([event],league='Korea Open 2024, MS'),'')
            self.assertEqual(check([event,dict(event,id='other')]),'')
            self.assertEqual(check([dict(event,dateStatus='provisional')]),'')
            self.assertEqual(check([dict(event,status='cancelled')]),'')


class ShippedDataTests(unittest.TestCase):
    def test_shipped_venue_proofs_replay(self):
        public = deep.ROOT/'dist'
        for sport in ('basketball','volleyball'):
            rows = deep.load(public/'research-data'/f'deep-{sport}.json.gz')['rows']
            expected = [(r['home'],r.get('venueRef')) for r in rows]
            for row in rows:
                if row.pop('venueRef',None):
                    row['home'] = 'unknown'
            deep.attach_venues(public,sport,rows,[])
            self.assertEqual([(r['home'],r.get('venueRef')) for r in rows],expected)

    def test_integrity(self):
        for sport in deep.SPORTS:
            path = deep.ROOT/'dist'/'research-data'/f'deep-{sport}.json.gz'
            self.assertLessEqual(path.stat().st_size,deep.MAX_BYTES)
            doc = deep.load(path)
            self.assertEqual((doc['schema'],doc['sport']),(1,sport))
            self.assertTrue(deep.instant(doc['generatedAt']))
            self.assertTrue(doc['sources'])
            ids = set()
            markets = Counter()
            n_periods = 0
            for r in doc['rows']:
                key = r['provider'],r['id']
                self.assertNotIn(key,ids)
                ids.add(key)
                self.assertNotEqual(r['ak'],r['bk'])
                self.assertTrue(r['a'] and r['b'] and r['league'])
                self.assertIn(r['home'],('a','b','unknown','neutral'))
                self.assertIn(r['kind'],('league','tournament','cup','unknown'))
                if r['periods']:
                    n_periods += 1
                    score = list(map(sum,zip(*r['periods']))) if sport in ('football','basketball') else [
                        sum(p[i]>p[1-i] for p in r['periods']) for i in range(2)]
                    self.assertEqual(score,r['score'])
                if r['provider'] in ('OpenLigaDB','OpenFootball'):
                    self.assertEqual(len(r['periods']),2)
                    self.assertFalse(r['quotes'])
                for q in r['quotes']:
                    markets[q['market']] += 1
                    self.assertEqual(len(q['prices']),len(deep.LEGS[q['market']]))
                    self.assertTrue(all(1<v<100000 for v in q['prices']))
                    self.assertLess(deep.instant(q['at']),deep.instant(r['start']))
                    self.assertEqual(deep.instant(r['start']).astimezone(deep.TH).date().isoformat(),r['date'])
                    self.assertTrue(q['book'] and q['provider'])
                    self.assertIn(q['phase'],('open','close','snapshot'))
            self.assertTrue(n_periods,sport)
            self.assertTrue(markets,sport)
            if sport=='football':
                self.assertTrue({'1x2','dc','ah','ou'} <= markets.keys())


if __name__=='__main__':
    unittest.main()
