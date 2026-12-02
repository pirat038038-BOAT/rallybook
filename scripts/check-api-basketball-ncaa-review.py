import pathlib,runpy,unittest
R=runpy.run_path(str(pathlib.Path(__file__).with_name('review-api-basketball-ncaa.py')))
DAY='2026-12-02'
START=DAY+'T03:00:00+00:00'
def source(i,league,a,b):
    return {'sourceMatchId':str(i),'leagueId':league,'competition':'NCAA' if league=='116' else 'NCAA Women','country':'USA','a':a,'b':b,'aId':i*2,'bId':i*2+1,'season':'2026-2027','start':START,'sourceStatus':'NS'}
def row(i,a,b,gender):
    return {'id':str(i),'date':DAY,'start':START,'competition':'National Collegiate Athletic Association (NCAA)','country':'United States','a':a,'b':b,'gender':gender,'status':'scheduled'}
class Review(unittest.TestCase):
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
    def test_conflict_and_date(self):
        r=row(10,'Example State Wildcats','Example College','men');r['sourceConflicts']=['test']
        report=R['evaluate']([source(1,'116','Example State','Example College')],[r],DAY)
        self.assertEqual(report['ncaa']['men']['counts'],{'no_canonical_scope':1})
if __name__=='__main__':unittest.main(verbosity=2)
