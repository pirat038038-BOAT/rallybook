"""Offline checks of basketball scope, phase and market replay."""
from copy import deepcopy
import datetime as dt
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
P = runpy.run_path(str(HERE/'project-priority-daily-odds.py'))
MO, M = P['MOVI'], P['BASKET']
D = runpy.run_path(str(HERE/'refresh-sports-daily.py'))
NOW = dt.datetime.fromisoformat('2026-12-26T08:00Z')
DAY = '2026-12-26'
START = DAY+'T21:00:00+07:00'


def fixture():
    mid='a'*24
    return dict(id='betapilive-basketball-'+mid,provider='Betapilive',a='Phoenix Hagen',b='Loewen Braunschweig',
                aId='b'*24,bId='5ab1fcfe494765f3ca2cf9ce',competition='Germany. BBL',country='Germany',
                gender='',discipline='teams',date=DAY,time='21:00',start=START,status='scheduled',
                source='https://stats.betapilive.com/basketball/match/phoenix-hagen-braunschweig-'+mid,
                score=[None,None],prices=[None,None],checkedAt=NOW.isoformat())


class Market(unittest.TestCase):
    def setUp(self):
        self.r = fixture()
        self.m = dict(id='12345',home='Braunschweig',away='Phoenix Hagen',league='Germany Bundesliga',
                      kickoff_utc=DAY+'T14:00:00+00:00')
        source=dict(sourceMatchId=self.m['id'],**MO['source_signature'](self.m),
                    state='review_only',reason='participant_or_kickoff_mismatch')
        self.catalog=dict(sport='basketball',checkedAt=NOW.isoformat(),sourceCatalog=[source])
        self.board=dict(sport='basketball',date=DAY,matches=[self.r])
        t=(NOW-dt.timedelta(hours=3)).isoformat()
        base=dict(a=self.m['home'],b=self.m['away'],matchId=MO['supplemental_id']('basketball',self.m),
                  sourceMatchId=self.m['id'],source=M['SOURCE'],provider='MoviOdds',phase='source_display',
                  bookmaker='bet365',market='moneyline',period='match',unit='winner',checkedAt=t,quotedAt=t,
                  downloadedAt=t,observationBasis='market_polled_at')
        self.legs=[dict(base,selection=k,sourceSelectionId=str(i+1),price=1.5+i) for i,k in enumerate('AB')]

    def project(self, legs=None):
        a=dict(sport='basketball',date=DAY,records=self.legs if legs is None else legs)
        return P['project'](self.board,a,'basketball',DAY,NOW,self.catalog)[0]['matches'][0]

    def test_bound_retained_pair(self):
        row=self.project()
        self.assertEqual(row['prices'],[2.5,1.5])
        q=row['priceInfo']
        self.assertEqual(q['rowBinding'],M['binding'](self.r))
        self.assertEqual(q['checkedAt'],self.legs[0]['checkedAt'])
        self.assertTrue(q['retainedPrematch'])
        self.assertEqual(self.r['prices'],[None,None])
        self.assertNotIn('stage',self.legs[0])
        self.board['matches']=[row]
        self.assertEqual(self.project(),row)

    def test_rejection(self):
        for patch in [dict(selection='A'),dict(sourceSelectionId='1'),dict(price=0),dict(bookmaker='Other'),
                      dict(phase='live'),dict(period='quarter'),dict(checkedAt=NOW.isoformat()),
                      dict(suspended=True),dict(a='Other'),dict(downloadedAt=START),dict(sourceMatchId='7'),
                      dict(identityVerified=False),dict(dailyBinding={'id':'OTHER'}),dict(observationBasis='last_price_change')]:
            self.assertEqual(self.project([self.legs[0],dict(self.legs[1],**patch)]), self.r, patch)
        self.assertEqual(self.project(self.legs+[dict(self.legs[0],price=2.1)]), self.r)
        self.catalog['sourceCatalog'][0]['kickoffUtc']=DAY+'T14:00:01Z'
        self.assertEqual(self.project(),self.r)

    def test_scope_and_collisions(self):
        resolve=lambda ms,rs:MO['resolve_board'](ms,rs,'basketball',{})[1]
        self.assertTrue(resolve([self.m],[self.r])['12345']['_movioddsReversed'])
        for patch in [dict(sourceConflicts=True),dict(country='Italy'),dict(competition='Germany. Cup'),
                      dict(bId='c'*24),dict(gender='women'),dict(kickoffConfirmed=False),dict(ageGroup='U18')]:
            self.assertFalse(resolve([self.m],[dict(self.r,**patch)]),patch)
        self.assertFalse(resolve([self.m,self.m],[self.r]))
        self.assertFalse(resolve([self.m,dict(self.m,id='2')],[self.r]))
        self.assertFalse(resolve([self.m],[self.r,self.r]))

    def test_live_needs_live_fixture(self):
        r=dict(self.r,start=DAY+'T14:10:00+07:00',time='14:10',status='live')
        self.board['matches']=[r]
        t=(NOW-dt.timedelta(minutes=2)).isoformat()
        legs=[dict(q,matchId=r['id'],a=r['a'],b=r['b'],stage='inplay',phase='live',period='match-inplay',
                   dailyBinding=M['binding'](r),checkedAt=t,downloadedAt=t,quotedAt=t) for q in self.legs]
        row=self.project(legs)
        self.assertEqual(row['prices'],[1.5,2.5])
        self.assertEqual(row['priceInfo']['stage'],'inplay')
        self.assertEqual(self.project([dict(q,quotedAt=DAY+'T06:58Z') for q in legs])['prices'],[None,None])
        self.assertEqual(row['score'],r['score'])
        for patch in (dict(status='scheduled'),dict(status='completed'),dict(checkedAt=DAY+'T06:00Z')):
            self.board['matches']=[dict(r,**patch)]
            self.assertEqual(self.project(legs)['prices'],[None,None])

    def test_raw_market_and_catalog_conflicts(self):
        q=dict(group_name='Game',group_id='1453',phase='prematch',line='Winner',odds_dec=2.2,
               side='home',label='home',sel_id='1',ts=NOW.isoformat(),fixture_id=self.m['id'])
        r=MO['resolve_board']([self.m],[self.r],'basketball',{})[1]['12345']
        raw=lambda quote,match:MO['market_row'](quote,match,r,'basketball',NOW)
        self.assertEqual(raw(q,self.m)['selection'],'B')
        for patch in (dict(conflict=True),dict(sourceConflicts=True),dict(identityVerified=False),
                      dict(in_play=True),dict(inPlay=True),dict(sameBookmaker=False),dict(dailyBinding={})):
            self.assertIsNone(raw(dict(q,**patch),self.m),patch)
            self.assertIsNone(raw(q,dict(self.m,**patch)),patch)
        src=self.catalog['sourceCatalog'][0]
        for patch in (dict(country='Argentina'),dict(gender='women'),dict(kickoffConfirmed=False),
                      dict(ageGroup='U18'),dict(sourceConflicts=True),dict(identityVerified=False)):
            self.catalog['sourceCatalog']=[dict(src,**patch)]
            self.assertEqual(self.project(),self.r,patch)
        other=dict(self.r,b='Braunschweig',bId='d'*24,id='betapilive-basketball-'+'e'*24,
                   source=self.r['source'][:-24]+'e'*24)
        _,links,errors=MO['resolve_board']([self.m],[self.r,other],'basketball',{})
        self.assertFalse(links)
        self.assertEqual(errors['12345'],'ambiguous_basketball_fixture')

    def test_week(self):
        dates=P['scope'](NOW,'basketball')
        self.assertEqual((len(dates), dates[-1]), (8,'2027-01-02'))
        with TemporaryDirectory() as tmp:
            dist=Path(tmp)
            payload={'matches':[]}
            for n in (7,8):
                day=str(dt.date.fromisoformat(DAY)+dt.timedelta(days=n))
                row=dict(self.r,date=day,start=day+START[10:])
                MO['save'](dist/'sports-daily/basketball'/f'{day}.json.gz',
                           dict(date=day,sport='basketball',matches=[row]))
                payload['matches'].append(dict(self.m,id=str(n),kickoff_utc=day+'T14:00Z',quotes=[]))
            result=MO['import_board'](payload,'basketball',NOW,dist)
            self.assertEqual(result['matched'],1)
            self.assertEqual(result['supplementalMatches'],0)

    def test_season(self):
        stage=dict(id='a'*24,title=self.r['competition'],seasonTitle='2026/2027',tournament=dict(stageId='a'*24))
        g=dict(id='b'*24,slug='club',sportId=D['EXPANDED']['SPORT_IDS']['basketball'],stage=stage,
               status='scheduled',startsAt=dt.datetime.fromisoformat(START).timestamp(),
               home=dict(id=self.r['aId'],title=self.r['a']),away=dict(id=self.r['bId'],title=self.r['b']))
        normalize=lambda patch:D['EXPANDED']['beta_normalize'](g,dict(stage,**patch),'basketball',NOW.isoformat())
        self.assertEqual(normalize({})['season'],'2026/2027')
        for patch in (dict(seasonTitle='2025/2026'),dict(id='b'*24),dict(title='Other'),dict(tournament={})):
            self.assertNotIn('season',normalize(patch))

    def test_short_pause_and_cap(self):
        now=NOW.astimezone(M['TZ'])
        until=now-dt.timedelta(seconds=2)
        day=now.date()
        job=('beta','basketball',None,None,day)
        calls=[]
        def fetch(j):
            calls.append(j)
            return 'basketball',[self.r],dict(provider='Betapilive',date=DAY,status='partial')
        def attempt(pause,used,remaining=22):
            reports=[dict(provider='Betapilive',date=DAY,status='failed',
                          error='Source frequency limit; retry after '+pause.isoformat())]
            state=lambda:{'stats.betapilive.com':{'requests':used,'retryAfter':pause.timestamp()}}
            return D['resume_basketball_board']([job],day,fetch,reports,[],state,now,remaining)
        self.assertFalse(attempt(until,8))
        self.assertFalse(attempt(now+dt.timedelta(seconds=1),5))
        self.assertFalse(attempt(until,5,0))
        self.assertTrue(attempt(until,6))
        self.assertEqual(calls,[job])


if __name__=='__main__':
    unittest.main()
