"""One explicitly observed public profile, aggregate-only structural evidence."""
import argparse,datetime as dt,json,re,urllib.request,urllib.error
from html.parser import HTMLParser
from urllib.parse import urlsplit,urljoin
SOURCE='https://badmintok.my/players/kunlavut-vitidsarn-64032'
CAP=4_000_000
SECTIONS={'pairs','form','world ranking','head-to-heads','record by season','latest matches'}
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip=0;self.heading=None;self.parts=[];self.h1=[];self.sections=set();self.official=set();self.title=None;self.titles=[];self.visible=[];self.tables=[];self.table=None;self.row=None;self.cell=None;self.depth=0;self.section=None;self.tableSection=None;self.scopedTables=[];self.scopedLinks=[];self.activeLink=None
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'):self.skip+=1
        if self.skip:return
        if tag=='table':
            self.depth+=1
            if self.depth==1:self.table=[];self.tableSection=self.section
        elif self.depth==1 and tag=='tr':self.row=[]
        elif self.depth==1 and tag in ('td','th') and self.row is not None:self.cell=[]
        if tag in ('h1','h2','h3'):self.heading=tag;self.parts=[]
        elif tag=='title':self.title=[]
        elif tag=='a':
            if self.section=='latest matches':self.activeLink=(dict(attrs).get('href'),[])
            try:
                u=urlsplit(dict(attrs).get('href') or '')
                if u.scheme=='https' and u.hostname in ('bwfbadminton.com','www.bwfbadminton.com','bwf.sport') and not(u.username or u.password or u.port or u.query or u.fragment):
                    m=re.fullmatch(r'/player/([1-9][0-9]{0,12})(?:/[A-Za-z0-9_-]+)?/?',u.path)
                    if m:self.official.add(m[1])
            except ValueError:pass
    def handle_data(self,data):
        if not self.skip:
            if self.heading:self.parts.append(data)
            if self.activeLink is not None:self.activeLink[1].append(data)
            if self.cell is not None:self.cell.append(data)
            if self.title is not None:self.title.append(data)
            else:self.visible.append(data)
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip:self.skip-=1;return
        if self.skip:return
        if tag=='a' and self.activeLink is not None:
            href,parts=self.activeLink;self.scopedLinks.append((href,' '.join(' '.join(parts).split())));self.activeLink=None
        if tag=='title' and self.title is not None:
            self.titles.append(' '.join(' '.join(self.title).split()).casefold());self.title=None
        if self.depth==1 and tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(' '.join(self.cell).split()));self.cell=None
        elif self.depth==1 and tag=='tr' and self.row is not None:
            self.table.append(self.row);self.row=None
        elif tag=='table' and self.depth==1:
            self.tables.append(self.table);self.scopedTables.append((self.tableSection,self.table));self.table=None;self.tableSection=None
        if tag=='table' and self.depth:self.depth-=1
        if tag!=self.heading:return
        label=' '.join(' '.join(self.parts).split()).casefold()
        if tag=='h1':self.h1.append(label)
        elif label in SECTIONS:self.sections.add(label);self.section=label
        else:self.section=None
        self.heading=None
def season_summary(tables,today,*,private_rows=False):
    expected=['season','event','played','won','titles']
    candidates=[t for t in tables if t and [x.casefold() for x in t[0]]==expected]
    if len(candidates)!=1:return dict(status='season_table_not_confirmed',accepted=0,rejected=0)
    seen=set();accepted=0;rejected=0;titles_present=0;private=[];cats={k:0 for k in ('MS','WS','MD','WD','XD')}
    for row in candidates[0][1:]:
        if len(row)!=5:rejected+=1;continue
        year,cat,played,won,titles=row
        if not re.fullmatch(r'[0-9]{4}',year) or not 1900<=int(year)<=today.year or cat not in cats or not re.fullmatch(r'[0-9]{1,4}',played) or not re.fullmatch(r'[0-9]{1,4}',won) or titles and not re.fullmatch(r'[0-9]{1,4}',titles):
            rejected+=1;continue
        if int(won)>int(played) or titles and int(titles)>int(won):rejected+=1;continue
        key=(year,cat)
        if key in seen:return dict(status='duplicate_season_scope',accepted=0,rejected=0)
        seen.add(key);accepted+=1;cats[cat]+=1;titles_present+=bool(titles)
        if private_rows:private.append(dict(season=int(year),discipline=cat,played=int(played),won=int(won),titles=int(titles) if titles else None,participantBindingVerified=False,bwfId=None))
    result=dict(status='season_rows_observed' if accepted else 'no_accepted_season_rows',accepted=accepted,rejected=rejected,
                categoryCounts=cats,titlesPresent=titles_present,blankTitles=accepted-titles_present,
                earliestSeason=min(int(k[0]) for k in seen) if seen else None,
                latestSeason=max(int(k[0]) for k in seen) if seen else None)
    if private_rows:result['rows']=sorted(private,key=lambda x:(x['season'],x['discipline']))
    return result
