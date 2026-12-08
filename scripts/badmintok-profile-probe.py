"""One explicitly observed public profile, aggregate-only structural evidence."""
import argparse,datetime as dt,json,re,urllib.request,urllib.error
from html.parser import HTMLParser
from urllib.parse import urlsplit
SOURCE='https://badmintok.my/players/kunlavut-vitidsarn-64032'
CAP=4_000_000
SECTIONS={'pairs','form','world ranking','head-to-heads','record by season','latest matches'}
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip=0;self.heading=None;self.parts=[];self.h1=[];self.sections=set();self.official=set();self.title=None;self.titles=[];self.visible=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'):self.skip+=1
        if self.skip:return
        if tag in ('h1','h2','h3'):self.heading=tag;self.parts=[]
        elif tag=='title':self.title=[]
        elif tag=='a':
            try:
                u=urlsplit(dict(attrs).get('href') or '')
                if u.scheme=='https' and u.hostname in ('bwfbadminton.com','www.bwfbadminton.com','bwf.sport') and not(u.username or u.password or u.port or u.query or u.fragment):
                    m=re.fullmatch(r'/player/([1-9][0-9]{0,12})(?:/[A-Za-z0-9_-]+)?/?',u.path)
                    if m:self.official.add(m[1])
            except ValueError:pass
    def handle_data(self,data):
        if not self.skip:
            if self.heading:self.parts.append(data)
            if self.title is not None:self.title.append(data)
            else:self.visible.append(data)
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip:self.skip-=1;return
        if self.skip:return
        if tag=='title' and self.title is not None:
            self.titles.append(' '.join(' '.join(self.title).split()).casefold());self.title=None
        if tag!=self.heading:return
        label=' '.join(' '.join(self.parts).split()).casefold()
        if tag=='h1':self.h1.append(label)
        elif label in SECTIONS:self.sections.add(label)
        self.heading=None
def inspect(html):
    if len(html.encode())>CAP:raise ValueError('size_limit')
    p=Page();p.feed(html);p.close()
    # This exact expected heading was verified on the linked public example.
    expected='kunlavut vitidsarn'
    matched=p.h1==[expected]
    title_matched=len(p.titles)==1 and p.titles[0].startswith(expected+':') and p.titles[0].endswith('| badmintok')
    body=' '.join(' '.join(p.visible).split()).casefold()
    narrative_matched=bool(re.search(r'\bkunlavut vitidsarn has won [0-9]+ bwf world tour titles\b',body))
    fallback=title_matched and narrative_matched and p.sections==SECTIONS
    return dict(status='profile_structure_observed' if matched or fallback else 'profile_heading_not_confirmed',
                expectedHeadingMatched=matched,expectedTitleMatched=title_matched,expectedNarrativeMatched=narrative_matched,
                headingCount=len(p.h1),profileEvidenceBasis='exact_heading' if matched else 'title_and_narrative_and_sections' if fallback else None,sections={k:k in p.sections for k in sorted(SECTIONS)},
                officialProfileLinkCandidates=len(p.official),sourceNumericSuffixPresent=True,
                bwfIdVerified=False,participantBindingVerified=False,publicationEnabled=False)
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
    print('PASS: exact sample profile heading, section evidence and no ID inference')
if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true');g.add_argument('--live',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test()
    else:
        r=probe();print(json.dumps(r,sort_keys=True));raise SystemExit(0 if r['status']=='profile_structure_observed' else 1)
