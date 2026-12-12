import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from runpy import run_path
import tempfile
import unittest

import volleyball_daily_recovery_v411 as recovery

ROOT = Path(__file__).resolve().parents[1]
DRIVER = run_path(str(ROOT / 'scripts/recover-volleyball-daily-v411.py'))
NOW = datetime(2026, 12, 12, 9, tzinfo=timezone.utc)
FEED = 'volleyball/womens-college-volleyball'
LEAGUE = recovery.NCAA[FEED][1]
URL = recovery.scoreboard_url(FEED, '20261212')


def row():
    return dict(id='espn-volleyball-123', a='A', b='B', aId='10', bId='20', start='2026-12-12T18:30Z', date='2026-12-13',
                competition=LEAGUE, country='US', gender='women', discipline='teams', status='scheduled',
                provider='ESPN', source='https://www.espn.com/', checkedAt='2026-12-12T07:00Z',
                sourceContexts=[dict(provider='ESPN', feed=FEED, seasonYear=2026, teamIds=['10','20'],
                                     leagueName=LEAGUE, tableKey=f'ESPN|{FEED}|2026')])


def event():
    return dict(id='123', date=row()['start'], season={'year':2026}, competitions=[dict(
        id='123', date=row()['start'], timeValid=True, venue={'id':'100','fullName':'Arena'},
        competitors=[dict(homeAway='away',id='20',team={'id':'20'}),dict(homeAway='home',id='10',team={'id':'10'})],
        notes=[dict(type='event',headline='Championship - Regional Final')])])


def standings(team, timestamp='2026-12-10T08:00Z', scope='NCAA Division I'):
    return dict(teamId=team, checkedAt=timestamp, scope=scope, season='2026', seasonYear=2026, league=LEAGUE,
                gender='women', provider='ESPN', rank=int(team), points=0, wins=4, losses=1,
                views={'overall':{'played':5}}, source=recovery.ESPN+f'/apis/v2/sports/{FEED}/standings?season=2026')


