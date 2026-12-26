"""Offline tests for club identity, edition selection and dated season sources."""
import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import runpy
import unittest

S = runpy.run_path(str(Path(__file__).with_name('football-week-league-source.py')))
DAY = '2026-12-26'
NOW = dt.datetime.fromisoformat('2026-12-26T14:00:00+07:00')
TITLE = S['season_title']('National_League', 2026)
PRIOR = S['season_title']('National_League', 2025)
MID = '6a46f8075e99bd05c647264e'


def article(title):
    current = title == TITLE
    intro = f'''<title>{title.replace('_',' ')} - Wikipedia</title>
    <link rel="canonical" href="{S['source_url'](title)}">
    <link rel="license" href="{S['LICENSE']}deed.en">
    <h2>National League North</h2><h3>{'League table' if current else 'Table'}</h3>'''
    headers = ''.join(f'<th>{h}</th>' for h in 'Pos Team Pld W D L GF GA GD Pts'.split())
    rows = []
    names = ['Alpha', 'Brackley Town', 'Gamma', 'Delta']
    for i, name in enumerate(names if current else reversed(names)):
        cells = ''.join(f'<td>{n}</td>' for n in [6, 4-i, 1, 1+i, 4-i, 1+i, f'{3-i*2:+d}', 13-3*i])
        club = f'<a href="/wiki/{name.replace(" ","_")}_F.C.">{name}</a>'
        rows.append(f'<tr><td>{i+1}</td><th>{club}</th>{cells}</tr>')
    update = 'Updated to match(es) played on 19 December 2026. ' if current else ''
    return (intro + f'<table class="wikitable"><tr>{headers}</tr>' + ''.join(rows)
            + f'</table><div>{update}Source: Federation</div>').encode()


def beta():
    return dict(id='betapilive-football-'+MID, provider='Betapilive', country='England',
                source='https://stats.betapilive.com/football/match/alpha-brackley-'+MID,
                a='Alpha', b='Brackley', aId='5ab78da0494765f3ca6f99b2', bId='5b110574494765f3ca644aca',
                competition='England. National League North', status='scheduled', statusDetail='scheduled',
                discipline='teams', countryBasis='league', date=DAY, time='18:30',
                start=DAY+'T18:30:00+07:00', checkedAt=DAY+'T12:01:00+07:00',
                standings=[None,None], score=[None,None], prices=[1.6,4.3])


def overlay():
    row = dict(beta(), provider='MoviOdds', source=S['OVERLAY']['SOURCE'], sourceMatchId='98765',
               supplemental=True, competition='England National League North', start=DAY+'T11:30:00+00:00')
    del row['aId'],row['bId']
    row['sourceSignature'] = dict(home=row['a'], away=row['b'], league=row['competition'], kickoffUtc=row['start'])
    encoded = json.dumps(row['sourceSignature'],sort_keys=True,ensure_ascii=False).encode()
    row['id'] = 'mo-football-98765-' + hashlib.sha256(encoded).hexdigest()[:16]
    return row


