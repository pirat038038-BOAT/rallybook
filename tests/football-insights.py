"""Offline integration checks for match evidence and football analytics."""
from io import BytesIO
from pathlib import Path
import gzip
import json
import runpy
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[1]


def module(name):
    return runpy.run_path(str(ROOT/'scripts'/(name+'.py')))


I=module('football-insights')
E=module('football-match-evidence')
S=module('football-open-events')
C=module('football-climate')
R=module('stage-football-career')


def fixture(**changes):
    return dict(id='23',feed='eng.1',season='2025/26',aId='44',bId='55',a='North',b='South',
                score=[2,1],day='2026-02-20',start='2026-02-20T15:30:00Z',venue='Main Stadium')|changes


def event(kind,idx,team=11,x=48,period=1,**props):
    return dict(type={'name':kind},id=idx,period=period,team={'id':team},location=[x,25])|props


def shot(idx,team=11,xg=.40,outcome='Goal',period=1):
    return event('Shot',idx,team,period=period,shot={'statsbomb_xg':xg,'outcome':{'name':outcome}})


def end():
    return event('Half End','end',period=2)


class MatchEvidence(TestCase):
    def test_stats_bound_to_team_and_missing_values(self):
        def line(**stats):
            return [{'name':key,'displayValue':value}for key,value in stats.items()]
        sheets=[dict(team={'id':55},formation='3-5-3',coach={'displayName':'Away coach'}),
                dict(team={'id':44},formation='4-2-3-1')]
        teams=[dict(team={'id':55},statistics=line(possessionPct='101%',wonCorners='0',totalShots='—')),
               dict(team={'id':66},statistics=line(possessionPct='90%')),
               dict(team={'id':44},statistics=line(possessionPct='52.7%',totalShots='10',expectedGoals='1.21'))]
        packet=E['evidence'](dict(rosters=sheets,boxscore={'teams':teams}),fixture())
        self.assertEqual(packet['manager'],[None,'Away coach'])
        self.assertEqual(packet['formation'],['4-2-3-1',None])
        self.assertEqual(packet['stats'],[dict(poss=52.7,shots=10,xg=1.21),dict(corners=0)])
        self.assertEqual(E['evidence']({},fixture()),{})

    def test_highlight_origin_and_id(self):
        url='https://www.espn.com/video/clip/_/id/710'
        def clip(href,identifier='710',source='espn',headline='Match highlights'):
            return dict(links={'web':{'href':href}},id=identifier,source=source,headline=headline)
        clips=[clip(url),clip(url,'720'),clip(url,source='outside'),
               clip(url.replace('.com/','.com.example/')),clip(url,headline='Coach interview')]
        result=E['evidence'](dict(videos=clips),fixture())
        self.assertEqual([x['url']for x in result['highlights']],[url])

    def test_market_pair_requires_consistent_provider(self):
        raw=dict(id='E0/9',date='2026-02-20',stats=dict(sot=[0,None],possession=[56,44]))
        for book in ('DK','ESPN','Avg','B365'):
            game=fixture()
            I['local_game'](game,raw|dict(odds=[{book:[1.7,3.3,4.2,-1,1.84]}, {book:[1.6,3.7,5.5]}]))
            self.assertEqual(game['price']['open'],[1.7,3.3,4.2])
            self.assertEqual(game['price']['close'],[1.6,3.7,5.5])
            self.assertEqual(game['stats'],[dict(onTarget=0,poss=56),dict(poss=44)])
        game=fixture()
        I['local_game'](game,raw|dict(odds=[{'Avg':[1.6,3.2,4.6]}, {'B365':[1.8,3.2,4.2]}]))
        self.assertEqual(len(set(game['price'])&{'open','close'}),1)
        missing=fixture()
        I['local_game'](missing,raw|dict(odds=[{'DK':[1.2,None,6]}, {'Avg':[1,2,3]}]))
        self.assertNotIn('price',missing)

    def test_formation_eligibility(self):
        game=fixture()
        I['local_game'](game,{'formation':['4-4-2','4-3-2']})
        self.assertEqual(game.get('formation'),['4-4-2',None])

    def test_prior_rank_boundaries(self):
        meta=dict(basis='observed_pre_kickoff',teamIds=['44','55'],ranks=[1,8],
                  checkedAt='2026-02-20T15:29:59Z',start='2026-02-20T15:30:00Z')
        def recorded(delta,conflict=False,**overrides):
            game=fixture(**overrides)
            row=dict(provider='ESPN',sourceConflicts=conflict,id='espn-football-23',preKickoffRanks=meta|delta)
            I['pre_ranks']([game],[row])
            return game.get('rank')
        self.assertEqual(recorded({}),[1,8])
        self.assertEqual(recorded(dict(checkedAt='2026-02-13T15:30:00Z')),[1,8])
        for invalid in [dict(checkedAt=meta['start']),dict(checkedAt='2026-02-20T15:30:01Z'),
                        dict(checkedAt='2026-02-13T15:29:59Z'),dict(teamIds=['55','44']),
                        dict(ranks=[True,8]),dict(ranks=[0,8]),dict(basis='current')]:
            self.assertIsNone(recorded(invalid))
        self.assertIsNone(recorded({},conflict=True))
        self.assertIsNone(recorded({},id='24'))
        self.assertIsNone(recorded(dict(start='2026-02-20T15:30',checkedAt='2026-02-20T14:30'),
                                   start='2026-02-20T15:30'))

    def test_same_day_ratings_frozen_and_leagues_isolated(self):
        first=fixture()
        next_day=fixture(day='2026-02-21')
        other=fixture(feed='eng.fa',day='2026-02-21')
        simultaneous=fixture(score=[0,0])
        I['elo']([next_day,first,simultaneous,other])
        for row in (first,simultaneous,other):
            self.assertEqual(row['elo'],[1500,1500])
        self.assertEqual(next_day['elo'],[1510,1490])
        self.assertEqual(I['feed'](dict(id='FAC/2025/23')),'eng.fa')
        self.assertEqual(I['feed'](dict(id='WSL/2526/5')),'eng.w.1')

    def test_eligible_roles_and_explicit_season_groups(self):
        roles=R['lineup_role']
        self.assertEqual(roles({},True,[]),'bench')
        self.assertEqual(roles({},False,[]),'listed')
        self.assertEqual(roles({'dnp':True},True,[]),'unused')
        self.assertEqual(roles({'in':'77'},True,[]),'sub')
        self.assertEqual(roles({},False,[{'type':'goal'}]),'played')
        games=[fixture(),fixture(season='2024/25'),fixture(feed='eng.fa'),fixture()]
        logs=[[0,0,dict(role='starter')],[1,0,dict(role='unused')],
              [2,0,dict(role='played')],[3,1,dict(role='sub')]]
        rows=[['44','2025-26','eng.1'],['44','2024-25','eng.1']]
        self.assertEqual(R['player_seasons'](games,logs,rows),[['44','2024/25',0],['44','2025/26',2],['55','2025/26',1]])

    def test_position_totals_keep_unknown_and_unused_separate(self):
        games=[fixture(),fixture(id='26')]
        logs={
            '1':[[0,0,dict(role='starter',position='ST',goals=0,shots=2)]],
            '2':[[0,0,dict(role='sub',position='CF',goals=1,assists=0)]],
            '3':[[0,0,dict(role='unused',position='CF',goals=0,assists=0,shots=0)]],
            '4':[[0,1,dict(role='played',position='GK',assists=1)]],
            '5':[[1,1,dict(role='bench',position='D')]],
            '6':[[1,1,dict(role='starter',position='SUB')]],
        }
        with patch.dict(I['enrich'].__globals__,read=lambda path:{}):
            I['enrich'](SimpleNamespace(games=games,logs=logs),[])
        # Every sum has a separate denominator of participants with a recorded value.
        self.assertEqual(games[0]['units'][0][3],[2,1,2,0,1,2,1])
        self.assertEqual(games[0]['units'][1][0],[1,0,0,1,1,0,0])
        self.assertIsNone(games[0]['units'][0][0])
        self.assertNotIn('units',games[1])

    def test_goal_clock_and_sheet_isolation(self):
        games=[fixture(score=[1,1],stats=[{'shots':12},{}]),fixture(id='24',score=[2,0])]
        logs={str(n):[[0,0,dict(role='starter')]]for n in range(11)}
        logs['0'][0][2]['events']=[dict(type='goal',minute='45+2')]
        logs['1'][0][2]['events']=[dict(type='own',minute='64')]
        logs['2'].append([1,0,dict(role='sub',events=[dict(type='penalty',minute='82')])])
        def read(path):
            return {'23':dict(stats=[{'shots':10,'saves':2},{'fouls':8}])}if path.name=='match-extra.json.gz' else {}
        with patch.dict(I['enrich'].__globals__,read=read):
            I['enrich'](SimpleNamespace(games=games,logs=logs),[])
        self.assertEqual(games[0]['xi'],[True,False])
        self.assertEqual(games[0]['stats'][0]['saves'],2)
        self.assertEqual(games[0]['stats'][1]['fouls'],8)
        self.assertEqual(games[0]['timed'],[[[45,0]],[[64,0]]])
        for field in ('xi','timed','stats'):
            self.assertNotIn(field,games[1])