class RecoveryTests(unittest.TestCase):
    def test_reviewed_cbv_final_recovers_sets_and_preserves_incomplete_result(self):
        evidence = json.loads((ROOT/'data/volleyball-v411-reviewed-cbv-final.json').read_text())['records'][0]
        sample = {**evidence['binding'], 'id':evidence['id'], 'start':evidence['start'], 'date':evidence['date'],
                  'status':'completed', 'score':['2','0'], 'periodScores':[[],[]], 'winner':1,
                  'checkedAt':'2026-12-12T02:38:23Z', 'source':'https://stats.betapilive.com/volleyball/match/suzano'}
        original = copy.deepcopy(sample)
        fields = recovery.fill_cbv_final(sample,evidence,NOW)
        self.assertEqual(set(fields),{'score','periodScores','season','round','venue','gender'})
        self.assertEqual(sample['score'],[3,0])
        self.assertEqual(sample['periodScores'],[[25,25,25],[16,17,17]])
        self.assertEqual(sample['supersededResult']['score'],['2','0'])
        self.assertEqual(sample['supersededResult']['checkedAt'],original['checkedAt'])
        self.assertEqual(recovery.fill_cbv_final(sample,evidence,NOW),[])
        for patch in ({'score':['3','1']},{'bId':'wrong'},{'start':'2026-12-12T00:15Z'},
                      {'periodScores':[[24],[15]]},{'gender':'women'},{'periodScoreConflict':True}):
            rejected = {**original,**patch}
            self.assertEqual(recovery.fill_cbv_final(rejected,evidence,NOW),[])
            self.assertNotIn('supersededResult', rejected)

    def test_native_identity_and_evidence(self):
        fixture = row()
        match = event()
        observation = recovery.espn_fields(fixture, match, URL, '2026-12-12T08:00Z')
        self.assertEqual(set(recovery.fill_espn(fixture, observation, NOW)), {'season','venue','round'})
        self.assertEqual(fixture['fieldEvidence']['venue']['checkedAt'], '2026-12-12T08:00Z')
        self.assertEqual(recovery.fill_espn(fixture, observation, NOW), [])
        next_read = row()
        recovery.retain_espn_fields(next_read, fixture, NOW)
        self.assertEqual(next_read['fieldEvidence'], fixture['fieldEvidence'])
        self.assertEqual(recovery.fill_espn({**row(),'aId':'20','bId':'10'}, observation, NOW), [])
        self.assertEqual(recovery.fill_espn(row(), {**observation,'checkedAt':'2026-12-13T08:00Z'}, NOW), [])
        self.assertIsNone(recovery.espn_fields({**row(),'date':'2026-12-12'}, match, URL, '2026-12-12T08:00Z'))
        self.assertIsNone(recovery.espn_fields(row(), {**match,'season':{'year':2025}}, URL, '2026-12-12T08:00Z'))
        match['competitions'][0]['notes'][0]['headline'] = 'Championship - Lexington Regional'
        self.assertNotIn('round', recovery.espn_fields(row(), match, URL, '2026-12-12T08:00Z')['values'])

    def test_slot_retirement_preserves_original_and_rejects_duplicate(self):
        new = row()
        old = {**row(),'start':'2026-12-12T10:00Z','date':'2026-12-12','a':'TBD','b':'TBD','aId':'-1','bId':'-2',
               'checkedAt':'2026-12-12T01:00Z','statusDetail':'TBD'}
        old['sourceContexts'][0]['teamIds']=['-1','-2']
        original = copy.deepcopy(old)
        docs = {old['date']:{'matches':[old]},new['date']:{'matches':[new, {'id':new['id']}]}}
        self.assertEqual(recovery.reconcile_placeholders(docs, NOW), [])
        docs[new['date']]['matches'].pop()
        self.assertEqual(len(recovery.reconcile_placeholders(docs, NOW)), 1)
        self.assertEqual(docs[old['date']]['supersededBracketSlots'][old['id']]['original'], original)
        self.assertEqual(docs[old['date']]['matches'], [])
        self.assertEqual(docs[new['date']]['matches'], [new])

    def test_standings_require_observation_time_team_and_scope(self):
        fixture = row()
        first = standings('10')
        second = standings('20')
        tables, conflicts = recovery.standings_index([{**fixture,'standings':[first,second]}], NOW)
        self.assertEqual(conflicts,0)
        a,b = recovery.before_kickoff_table(fixture,tables,NOW)
        self.assertEqual((a['points'],b['views']['overall']['played']), (0,5))
        late = {**fixture,'start':'2026-12-10T08:00Z','date':'2026-12-10'}
        self.assertIsNone(recovery.before_kickoff_table(late,tables,NOW))
        scopes,_ = recovery.standings_index([{**fixture,'standings':[first,{**second,'scope':'Other Group'}]}], NOW)
        self.assertIsNone(recovery.before_kickoff_table(fixture,scopes,NOW))
        vals = [{**fixture,'standings':[first,second]}, {**fixture,'standings':[{**first,'rank':7},second]}]
        tables, conflicts = recovery.standings_index(vals, NOW)
        self.assertEqual(conflicts,1)
        self.assertIsNone(recovery.before_kickoff_table(fixture,tables,NOW))

    def test_previous_table_requires_closed_explicit_season_and_cutoff(self):
        fixture = row()
        index,_ = recovery.standings_index([{**fixture,'standings':[standings('10'),standings('20')]}],NOW)
        pair = recovery.before_kickoff_table(fixture,index,NOW)
        key = pair[0]['tableKey']
        table = {'source':standings('10')['source'].replace('season=2026','season=2025'), 'season':'2025',
                 'end':'2026-01-01T07:59Z', 'checkedAt':'2026-11-27T08:00Z',
                 'teams':{'10':[[3,'NCAA Division I']], '20':[[12,'NCAA Division I']]}}
        recovered = recovery.previous_table(fixture,pair,{key:table},NOW)
        self.assertEqual([r['rank'] for r in recovered],[3,12])
        self.assertIsNone(recovery.previous_table(fixture,pair,{key:{**table,'checkedAt':'2026-12-13T01:00Z'}},NOW))
        self.assertIsNone(recovery.previous_table(fixture,pair,{key:{**table,'source':standings('10')['source']}},NOW))
        self.assertIsNone(recovery.previous_table(fixture,pair,{key:{**table,'teams':{'10':[[1,'Other Group']]}}},NOW))

    def test_sets_fill_verified_slots_only(self):
        saved = {**row(),'status':'completed','winner':1,'score':[3,1], 'start':'2026-12-11T18:30Z','date':'2026-12-12',
                 'periodScores':[['25','25','18','25'],['21','22','25','23']]}
        fixture = {**saved,'periodScores':[[25,None],['21']]}
        self.assertTrue(recovery.retain_result_sets(fixture,[saved],NOW))
        self.assertEqual(fixture['periodScores'],[[25,'25','18','25'],['21','22','25','23']])
        self.assertEqual(fixture['fieldEvidence']['periodScores']['checkedAt'],saved['checkedAt'])
        self.assertFalse(recovery.retain_result_sets(fixture,[saved],NOW))
        wrong_partial = {**saved,'periodScores':[['24'],[]]}
        self.assertFalse(recovery.retain_result_sets(wrong_partial,[saved],NOW))
        bad = {**saved,'periodScores':[['25','25','18','25'],['21','22','25','24']]}
        self.assertFalse(recovery.retain_result_sets({**saved,'periodScores':None},[bad],NOW))
        self.assertFalse(recovery.retain_result_sets({**saved,'status':'postponed','periodScores':None},[saved],NOW))
        beach = {**saved,'discipline':'beach', 'score':[2,1], 'periodScores':[[21,19,15],[18,21,13]]}
        self.assertTrue(recovery.retain_result_sets({**beach,'periodScores':None},[beach],NOW))

    def test_history_windows_exclude_future_duplicate_and_neutral_home(self):
        prior = {**row(),'id':'espn-volleyball-122','date':'2026-12-12','start':'2026-12-11T21:00Z',
                 'checkedAt':'2026-12-12T01:00Z','status':'completed','score':[0,3],'winner':2}
        unknown = {**prior,'id':'espn-volleyball-121','checkedAt':'2026-12-13T01:00Z'}
        index = recovery.result_index([prior,prior,unknown],NOW)
        a,b = recovery.team_form(row(),index,NOW)
        self.assertEqual(a['scopes']['overall']['5']['losses'],1)
        self.assertEqual(b['scopes']['overall']['25']['wins'],1)
        self.assertEqual(a['scopes']['home']['5']['played'],0)
        self.assertIsNone(recovery.team_form({**row(),'competition':'Other competition'},index,NOW))
        self.assertIsNone(recovery.team_form(row(),recovery.result_index([prior,{**prior,'sourceConflicts':['conflict']}],NOW),NOW))

    def test_dry_run_idempotence_and_archive_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            directory=root/'dist/sports-daily/volleyball'
            directory.mkdir(parents=True)
            path=directory/'2026-12-13.json.gz'
            raw=DRIVER['encoded']({'sport':'volleyball','date':'2026-12-13','matches':[row()]})
            path.write_bytes(raw)
            self.assertEqual(DRIVER['run'](root,NOW)['writtenBoards'],0)
            self.assertEqual(path.read_bytes(),raw)
            DRIVER['run'](root,NOW,True)
            index=root/'data/volleyball-v411-standings.json.gz'
            original=index.read_bytes()
            self.assertEqual(DRIVER['run'](root,NOW,True)['writtenBoards'],0)
            self.assertEqual(index.read_bytes(),original)


if __name__ == '__main__':
    unittest.main()
