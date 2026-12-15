"""V36: run the reviewed source-to-preview pipeline for multiple categories.
No provider calls or production writes. Explicit approval is required for preview.
"""
import argparse,importlib.util,json,pathlib,tempfile,shutil
ROOT=pathlib.Path(__file__).resolve().parents[1]
def module(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
V35=module('completeness_v35','verify-ranking-completeness-v35.py')
V28=module('importer_v28','import-atp-ranking-v28.py')
V32=module('preview_v32','preview-ranking-recovery-v32.py')
V33=module('audit_v33','audit-ranking-source-v33.py')
KEYS=V32.KEYS
def check(ok,msg):
    if not ok:raise ValueError(msg)
def baseline(root):
    d=root/'dist'
    return {'baseline':{k:V32.sha(d/'rank-chart-history'/(k+'.json.gz')) for k in KEYS},
            'calendarSha256':V32.sha(d/'daily/rankings/index.json')}
def prepare(root,batch,base_dir,output):
    root=root.resolve();output=output.resolve();dist=root/'dist'
    check(output!=dist and dist not in output.parents and not output.exists(),'New output outside dist required')
    sources=batch.get('sources');check(isinstance(sources,list) and 0<len(sources)<=4,'One to four category sources required')
    keys=[s.get('category') for s in sources];check(len(set(keys))==len(keys) and all(k in KEYS for k in keys),'Invalid or duplicate category')
    start=baseline(root)
    archives={k:V32.read(dist/'rank-chart-history'/(k+'.json.gz')) for k in KEYS}
    reports={};entries=[]
    with tempfile.TemporaryDirectory(prefix='rallybook-v36-') as tmp:
        work=pathlib.Path(tmp);staging=work/'candidates';staging.mkdir()
        for s in sources:
            k=s['category'];provider=s['provider']
            paths={field:(base_dir/s[field]).resolve() for field in ('rankings','reference','registry','review')}
            # Review immutable working copies, not inputs that may change mid-run.
            input_hashes={field:V32.sha(p) for field,p in paths.items()}
            input_dir=work/('inputs-'+k);input_dir.mkdir()
            local={}
            for field,p in paths.items():
                local[field]=input_dir/(field+('.json' if field=='review' else '.csv'))
                shutil.copy2(p,local[field])
                check(V32.sha(local[field])==input_hashes[field],'Source changed during copy: '+k)
            review=json.loads(local['review'].read_text(encoding='utf-8'))
            audit=V33.audit(archives[k],k,local['rankings'])
            result=V35.verify(archives,k,provider,local['rankings'],local['reference'],local['registry'],review)
            reports[k]={'sourceAudit':audit,'review':result,'inputSha256':input_hashes,'stagedComplete':0,'status':'no_complete_dates'}
            check(all(V32.sha(p)==input_hashes[field] for field,p in paths.items()),'Source changed during review: '+k)
            if not result['approvedPublications']:continue
            if result['identity']['invalidOrDuplicateRankingRows'] or audit['invalidDateRows'] or audit['datesWithRowErrors']:
                reports[k]['status']='blocked_source_errors';continue
            review_dir=work/k;V35.export(result,review,review_dir)
            manifest=json.loads((review_dir/'manifest.json').read_text())
            rows,snapshots=V28.build_plan(archives[k],local['rankings'],review_dir/'crosswalk.csv',manifest,category=k)
            complete=[x for x in snapshots if x['complete'] is True and x['positiveOnly'] is False]
            check({x['date'] for x in complete}==set(result['approvedPublications']),'V35/importer date mismatch')
            for candidate in complete:
                candidate['recoveryEvidence']['v35Review']=manifest['v35Review']
                candidate['recoveryEvidence']['expectedRows']=len(candidate['players'])
            for file,snapshot in zip(V28.stage(complete,staging),complete):
                entries.append({'file':file['file'],'sha256':file['sha256'],'category':k,'date':snapshot['date'],'sourceReviewed':True})
            reports[k].update({'stagedComplete':len(complete),'status':'ready_for_explicit_approval','importSummary':V28.review_summary(archives[k],rows,complete,k)})
        check(baseline(root)==start,'Archive or calendar changed during preparation')
        summary={'published':False,'preparedCandidates':len(entries),'categories':{k:V32.metrics(a) for k,a in archives.items()},'reports':reports}
        approval={'approved':False,'reviewer':'',**start,'candidates':entries}
        output.mkdir(parents=True,exist_ok=False)
        shutil.copytree(staging,output/'candidates')
        for k in keys:
            if (work/k).exists():shutil.copytree(work/k,output/k)
        (output/'report.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
        (output/'approval-template.json').write_text(json.dumps(approval,indent=2,ensure_ascii=False),encoding='utf-8')
    return {'preparedCandidates':len(entries),'published':False,'output':str(output),'categoryStatus':{k:r['status'] for k,r in reports.items()}}
def run_preview(root,prepared,approval_file,output):
    template=json.loads((prepared/'approval-template.json').read_text())
    approval=json.loads(approval_file.read_text())
    check(approval.get('approved') is True and isinstance(approval.get('reviewer'),str) and approval['reviewer'].strip(),'Explicit approval required')
    check(approval.get('baseline')==template['baseline'] and approval.get('calendarSha256')==template['calendarSha256'],'Approval baseline differs from prepared batch')
    allowed={x['file']:x for x in template['candidates']}
    selected=approval.get('candidates')
    check(isinstance(selected,list) and selected and all(allowed.get(x.get('file'))==x for x in selected),'Only unchanged prepared candidates can be approved')
    return V32.preview(root,prepared/'candidates',approval,output)
def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp);dist=root/'dist'
        for sub in ('daily/rankings','official-ranking-history','rank-chart-history'):(dist/sub).mkdir(parents=True)
        (root/'scripts').mkdir();shutil.copy2(ROOT/'scripts/build-rank-chart-history.py',root/'scripts/build-rank-chart-history.py')
        import gzip
        u='https://www.tennisexplorer.com/player/example/'
        cal={'publications':{k:['2024-01-01','2024-01-08'] for k in KEYS},'sources':[{'sha256':'fixture','url':'https://example.test/'+('atp-men' if k.startswith('men') else 'wta-women')+'?t='+k.split('-')[1]} for k in KEYS]}
        (dist/'daily/rankings/index.json').write_text(json.dumps(cal))
        for k in KEYS:
            gender,discipline=k.split('-')
            snap={'gender':gender,'discipline':discipline,'date':'2024-01-08','source':'https://example.test/old','provider':'fixture','complete':True,'players':{(u if gender=='women' else u.replace('example/','example-men/')):{'rank':10}}}
            (dist/'daily/rankings'/(k+'.json.gz')).write_bytes(gzip.compress(json.dumps(snap).encode()))
        builder=module('builder_fixture','build-rank-chart-history.py');builder.D=dist;builder.build()
        original=baseline(root)
        ranking=root/'source.csv';reference=root/'reference.csv';registry=root/'registry.csv'
        ranking.write_text('ranking_date,rank,player_id,points\n20240101,20,1,100\n')
        reference.write_text('ranking_date,rank,player_id,points\n2024-01-01,20,1,100\n')
        registry.write_text('provider,category,player_id,player_url,evidence,reviewer,status\np,women-doubles,1,'+u+',https://example.test/id,fixture,approved\n')
        review={'provider':'p','category':'women-doubles','reuseReviewed':True,'referenceRightsReviewed':True,'referenceIndependentlyReviewed':True,'source':'https://example.test/source','referenceSource':'https://example.test/original','license':'fixture','attribution':'fixture','reviewer':'fixture','rankingScope':'individual','rankingScopeReviewed':True,'rankingScopeEvidence':'https://example.test/scope','rankingSha256':V32.sha(ranking),'referenceSha256':V32.sha(reference),'registrySha256':V32.sha(registry),'publications':{'2024-01-01':{'fullListReviewed':True,'expectedRows':1,'evidence':'https://example.test/list'}}}
        (root/'review.json').write_text(json.dumps(review))
        batch={'sources':[{'category':'women-doubles','provider':'p','rankings':ranking.name,'reference':reference.name,'registry':registry.name,'review':'review.json'}]}
        prepared=root/'prepared';result=prepare(root,batch,root,prepared)
        assert result['preparedCandidates']==1 and baseline(root)==original
        template=prepared/'approval-template.json'
        try:run_preview(root,prepared,template,root/'unapproved');raise AssertionError('Unapproved preview accepted')
        except ValueError:pass
        approval=json.loads(template.read_text());approval.update({'approved':True,'reviewer':'fixture'})
        af=root/'approved.json';af.write_text(json.dumps(approval))
        tampered={**approval,'candidates':[{**approval['candidates'][0],'sha256':'bad'}]}
        tf=root/'tampered.json';tf.write_text(json.dumps(tampered))
        try:run_preview(root,prepared,tf,root/'tampered');raise AssertionError('Changed prepared candidate accepted')
        except ValueError:pass
        assert not (root/'tampered').exists()
        preview=run_preview(root,prepared,af,root/'preview')
        assert preview['categories']['women-doubles']['preview']['coveragePct']==100 and preview['categories']['men-singles']['preview']['coveragePct']==50
        assert baseline(root)==original and preview['published'] is False
        reference.write_text('ranking_date,rank,player_id,points\n2024-01-01,21,1,100\n')
        review['referenceSha256']=V32.sha(reference);(root/'review.json').write_text(json.dumps(review))
        blocked=prepare(root,batch,root,root/'mismatch')
        assert blocked['preparedCandidates']==0
    print('PASS V36 full source-to-preview pipeline, explicit approval, mismatch rejection and original archive preservation')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--self-test',action='store_true')
    sub=p.add_subparsers(dest='command')
    a=sub.add_parser('prepare');a.add_argument('--batch',required=True,type=pathlib.Path);a.add_argument('--output',required=True,type=pathlib.Path)
    b=sub.add_parser('preview');b.add_argument('--prepared',required=True,type=pathlib.Path);b.add_argument('--approval',required=True,type=pathlib.Path);b.add_argument('--output',required=True,type=pathlib.Path)
    args=p.parse_args()
    if args.self_test:self_test();return
    if args.command=='prepare':result=prepare(ROOT,json.loads(args.batch.read_text()),args.batch.resolve().parent,args.output)
    elif args.command=='preview':result=run_preview(ROOT,args.prepared,args.approval,args.output)
    else:p.error('prepare or preview required')
    print(json.dumps(result,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
