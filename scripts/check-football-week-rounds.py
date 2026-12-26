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

    def thai_fixture(self):
        mid = '6a8bcf9e7762417de83abc58'
        self.row = dict(id='betapilive-football-'+mid, provider='Betapilive', country='Thailand',
                        source='https://stats.betapilive.com/football/match/prachuap-ayutthaya-united-'+mid,
                        a='Prachuap', b='Ayutthaya United', aId='5ab78da0494765f3ca6f99b2',
                        bId='5b110574494765f3ca644aca', competition='Thailand. Thai Premier League',
                        status='scheduled', statusDetail='scheduled', discipline='teams', countryBasis='league',
                        date=self.day, time='18:30', start='2026-12-26T18:30:00+07:00',
                        checkedAt='2026-12-26T12:01:00+07:00', score=[None,None], prices=[1.6,4.3])
        self.event.update(Eid='1847127', Esd=20261226183000, ErnInf='15',
                          T1=[dict(ID='10430',Nm='Prachuap FC')], T2=[dict(ID='10274',Nm='Ayutthaya United FC')])
        self.stage.update(Cnm='Thailand', Snm='Thai League', Sid='25937')
        del self.stage['CompId']

    def test_native_beta_clock_and_team_variants(self):
        self.thai_fixture()
        original = copy.deepcopy(self.row)
        self.check(1)
        proof = self.row['fieldEvidence']['round']
        self.assertEqual(self.row['round'], 'Matchweek 15')
        self.assertEqual(proof['kickoffBasis'], 'native_startsAt_and_livescore_Esd')
        self.assertEqual(proof['teamNameBasis'], 'reviewed_provider_team_ids')
        self.assertEqual({k:v for k,v in self.row.items() if k not in ('round', 'roundBasis', 'fieldEvidence')}, original)
        self.check()
        RULES['clean_evidence'](self.row)
        self.assertEqual(self.row['fieldEvidence']['round'], proof)
        for key in ('teamNameBasis', 'kickoffBasis'):
            modified = dict(proof)
            del modified[key]
            self.assertFalse(WEEK['valid_evidence'](self.row, modified))
        self.assertFalse(WEEK['valid_evidence'](self.row, dict(proof, sourceTeamIds=['10430','999'])))

    def test_reject_invalid_beta_clock_and_identity(self):
        self.thai_fixture()
        for patch in (dict(kickoffConfirmed=False), dict(kickoffConfirmed=None), dict(countryBasis='venue'),
                      dict(start='2026-12-26T11:30Z'), dict(checkedAt='2026-12-25T00:00Z'),
                      dict(fieldEvidence={'time': {'source':'recovered'}}), dict(statusDetail='postponed'),
                      dict(discipline=None), dict(source='https://example.com'), dict(source=self.row['source']+'0'),
                      dict(aId='5ab78da0494765f3ca6f99b7'), dict(a='Prachuap United'), dict(virtual=True)):
            with self.subTest(patch=patch):
                self.check(rows=[{**self.row, **patch}])
        for patch in (dict(ID='12345'), dict(Nm='Prachuap AFC')):
            changed = dict(self.event, T1=[dict(self.event['T1'][0], **patch)])
            self.check(doc=dict(self.doc, Stages=[dict(self.stage, Events=[changed])]))

    def test_alias_collision_and_simultaneous_appearances(self):
        self.thai_fixture()
        other = dict(self.row, id='other', a='Prachuap FC', b='Ayutthaya United FC', round='Round 16')
        self.check(rows=[self.row, other])
        self.check(rows=[self.row, dict(other, a='Prachuap', b='Other', bId='999')])
        for team in (dict(ID='10430', Nm='Another team'), dict(ID='12345', Nm='Prachuap FC')):
            conflict = dict(self.event, Eid='999', T1=[team], T2=[dict(ID='321',Nm='Ayutthaya United FC')])
            self.check(doc=dict(self.doc, Stages=[dict(self.stage, Events=[self.event, conflict])]))

    def test_exact_non_espn_team_names(self):
        self.thai_fixture()
        self.row.update(a='Prachuap FC', b='Ayutthaya United FC')
        self.check(1)
        self.assertNotIn('teamNameBasis', self.row['fieldEvidence']['round'])

    def test_espn_variant_requires_reviewed_ids_and_exact_league(self):
        self.row.update(b='Brighton & Hove Albion', bId='331')
        self.row['matchMetadata']['teamIds'][1] = '331'
        self.event.update(T2=[dict(ID='2918', Nm='Brighton')])
        self.check(rows=[dict(self.row, competition='Premier League')])
        self.check(doc=dict(self.doc, Stages=[dict(self.stage, Events=[dict(self.event,
                              T2=[dict(ID='2919',Nm='Brighton')])])]))
        self.check(1)
        self.assertEqual(self.row['fieldEvidence']['round']['teamNameBasis'], 'reviewed_provider_team_ids')

    def test_separate_womens_league_requires_both_team_ids(self):
        ids = ['20280','20285']
        self.row.update(a='Melbourne City', b='Sydney FC ', aId=ids[0], bId=ids[1],
                        country='Australia', competition='A-League Women', gender='women')
        self.row['matchMetadata']['teamIds'] = ids
        self.stage.update(Cnm='Australia', Snm='A-League Women', CompId='566')
        self.event.update(T1=[dict(ID='3629', Nm='Melbourne City FC W')], T2=[dict(ID='4302', Nm='Sydney FC W')])
        for gender in ('men', '', None):
            self.check(rows=[dict(self.row, gender=gender)])
        self.check(doc=dict(self.doc, Stages=[dict(self.stage, CompId='128')]))
        self.check(doc=dict(self.doc, Stages=[dict(self.stage, Snm='A-League')]))
        self.check(rows=[dict(self.row, bId='333', matchMetadata=dict(self.row['matchMetadata'], teamIds=[ids[0],'333']))])
        self.check(1)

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