class OpenEvents(TestCase):
    def test_vectors_locations_shot_link_and_denominator(self):
        events=[
            event('Pass','p1',team=22,x=72),event('Pass','p2',team=22,x=73),
            event('Pass','p3',team=22,x=12),event('Pass','p4',team=22,x=50),
            event('Pass','p5',team=22,x=90,**{'pass':{'assisted_shot_id':'s1'}}),
            event('Pass','p6',x=91,**{'pass':{'assisted_shot_id':'s1'}}),
            event('Pass','p7',x=92,**{'pass':{'assisted_shot_id':'s1'}}),
            event('Interception','a',x=48),event('Foul Committed','b',x=47),
            event('Duel','c',x=60,duel={'type':{'name':'Tackle'}}),
            event('Duel','d',x=50,duel={'type':{'name':'Aerial Lost'}}),
            event('Pressure','e',x=49),shot('s1'),shot('s2',team=22,outcome='Saved',xg=.13),end()]
        rows=S['vectors'](events,[11,22],[1,0])
        self.assertEqual(rows[0],dict(xg=.4,xa=.4,xga=.13,ppda=1.5))
        self.assertEqual(rows[1],dict(xg=.13,xa=0,xga=.4,ppda=None))

    def test_shootout_exclusion_and_no_inference(self):
        events=[shot('s1'),event('Own Goal For','own',team=22),shot('s2',period=5),end()]
        self.assertEqual(S['vectors'](events,[11,22],[1,1])[0]['xg'],.4)
        for invalid in [events[:-1],[end()],[shot('s1',xg=None),end()],
                        [shot('s1',xg=True),end()],[shot('s1',xg=1.5),end()]]:
            self.assertIsNone(S['vectors'](invalid,[11,22],[1,0]))
        self.assertIsNone(S['vectors'](events,[11,22],[1,0]))
        self.assertIsNone(S['vectors'](events,[11,11],[1,1]))

    def test_advanced_match_by_competition_date_and_ordered_sides(self):
        record=[725,'eng.1','2026-02-19','North','South',[2,1],[{'xg':1.4},{'xg':.4}]]
        games=[fixture(),fixture(day='2026-02-21'),fixture(feed='eng.w.1'),
               fixture(score=[1,2]),fixture(a='South',b='North')]
        with patch.dict(I['advanced'].__globals__,read=lambda f:[record]):
            I['advanced'](games)
        self.assertEqual(games[0]['sb'],725)
        self.assertTrue(all('sb'not in g for g in games[1:]))
        with patch.dict(I['advanced'].__globals__,read=lambda f:[record,record]):
            duplicate=fixture()
            I['advanced']([duplicate])
            self.assertNotIn('sb',duplicate)


    def test_reject_one_period_and_duplicate_shots(self):
        half=event('Half End','end-of-first-half',period=1)
        self.assertIsNone(S['vectors']([shot('a'),half],[11,22],[1,0]))
        self.assertIsNone(S['vectors']([shot('a'),half,shot('a',period=2),end()],[11,22],[2,0]))
        shootout_pass=event('Pass','pass',period=5,**{'pass':{'assisted_shot_id':'a'}})
        result=S['vectors']([shot('a'),half,shootout_pass,end()],[11,22],[1,0])
        self.assertEqual(result[0]['xa'],0)

    def test_half_time_constrained_by_full_time(self):
        ref=fixture()
        I['local_game'](ref,dict(ht=[2,0]))
        self.assertEqual(ref['ht'],[2,0])
        for invalid in ([2,2],[1,True],[-1,0],['0','0'],[0,1,2]):
            g=fixture()
            I['local_game'](g,dict(ht=invalid))
            self.assertNotIn('ht',g)
        no_final={}
        I['local_game'](no_final,dict(ht=[0,0]))
        self.assertNotIn('ht',no_final)

    def test_coaches_match_competition_clubs_score_and_edition(self):
        packet={'clubs':{'7':['44'],'8':['55']},'games':[[151,'2026-02-19','GB1',2025,'7','8',2,1]]}
        evidence={'151':[['Coach A','Coach B'],['4-4-2','5-4-1']]}
        def read(path):
            return packet if path.name=='open.json.gz' else evidence
        cases=[fixture(),fixture(season='2024/25'),fixture(bId='99'),fixture(score=[1,2]),
               fixture(feed='eng.fa'),fixture(day='2026-02-21')]
        with patch.dict(I['manager_data'].__globals__,read=read):
            I['manager_data'](cases)
            self.assertEqual(cases[0]['staffEvidence'],151)
            self.assertTrue(all('manager' not in case for case in cases[1:]))
            packet['games'].append([152,'2026-02-20','GB1',2025,'7','8',2,1])
            evidence['152']=evidence['151']
            ambiguous=fixture()
            I['manager_data']([ambiguous])
            self.assertNotIn('manager',ambiguous)


