import datetime as dt
import unittest
if __package__:
    from . import free_field as f, free_refresh as auto
else:
    import free_field as f, free_refresh as auto


class FreeFixtureTests(unittest.TestCase):
    def test_half_and_unknown_neutral_do_not_remove_valid_results(self):
        row=dict(comp_key='ENG-PL',kickoff_utc='2024-12-05T22:30:00Z',home_team='A',away_team='B',
                 match_id='1',home_team_id='1',away_team_id='2',neutral='',ft_home='2',ft_away='1',
                 ht_home='1',ht_away='1',stage='Round 1',season='2024',league_name='Test')
        key,g=f.vigrow(row)
        self.assertEqual((key,g['date'],g['home'],g['periods']),('free','2024-12-06','unknown',[[1,1],[1,0]]))
        self.assertEqual(f.vigrow(dict(row,ht_away='3'))[1]['periods'],[])
        with self.assertRaises(ValueError):f.vigrow(dict(row,away_team_id='1'))

    def test_prices_must_be_complete_and_close_before_kickoff_if_timestamped(self):
        r={'bookmaker':'Bet365'}
        for prefix in ('open','close'):
            for tag in ('1x2_home','1x2_away','1x2_draw','ah_home','ah_away','ou_under','ou_over'):
                r[prefix+'_'+tag]='1.86'
            r[prefix+'_ou_line']='2.5'
            r[prefix+'_ah_line']='-1.25'
        start='2026-01-03T00:00:00Z'
        self.assertEqual(len(list(f.vigquotes(r,start))),6)
        r.update(close_ah_ts=start,open_1x2_draw='',open_ah_line='0.4',close_ou_line='-1')
        self.assertEqual([(q['phase'],q['market']) for q in f.vigquotes(r,start)],
                         [('archiveOpen','ou'),('archiveClose','1x2')])
        self.assertIsNone(f.quote('ml','X','archiveOpen',[2,'nan']))

    def test_batter_ids_wides_and_bowler_wickets(self):
        def inn(team,opponent,runs):
            return dict(team=team,overs=[dict(over=15,deliveries=[
                dict(batter=team,bowler=opponent,runs=dict(total=1,extras=1,batter=0),extras={'wides':1}),
                dict(batter=team,bowler=opponent,runs=dict(total=runs,extras=0,batter=runs),wickets=[{'kind':'run out'}])])])
        info=dict(gender='male',match_type='T20',overs=20,balls_per_over=6,team_type='club',teams=['A','B'],
                  dates=['2025-07-05'],season='2025',outcome=dict(winner='A'),registry=dict(people={'A':'p1','B':'p2'}))
        doc=dict(info=info,innings=[inn('A','B',4),inn('B','A',1)])
        r=f.cricket_game(doc,'12')
        self.assertEqual(r['score'],[5,2])
        self.assertEqual(r['stats']['deathBalls'],[1,1])
        self.assertEqual(r['players'][0][0],['p1','A',4,1,1,0,1,2,0])
        info['outcome']['method']='D/L'
        self.assertNotIn('deathRuns',f.cricket_game(doc,'12')['stats'])

    def test_schedule_covers_19_sports_every_week(self):
        due=set()
        for i in range(7):
            for _,_,keys in auto.plan(dt.date(2026,1,1)+dt.timedelta(days=i)):
                due.update(keys)
        self.assertEqual(len(due),26)
        self.assertEqual(len(set(k.split('-')[-1] for k in due)),19)
        self.assertEqual(len(list(auto.plan(dt.date(2026,1,1),'quick'))),1)

    def test_refresh_cannot_clobber_history(self):
        def doc(*rows):return dict(sport='football',rows=list(rows),sources=[{'url':'https://example.org'}])
        a=dict(id='1',provider='x',date='2025-01-05',ak='a',bk='b',score=[1,2])
        b=dict(a,id='2',date='2025-01-06')
        self.assertIsNone(auto.validated(doc(a),doc(a)))
        self.assertEqual(len(auto.validated(doc(a),doc(b))['rows']),2)
        for newer in [doc(),doc(b,b),doc(dict(a,score=[2,0])),dict(doc(a),sport='mma')]:
            with self.assertRaises(ValueError):auto.validated(doc(a),newer)
        q=dict(book='P',market='ml',phase='archiveOpen',period='ft')
        with self.assertRaises(ValueError):
            auto.validated(doc(dict(a,quotes=[q])),doc(dict(a,quotes=[dict(q,book='other')])))
