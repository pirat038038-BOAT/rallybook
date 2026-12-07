"""Manual Commons image metadata review; no image download or publication."""
import argparse,datetime as dt,json,pathlib,re,runpy,sys,urllib.request,urllib.parse,urllib.error
from html.parser import HTMLParser
W=runpy.run_path(str(pathlib.Path(__file__).with_name('badminton-wikidata.py')))
ROOT=pathlib.Path(__file__).resolve().parents[1]
MAX_BYTES=1024*1024
# Conservative subset for review, not a legal approval or automatic license grant.
LICENSES={
 'https://creativecommons.org/licenses/by/4.0/':'CC BY 4.0',
 'https://creativecommons.org/licenses/by-sa/4.0/':'CC BY-SA 4.0',
 'https://creativecommons.org/licenses/by/3.0/':'CC BY 3.0',
 'https://creativecommons.org/licenses/by-sa/3.0/':'CC BY-SA 3.0',
 'https://creativecommons.org/publicdomain/zero/1.0/':'CC0 1.0'
}
class TextOnly(HTMLParser):
 def __init__(self):
  super().__init__(convert_charrefs=True);self.parts=[]
 def handle_data(self,data):self.parts.append(data)
def plain(v):
 if not isinstance(v,str) or len(v)>16000:return None
 p=TextOnly();p.feed(v);p.close()
 out=' '.join(' '.join(p.parts).split())
 return out if out and len(out)<=2000 else None
def filename(v):
 if not isinstance(v,str) or not v.strip() or len(v)>240 or any(ord(c)<32 or c in '|#/\\:[]{}<>' for c in v):raise ValueError('Invalid Commons filename')
 return v.strip().replace('_',' ')
def url_on(v,host):
 try:
  u=urllib.parse.urlsplit(v)
  return u.scheme=='https' and u.netloc==host and not u.query and not u.fragment and bool(u.path)
 except (TypeError,ValueError,AttributeError):return False
def normalize(payload,name):
 name=filename(name)
 if payload.get('error') or payload.get('continue'):raise ValueError('Incomplete metadata')
 pages=payload['query']['pages']
 if not isinstance(pages,list) or len(pages)!=1:raise ValueError('Ambiguous file page')
 p=pages[0]
 if p.get('missing') or p.get('invalid') or p.get('ns')!=6:raise ValueError('File unavailable')
 title=p.get('title')
 if not isinstance(title,str) or not title.startswith('File:') or filename(title[5:])!=name:raise ValueError('Unexpected file title')
 info=p.get('imageinfo')
 if not isinstance(info,list) or len(info)!=1:raise ValueError('Invalid file metadata')
 i=info[0];mime=i.get('mime')
 if mime not in ('image/jpeg','image/png','image/webp'):raise ValueError('Unsupported image format')
 sha=i.get('sha1')
 if not isinstance(sha,str) or not re.fullmatch(r'[0-9a-z]{31,40}',sha):raise ValueError('Missing file fingerprint')
 page=i.get('descriptionurl')
 if not url_on(page,'commons.wikimedia.org') or not urllib.parse.urlsplit(page).path.startswith('/wiki/File:'):raise ValueError('Invalid source URL')
 ext=i.get('extmetadata',{})
 def raw(k):
  v=ext.get(k,{}).get('value')
  return v if isinstance(v,str) and len(v)<=16000 else None
 license_url=raw('LicenseUrl')
 if license_url and license_url.startswith('http://creativecommons.org/'):license_url='https://'+license_url[7:]
 if license_url and not license_url.endswith('/'):license_url+='/'
 license_name=LICENSES.get(license_url)
 artist=plain(raw('Artist'));credit=plain(raw('Credit'))
 attribution=raw('AttributionRequired')
 reasons=[]
 if not license_name:reasons.append('unsupported_or_missing_license')
 if not artist:reasons.append('missing_artist')
 if not credit:reasons.append('missing_credit')
 if attribution not in ('true','false'):reasons.append('unknown_attribution_requirement')
 if license_name and license_name.startswith('CC BY') and attribution!='true':reasons.append('inconsistent_attribution_requirement')
 if raw('Restrictions'):reasons.append('additional_restrictions')
 if not raw('LicenseShortName'):reasons.append('missing_license_label')
 return {'schema':1,'scope':'commons_metadata_review_only','fileTitle':title,'sourcePage':page,'sha1':sha,'mime':mime,
  'license':license_name,'licenseUrl':license_url if license_name else None,'sourceLicenseLabel':plain(raw('LicenseShortName')),
  'artistText':artist,'creditText':credit,'attributionRequired':attribution=='true' if attribution in ('true','false') else None,
  'restrictionText':plain(raw('Restrictions')),'reviewReasons':reasons,
  'status':'needs_metadata_review' if reasons else 'metadata_candidate_review_required',
  'publishAllowed':False,'identityVerified':False}
