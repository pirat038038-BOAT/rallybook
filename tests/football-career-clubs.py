import copy
from pathlib import Path
import runpy
import unittest

module = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/football-career-clubs.py'))
build, read, check = (module[k] for k in ('build', 'read', 'check'))


def game(index=1, name='Anfield', **changes):
    meta = dict(provider='ESPN', eventId=str(index), teamIds=['364', '359'],
                checkedAt='2026-11-11T13:00:00Z', homeAwayVerified=True,
                venue=dict(name=name, city='Liverpool', country='England'),
                source=f'https://www.espn.com/soccer/match/_/gameId/{index}/match')
    meta.update(changes)
    return dict(provider='ESPN', id=f'espn-football-{index}', status='completed',
                aId='364', bId='359', a='Liverpool', b='Arsenal',
                matchMetadata=meta, tableKeys=['ESPN|soccer/eng.1|2026'],
                date=f'2026-11-{index:02}')


class TestClubEvidence(unittest.TestCase):
    def test_snapshots(self):
        data = check(read(module['OUTPUT']))
        self.assertIn('Anfield', data['364']['stadium']['name'])
        self.assertLess(data['364']['stadium']['lon'], 0)
        self.assertIn('Highbury House', data['359']['address'])
        self.assertNotEqual(data['359']['address'], data['359']['stadium']['address'])
        self.assertNotEqual(data['364']['stadium'], data['19971']['stadium'])
        self.assertNotIn('address', data['19971'])

    def test_thai_contact_versus_registered_address(self):
        data = check(read(module['OUTPUT']))
        bangkok, muangthong = data['7522'], data['15106']
        self.assertEqual(bangkok['addressKind'], 'registered')
        self.assertIn('ทรู ยูไนเต็ด ฟุตบอล', bangkok['legalName'])
        self.assertIn('10310', bangkok['address'])
        self.assertNotIn('addressKind', muangthong)
        self.assertIn('10230', muangthong['address'])
        self.assertNotEqual(muangthong['address'], muangthong['stadium']['address'])
        for key in ['address', 'legalName', 'addressKind']:
            broken = dict(bangkok)
            broken.pop(key)
            with self.assertRaises(ValueError):
                check({'7522': broken})

    def test_observed_ground(self):
        fixtures = [game(1), game(2), game(2)]
        row = build({}, fixtures)['364']
        self.assertEqual(row['stadium']['matches'], 2)
        self.assertTrue(row['stadium']['observed'])
        self.assertNotIn('address', row)
        self.assertFalse(build({}, [game(1), game(1)]))
        self.assertFalse(build({}, fixtures + [game(3, 'Different stadium')]))

    def test_reject_mismatches(self):
        for bad in [game(2, neutralSite=True), game(2, teamIds=['359', '364']),
                    game(2, homeAwayVerified=False), game(2, eventId='1'),
                    game(2, source='https://example.com/gameId/2'),
                    dict(game(2), tableKeys=['ESPN|soccer/eng.fa|2026']),
                    dict(game(2), sourceConflicts=['fixture'])]:
            self.assertFalse(build({}, [game(), bad]))

    def test_keep_curated_and_reject_invalid_import(self):
        club = read(module['SOURCE'])['364']
        self.assertEqual(club, build({'364': club}, [game(1, 'Other'), game(2, 'Other')])['364'])
        for patch in [dict(lat=99), dict(lon=None), dict(capacity=-1),
                      dict(source='javascript:alert(1)')]:
            item = copy.deepcopy(club)
            item['stadium'].update(patch)
            with self.assertRaises(ValueError):
                build({'364': item}, [])


if __name__ == '__main__':
    unittest.main()
