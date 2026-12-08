"""Offline explicit football source round tests."""
import pathlib,runpy,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
E=runpy.run_path(str(ROOT/'scripts/expanded-sports.py'))
M=runpy.run_path(str(ROOT/'scripts/refresh-sports-daily.py'))
F=runpy.run_path(str(ROOT/'scripts/football-daily-field-recovery.py'))
class Round(unittest.TestCase):
    def test_explicit_labels(self):
        parse=E['football_explicit_round']
        for label,expected in [('Round 15','Round 15'),('Matchweek 7','Matchweek 7'),('Round of 16','Round of 16'),('Group stage matchday 5','Group stage matchday 5'),('Semifinals','Semi-finals')]:
            self.assertEqual(parse(label),expected)
        for label in ('League 2','2026/27','Week 2','Group 1','First leg','Round 0','Round 101','Round 4 and Round 5','Team A leads 2-1'):
            self.assertIsNone(parse(label),label)
        self.assertEqual(parse('League - Matchweek 15',True),'Matchweek 15')
        self.assertIsNone(parse('League Round 4 - Round 5',True))
    def test_native_stage(self):
        parse=E['beta_football_round'];title='League - Round 7'
        self.assertEqual(parse({'stage':{'title':title}},{'title':title},title),'Round 7')
        self.assertIsNone(parse({'stage':{'title':'Other'}},{'title':title},title))
        self.assertIsNone(parse({}, {'title':'League 2'},'League 2'))
    def test_espn(self):
        event={'id':'42','date':'2026-12-08T12:00:00Z','competitions':[{'status':{'type':{'state':'pre'}},'competitors':[{'id':'11','homeAway':'home','team':{'displayName':'Home'}},{'id':'12','homeAway':'away','team':{'displayName':'Away'}}]}]}
        c=event['competitions'][0]
        def normalize():return M['normalize'](event,'football','League','2026-12-08T10:00:00Z')
        c['series']={'title':'Quarter-finals'}
        self.assertEqual(normalize()['round'],'Quarter-finals')
        c['series']={'title':'Home leads 2-1'}
        self.assertNotIn('round',normalize())
        c['altGameNote']='League - Matchweek 5'
        self.assertEqual(normalize()['round'],'Matchweek 5')
        c['series']={'title':'Round 6'}
        r=normalize()
        self.assertTrue(r['roundConflict'])
        self.assertNotIn('round',r)
        self.assertIsNone(F['field_value']({**r,'round':'Round 5'},'round'))
if __name__=='__main__':unittest.main()
