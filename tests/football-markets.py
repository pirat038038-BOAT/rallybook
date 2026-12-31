"""Offline checks for supplemental football prices and event metrics."""
import runpy,unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

P=Path(__file__).resolve().parents[1]
m=runpy.run_path(str(P/'scripts/football-markets.py'))
base=dict(id='12',day='2026-07-03',feed='eng.1',season='2026/27',a='Liverpool',aId='364',
          b='Tottenham Hotspur',bId='367',score=[2,1],start='2026-07-02T19:00:00Z')
line=['eng.1','2026-07-02','Liverpool','Tottenham',2,1,['Avg',[2.4,3.45,3.1],[2.5,3.2,3.1]],{'shots':[12,7]}]

def joined(games,rows):
    return list(m['bind'](games,[('fd','Football-Data','https://www.football-data.co.uk/',rows)]))


class Markets(unittest.TestCase):
    def test_uk_midnight(self):
        self.assertEqual(len(joined([base],[line])),1)
        self.assertEqual(joined([dict(base,start='2026-07-03T19:00:00Z')],[line]),[])
        for edit in [dict(a='Everton'),dict(feed='eng.w.1'),dict(score=[2,2]),dict(b='Tottenham B')]:
            self.assertFalse(joined([dict(base,**edit)],[line]))

    def test_ambiguous(self):
        self.assertFalse(joined([base,dict(base,id='22',aId='911')],[line]))
        self.assertFalse(joined([base],[line,[*line[:-1],{'shots':[1,1]}]]))
        self.assertEqual(len(joined([base],[line,line])),1)

    def test_csv(self):
        data=b'Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,HST,AST,AvgH,AvgD,AvgA,B365CH,B365CD,B365CA\nE0,02/07/2026,Liverpool,Tottenham,2,1,H,12,7,7,3,2.4,3.45,3.1,2.1,3.5,3.2\n'
        self.assertEqual(m['football_csv'](data,'E0',2026),[[*line[:6],['B365',None,[2.1,3.5,3.2]],{'shots':[12,7],'onTarget':[7,3]}]])
        self.assertFalse(m['football_csv'](data,'I1',2026))
        self.assertFalse(m['football_csv'](data.replace(b',H,12',b',A,12'),'E0',2026))
        self.assertFalse(m['football_csv'](data,'E0',2023))

    def test_advanced(self):
        data=b'id,league,date,team_h,team_a,h_goals,a_goals,h_xg,a_xg,h_ppda,a_ppda\n1,EPL,2026-01-12,A,B,2,0,1.4,0.3,9,14\n'
        roster={'1h':[15,1.1,1.4],'1a':[11,.1,.3]}
        self.assertEqual(m['advanced_csv'](data,roster)[0][-1],{'xg':[1.4,.3],'ppda':[9,14],'xa':[1.1,.1]})
        roster['1h'][0]=9
        self.assertNotIn('xa',m['advanced_csv'](data,roster)[0][-1])
        self.assertFalse(m['advanced_csv'](data.replace(b'1.4',b'nan'),roster))

    def test_stats(self):
        g={'stats':[{'xg':1.1,'shots':8},{'xg':0.2}]}
        m['add_stats'](g,{'xg':[1,.1],'xa':[1,0],'shots':[4,6],'corners':[2,3]},'A','https://example.org')
        self.assertEqual(g['stats'],[{'xg':1.1,'shots':8,'corners':2},{'xg':.2,'corners':3}])
        self.assertEqual(g['statsSources'][0][2],['corners'])
        sb={'sb':18}
        m['add_stats'](sb,{'xg':[2,3]},'A','https://example.org')
        self.assertNotIn('stats',sb)

    def test_single_book_preserve(self):
        self.assertFalse(m['valid']([2.1,2.2]))
        self.assertFalse(m['valid']([3,4,float('inf')]))
        self.assertFalse(m['valid']([18,19,3.5]))
        self.assertFalse(m['valid']([2,2,True]))
        self.assertEqual(m['incremental']([line],[[*line[:6],None,{}]]),[line])
        with self.assertRaises(ValueError):m['incremental']([line],[])
        with self.assertRaises(ValueError):m['incremental']([line],[line,line])

    def test_new_season_and_archive_retention(self):
        active=m['PREFIX']+'main.json.gz'
        data={'2025':{'E0':[line]}}
        prev={active:m['packed'](data)}
        class Current:
            @staticmethod
            def fromtimestamp(*args):
                from datetime import datetime
                return datetime(2026,11,23)
        main=m['refresh'].__globals__
        with patch.dict(main,datetime=Current,fetch=lambda *_:b'',
                        football_zip=lambda *_:{'E0':[line]},
                        football_csv=lambda *_:[line],newer_metrics=lambda *_:None):
            output=m['refresh'](prev.get)
        self.assertEqual(output[active],m['packed'](data|{'2026':{'E0':[line]}}))
        self.assertIn(m['PREFIX']+'extra.json.gz',output)

    def test_metric_licence(self):
        main=m['newer_metrics'].__globals__
        doc=[{'ref':m['RECENT'],'currentVersionNumber':8,'licenseName':'Unknown'}]
        with patch.dict(main,fetch=lambda *_:m['json'].dumps(doc)):
            with self.assertRaises(ValueError):m['newer_metrics']({'version':4})

    def test_earlier_price_preserved(self):
        g=base|{'price':{'book':'Earlier','close':[1.5,4.2,7.1]}}
        main=m['enrich'].__globals__
        with patch.dict(main,blocks=lambda:[('fd','Football-Data','https://www.football-data.co.uk/',[line])],
                        prematch=lambda _:None):
            m['enrich']([g])
        self.assertEqual(g['price'],{'book':'Earlier','close':[1.5,4.2,7.1]})
        self.assertEqual(g['stats'],[{'shots':12},{'shots':7}])

    def test_retry(self):
        fetch=m['refresh'].__globals__
        with patch.dict(fetch,fetch=lambda *_:(_ for _ in ()).throw(HTTPError('https://example.org',429,'cooldown',None,None))):
            output=m['refresh'](lambda path:None)
            self.assertEqual(list(output),[m['PREFIX']+'checkpoint.json'])
            self.assertEqual(m['refresh'](output.get),{})

if __name__=='__main__':unittest.main()
