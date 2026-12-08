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
        self.skip=0;self.heading=None;self.parts=[];self.h1=[];self.sections=set();self.official=set()
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'):self.skip+=1
        if self.skip:return
        if tag in ('h1','h2','h3'):self.heading=tag;self.parts=[]
        elif tag=='a':
            try:
                u=urlsplit(dict(attrs).get('href') or '')
                if u.scheme=='https' and u.hostname in ('bwfbadminton.com','www.bwfbadminton.com','bwf.sport') and not(u.username or u.password or u.port or u.query or u.fragment):
                    m=re.fullmatch(r'/player/([1-9][0-9]{0,12})(?:/[A-Za-z0-9_-]+)?/?',u.path)
                    if m:self.official.add(m[1])
            except ValueError:pass
    def handle_data(self,data):
        if not self.skip and self.heading:self.parts.append(data)
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip:self.skip-=1;return
        if self.skip or tag!=self.heading:return
        label=' '.join(' '.join(self.parts).split()).casefold()
        if tag=='h1':self.h1.append(label)
        elif label in SECTIONS:self.sections.add(label)
        self.heading=None
def inspect(html):
    if len(html.encode())>CAP:raise ValueError('size_limit')
    p=Page();p.feed(html);p.close()
    # This exact expected heading was verified on the linked public example.
    matched=p.h1==['kunlavut vitidsarn']
    return dict(status='profile_structure_observed' if matched else 'profile_heading_not_confirmed',
                expectedHeadingMatched=matched,sections={k:k in p.sections for k in sorted(SECTIONS)},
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
    print('PASS: exact sample profile heading, section evidence and no ID inference')
if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true');g.add_argument('--live',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test()
    else:
        r=probe();print(json.dumps(r,sort_keys=True));raise SystemExit(0 if r['status']=='profile_structure_observed' else 1)