class HistoricalClimate(TestCase):
    clubs={'44':{'stadium':{'name':'Main Stadium','lat':10.86,'lon':115.26}}}

    def test_stadium_kickoff_timezone_and_neutral(self):
        query=C['query']
        self.assertEqual(query(fixture(),self.clubs),(10.86,115.26,'2026-02-20T16:00'))
        self.assertEqual(query(fixture(start='2026-02-21T00:12+07:00'),self.clubs)[2],'2026-02-20T17:00')
        self.assertEqual(query(fixture(start='2026-01-01T23:40Z'),self.clubs)[2],'2026-01-02T00:00')
        for changes in [dict(venue='Other ground'),dict(venue=''),dict(neutral=True),dict(aId='45'),
                        dict(start='2026-02-20T15:30:00')]:
            self.assertIsNone(query(fixture(**changes),self.clubs))
        self.assertIsNone(query(fixture(),{'44':{'stadium':{'name':'Main Stadium','lat':98,'lon':56}}}))

    def test_observed_hour_and_invalid_measurements(self):
        payload=dict(latitude=10.86,longitude=115.26,utc_offset_seconds=0,
                     hourly={'time':['a','b','c','d','e'],'precipitation':[0,0,0,-1,1],
                             'temperature_2m':[-4.2,None,95,14.4,21.4],
                             'wind_speed_10m':[12.4,11,10,12,False]})
        def result(**changes):
            return BytesIO(json.dumps(payload|changes).encode())
        def read():
            return C['hourly'](10.86,115.26,'2026-02-01','2026-02-02')
        with patch('urllib.request.urlopen',return_value=result()):
            self.assertEqual(read(),{'a':{'temp':-4.2,'rain':0,'wind':12.4}})
        for invalid in [dict(latitude=50),dict(utc_offset_seconds=3600)]:
            with patch('urllib.request.urlopen',return_value=result(**invalid)):
                self.assertEqual(read(),{})

    def test_refresh_preserves_prior_and_limits_requests(self):
        data={C['DIR']+'clubs.json.gz':I['pack'](self.clubs),
              C['DIR']+'games.json.gz':I['pack']({'games':[fixture(start='2019-02-20T15:30:00Z')]}),
              C['FILE']:I['pack']({'4':{'temp':21}})}
        def mocked(*args):
            return {'2019-02-20T16:00':{'temp':-4.2,'rain':0,'wind':1.4}}
        with patch.dict(C['refresh'].__globals__,hourly=mocked),patch('time.sleep'):
            updates=C['refresh'](data.get)
            out=json.loads(gzip.decompress(updates[C['FILE']]))
            self.assertEqual(out['4'],{'temp':21})
            self.assertEqual(out['23']['hour'],'2019-02-20T16:00')
            self.assertEqual(C['refresh']((data|updates).get),{})

        def unavailable(*args):
            raise HTTPError('https://example.test',429,'Too many requests',{'Retry-After':'96000'},None)
        with patch.dict(C['refresh'].__globals__,hourly=unavailable),patch('time.sleep'):
            blocked=C['refresh'](data.get)
            self.assertNotIn(C['FILE'],blocked)
            cp=json.loads(blocked[C['CLOCK']])
            self.assertGreaterEqual(cp['next']-cp['checked'],96000)


if __name__=='__main__':
    main()