MATCH_HEADERS={
    'date':'date','match date':'date','tournament':'tournament','event':'event','discipline':'event',
    'round':'round','opponent':'opponent','opponents':'opponent','result':'result','w/l':'result',
    'score':'score','scores':'score','duration':'duration','time':'duration'
}
def match_table_summary(scoped,today):
    tables=[t for section,t in scoped if section=='latest matches' and t]
    if not tables:return dict(status='match_table_not_observed',tables=0,accepted=0,rejected=0)
    summaries=[]
    for table in tables:
        fields=[MATCH_HEADERS.get(x.casefold(),'unrecognized') for x in table[0]]
        unique={f for f in fields if f!='unrecognized'}
        recognized=len(unique)==len([f for f in fields if f!='unrecognized'])
        present={f:0 for f in sorted(unique)}
        accepted=0;rejected=0;date_count=0;score_count=0
        for cells in table[1:]:
            if len(cells)!=len(fields) or not recognized:rejected+=1;continue
            row={f:v for f,v in zip(fields,cells) if f!='unrecognized'}
            if not row.get('opponent') or not row.get('date') or not row.get('score'):rejected+=1;continue
            date=None
            for fmt in ('%Y-%m-%d','%d %b %Y','%d %B %Y','%d/%m/%Y'):
                try:date=dt.datetime.strptime(row['date'],fmt).date();break
                except ValueError:pass
            if date is None or date>today:rejected+=1;continue
            # Candidate syntax only; not a verified winner, orientation or finished game.
            score=row['score'].strip()
            if not re.fullmatch(r'\d{1,2}\s*[-–:]\s*\d{1,2}(?:\s*[,;/ ]\s*\d{1,2}\s*[-–:]\s*\d{1,2}){0,2}',score):rejected+=1;continue
            accepted+=1;date_count+=1;score_count+=1
            for f,v in row.items():
                if v and v not in ('-','—','–'):present[f]+=1
        summaries.append(dict(headerFields=fields,rowsObserved=max(0,len(table)-1),accepted=accepted,rejected=rejected,
                              presentFields=present,dateCandidates=date_count,scoreSyntaxCandidates=score_count))
    total=sum(t['accepted'] for t in summaries)
    return dict(status='unbound_match_candidates_observed' if total else 'match_columns_not_confirmed',
                tables=len(tables),accepted=total,rejected=sum(t['rejected'] for t in summaries),tableEvidence=summaries)
def match_link_summary(links):
    # Do not guess endpoints or follow any link. Only count explicit same-origin paths.
    counts={k:0 for k in ('match','tournament','player','other_same_origin','fragment_or_query','external_or_invalid')}
    distinct={k:set() for k in ('match','tournament','player')}
    for href,label in links:
        try:
            u=urlsplit(urljoin(SOURCE,href or ''))
            if not href or u.scheme!='https' or u.hostname!='badmintok.my' or u.port or u.username or u.password:
                counts['external_or_invalid']+=1;continue
            if u.query or u.fragment:counts['fragment_or_query']+=1;continue
            m=re.fullmatch(r'/(matches|match|tournaments|tournament|players|player)/([A-Za-z0-9][A-Za-z0-9_-]{0,159})/?',u.path)
            if not m:counts['other_same_origin']+=1;continue
            kind={'matches':'match','match':'match','tournaments':'tournament','tournament':'tournament','players':'player','player':'player'}[m[1]]
            counts[kind]+=1
            distinct[kind].add(u.path.rstrip('/'))
        except (ValueError,TypeError):counts['external_or_invalid']+=1
    return dict(status='scoped_links_observed' if links else 'no_scoped_links',linksObserved=len(links),
                linkCounts=counts,distinctPathCounts={k:len(v) for k,v in distinct.items()},
                matchIdentityVerified=False,requestsFollowed=0)
