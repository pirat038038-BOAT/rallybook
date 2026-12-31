"""Offline identity, role, score and provenance checks for career packets."""
from pathlib import Path
import gzip
import json
import runpy
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import time


module = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/football-career-games.py'))
normalize = module['normalize']
expected = ['eng.1','2026-08-10T14:00Z','364',1,'359',0]


def person(n):
    used = n <= 11 or n == 12
    row = {'athlete':{'id':str(n),'displayName':'Name '+str(n)}, 'jersey':str(n),
           'starter':n <= 11, 'subbedIn':n==12,'subbedOut':n==5,
           'stats':[{'name':'appearances','value':int(used)},
                    {'name':'totalGoals','value':int(n==12)},
                    {'name':'ownGoals','value':0}], 'plays':[]}
    if n in (12,5):
        row['plays'].append({'substitution':True,'clock':{'displayValue':"75'"}})
    if n==12:
        row['plays'].append({'scoringPlay':True,'didScore':True,'penaltyKick':True,
                             'clock':{'displayValue':"90'+3'"}})
    return row


def example():
    c = dict(id='912',date=expected[1],status={'type':{'completed':True,'name':'STATUS_FULL_TIME'}},
             competitors=[])
    d = {'header':{'id':'912','league':{'slug':'eng.1','name':'English Premier League'},
                   'season':{'year':2026},'competitions':[c]},
         'gameInfo':{'officials':[{'order':1,'fullName':'Example Ref'}],
                     'venue':{'fullName':'Example stadium','address':{'city':'Liverpool'}}},
         'rosters':[]}
    for side,tid,club,goals in (('home','364','Liverpool',1),('away','359','Arsenal',0)):
        team = {'id':tid,'displayName':club}
        c['competitors'].append(dict(id=tid,team=team,score=str(goals),homeAway=side))
        players = [person(n) for n in range(1,14)]
        if side=='away':
            for p in players:
                p['athlete']['id'] = str(int(p['athlete']['id'])+20)
                p['stats'][1]['value'] = 0
            players[11]['plays'].pop()
        d['rosters'].append(dict(team=team,homeAway=side,roster=players))
    return d


