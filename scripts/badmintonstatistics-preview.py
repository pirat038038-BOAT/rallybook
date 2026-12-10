"""BadmintonStatistics independent source preview: authorized saved HTML only.
Never label Unified Rankings as official BWF ranks or infer a fixture date.
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import tempfile
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit,parse_qs

ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE='https://badmintonstatistics.net/'
HOSTS={'badmintonstatistics.net','www.badmintonstatistics.net'}
CATEGORIES={'MS','WS','MD','WD','XD'}
LIMIT=8_000_000
RANK_HEADER=['players','rk','category','points']
MATCH_HEADER=['round','rank*','player','score','player','rank*','duration']
TOURNAMENT_HEADER=['tournament','dates','place','grade']

def clean(text):
    return ' '.join(text.split())

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables=[];self.table=None;self.row=None;self.cell=None;self.depth=0
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='table':
            self.depth+=1
            if self.depth==1:self.table=[]
        elif self.depth==1:
            if tag=='tr':self.row=[]
            elif tag in ('td','th') and self.row is not None:
                self.cell={'text':[],'links':[]}
            elif tag=='a' and self.cell is not None:
                self.cell['links'].append(attrs.get('href',''))
            elif tag=='br' and self.cell is not None:self.cell['text'].append(' ')
    def handle_data(self,data):
        if self.depth==1 and self.cell is not None:self.cell['text'].append(data)
    def handle_endtag(self,tag):
        if self.depth==1:
            if tag in ('td','th') and self.cell is not None and self.row is not None:
                self.cell['text']=clean(''.join(self.cell['text']))
                self.row.append(self.cell);self.cell=None
            elif tag=='tr' and self.row is not None:
                if self.row:self.table.append(self.row)
                self.row=None;self.cell=None
            elif tag=='table':
                self.tables.append(self.table);self.table=None;self.row=None;self.cell=None
        if tag=='table' and self.depth:self.depth-=1

class RankingScope(HTMLParser):
    """Read actual selected filters, not all dropdown options as data."""
    ids={'rankingPeriodType','rankingPeriodsSelect','categorySelect','countrySelection','pageSizeSelect'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active=None;self.selected={};self.options={};self.totals=[];self.seen=set()
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='select':
            self.active=attrs.get('id') if attrs.get('id') in self.ids else None
            if self.active:
                if self.active in self.seen:raise ValueError('duplicate_ranking_filter')
                self.seen.add(self.active)
        elif tag=='option' and self.active:
            value=attrs.get('value')
            self.options.setdefault(self.active,[]).append(value)
            if 'selected' in attrs:self.selected.setdefault(self.active,[]).append(value)
        elif tag=='input' and attrs.get('id')=='rankinglist_totalRows':
            self.totals.append(attrs.get('value'))
    def handle_endtag(self,tag):
        if tag=='select':self.active=None

def ranking_page_scope(html):
    if len(html.encode('utf-8'))>LIMIT:raise ValueError('size_limit')
    p=RankingScope();p.feed(html);p.close()
    if not p.seen and not p.totals:return None
    if p.seen!=p.ids or len(p.totals)!=1 or any(len(p.selected.get(k,[]))!=1 for k in p.ids):raise ValueError('incomplete_ranking_scope')
    selected={k:p.selected[k][0] for k in p.ids}
    kind=selected['rankingPeriodType'];cat=selected['categorySelect'];country=selected['countrySelection']
    period=dt.date.fromisoformat(selected['rankingPeriodsSelect'])
    dates=[dt.date.fromisoformat(v) for v in p.options['rankingPeriodsSelect']]
    size=integer(selected['pageSizeSelect'],1,100)
    total=integer(p.totals[0])
    if kind not in ('unified','rolling') or cat not in CATEGORIES or not country or size not in (25,50,100) or period not in dates:raise ValueError('invalid_ranking_scope')
    return dict(rankingType=kind,rankingPeriod=period.isoformat(),category=cat,countryFilter=country,
                pageSize=size,reportedTotalRows=total,selectablePeriods=len(set(dates)),
                earliestSelectablePeriod=min(dates).isoformat(),latestSelectablePeriod=max(dates).isoformat(),
                officialRankingVerified=False)

def source_id(url,path,param):
    u=urlsplit(urljoin(BASE,url))
    if u.scheme!='https' or u.hostname not in HOSTS or u.username is not None or u.password is not None or u.port is not None or u.fragment or u.path.casefold()!=path.casefold():return None
    q=parse_qs(u.query,keep_blank_values=True)
    keys={k.casefold():v for k,v in q.items()}
    if len(q)!=1 or set(keys)!={param}:return None
    values=keys[param]
    if len(values)!=1 or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',values[0]):return None
    return values[0]

def members(cell,category):
    ids=[source_id(x,'/Player','playerid') for x in cell['links']]
    ids=[x for x in ids if x is not None]
    n=1 if category in ('MS','WS') else 2
    if len(ids)!=n or len(set(ids))!=n:raise ValueError('unverified_source_members')
    return ids

def integer(value,minimum=0,maximum=9007199254740991):
    if not re.fullmatch(r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)',value):raise ValueError('invalid_integer')
    v=int(value.replace(',',''))
    if not minimum<=v<=maximum:raise ValueError('integer_range')
    return v

def games(value):
    # Ret./W.O. or historic scoring schemes remain raw candidates.
    if not re.fullmatch(r'[0-9]{1,2}\s*-\s*[0-9]{1,2}(?:\s*/\s*[0-9]{1,2}\s*-\s*[0-9]{1,2}){1,2}',value):return None
    pairs=[tuple(map(int,re.split(r'\s*-\s*',v.strip()))) for v in value.split('/')]
    wins=[0,0]
    for a,b in pairs:
        hi,lo=max(a,b),min(a,b)
        if max(wins)==2 or not ((hi==21 and lo<=19) or (21<hi<30 and hi-lo==2) or (hi==30 and lo in (28,29))):return None
        wins[int(b>a)]+=1
    if max(wins)!=2:return None
    return [list(x) for x in zip(*pairs)]

def tournament_range(value):
    # Source displays day/month/year, not US month/day/year.
    parts=re.fullmatch(r'(\d{1,2}/\d{1,2}/\d{4})\s*[-–]\s*(\d{1,2}/\d{1,2}/\d{4})',value)
    if not parts:raise ValueError('invalid_date_range')
    a,b=[dt.datetime.strptime(v,'%d/%m/%Y').date() for v in parts.groups()]
    if a>b:raise ValueError('reversed_date_range')
    return a.isoformat(),b.isoformat()

def tournament_catalog(tables):
    candidates={};ambiguous=set();rejected=matched=0
    for table in tables:
        active=False
        for cells in table:
            values=[c['text'] for c in cells]
            if [x.casefold() for x in values]==TOURNAMENT_HEADER:
                active=True;matched+=1;continue
            if not active:continue
            try:
                if len(values)!=4:raise ValueError('invalid_columns')
                name,dates,place,grade=values
                ids={source_id(link,'/Tournament','tournamentid') for link in cells[0]['links']}
                ids.discard(None)
                if len(ids)!=1 or not name or len(name)>300 or len(place)>300 or len(grade)>200:raise ValueError('invalid_event_identity')
                event=next(iter(ids))
                a,b=tournament_range(dates)
                row=dict(tournamentSourceId=event,name=name,dateFrom=a,dateTo=b,place=place or None,grade=grade or None,
                         countryVerified=False,venueVerified=False,matchDateVerified=False)
                if event in candidates and candidates[event]!=row:ambiguous.add(event)
                else:candidates[event]=row
            except (ValueError,TypeError,OverflowError):rejected+=1
    if not matched:raise ValueError('expected_table_not_found')
    return [r for k,r in sorted(candidates.items()) if k not in ambiguous],rejected+len(ambiguous),matched

def extract(html,kind,source):
    if len(html.encode('utf-8'))>LIMIT:raise ValueError('size_limit')
    u=urlsplit(source)
    if u.scheme!='https' or u.hostname not in HOSTS or u.username is not None or u.password is not None or u.port is not None or u.fragment:raise ValueError('invalid_source')
    if kind=='ranking':
        if u.path.casefold()!='/rankings' or u.query:raise ValueError('ranking_source_required')
        tournament=None
    elif kind=='tournaments':
        if u.path.casefold()!='/tournament' or u.query:raise ValueError('catalog_source_required')
        tournament=None
    elif kind=='matches':
        tournament=source_id(source,'/Tournament','tournamentid')
        if tournament is None:raise ValueError('tournament_source_required')
    else:raise ValueError('invalid_kind')
    p=Tables();p.feed(html);p.close()
    if kind=='tournaments':return tournament_catalog(p.tables)
    header=RANK_HEADER if kind=='ranking' else MATCH_HEADER
    rows=[];rejected=0;matched=0
    for table in p.tables:
        active=False;category=None
        for cells in table:
            values=[c['text'] for c in cells]
            if [x.casefold() for x in values]==header:
                active=True;matched+=1;category=None;continue
            if not active:continue
            if kind=='matches' and len(values)==1 and values[0] in CATEGORIES:
                category=values[0];continue
            if len(values)!=len(header):
                if values:rejected+=1
                continue
            try:
                if kind=='ranking':
                    name,rank,cat,points=values
                    if cat not in CATEGORIES:raise ValueError('category')
                    row=dict(category=cat,sourceMemberIds=members(cells[0],cat),name=name,rank=integer(rank,1),points=integer(points),rankingType='unified_or_unspecified',publishedDate=None)
                else:
                    rnd,rank_a,a,score,b,rank_b,duration=values
                    if category not in CATEGORIES or not rnd or not score:raise ValueError('missing_scope')
                    ai,bi=members(cells[2],category),members(cells[4],category)
                    if set(ai)&set(bi):raise ValueError('overlapping_members')
                    row=dict(tournamentSourceId=tournament,category=category,round=rnd,sourceMemberIdsA=ai,sourceMemberIdsB=bi,playerA=a,playerB=b,scoreText=score,gameScoreCandidate=games(score),rankTextA=rank_a,rankTextB=rank_b,durationText=duration,matchDate=None)
                rows.append(row)
            except (ValueError,TypeError):rejected+=1
    if matched==0:raise ValueError('expected_table_not_found')
    return rows,rejected,matched

def preview(html,kind,source):
    rows,rejected,tables=extract(html,kind,source)
    scope=ranking_page_scope(html) if kind=='ranking' else None
    if scope is not None:
        if any(r['category']!=scope['category'] for r in rows) or len(rows)>scope['pageSize'] or len(rows)>scope['reportedTotalRows']:raise ValueError('ranking_scope_row_mismatch')
        scope.update(visibleAcceptedRows=len(rows),pageCoveragePct=round(100*len(rows)/scope['reportedTotalRows'],2) if scope['reportedTotalRows'] else None,
                     singleCategoryPage=True,completeAllCategorySnapshot=False)
    report={'source':'BadmintonStatistics','kind':kind,'tables':tables,'candidateRows':len(rows),'rejectedRows':rejected,
            'categoryCounts':{c:sum(r.get('category')==c for r in rows) for c in sorted(CATEGORIES)},
            'gameScoreCandidates':sum(r.get('gameScoreCandidate') is not None for r in rows) if kind=='matches' else None,
            'catalogFieldCounts':{k:sum(r.get(k) is not None for r in rows) for k in ('name','dateFrom','dateTo','place','grade')} if kind=='tournaments' else None,
            'officialRankingVerified':False,'matchDateVerified':False,'publicationEnabled':False,'requestsAttempted':0}
    if scope is not None:report['rankingPageScope']=scope
    return report,rows

def private_path(value):
    p=pathlib.Path(value).expanduser().resolve()
    if p==ROOT or ROOT in p.parents:raise ValueError('private_path_required')
    return p

def self_test():
    ranking='<table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=101">Test A</a></td><td>1</td><td>MS</td><td>10,000</td></tr><tr><td>Unknown</td><td>2</td><td>MS</td><td>500</td></tr></table>'
    report,rows=preview(ranking,'ranking',BASE+'Rankings')
    assert report['candidateRows']==1 and report['rejectedRows']==1 and rows[0]['points']==10000
    assert rows[0]['publishedDate'] is None and not report['officialRankingVerified']
    header='<tr>'+''.join('<th>'+v+'</th>' for v in MATCH_HEADER)+'</tr>'
    a='<a href="/Player?playerid=101">Test A</a>'
    b='<a href="/Player?playerid=202">Test B</a>'
    match='<table>'+header+'<tr><td colspan="7">WS</td></tr><tr>'+''.join('<td>'+v+'</td>' for v in ('Final','-',a,'21-19 / 18-21 / 30-29',b,'-', '45'))+'</tr></table>'
    report,rows=preview(match,'matches',BASE+'Tournament?tournamentid=TEST2026')
    assert report['candidateRows']==1 and report['gameScoreCandidates']==1 and rows[0]['matchDate'] is None
    assert games('21-19 / 21-18 / 21-17') is None and games('21-19 / 18-15 Ret.') is None
    assert games('W.O.') is None and games('21-20 / 21-18') is None
    assert source_id('https://badmintonstatistics.net.evil.invalid/Player?playerid=101','/Player','playerid') is None
    assert 'Test A' not in json.dumps(report)
    head='<tr>'+''.join('<th>'+v+'</th>' for v in TOURNAMENT_HEADER)+'</tr>'
    def event(ident,dates='30/4/2026-3/5/2026',place='Synthetic City, Country',grade='International Series'):
        return '<tr><td><a href="/Tournament?tournamentid='+ident+'">Synthetic Open</a></td><td>'+dates+'</td><td>'+place+'</td><td>'+grade+'</td></tr>'
    catalog='<table>'+head+event('A')+event('A')+event('B',grade='')+event('C')+event('C',place='Conflicting Place')+event('D',dates='31/2/2026-3/3/2026')+event('E',dates='3/5/2026-30/4/2026')+'</table>'
    report,rows=preview(catalog,'tournaments',BASE+'Tournament')
    assert report['candidateRows']==2 and report['rejectedRows']==3
    assert report['catalogFieldCounts']['grade']==1
    assert rows[0]['dateFrom']=='2026-04-30' and rows[0]['dateTo']=='2026-05-03'
    assert rows[1]['grade'] is None and not rows[0]['matchDateVerified']
    assert not rows[0]['countryVerified'] and not rows[0]['venueVerified']
    assert 'Synthetic City' not in json.dumps(report)
    print('PASS: source-specific table shape, member IDs, provisional ranks, score validation, no official publication')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',required=True)
    p.add_argument('--kind',choices=('ranking','matches','tournaments'),required=True)
    p.add_argument('--source',required=True)
    p.add_argument('--private-output')
    p.add_argument('--authorized-private-use',action='store_true',required=True)
    a=p.parse_args()
    try:
        src=private_path(a.input)
        with src.open('rb') as f:raw=f.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError('size_limit')
        report,rows=preview(raw.decode('utf-8-sig'),a.kind,a.source)
        if a.private_output:
            out=private_path(a.private_output)
            if src==out or (out.exists() and src.samefile(out)):raise ValueError('distinct_paths_required')
            # Exclusive new snapshot: never overwrite an earlier observation.
            with out.open('x',encoding='utf-8') as f:
                json.dump({'source':a.source,'observedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'officialDataImported':False,'rows':rows},f,ensure_ascii=False)
        print(json.dumps(report,sort_keys=True))
        return 0 if rows else 1
    except (OSError,ValueError,TypeError,KeyError,UnicodeError):
        print('Authorized source snapshot unavailable or unsupported')
        return 1

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--self-test']:self_test()
    else:sys.exit(main())
