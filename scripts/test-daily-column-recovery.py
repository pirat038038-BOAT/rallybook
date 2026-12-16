"""Offline regression for the shared missing-column recovery scheduler."""
import datetime as dt
import runpy
import unittest
from pathlib import Path

M=runpy.run_path(str(Path(__file__).with_name("daily-column-recovery.py")))
class Tests(unittest.TestCase):
    def test_volleyball_draws_not_required(self):
        side={"rank":1,"points":0,"wins":0,"losses":0}
        self.assertEqual(M["missing_table_fields"]({"standings":[side,side]},"volleyball"),0)
        self.assertEqual(M["missing_table_fields"]({"standings":[side,side]},"football"),2)
    def test_flat_fallback(self):
        side={"rank":1,"points":0,"wins":0,"losses":0,"views":{"overall":{"wins":None,"losses":None}}}
        self.assertEqual(M["missing_table_fields"]({"standings":[side,side]},"volleyball"),0)
    def test_missing_counts(self):
        self.assertEqual(M["missing_table_fields"]({},"volleyball"),8)
        self.assertEqual(M["missing_table_fields"]({},"football"),10)
        self.assertEqual(M["missing_table_fields"]({},"basketball"),6)
        self.assertEqual(M["missing_table_fields"]({},"badminton"),0)
    def test_priority_excludes_conflicts(self):
        row={"status":"scheduled","sourceContexts":[{"tableKey":"league"}]}
        day=dt.date(2026,12,1)
        docs={("volleyball",day.isoformat()):(None,{"matches":[row,{**row,"sourceConflicts":["disputed"]},{**row,"status":"completed"}]})}
        self.assertEqual(M["table_priority"](docs,day),{"league":8})
    def test_volleyball_current_day_priority_and_rotation(self):
        day=dt.date(2026,12,8)
        a={'provider':'Scores24','leagueSlug':'today-league','tableKey':'Scores24|volleyball|today-league','teamIds':['1','2']}
        b={**a,'leagueSlug':'future-league','tableKey':'Scores24|volleyball|future-league'}
        c={**a,'leagueSlug':'older-league','tableKey':'Scores24|volleyball|older-league'}
        row={'status':'scheduled','sourceContexts':[a,a]}
        docs={('volleyball',day.isoformat()):(None,{'matches':[row,{**row,'sourceConflicts':True},{**row,'status':'completed'},{**row,'sourceContexts':[dict(a,teamIds=['1','1'])]}]}),
              ('volleyball',(day+dt.timedelta(days=1)).isoformat()):(None,{'matches':[dict(row,sourceContexts=[b]) for _ in range(9)]})}
        current=M['volleyball_today_priority'](docs,day)
        self.assertEqual(current,{a['tableKey']:8})
        scores=M['table_priority'](docs,day)
        self.assertGreater(scores[b['tableKey']],scores[a['tableKey']])
        jobs=[(v['tableKey'],dict(v,sport='volleyball')) for v in (a,b,c)]
        state={'tableChecks':{a['tableKey']:{'checkedAt':'2026-12-08T10:00:00Z'},b['tableKey']:{'checkedAt':'2026-12-08T09:00:00Z'},c['tableKey']:{'checkedAt':'2026-12-08T08:00:00Z'}}}
        self.assertEqual([k for k,_ in M['ordered_jobs'](jobs,scores,state,current)],[a['tableKey'],c['tableKey'],b['tableKey']])
        self.assertEqual(M['ordered_jobs'](jobs,scores,state)[0][0],b['tableKey'])
        self.assertEqual(M['volleyball_today_priority']({},day),{})
    def test_volleyball_completed_current_table_demand(self):
        today=dt.date(2026,12,8);day=today.isoformat()
        key='Scores24|volleyball|example-league'
        ctx={'provider':'Scores24','leagueSlug':'example-league','tableKey':key,'teamIds':['1','2']}
        row={'id':'scores24-volleyball-1','status':'completed','date':day,'start':'2026-12-08T10:00:00Z','sourceContexts':[ctx,ctx]}
        def priority(rows):
            return M['volleyball_today_priority']({('volleyball',day):(None,{'matches':rows})},today)
        self.assertEqual(priority([row]),{key:8})
        scheduled = dict(row,id='scores24-volleyball-2',status='scheduled')
        self.assertEqual(priority([scheduled,row]),{key:16})
        self.assertEqual(priority([scheduled,row,row]),{key:8})
        side={'rank':2,'points':0,'wins':0,'losses':0}
        self.assertEqual(priority([dict(row,standings=[side,None])]),{key:4})
        self.assertEqual(priority([dict(row,standings=[side,side])]),{})
        self.assertEqual(priority([row,row]),{})
        for patch in ({'date':'2026-12-09'},{'start':'2026-12-08T20:00:00Z'},{'start':'invalid'},{'id':None},{'sourceConflicts':True},{'kickoffConfirmed':False},{'status':'cancelled'},{'sourceContexts':[dict(ctx,teamIds=['1','1'])]}):
            self.assertEqual(priority([dict(row,**patch)]),{},patch)
        job=(key,dict(ctx,sport='volleyball'))
        other=('Scores24|volleyball|other',dict(ctx,sport='volleyball',leagueSlug='other'))
        self.assertEqual(M['ordered_jobs']([other,job],{other[0]:99}, {},volleyball_today=priority([row]))[0],job)
    def test_basketball_board_recovery_order(self):
        today=dt.date(2026,12,13)
        now=dt.datetime(2026,12,13,5,tzinfo=dt.timezone.utc)
        day='2026-12-13';tomorrow='2026-12-14';next_day='2026-12-15'
        row={'id':'basket-1','date':day,'start':day+'T20:00:00+07:00','status':'scheduled'}
        future={**row,'id':'basket-2','date':tomorrow,'start':tomorrow+'T20:00:00+07:00'}
        docs={('basketball',day):(None,{'matches':[row]}),('basketball',tomorrow):(None,{'matches':[future]})}
        jobs=[('basketball',d) for d in (day,tomorrow,next_day,'2026-12-12')]+[('football',day),('volleyball',tomorrow)]
        old={'status':'ok','checkedAt':'2026-12-13T04:00:00Z'}
        state={'oddsChecks':{'basketball|'+day:old,'basketball|2026-12-12':old}}
        order=M['basketball_board_recovery_order']
        actual=order(jobs,docs,today,state,now,lambda *args:2)
        self.assertEqual(actual[0],('basketball',tomorrow))
        self.assertEqual([j for j in actual if j[0]!='basketball'],[('football',day),('volleyball',tomorrow)])
        self.assertEqual(set(actual),set(jobs))
        duplicate={('basketball',tomorrow):(None,{'matches':[future,future]})}
        self.assertEqual(order(jobs,duplicate,today,{},now,lambda *args:2)[0],('basketball',day))
        # A legacy deferral timestamp is not a genuine attempt.
        state['oddsChecks']['basketball|'+day]={'status':'deferred','checkedAt':now.isoformat()}
        self.assertEqual(order(jobs,docs,today,state,now,lambda *args:2)[0],('basketball',day))
    def test_basketball_today_exact_priority(self):
        today=dt.date(2026,12,8)
        a={'provider':'Scores24','leagueSlug':'today-league','tableKey':'Scores24|basketball|today-league','teamIds':['1','2']}
        b={**a,'leagueSlug':'future-league','tableKey':'Scores24|basketball|future-league'}
        c={**a,'leagueSlug':'older-league','tableKey':'Scores24|basketball|older-league'}
        row={'status':'scheduled','sourceContexts':[a,a]}
        docs={('basketball',today.isoformat()):(None,{'matches':[row,{**row,'status':'completed'},{**row,'sourceConflicts':True},{**row,'discipline':'ebasketball'},{**row,'sourceContexts':[dict(a,teamIds=['1','1'])]}]}),
              ('basketball',(today+dt.timedelta(days=1)).isoformat()):(None,{'matches':[dict(row,sourceContexts=[b]) for _ in range(9)]})}
        current=M['basketball_today_priority'](docs,today)
        self.assertEqual(current,{a['tableKey']:12})
        scores=M['table_priority'](docs,today)
        self.assertGreater(scores[b['tableKey']],scores[a['tableKey']])
        jobs=[(v['tableKey'],dict(v,sport='basketball')) for v in (a,b,c)]
        state={'tableChecks':{a['tableKey']:{'checkedAt':'2026-12-08T10:00:00Z'},b['tableKey']:{'checkedAt':'2026-12-08T09:00:00Z'},c['tableKey']:{'checkedAt':'2026-12-08T08:00:00Z'}}}
        self.assertEqual([k for k,_ in M['ordered_jobs'](jobs,scores,state,basketball_today=current)],[a['tableKey'],c['tableKey'],b['tableKey']])
        self.assertEqual(M['ordered_jobs'](jobs,scores,state)[0][0],b['tableKey'])
        self.assertEqual(M['basketball_today_priority']({},today),{})
        forward=M['basketball_forward_priority'](docs,today)
        self.assertEqual(forward,{a['tableKey']:36,b['tableKey']:54})
        self.assertEqual(M['basketball_forward_priority']({},today),{})
        self.assertEqual(M['ordered_jobs'](jobs,scores,state,basketball_today=forward)[0][0],b['tableKey'])
    def test_basketball_rotating_fixture_board(self):
        # Extract the pure scheduling helpers without loading provider modules.
        import ast,copy
        path=Path(__file__).with_name('refresh-sports-daily.py')
        tree=ast.parse(path.read_text())
        names={'badminton_upcoming_jobs','badminton_board_observations'}
        ns={'dt':dt,'copy':copy}
        exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),str(path),'exec'),ns)
        rotate=ns['badminton_upcoming_jobs'];ledger=ns['badminton_board_observations']
        today=dt.date(2026,12,31);now=dt.datetime(2026,12,31,12,tzinfo=dt.timezone.utc)
        jobs=[('scores24',sport,None,None,today+dt.timedelta(days=offset)) for offset in range(3) for sport in ('basketball','football','badminton')]
        history={}
        selected=[]
        for i in range(6):
            out,day=rotate(jobs,today,2,now,history,sport='basketball')
            self.assertEqual(len(out),len(jobs))
            self.assertEqual([j for j in out if j[1]!='basketball'],[j for j in jobs if j[1]!='basketball'])
            self.assertIn(('scores24','basketball',None,None,today),out)
            self.assertIn(('scores24','basketball',None,None,today+dt.timedelta(days=1)),out)
            selected.append(day)
            history=ledger(history,[{'provider':'Scores24','date':day.isoformat(),'status':'failed'}],today,now.isoformat())
        self.assertEqual(set(selected),{today+dt.timedelta(days=i) for i in range(2,8)})
        self.assertTrue(all('lastUsableAt' not in r for r in history.values()))
        self.assertEqual(rotate(jobs,today,7,now,history,sport='basketball'),(jobs,None))
        self.assertEqual(rotate(jobs,today,2,now,history,sport='football')[1] in selected,True)
        self.assertEqual(rotate([],today,2,now,history,sport='basketball'),([],None))

    def test_basketball_active_forward_lanes(self):
        today=dt.date(2026,12,31)
        def ctx(slug):
            return {'provider':'Scores24','leagueSlug':slug,'tableKey':'Scores24|basketball|'+slug,'teamIds':['1','2'],'sport':'basketball'}
        a,b,c,d,e=[ctx(x) for x in ('today','tomorrow','day-seven','history','day-eight')]
        docs={}
        def add(offset,context,n=1,status='scheduled'):
            day=(today+dt.timedelta(days=offset)).isoformat()
            rows=[{'id':day+'-'+str(i),'date':day,'status':status,'sourceContexts':[context,context]} for i in range(n)]
            docs[('basketball',day)]=(None,{'matches':rows})
            return rows
        rows=add(0,a,2);rows.extend([dict(rows[0],id='duplicate'),dict(rows[0],id='duplicate'),dict(rows[0],id='conflict',sourceConflicts=True),dict(rows[0],id='tbd',kickoffConfirmed=False),dict(rows[0],id='wrong-date',date='2027-01-01')])
        add(1,b,20);add(7,c);add(-1,d,50,'completed');add(8,e,100)
        add(3,e,10,'completed')
        current,future=M['basketball_forward_lanes'](docs,today)
        self.assertEqual(current,{a['tableKey']:12})
        self.assertEqual(future,{b['tableKey']:360,c['tableKey']:6})
        jobs=[(v['tableKey'],v) for v in (d,e,c,b,a)]
        ordered=M['ordered_jobs'](jobs,{d['tableKey']:99999,e['tableKey']:99999},{},basketball_today=current,basketball_future=future)
        self.assertEqual([k for k,_ in ordered[:3]],[a['tableKey'],b['tableKey'],c['tableKey']])
        self.assertEqual(set(k for k,_ in ordered),set(k for k,_ in jobs))
        # Preserve shared sport interleaving and allow future-only boards.
        football=('football-key',{'sport':'football'})
        mixed=M['ordered_jobs'](jobs+[football],{}, {},basketball_today={},basketball_future=future)
        self.assertEqual(mixed[0][0],b['tableKey'])
        self.assertEqual(mixed[2],football)
        self.assertEqual(M['basketball_forward_lanes']({},today),({},{}))

    def test_basketball_scores24_prior_queue(self):
        today=dt.date(2026,12,13)
        day=(today+dt.timedelta(days=1)).isoformat()
        now=dt.datetime(2026,12,13,12,tzinfo=dt.timezone.utc)
        key='Scores24|basketball|league-one'
        context={'provider':'Scores24','leagueSlug':'league-one','tableKey':key,'teamIds':['11','22']}
        row={'date':day,'status':'scheduled','sourceContexts':[context,context]}
        docs={('basketball',day):(None,{'matches':[row]})}
        table={'sport':'basketball','provider':'Scores24','source':'https://scores24.live/en/basketball/l-league-one/standings','rows':[{'teamId':'11','rank':1},{'teamId':'22','rank':2}]}
        def queue(cache=None,checks=None,boards=docs,tables=None):
            return M['basketball_scores24_prior_queue'](boards,today,{key:table} if tables is None else tables,cache or {},checks or {},now)
        self.assertEqual(queue(),[key])
        self.assertEqual(queue(cache={key:{}}),[])
        self.assertEqual(queue(checks={key:{'checkedAt':now.isoformat()}}),[])
        self.assertEqual(queue(checks={key:{'checkedAt':(now-dt.timedelta(hours=6)).isoformat()}}),[key])
        self.assertEqual(queue(tables={key:{**table,'source':'https://example.com/standings'}}),[])
        self.assertEqual(queue(boards={('basketball',day):(None,{'matches':[{**row,'sourceConflicts':True}]})}),[])
        self.assertEqual(queue(tables={key:{**table,'rows':[{'teamId':'99','rank':1}]}}),[])
    def test_basketball_prior_active_before_history(self):
        today=dt.date(2026,12,31);now=dt.datetime(2026,12,31,12,tzinfo=dt.timezone.utc)
        def espn(feed):
            key='ESPN|basketball/'+feed+'|2027'
            return key,{'provider':'ESPN','sport':'basketball','feed':'basketball/'+feed,'seasonYear':2027}
        history=espn('nba');future=espn('mens-college-basketball')
        jobs=[history,future];scores={history[0]:1000,future[0]:2}
        checks={future[0]:{'checkedAt':(now-dt.timedelta(hours=7)).isoformat()}}
        self.assertEqual(M['prior_queue'](jobs,{},checks,now,scores,1,basketball_active={future[0]:2})[0][0],future[0])
        checks[future[0]]={'checkedAt':now.isoformat()}
        self.assertEqual(M['prior_queue'](jobs,{},checks,now,scores,1,basketball_active={future[0]:2})[0][0],history[0])
        docs={};tables={}
        def board(offset,slug,n):
            day=(today+dt.timedelta(days=offset)).isoformat();key='Scores24|basketball|'+slug
            ctx={'provider':'Scores24','leagueSlug':slug,'tableKey':key,'teamIds':['11','22']}
            docs[('basketball',day)]=(None,{'matches':[{'id':slug+str(i),'date':day,'status':'scheduled' if offset>=0 else 'completed','sourceContexts':[ctx]} for i in range(n)]})
            tables[key]={'sport':'basketball','provider':'Scores24','source':'https://scores24.live/en/basketball/l-'+slug+'/standings','rows':[{'teamId':'11','rank':1},{'teamId':'22','rank':2}]}
            return key
        old=board(-1,'history',100);ahead=board(7,'future',1);outside=board(8,'outside',200)
        queue=M['basketball_scores24_prior_queue']
        self.assertEqual(queue(docs,today,tables,{}, {},now),[ahead])
        self.assertEqual(queue(docs,today,tables,{}, {ahead:{'checkedAt':now.isoformat()}},now),[old])

    def test_basketball_scores24_partial_prior_retry(self):
        today=dt.date(2026,12,16);day=today.isoformat()
        now=dt.datetime(2026,12,16,12,tzinfo=dt.timezone.utc)
        key='Scores24|basketball|league-one'
        source='https://scores24.live/en/basketball/l-league-one/standings'
        ctx={'provider':'Scores24','leagueSlug':'league-one','tableKey':key,'teamIds':['11','22']}
        row={'id':'match-1','date':day,'status':'scheduled','sourceContexts':[ctx]}
        table={'sport':'basketball','provider':'Scores24','source':source,'rows':[{'teamId':'11','rank':1},{'teamId':'22','rank':2}]}
        old={'source':source+'?season=2025%2F2026','season':'2025/2026','currentSeason':'2026/2027','fixtureYears':['2026','2027'],'checkedAt':(now-dt.timedelta(days=7)).isoformat(),'teams':{'11':[[1,'Regular']]}}
        def queue(prior=old,checks=None,rows=None,limit=1):
            return M['basketball_scores24_prior_queue']({('basketball',day):(None,{'matches':[row] if rows is None else rows})},today,{key:table},{key:prior},checks or {},now,limit)
        self.assertEqual(queue(),[key])
        self.assertEqual(queue(limit=0),[])
        self.assertEqual(queue({**old,'teams':{'11':[[1,'Regular']],'22':[[2,'Regular']]}}),[])
        self.assertEqual(queue({**old,'teams':{'11':[[1,'Regular']],'22':[[2,'A'],[2,'B']]}}),[key])
        self.assertEqual(queue({**old,'checkedAt':(now-dt.timedelta(days=6)).isoformat()}),[])
        self.assertEqual(queue({**old,'source':'https://example.com/standings?season=2025'}),[])
        self.assertEqual(queue({**old,'teams':{'11':[[0,'Regular']]}}),[])
        self.assertEqual(queue(checks={key:{'checkedAt':(now-dt.timedelta(days=6)).isoformat()}}),[])
        self.assertEqual(queue(checks={key:{'checkedAt':(now-dt.timedelta(days=7)).isoformat()}}),[key])
        self.assertEqual(queue(rows=[row,row]),[])
        self.assertEqual(queue(rows=[{**row,'sourceConflicts':True}]),[])
        self.assertEqual(old['teams'],{'11':[[1,'Regular']]})

    def test_basketball_espn_current_scope_priority_without_context(self):
        today=dt.date(2026,12,8);day=today.isoformat()
        row={'provider':'Betapilive','date':day,'start':'2026-12-08T13:00:00Z','competition':'WNCAA','country':'USA','gender':'women','discipline':'teams','a':'Alpha','b':'Beta','aId':'10','bId':'20','status':'scheduled'}
        key='ESPN|basketball/womens-college-basketball|2027'
        def priority(rows):
            return M['basketball_today_priority']({('basketball',day):(None,{'matches':rows})},today)
        self.assertEqual(priority([row]),{key:6})
        ctx={'provider':'ESPN','feed':'basketball/womens-college-basketball','seasonYear':2027,'tableKey':key,'teamIds':['1','2']}
        self.assertEqual(priority([dict(row,sourceContexts=[ctx,ctx])]),{key:6})
        for patch in ({'country':'Canada'},{'gender':'men'},{'competition':'Friendly'},{'discipline':'ebasketball'},{'aId':'20'},{'a':'Beta'},{'date':'2026-12-09'},{'start':'2026-12-09T13:00:00Z'},{'sourceConflicts':True},{'kickoffConfirmed':False},{'status':'cancelled'}):
            self.assertEqual(priority([dict(row,**patch)]),{},patch)
        self.assertEqual(priority([dict(row,competition='WNBA')]),{'ESPN|basketball/wnba|2026':6})
        other=('ESPN|basketball/nba|2027',{'sport':'basketball','provider':'ESPN'})
        job=(key,dict(ctx,sport='basketball'))
        self.assertEqual(M['ordered_jobs']([other,job],{other[0]:99},{},basketball_today=priority([row]))[0],job)
        self.assertEqual(M['table_priority']({('basketball',day):(None,{'matches':[row]})},today),{})
    def test_invalid_values_missing(self):
        side={"rank":0,"points":-1,"wins":True,"losses":float("nan")}
        self.assertEqual(M["missing_table_fields"]({"standings":[side,side]},"volleyball"),8)
    def test_basketball_current_table_retention(self):
        now=dt.datetime(2026,12,16,12,tzinfo=dt.timezone.utc)
        source='https://site.api.espn.com/apis/v2/sports/basketball/nba/standings?season=2027&groups=50&limit=1000'
        def table(hours,teams,season='2026/2027',scope='East'):
            at=(now-dt.timedelta(hours=hours)).isoformat()
            rows=[{'teamId':str(t),'provider':'ESPN','source':source,'basis':'latest_verified_table','checkedAt':at,'season':season,'scope':scope,'rank':rank,'wins':w,'losses':l,'played':w+l if w is not None and l is not None else None} for t,rank,w,l in teams]
            return {'sport':'basketball','provider':'ESPN','source':source,'leagueName':'NBA','gender':'men','checkedAt':at,'rows':rows}
        decide=M['basketball_current_table_decision']
        full=[(1,1,8,2),(2,2,7,3)]
        old=table(2,full)
        partial=table(0,[(1,1,8,2)])
        self.assertEqual(decide(old,partial,now),'partial_retained')
        self.assertEqual(decide(old,table(0,[(1,1,None,None),(2,2,7,3)]),now),'partial_retained')
        self.assertEqual(decide(old,table(0,[(1,None,8,2),(2,2,7,3)]),now),'partial_retained')
        self.assertEqual(decide(old,table(0,[(1,2,8,3),(2,1,8,3)]),now),'replace')
        self.assertEqual(decide(old,table(0,full+[(3,3,5,5)]),now),'replace')
        self.assertEqual(decide(table(6,full),partial,now),'replace')
        self.assertEqual(decide(old,table(3,full),now),'newer_cache_retained')
        self.assertEqual(decide(old,table(0,[(1,1,8,2)],season='2027/2028'),now),'replace')
        self.assertEqual(decide(old,table(0,[(1,1,8,2)],scope='West'),now),'replace')
        self.assertEqual(decide(old,{**partial,'sport':'volleyball'},now),'replace')
        self.assertEqual(decide(old,{**partial,'source':'https://example.com/'},now),'replace')
        self.assertEqual(decide(None,partial,now),'replace')
        self.assertEqual(old,table(2,full))
        self.assertEqual(partial,table(0,[(1,1,8,2)]))

    def test_basketball_multi_source_record_recovery(self):
        stats=runpy.run_path(str(Path(__file__).with_name('sports-statistics.py')))
        espn=stats['espn'];ai=stats['aiscore']
        def e(**fields):
            return espn({'stats':[{'type':k,'value':v} for k,v in fields.items()]},'basketball')['overall']
        def a(**fields):return ai(fields,'basketball')['overall']
        for view in (e(wins=7,gamesplayed=10,ties=0),a(won=7,total=10,draw=0)):
            self.assertEqual((view['wins'],view['losses'],view['played']),(7,3,10))
            self.assertEqual(view['recordRecoveryBasis'],'explicit_played_and_zero_draws')
        for view in (e(losses=3,games=10,draws=0),a(lost=3,matches=10,draw=0)):
            self.assertEqual((view['wins'],view['losses']),(7,3))
        for view in (e(wins=7,gamesplayed=10),a(won=7,total=10)):
            self.assertIsNone(view['losses'])
            self.assertNotIn('recordRecoveryBasis',view)
        for view in (e(wins=11,gamesplayed=10,ties=0),e(wins=True,gamesplayed=10,ties=0),a(won=11,total=10,draw=0),a(won=True,total=10,draw=0),a(won=7,loss=3,lost=4),a(won=7,loss=3,total=11),a(won=7,overall='6-4'),a(won=7,total=10,draw=1)):
            self.assertIsNone(view['wins'])
            self.assertIsNone(view['losses'])
        self.assertEqual(a(overall='7-3')['played'],10)
        self.assertEqual(a(won=7,loss=3)['played'],10)
        self.assertEqual(a(won=0,loss=0)['played'],0)
        split=ai({'won':7,'total':10,'draw':0,'homeWon':2,'homeTotal':4,'homeDraw':0},'basketball')
        self.assertEqual(split['home']['losses'],2)
        self.assertIsNone(split['away']['wins'])
        self.assertEqual(split['overall']['losses'],3)

    def test_basketball_coherent_record_gap_priority(self):
        gap=M['missing_table_fields']
        side={'rank':3,'wins':6,'losses':4,'played':10,'draws':0}
        self.assertEqual(gap({'standings':[side,side]},'basketball'),0)
        for patch in ({'played':11},{'draws':1},{'wins':0,'losses':0,'played':0},{'wins':True},{'views':{'overall':{'wins':8}}}):
            bad={**side,**patch}
            self.assertEqual(gap({'standings':[side,bad]},'basketball'),2,patch)
        self.assertEqual(gap({'standings':[side,{**side,'rank':None}]},'basketball'),1)
        self.assertEqual(gap({'standings':[side,{**side,'views':{'overall':{'wins':None}}}]},'basketball'),0)
        today=dt.date(2026,12,8)
        key='Scores24|basketball|example'
        ctx={'provider':'Scores24','leagueSlug':'example','tableKey':key,'teamIds':['1','2']}
        row={'status':'scheduled','standings':[side,{**side,'played':11}],'sourceContexts':[ctx]}
        docs={('basketball',today.isoformat()):(None,{'matches':[row]})}
        self.assertEqual(M['basketball_today_priority'](docs,today),{key:2})
        self.assertEqual(M['table_priority'](docs,today),{key:2})
    def test_basketball_recent_completed_priority(self):
        today=dt.date(2026,12,8)
        ctx={'provider':'ESPN','feed':'basketball/nba','seasonYear':2027,'tableKey':'ESPN|basketball/nba|2027','teamIds':['1','2']}
        row={'status':'completed','sourceContexts':[ctx]}
        docs={('basketball',(today-dt.timedelta(days=1)).isoformat()):(None,{'matches':[row,{**row,'sourceConflicts':True}]}),
              ('basketball',(today-dt.timedelta(days=3)).isoformat()):(None,{'matches':[row]}),
              ('football',today.isoformat()):(None,{'matches':[row]})}
        self.assertEqual(M['table_priority'](docs,today),{ctx['tableKey']:6})
        self.assertEqual(M['previous_targets'](docs,today,{}),{ctx['tableKey']:2})
    def test_volleyball_previous_standing_demand(self):
        today=dt.date(2026,12,8);day=today.isoformat()
        feed='volleyball/womens-college-volleyball';key=f'ESPN|{feed}|2026'
        url=f'https://site.api.espn.com/apis/v2/sports/{feed}/standings?season=2026&groups=50&limit=1000'
        a={'provider':'ESPN','source':url,'seasonYear':2026,'gender':'women','basis':'latest_verified_table','scope':'Conference','name':'Alpha','teamId':'1','checkedAt':'2026-12-07T10:00:00Z'}
        row={'id':'scores24-volleyball-1','provider':'Scores24','date':day,'start':'2026-12-08T10:00:00Z','status':'completed','competition':'NCAA หญิง','gender':'women','discipline':'teams','a':'Alpha','b':'Beta','aId':'10','bId':'20','standings':[a,None]}
        def scores(rows,cache=None):
            return M['previous_targets']({('volleyball',day):(None,{'matches':rows})},today,cache or {})
        self.assertEqual(scores([row]),{key:1})
        b=dict(a,name='Beta',teamId='2')
        self.assertEqual(scores([dict(row,standings=[a,b])]),{key:2})
        ctx={'provider':'ESPN','feed':feed,'seasonYear':2026,'tableKey':key,'teamIds':['1','2']}
        self.assertEqual(scores([dict(row,sourceContexts=[ctx,ctx])]),{key:2})
        self.assertEqual(scores([row],{key:{}}),{})
        for patch in ({'sourceConflicts':True},{'gender':'men'},{'status':'cancelled'},{'aId':'20'},{'date':'2026-12-09'},{'competition':'Friendly'},{'a':'Alias'},{'standings':[dict(a,checkedAt='2026-12-08T11:00:00Z'),None]}):
            self.assertEqual(scores([dict(row,**patch)]),{},patch)
        jobs=[(key,dict(ctx,sport='volleyball'))]
        now=dt.datetime.fromisoformat('2026-12-08T15:00:00+00:00')
        self.assertEqual(len(M['prior_queue'](jobs,{}, {},now,scores([row]),4)),1)
        self.assertEqual(M['prior_queue'](jobs,{}, {key:{'checkedAt':now.isoformat()}},now,scores([row]),4),[])
    def test_basketball_previous_verified_current_pair(self):
        F=runpy.run_path(str(Path(__file__).with_name('team-match-form.py')))
        url='https://site.api.espn.com/apis/v2/sports/basketball/nba/standings?season=2027&groups=50&limit=1000'
        a={'teamId':'1','name':'Alpha','aliases':['Alpha Club'],'provider':'ESPN','source':url,'gender':'men','seasonYear':2027,'basis':'latest_verified_table'}
        b={**a,'teamId':'2','name':'Beta','aliases':[]}
        row={'id':'scores24-basketball-1','date':'2026-12-08','competition':'NBA','gender':'men','a':'Alpha Club','b':'Beta','standings':[a,b]}
        key='ESPN|basketball/nba|2027'
        table={'source':url.replace('2027&','2026&'),'end':'2026-06-30','checkedAt':'2026-07-02T12:00:00Z','season':'2025-26','teams':{'1':[[2,'East']],'2':[[4,'West']]}}
        old={key:table}
        result=F['previous_ranks'](row,old)
        self.assertEqual([r['rank'] for r in result],[2,4])
        self.assertEqual(result[0]['basis'],'verified_current_espn_team_pair')
        for changes in ({'gender':'women'},{'competition':'Friendly'},{'a':'Other club'},{'sourceConflicts':[{}]},{'date':'2025-12-08'},{'standings':[a,a]},{'standings':[a,{**b,'source':'https://example.com'}]}):
            self.assertEqual(F['previous_ranks']({**row,**changes},old),[None,None])
        self.assertEqual(F['previous_ranks'](row,{key:{**table,'end':'2027-06-30'}}),[None,None])
        self.assertEqual(F['previous_ranks'](row,{key:{**table,'source':url}}),[None,None])
        result=F['previous_ranks'](row,{key:{**table,'teams':{'1':[[2,'East'],[3,'Other']],'2':[[4,'West']]}}})
        self.assertIsNone(result[0]);self.assertEqual(result[1]['rank'],4)
        # Do not override a direct previous rank with conflicting table evidence.
        bound={**row,'sourceContexts':[{'tableKey':key,'teamIds':['1','2']}]}
        self.assertNotIn('basis',F['previous_ranks'](bound,old)[0])
    def test_basketball_previous_table_demand_without_context(self):
        day=dt.date(2026,12,8)
        key='ESPN|basketball/womens-college-basketball|2027'
        url='https://site.api.espn.com/apis/v2/sports/basketball/womens-college-basketball/standings?season=2027&groups=50&limit=1000'
        a={'teamId':'1','name':'Alpha Club','provider':'ESPN','source':url,'seasonYear':2027,'gender':'women','basis':'latest_verified_table','scope':'East','checkedAt':'2026-12-08T09:00:00Z'}
        row={'id':'betapilive-basketball-1','provider':'Betapilive','date':day.isoformat(),'start':'2026-12-08T13:00:00Z','status':'scheduled','competition':'WNCAA','gender':'women','a':'Alpha Club Women','b':'Beta Club','aId':'10','bId':'20','standings':[a,None]}
        demand=M['basketball_prior_standing_targets']
        self.assertEqual(demand(row,day.isoformat(),{}),{(key,0,'1')})
        self.assertEqual(demand({**row,'a':'Beta Club','b':'Alpha Club','standings':[None,a]},day.isoformat(),{}),{(key,1,'1')})
        self.assertEqual(demand(row,day.isoformat(),{key:{}}),set())
        for changes in ({'a':'Alpha'},{'aId':'0'},{'bId':'10'},{'gender':'men'},{'competition':'Friendly'},{'sourceConflicts':True},{'discipline':'ebasketball'},{'start':'2026-12-09T13:00:00Z'},{'provider':'ESPN'},{'standings':[{**a,'checkedAt':'2099-01-01T00:00:00Z'},None]}):
            self.assertEqual(demand({**row,**changes},day.isoformat(),{}),set(),changes)
        def targets(r):
            return M['previous_targets']({('basketball',day.isoformat()):(None,{'matches':[r]})},day,{})
        self.assertEqual(targets(row),{key:1})
        ctx={'provider':'ESPN','tableKey':key,'feed':'basketball/womens-college-basketball','seasonYear':2027,'teamIds':['1','2']}
        self.assertEqual(targets({**row,'sourceContexts':[ctx]}),{key:2})
        docs={('basketball',day.isoformat()):(None,{'matches':[row,row]})}
        jobs=M['basketball_prior_jobs'](docs,day,{},[])
        self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0][0],key)
        self.assertEqual(jobs[0][1]['feed'],ctx['feed'])
        now=dt.datetime.fromisoformat('2026-12-08T15:00:00+00:00')
        queue=M['prior_queue'](jobs,{}, {},now,M['previous_targets'](docs,day,{}),4)
        self.assertEqual(len(queue),1)
        self.assertEqual(queue[0][2],2026)
        self.assertEqual(M['prior_queue'](jobs,{}, {key:{'checkedAt':now.isoformat()}},now,targets(row),4),[])
        self.assertEqual(M['basketball_prior_jobs'](docs,day,{key:{}},[]),[])
        for patch in ({'sourceConflicts':True},{'status':'cancelled'},{'a':'Wrong team'},{'competition':'Friendly'}):
            self.assertEqual(M['basketball_prior_jobs']({('basketball',day.isoformat()):(None,{'matches':[dict(row,**patch)]})},day,{},[]),[],patch)
        existing=[(key,dict(ctx,sport='basketball'))]
        self.assertEqual(M['basketball_prior_jobs'](docs,day,{},existing),existing)
        self.assertEqual(M['basketball_prior_jobs'](docs,day,{},existing)[0][1],existing[0][1])
        self.assertEqual(M['basketball_prior_jobs']({('volleyball',day.isoformat()):(None,{'matches':[row]})},day,{},[]),[])


    def test_basketball_previous_verified_single_team(self):
        F=runpy.run_path(str(Path(__file__).with_name('team-match-form.py')))
        url='https://site.api.espn.com/apis/v2/sports/basketball/nba/standings?season=2027&groups=50&limit=1000'
        a={'teamId':'1','name':'Alpha Club','aliases':['Alpha'],'provider':'ESPN','source':url,'gender':'men','seasonYear':2027,'basis':'latest_verified_table','scope':'East','checkedAt':'2026-12-08T09:00:00Z'}
        row={'id':'scores24-basketball-1','provider':'Scores24','date':'2026-12-08','competition':'NBA','gender':'men','a':'Alpha Club','b':'Beta','aId':'10','bId':'20','standings':[a,None]}
        key='ESPN|basketball/nba|2027'
        table={'source':url.replace('2027&','2026&'),'end':'2026-06-30','checkedAt':'2026-07-02T12:00:00Z','season':'2025-26','teams':{'1':[[2,'East']]}}
        old={key:table}
        result=F['previous_ranks'](row,old)
        self.assertEqual(result[0]['rank'],2)
        self.assertEqual(result[0]['basis'],'verified_current_espn_single_team')
        self.assertIsNone(result[1])
        reverse={**row,'a':'Beta','b':'Alpha Club','aId':'20','bId':'10','standings':[None,a]}
        self.assertEqual(F['previous_ranks'](reverse,old),[None,result[0]])
        for changes in ({'a':'Alpha'},{'aId':'0'},{'bId':'10'},{'b':'Alpha Club'},{'gender':'women'},{'competition':'Friendly'},{'provider':'ESPN'},{'sourceConflicts':True},{'standings':[{**a,'checkedAt':'2099-01-01T00:00:00Z'},None]}):
            self.assertEqual(F['previous_ranks']({**row,**changes},old),[None,None])
        self.assertEqual(F['previous_ranks'](row,{key:{**table,'teams':{'1':[[2,'East'],[4,'Other']]}}}),[None,None])
    def test_basketball_native_previous_single_alias(self):
        F=runpy.run_path(str(Path(__file__).with_name('team-match-form.py')))
        key='ESPN|basketball/nba|2027'
        url='https://site.api.espn.com/apis/v2/sports/basketball/nba/standings?season=2027&groups=50&limit=1000'
        s={'teamId':'1','name':'Alpha Club','aliases':['Alpha'],'provider':'ESPN','source':url,'gender':'men','seasonYear':2027,'basis':'latest_verified_table','scope':'East','checkedAt':'2026-12-08T09:00:00Z'}
        ctx={'provider':'ESPN','tableKey':key,'feed':'basketball/nba','leagueSlug':'nba','leagueName':'NBA','seasonYear':2027,'teamIds':['1','2']}
        row={'id':'espn-basketball-123','provider':'ESPN','date':'2026-12-08','start':'2026-12-08T13:00:00Z','competition':'NBA','gender':'men','a':'Alpha','b':'Beta','aId':'1','bId':'2','standings':[s,None],'sourceContexts':[ctx]}
        table={'source':url.replace('2027&','2026&'),'end':'2026-06-30','checkedAt':'2026-07-02T12:00:00Z','season':'2025-26','teams':{'1':[[2,'East']]}}
        recover=F['basketball_previous_from_standings']
        prev={key:table}
        result=recover(row,prev)
        self.assertEqual(result[0]['rank'],2)
        self.assertIsNone(result[1])
        reverse={**row,'a':'Beta','b':'Alpha','aId':'2','bId':'1','standings':[None,s],'sourceContexts':[{**ctx,'teamIds':['2','1']}]}
        self.assertEqual(recover(reverse,prev),[None,result[0]])
        for patch in ({'provider':'Scores24'},{'id':'scores24-basketball-123'},{'aId':'99'},{'bId':'1'},{'sourceContexts':[]},{'sourceContexts':[ctx,ctx]},{'kickoffConfirmed':False},{'start':'2026-12-09T13:00:00Z'},{'sourceConflicts':True},{'a':'Unknown'}):
            self.assertEqual(recover({**row,**patch},prev),[None,None],patch)
        for patch in ({'teamIds':['2','1']},{'seasonYear':2026},{'leagueSlug':'wnba'},{'feed':'basketball/wnba'},{'leagueName':'WNBA'},{'tableEligible':False}):
            self.assertEqual(recover({**row,'sourceContexts':[{**ctx,**patch}]},prev),[None,None],patch)
        self.assertEqual(recover(row,{key:{**table,'checkedAt':'2099-01-01T00:00:00Z'}}),[None,None])
        self.assertEqual(recover(row,{key:{**table,'teams':{'1':[[2,'East'],[3,'Other']]}}}),[None,None])

    def test_wncaa_previous_rank_scope(self):
        F=runpy.run_path(str(Path(__file__).with_name('team-match-form.py')))
        url='https://site.api.espn.com/apis/v2/sports/basketball/womens-college-basketball/standings?season=2027&groups=50&limit=1000'
        a={'teamId':'1','name':'Alpha','provider':'ESPN','source':url,'gender':'women','seasonYear':2027,'basis':'latest_verified_table'}
        b={**a,'teamId':'2','name':'Beta'}
        row={'id':'betapilive-basketball-1','date':'2026-12-08','competition':'WNCAA','gender':'women','a':'Alpha','b':'Beta','standings':[a,b]}
        key='ESPN|basketball/womens-college-basketball|2027'
        prev={key:{'source':url.replace('2027&','2026&'),'end':'2026-06-30','checkedAt':'2026-07-02T12:00:00Z','season':'2025-26','teams':{'1':[[2,'East']],'2':[[4,'East']]}}}
        self.assertEqual([r['rank'] for r in F['previous_ranks'](row,prev)],[2,4])
        for change in ({'gender':'men'},{'competition':'WNCAA Friendly'},{'sourceConflicts':True}):
            self.assertEqual(F['previous_ranks']({**row,**change},prev),[None,None])

    def test_retained_basketball_rank_preview(self):
        import gzip,json
        from zoneinfo import ZoneInfo
        root=Path(__file__).resolve().parents[1]
        F=runpy.run_path(str(root/'scripts/team-match-form.py'))
        cache=root/'data/previous-league-tables.json.gz'
        if not cache.exists():self.skipTest('no retained prior table cache')
        previous=json.loads(gzip.decompress(cache.read_bytes()))
        today=dt.datetime.now(ZoneInfo('Asia/Bangkok')).date()
        totals=[]
        for delta in (-2,-1,0,1,2):
            day=(today+dt.timedelta(days=delta)).isoformat()
            p=root/'dist/sports-daily/basketball'/(day+'.json.gz')
            if not p.exists():continue
            doc=json.loads(gzip.decompress(p.read_bytes()))
            n=before=after=single=0
            for row in doc['matches']:
                # Suppress only the new fallback to obtain the prior behavior.
                baseline=F['previous_ranks']({**row,'id':'baseline-basketball'},previous)
                result=F['previous_ranks'](row,previous)
                for old,new in zip(baseline,result):
                    if old is not None:self.assertEqual(old,new)
                n+=2;before+=sum(r is not None for r in baseline);after+=sum(r is not None for r in result)
                single+=sum(isinstance(r,dict) and r.get('basis')=='verified_current_espn_single_team' for r in result)
            totals.append({'date':day,'eligibleSides':n,'baseline':before,'proposed':after,'additional':after-before,'singleTeamRecovered':single})
        print('BASKETBALL_PREVIOUS_RANK_PREVIEW '+json.dumps(totals),flush=True)


    def test_basketball_overlay_standings(self):
        F=runpy.run_path(str(Path(__file__).with_name('team-match-form.py')))
        date='2026-12-08';now=dt.datetime.fromisoformat('2026-12-08T12:00:00+00:00')
        url='https://site.api.espn.com/apis/v2/sports/basketball/nba/standings?season=2027&groups=50&limit=1000'
        a={'teamId':'1','name':'Alpha Club','rank':3,'wins':6,'losses':4,'provider':'ESPN','source':url,'seasonYear':2027,'gender':'men','basis':'latest_verified_table','scope':'East','checkedAt':'2026-12-08T09:00:00Z'}
        b={**a,'teamId':'2','name':'Beta Club','rank':5}
        key='ESPN|basketball/nba|2027'
        table={'sport':'basketball','provider':'ESPN','gender':'men','source':url,'rows':[a,b]}
        prev={key:{'source':url.replace('2027&','2026&'),'season':'2025-26','end':'2026-06-30','checkedAt':'2026-07-02T00:00:00Z','teams':{'1':[[2,'East']],'2':[[4,'East']]}}}
        row={'id':'mo-basketball-123-0123456789abcdef','sourceMatchId':'123','provider':'MoviOdds','source':'https://moviodds.com/odds?sport=basketball','supplemental':True,'date':date,'start':'2026-12-08T13:00:00Z','checkedAt':'2026-12-08T10:00:00Z','a':'Alpha Club','b':'Beta Club','competition':'NBA','sourceSignature':{'home':'Alpha Club','away':'Beta Club','league':'NBA','kickoffUtc':'2026-12-08T13:00:00Z'}}
        project=F['basketball_overlay_standings']
        result=project([row],{key:table},prev,date,now)[row['id']]
        self.assertEqual(result['standings'],[a,b]);self.assertEqual([r['rank'] for r in result['previous']],[2,4])
        self.assertNotIn('standings',row)
        rankless={**a,'rank':None,'views':{'overall':{'wins':6,'losses':4,'played':10}}}
        result=project([row],{key:{**table,'rows':[rankless,b]}},prev,date,now)[row['id']]
        self.assertIsNone(result['standings'][0]['rank'])
        self.assertEqual(result['standings'][0]['wins'],6)
        invalid={**rankless,'views':{'overall':{'wins':6,'losses':4,'played':11}}}
        self.assertEqual(project([row],{key:{**table,'rows':[invalid,b]}},prev,date,now),{})

        for change in ({'a':'Other'},{'gender':'women'},{'discipline':'ebasketball'},{'sourceConflicts':True},{'checkedAt':'2026-12-09T00:00:00Z'},{'competition':'WNBA'}):
            self.assertEqual(project([{**row,**change}],{key:table},prev,date,now),{})
        self.assertEqual(project([row,row],{key:table},prev,date,now),{})
        self.assertEqual(project([row],{key:{**table,'rows':[a,b,{**a,'rank':6}]}},prev,date,now),{})
    def test_basketball_overlay_retained_preview(self):
        import gzip,json
        from zoneinfo import ZoneInfo
        root=Path(__file__).resolve().parents[1];F=runpy.run_path(str(root/'scripts/team-match-form.py'))
        state=F['ROOT']/'data/sports-context.json.gz';prior=root/'data/previous-league-tables.json.gz'
        if not state.exists() or not prior.exists():self.skipTest('retained table data absent')
        tables=json.loads(gzip.decompress(state.read_bytes())).get('tables',{})
        previous=json.loads(gzip.decompress(prior.read_bytes()));now=dt.datetime.now(dt.timezone.utc)
        day=now.astimezone(ZoneInfo('Asia/Bangkok')).date().isoformat()
        path=root/'dist/moviodds-daily/basketball'/(day+'.json.gz')
        if not path.exists():self.skipTest('overlay absent')
        rows=json.loads(gzip.decompress(path.read_bytes()))['matches']
        result=F['basketball_overlay_standings'](rows,tables,previous,day,now)
        verified_record=runpy.run_path(str(root/'scripts/sports-statistics.py'))['basketball_verified_record']
        print('BASKETBALL_OVERLAY_STANDING_PREVIEW '+json.dumps({'date':day,'rows':len(rows),'projectedFixtures':len(result),'rankedSides':sum(sum(s.get('rank') is not None for s in v['standings']) for v in result.values()),'recordSides':sum(sum(verified_record(s) for s in v['standings']) for v in result.values()),'priorSides':sum(sum(r is not None for r in v['previous']) for v in result.values())}),flush=True)

if __name__=="__main__":
    unittest.main()
