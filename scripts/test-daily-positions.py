import unittest,runpy,tempfile
from datetime import datetime,timezone
from pathlib import Path
lib=runpy.run_path(str(Path(__file__).with_name('daily-positions.py')))
position=lib['standing']
extra=lib['supplement']

class DailyRanks(unittest.TestCase):
    def test_provenance(self):
        now=datetime(2026,12,28,8,tzinfo=timezone.utc)
        table=[4,'source','Korisliiga','2026-12-28T05:00:00Z','Eurobasket','2026','league','division','team','https://www.eurobasket.com/Finland/']
        verify=lib['verified']
        self.assertTrue(verify('BB',table,now))
        self.assertIs(lib['certify']('BB',table.copy(),now)[16],True)
        for slot,value in [(0,0),(0,True),(3,'2026-12-28T12:00:00Z'),(3,'2026-12-20'),(3,'2026-12-28T03:23'),(3,None),(9,None),(9,'https://example.org/?api_key=test'),(2,'Eastern Seed')]:
            v=table.copy();v[slot]=value
            self.assertFalse(verify('BB',v,now))
        for kind in ('calc','standard','pct','seed','reference','series','rb'):
            v=table.copy();v[1]=kind
            self.assertFalse(verify('BB',v,now))
        self.assertFalse(verify('TN',table,now))
        player=[33,'world','TN-MS','2026-12-28','Rallybook Tennis · TennisExplorer.net','','','','player-id']
        self.assertTrue(verify('TN',player,now))
        for slot,value in [(8,''),(3,'2026-12-14'),(4,'TennisExplorer.net'),(2,'TN-MD')]:
            v=player.copy();v[slot]=value
            self.assertFalse(verify('TN',v,now))

    def test_no_other_rank_when_tennis_archive_is_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            rows=[dict(id='one',a='Unknown A',b='Unknown B',edition='cup',date='2026-12-28')]
            writes={}
            lib['build'](Path(folder),'TN',[{'id':'cup','parts':['must-not-be-read']}],rows,
                         lambda f,d:writes.update({f.name:d}))
            self.assertEqual(rows[0]['positions'],[None,None])
            self.assertEqual(writes['rating-TN.json.gz'],{})

    def test_doubles(self):
        tt=runpy.run_path(str(Path(__file__).with_name('tt-series.py')))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            def group(cat,rank):
                return {'2026-01-01':dict(mode='official',key=cat,date='2026-01-01',
                        source='https://www.worldtabletennis.com/rankings',
                        rows=[[rank,'ittf-pair-1+2','Ada Love / Bee Good']])}
            lib['series']['write'](root/'center/data/world/TT.json.gz',
                {cat:group(cat,n) for n,cat in enumerate(('TT-WD','TT-Youth-WD'),1)})
            get=tt['pairs'](root)
            row=dict(a='Bee Good / Love Ada',league='WTT WD',discipline='doubles')
            self.assertEqual(get(row,'a')[:3],[1,'world','TT-WD'])
            self.assertEqual(get(dict(row,league='WTT Youth WD'),'a')[0],2)
            for patch in (dict(gender='men'),dict(league='WTT XD'),dict(discipline='teams'),
                          dict(a='A. Love / Bee Good'),dict(a='Ada Love'),dict(a='Ada Love / Ada Love')):
                self.assertIsNone(get(dict(row,**patch),'a'))

    def test_futsal_season_link(self):
        teams=[dict(seed=i,id=str(i),team=name) for i,name in enumerate(('Alpha','Beta'),1)]
        table=dict(provider='Scores24',country='Spain',competition='Primera Division',season='26/27',
                   source='https://scores24.live/en/futsal/l-spain-primera-division/standings',
                   groups=[dict(division='Primera 26/27',rows=teams)])
        lookup=extra({'tables':[table]})
        row=dict(provider='Scores24',country='Spain',competition='Primera Division',
                 leagueSlug='spain-primera-division',a='Beta',b='Alpha',aId='2',bId='1')
        edition=dict(code='FS',country='Spain',league='Primera Division',season='2026/27',id='one',division='FS-one')
        pair=lib['futsal_pair']
        self.assertEqual([v[0] for v in pair(row,edition,lookup)],[2,1])
        for patch in (dict(a='Alpha'),dict(leagueSlug='other'),dict(aId='4'),dict(provider='other')):
            self.assertIsNone(pair(dict(row,**patch),edition,lookup))
        self.assertIsNone(pair(row,dict(edition,season='2025/26'),lookup))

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