class Career(unittest.TestCase):
    def test_substitution_event(self):
        roster=[person(5),person(12)]
        event=dict(type=dict(type='substitution'),team=dict(id='364'),clock=dict(displayValue="75'"),
                   participants=[dict(athlete=dict(id=k)) for k in ('12','5')])
        def witnessed(*events):return module['witnessed_substitutions'](roster,events,'364')
        self.assertEqual(witnessed(event),{'12'})
        self.assertFalse(witnessed(event,event))
        self.assertFalse(witnessed(event|{'team':{'id':'359'}}))
        self.assertFalse(witnessed(event|{'clock':{'displayValue':"77'"}}))
        roster[1]['stats'][0]['value']=0
        with self.assertRaises(ValueError):module['player'](roster[1],'364')
        sub=module['player'](roster[1],'364',witnessed(event))
        self.assertEqual((sub['subEvidence'],sub['role']),('event','sub'))
        bench=person(13)
        bench['stats'][0]['value']=1
        self.assertEqual(module['player'](bench,'364')['role'],'bench')

    def test_match(self):
        g = normalize(example(),'912',expected)
        start,sub,unused = (g['players'][n] for n in (4,11,12))
        self.assertEqual((g['season'],g['referee'],g['venue']),('2026/27','Example Ref','Example stadium'))
        self.assertEqual((start['role'],start['exit']),('starter','75'))
        self.assertEqual((sub['role'],sub['enter'],sub['goals']),('sub','75',1))
        self.assertEqual(sub['events'],[dict(type='penalty',minute='90+3')])
        self.assertEqual(unused['role'],'unused')
        self.assertNotIn('assists',unused)
        self.assertNotIn('enter',unused)

    def test_own_assists_misses(self):
        p = person(12)
        p['stats'][1]['value'] = 0
        p['stats'][2]['value'] = 1
        p['plays'].extend([dict(scoringPlay=True,didAssist=True),dict(scoringPlay=False,penaltyKick=True)])
        p['plays'][1]['ownGoal'] = True
        p['plays'][1]['penaltyKick'] = False
        r = module['player'](p,'364')
        self.assertEqual(r['events'],[dict(type='own',minute='90+3')])
        self.assertEqual((r['goals'],r['own']),(0,1))

    def test_inconsistent(self):
        for k,w in enumerate(['eng.2','2026-08-09T14:00Z','366',2,'361',1]):
            bad = expected.copy()
            bad[k] = w
            with self.assertRaises(ValueError):
                normalize(example(),'912',bad)
        with self.assertRaises(ValueError):
            normalize(example(),'913',expected)
        for replacement in ({'starter':True},{'subbedIn':False},{'athlete':{'id':'2','displayName':'x'}},
                            {'stats':[{'name':'totalGoals','value':2}]}):
            d = example()
            d['rosters'][0]['roster'][11].update(replacement)
            with self.assertRaises(ValueError):
                normalize(d,'912',expected)

    def test_source_match(self):
        csv = b'Div,HomeTeam,AwayTeam,FTHG,FTAG,Date,Time,Referee\n'
        row = b'E0,Liverpool,Arsenal,1,0,10/08/2026,15:00,Ref X\n'
        g = normalize(example(),'912',expected)
        module['augment'](g,module['read_refs'](csv+row))
        self.assertEqual(g.pop('referee'),'Example Ref')
        module['augment'](g,module['read_refs'](csv+row+row))
        self.assertNotIn('referee',g)
        module['augment'](g,module['read_refs'](csv+row))
        self.assertEqual(g['referee'],'Ref X')
        self.assertEqual(g['refereeSource'],module['REF_SOURCE'])

    def test_refresh_rotates_bounded_and_retains(self):
        one = normalize(example(),'912',expected)
        roster_path = 'data/athletes/rosters.json.gz'
        archive = 'dist/sports-detail/football/history.json.gz'
        source = {module['FILE']:module['packed']({'912':one}),
                  roster_path:gzip.compress(json.dumps({'soccer/eng.1/teams/'+str(n):[]
                                                       for n in (1,2,3,4,5,6)}).encode())}
        seen = []
        def cycle(feed,tid,now):
            seen.append(tid)
            return []
        refresh = module['refresh']
        namespace = refresh.__globals__
        with patch.dict(namespace,scheduled=cycle),patch.object(Path,'write_bytes',side_effect=AssertionError):
            first = refresh(source.get)
            self.assertEqual(seen,['1','2','3'])
            self.assertEqual(set(first),{module['CHECKPOINT']})
            source.update(first)
            self.assertFalse(refresh(source.get))
            source[module['CHECKPOINT']] = b'{"cursor":3}'
            second = refresh(source.get)
            self.assertEqual(seen,['1','2','3','4','5','6'])
            self.assertEqual(json.loads(second[module['CHECKPOINT']])['cursor'],0)
        source.pop(roster_path)
        def candidate(mid):
            return dict(id='espn-football-'+mid,provider='ESPN',status='completed',
                        score=[1,0],start=expected[1],aId='364',bId='359',
                        tableKeys=['ESPN|soccer/eng.1|2026'])
        source[archive] = gzip.compress(json.dumps(dict(matches=[candidate(str(i))
                                                  for i in range(912,932)])).encode())
        def collect(url):
            mid = url.split('=')[-1]
            d = example()
            d['header']['id'] = mid
            d['header']['competitions'][0]['id'] = mid
            return json.dumps(d).encode()
        with patch.dict(namespace,fetch=collect),patch.object(Path,'write_bytes',side_effect=AssertionError):
            proposal = refresh(source.get)
            games = json.loads(gzip.decompress(proposal[module['FILE']]))['games']
            self.assertEqual(len(games),11)
            self.assertIn(one,games)
            self.assertIn(module['CHECKPOINT'],proposal)
        with patch.dict(namespace,fetch=lambda u: (_ for _ in ()).throw(
                    HTTPError(u,429,'',{'Retry-After':'86400'},None))):
            before = time.time()
            proposal = refresh(source.get)
            self.assertNotIn(module['FILE'],proposal)
            self.assertGreater(json.loads(proposal[module['CHECKPOINT']])['next'],before+86399)
        source['data/sports-source-backoff.json'] = b'{"site.api.espn.com":{"retryAfter":9999999999}}'
        self.assertFalse(refresh(source.get))

    def test_schedule_exact_club(self):
        raw = example()['header']['competitions'][0]
        data = dict(team=dict(id='364'),events=[dict(id='912',league=dict(slug='eng.1'),
                    season=dict(year=2026),competitions=[raw])])
        scheduled = module['scheduled']
        now = module['stamp'](expected[1])
        with patch.dict(scheduled.__globals__,fetch=lambda u:json.dumps(data).encode()):
            self.assertEqual(list(scheduled('eng.1','364',now)),[('912',expected)])
            self.assertFalse(list(scheduled('ita.1','364',now)))
            with self.assertRaises(ValueError):
                list(scheduled('eng.1','359',now))

    def test_continental_seasons(self):
        label = module['season_label']
        self.assertEqual(label('afc.champions',2022),'2022')
        self.assertEqual(label('afc.champions',2023),'2023/24')
        self.assertEqual(label('afc.cup',2019),'2019')
        self.assertEqual(label('uefa.champions',2021),'2021/22')
        for competition in module['CUPS']:
            raw = example()
            raw['header']['league']['slug'] = competition
            game = normalize(raw,'912',[competition,*expected[1:]])
            self.assertEqual(game['feed'],competition)
            self.assertEqual(game['season'],'2026/27')
            raw['header']['competitions'][0]['status']['type']['name']='STATUS_FINAL_PEN'
            with self.assertRaises(ValueError):
                normalize(raw,'912',[competition,*expected[1:]])

    def test_cups_rotate_by_team_and_feed(self):
        refresh = module['refresh']
        namespace = refresh.__globals__
        now = module['dt'].datetime.now(module['dt'].timezone.utc)
        recent = dict(id='912',feed='afc.champions',start=now.isoformat(),aId='7138',bId='17757')
        old = dict(id='913',feed='afc.cup',start='2018-03-01T13:45Z',aId='7138',bId='17757')
        source = {module['FILE']:module['packed']({'912':recent,'913':old})}
        seen = []
        def cycle(feed,tid,at):
            seen.append((feed,tid))
            return []
        with patch.dict(namespace,scheduled=cycle):
            proposal = refresh(source.get)
        self.assertEqual(set(proposal),{module['CHECKPOINT']})
        self.assertEqual(set(seen),{('afc.champions','7138'),('afc.champions','17757')})

    def test_published(self):
        with gzip.open(module['OUTPUT']) as f:
            games = json.load(f)['games']
        self.assertTrue(games)
        self.assertEqual(len(games),len({g['id'] for g in games}))
        for g in games:
            self.assertEqual(len(g['players']),len({p['id'] for p in g['players']}))
            self.assertEqual(g['source'],'https://www.espn.com/soccer/match/_/gameId/'+g['id'])
            for tid in (g['aId'],g['bId']):
                self.assertEqual(11,sum(r['role']=='starter' and r['teamId']==tid for r in g['players']))
            for p in g['players']:
                self.assertIn(p['teamId'],(g['aId'],g['bId']))
                self.assertIn(p['role'],('starter','sub','unused'))
                if p['role']=='unused':
                    self.assertFalse(p.get('events'))


if __name__=='__main__':
    unittest.main()
