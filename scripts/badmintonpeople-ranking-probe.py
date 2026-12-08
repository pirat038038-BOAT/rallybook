"""Bounded reference-only diagnostic for dated BadmintonPeople ranking tables."""
import argparse,collections,datetime as dt,json,re,urllib.request,urllib.error
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
SOURCE='https://www.badmintonpeople.com/world-rankings/'
CATS={"Men's Singles":'MS',"Women's Singles":'WS',"Men's Doubles":'MD',"Women's Doubles":'WD',"Mixed Doubles":'XD'}
HEADER=['#','player','country','tournaments','points','change']
CAP=4_000_000

def profile_key(href):
    try:
        u=urlsplit(urljoin(SOURCE,href))
        if u.scheme!='https' or u.hostname!='www.badmintonpeople.com' or u.username or u.password or u.port or u.query or u.fragment:return None
        if not re.fullmatch(r'/[a-z0-9]+(?:-[a-z0-9]+){1,12}/?',u.path) or u.path.strip('/') in ('world-rankings','badminton-players','badminton-news'):return None
        return u.path.strip('/')
    except (ValueError,TypeError):return None


class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text=[];self.depth=0;self.table=None;self.row=None;self.cell=None;self.tables=[];self.skip=0;self.links=None;self.anchor=None;self.href=None;self.rowlinks=None;self.tablelinks=None
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.skip+=1
        if self.skip:return
        if tag=='table':
            self.depth+=1
            if self.depth==1:
                self.table=[];self.tablelinks=[];self.context=' '.join(self.text)[-10000:];self.text=[]
        elif self.depth==1:
            if tag=='tr':self.row=[];self.rowlinks=[]
            elif tag in ('td','th') and self.row is not None:self.cell=[];self.links=[]
            elif tag=='a' and self.cell is not None:
                self.href=dict(attrs).get('href');self.anchor=[]
    def handle_data(self,data):
        if self.skip:return
        if self.depth==1 and self.cell is not None:
            self.cell.append(data)
            if self.anchor is not None:self.anchor.append(data)
        elif not self.depth:self.text.append(data.strip())
    def handle_endtag(self,tag):
        if tag in ('script','style') and self.skip:self.skip-=1;return
        if self.skip:return
        if self.depth==1:
            if tag=='a' and self.anchor is not None:
                label=' '.join(''.join(self.anchor).split())
                if label and self.href:self.links.append((self.href,label))
                self.anchor=self.href=None
            elif tag in ('td','th') and self.cell is not None and self.row is not None:
                self.row.append(' '.join(''.join(self.cell).split()));self.rowlinks.append(self.links);self.cell=self.links=self.anchor=self.href=None
            elif tag=='tr' and self.row is not None:
                self.table.append(self.row);self.tablelinks.append(self.rowlinks);self.row=self.rowlinks=None
            elif tag=='table':
                self.tables.append((self.context,self.table,self.tablelinks));self.table=self.tablelinks=None
        if tag=='table' and self.depth:self.depth-=1

