"""Offline checks for current and archived African tables using synthetic matches."""
import datetime as dt
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
A = runpy.run_path(str(HERE/'football-week-africa.py'))
SAMPLE = runpy.run_path(str(HERE/'check-football-week-archive.py'))
NOW = dt.datetime(2026,12,28,12,tzinfo=A['TZ'])
NIGER = A['NIGER']
PRIOR = A['ARCHIVES']['niger']
GHANA = A['GHANA']
CUP = dict(country='Niger',competition='Niger Cup',provider='MoviOdds',a='AS ZAM',b='AS Police Niger')
DIV = dict(country='Ghana',competition='Ghana. Division 1',provider='Betapilive',a='Yapei United',
           aId='66ee621d0d8c0bfbf1162beb',b='Dormaa Unity',bId='66ee621d0d8c0bfbf1162d0b')


def niger():
    headings = ''.join(f'<th id="leagueTable-{k}"></th>' for k in ('p','w','d','l','f','a','gd','pts'))
    teams = ['AS ZAM','As Police']+[f'Club {x}' for x in range(3,17)]
    body = ''.join(f'<tr><td>{i}</td><td>{name}</td><td>1</td><td>0</td><td>1</td><td>0</td>'
                   '<td>0</td><td>0</td><td>0</td><td>1</td></tr>' for i,name in enumerate(teams,1))
    return (f'<link rel="canonical" href="{NIGER}">'
            '<title>LiveScore Football - Super Ligue Live Football Scores, Niger</title>'
            '<a class="isActiveElement" href="/football/niger/super-league/?table=league-total">Total</a>'
            '<a href="/football/niger/super-league/?date=20260911">Start</a>'
            '<a href="/football/niger/super-league/?date=20261225">Recent</a>'
            f'<table><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table>').encode()


def prior():
    names = {4:'AS Police (Niamey)',9:'AS ZAM de Goudel (Niamey)'}
    section = SAMPLE['section']('l1','Superligue',SAMPLE['rows'](16,30,names=names))
    return ('<TITLE>Niger 2025/26</TITLE><H2>Niger 2025/26</H2>'+section+
            '\nAbout this document\nAuthor: Karel Stokkermans\nLast updated: 1 Oct 2026<BR>\n'
            'Copyright by author and RSSSF').encode()


def ghana():
    result = []
    for k,size in zip('ABCD',(16,16,8,8)):
        for rank in range(1,size+1):
            code = k+str(rank)
            result.append((code,code,[rank,2,1,0,1,1,1,0,3],'League · Group '+k))
    for i,name in enumerate((DIV['a'],DIV['b']),-2):
        _,ident,label,group,_ = A['CLUBS']['gha'][name]
        result[i] = ident,label,result[i][2],group
    return result


def ghana_prior():
    def make(group, key, count, games):
        teams = [old for _,_,_,g,old in A['GHANA_TEAMS'].values()
                 if g==group and old and old not in ('Nations FC','Techiman Eleven Wonders FC','Yapei United FC')]
        if key=='1A':
            teams.append('Yapei United FC')
        names = {i:name for i,name in enumerate(teams,1)}
        return SAMPLE['rows'](count,games,names=names).replace('.Club ','.'+key+' club ')
    body = ('<a name="zone1">Zone 1</a>\nFinal Tables:\n\nGroup A\n'+
            make('C','1A',8,28).split('\n\n')[1]+'\n\nGroup B\n'+
            make('D','1B',8,28).split('\n\n')[1]+'\n\n'+
            '<a name="zone2">Zone 2</a>\n'+make('A','2',16,30)+'\n\n'+
            '<a name="zone3">Zone 3</a>\n'+make('B','3',16,30))
    premier = SAMPLE['rows'](18,34,names={16:'Nations FC',18:'Techiman Eleven Wonders FC'})
    return ('<TITLE>Ghana 2025/26</TITLE><H2>Ghana 2025/26</H2>'+
            SAMPLE['section']('gpl','Ghana Premier League',premier)+
            SAMPLE['section']('dol','Division One League',body)+
            '\nAbout this document\nAuthors: Hans Schöggl and Karel Stokkermans\n'
            'Last updated: 1 Oct 2026<BR>\nCopyright by authors and RSSSF').encode('latin-1')


