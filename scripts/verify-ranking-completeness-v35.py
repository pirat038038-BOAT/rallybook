"""V35: compare a recovery CSV with a separately reviewed original full-list CSV.
Exact category/date/player-ID/rank comparison. No network or production writes.
"""
import argparse,csv,gzip,hashlib,importlib.util,json,pathlib,re,tempfile
from collections import defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
def module(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
I=module('identity_v34','review-ranking-identities-v34.py')
def check(ok,message):
    if not ok:raise ValueError(message)
def read_rankings(file,category,wanted):
    gender,discipline=category.split('-');rows=defaultdict(dict);errors=defaultdict(int)
    with file.open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f);fields=r.fieldnames or []
        check(set(('ranking_date','rank','player_id','points')).issubset(fields) and len(fields)==len(set(fields)),'Invalid CSV headers')
        check(not any(re.search(r'(^|_)(team|pair|partner|player2|player_2|player1|player_1)(_|$)',k.strip().lower()) for k in fields),'Team/pair rows not accepted')
        for row in r:
            d=I.valid_date(row.get('ranking_date'))
            check(d is not None,'Invalid publication date')
            if d not in wanted:continue
            i=row.get('player_id');rank=row.get('rank')
            if None in row or not I.positive(i) or not I.positive(rank) or row.get('gender') not in (None,gender) or row.get('discipline') not in (None,discipline) or row.get('ranking_scope') not in (None,'individual') or i in rows[d]:
                errors[d]+=1;continue
            rows[d][i]=int(rank)
    return rows,errors
def verify(archives,category,provider,ranking,reference,registry,review):
    check(category in I.KEYS and review.get('category')==category and review.get('provider')==provider,'Review scope mismatch')
    check(review.get('reuseReviewed') is True and review.get('referenceRightsReviewed') is True and I.https(review.get('source','')) and I.https(review.get('referenceSource','')) and isinstance(review.get('license'),str) and review['license'].strip() and isinstance(review.get('attribution'),str) and review['attribution'].strip() and isinstance(review.get('reviewer'),str) and review['reviewer'].strip(),'Explicit source and rights review required')
    check(review.get('referenceIndependentlyReviewed') is True,'Independent original list review required')
    hashes={'rankingSha256':I.digest(ranking),'referenceSha256':I.digest(reference),'registrySha256':I.digest(registry)}
    check(all(review.get(k)==v for k,v in hashes.items()),'Input checksum mismatch')
    check(ranking.resolve()!=reference.resolve() and hashes['rankingSha256']!=hashes['referenceSha256'],'Reference must be a separately prepared file')
    if category.endswith('doubles'):
        check(review.get('rankingScope')=='individual' and review.get('rankingScopeReviewed') is True and I.https(review.get('rankingScopeEvidence','')),'Individual doubles review required')
    a=archives[category];check(a.get('calendarVerified') is True,'Unverified calendar')
    wanted={d for d in a['expected'] if I.valid_date(d)==d and d.startswith('2024-') and d<=a['today']}-{p[0] for p in a['publications']}
    source,se=read_rankings(ranking,category,wanted);ref,re=read_rankings(reference,category,wanted)
    identity=I.review(archives,category,provider,ranking,registry)
    mapped={r['player_id'] for r in identity['crosswalk']}
    reports=[];approved={}
    for d in sorted(wanted):
        s=source[d];r=ref[d];missing=set(r)-set(s);extra=set(s)-set(r)
        mismatch={i for i in set(s)&set(r) if s[i]!=r[i]};unmapped=set(s)-mapped
        e=review.get('publications',{}).get(d,{})
        reviewed=e.get('fullListReviewed') is True and I.https(e.get('evidence','')) and type(e.get('expectedRows')) is int and e['expectedRows']>0 and e['expectedRows']==len(r)
        status='row_errors' if se[d] or re[d] else 'source_missing' if not s else 'reference_missing' if not r else 'reference_not_reviewed' if not reviewed else 'list_mismatch' if missing or extra or mismatch else 'identity_unresolved' if unmapped else 'review_complete'
        reports.append({'date':d,'status':status,'sourceRows':len(s),'referenceRows':len(r),'sourceErrors':se[d],'referenceErrors':re[d],'missingIds':sorted(missing,key=int),'extraIds':sorted(extra,key=int),'rankMismatchIds':sorted(mismatch,key=int),'unmappedIds':sorted(unmapped,key=int)})
        if status=='review_complete':approved[d]={'fullListReviewed':True,'expectedRows':len(r),'evidence':e['evidence']}
    return {'category':category,'provider':provider,'asOf':a['today'],'hashes':hashes,'gapDates':len(wanted),'reviewCompleteDates':len(approved),'rows':reports,'approvedPublications':approved,'identity':identity,'importedPublications':0}
