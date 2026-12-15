"""V32: isolated rebuild and verification of explicitly approved complete snapshots.
Never writes to dist, never fetches providers, never publishes.
"""
import argparse,datetime as dt,gzip,hashlib,importlib.util,json,pathlib,shutil,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
KEYS=('men-singles','women-singles','men-doubles','women-doubles')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def date_ok(s):
    try:return dt.date.fromisoformat(s).isoformat()==s
    except (TypeError,ValueError):return False
def rank_ok(n):return type(n) is int and 0<n<=9007199254740991
def check(condition,message):
    if not condition:raise ValueError(message)
def unpack(doc):
    pubs={}
    for p in doc['publications']:
        check(len(p)>=3 and date_ok(p[0]) and p[0] not in pubs,'Invalid or duplicate publication')
        pubs[p[0]]={'meta':p,'ranks':{}}
    dates=[p[0] for p in doc['publications']]
    for url,rows in doc['players'].items():
        for i,r in rows:
            check(type(i) is int and 0<=i<len(dates) and rank_ok(r),'Invalid archived rank')
            target=pubs[dates[i]]['ranks']
            check(url not in target,'Duplicate rank reference')
            target[url]=r
    return pubs
def metrics(doc):
    expected={d for d in doc['expected'] if date_ok(d) and d<=doc['today']}
    pubs=unpack(doc)
    complete=sum(d in pubs and pubs[d]['meta'][2] is True for d in expected)
    return {'asOf':doc['today'],'expected':len(expected),'complete':complete,
            'coveragePct':100*complete/len(expected) if expected else None,
            'neededFor90':max(0,(9*len(expected)+9)//10-complete) if expected and doc.get('calendarVerified') is True else None}
def verify_rebuild(before,after,approved):
    old,new=unpack(before),unpack(after)
    check(set(old).issubset(new),'Existing publication lost')
    check(set(new)-set(old)==set(approved),'Unexpected publication changes')
    check(before['expected']==after['expected'] and before['calendarVerified']==after['calendarVerified'],'Calendar changed')
    for d,p in old.items():check(p==new[d],'Existing publication or ranks changed: '+d)
    for d,s in approved.items():
        check(new[d]['meta'][2] is True,'New publication not complete: '+d)
        check(new[d]['meta'][1]==s['source'],'New publication source mismatch: '+d)
        check(new[d]['ranks']=={u:r['rank'] for u,r in s['players'].items()},'New publication ranks mismatch: '+d)
    return {'before':metrics(before),'preview':metrics(after),'approvedDates':sorted(approved),'preservedPublications':len(old)}
def preview(root,stage_dir,approval,output):
    root=root.resolve();dist=root/'dist';stage_dir=stage_dir.resolve();output=output.resolve()
    check(output!=dist and dist not in output.parents and output!=stage_dir and stage_dir not in output.parents,'Output must be outside dist and staging')
    check(not output.exists(),'Output already exists')
    check(approval.get('approved') is True and isinstance(approval.get('reviewer'),str) and approval['reviewer'].strip(),'Explicit reviewer approval required')
    check(set(approval.get('baseline',{}))==set(KEYS),'All four baseline hashes required')
    originals={k:dist/'rank-chart-history'/(k+'.json.gz') for k in KEYS}
    for k,p in originals.items():check(sha(p)==approval['baseline'][k],'Baseline changed: '+k)
    calendar=dist/'daily/rankings/index.json'
    check(sha(calendar)==approval.get('calendarSha256'),'Calendar changed')
    before={k:read(p) for k,p in originals.items()}
    approved={k:{} for k in KEYS};files=[];seen=set()
    entries=approval.get('candidates')
    check(isinstance(entries,list) and entries,'No approved candidates; nothing to preview')
    # Detect even original snapshots omitted by the compact builder.
    original_dates=set()
    source_dirs=['daily/rankings','official-ranking-history']
    for sub in source_dirs:
        for p in (dist/sub).glob('*.json.gz'):
            s=read(p);original_dates.add((s.get('gender','')+'-'+s.get('discipline',''),s.get('date')))
    for e in entries:
        name=e.get('file','')
        check(isinstance(name,str) and pathlib.Path(name).name==name and name.endswith('.json.gz') and name not in seen,'Invalid/duplicate candidate filename')
        seen.add(name);p=stage_dir/name
        check(p.is_file() and not p.is_symlink() and sha(p)==e.get('sha256'),'Candidate checksum mismatch: '+name)
        s=read(p);k=s.get('gender','')+'-'+s.get('discipline','');d=s.get('date')
        check(k in KEYS and date_ok(d) and d.startswith('2024-'),'Invalid candidate scope')
        check(before[k].get('calendarVerified') is True and d in before[k]['expected'] and d<=before[k]['today'],'Candidate outside verified calendar')
        check((k,d) not in original_dates and d not in unpack(before[k]) and d not in approved[k],'Existing or duplicate publication: '+d)
        evidence=s.get('recoveryEvidence') or {}
        check(s.get('complete') is True and s.get('positiveOnly') is False and evidence.get('fullListEvidence') and evidence.get('license'),'Incomplete or unreviewed candidate: '+name)
        check(e.get('category')==k and e.get('date')==d and e.get('sourceReviewed') is True,'Approval scope mismatch')
        if k.endswith('doubles'):check(evidence.get('rankingScope')=='individual' and evidence.get('rankingScopeEvidence'),'Unreviewed doubles scope')
        check(isinstance(s.get('players'),dict) and s['players'] and all(isinstance(row,dict) and rank_ok(row.get('rank')) for row in s['players'].values()),'Invalid candidate ranks')
        approved[k][d]=s;files.append((p,k,d))
    # Rebuild using the actual production builder but with its data root redirected.
    with tempfile.TemporaryDirectory(prefix='rallybook-recovery-') as tmp:
        sandbox=pathlib.Path(tmp)/'dist'
        for sub in source_dirs:shutil.copytree(dist/sub,sandbox/sub)
        for p,k,d in files:shutil.copy2(p,sandbox/'official-ranking-history'/('review-'+k+'-'+d+'.json.gz'))
        spec=importlib.util.spec_from_file_location('rank_builder',root/'scripts/build-rank-chart-history.py')
        builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder);builder.D=sandbox;builder.build()
        reports={k:verify_rebuild(before[k],read(sandbox/'rank-chart-history'/(k+'.json.gz')),approved[k]) for k in KEYS}
        # Abort on concurrent source changes; preview must describe the same baselines.
        for k,p in originals.items():check(sha(p)==approval['baseline'][k],'Baseline changed during preview: '+k)
        check(sha(calendar)==approval['calendarSha256'],'Calendar changed during preview')
        for p,_,_ in files:check(sha(p)==next(e['sha256'] for e in entries if e['file']==p.name),'Candidate changed during preview')
        output.mkdir(parents=True,exist_ok=False)
        for sub in ('backup','preview','approved-candidates'):(output/sub).mkdir()
        for k,p in originals.items():
            shutil.copy2(p,output/'backup'/p.name);shutil.copy2(sandbox/'rank-chart-history'/p.name,output/'preview'/p.name)
        shutil.copy2(calendar,output/'backup'/'calendar.json')
        for p,_,_ in files:shutil.copy2(p,output/'approved-candidates'/p.name)
        (output/'approval.json').write_text(json.dumps(approval,indent=2,ensure_ascii=False))
        report={'published':False,'reviewer':approval['reviewer'],'categories':reports,'backupSha256':{p.name:sha(p) for p in (output/'backup').iterdir()},'previewSha256':{p.name:sha(p) for p in (output/'preview').iterdir()}}
        (output/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
    return report
def self_test():
    a={'today':'2024-01-31','calendarVerified':True,'expected':['2024-01-01','2024-01-08'],'publications':[['2024-01-08','https://example.test/old',True]],'players':{'p':[[0,10]]}}
    b={**a,'publications':[['2024-01-01','https://example.test/new',True],*a['publications']],'players':{'p':[[0,20],[1,10]]}}
    s={'source':'https://example.test/new','players':{'p':{'rank':20}}}
    r=verify_rebuild(a,b,{'2024-01-01':s});assert r['before']['coveragePct']==50 and r['preview']['coveragePct']==100
    for bad in [{**b,'players':{'p':[[0,20],[1,11]]}},{**b,'expected':['2024-01-08']},{**b,'publications':b['publications'][:1],'players':{'p':[[0,20]]}}]:
        try:verify_rebuild(a,bad,{'2024-01-01':s});raise AssertionError('Changed baseline accepted')
        except ValueError:pass
    try:verify_rebuild(a,b,{});raise AssertionError('Unapproved date accepted')
    except ValueError:pass
    # End-to-end fixture with the production builder and four separate archives.
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp);dist=root/'dist';staging=root/'stage'
        for sub in ('daily/rankings','official-ranking-history','rank-chart-history'):(dist/sub).mkdir(parents=True)
        (root/'scripts').mkdir();staging.mkdir()
        shutil.copy2(ROOT/'scripts/build-rank-chart-history.py',root/'scripts/build-rank-chart-history.py')
        cal={'publications':{k:['2024-01-01','2024-01-08'] for k in KEYS},'sources':[{'sha256':'fixture','url':'https://example.test/'+('atp-men' if k.startswith('men') else 'wta-women')+'?t='+k.split('-')[1]} for k in KEYS]}
        calendar=dist/'daily/rankings/index.json';calendar.write_text(json.dumps(cal))
        def write(p,obj):p.write_bytes(gzip.compress(json.dumps(obj).encode(),mtime=0))
        for k in KEYS:
            gender,discipline=k.split('-')
            snap={'gender':gender,'discipline':discipline,'date':'2024-01-08','source':'https://example.test/old','provider':'fixture','complete':True,'players':{'https://www.tennisexplorer.com/player/example/':{'rank':10}}}
            write(dist/'daily/rankings'/(k+'.json.gz'),snap)
        spec=importlib.util.spec_from_file_location('fixture_builder',root/'scripts/build-rank-chart-history.py')
        builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder);builder.D=dist;builder.build()
        baseline={k:sha(dist/'rank-chart-history'/(k+'.json.gz')) for k in KEYS}
        candidate={'gender':'women','discipline':'doubles','date':'2024-01-01','source':'https://example.test/new','provider':'fixture','complete':True,'positiveOnly':False,'players':{'https://www.tennisexplorer.com/player/example/':{'rank':20}},'recoveryEvidence':{'license':'fixture','fullListEvidence':'https://example.test/list','rankingScope':'individual','rankingScopeEvidence':'https://example.test/scope'}}
        staged=staging/'candidate.json.gz';write(staged,candidate)
        approval={'approved':True,'reviewer':'fixture','baseline':baseline,'calendarSha256':sha(calendar),'candidates':[{'file':staged.name,'sha256':sha(staged),'category':'women-doubles','date':candidate['date'],'sourceReviewed':True}]}
        output=root/'output';result=preview(root,staging,approval,output)
        assert result['published'] is False and result['categories']['women-doubles']['preview']['coveragePct']==100
        assert result['categories']['men-singles']['preview']['coveragePct']==50
        assert all(sha(dist/'rank-chart-history'/(k+'.json.gz'))==baseline[k] for k in KEYS)
        assert len(list((output/'backup').glob('*.json.gz')))==4
        assert len(list((output/'preview').glob('*.json.gz')))==4
        try:preview(root,staging,approval,output);raise AssertionError('Overwrite allowed')
        except ValueError:pass
        write(staged,{**candidate,'complete':False,'positiveOnly':True})
        try:preview(root,staging,approval,root/'bad-hash');raise AssertionError('Changed hash accepted')
        except ValueError:pass
        approval['candidates'][0]['sha256']=sha(staged)
        try:preview(root,staging,approval,root/'bad-partial');raise AssertionError('Partial snapshot accepted')
        except ValueError:pass
        assert not (root/'bad-partial').exists()
    print('PASS V32 isolated rebuild comparison, rank preservation, calendar gate and approval-only dates; actual builder fixture')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--self-test',action='store_true');p.add_argument('--stage-dir',type=pathlib.Path);p.add_argument('--approval',type=pathlib.Path);p.add_argument('--output',type=pathlib.Path)
    a=p.parse_args()
    if a.self_test:self_test();return
    if not all([a.stage_dir,a.approval,a.output]):p.error('stage-dir, approval and output are required')
    print(json.dumps(preview(ROOT,a.stage_dir,json.loads(a.approval.read_text()),a.output),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
