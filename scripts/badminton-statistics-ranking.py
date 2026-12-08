"""Private, offline preview of Badminton Statistics Unified Rankings.

Never import this data as official BWF rankings. No automatic requests.
"""
import argparse,collections,datetime as dt,json,pathlib,re,runpy,urllib.parse
from html.parser import HTMLParser
ROOT=pathlib.Path(__file__).resolve().parent
SOURCE='https://www.badmintonstatistics.net/Rankings'
HOSTS={'badmintonstatistics.net','www.badmintonstatistics.net'}
CATS={'MS','WS','MD','WD','XD'}

def player_id(href):
    try:
        u=urllib.parse.urlsplit(urllib.parse.urljoin(SOURCE,href))
        q=urllib.parse.parse_qs(u.query,strict_parsing=True)
        if u.scheme!='https' or u.hostname not in HOSTS or u.username or u.password or u.port or u.fragment or u.path.casefold()!='/player' or set(q)!={'playerid'} or len(q['playerid'])!=1:return None
        value=q['playerid'][0]
        return value if re.fullmatch(r'[1-9][0-9]{0,19}',value) else None
    except (ValueError,TypeError):return None

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables=[];self.table=None;self.row=None;self.cell=None;self.depth=0;self.heading=False
    def handle_starttag(self,tag,attrs):
        if tag=='table':
            self.depth+=1
            if self.depth==1:self.table=[]
        if self.depth!=1:return
        if tag=='tr':self.row=[]
        elif tag in ('td','th') and self.row is not None:self.cell=[[],[]]
        elif tag=='br' and self.cell is not None:self.cell[0].append(' ')
        elif tag=='a' and self.cell is not None:
            href=dict(attrs).get('href')
            if href:
                ident=player_id(href)
                if ident:self.cell[1].append(ident)
    def handle_data(self,text):
        if self.cell is not None and self.depth==1:self.cell[0].append(text)
    def handle_endtag(self,tag):
        if self.depth==1:
            if tag in ('td','th') and self.cell is not None and self.row is not None:
                self.row.append((' '.join(''.join(self.cell[0]).split()),self.cell[1]));self.cell=None
            elif tag=='tr' and self.row is not None:
                self.table.append(self.row);self.row=None;self.cell=None
            elif tag=='table':
                self.tables.append(self.table);self.table=self.row=self.cell=None
        if tag=='table' and self.depth:self.depth-=1

def preview(html,observed):
    if len(html)>4_000_000 or observed.tzinfo is None or observed>dt.datetime.now(dt.timezone.utc):raise ValueError('invalid_input')
    # The page calls its experimental series Unified Rankings; reject predictor
    # and pages with a different title/table instead of guessing a schema.
    if not re.search(r'Unified\s+Rankings',html,re.I) or re.search(r'<title[^>]*>[^<]*Ranking\s*Predictor',html,re.I):raise ValueError('unexpected_ranking_type')
    p=Tables();p.feed(html);p.close()
    tables=[t for t in p.tables if t and [c[0].casefold() for c in t[0]]==['players','rk','category','points']]
    if len(tables)!=1:raise ValueError('missing_or_ambiguous_ranking_table')
    rows=[];seen=set();rejected=0
    for cells in tables[0][1:]:
        if len(cells)!=4:rejected+=1;continue
        name,rank,cat,points=[c[0] for c in cells];ids=cells[0][1]
        if cat not in CATS or len(ids)!=(1 if cat in ('MS','WS') else 2) or len(set(ids))!=len(ids) or not name or not re.fullmatch(r'[1-9][0-9]{0,7}',rank) or not re.fullmatch(r'(?:[0-9]{1,9}|[0-9]{1,3}(?:,[0-9]{3}){1,2})',points):
            rejected+=1;continue
        key=(cat,tuple(sorted(ids)))
        if key in seen:raise ValueError('duplicate_participant')
        seen.add(key)
        rows.append(dict(discipline=cat,sourcePlayerIds=sorted(ids),name=name,unifiedRank=int(rank),unifiedPoints=int(points.replace(',',''))))
    counts=collections.Counter(r['discipline'] for r in rows)
    return dict(source=SOURCE,rankingType='unified_experimental',officialBwf=False,publishedDate=None,
                observedAt=observed.isoformat(),complete=False,publicationEnabled=False,
                accepted=len(rows),rejected=rejected,categoryCounts={k:counts[k] for k in sorted(CATS)},rows=rows)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--html',required=True)
    p.add_argument('--output',required=True)
    p.add_argument('--authorized-private-use',required=True,action='store_true')
    a=p.parse_args()
    W=runpy.run_path(str(ROOT/'badminton-parse-local-worker.py'))
    src=W['private_path'](a.html);out=W['private_path'](a.output)
    if src==out or not src.is_file() or src.stat().st_size>4_000_000 or out.exists() and src.samefile(out):raise ValueError('distinct_private_paths_required')
    report=preview(src.read_text(encoding='utf-8-sig'),dt.datetime.now(dt.timezone.utc))
    if not report['accepted']:raise ValueError('no_rows')
    W['save_report'](out,report)
    print(json.dumps({k:v for k,v in report.items() if k!='rows'},sort_keys=True))

def self_test():
    now=dt.datetime(2026,1,1,tzinfo=dt.timezone.utc)
    html='<h3>Unified Rankings</h3><table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=123">Synthetic A</a></td><td>1</td><td>MS</td><td>80000</td></tr><tr><td><a href="/Player?playerid=124">Synthetic B</a> / <a href="/Player?playerid=125">Synthetic C</a></td><td>2</td><td>WD</td><td>70000</td></tr></table>'
    r=preview(html,now)
    assert r['accepted']==2 and r['categoryCounts']['WD']==1 and r['categoryCounts']['MS']==1
    assert not r['officialBwf'] and r['publishedDate'] is None and not r['publicationEnabled']
    assert preview(html.replace('80000','80,000'),now)['rows'][0]['unifiedPoints']==80000
    assert preview(html.replace('80000','8,00'),now)['rejected']==1
    assert preview(html.replace('/Player?playerid=123','https://example.invalid/Player?playerid=123'),now)['rejected']==1
    for bad in (html.replace('Unified Rankings','Other ranking'),html.replace('<h3>','<title>Ranking Predictor</title><h3>'),html.replace('</table>','</table>'+html[html.index('<table>'):])):
        try:preview(bad,now)
        except ValueError:pass
        else:raise AssertionError('wrong ranking schema accepted')
    print('PASS: isolated unified ranking preview, source IDs, doubles, no official rank inference')

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:main()
