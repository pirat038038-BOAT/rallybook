import unittest,runpy
from pathlib import Path
lib=runpy.run_path(str(Path(__file__).with_name('daily-positions.py')))
position=lib['standing']
extra=lib['supplement']

class DailyRanks(unittest.TestCase):
    def test_groups(self):
        a={'title':'East','rows':[[2,'A'],[1,'B'],[3,'Ambiguous']]}
        b={'title':'West','rows':[[1,'C'],[2,'D'],[3,'Ambiguous']]}
        result=position('IH',{'season':'2026'},{'type':'provider','groups':[a,b]},[])
        self.assertEqual(result['a'][:3],[2,'source','East'])
        self.assertEqual(result['c'][:3],[1,'source','West'])
        self.assertNotIn('ambiguous',result)
    def test_by_season(self):
        table={'competition':'A','provider':'B','country':'C','season':'2026','groups':[{'division':'D','rows':[{'id':'12','seed':4,'team':'Alpha'}]}]}
        pick=extra({'tables':[table]})
        game={**table,'a':'Alpha','aId':'12'}
        self.assertEqual(pick(game,'a')[0],4)
        for k in ['season','country','competition','aId','provider']:
            self.assertIsNone(pick({**game,k:'other'},'a'))
    def test_rate(self):
        t={'type':'summary','groups':[{'rows':[[None,'A',2,1,0,1],[None,'B',4,2,0,2],[None,'C',3,3,0,0]]}]}
        m={'season':'2026','kind':'League','league':'League A'}
        x=position('BB',m,t,[])
        self.assertEqual(x['a'][:2],[2,'pct'])
        self.assertEqual(x['b'][0],2)
        self.assertIsNone(position('BB',{**m,'kind':'Cup'},t,[]))
        self.assertIsNone(position('BB',m,t,[{'stage':'Final'}]))
    def test_current_is_never_a_rate_order(self):
        current=lib['current']
        rating=[8,'world','TT-MS']
        for kind in ['pct','unknown']:
            self.assertIsNone(current(None,[1,kind]))
            self.assertEqual(current(rating,[1,kind]),rating)
        for kind in ['source','calc']:
            self.assertEqual(current(None,[1,kind]),[1,kind])
            self.assertEqual(current(rating,[1,kind]),rating)
    def test_pregame(self):
        game={'a':'A','b':'B','status':'completed','score':'3 - 1','date':'2026-12-26','rankA':18,'rankB':15}
        m={'season':'2026','kind':'League','league':'Serie A'}
        t={'type':'provider','groups':[{'rows':[[1,'B',0],[2,'A',0]]}],'checkedAt':'2026-12-16'}
        x=position('VB',m,t,[game])
        self.assertEqual(x['a'][:2],[1,'calc'])
        self.assertEqual(game['rankA'],18)
        t['groups'][0]['rows'][0][2]=9
        self.assertEqual(position('VB',m,t,[game])['a'][:2],[2,'source'])
if __name__=='__main__':unittest.main()
