"""Offline crosswalk regressions using the LiveScore Bangkok board schema."""
import copy
import datetime as dt
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).parent
WEEK = runpy.run_path(str(HERE / 'football-week-rounds.py'))
RULES = runpy.run_path(str(HERE / 'football-daily-field-recovery.py'))


class RoundTest(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime.fromisoformat('2026-12-26T06:05:00Z')
        self.day = '2026-12-26'
        url = 'https://www.espn.com/soccer/match/_/gameId/401878737/leeds-united-aston-villa'
        self.row = dict(id='espn-football-401878737', source=url, checkedAt='2026-12-26T05:01:00Z',
                        date=self.day, time='19:30', start='2026-12-26T12:30Z', provider='ESPN',
                        a='Aston Villa', b='Leeds United', aId='362', bId='357', country='England',
                        competition='English Premier League', kickoffConfirmed=True, status='scheduled',
                        matchMetadata=dict(source=url, eventId='401878737', homeAwayVerified=True,
                                           start='2026-12-26T12:30Z', teamIds=['362','357']),
                        score=[None, None], prices=[1.9, 2.1], fieldEvidence={'discipline': {'prior': True}})
        self.event = dict(Eid='1793708', Esd=20261226193000, Eps='NS', Spid=1, ErnInf='17',
                          T1=[dict(ID='3863', Nm='Aston Villa')], T2=[dict(ID='3143', Nm='Leeds United')])
        self.stage = dict(Cnm='England', Snm='Premier League', CompId='65', Sid='25545', Events=[self.event])
        self.doc = dict(Ts=1798264958, Stages=[self.stage])

    def check(self, expected=0, rows=None, doc=None):
        rows = rows if rows is not None else [self.row]
        doc = doc if doc is not None else self.doc
        before, source = copy.deepcopy(rows), copy.deepcopy(doc)
        result = WEEK['apply'](rows, doc, self.day, self.now)
        self.assertEqual(result['filled'], expected)
        self.assertEqual(source, doc)
        if not expected:
            self.assertEqual(rows, before)

    def test_only_missing_round_and_proof(self):
        before = copy.deepcopy(self.row)
        self.check(1)
        self.assertEqual(self.row['round'], 'Matchweek 17')
        proof = self.row['fieldEvidence']['round']
        self.assertEqual(proof['checkedAt'], '2026-12-26T06:02:38+00:00')
        self.assertEqual(proof['sourceMatchId'], self.event['Eid'])
        self.assertEqual(proof['sourceTeamIds'], ['3863','3143'])
        self.assertTrue(WEEK['valid_evidence'](self.row, proof))
        self.assertEqual(self.row, dict(before, round='Matchweek 17', roundBasis=WEEK['BASIS'],
                         fieldEvidence={**before['fieldEvidence'], 'round': proof}))
        self.check()

    def test_spfl_cross_midnight(self):
        self.day = '2026-12-27'
        self.row.update(competition='SPFL Premiership', country='Scotland', date=self.day,
                        time='00:30', start='2026-12-26T17:30:00Z')
        self.row['matchMetadata']['start'] = self.row['start']
        self.stage.update(Snm='Premiership', Cnm='Scotland', CompId='69')
        self.event.update(Esd=20261227003000)
        self.check(1)

    def test_unsafe_rows(self):
        for patch in (dict(round='Round 8'), dict(roundConflict=True), dict(roundBasis='conflicting'),
                      dict(fieldEvidence={'round':{}}), dict(fieldEvidence=None), dict(gender='women'),
                      dict(status='cancelled'), dict(sourceConflicts=[1]), dict(mappingConflict=True),
                      dict(supplemental=True), dict(kickoffConfirmed=False), dict(kickoffConfirmed=None),
                      dict(aId='357'), dict(aId='unknown'), dict(country='Wales'), dict(competition='FA Cup'),
                      dict(a='Aston Villa FC'), dict(a='Leeds United',b='Aston Villa'), dict(time='12:30'),
                      dict(start='2026-12-26T12:30:01Z'), dict(date='2026-12-27'), dict(virtual=True),
                      dict(checkedAt='2027-01-01T00:00Z'), dict(matchMetadata={})):
            with self.subTest(patch=patch):
                self.check(rows=[{**self.row, **patch}])
        for name in ('TBD', 'Unknown', 'Alpha U21', 'Alpha Virtual', 'Simulated Team'):
            self.row['a'] = self.event['T1'][0]['Nm'] = name
            self.check()

    def test_bad_source_or_clock(self):
        for ts in (None, True, 1, 1798264958+3600, 10**100):
            self.check(doc=dict(self.doc, Ts=ts))
        for patch in (dict(Cnm='Scotland'), dict(Snm='Championship'), dict(Sid=''), dict(CompId='70')):
            self.check(doc=dict(self.doc, Stages=[{**self.stage, **patch}]))
        for patch in (dict(Eid='0'), dict(Esd=20261227193000), dict(Esd=20261226193100),
                      dict(T1=[]), dict(T2=[dict(ID='3863',Nm='Leeds United')]), dict(Eps='Postp.'),
                      dict(ErnInf='1/16'), dict(ErnInf='0'), dict(ErnInf='98'), dict(ErnInf=None),
                      dict(Spid=2), dict(kickoffConfirmed=False), dict(virtual=True)):
            self.check(doc=dict(self.doc, Stages=[dict(self.stage, Events=[{**self.event, **patch}])]))

    def test_duplicate_keys_and_ids(self):
        for patch in (dict(id='espn-football-123', round='Round 2'), dict(a='Different')):
            self.check(rows=[self.row, {**self.row, **patch}])
        for patch in (dict(Eid='9999', ErnInf='18'), dict(Esd=20261226200000)):
            self.check(doc=dict(self.doc, Stages=[dict(self.stage, Events=[self.event,{**self.event, **patch}])]))

    def test_cleanup_keeps_only_bound_round(self):
        prior = copy.deepcopy(self.row)
        self.check(1)
        proof = self.row['fieldEvidence']['round']
        self.assertFalse(RULES['valid_evidence'](proof))
        RULES['clean_evidence'](self.row)
        self.assertEqual(self.row['fieldEvidence']['round'], proof)
        self.assertIsNone(RULES['proof'](self.row, 'round'))
        RULES['fill_prior'](prior, self.row, self.now)
        self.assertNotIn('round', prior)
        for patch in (dict(aId='999'), dict(start='2026-12-26T13:00Z'), dict(a='Other'),
                      dict(sourceConflicts=True), dict(competition='EFL League One'), dict(round='Matchweek 1')):
            bad = copy.deepcopy(self.row)
            bad.update(patch)
            RULES['clean_evidence'](bad)
            self.assertNotIn('round', bad['fieldEvidence'])
            self.assertNotIn('round', bad)


if __name__ == '__main__':
    unittest.main()
