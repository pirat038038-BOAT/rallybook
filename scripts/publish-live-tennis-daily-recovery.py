"""Publish only the LiveTennisAPI Daily sidecar while retaining the active tennis source proof."""
import base64,gzip,hashlib,json,os,pathlib,re,runpy,subprocess,datetime as dt
from zoneinfo import ZoneInfo
P=runpy.run_path(str(pathlib.Path(__file__).with_name('publish-github-data.py')))
ROOT=P['ROOT'];TZ=ZoneInfo('Asia/Bangkok');PREFIX='live-tennis-daily/tennis/'

def digest(raw):return hashlib.sha256(raw).hexdigest()

def recover():
    if os.environ.get('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook' or os.environ.get('GITHUB_REF')!='refs/heads/main':
        raise SystemExit('Authorized main runner only')
    now=dt.datetime.now(TZ);day=now.date().isoformat()
    rel=pathlib.Path('dist')/PREFIX/(day+'.json.gz')
    if not rel.is_file():
        print('No current LiveTennisAPI Daily sidecar; nothing to publish')
        return {'published':False,'reason':'missing_sidecar'}
    raw=rel.read_bytes()
    doc=json.loads(gzip.decompress(raw))
    if not valid_sidecar(doc,day,now):raise RuntimeError('LiveTennisAPI sidecar is invalid or older than 70 minutes')
    matches=doc['matches']
    status=P['request']('/api/updates/status');manifest=P['request']('/api/updates/manifest')
    proof=status.get('proof') if isinstance(status,dict) else None
    revision=status.get('revision')
    if not revision or manifest.get('revision')!=revision or not isinstance(proof,dict) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(proof.get('verifiedThrough',''))) or not proof.get('sourceUpdatedAt'):
        raise RuntimeError('No consistent previously verified tennis snapshot to retain')
    old=manifest.get('files',{});fixture=old.get('daily/index.json',{}).get('sha256')
    if not re.fullmatch(r'[a-f0-9]{64}',str(fixture)):raise RuntimeError('No verified tennis fixture index to retain')
    P['verify_asset']('daily/index.json',fixture,revision)
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    reader=subprocess.check_output(['git','show',commit+':dist/daily.js'],cwd=ROOT)
    assets={'daily.js':reader,PREFIX+day+'.json.gz':raw}
    changed={p:b for p,b in assets.items() if old.get(p,{}).get('sha256')!=digest(b)}
    if changed:
        start=P['request']('/api/updates/start',{'parent':revision,'commit':commit},True);new=start['revision']
        items=sorted(changed.items())
        for i,(p,b) in enumerate(items):
            P['request']('/api/updates/batch',{'revision':new,'index':i,'files':[{'path':p,'sha256':digest(b),'base64':base64.b64encode(b).decode()}]},True)
        active=P['request']('/api/updates/activate',{'revision':new,'batches':len(items),'fileCount':len(items),'proof':proof},True)
        revision=active['revision']
    for p,b in assets.items():P['verify_asset'](p,digest(b),revision)
    P['verify_asset']('daily/index.json',fixture,revision)
    final=P['request']('/api/updates/status')
    if final.get('revision')!=revision or final.get('proof')!=proof:raise RuntimeError('Sidecar publication changed the retained tennis source proof')
    return {'published':True,'date':day,'matches':len(matches),'changedAssets':sorted(changed),'retainedSourceProof':proof,'freshProviderData':True}

def valid_sidecar(doc,day,now):
    try:checked=dt.datetime.fromisoformat(str(doc.get('checkedAt','')).replace('Z','+00:00'))
    except ValueError:return False
    if doc.get('provider')!='LiveTennisAPI' or doc.get('sport')!='tennis' or doc.get('date')!=day or checked.tzinfo is None:return False
    age=(now.astimezone(dt.timezone.utc)-checked.astimezone(dt.timezone.utc)).total_seconds()
    rows=doc.get('matches')
    return 0<=age<=4200 and isinstance(rows,list) and all(isinstance(m,dict) and m.get('provider')=='LiveTennisAPI' and str(m.get('id','')).startswith('lta-tennis-') and m.get('date')==day for m in rows)

def self_test():
    now=dt.datetime(2026,12,17,1,tzinfo=dt.timezone.utc)
    good={'sport':'tennis','provider':'LiveTennisAPI','date':'2026-12-17','checkedAt':'2026-12-17T01:00:00+00:00','matches':[{'id':'lta-tennis-1','date':'2026-12-17','provider':'LiveTennisAPI'}]}
    assert valid_sidecar(good,'2026-12-17',now)
    assert not valid_sidecar({**good,'provider':'Other'},'2026-12-17',now)
    assert not valid_sidecar({**good,'checkedAt':'2026-12-16T23:00:00+00:00'},'2026-12-17',now)
    assert not valid_sidecar({**good,'matches':[{'id':'foreign-1','date':'2026-12-17','provider':'LiveTennisAPI'}]},'2026-12-17',now)
    print('PASS LiveTennisAPI sidecar freshness, identity and provider allowlist')

if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:self_test()
    else:print(json.dumps(recover(),ensure_ascii=False,indent=2))
