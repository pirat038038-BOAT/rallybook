"""One-page aggregate-only reference diagnostic for Badmintok's dated top 50."""
import argparse,datetime as dt,json,re,urllib.request,urllib.error
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
SOURCE='https://badmintok.my/rankings'
CAP=4_000_000
CATS={"men's singles":'MS',"women's singles":'WS',"men's doubles":'MD',"women's doubles":'WD',"mixed doubles":'XD'}
HEADINGS={'h1','h2','h3','h4','h5','h6'}
def member_link(href):
    # A ranking card link can be one member of a doubles pair. Never use it as a pair identity.
    try:
        u=urlsplit(urljoin(SOURCE,href or ''))
        if u.scheme!='https' or u.hostname!='badmintok.my' or u.port or u.username or u.password or u.query or u.fragment:return None
        if not re.fullmatch(r'/players?/[A-Za-z0-9][A-Za-z0-9_-]{0,119}/?',u.path):return None
        return u.path.rstrip('/')
    except (TypeError,ValueError):return None

class ScopeError(ValueError):
    def __init__(self,reason,details):
        super().__init__(reason);self.reason=reason;self.details=details
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip=0;self.heading=None;self.link=None;self.category=None;self.groups={};self.text=[];self.headingTag=None;self.headingCounts={};self.rankLinks=0;self.href=None
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'):self.skip+=1
        if self.skip:return
        if tag in HEADINGS:
            self.heading=[];self.headingTag=tag;self.category=None
            self.headingCounts[tag]=self.headingCounts.get(tag,0)+1
        elif tag=='a' and self.category:self.link=[];self.href=dict(attrs).get('href')
    def handle_data(self,data):
        if self.skip:return
        self.text.append(data)
        if self.heading is not None:self.heading.append(data)
        if self.link is not None:self.link.append(data)
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip:self.skip-=1;return
        if self.skip:return
        if tag==self.headingTag and self.heading is not None:
            label=' '.join(' '.join(self.heading).split()).casefold().replace('’',"'")
            self.heading=None;self.headingTag=None
            m=re.fullmatch(r"(.+?)\s*[·•]\s*top\s+50",label)
            if m and m[1] in CATS:
                cat=CATS[m[1]]
                if cat in self.groups:raise ValueError('duplicate_category')
                self.groups[cat]=[];self.category=cat
        elif tag=='a' and self.link is not None:
            value=' '.join(' '.join(self.link).split())
            if self.category and re.search(r'\bpts\b',value):
                self.groups[self.category].append((value,self.href));self.rankLinks+=1
            self.link=None;self.href=None
