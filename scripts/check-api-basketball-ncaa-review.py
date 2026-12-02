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
    def test_conflict_and_date(self):
        r=row(10,'Example State Wildcats','Example College','men');r['sourceConflicts']=['test']
        report=R['evaluate']([source(1,'116','Example State','Example College')],[r],DAY)
        self.assertEqual(report['ncaa']['men']['counts'],{'no_canonical_scope':1})
if __name__=='__main__':unittest.main(verbosity=2)