class MatchCards(HTMLParser):
    """Inspect minimal repeated containers with two player links, without guessing row identity."""
    VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.heading=None;self.active=False;self.skip=0;self.cards=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'):self.skip+=1
        if self.skip:return
        if tag in ('h1','h2','h3','h4','h5','h6'):
            self.heading=[];self.active=False;self.stack=[]
        if not self.active or tag in self.VOID:return
        node=dict(tag=tag,text=[],players=[],other=0,otherKinds=[],eventPaths=[],numericGroups=[],childCard=False)
        if tag=='a':
            href=dict(attrs).get('href') or ''
            try:
                u=urlsplit(urljoin(SOURCE,href))
                if href and u.scheme=='https' and u.hostname=='badmintok.my' and not(u.port or u.username or u.password or u.query or u.fragment):
                    if re.fullmatch(r'/players?/[A-Za-z0-9][A-Za-z0-9_-]{0,159}/?',u.path):node['players'].append(u.path.rstrip('/'))
                    else:
                        node['other']=1
                        first=u.path.strip('/').split('/')[0]
                        node['otherKinds'].append(first if first in ('events','event','competitions','competition','tournaments','tournament','matches','match','results','result') else 'unrecognized')
                        if re.fullmatch(r'/tournaments/(?:[A-Za-z0-9][A-Za-z0-9_-]{0,159}/){0,3}[A-Za-z0-9][A-Za-z0-9_-]{0,159}/?',u.path):node['eventPaths'].append(u.path.rstrip('/'))
            except (TypeError,ValueError):pass
        self.stack.append(node)
    def handle_data(self,data):
        if self.skip:return
        if self.heading is not None:self.heading.append(data)
        if self.active and self.stack:self.stack[-1]['text'].append(data)
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip:self.skip-=1;return
        if self.skip:return
        if self.heading is not None and tag in ('h1','h2','h3','h4','h5','h6'):
            self.active=' '.join(' '.join(self.heading).split()).casefold()=='latest matches'
            self.heading=None;return
        if not self.active or tag in self.VOID:return
        index=next((i for i in range(len(self.stack)-1,-1,-1) if self.stack[i]['tag']==tag),None)
        if index is None:return
        while len(self.stack)>index:
            n=self.stack.pop()
            candidate=n['tag'] in ('div','li','article','section') and len(n['players'])==2 and len(set(n['players']))==2 and n['other']>=1 and not n['childCard']
            if n['tag'] in ('div','span','li','td') and not n['numericGroups']:
                tokens=' '.join(' '.join(n['text']).split())
                if re.fullmatch(r'[0-9]{1,2}(?:\s+[0-9]{1,2}){1,5}',tokens):n['numericGroups'].append(len(tokens.split()))
            if candidate:self.cards.append(n)
            if self.stack:
                parent=self.stack[-1];parent['text'].extend(n['text']);parent['players'].extend(n['players']);parent['other']+=n['other'];parent['otherKinds'].extend(n['otherKinds']);parent['numericGroups'].extend(n['numericGroups']);parent['eventPaths'].extend(n['eventPaths'])
                parent['childCard']=parent['childCard'] or n['childCard'] or candidate

def regular_game_sequence(text):
    # Explicit score pairs only. Keep totals and unlabeled numeric groups separate.
    tokens=re.findall(r'(?<![\d-])(\d{1,2})\s*[-–—−:]\s*(\d{1,2})(?![\d-])',text)
    if len(tokens) not in (2,3):return None
    games=[tuple(map(int,t)) for t in tokens]
    wins=[0,0]
    for a,b in games:
        if max(wins)==2:return None
        hi,lo=max(a,b),min(a,b)
        if not ((hi==21 and 0<=lo<=19) or (22<=hi<=29 and hi-lo==2) or (hi==30 and lo in (28,29))):return None
        wins[0 if a>b else 1]+=1
    return len(games) if sorted(wins) in ([0,2],[1,2]) else None