class Africa(unittest.TestCase):
    def test_ghana_previous_group_and_relegated_teams(self):
        url = A['ARCHIVES']['gha']
        raw = ghana_prior()
        page = A['parse'](raw,url,NOW.isoformat(),NOW)
        a,b = A['lookup'](DIV,{url:page},NOW)['previous']
        self.assertEqual((a['scope'],b['scope']),('Zone 1 · Group A','Zone 1 · Group B'))
        row = dict(DIV,a='Nations',aId=A['GHANA_TEAMS']['Nations'][0],
                   b='Pro-Sports Academy',bId=A['GHANA_TEAMS']['Pro-Sports Academy'][0])
        a,b = A['lookup'](row,{url:page},NOW)['previous']
        self.assertEqual((a['league'],a['rank'],b),('Ghana Premier League',16,None))
        for bad in (raw.replace(b'Group B',b'Group A'),raw.replace(b'Yapei United',b'Different club'),
                    raw.replace(b'Final Tables:',b'Tables:'),raw.replace(b'28 0 28',b'28 0 27')):
            with self.assertRaises(ValueError):
                A['parse'](bad,url,NOW.isoformat(),NOW)

    def test_verified_clubs_only(self):
        self.assertEqual(A['jobs'](CUP,NOW),{NIGER:False,PRIOR:True})
        self.assertEqual(A['jobs'](DIV,NOW),{GHANA:False,A['ARCHIVES']['gha']:True})
        for row in (dict(DIV,bId=DIV['aId']),dict(DIV,provider='MoviOdds'),dict(DIV,b='Dormaa Unity SC'),
                    dict(DIV,b='Skyy',bId='63e28f5294fca712b417ac67'),dict(CUP,gender='women'),
                    dict(CUP,country='Nigeria'),dict(CUP,competition='Niger Cup U21')):
            self.assertEqual(A['jobs'](row,NOW),{})
        self.assertEqual(A['jobs'](DIV,NOW.replace(year=2027)),{})

    def test_league_record_for_cup_and_independent_sources(self):
        current = A['parse'](niger(),NIGER,NOW.isoformat(),NOW)
        old = A['parse'](prior(),PRIOR,NOW.isoformat(),NOW)
        tables = {NIGER:current,PRIOR:old}
        records = A['lookup'](CUP,tables,NOW)
        a,b = records['standings']
        self.assertEqual((a['rank'],b['rank'],a['league'],b['draws']),(1,2,'Niger Super Ligue',1))
        self.assertEqual([r['rank'] for r in records['previous']],[9,4])
        self.assertEqual(A['lookup'](CUP,{NIGER:current},NOW)['previous'],[None,None])
        self.assertEqual(A['lookup'](CUP,tables,NOW+dt.timedelta(days=1))['standings'],[None,None])
        self.assertIsNone(A['lookup'](CUP,tables,NOW+dt.timedelta(days=8)))

    def test_reject_wrong_edition_context_date_and_table_damage(self):
        page = niger()
        for bad in (page.replace(b'Total',b'Away'),page.replace(b'niger/',b'nigeria/'),
                    page.replace(b'20260911',b'20250911'),page.replace(b'20261225',b'20261125'),
                    page.replace(b'leagueTable-w',b'leagueTable-l'),page.replace(b'Club 3',b'Club 4'),
                    page.replace(b'As Police</td><td>1',b'As Police</td><td>2')):
            with self.assertRaises(ValueError):
                A['parse'](bad,NIGER,NOW.isoformat(),NOW)
        for bad in (prior().replace(b'2025/26',b'2024/25'),prior().replace(b'Karel',b'Unknown'),
                    prior().replace(b'Final Table:',b'Table:'),prior().replace(b'Club 1 ',b'Club 3 ')):
            with self.assertRaises(ValueError):
                A['parse'](bad,PRIOR,NOW.isoformat(),NOW)
        with self.assertRaises(ValueError):
            A['parse'](page,NIGER,(NOW-dt.timedelta(days=1)).isoformat(),NOW)

    def test_ghana_reviewed_groups_ids_and_balance(self):
        data = A['current'](ghana(),'gha')
        page = dict(source=GHANA,provider='AiScore',attribution='AiScore',rows=data,checkedAt=NOW.isoformat())
        records = A['lookup'](DIV,{GHANA:page},NOW)
        self.assertEqual([s['rank'] for s in records['standings']],[7,8])
        data['34kgmim009s8ko9']['scope']='League · Group A'
        self.assertIsNone(A['lookup'](DIV,{GHANA:page},NOW))
        bad = ghana()
        bad[0][2][:] = [1,2,2,0,0,2,0,2,6]
        for rows in (bad,ghana()[:-1],ghana()+ghana()):
            with self.assertRaises(ValueError):
                A['current'](rows,'gha')


if __name__ == '__main__':
    unittest.main()
