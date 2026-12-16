import datetime as dt
import pathlib
import runpy
import unittest

F=runpy.run_path(str(pathlib.Path(__file__).with_name('football-history-demand.py')))
DAY='2026-12-16'
URL='https://scores24.live/en/soccer/m-alpha-beta'
def fixture(i='1',day=DAY,**patch):
    r=dict(id='scores24-football-'+i,provider='Scores24',source=URL,date=day,start=day+'T18:00:00+07:00',
        a='Alpha',b='Beta',aId='11',bId='22',status='scheduled',country='England',competition='Example',gender='men',
        sourceContexts=[dict(provider='Scores24',source=URL,providerMatchId=i,sourceTeamIds=['11','22'],teamIds=['11','22'])])
    return dict(r,**patch)
def form(r,played):
    def window(n):
        p=min(n,played)
        return dict(played=p,wins=p,draws=0,losses=0,complete=p==n)
    return dict(ids=[r['aId'],r['bId']],start=r['start'],keys=['a','b'],
        footballHistoryWindows=dict(basis=F['BASIS'],cutoffDate=r['date'],
            teams=[{scope:{str(n):window(n) for n in F['WINDOWS']} for scope in F['SCOPES']} for _ in range(2)]))
class Demand(unittest.TestCase):
    def test_gap_and_report(self):
        a=fixture();b=fixture('2')
        g=F['gaps'](a,form(a,10))
        self.assertEqual((g['complete'],g['partial'],g['missingCells']),(12,18,18))
        self.assertEqual(F['gaps'](a,form(a,25))['complete'],30)
        wrong=form(a,25);wrong['ids']=['22','11']
        self.assertEqual(F['gaps'](a,wrong)['unbound'],30)
        r=F['report']([a,b],{a['id']:form(a,10)},DAY)
        self.assertEqual(r['columns']['A.home.5']['coveragePct'],50)
        self.assertEqual(r['columns']['A.home.25']['missingTo90'],2)
        self.assertEqual(r['byLeague'][0]['eligible'],60)
        self.assertEqual(F['report']([a,a],{},DAY)['eligibleFixtures'],0)
    def test_order_fair(self):
        today=dt.date.fromisoformat(DAY)
        rows=[fixture(str(i),day=DAY if i else '2026-12-10') for i in range(6)]
        jobs=[('football','Scores24',str(i),r) for i,r in enumerate(rows)]
        checks={'football|'+str(i):{'checkedAt':'2026-12-15T00:00:00+00:00'} for i in range(1,6)}
        ordered=F['order'](jobs,checks,{},today)
        self.assertEqual(ordered[3][2],'0')
        self.assertEqual(len({j[2] for j in ordered}),6)
    def test_binding(self):
        r=fixture()
        main=dict(id='1',slug='alpha-beta',sportSlug='soccer',matchDate=r['start'],
            teams=[dict(id='11',name='Alpha'),dict(id='22',name='Beta')])
        self.assertEqual(F['verify_main'](r,URL,main)['native'],['11','22'])
        for patch in (dict(id='2'),dict(matchDate='2026-12-16T18:01:00+07:00'),dict(teams=main['teams'][::-1])):
            self.assertIsNone(F['verify_main'](r,URL,dict(main,**patch)))
        self.assertIsNone(F['scores24_binding'](r,URL+'/bad'))
        self.assertIsNone(F['scores24_binding'](dict(r,sourceContexts=r['sourceContexts']*2),URL))
        cross=dict(r,id='espn-1',provider='ESPN',a='Beta',b='Alpha',aId='x',bId='y',
            sourceContexts=[dict(r['sourceContexts'][0],teamIds=['22','11'])])
        self.assertTrue(F['verify_main'](cross,URL,main)['reverse'])
    def test_filter(self):
        now=dt.datetime.fromisoformat(DAY+'T17:00:00+07:00')
        good=fixture('2',day='2026-12-15',status='completed',score=['2','1'],winner=1)
        unrelated=dict(good,id='unrelated',aId='33',bId='44')
        future=fixture('3',status='completed',score=['2','1'],winner=1)
        conflict=dict(good,score=['3','1'])
        self.assertEqual(F['filter_rows']([good,good,unrelated,future],'Scores24',['11','22'],'current',now),[good])
        self.assertEqual(F['filter_rows']([good,conflict],'Scores24',['11','22'],'current',now),[])
    def test_refresh_parser_integration(self):
        R=runpy.run_path(str(pathlib.Path(__file__).with_name('refresh-sports-histories.py')))
        parse=R['scores24'];g=parse.__globals__
        r=fixture()
        main=dict(id='1',slug='alpha-beta',sportSlug='soccer',matchDate=r['start'],
            teams=[dict(id='11',name='Alpha'),dict(id='22',name='Beta')])
        good=fixture('2',day='2026-12-15',status='completed',score=['2','1'],winner=1)
        unrelated=dict(good,id='unrelated',aId='33',bId='44')
        def query(kind,data):
            return dict(queryKey=[dict(_id=kind,path=dict(sportSlug='soccer',matchSlug='alpha-beta'))],state=dict(data=dict(data=data)))
        history=dict(edges=[dict(node=dict(isFinished=True,status={},event=x)) for x in (good,unrelated)])
        g['C']=dict(g['C'],queries=lambda body:[query('matchesShow',main),query('matchesTeamMatches',history)])
        g['S']=dict(g['S'],normalize=lambda raw,*args:dict(raw['event']))
        stamp=DAY+'T17:00:00+07:00'
        self.assertEqual([x['id'] for x in parse('', 'football','alpha-beta',stamp,r)],[good['id']])
        with self.assertRaises(ValueError):parse('', 'football','alpha-beta',stamp,dict(r,a='Wrong'))
        g['C']['queries']=lambda body:[query('matchesShow',main),query('matchesShow',main)]
        with self.assertRaises(ValueError):parse('', 'football','alpha-beta',stamp,r)
if __name__=='__main__':unittest.main()
