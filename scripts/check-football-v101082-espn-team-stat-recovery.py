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
    def test_scores24_native_goal_totals(self):
        raw=dict(leagueSlug='test',sportSlug='soccer',team=dict(id=11,name='Alpha FC'),
                 seasonName='2026/27',leagueTableName='Regular season',positionTotal=4,
                 pointsTotal='-2',matchesTotal=6,winTotal=3,drawTotal=2,lossTotal=1,
                 goalsForTotal='10',goalsAgainstTotal=7,goalsForHome=3,goalsAgainstHome=5)
        def parse(patch=None):
            item={**raw,**(patch or {})}
            payload=dict(uniqueTournament='test',tables=[dict(leagueTableName='Regular season',items=[item])])
            return C['score24_standings'](payload,'soccer','test','https://scores24.live/en/soccer/l-test/standings','2026-12-10T00:00:00Z')
        row=parse()[0]
        self.assertEqual([row[k] for k in ('rank','points','wins','draws','losses','played','goalsFor','goalsAgainst','goalDifference')],[4,-2,3,2,1,6,10,7,3])
        self.assertEqual(row['views']['home']['difference'],-2)
        self.assertIsNone(row['views']['away']['for'])
        self.assertEqual(parse({'goalsForTotal':0,'goalsAgainstTotal':0})[0]['goalDifference'],0)
        for patch in ({'goalsForTotal':True},{'goalsAgainstTotal':-1},{'goalsForTotal':1.5},
                      {'goalDifferenceTotal':4},{'goalDifferenceTotal':3,'goalDiffTotal':2}):
            self.assertTrue(all(parse(patch)[0][k] is None for k in ('goalsFor','goalsAgainst','goalDifference')),patch)
        self.assertIsNone(parse({'goalsAgainstTotal':None})[0]['goalDifference'])
        self.assertIsNone(parse({'matchesTotal':7})[0]['wins'])
        self.assertIsNone(parse({'winTotal':True})[0]['played'])
        self.assertEqual(parse({'positionTotal':True}),[])
        self.assertEqual(parse({'seasonName':''}),[])
        self.assertEqual(parse({'leagueSlug':'other'}),[])
        self.assertEqual(parse({'team':{'id':True,'name':'Alpha'}}),[])
    def test_goal_coverage(self):
        import datetime as dt
        A=runpy.run_path(str(ROOT/'scripts/football-v913-column-audit.py'))
        now=dt.datetime(2026,12,10,tzinfo=dt.timezone.utc)
        row=dict(id='test',date='2026-12-10',status='scheduled',standings=[
            dict(played=3,wins=1,draws=1,losses=1,goalsFor=0,goalsAgainst=2,goalDifference=-2,
                 views={'overall':{'for':0,'against':2,'difference':-2}}),
            dict(played=4,wins=1,draws=1,losses=1,goalsFor=5,goalsAgainst=2,goalDifference=4)])
        cols=A['measure']([row],{},row['date'],now)['columns']
        for k in ('played','goalsFor','goalsAgainst','goalDifference'):
            self.assertEqual(cols[k+'A']['available'],1)
            self.assertEqual(cols[k+'B']['available'],0)
        self.assertIsNone(A['stored_team_totals']({'goalsFor':5,'views':{'overall':{'for':6}}})['goalsFor'])
        self.assertIsNone(A['stored_team_totals']({'goalsFor':5,'goalsAgainst':2})['goalDifference'])
        self.assertEqual(A['stored_team_totals']({'views':{'overall':{'for':5.0,'against':2.0,'difference':3.0}}})['goalDifference'],3)
if __name__=='__main__':unittest.main()
