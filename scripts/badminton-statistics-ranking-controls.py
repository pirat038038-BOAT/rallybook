"""Inspect public ranking controls without submitting forms or guessing endpoints."""
import re
import datetime as dt
from html.parser import HTMLParser
from urllib.parse import urlsplit,urljoin
SOURCE='https://www.badmintonstatistics.net/Rankings'
CATS={'MS','WS','MD','WD','XD'}
CATEGORY_LABELS={'MEN\'S SINGLES':'MS','WOMEN\'S SINGLES':'WS','MEN\'S DOUBLES':'MD','WOMEN\'S DOUBLES':'WD','MIXED DOUBLES':'XD'}
def visible_choice(text):
    text=' '.join(text.split())
    upper=text.upper().replace('’',"'")
    if upper in CATS:return upper
    if upper in CATEGORY_LABELS:return CATEGORY_LABELS[upper]
    if upper in ('ALL','WORLD','CURRENT','LATEST','WEEKLY','MONTHLY','YEARLY','UNIFIED','UNIFIED RANKINGS'):return upper
    if re.fullmatch(r'[1-9][0-9]{0,3}',text):return text
    for fmt in ('%Y-%m-%d','%d/%m/%Y','%d.%m.%Y','%d %B %Y','%d %b %Y'):
        try:return dt.datetime.strptime(text,fmt).date().isoformat()
        except ValueError:pass
    return None

class Controls(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms=[];self.selects=[];self.selected=None;self.option=None;self.option_selected=False;self.button=None;self.pages=set()
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='form':
            u=urlsplit(urljoin(SOURCE,a.get('action') or SOURCE))
            same=u.scheme=='https' and u.hostname=='www.badmintonstatistics.net' and not (u.username or u.password or u.query or u.fragment or u.port)
            self.forms.append(dict(method=a.get('method','get').lower() if a.get('method','get').lower() in ('get','post') else 'other',
                                   sameOrigin=bool(same),actionPath=u.path if same and re.fullmatch(r'/[A-Za-z0-9/_-]{0,100}',u.path) else None))
        elif tag=='select':
            name=a.get('name') or a.get('id') or ''
            self.selected=dict(name=name if re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,63}',name) else None,options=0,categoryCodes=set(),numericOptions=set(),explicitSelected=[],dateOptions=0,earliestDate=None,latestDate=None)
        elif tag=='option' and self.selected is not None:
            self.option=[];self.option_selected='selected' in a
        elif tag=='button':
            self.button=[]
    def handle_data(self,text):
        if self.option is not None:self.option.append(text)
        if self.button is not None:self.button.append(text)
    def handle_endtag(self,tag):
        if tag=='option' and self.option is not None and self.selected is not None:
            value=' '.join(''.join(self.option).split()).upper()
            self.selected['options']+=1
            normalized=visible_choice(''.join(self.option))
            if normalized in CATS:self.selected['categoryCodes'].add(normalized)
            if normalized and re.fullmatch(r'\d{4}-\d{2}-\d{2}',normalized):
                self.selected['dateOptions']+=1
                lo=self.selected['earliestDate'];hi=self.selected['latestDate']
                self.selected['earliestDate']=min(lo,normalized) if lo else normalized
                self.selected['latestDate']=max(hi,normalized) if hi else normalized
            if self.option_selected and normalized:self.selected['explicitSelected'].append(normalized)
            if re.fullmatch(r'[1-9][0-9]{0,3}',value):self.selected['numericOptions'].add(int(value))
            self.option=None;self.option_selected=False
        elif tag=='select' and self.selected is not None:
            for key in ('categoryCodes','numericOptions'):self.selected[key]=sorted(self.selected[key])
            self.selects.append(self.selected);self.selected=None;self.option=None
        elif tag=='button' and self.button is not None:
            label=' '.join(''.join(self.button).split())
            if re.fullmatch(r'[1-9][0-9]{0,3}',label):self.pages.add(int(label))
            self.button=None
def inspect(html):
    if len(html)>4_000_000:raise ValueError('size_limit')
    p=Controls();p.feed(html);p.close()
    return dict(forms=p.forms[:20],selects=p.selects[:30],numericButtonLabels=sorted(p.pages)[:100],paginationEndpointVerified=False,submittedForms=0)
def self_test():
    html='<form method="post" action="/Rankings"><input type="hidden" name="token" value="secret"><select name="category"><option>MS</option><option>WD</option></select><select name="pageSize"><option>25</option><option>100</option></select><button>75</button></form><form action="https://example.invalid/?token=secret"></form>'
    r=inspect(html)
    assert r['selects'][0]['categoryCodes']==['MS','WD'] and r['selects'][1]['numericOptions']==[25,100]
    assert r['forms'][0]==dict(method='post',sameOrigin=True,actionPath='/Rankings')
    assert r['forms'][1]['actionPath'] is None and r['numericButtonLabels']==[75]
    selected=inspect('<select name="period"><option selected value="opaque-secret">31/12/2025</option><option>2025-12-24</option></select><select name="category"><option selected>Women\'s Singles</option><option>Mixed Doubles</option></select><select name="size"><option selected>25</option></select>')
    assert selected['selects'][0]['explicitSelected']==['2025-12-31'] and selected['selects'][0]['dateOptions']==2
    assert selected['selects'][0]['earliestDate']=='2025-12-24' and selected['selects'][0]['latestDate']=='2025-12-31'
    assert selected['selects'][1]['categoryCodes']==['WS','XD'] and selected['selects'][1]['explicitSelected']==['WS']
    assert selected['selects'][2]['explicitSelected']==['25'] and 'opaque-secret' not in str(selected)
    assert 'secret' not in str(r) and not r['paginationEndpointVerified'] and r['submittedForms']==0
    print('PASS: public control diagnostics without tokens, submission or endpoint inference')
if __name__=='__main__':self_test()
