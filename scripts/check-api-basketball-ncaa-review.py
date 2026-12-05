import pathlib,runpy,unittest
R=runpy.run_path(str(pathlib.Path(__file__).with_name('review-api-basketball-ncaa.py')))
DAY='2026-12-02'
START=DAY+'T03:00:00+00:00'
def source(i,league,a,b):
    return {'sourceMatchId':str(i),'leagueId':league,'competition':'NCAA' if league=='116' else 'NCAA Women','country':'USA','a':a,'b':b,'aId':i*2,'bId':i*2+1,'season':'2026-2027','start':START,'sourceStatus':'NS'}
def row(i,a,b,gender):
    return {'id':str(i),'date':DAY,'start':START,'competition':'National Collegiate Athletic Association (NCAA)','country':'United States','a':a,'b':b,'gender':gender,'status':'scheduled'}
class Review(unittest.TestCase):
    def test_espn_division_one_context_binding(self):
        I=R['I']
        f={'id':'1','leagueId':'116','league':'NCAA','country':'USA','season':'2026-2027',
           'home':'Kennesaw State','away':'Florida A&M','homeId':1963,'awayId':1910,
           'kickoff_utc':START,'status':'FT','reportedTotal':[70,54],'sport':I['M']['SPORTS']['basketball']}
        r=row(10,'Kennesaw State Owls','Florida A&M Rattlers','men')
        label="NCAA Men's Basketball";slug='mens-college-basketball'
        ctx={'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'leagueName':label,'seasonYear':2027,'tableKey':'ESPN|basketball/'+slug+'|2027','teamIds':['101','102']}
        r.update(competition=label,country='',status='completed',score=['70','54'],sourceContexts=[ctx])
        self.assertIn('1',I['resolve_games']([f],[r],'basketball')[1])
        self.assertEqual(r['country'],'')
        self.assertEqual(I['resolve_games']([f],[{**r,'score':['70','55']}],'basketball')[1],{})
        for field,value in [('country','Canada'),('gender','women'),('sourceContexts',[]),('sourceContexts',[ctx,ctx]),('sourceContexts',[{**ctx,'seasonYear':2026}]),('sourceContexts',[{**ctx,'feed':'basketball/womens-college-basketball'}]),('sourceContexts',[{**ctx,'teamIds':['101','101']}])]:
            self.assertEqual(I['resolve_games']([f],[{**r,field:value}],'basketball')[1],{},field)
        self.assertEqual(I['resolve_games']([{**f,'season':'2025-2026'}],[r],'basketball')[1],{})
        self.assertEqual(I['resolve_games']([f],[r,{**r,'id':'11'}],'basketball')[1],{})
        exact={**f,'home':r['a'],'away':r['b'],'homeId':123,'awayId':124}
        self.assertEqual(I['resolve_games']([exact],[r],'basketball')[1]['1']['_movioddsMappingMode'],'api_basketball_espn_ncaa_context_exact')
        self.assertEqual(I['resolve_games']([exact],[{**r,'score':['70','55']}],'basketball')[1],{})
        self.assertEqual(R['evaluate']([source(1,'116','Example State','Example College')],[r],DAY)['ncaa']['men']['canonicalScopeRows'],1)
    def test_observed_espn_only_aliases(self):
        I=R['I']
        f={'id':'1','leagueId':'116','league':'NCAA','country':'USA','season':'2026-2027',
           'home':'UConn','away':'Rider','homeId':2179,'awayId':2093,
           'kickoff_utc':START,'status':'FT','reportedTotal':[103,49],'sport':I['M']['SPORTS']['basketball']}
        r=row(10,'UConn Huskies','Rider Broncs','men')
        label="NCAA Men's Basketball";slug='mens-college-basketball'
        ctx={'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'leagueName':label,'seasonYear':2027,'tableKey':'ESPN|basketball/'+slug+'|2027','teamIds':['101','102']}
        r.update(competition=label,country='',status='completed',score=['103','49'],sourceContexts=[ctx])
        self.assertIn('1',I['resolve_games']([f],[r],'basketball')[1])
        for field,value in [('sourceContexts',[]),('score',['103','50']),('gender','women'),('country','Canada')]:
            self.assertEqual(I['resolve_games']([f],[{**r,field:value}],'basketball')[1],{},field)
        self.assertEqual(I['resolve_games']([{**f,'homeId':999999}],[r],'basketball')[1],{})
        self.assertEqual(I['resolve_games']([f],[r,{**r,'id':'11'}],'basketball')[1],{})
        legacy={**r,'competition':'National Collegiate Athletic Association (NCAA)','country':'USA','sourceContexts':[]}
        self.assertEqual(I['resolve_games']([f],[legacy],'basketball')[1],{})
    def test_espn_expansion_preserves_legacy_identity(self):
        I=R['I']
        f={'id':'1','leagueId':'116','league':'NCAA','country':'USA','season':'2026-2027',
           'home':'Seattle','away':'Norfolk State','homeId':243,'awayId':196,
           'kickoff_utc':START,'status':'FT','reportedTotal':[89,38],'sport':I['M']['SPORTS']['basketball']}
        legacy=row(10,'Seattle Redhawks','Norfolk State Spartans','men')
        legacy.update(status='completed',score=['89','38'])
        label="NCAA Men's Basketball";slug='mens-college-basketball'
        ctx={'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'leagueName':label,'seasonYear':2027,'tableKey':'ESPN|basketball/'+slug+'|2027','teamIds':['101','102']}
        alternate={**legacy,'id':'11','a':'Seattle U Redhawks','competition':label,'country':'','sourceContexts':[ctx]}
        before=I['resolve_games']([f],[legacy],'basketball')[1]
        self.assertIn('1',before)
        self.assertEqual(I['resolve_games']([f],[legacy,alternate],'basketball')[1]['1']['id'],before['1']['id'])
        self.assertEqual(I['resolve_games']([f],[alternate],'basketball')[1]['1']['id'],'11')
        self.assertEqual(I['resolve_games']([f],[alternate,{**alternate,'id':'12'}],'basketball')[1],{})
    def test_extended_school_anchor_reviewed_aliases(self):
        I=R['I']
        f={'id':'1','leagueId':'116','league':'NCAA','country':'USA','season':'2026-2027',
           'home':'Western Michigan','away':'Buffalo','homeId':2202,'awayId':1845,
           'kickoff_utc':START,'status':'NS','sport':I['M']['SPORTS']['basketball']}
        r=row(10,'Western Michigan Broncos','Buffalo Bulls','men')
        label="NCAA Men's Basketball";slug='mens-college-basketball'
        ctx={'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'leagueName':label,'seasonYear':2027,'tableKey':'ESPN|basketball/'+slug+'|2027','teamIds':['101','102']}
        r.update(competition=label,country='',status='scheduled',sourceContexts=[ctx])
        self.assertIn('1',I['resolve_games']([f],[r],'basketball')[1])
        for field,value in [('sourceContexts',[]),('status','postponed'),('gender','women'),('country','Canada')]:
            self.assertEqual(I['resolve_games']([f],[{**r,field:value}],'basketball')[1],{},field)
        self.assertEqual(I['resolve_games']([{**f,'homeId':999999}],[r],'basketball')[1],{})
        self.assertEqual(I['resolve_games']([f],[r,{**r,'id':'11'}],'basketball')[1],{})
        w={**f,'leagueId':'423','league':'NCAA Women','home':'Navy W','away':'Old Dominion W','homeId':7039,'awayId':7084,'status':'FT','reportedTotal':[83,79]}
        wl="NCAA Women's Basketball";ws='womens-college-basketball'
        wr={**r,'a':'Navy Midshipmen','b':'Old Dominion Monarchs','gender':'women','competition':wl,'status':'completed','score':['83','79'],'sourceContexts':[{**ctx,'feed':'basketball/'+ws,'leagueSlug':ws,'leagueName':wl,'tableKey':'ESPN|basketball/'+ws+'|2027'}]}
        self.assertIn('1',I['resolve_games']([w],[wr],'basketball')[1])
        self.assertEqual(I['resolve_games']([w],[{**wr,'score':['83','78']}],'basketball')[1],{})
    def test_dec04_dec05_reviewed_espn_aliases(self):
        I=R['I']
        cases=[
            ('116','NCAA','men','Vermont','Princeton',2187,2084,'Vermont Catamounts','Princeton Tigers',[73,78]),
            ('423','NCAA Women','women','Winthrop W','Chicago State W',7280,6821,'Winthrop Eagles','Chicago State Cougars',[80,42]),
            ('116','NCAA','men','Marist','Sacred Heart',1982,2102,'Marist Red Foxes','Sacred Heart Pioneers',[54,63])]
        for lid,league,gender,a,b,aid,bid,ca,cb,total in cases:
            f={'id':'1','leagueId':lid,'league':league,'country':'USA','season':'2026-2027',
               'home':a,'away':b,'homeId':aid,'awayId':bid,'kickoff_utc':START,'status':'FT',
               'reportedTotal':total,'sport':I['M']['SPORTS']['basketball']}
            slug=gender+'s-college-basketball'
            label="NCAA "+gender.capitalize()+"'s Basketball"
            ctx={'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'leagueName':label,
                 'seasonYear':2027,'tableKey':'ESPN|basketball/'+slug+'|2027','teamIds':['101','102']}
            r=row(10,ca,cb,gender)
            r.update(competition=label,country='',status='completed',score=total,sourceContexts=[ctx])
            self.assertIn('1',I['resolve_games']([f],[r],'basketball')[1])
            for changes in ({'score':[total[0]+1,total[1]]},{'sourceContexts':[]},{'status':'scheduled'}):
                self.assertEqual(I['resolve_games']([f],[{**r,**changes}],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([{**f,'homeId':999999}],[r],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([f],[r,{**r,'id':'11'}],'basketball')[1],{})
    def test_second_dec05_completed_espn_aliases(self):
        I=R['I']
        cases=[
            ('116','NCAA','men','Iona','Quinnipiac',1949,241,'Iona Gaels','Quinnipiac Bobcats'),
            ('423','NCAA Women','women','North Florida W','South Alabama W',7060,7146,'North Florida Ospreys','South Alabama Jaguars')]
        for lid,league,gender,a,b,aid,bid,ca,cb in cases:
            f={'id':'1','leagueId':lid,'league':league,'country':'USA','season':'2026-2027',
               'home':a,'away':b,'homeId':aid,'awayId':bid,'kickoff_utc':START,'status':'FT',
               'reportedTotal':[71,63],'sport':I['M']['SPORTS']['basketball']}
            slug=gender+'s-college-basketball'
            label="NCAA "+gender.capitalize()+"'s Basketball"
            ctx={'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'leagueName':label,
                 'seasonYear':2027,'tableKey':'ESPN|basketball/'+slug+'|2027','teamIds':['101','102']}
            r=row(10,ca,cb,gender)
            r.update(competition=label,country='',status='completed',score=[71,63],sourceContexts=[ctx])
            self.assertIn('1',I['resolve_games']([f],[r],'basketball')[1])
            for changes in ({'score':[72,63]},{'sourceContexts':[]},{'start':DAY+'T05:00:00+00:00'}):
                self.assertEqual(I['resolve_games']([f],[{**r,**changes}],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([{**f,'homeId':999999}],[r],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([f],[r,{**r,'id':'11'}],'basketball')[1],{})
    def test_dec06_scheduled_espn_aliases(self):
        I=R['I']
        cases=[
            ('116','NCAA','men','New Mexico','New Mexico State',2034,2035,'New Mexico Lobos','New Mexico State Aggies'),
            ('423','NCAA Women','women','Florida International W','Florida Atlantic W',6891,6888,'Florida International Panthers','Florida Atlantic Owls')]
        for lid,league,gender,a,b,aid,bid,ca,cb in cases:
            f={'id':'1','leagueId':lid,'league':league,'country':'USA','season':'2026-2027',
               'home':a,'away':b,'homeId':aid,'awayId':bid,'kickoff_utc':START,'status':'NS',
               'sport':I['M']['SPORTS']['basketball']}
            slug=gender+'s-college-basketball'
            label="NCAA "+gender.capitalize()+"'s Basketball"
            ctx={'provider':'ESPN','feed':'basketball/'+slug,'leagueSlug':slug,'leagueName':label,
                 'seasonYear':2027,'tableKey':'ESPN|basketball/'+slug+'|2027','teamIds':['101','102']}
            r=row(10,ca,cb,gender)
            r.update(competition=label,country='',status='scheduled',sourceContexts=[ctx])
            self.assertIn('1',I['resolve_games']([f],[r],'basketball')[1])
            for changes in ({'status':'completed','score':[71,63]},{'sourceContexts':[]},{'start':DAY+'T05:00:00+00:00'}):
                self.assertEqual(I['resolve_games']([f],[{**r,**changes}],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([{**f,'homeId':999999}],[r],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([f],[r,{**r,'id':'11'}],'basketball')[1],{})
    def test_scope_and_hints(self):
        report=R['evaluate']([source(1,'116','Example State','Example College'),source(2,'423','Example State W','Example College W')],[row(10,'Example State Wildcats','Example College','men')],DAY)
        self.assertTrue(report['reviewOnly'])
        self.assertEqual(report['ncaa']['men']['counts'],{'one_exact_review':1})
        self.assertEqual(report['ncaa']['women']['counts'],{'no_canonical_scope':1})
    def test_no_cross_gender(self):
        r=row(10,'Example State','Example College','women')
        report=R['evaluate']([source(1,'116','Example State','Example College')],[r],DAY)
        self.assertEqual(report['ncaa']['men']['counts'],{'no_canonical_scope':1})
    def test_ncaa_gender_guard_all_paths(self):
        I=R['I'];g=source(1,'116','Example State','Example College')
        def normalized(s):
            return {'id':s['sourceMatchId'],'leagueId':s['leagueId'],'league':s['competition'],'country':s['country'],'home':s['a'],'away':s['b'],'kickoff_utc':s['start'],'status':s['sourceStatus'],'sport':I['M']['SPORTS']['basketball']}
        f=normalized(g)
        for label in ('NCAA','National Collegiate Athletic Association (NCAA)'):
            r=row(10,g['a'],g['b'],'women');r['competition']=label
            _,links,reasons=I['resolve_games']([f],[r],'basketball')
            self.assertEqual(links,{})
            self.assertEqual(reasons.get('1'),'ncaa_gender_conflict')
            r['gender']='men'
            self.assertIn('1',I['resolve_games']([f],[r],'basketball')[1])
        w=normalized(source(2,'423','Example State','Example College'))
        self.assertFalse(I['basketball_ncaa_gender_ok'](w,{'competition':'NCAA','gender':''}))
        self.assertFalse(I['basketball_ncaa_gender_ok'](w,{'competition':'NCAA Women','gender':'men'}))
        self.assertTrue(I['basketball_ncaa_gender_ok'](w,{'competition':'NCAA Women','gender':''}))
        self.assertTrue(I['basketball_ncaa_gender_ok'](w,{'competition':'NCAA','gender':'women'}))
        self.assertFalse(I['basketball_ncaa_gender_ok'](f,{'competition':'NCAA Women','gender':'men'}))
    def test_observed_ncaa_women_crosswalk(self):
        I=R['I']
        f={'id':'530521','leagueId':'423','league':'NCAA Women','country':'USA',
           'home':'Sacred Heart Pioneers W','away':'Holy Cross W','homeId':7126,'awayId':6923,
           'kickoff_utc':START,'status':'FT','reportedTotal':[55,61],'sport':I['M']['SPORTS']['basketball']}
        r=row(10,'Holy Cross Crusaders (Women)','Sacred Heart Pioneers (Women)','women')
        r.update(competition='WNCAA',status='completed',score=['61','55'])
        self.assertTrue(I['resolve_games']([f],[r],'basketball')[1]['530521']['_movioddsReversed'])
        for field,value in [('gender','men'),('competition','NCAA'),('score',['61','54']),('status','postponed')]:
            self.assertEqual(I['resolve_games']([f],[{**r,field:value}],'basketball')[1],{},field)
        self.assertEqual(I['resolve_games']([{**f,'awayId':6924}],[r],'basketball')[1],{})
        self.assertEqual(I['resolve_games']([f],[r,{**r,'id':'11'}],'basketball')[1],{})
        self.assertTrue(I['basketball_ncaa_gender_ok'](f,{'competition':'WNCAA','gender':''}))
    def test_observed_ncaa_men_crosswalk(self):
        I=R['I']
        f={'id':'527367','leagueId':'116','league':'NCAA','country':'USA',
           'home':'Kennesaw State','away':'Florida A&M','homeId':1963,'awayId':1910,
           'kickoff_utc':START,'status':'FT','reportedTotal':[70,54],'sport':I['M']['SPORTS']['basketball']}
        r=row(10,'Kennesaw State Owls','Florida A&M Rattlers','men')
        r.update(status='completed',score=['70','54'])
        self.assertIn('527367',I['resolve_games']([f],[r],'basketball')[1])
        self.assertEqual(I['resolve_games']([f],[{**r,'score':['70','55']}],'basketball')[1],{})
        self.assertEqual(I['resolve_games']([f],[{**r,'gender':'women'}],'basketball')[1],{})
    def test_extended_review_time_difference_and_women_markers(self):
        f={'home':'North Dakota State W','away':'South Dakota State W','kickoff_utc':START,'status':'FT','reportedTotal':[70,62]}
        r=row(10,'South Dakota State Jackrabbits (Women)','North Dakota State Bison (Women)','women')
        r.update(competition='WNCAA',start=DAY+'T05:00:00+00:00',status='completed',score=['62','70'])
        result=R['unresolved_review'](f,[r],'women')
        self.assertEqual(result['reason'],'time_difference_review')
        self.assertEqual(result['candidateCount'],1)
        self.assertTrue(result['candidates'][0]['sameFinal'])
        self.assertTrue(result['candidates'][0]['reversed'])
        self.assertEqual(result['candidates'][0]['deltaSeconds'],7200)
        self.assertEqual(R['unresolved_review'](f,[r,{**r,'id':'11'}],'women')['reason'],'ambiguous_extended_candidates')
        self.assertEqual(R['ncaa_category']({'competition':'WNCAA','gender':''}),'women')
        self.assertEqual(R['ncaa_category']({'competition':'WNCAA','gender':'men'}),'conflict')
    def test_extended_review_never_score_only_or_generic_school(self):
        f={'home':'Central W','away':'University W','kickoff_utc':START,'status':'FT','reportedTotal':[70,62]}
        r=row(10,'Central College (Women)','University State (Women)','women')
        r.update(competition='WNCAA',status='completed',score=['70','62'])
        self.assertEqual(R['unresolved_review'](f,[r],'women')['reason'],'no_school_or_score_anchor')
        self.assertEqual(R['school_anchor']('Ohio State W','Ohio (Women)','women'),0)
        self.assertEqual(R['school_anchor']('Washington State','Washington','men'),1)
    def test_extended_review_is_included_in_report(self):
        s=source(1,'423','North Dakota State W','South Dakota State W')
        s.update(sourceStatus='FT',score=[70,62],scoreBasis='provider_reported')
        r=row(10,'South Dakota State Jackrabbits (Women)','North Dakota State Bison (Women)','women')
        r.update(competition='WNCAA',start=DAY+'T05:00:00+00:00',status='completed',score=['62','70'])
        result=R['evaluate']([s],[r],DAY)['ncaa']['women']
        self.assertEqual(result['extendedReviewCounts'],{'time_difference_review':1})
        self.assertEqual(result['extendedExamples'][0]['candidateCount'],1)
        self.assertTrue(result['extendedExamples'][0]['candidates'][0]['sameFinal'])
        self.assertEqual(result['counts'],{'no_nearby_canonical_fixture':1})
    def test_second_ncaa_crosswalk_school_names(self):
        I=R['I']
        cases=[
            ('116','NCAA',2039,177,'North Carolina','Arkansas','North Carolina Tar Heels','Arkansas Razorbacks','National Collegiate Athletic Association (NCAA)','men','NS',None),
            ('423','NCAA Women',7102,7062,'Prairie View A&M W','North Texas-Dallas W','Prairie View A&M Panthers (Women)','UNT Dallas Trailblazers (Women)','WNCAA','women','FT',[86,54]),
            ('116','NCAA',1505,2075,'UMKC','Peru State','Kansas City Roos','Peru State','National Collegiate Athletic Association (NCAA)','men','FT',[102,57]),
        ]
        for league,label,hid,aid,a,b,ca,cb,comp,gender,state,score in cases:
            f={'id':'1','leagueId':league,'league':label,'country':'USA','home':a,'away':b,'homeId':hid,'awayId':aid,'kickoff_utc':START,'status':state,'reportedTotal':score,'sport':I['M']['SPORTS']['basketball']}
            r=row(10,ca,cb,gender);r.update(competition=comp,status='scheduled' if state=='NS' else 'completed',score=score)
            self.assertIn('1',I['resolve_games']([f],[r],'basketball')[1])
            self.assertEqual(I['resolve_games']([{**f,'homeId':999999}],[r],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([f],[{**r,'start':DAY+'T04:00:00+00:00'}],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([f],[{**r,'status':'postponed'}],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([f],[r,{**r,'id':'11'}],'basketball')[1],{})
    def test_dec3_school_crosswalk(self):
        I=R['I']
        for league,label,hid,aid,a,b,ca,cb,comp,gender in [
            ('116','NCAA',186,2169,'Georgetown','UMass Lowell','Georgetown Hoyas','UMass Lowell River Hawks','National Collegiate Athletic Association (NCAA)','men'),
            ('423','NCAA Women',7208,8169,'Tulsa Golden Hurricane W','Oklahoma Baptist W','Tulsa Golden Hurricane (Women)','Oklahoma Baptist (Zh)','WNCAA','women'),
            ('423','NCAA Women',6853,7142,'Dartmouth W','Siena W','Dartmouth Big Green (Women)','Siena (Women)','WNCAA','women')]:
            f={'id':'1','leagueId':league,'league':label,'country':'USA','home':a,'away':b,'homeId':hid,'awayId':aid,'kickoff_utc':START,'status':'NS','reportedTotal':None,'sport':I['M']['SPORTS']['basketball']}
            r=row(10,ca,cb,gender);r.update(competition=comp,status='scheduled',score=None)
            self.assertIn('1',I['resolve_games']([f],[r],'basketball')[1])
            self.assertEqual(I['resolve_games']([{**f,'awayId':999999}],[r],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([f],[{**r,'gender':'men' if gender=='women' else 'women'}],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([f],[{**r,'status':'postponed'}],'basketball')[1],{})
            self.assertEqual(I['resolve_games']([f],[r,{**r,'id':'11'}],'basketball')[1],{})
    def test_conflict_and_date(self):
        r=row(10,'Example State Wildcats','Example College','men');r['sourceConflicts']=['test']
        report=R['evaluate']([source(1,'116','Example State','Example College')],[r],DAY)
        self.assertEqual(report['ncaa']['men']['counts'],{'no_canonical_scope':1})
if __name__=='__main__':unittest.main(verbosity=2)
