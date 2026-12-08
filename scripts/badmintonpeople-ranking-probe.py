"""Bounded reference-only diagnostic for dated BadmintonPeople ranking tables."""
import argparse,datetime as dt,json,re,urllib.request,urllib.error
from html.parser import HTMLParser
SOURCE='https://www.badmintonpeople.com/world-rankings/'
CATS={"Men's Singles":'MS',"Women's Singles":'WS',"Men's Doubles":'MD',"Women's Doubles":'WD',"Mixed Doubles":'XD'}
HEADER=['#','player','country','tournaments','points','change']
CAP=4_000_000

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text=[];self.depth=0;self.table=None;self.row=None;self.cell=None;self.tables=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.skip+=1
        if self.skip:return
        if tag=='table':
            self.depth+=1
            if self.depth==1:
                self.table=[];self.context=' '.join(self.text)[-10000:];self.text=[]
        elif self.depth==1:
            if tag=='tr':self.row=[]
            elif tag in ('td','th') and self.row is not None:self.cell=[]
    def handle_data(self,data):
        if self.skip:return
        if self.depth==1 and self.cell is not None:self.cell.append(data)
        elif not self.depth:self.text.append(data.strip())
    def handle_endtag(self,tag):
        if tag in ('script','style') and self.skip:self.skip-=1;return
        if self.skip:return
        if self.depth==1:
            if tag in ('td','th') and self.cell is not None and self.row is not None:
                self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
            elif tag=='tr' and self.row is not None:
                self.table.append(self.row);self.row=None
            elif tag=='table':
                self.tables.append((self.context,self.table));self.table=None
        if tag=='table' and self.depth:self.depth-=1

def parse(html,today,*,private_rows=False):
    if len(html.encode())>CAP:raise ValueError('size_limit')
    p=Tables();p.feed(html);p.close()
    out={};rows=[]
    for context,table in p.tables:
        if not table or [x.casefold() for x in table[0]]!=HEADER:continue
        labels=re.findall(r"(Men's Singles|Women's Singles|Men's Doubles|Women's Doubles|Mixed Doubles)\s*·\s*Top 100\s*·\s*Updated\s+(\d{1,2} [A-Za-z]+ \d{4})", ' '.join(context.split()))
        if not labels:raise ValueError('unverified_category_date')
        cat,day=labels[-1];cat=CATS[cat];day=dt.datetime.strptime(day,'%d %B %Y').date()
        if day>today or cat in out:raise ValueError('invalid_or_duplicate_category_date')
        seen=set();rejected=0
        for cells in table[1:]:
            if len(cells)!=6:rejected+=1;continue
            rank,name,country,events,points,change=cells
            if not re.fullmatch(r'[1-9][0-9]{0,2}',rank) or not 1<=int(rank)<=100 or not name or not country or not re.fullmatch(r'[0-9]{1,3}',events) or not re.fullmatch(r'(?:[0-9]{1,9}|[0-9]{1,3}(?:,[0-9]{3}){1,2})',points):
                rejected+=1;continue
            rank=int(rank)
            if rank in seen:raise ValueError('duplicate_rank')
            seen.add(rank)
            if private_rows:
                rows.append(dict(discipline=cat,displayedDate=day.isoformat(),referenceRank=rank,
                                 referencePoints=int(points.replace(',','')),displayName=name,
                                 countryLabel=country,tournaments=int(events),changeLabel=change,
                                 bwfId=None,participantBindingVerified=False))
        out[cat]=dict(displayedDate=day.isoformat(),ageDays=(today-day).days,accepted=len(seen),rejected=rejected,
                      displayedTop100Complete=seen==set(range(1,101)) and rejected==0)
    if not out:raise ValueError('no_expected_tables')
    result=dict(categories=out,accepted=sum(v['accepted'] for v in out.values()),rejected=sum(v['rejected'] for v in out.values()))
    if private_rows:result['rows']=sorted(rows,key=lambda r:(r['discipline'],r['referenceRank']))
    return result

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def probe(opener=None):
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(dt.timezone(dt.timedelta(hours=7))).date()
    report=dict(source=SOURCE,checkedAt=now.isoformat(),requestsAttempted=1,scope='third_party_reference_only',
                officialBwfVerified=False,publicationEnabled=False,participantBindingVerified=False,worldwideCoveragePct=None)
    try:
        opener=opener or urllib.request.build_opener(NoRedirect()).open
        req=urllib.request.Request(SOURCE,headers={'User-Agent':'Rallybook-source-diagnostic/1.0','Accept':'text/html'})
        with opener(req,timeout=20) as resp:
            if resp.status!=200 or resp.geturl()!=SOURCE or resp.headers.get_content_type()!='text/html':return dict(report,status='unexpected_response')
            data=resp.read(CAP+1)
            if len(data)>CAP:return dict(report,status='response_too_large')
            encoding=resp.headers.get_content_charset() or 'utf-8'
        try:parsed=parse(data.decode(encoding),today)
        except (ValueError,LookupError):return dict(report,status='ranking_table_not_confirmed')
        return dict(report,**parsed,status='candidate_rows_observed' if parsed['accepted'] else 'no_accepted_rows')
    except urllib.error.HTTPError as e:return dict(report,status='http_error',httpStatus=e.code)
    except (OSError,ValueError):return dict(report,status='connection_failed')

def self_test():
    today=dt.date(2026,12,8)
    header='<table><tr>'+''.join('<th>'+x+'</th>' for x in HEADER)+'</tr>'
    def page(cat,day,rows):
        return f'<div>{cat} · Top 100 · Updated {day}</div>'+header+''.join('<tr>'+''.join('<td>'+str(x)+'</td>' for x in row)+'</tr>' for row in rows)+'</table>'
    rows=[(1,'Synthetic A','THA',20,'90,000','—'),(2,'Synthetic B','JPN',17,'80000','1')]
    r=parse(page("Men's Singles",'8 December 2026',rows)+page("Women's Singles",'8 December 2026',[]),today)
    assert r['accepted']==2 and r['categories']['MS']['ageDays']==0 and r['categories']['WS']['accepted']==0
    assert 'Synthetic' not in json.dumps(r) and not r['categories']['MS']['displayedTop100Complete']
    for html in (page("Men's Singles",'9 December 2026',rows),page("Men's Singles",'8 December 2026',[rows[0],rows[0]]),header+'</table>'):
        try:parse(html,today)
        except ValueError:pass
        else:raise AssertionError('invalid evidence accepted')
    print('PASS: dated reference tables, empty disciplines, duplicate and future date guards')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    g=p.add_mutually_exclusive_group(required=True);g.add_argument('--self-test',action='store_true');g.add_argument('--live',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test()
    else:
        r=probe();print(json.dumps(r,sort_keys=True));raise SystemExit(0 if r['status']=='candidate_rows_observed' else 1)