class LeagueSource(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.boards = {DAY: {'matches': [beta(),overlay()]}}
        self.tables, errors = S['fetch_tables'](self.boards, self.fetch, lambda: NOW)
        self.assertFalse(errors)
        self.assertEqual(self.calls, [S['source_url'](t) for t in (TITLE,PRIOR)])

    def fetch(self,url,ttl):
        self.calls.append(url)
        return article(TITLE if url==S['source_url'](TITLE) else PRIOR), NOW.isoformat()

    def test_retains_identity_and_order(self):
        rows = self.boards[DAY]['matches']
        old = copy.deepcopy(rows)
        self.assertEqual(S['apply'](rows,self.tables,DAY,NOW)['teamSides'],4)
        for row,before in zip(rows,old):
            self.assertEqual({k:row[k] for k in before if k!='standings'},
                             {k:v for k,v in before.items() if k!='standings'})
            a,b = row['standings']
            self.assertEqual([a['rank'],b['rank']],[1,2])
            self.assertEqual([a['wins'],a['draws'],a['losses']],[4,1,1])
            self.assertEqual(b['teamId'],'Brackley_Town_F.C.')
            self.assertEqual(b['asOf'],'2026-12-19')
            self.assertEqual(b['license'],S['LICENSE'])
            self.assertEqual([r['rank'] for r in S['previous_pair'](row,self.tables,DAY,NOW)], [4,3])
        self.assertEqual(S['apply'](rows,self.tables,DAY,NOW)['fixtures'],0)

    def test_prior_club_article_required(self):
        row = beta()
        self.assertEqual(S['previous_pair'](row,{},DAY,NOW),[None,None])
        S['apply']([row],self.tables,DAY,NOW)
        self.tables[PRIOR]['National League North','Table']['rows'][-1]['teamId']='Other_Alpha'
        prev = S['previous_pair'](row,self.tables,DAY,NOW)
        self.assertIsNone(prev[0])
        self.assertEqual(prev[1]['rank'],3)
        row['aId']='f'*24
        self.assertEqual(S['previous_pair'](row,self.tables,DAY,NOW),[None,None])

    def test_malformed_or_stale_html(self):
        page = article(TITLE)
        for old,new in [(b'19 December',b'1 December'), (b'19 December',b'27 December'),
                        (b'Alpha_F.C.',b'Gamma_F.C.'), (b'+3',b'+4'), (b'license',b'unknown'),
                        (b'wikipedia.org',b'example.org'),(b'>W<',b'>L<'),(b'>13<',b'>18<')]:
            self.assertFalse(S['parse'](page.replace(old,new),TITLE,NOW.isoformat(),NOW),old)
        self.assertFalse(S['parse'](page+page,TITLE,NOW.isoformat(),NOW))
        self.assertFalse(S['parse'](page,TITLE,(NOW+dt.timedelta(minutes=1)).isoformat(),NOW))
        self.assertFalse(S['parse'](page,TITLE,NOW.isoformat(),NOW,previous=True))

    def test_unconfirmed_duplicate_or_nonempty(self):
        bad = [dict(beta(),**v) for v in [dict(a='Alph'), dict(status='live'), dict(country='Wales'),
               dict(aId=beta()['bId']), dict(competition='National League North'), dict(sourceConflicts=True),
               dict(gender='women'), dict(time='01:00'), dict(kickoffConfirmed=False), dict(virtual=True),
               dict(standings=[{'rank':3},None]), dict(standingsEvidence={'provider':'another'})]]
        bad.extend([dict(overlay(),a='Gamma'),dict(overlay(),sourceMatchId='7')])
        for rows in [[x] for x in bad] + [[beta(),beta()],[overlay(),overlay()]]:
            old = copy.deepcopy(rows)
            self.assertEqual(S['apply'](rows,self.tables,DAY,NOW)['fixtures'],0)
            self.assertEqual(old,rows)
            self.assertEqual(S['previous_pair'](rows[0],self.tables,DAY,NOW),[None,None])

    def test_split_season_requires_both_final_sections(self):
        title = S['season_title']('NIFL_Championship',2025)
        intro = f"""<title>{title.replace('_',' ')} - Wikipedia</title>
        <link rel="canonical" href="{S['source_url'](title)}">
        <link rel="license" href="{S['LICENSE']}deed.en">"""
        headers = ''.join(f'<th>{h}</th>' for h in 'Pos Team Pld W D L GF GA GD Pts'.split())

        def section(clubs, played):
            rows = []
            for rank in clubs:
                name = f'Club_{rank if played == 33 else 13-rank}'
                club = f'<a href="/wiki/{name}">{name}</a>'
                cells = ''.join(f'<td>{n}</td>' for n in [played, 0, played, 0, 0, 0, 0, played])
                rows.append(f'<tr><td>{rank}</td><th>{club}</th>{cells}</tr>')
            return (f'<table class="wikitable"><tr>{headers}</tr>' + ''.join(rows)
                    + '</table><p>Source: Federation</p>')

        regular = intro + '<h2>Regular season</h2><h3>League table</h3>' + section(range(1,13),33)
        first = '<h2>Matches 34–38</h2><h3>Section A</h3>' + section(range(1,7),38)
        second = '<h3>Section B</h3>' + section(range(7,13),38)

        def parse(source):
            return S['parse'](source.encode(),title,NOW.isoformat(),NOW,previous=True)

        self.assertFalse(parse(regular))
        self.assertFalse(parse(regular+first))
        self.assertFalse(parse(regular+first+second+second))
        self.assertFalse(parse(regular+first+second.replace('Club_1','Other')))
        closed = parse(regular+first+second)['Regular season','League table']
        self.assertEqual(closed['rows'][0]['teamId'],'Club_12')
        self.assertEqual(closed['rows'][-1]['rank'],12)
        self.assertEqual(closed['rows'][-1]['played'],38)

    def test_no_unreviewed_fetch(self):
        self.calls.clear()
        for options in [dict(limit=0),dict(slugs=['Another'])]:
            self.assertEqual(S['fetch_tables'](self.boards,self.fetch,lambda: NOW,**options), ({},{}))
        self.assertFalse(self.calls)
        def failed(url,ttl):
            raise TimeoutError
        tables,errors = S['fetch_tables'](self.boards,failed,lambda: NOW)
        self.assertEqual(tables,{})
        self.assertEqual(errors,{TITLE:'TimeoutError'})


if __name__=='__main__':
    unittest.main()
