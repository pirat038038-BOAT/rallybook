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


class WomenLeagueSource(unittest.TestCase):
    def game(self, country, league):
        slug, provider, aliases = S['WOMEN'][country,league]
        a,b = aliases
        row = dict(beta() if provider=='Betapilive' else overlay(), country=country,
                   competition=league, gender='women', a=a, b=b)
        if provider=='Betapilive':
            row.update(aId=S['WOMEN_BETA'][a],bId=S['WOMEN_BETA'][b])
        else:
            identity = dict(home=a,away=b,league=league,kickoffUtc=row['start'])
            data = json.dumps(identity,sort_keys=True,ensure_ascii=False).encode()
            row.update(sourceSignature=identity,id='mo-football-98765-'+hashlib.sha256(data).hexdigest()[:16])
        return row

    def page(self, slug, previous=False):
        title = S['season_title'](slug,2025 if previous else 2026)
        size, articles = S['WOMEN_ARTICLES'][slug]
        clubs = list(articles.items())
        if previous and slug==S['JORDAN_W']:
            clubs.pop()
        if not previous and slug==S['MOROCCO_W']:
            clubs.extend([('HA Nador','Hilal_Athletic_Nador_FF?action=edit&redlink=1'),
                          ('USS Berkane','USS_Berkane?action=edit&redlink=1')])
        clubs.extend(('Team '+str(i),'Other_'+str(i)) for i in range(len(clubs),size))
        body = article(PRIOR if previous else TITLE).decode()
        body = body.replace(S['source_url'](PRIOR if previous else TITLE),S['source_url'](title))
        body = body.replace('2025–26 National League' if previous else '2026–27 National League', title.replace('_',' '))
        body = body[:body.index('<h2>')]+'<h2>League table</h2>'+body[body.index('<table'):]
        rows = []
        n = 2*(size-1) if previous else 1
        for rank,(name,ident) in enumerate(clubs,1):
            cells = ''.join('<td>'+str(v)+'</td>' for v in [n,0,n,0,0,0,0,n])
            rows.append(f'<tr><td>{rank}</td><th><a href="/wiki/{ident}">{name}</a></th>{cells}</tr>')
        body = body[:body.index('</tr>')+5]+''.join(rows)+body[body.index('</table>'):]
        if slug==S['JORDAN_W'] and not previous:
            body += """<p>6 teams contested the 2026–27 Jordan Women's Pro League season. 5 from the previous season
              participated, as well as the <a href="https://en.wikipedia.org/wiki/2025_Jordan_Women's_First_Division_League">2025 Jordan Women's First Division League</a>
              champions <a href="https://en.wikipedia.org/wiki/Al-Nasser_SC_(women)">Al-Nasser</a>, who replace Al-Hussein, who withdrew from the previous season.</p>"""
        return body.encode()

    def tables(self,slug,transform=lambda body: body):
        result = {}
        for previous in (False, True):
            title = S['season_title'](slug,2025 if previous else 2026)
            body = self.page(slug,previous)
            result[title] = S['parse'](body if previous else transform(body),title,NOW.isoformat(),NOW,previous=previous)
        return result

    def test_reviewed_women_competitions_only(self):
        for country,league in S['WOMEN']:
            row = self.game(country,league)
            slug = S['WOMEN'][country,league][0]
            tables = self.tables(slug)
            for change in (dict(gender='men'),dict(gender=''),dict(a='East Bengal'),dict(competition='League'),
                           dict(sourceConflicts=True),dict(aId='0'*24),dict(source='https://wrong.example')):
                self.assertIsNone(S['candidate'](dict(row,**change),DAY,NOW))
            self.assertEqual(S['apply']([row],tables,DAY,NOW)['fixtures'],1)
            self.assertTrue(all(t['gender']=='women' and '%27' in t['source'] for t in row['standings']))
            previous = S['previous_pair'](row,tables,DAY,NOW)
            self.assertTrue(all(previous))
            if slug==S['JORDAN_W']:
                self.assertEqual(previous[1]['basis'],'documented_wikipedia_promotion')
                self.assertEqual(previous[1]['rank'],1)
                self.assertEqual(previous[1]['source'],row['standings'][1]['source'])

    def test_promotion_requires_exact_statement_and_article(self):
        for change in (lambda s:s.replace(b' champions ',b' participants '),
                       lambda s:s.replace(b'wiki/2025_Jordan', b'wiki/2024_Jordan')):
            row = self.game('Jordan','Jordan League Women')
            tables = self.tables(S['JORDAN_W'],change)
            self.assertEqual(S['apply']([row],tables,DAY,NOW)['fixtures'],1)
            self.assertIsNone(S['previous_pair'](row,tables,DAY,NOW)[1])

    def test_reject_unreviewed_redlink_and_wrong_team_article(self):
        for slug,change in ((S['MOROCCO_W'],lambda s:s.replace(b'USS_Berkane?',b'Unknown?')),
                            (S['INDIA_W'],lambda s:s.replace(b'East_Bengal_FC_(women)',b'East_Bengal_FC'))):
            row = self.game(*next(k for k,v in S['WOMEN'].items() if v[0]==slug))
            self.assertEqual(S['apply']([row],self.tables(slug,change),DAY,NOW)['fixtures'],0)


if __name__=='__main__':
    unittest.main()
