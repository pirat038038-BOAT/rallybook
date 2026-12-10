import copy
import pathlib
import runpy
import unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
C=runpy.run_path(str(ROOT/'scripts/sports-context.py'))
S=C['STATS']
class Football(unittest.TestCase):
    def entry(self,stats):
        return dict(team=dict(id='11',displayName='Alpha FC'),stats=stats)
    def view(self,stats):
        return S['espn'](self.entry(stats),'football')['overall']
    def test_display_only(self):
        stats=[dict(type=k,displayValue=v) for k,v in [('rank','4'),('points','-2'),('overall','3-2-1'),('gamesPlayed','6'),('goalsFor','10'),('goalsAgainst','7'),('goalDifference','+3')]]
        v=self.view(stats)
        self.assertEqual([v[k] for k in ('rank','points','wins','draws','losses','played','for','against','difference')],[4,-2,3,2,1,6,10,7,3])
        old=copy.deepcopy(stats)
        doc=dict(name='Example League',season=dict(year=2026),standings=dict(entries=[self.entry(stats)]))
        r=C['espn_standings'](doc,'football','https://site.api.espn.com/apis/v2/sports/soccer/test.1/standings?season=2026&groups=50','2026-12-10T00:00:00Z')[0]
        self.assertEqual([r[k] for k in ('rank','points','wins','draws','losses','played','goalsFor','goalsAgainst','goalDifference')],[4,-2,3,2,1,6,10,7,3])
        self.assertEqual(stats,old)
    def test_conflicting_counts(self):
        base=[dict(type='overall',displayValue='3-2-1'),dict(type='wins',value=3),dict(type='gamesPlayed',value=6)]
        for extra in [dict(type='wins',displayValue='4'),dict(type='draws',value=True),dict(type='gamesPlayed',value=7),dict(type='total',displayValue='4-1-1')]:
            v=self.view(base+[extra])
            self.assertTrue(all(v[k] is None for k in ('wins','draws','losses','played')),extra)
        self.assertEqual(self.view([dict(type='overall',displayValue='0-0-0')])['played'],0)
    def test_partial_and_goals(self):
        v=self.view([dict(type='wins',displayValue='2'),dict(type='goalsFor',value=8),dict(type='goalsAgainst',displayValue='10')])
        self.assertEqual(v['wins'],2)
        self.assertIsNone(v['played'])
        self.assertEqual(v['difference'],-2)
        v=self.view([dict(type='goalsFor',value=8),dict(type='goalsAgainst',value=10),dict(type='goalDifference',value=3)])
        self.assertTrue(all(v[k] is None for k in ('for','against','difference')))
    def test_home_away(self):
        views=S['espn'](self.entry([dict(type='home',displayValue='2-0-0'),dict(type='road',displayValue='0-1-1')]),'football')
        self.assertIsNone(views['overall']['wins'])
        self.assertEqual(views['home']['wins'],2)
        self.assertEqual(views['away']['draws'],1)
if __name__=='__main__':unittest.main()