def parse(html,today,*,private_rows=False):
    if len(html.encode())>CAP:raise ValueError('size_limit')
    p=Page();p.feed(html);p.close()
    text=' '.join(' '.join(p.text).split())
    matches=set(re.findall(r'The BWF world ranking in all five events\s*,\s*published\s+(\d{1,2} [A-Za-z]{3} \d{4})\s*\.',text,re.I))
    details=dict(recognizedCategories=sorted(p.groups),missingCategories=sorted(set(CATS.values())-set(p.groups)),
                 dateLabelCount=len(matches),headingCounts=p.headingCounts,rankingLinks=p.rankLinks,
                 hasRankingIntro='the bwf world ranking in all five events' in text.casefold())
    if len(matches)!=1:raise ScopeError('missing_or_ambiguous_date_label',details)
    if not p.groups:raise ScopeError('missing_category_headings',details)
    day=dt.datetime.strptime(next(iter(matches)),'%d %b %Y').date()
    if day>today:raise ValueError('future_date')
    categories={};private=[]
    for cat,rows in p.groups.items():
        seen=set();rejected=0;links=[];accepted_rows=[]
        for row,href in rows:
            m=re.fullmatch(r'([1-9][0-9]?)\s+.+?[A-Z]{3}\s*·\s*([0-9]{1,9}|[0-9]{1,3}(?:,[0-9]{3}){1,2})\s*pts\s*(?:[–—-]|[▲▼]\s*\d+)?',row)
            if not m or not 1<=int(m[1])<=50:rejected+=1;continue
            rank=int(m[1])
            if rank in seen:raise ValueError('duplicate_rank')
            seen.add(rank)
            key=member_link(href)
            if key:links.append(key)
            accepted_rows.append(dict(discipline=cat,displayedDate=day.isoformat(),referenceRank=rank,
                                    referencePoints=int(m[2].replace(',','')),sourceRowLabel=row,
                                    bwfId=None,participantBindingVerified=False,sourceMemberLinkCandidate=key,sourceParticipantKeyCandidate=None))
        counts={k:links.count(k) for k in set(links)}
        singles=cat in ('MS','WS')
        unique=0
        for r in accepted_rows:
            k=r['sourceMemberLinkCandidate']
            if singles and k and counts[k]==1:
                r['sourceParticipantKeyCandidate']=k;unique+=1
            if private_rows:private.append(r)
        categories[cat]=dict(accepted=len(seen),rejected=rejected,displayedTop50Complete=seen==set(range(1,51)) and not rejected,
                             sourceMemberLinkCandidates=len(links),uniqueSinglesParticipantCandidates=unique,
                             pairIdentityVerified=False)
    result=dict(displayedDate=day.isoformat(),ageDays=(today-day).days,categories=categories,
                accepted=sum(c['accepted'] for c in categories.values()),rejected=sum(c['rejected'] for c in categories.values()),targetPositions=250,scopeEvidence=details,allCategoriesObserved=set(p.groups)==set(CATS.values()))
    if private_rows:result['rows']=sorted(private,key=lambda r:(r['discipline'],r['referenceRank']))
    return result
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def probe():
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(dt.timezone(dt.timedelta(hours=7))).date()
    r=dict(source=SOURCE,checkedAt=now.isoformat(),scope='third_party_reference_only',requestsAttempted=1,
           officialBwfVerified=False,participantBindingVerified=False,publicationEnabled=False,worldwideCoveragePct=None)
    try:
        req=urllib.request.Request(SOURCE,headers={'User-Agent':'Rallybook-source-diagnostic/1.0','Accept':'text/html'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as response:
            if response.status!=200 or response.geturl()!=SOURCE or response.headers.get_content_type()!='text/html':return dict(r,status='unexpected_response')
            data=response.read(CAP+1)
            if len(data)>CAP:return dict(r,status='response_too_large')
            encoding=response.headers.get_content_charset() or 'utf-8'
        try:parsed=parse(data.decode(encoding),today)
        except ScopeError as e:return dict(r,status='ranking_scope_not_confirmed',reason=e.reason,scopeEvidence=e.details)
        except (ValueError,LookupError):return dict(r,status='ranking_scope_not_confirmed',reason='invalid_date_or_duplicate_scope')
        return dict(r,**parsed,status='candidate_rows_observed' if parsed['accepted'] else 'no_accepted_rows')
    except urllib.error.HTTPError as e:return dict(r,status='http_error',httpStatus=e.code)
    except (OSError,ValueError):return dict(r,status='connection_failed')
def self_test():
    today=dt.date(2026,12,8)
    html='<p>The BWF world ranking in all five events, published 1 Dec 2026.</p>'
    for label in CATS:
        html+=f'<h2>{label} · top 50</h2><ol>'+''.join(f'<li><a href="/player/test">{i} Synthetic Name THA · 90,000 pts–</a></li>' for i in range(1,51))+'</ol>'
    r=parse(html,today)
    assert r['accepted']==250 and r['ageDays']==7 and all(c['displayedTop50Complete'] for c in r['categories'].values())
    assert 'Synthetic Name' not in json.dumps(r)
    assert parse(html.replace('<h2>','<h3>').replace('</h2>','</h3>').replace('2026.','2026 .'),today)['accepted']==250
    partial=parse(html.replace('mixed doubles · top 50','unknown'),today)
    assert partial['accepted']==200 and not partial['allCategoriesObserved'] and partial['scopeEvidence']['missingCategories']==['XD']
    try:parse(html.replace('published 1 Dec 2026.','updated recently.'),today)
    except ScopeError as e:assert e.reason=='missing_or_ambiguous_date_label' and e.details['dateLabelCount']==0
    else:raise AssertionError('missing date accepted')
    for bad in (html.replace('1 Dec 2026','9 Dec 2026'),html.replace('2 Synthetic Name','1 Synthetic Name')):
        try:parse(bad,today)
        except ValueError:pass
        else:raise AssertionError('invalid evidence accepted')
    linked=html.replace('/player/test','/player/123')
    report=parse(linked,today,private_rows=True)
    assert report['categories']['MS']['sourceMemberLinkCandidates']==50
    assert report['categories']['MS']['uniqueSinglesParticipantCandidates']==0
    assert report['categories']['XD']['uniqueSinglesParticipantCandidates']==0
    assert all(r['sourceParticipantKeyCandidate'] is None for r in report['rows'])
    unique_html=html.replace('/player/test','/player/first',1)
    assert parse(unique_html,today)['categories']['MS']['uniqueSinglesParticipantCandidates']==1
    assert member_link('https://external.invalid/player/1') is None
    assert member_link('/player/1?token=secret') is None
    assert '/player/first' not in json.dumps(parse(unique_html,today))
    print('PASS: five dated Top 50 scopes, duplicate/future guards, aggregate-only output')
if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true');g.add_argument('--live',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test()
    else:
        r=probe();print(json.dumps(r,sort_keys=True));raise SystemExit(0 if r['status']=='candidate_rows_observed' else 1)