def export(result,review,dest):
    dest=dest.resolve();dist=(ROOT/'dist').resolve()
    check(dest!=dist and dist not in dest.parents and not dest.exists(),'New review output outside dist required')
    check(result['approvedPublications'] and result['identity']['invalidOrDuplicateRankingRows']==0,'No reviewed complete dates or source row errors remain')
    dest.mkdir(parents=True,exist_ok=False)
    mapping=I.export_crosswalk(result['identity'],dest/'crosswalk.csv')
    manifest={k:review[k] for k in ('category','source','license','attribution','reuseReviewed')}
    for k in ('rankingScope','rankingScopeReviewed','rankingScopeEvidence'):
        if k in review:manifest[k]=review[k]
    manifest.update({'rankingSha256':result['hashes']['rankingSha256'],'mappingSha256':mapping['sha256'],'publications':result['approvedPublications'],'v35Review':{'provider':result['provider'],'reviewer':review['reviewer'],'referenceSource':review['referenceSource'],'referenceSha256':result['hashes']['referenceSha256'],'registrySha256':result['hashes']['registrySha256']}})
    (dest/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding='utf-8')
    (dest/'report.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    return str(dest)
def self_test():
    base={'today':'2026-12-14','calendarVerified':True,'expected':['2024-01-01','2024-01-08','2024-01-15'],'publications':[],'players':{}}
    archives={k:{**base,'players':{}} for k in I.KEYS}
    u='https://www.tennisexplorer.com/player/example/'
    archives['women-singles']['players']={u:[]}
    with tempfile.TemporaryDirectory() as tmp:
        p=pathlib.Path(tmp);s=p/'source.csv';r=p/'reference.csv';m=p/'registry.csv'
        s.write_text('ranking_date,rank,player_id,points\n20240101,10,1,100\n20240108,9,1,100\n20240115,5,2,100\n')
        r.write_text('ranking_date,rank,player_id,points\n2024-01-01,10,1,100\n2024-01-08,8,1,100\n2024-01-15,5,2,100\n')
        m.write_text('provider,category,player_id,player_url,evidence,reviewer,status\np,women-doubles,1,'+u+',https://example.test/id,fixture,approved\n')
        review={'provider':'p','category':'women-doubles','reuseReviewed':True,'referenceRightsReviewed':True,'referenceIndependentlyReviewed':True,'source':'https://example.test/source','referenceSource':'https://example.test/original','license':'fixture','attribution':'fixture','reviewer':'fixture','rankingScope':'individual','rankingScopeReviewed':True,'rankingScopeEvidence':'https://example.test/scope','rankingSha256':I.digest(s),'referenceSha256':I.digest(r),'registrySha256':I.digest(m),'publications':{d:{'fullListReviewed':True,'expectedRows':1,'evidence':'https://example.test/list'} for d in base['expected']}}
        out=verify(archives,'women-doubles','p',s,r,m,review)
        assert [x['status'] for x in out['rows']]==['review_complete','list_mismatch','identity_unresolved']
        assert out['rows'][1]['rankMismatchIds']==['1'] and out['reviewCompleteDates']==1
        dest=p/'review';export(out,review,dest)
        manifest=json.loads((dest/'manifest.json').read_text())
        assert list(manifest['publications'])==['2024-01-01']
        # Verify compatibility with the existing importer; other dates remain partial or unresolved.
        importer=module('importer_v28','import-atp-ranking-v28.py')
        rows,snaps=importer.build_plan(archives['women-doubles'],s,dest/'crosswalk.csv',manifest,category='women-doubles')
        assert sum(x['complete'] for x in snaps)==1 and snaps[0]['date']=='2024-01-01'
        try:verify(archives,'women-doubles','p',s,s,m,{**review,'referenceSha256':I.digest(s)});raise AssertionError('Self comparison accepted')
        except ValueError:pass
        try:verify(archives,'women-doubles','p',s,r,m,{**review,'referenceIndependentlyReviewed':False});raise AssertionError('Unreviewed reference accepted')
        except ValueError:pass
    print('PASS V35 independent-list comparison, exact rank and identity gates, compatible manifest export')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--self-test',action='store_true');p.add_argument('--category',choices=I.KEYS);p.add_argument('--provider');p.add_argument('--rankings',type=pathlib.Path);p.add_argument('--reference',type=pathlib.Path);p.add_argument('--registry',type=pathlib.Path);p.add_argument('--review',type=pathlib.Path);p.add_argument('--output',type=pathlib.Path)
    a=p.parse_args()
    if a.self_test:self_test();return
    if not all([a.category,a.provider,a.rankings,a.reference,a.registry,a.review]):p.error('category, provider, rankings, reference, registry and review required')
    review=json.loads(a.review.read_text());result=verify(I.load_archives(),a.category,a.provider,a.rankings,a.reference,a.registry,review)
    if a.output:result['output']=export(result,review,a.output)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
