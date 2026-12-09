"""One bounded ATP overview probe per refresh; audit only, never publish a career high."""
import datetime as dt,json,pathlib,re,runpy,time,urllib.error,urllib.request
from email.utils import parsedate_to_datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
E=runpy.run_path(str(ROOT/'scripts/refresh-explorer-career-high.py'))
OUT=ROOT/'dist/career-high.json'
INPUT=ROOT/'data/atp-career-high-evidence.json'
PROFILE=re.compile(r'https://www\.atptour\.com/en/players/[a-z0-9-]+/([a-z0-9]+)/overview',re.I)

def main():
    if not OUT.exists() or not INPUT.exists():return
    data=json.loads(OUT.read_text())
    state=data.setdefault('atpLiveProbe',{})
    now=time.time()
    if state.get('retryAfter',0)>now:
        print('ATP probe provider cooldown active');return
    candidates=E['roster']()
    attempts=state.setdefault('attempts',{})
    jobs=[]
    for row in json.loads(INPUT.read_text()):
        if not isinstance(row,dict):continue
        source=row.get('source','')
        url=E['url_key'](row.get('explorerUrl'))
        if not isinstance(source,str) or not PROFILE.fullmatch(source) or url not in candidates:continue
        p,tour=candidates[url]
        if tour!='men' or not p.get('birthDate') or p['birthDate']!=row.get('birthDate') or E['name_key'](p.get('name'))!=E['name_key'](row.get('name')):continue
        if now-attempts.get(url,{}).get('attemptedAt',0)<7*86400:continue
        jobs.append((attempts.get(url,{}).get('attemptedAt',0),url,source,p))
    if not jobs:return
    _,url,source,p=min(jobs,key=lambda j:(j[0],j[1]))
    result={'attemptedAt':now,'source':source,'scope':'probe only; discipline and source layout require verification'}
    try:
        with urllib.request.urlopen(source,timeout=8) as response:
            final=PROFILE.fullmatch(response.geturl())
            if not final or final[1].lower()!=PROFILE.fullmatch(source)[1].lower():raise ValueError('ATP redirected identity')
            body=response.read(2000001)
        if len(body)>2000000:raise ValueError('ATP oversized response')
        result.update(status='parsed_unpublished',observed=E['parse_atp_overview'](body,p))
    except urllib.error.HTTPError as e:
        result.update(status='http_error',httpStatus=e.code)
        if e.code in (403,429):
            delay=86400 if e.code==403 else 3600
            value=e.headers.get('Retry-After','')
            try:delay=max(delay,int(value) if value.isdigit() else parsedate_to_datetime(value).timestamp()-now)
            except (ValueError,TypeError,OverflowError):pass
            state['retryAfter']=now+delay
    except (OSError,ValueError) as e:
        result['status']='parse_or_transport_error'
    attempts[url]=result
    E['save'](data)
    print(json.dumps({'source':'ATP','probeOnly':True,'url':url,'status':result['status']}),flush=True)

if __name__=='__main__':main()
