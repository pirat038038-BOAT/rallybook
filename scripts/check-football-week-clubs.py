"""Offline contracts for independently sourced league tables."""
import datetime as dt
import json
from pathlib import Path
import runpy
import unittest
from zoneinfo import ZoneInfo

C = runpy.run_path(str(Path(__file__).with_name('football-week-clubs.py')))
NOW = dt.datetime(2026,12,28,11,tzinfo=ZoneInfo('Asia/Bangkok'))
STAMP = NOW.isoformat()


def mexico():
    entries = []
    for i in range(1,19):
        values = dict(rank=i,gamesPlayed=17,wins=0,ties=17,losses=0,pointsFor=0,pointsAgainst=0,
                      pointDifferential=0,points=17)
        entries.append(dict(team={'id':str(i),'displayName':'Club '+str(i)},
                            stats=[dict(name=k,value=v) for k,v in values.items()]))
    t = dict(season=2025,seasonType=1,seasonDisplayName='2025/26',entries=entries,name='overall')
    return dict(id='22',name=C['ESPN']['mex.1'][1],season={'year':2025,'displayName':'2025/26'},
                children=[dict(name='2025 Torneo Apertura',standings=t)])


class Clubs(unittest.TestCase):
    def test_ordered_ids_and_promotions(self):
        row = dict(provider='Betapilive',country='Qatar',competition='Qatar. Stars Cup',
                   a='Al-Arabi Doha',aId='5abc9cc1494765f3cac76598',b='Lusail',bId='6a5b9f745e99bd05c65072b1')
        self.assertEqual(len(C['jobs'](row,NOW)),2)
        for patch in [dict(bId=row['aId']),dict(country=None),dict(gender='women'),dict(a='Lusail')]:
            self.assertFalse(C['jobs'](dict(row,**patch),NOW))
        self.assertFalse(C['jobs'](row,NOW.replace(year=2027)))
        key=C['url']('qat2',True,2026)
        table=dict(groups={'qat2':[dict(teamId='Lusail City',rank=1)],'qat1':[]})
        item=C['lookup'](row,{key:table},NOW)
        self.assertEqual(item['previous'],[None,dict(teamId='Lusail City',rank=1)])
        self.assertEqual(item['standings'],[None,None])

    def test_apertura_is_not_clausura(self):
        url=C['url']('mex.1',True,2026)
        self.assertIn('seasontype=1',url)
        parse=lambda x:C['parse'](json.dumps(x).encode(),url,STAMP,NOW)
        self.assertEqual(parse(mexico())['groups']['mex.1'][0]['scope'],'Apertura 2025')
        for stage in ('2025 Torneo Clausura','2026 Torneo Apertura'):
            page=mexico()
            page['children'][0]['name']=stage
            self.assertRaises(ValueError,parse,page)
        for bad in [dict(seasonType=2),dict(season=2024),dict(entries=[])]:
            page=mexico()
            page['children'][0]['standings'].update(bad)
            self.assertRaises(ValueError,parse,page)
        page=mexico()
        page['children'][0]['standings']['entries'][0]['stats'][2]['value']=1
        self.assertRaises(ValueError,parse,page)

    def test_qsl_column_order(self):
        path=C['url']('qat1',False,2026)
        header='<tr>'+''.join('<th>'+x+'</th>' for x in 'Pos. Club Matches Win Lose Draw GF GA GD Points'.split())+'</tr>'
        rows=''
        for i in range(1,13):
            w,l=(1,0) if i<=6 else (0,1)
            cells=''.join(f'<td>{x}</td>' for x in (3,w,l,2,w,l,w-l,3*w+2))
            rows+=f'<tr><td>{i}</td><td><a href="/en/club-{i}">Club {i}</a></td>{cells}</tr>'
        raw=(f'<link rel="canonical" href="{path}"><a href="/en/doha-bank-stars-league">2026-2027</a>'
             f'<table>{header}{rows}</table>').encode()
        t=C['parse'](raw,path,STAMP,NOW)['groups']['qat1'][0]
        self.assertEqual((t['wins'],t['draws'],t['losses']),(1,2,0))
        for old,new in [(b'Lose',b'Draw'),(b'club-2"',b'club-1"'),(b'2026-2027',b'2025-2026')]:
            self.assertRaises(ValueError,C['parse'],raw.replace(old,new),path,STAMP,NOW)

    def test_archive_and_season_selector(self):
        self.assertRaises(ValueError,C['archive'],b'<TITLE>Qatar 2024/25</TITLE>','qat1',2026)
        self.assertRaises(ValueError,C['baller'],b'<table></table>',False)
        self.assertRaises(ValueError,C['nagaland'],b'<table></table>',STAMP)


if __name__=='__main__':
    unittest.main()