def match_card_summary(html,today,*,private_rows=False):
    p=MatchCards();p.feed(html);p.close()
    counts=dict(twoDistinctPlayerLinks=0,otherLinkPresent=0,explicitDateCandidates=0,yearlessDateCandidates=0,scoreSyntaxCandidates=0,
                twoScoreTokens=0,threeScoreTokens=0,categoryLabelCandidates=0,resultLabelCandidates=0,matchTotalTokenCandidates=0,unlabeledNumericGroupCandidates=0,regularGameSequenceCandidates=0)
    other_kinds={};private=[];seen=set();conflicts=set()
    for card in p.cards:
        text=' '.join(' '.join(card['text']).split())
        counts['twoDistinctPlayerLinks']+=1;counts['otherLinkPresent']+=1
        for kind in set(card['otherKinds']):other_kinds[kind]=other_kinds.get(kind,0)+1
        counts['unlabeledNumericGroupCandidates']+=bool(card['numericGroups'])
        counts['matchTotalTokenCandidates']+=bool(re.search(r'(?<![\d-])(?:2\s*[-–—−:]\s*[01]|[01]\s*[-–—−:]\s*2)(?![\d-])',text))
        counts['regularGameSequenceCandidates']+=regular_game_sequence(text) is not None
        dates=set()
        for pattern,fmt in ((r'\b\d{4}-\d{2}-\d{2}\b','%Y-%m-%d'),(r'\b\d{1,2} [A-Za-z]{3} \d{4}\b','%d %b %Y'),(r'\b\d{1,2} [A-Za-z]{4,9} \d{4}\b','%d %B %Y')):
            for raw in re.findall(pattern,text):
                try:
                    day=dt.datetime.strptime(raw,fmt).date()
                    if day<=today:dates.add(day)
                except ValueError:pass
        counts['explicitDateCandidates']+=len(dates)==1
        counts['yearlessDateCandidates']+=bool(re.search(r'\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b(?! \d{4})',text,re.I))
        scores=re.findall(r'(?<![\d-])(\d{1,2})\s*[-–:]\s*(\d{1,2})(?![\d-])',text)
        score_tokens=[(int(a),int(b)) for a,b in scores if 0<=int(a)<=30 and 0<=int(b)<=30 and int(a)!=int(b) and max(int(a),int(b))>=21]
        counts['scoreSyntaxCandidates']+=len(score_tokens) in (2,3)
        counts['twoScoreTokens']+=len(score_tokens)==2;counts['threeScoreTokens']+=len(score_tokens)==3
        categories=set(re.findall(r'\b(?:MS|WS|MD|WD|XD)\b',text))
        counts['categoryLabelCandidates']+=bool(categories)
        totals=re.findall(r'(?<![\d-])(?:2\s*[-–—−:]\s*[01]|[01]\s*[-–—−:]\s*2)(?![\d-])',text)
        events=set(card['eventPaths'])
        if len(dates)==len(categories)==len(events)==1:
            key=(next(iter(dates)).isoformat(),next(iter(categories)),next(iter(events)),tuple(sorted(card['players'])))
            if key in seen:conflicts.add(key)
            else:
                seen.add(key)
                private.append((key,dict(dateCandidate=key[0],disciplineCandidate=key[1],eventPathCandidate=key[2],
                    sourcePlayerLinkCandidates=list(card['players']),
                    matchTotalLabelCandidate=totals[0] if len(totals)==1 else None,
                    matchIdentityVerified=False,participantBindingVerified=False,scoreOrientationVerified=False,
                    completedGamesVerified=False,bwfMatchId=None)))
        counts['resultLabelCandidates']+=bool(re.search(r'\b(?:won|lost|win|loss)\b',text,re.I))
    eligible=[row for key,row in private if key not in conflicts]
    result=dict(status='unbound_card_structure_observed' if p.cards else 'card_structure_not_confirmed',
                candidateContainers=len(p.cards),fieldCandidates=counts,otherLinkPathKinds=other_kinds,
                privateCandidateEligible=len(eligible),duplicateCandidateKeys=len(conflicts),
                matchIdentityVerified=False,participantBindingVerified=False,completedGamesVerified=False,requestsFollowed=0)
    if private_rows:result['rows']=eligible
    return result
