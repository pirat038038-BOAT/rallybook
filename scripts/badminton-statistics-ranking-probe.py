"""One explicit public-page diagnostic. No credentials, redirects or stored rows."""
import argparse,datetime as dt,json,pathlib,runpy,urllib.request,urllib.error
P=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-statistics-ranking.py')))
SOURCE=P['SOURCE']
CONTROLS=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-statistics-ranking-controls.py')))
CAP=4_000_000
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None
def probe(opener=None):
    now=dt.datetime.now(dt.timezone.utc)
    report=dict(source=SOURCE,checkedAt=now.isoformat(),requestsAttempted=1,
                officialBwf=False,publicationEnabled=False,complete=False,
                publishedDate=None,rankingType='unified_experimental')
    opener=opener or urllib.request.build_opener(NoRedirect()).open
    try:
        req=urllib.request.Request(SOURCE,headers={'User-Agent':'Rallybook-source-diagnostic/1.0','Accept':'text/html'})
        with opener(req,timeout=20) as response:
            if response.geturl()!=SOURCE or response.status!=200:
                return dict(report,status='unexpected_response')
            if response.headers.get_content_type()!='text/html':
                return dict(report,status='unexpected_content_type')
            data=response.read(CAP+1)
            if len(data)>CAP:return dict(report,status='response_too_large')
            encoding=response.headers.get_content_charset() or 'utf-8'
        try:
            html=data.decode(encoding)
            parsed=P['preview'](html,now)
            controls=CONTROLS['inspect'](html)
        except (ValueError,LookupError,UnicodeError):
            return dict(report,status='ranking_table_not_confirmed')
        return dict(report,status='candidate_rows_observed' if parsed['accepted'] else 'no_accepted_rows',
                    accepted=parsed['accepted'],rejected=parsed['rejected'],categoryCounts=parsed['categoryCounts'],controls=controls)
    except urllib.error.HTTPError as exc:
        return dict(report,status='http_error',httpStatus=exc.code)
    except (OSError,ValueError):
        return dict(report,status='connection_failed')
def self_test():
    from email.message import Message
    class Response:
        status=200
        def __init__(self,html,url=SOURCE):
            self.data=html.encode();self.url=url;self.headers=Message()
            self.headers['Content-Type']='text/html; charset=utf-8'
        def geturl(self):return self.url
        def read(self,n):return self.data[:n]
        def __enter__(self):return self
        def __exit__(self,*args):return False
    html='<h3>Unified Rankings</h3><table><tr><th>Players</th><th>Rk</th><th>Category</th><th>Points</th></tr><tr><td><a href="/Player?playerid=123">Synthetic A</a></td><td>1</td><td>MS</td><td>80000</td></tr></table>'
    calls=[]
    def fake(req,timeout):
        calls.append(req.full_url)
        return Response(html)
    r=probe(fake)
    assert calls==[SOURCE] and r['accepted']==1 and r['categoryCounts']['MS']==1
    assert r['requestsAttempted']==1 and 'Synthetic A' not in json.dumps(r) and 'rows' not in r
    assert not r['officialBwf'] and r['publishedDate'] is None
    assert probe(lambda *a,**k:Response(html,'https://example.invalid/'))['status']=='unexpected_response'
    assert probe(lambda *a,**k:Response('<html>Loading</html>'))['status']=='ranking_table_not_confirmed'
    assert probe(lambda *a,**k:Response('a'*(CAP+1)))['status']=='response_too_large'
    print('PASS: one bounded request, strict URL, aggregate diagnostics only')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--self-test',action='store_true');g.add_argument('--live',action='store_true')
    args=p.parse_args()
    if args.self_test:self_test()
    else:
        r=probe()
        print(json.dumps(r,sort_keys=True))
        raise SystemExit(0 if r['status']=='candidate_rows_observed' else 1)