def parse(html,today,*,private_rows=False):
    if len(html.encode())>CAP:raise ValueError('size_limit')
    p=Tables();p.feed(html);p.close()
    out={};rows=[]
    for context,table,links in p.tables:
        if not table or [x.casefold() for x in table[0]]!=HEADER:continue
        labels=re.findall(r"(Men's Singles|Women's Singles|Men's Doubles|Women's Doubles|Mixed Doubles)\s*·\s*Top 100\s*·\s*Updated\s+(\d{1,2} [A-Za-z]+ \d{4})", ' '.join(context.split()))
        if not labels:raise ValueError('unverified_category_date')
        cat,day=labels[-1];cat=CATS[cat];day=dt.datetime.strptime(day,'%d %B %Y').date()
        if day>today or cat in out:raise ValueError('invalid_or_duplicate_category_date')
        seen=set();rejected=0;linked=0;profile_counts={};candidate_rows=[];key_gaps=collections.Counter()
        for cells,rowlinks in zip(table[1:],links[1:]):
            if len(cells)!=6:rejected+=1;continue
            rank,name,country,events,points,change=cells
            if not re.fullmatch(r'[1-9][0-9]{0,2}',rank) or not 1<=int(rank)<=100 or not name or not country or not re.fullmatch(r'[0-9]{1,3}',events) or not re.fullmatch(r'(?:[0-9]{1,9}|[0-9]{1,3}(?:,[0-9]{3}){1,2})',points):
                rejected+=1;continue
            rank=int(rank)
            if rank in seen:raise ValueError('duplicate_rank')
            seen.add(rank)
            candidates=[profile_key(href) for href,label in rowlinks[1]]
            expected=1 if cat in ('MS','WS') else 2
            keys=sorted(candidates) if len(candidates)==expected and all(candidates) and len(set(candidates))==expected else []
            reason=None
            if not candidates:reason='no_text_profile_link'
            elif len(candidates)!=expected:reason='unexpected_link_count'
            elif not all(candidates):reason='invalid_profile_path'
            elif len(set(candidates))!=expected:reason='repeated_member_link'
            if keys:
                key=tuple(keys);profile_counts[key]=profile_counts.get(key,0)+1
            else:key_gaps[reason]+=1
            candidate_rows.append(dict(discipline=cat,displayedDate=day.isoformat(),referenceRank=rank,
                                 referencePoints=int(points.replace(',','')),displayName=name,
                                 countryLabel=country,tournaments=int(events),changeLabel=change,
                                 bwfId=None,participantBindingVerified=False,sourceProfileKeys=keys))
        for row in candidate_rows:
            keys=row['sourceProfileKeys']
            if keys and profile_counts[tuple(keys)]!=1:
                row['sourceProfileKeys']=[];key_gaps['duplicate_participant_tuple']+=1
            if row['sourceProfileKeys']:linked+=1
            if private_rows:rows.append(row)
        out[cat]=dict(displayedDate=day.isoformat(),ageDays=(today-day).days,accepted=len(seen),rejected=rejected,
                      displayedTop100Complete=seen==set(range(1,101)) and rejected==0,sourceProfileKeyCandidates=linked,sourceProfileKeyGapCounts=dict(sorted(key_gaps.items())))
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
    linked=[(1,'<a href="/synthetic-player/">Synthetic A</a>','THA',20,'90,000','—'),(2,'<a href="https://example.invalid/synthetic-player/">Synthetic B</a>','JPN',17,'80000','1')]
    p=parse(page("Men's Singles",'8 December 2026',linked),today,private_rows=True)
    assert p['categories']['MS']['sourceProfileKeyCandidates']==1 and p['rows'][0]['sourceProfileKeys']==['synthetic-player']
    assert not p['rows'][1]['sourceProfileKeys'] and p['rows'][0]['bwfId'] is None
    assert parse(page("Men's Singles",'8 December 2026',linked),today)['categories']['MS']['sourceProfileKeyCandidates']==1
    repeated=[linked[0],(2,linked[0][1],'JPN',17,'80000','1')]
    assert parse(page("Men's Singles",'8 December 2026',repeated),today)['categories']['MS']['sourceProfileKeyCandidates']==0
    doubles=[(1,'<a href="/synthetic-first/">A</a><a href="/synthetic-second/">B</a>','THA',20,'90,000','—')]
    assert parse(page("Mixed Doubles",'8 December 2026',doubles),today,private_rows=True)['rows'][0]['sourceProfileKeys']==['synthetic-first','synthetic-second']
    assert profile_key('/synthetic-player/?token=secret') is None
    assert p['categories']['MS']['sourceProfileKeyGapCounts']=={'invalid_profile_path':1}
    assert parse(page("Men's Singles",'8 December 2026',repeated),today)['categories']['MS']['sourceProfileKeyGapCounts']=={'duplicate_participant_tuple':2}
    assert r['categories']['MS']['sourceProfileKeyGapCounts']=={'no_text_profile_link':2}
    print('PASS: dated reference tables, empty disciplines, duplicate and future date guards')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    g=p.add_mutually_exclusive_group(required=True);g.add_argument('--self-test',action='store_true');g.add_argument('--live',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test()
    else:
        r=probe();print(json.dumps(r,sort_keys=True));raise SystemExit(0 if r['status']=='candidate_rows_observed' else 1)