def inspect(html,today=None,*,private_rows=False):
    if len(html.encode())>CAP:raise ValueError('size_limit')
    p=Page();p.feed(html);p.close()
    # This exact expected heading was verified on the linked public example.
    expected='kunlavut vitidsarn'
    matched=p.h1==[expected]
    title_matched=len(p.titles)==1 and bool(re.fullmatch(re.escape(expected)+r'\s*:\s*[^|]{1,200}\|\s*badmintok',p.titles[0]))
    heading_name_only=len(p.h1)==1 and bool(re.fullmatch(r'kunlavut\s+vitidsarn',p.h1[0]))
    heading_compact_matched=len(p.h1)==1 and re.sub(r'\s+','',p.h1[0])=='kunlavutvitidsarn'
    body=' '.join(' '.join(p.visible).split()).casefold()
    narrative_matched=bool(re.search(r'\bkunlavut vitidsarn has won [0-9]+ bwf world tour titles\b',body))
    fallback=(title_matched or heading_compact_matched) and narrative_matched and p.sections==SECTIONS
    confirmed=matched or heading_name_only or fallback
    return dict(status='profile_structure_observed' if confirmed else 'profile_heading_not_confirmed',
                expectedHeadingMatched=matched,expectedTitleMatched=title_matched,expectedNarrativeMatched=narrative_matched,
                headingCount=len(p.h1),profileEvidenceBasis='exact_heading' if matched or heading_name_only else 'title_and_narrative_and_sections' if fallback and title_matched else 'compact_heading_and_narrative_and_sections' if fallback else None,
                compactHeadingMatched=heading_compact_matched,seasonSummary=season_summary(p.tables,today or dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date(),private_rows=private_rows),seasonRowsBoundToProfile=False,matchRowsBoundToProfile=False,matchCardSummary=match_card_summary(html,today or dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date(),private_rows=private_rows),matchLinkSummary=match_link_summary(p.scopedLinks),matchTableSummary=match_table_summary(p.scopedTables,today or dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()),sections={k:k in p.sections for k in sorted(SECTIONS)},
                officialProfileLinkCandidates=len(p.official),sourceNumericSuffixPresent=True,
                bwfIdVerified=False,participantBindingVerified=False,publicationEnabled=False)