def fetch(name,contact):
 name=filename(name)
 if not re.fullmatch(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+|[^\s@]+@[^\s@]+\.[^\s@]+',contact):raise ValueError('Public project contact required')
 params={'action':'query','format':'json','formatversion':'2','titles':'File:'+name,'prop':'imageinfo','iiprop':'url|mime|sha1|extmetadata','iilimit':'1','maxlag':'5','iiextmetadatalanguage':'en'}
 url='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(params)
 req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'RallybookBadminton/1.0 ('+contact+')'})
 with urllib.request.build_opener(W['NoRedirect']()).open(req,timeout=30) as response:
  if response.status!=200:raise ValueError('Request failed')
  data=response.read(MAX_BYTES+1)
 if len(data)>MAX_BYTES:raise ValueError('Response too large')
 return normalize(json.loads(data),name)
def self_test():
 def m(v):return {'value':v}
 ext={'LicenseUrl':m('https://creativecommons.org/licenses/by-sa/4.0/'),'LicenseShortName':m('CC BY-SA 4.0'),
  'Artist':m('<a href="https://example.invalid">Synthetic Author</a>'),'Credit':m('Synthetic source'),'AttributionRequired':m('true')}
 info={'mime':'image/jpeg','sha1':'a'*31,'descriptionurl':'https://commons.wikimedia.org/wiki/File:Synthetic.jpg','extmetadata':ext}
 payload={'query':{'pages':[{'ns':6,'title':'File:Synthetic.jpg','imageinfo':[info]}]}}
 def get():return normalize(payload,'Synthetic.jpg')
 r=get()
 assert r['license']=='CC BY-SA 4.0' and r['artistText']=='Synthetic Author'
 assert r['status']=='metadata_candidate_review_required' and not r['publishAllowed'] and not r['identityVerified']
 ext['Restrictions']=m('Personality rights')
 assert 'additional_restrictions' in get()['reviewReasons']
 ext['LicenseUrl']=m('https://creativecommons.org/licenses/by-nc/4.0/')
 assert get()['license'] is None and 'unsupported_or_missing_license' in get()['reviewReasons']
 ext.pop('Artist');assert 'missing_artist' in get()['reviewReasons']
 for bad in ('a|b.jpg','https://example.invalid/a.jpg','../a.jpg',''):
  try:filename(bad)
  except ValueError:pass
  else:raise AssertionError('Invalid title accepted')
 info['descriptionurl']='https://example.invalid/wiki/File:Synthetic.jpg'
 try:get()
 except ValueError:pass
 else:raise AssertionError('Wrong host accepted')
 print('PASS: Commons metadata, license subset, author text, restriction flag, no automatic publication')
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--self-test',action='store_true');p.add_argument('--file');p.add_argument('--contact',default='')
 p.add_argument('--output',type=pathlib.Path)
 a=p.parse_args()
 if a.self_test:self_test();return
 if not a.output or a.output.resolve().is_relative_to(ROOT) or a.output.exists() or a.output.is_symlink():p.error('Choose a new output outside repository')
 try:
  result=fetch(a.file,a.contact);result['checkedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
  with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
  print('Commons metadata:',result['status'],'; no image downloaded or approved')
 except urllib.error.HTTPError as e:
  print('Commons HTTP',e.code,'; no automatic retry',file=sys.stderr);sys.exit(1)
 except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:
  print('Metadata lookup failed:',type(e).__name__,file=sys.stderr);sys.exit(1)
if __name__=='__main__':main()