def season_diagnostic_ok(r):
    s=r.get('seasonSummary',{})
    return (r.get('status') in ('profile_structure_observed','profile_heading_not_confirmed')
            and r.get('seasonRowsBoundToProfile') is False and r.get('participantBindingVerified') is False
            and r.get('bwfIdVerified') is False and r.get('publicationEnabled') is False
            and r.get('sections')=={k:True for k in SECTIONS}
            and s.get('status')=='season_rows_observed' and s.get('accepted',0)>0 and s.get('rejected')==0)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def probe():
    r=dict(checkedAt=dt.datetime.now(dt.timezone.utc).isoformat(),requestsAttempted=1,scope='public_profile_example_only',
           bwfIdVerified=False,participantBindingVerified=False,publicationEnabled=False)
    try:
        req=urllib.request.Request(SOURCE,headers={'User-Agent':'Rallybook-source-diagnostic/1.0','Accept':'text/html'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as resp:
            if resp.status!=200 or resp.geturl()!=SOURCE or resp.headers.get_content_type()!='text/html':return dict(r,status='unexpected_response')
            data=resp.read(CAP+1)
            if len(data)>CAP:return dict(r,status='response_too_large')
            encoding=resp.headers.get_content_charset() or 'utf-8'
        return {**r,**inspect(data.decode(encoding))}
    except urllib.error.HTTPError as e:return dict(r,status='http_error',httpStatus=e.code)
    except (OSError,ValueError,LookupError):return dict(r,status='connection_or_parse_failed')
def self_test():
    html='<h1>Kunlavut Vitidsarn</h1><h2>World ranking</h2><h2>Latest matches</h2><a href="https://bwfbadminton.com/player/12345/example">Official candidate</a><a href="https://example.invalid/player/12345">Other</a>'
    r=inspect(html)
    assert r['expectedHeadingMatched'] and r['sections']['world ranking'] and not r['sections']['pairs']
    assert r['officialProfileLinkCandidates']==1 and not r['bwfIdVerified']
    assert '12345' not in json.dumps(r) and 'Kunlavut' not in json.dumps(r)
    assert inspect('<h1>Different</h1>')['status']=='profile_heading_not_confirmed'
    fallback='<title>Kunlavut Vitidsarn: sample | Badmintok</title><h1>Different</h1><p>Kunlavut Vitidsarn has won 8 BWF World Tour titles</p>'+''.join('<h2>'+s+'</h2>' for s in SECTIONS)
    assert inspect(fallback)['profileEvidenceBasis']=='title_and_narrative_and_sections'
    assert inspect(fallback.replace('has won','was mentioned'))['status']=='profile_heading_not_confirmed'
    assert inspect(fallback.replace('<h2>pairs</h2>',''))['status']=='profile_heading_not_confirmed'
    assert inspect(fallback.replace('Vitidsarn:','Vitidsarn :').replace('| Badmintok','|Badmintok'))['expectedTitleMatched']
    assert inspect(fallback.replace('<h1>Different</h1>','<h1>KunlavutVitidsarn</h1>').replace('<title>Kunlavut Vitidsarn: sample | Badmintok</title>',''))['profileEvidenceBasis']=='compact_heading_and_narrative_and_sections'
    table='<table><tr><th>Season</th><th>Event</th><th>Played</th><th>Won</th><th>Titles</th></tr><tr><td>2025</td><td>MS</td><td>10</td><td>7</td><td>1</td></tr><tr><td>2024</td><td>XD</td><td>3</td><td>2</td><td></td></tr></table>'
    season=inspect(html+table,dt.date(2026,12,8))['seasonSummary']
    assert season['accepted']==2 and season['blankTitles']==1 and season['titlesPresent']==1 and season['categoryCounts']['XD']==1
    assert inspect(html+table.replace('<td>7</td>','<td>11</td>'),dt.date(2026,12,8))['seasonSummary']['rejected']==1
    assert inspect(html+table.replace('<td>2024</td><td>XD</td>','<td>2025</td><td>MS</td>'))['seasonSummary']['status']=='duplicate_season_scope'
    unbound='<h1>Different</h1>'+''.join('<h2>'+s+'</h2>' for s in SECTIONS)+table
    raw=inspect(unbound,dt.date(2026,12,8))
    assert raw['status']=='profile_heading_not_confirmed' and season_diagnostic_ok(raw)
    assert 'rows' not in raw['seasonSummary']
    saved=inspect(unbound,dt.date(2026,12,8),private_rows=True)
    assert saved['seasonSummary']['rows'][0]['titles'] is None and saved['seasonSummary']['rows'][1]['titles']==1
    assert all(x['bwfId'] is None and not x['participantBindingVerified'] for x in saved['seasonSummary']['rows'])
    assert not season_diagnostic_ok(inspect(unbound.replace('<td>7</td>','<td>11</td>')))
    assert not season_diagnostic_ok(inspect(unbound.replace('<h2>pairs</h2>','')))
    match='<h2>Latest matches</h2><table><tr><th>Date</th><th>Tournament</th><th>Opponent</th><th>Score</th></tr><tr><td>2026-12-01</td><td>Example Cup</td><td>Synthetic Opponent</td><td>21-19, 21-17</td></tr><tr><td>2026-12-09</td><td>Example Cup</td><td>Synthetic Opponent</td><td>21-19, 21-17</td></tr></table>'
    m=inspect(match,dt.date(2026,12,8))
    assert m['matchTableSummary']['accepted']==1 and m['matchTableSummary']['rejected']==1
    assert m['matchTableSummary']['tableEvidence'][0]['presentFields']['tournament']==1
    assert not m['matchRowsBoundToProfile'] and 'Synthetic Opponent' not in json.dumps(m)
    assert inspect(match.replace('Latest matches','Other'))['matchTableSummary']['status']=='match_table_not_observed'
    assert inspect(match.replace('<th>Score</th>','<th>Unknown</th>'))['matchTableSummary']['accepted']==0
    links='<h2>Latest matches</h2><a href="/matches/example-1">Synthetic match</a><a href="/matches/example-1">Repeat</a><a href="/tournaments/event-1">Event</a><a href="/players/player-1">Opponent</a><a href="https://external.invalid/matches/x">External</a><a href="/matches/example-2?token=secret">Query</a><h2>Other</h2><a href="/matches/not-scoped">Other</a>'
    link_report=inspect(links)['matchLinkSummary']
    assert link_report['linksObserved']==6 and link_report['linkCounts']['match']==2 and link_report['distinctPathCounts']['match']==1
    assert link_report['linkCounts']['external_or_invalid']==1 and link_report['linkCounts']['fragment_or_query']==1
    assert link_report['distinctPathCounts']['tournament']==1 and link_report['distinctPathCounts']['player']==1
    assert not link_report['matchIdentityVerified'] and link_report['requestsFollowed']==0
    assert 'example-1' not in json.dumps(link_report) and 'secret' not in json.dumps(link_report)
    card='<div><a href="/players/a">Synthetic A</a><a href="/players/b">Synthetic B</a><a href="/event/example">Event</a><span>1 Dec 2026 MS Won 21-19 21-17</span></div>'
    report=inspect('<h2>Latest matches</h2><section>'+card+card+'</section>',dt.date(2026,12,8))['matchCardSummary']
    assert report['candidateContainers']==2 and report['fieldCandidates']['scoreSyntaxCandidates']==2
    assert report['fieldCandidates']['explicitDateCandidates']==2 and not report['completedGamesVerified']
    assert inspect('<h2>Other</h2>'+card)['matchCardSummary']['candidateContainers']==0
    assert inspect('<h2>Latest matches</h2>'+card.replace('/players/b','/players/a'))['matchCardSummary']['candidateContainers']==0
    assert 'Synthetic A' not in json.dumps(report)
    assert regular_game_sequence('21–19 18–21 30–29')==3
    assert regular_game_sequence('21-19 21-17 21-10') is None
    assert regular_game_sequence('21-20 21-17') is None
    assert regular_game_sequence('2-0') is None
    numeric=card.replace('21-19 21-17','2–0 <span>21 19 21 17</span>')
    m=inspect('<h2>Latest matches</h2>'+numeric,dt.date(2026,12,8))['matchCardSummary']
    assert m['fieldCandidates']['matchTotalTokenCandidates']==1 and m['fieldCandidates']['unlabeledNumericGroupCandidates']==1
    assert m['fieldCandidates']['regularGameSequenceCandidates']==0 and m['otherLinkPathKinds']=={'event':1}
    assert not m['completedGamesVerified']
    candidate=card.replace('/event/example','/tournaments/2026/example').replace('21-19 21-17','2-0')
    sample='<h2>Latest matches</h2>'+candidate
    m=inspect(sample,dt.date(2026,12,8))['matchCardSummary']
    assert m['privateCandidateEligible']==1 and 'rows' not in m and '/tournaments/2026/example' not in json.dumps(m)
    m=inspect(sample,dt.date(2026,12,8),private_rows=True)['matchCardSummary']
    assert m['rows'][0]['matchTotalLabelCandidate']=='2-0' and not m['rows'][0]['scoreOrientationVerified']
    assert m['rows'][0]['bwfMatchId'] is None
    assert inspect(sample+candidate,dt.date(2026,12,8))['matchCardSummary']['privateCandidateEligible']==0
    assert inspect(sample.replace('1 Dec 2026','9 Dec 2026'),dt.date(2026,12,8))['matchCardSummary']['privateCandidateEligible']==0
    print('PASS: exact sample profile heading, section evidence and no ID inference')
if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true');g.add_argument('--live',action='store_true');g.add_argument('--live-season',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test()
    else:
        r=probe()
        if a.live_season:
            ok=season_diagnostic_ok(r);r['diagnosticMode']='unbound_season_structure';r['seasonDiagnosticPassed']=ok
        else:ok=r['status']=='profile_structure_observed'
        print(json.dumps(r,sort_keys=True));raise SystemExit(0 if ok else 1)
