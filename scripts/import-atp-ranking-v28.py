"""V28–V31: import authorized ATP/WTA ranking CSV into reviewed snapshot staging.
No network requests, no guessing player identity, no changes to dist.
Input is a locally obtained ranking CSV and explicit evidence-backed crosswalk.
Only a separately reviewed full-publication manifest can authorize complete=True.
"""
import argparse,csv,datetime as dt,gzip,hashlib,json,pathlib,re,tempfile
from collections import defaultdict
from urllib.parse import urlparse
ROOT=pathlib.Path(__file__).resolve().parents[1]
CATEGORY='men-singles'
CATEGORIES=('men-singles','women-singles','men-doubles','women-doubles')
def valid_date(s):
    try:return dt.date.fromisoformat(s).isoformat()==s
    except (ValueError,TypeError):return False
def https(s):
    try:
        u=urlparse(s)
        return u.scheme=='https' and bool(u.hostname) and not u.username and not u.password
    except (ValueError,TypeError):return False
def player_url(s):
    return isinstance(s,str) and re.fullmatch(r'https://www\.tennisexplorer\.com/player/[a-zA-Z0-9_-]+/',s) is not None
def positive(s):
    return int(s) if isinstance(s,str) and re.fullmatch(r'[1-9][0-9]*',s) else None
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load_csv(p,columns,headerless=False,individual_doubles=False):
    with p.open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f,fieldnames=columns if headerless else None)
        if not set(columns).issubset(r.fieldnames or []):raise ValueError('Missing CSV columns in '+str(p))
        if len(r.fieldnames)!=len(set(r.fieldnames)):raise ValueError('Duplicate CSV column headers')
        if individual_doubles:
            # No pair/team IDs or partner fields in an individual ranking input.
            fields={str(k).strip().lower() for k in r.fieldnames or []}
            if any(re.search(r'(^|_)(team|pair|partner|player2|player_2|player1|player_1)(_|$)',k) for k in fields):
                raise ValueError('Team/pair columns not allowed for individual doubles rankings')
        yield from r
def build_plan(archive,ranking_file,mapping_file,manifest,headerless=False,category=CATEGORY):
    if category not in CATEGORIES:raise ValueError('Unsupported ranking category')
    gender,discipline=category.split('-')
    individual_doubles=discipline=='doubles'
    if manifest.get('category')!=category or not https(manifest.get('source','')) or not manifest.get('license') or not manifest.get('attribution') or manifest.get('reuseReviewed') is not True:
        raise ValueError('Source, license, attribution and reuse review required')
    if individual_doubles and (manifest.get('rankingScope')!='individual' or manifest.get('rankingScopeReviewed') is not True or not https(manifest.get('rankingScopeEvidence',''))):
        raise ValueError('Individual doubles ranking scope and reviewed evidence required')
    if individual_doubles and headerless:
        raise ValueError('Doubles import requires explicit CSV column headers')
    if manifest.get('rankingSha256')!=digest(ranking_file) or manifest.get('mappingSha256')!=digest(mapping_file):
        raise ValueError('Manifest checksum mismatch')
    if archive.get('calendarVerified') is not True:raise ValueError('Unverified archive calendar')
    expected={d for d in archive['expected'] if valid_date(d) and d.startswith('2024-') and d<=archive['today']}
    existing={p[0] for p in archive['publications']}
    wanted=expected-existing
    mapping={};urls=set()
    for row in load_csv(mapping_file,['player_id','player_url','evidence'],individual_doubles=individual_doubles):
        if None in row or row.get('gender') not in (None,gender) or row.get('discipline') not in (None,discipline):raise ValueError('Invalid identity mapping category or row shape')
        i=row['player_id'];u=row['player_url']
        if not positive(i) or not player_url(u) or not https(row['evidence']) or i in mapping or u in urls:raise ValueError('Invalid or duplicate reviewed identity mapping')
        mapping[i]=u;urls.add(u)
    records=defaultdict(dict);invalid=defaultdict(int);duplicates=defaultdict(int)
    for row in load_csv(ranking_file,['ranking_date','rank','player_id','points'],headerless,individual_doubles):
        raw=row['ranking_date'] or ''
        date=raw[:4]+'-'+raw[4:6]+'-'+raw[6:8] if re.fullmatch(r'\d{8}',raw) else raw
        if date not in wanted:continue
        if None in row or row.get('discipline') not in (None,discipline) or row.get('gender') not in (None,gender) or row.get('ranking_scope') not in (None,'individual'):
            invalid[date]+=1;continue
        i=row['player_id'];rank=positive(row['rank'])
        if not positive(i) or rank is None or rank>9007199254740991:invalid[date]+=1;continue
        if i in records[date]:duplicates[date]+=1;continue
        records[date][i]=rank
    results=[];snapshots=[]
    for date in sorted(wanted):
        rows=records[date];matched={mapping[i]:{'rank':r} for i,r in rows.items() if i in mapping}
        review=manifest.get('publications',{}).get(date,{})
        # A count in an external dataset is not proof that the original list is complete.
        # Require reviewer-confirmed original full list, expected count, evidence and all identities.
        full=(review.get('fullListReviewed') is True and https(review.get('evidence','')) and
              type(review.get('expectedRows')) is int and review['expectedRows']>0 and
              review['expectedRows']==len(rows)==len(matched) and not invalid[date] and not duplicates[date])
        state='blocked_invalid_rows' if invalid[date] or duplicates[date] else 'no_source_rows' if not rows else 'no_verified_identity' if not matched else 'review_complete' if full else 'positive_only'
        if state in ('review_complete','positive_only'):
            snapshots.append({'date':date,'gender':gender,'discipline':discipline,'provider':manifest['attribution'],'source':manifest['source'],'complete':full,'positiveOnly':not full,'players':matched,
                'recoveryEvidence':{'license':manifest['license'],'rankingSha256':manifest['rankingSha256'],'mappingSha256':manifest['mappingSha256'],'fullListEvidence':review.get('evidence') if full else None,'rankingScope':'individual','rankingScopeEvidence':manifest.get('rankingScopeEvidence') if individual_doubles else None}})
        results.append({'date':date,'state':state,'sourceRows':len(rows),'mapped':len(matched),'unmapped':len(rows)-len(matched),'unmappedIds':sorted((i for i in rows if i not in mapping),key=int),'invalid':invalid[date],'duplicates':duplicates[date]})
    return results,snapshots
def review_summary(archive,rows,snapshots,category):
    """Read-only readiness and identity queue; staged candidates are not recovered coverage."""
    expected={d for d in archive['expected'] if valid_date(d) and d<=archive['today']}
    publications=defaultdict(list)
    for p in archive['publications']:
        if p[0] in expected:publications[p[0]].append(p)
    complete=sum(len(v)==1 and v[0][2] is True for v in publications.values())
    complete_candidates=sum(s.get('complete') is True for s in snapshots)
    partial_candidates=sum(s.get('positiveOnly') is True for s in snapshots)
    counts=defaultdict(int);unresolved=defaultdict(list)
    for row in rows:
        counts[row['state']]+=1
        for i in row.get('unmappedIds',[]):unresolved[i].append(row['date'])
    queue=[{'player_id':i,'missingDates':len(dates),'firstDate':min(dates),'lastDate':max(dates),'dates':sorted(dates)} for i,dates in unresolved.items()]
    queue.sort(key=lambda x:(-x['missingDates'],int(x['player_id'])))
    needed=max(0,(9*len(expected)+9)//10-complete) if expected else None
    return {'category':category,'asOf':archive['today'],'expected':len(expected),'complete':complete,
            'coveragePct':100*complete/len(expected) if expected else None,
            'neededFor90':needed,'reviewCompleteCandidates':complete_candidates,'positiveOnlyCandidates':partial_candidates,
            'projectedCoverageIfAllCompleteCandidatesApproved':100*(complete+complete_candidates)/len(expected) if expected else None,
            'remainingFor90IfAllApproved':max(0,needed-complete_candidates) if needed is not None else None,
            'stateCounts':dict(counts),'unresolvedIdentityCount':len(queue),'identityReviewQueue':queue}
def stage(snapshots,directory):
    dest=directory.resolve();dist=(ROOT/'dist').resolve()
    if dest==dist or dist in dest.parents:raise ValueError('Review staging must be outside dist')
    dest.mkdir(parents=True,exist_ok=True)
    files=[(dest/('review-'+s['gender']+'-'+s['discipline']+'-'+s['date']+'.json.gz'),gzip.compress(json.dumps(s,sort_keys=True,separators=(',',':')).encode(),mtime=0)) for s in snapshots]
    if any(p.exists() for p,_ in files):raise FileExistsError('Existing staged file; choose a new review directory')
    for p,b in files:
        with p.open('xb') as f:f.write(b)
    return [{'file':p.name,'sha256':hashlib.sha256(b).hexdigest()} for p,b in files]
def self_test():
    with tempfile.TemporaryDirectory() as tmp:
        p=pathlib.Path(tmp);r=p/'r.csv';m=p/'m.csv'
        r.write_text('ranking_date,rank,player_id,points\n20240101,10,1,500\n20240101,20,2,300\n20240108,5,1,600\n20240115,7,1,500\n20240115,8,1,400\n')
        m.write_text('player_id,player_url,evidence\n1,https://www.tennisexplorer.com/player/example/,https://example.test/identity\n')
        a={'today':'2024-01-31','calendarVerified':True,'expected':['2024-01-01','2024-01-08','2024-01-15'],'publications':[]}
        manifest={'category':CATEGORY,'source':'https://example.test/source','license':'reviewed fixture','attribution':'fixture','reuseReviewed':True,'rankingSha256':digest(r),'mappingSha256':digest(m),'publications':{'2024-01-01':{'fullListReviewed':True,'expectedRows':2,'evidence':'https://example.test/list'},'2024-01-08':{'fullListReviewed':True,'expectedRows':1,'evidence':'https://example.test/list'}}}
        rows,snaps=build_plan(a,r,m,manifest)
        assert [x['state'] for x in rows]==['positive_only','review_complete','blocked_invalid_rows']
        assert snaps[0]['positiveOnly'] and not snaps[0]['complete'] and snaps[1]['complete']
        assert len(stage(snaps,p/'review'))==2
        try:stage(snaps,p/'review');raise AssertionError('overwrite allowed')
        except FileExistsError:pass
        try:build_plan(a,r,m,{**manifest,'rankingSha256':'bad'});raise AssertionError('bad hash accepted')
        except ValueError:pass
        women={**manifest,'category':'women-singles'}
        try:build_plan(a,r,m,women);raise AssertionError('wrong category accepted')
        except ValueError:pass
        wr,ws=build_plan(a,r,m,women,category='women-singles')
        assert [x['state'] for x in wr]==[x['state'] for x in rows]
        assert all(x['gender']=='women' and x['discipline']=='singles' for x in ws)
        summary=review_summary(a,wr,ws,'women-singles')
        assert summary['coveragePct']==0 and summary['reviewCompleteCandidates']==1
        assert summary['positiveOnlyCandidates']==1 and summary['remainingFor90IfAllApproved']==2
        assert summary['unresolvedIdentityCount']==1 and summary['identityReviewQueue'][0]['player_id']=='2'
        assert summary['identityReviewQueue'][0]['dates']==['2024-01-01']
        assert summary['projectedCoverageIfAllCompleteCandidatesApproved']==100/3
        present={**a,'publications':[['2024-01-01','https://example.test/source',True]]}
        pr,ps=build_plan(present,r,m,women,category='women-singles')
        assert all(x['date']!='2024-01-01' for x in pr)
        assert review_summary(present,pr,ps,'women-singles')['complete']==1
        assert all(x['file'].startswith('review-women-singles-') for x in stage(ws,p/'review'))
        try:build_plan(a,r,m,{**women,'reuseReviewed':'false'},category='women-singles');raise AssertionError('nonboolean review accepted')
        except ValueError:pass
        doubles={**manifest,'category':'men-doubles','rankingScope':'individual','rankingScopeReviewed':True,'rankingScopeEvidence':'https://example.test/individual-list'}
        dr,ds=build_plan(a,r,m,doubles,category='men-doubles')
        assert [x['state'] for x in dr]==[x['state'] for x in rows]
        assert all(x['gender']=='men' and x['discipline']=='doubles' for x in ds)
        assert all(x['file'].startswith('review-men-doubles-') for x in stage(ds,p/'review'))
        assert review_summary(a,dr,ds,'men-doubles')['reviewCompleteCandidates']==1
        for wrong in [{**doubles,'rankingScope':'team'},{**doubles,'rankingScopeReviewed':False},{**doubles,'rankingScopeEvidence':''}]:
            try:build_plan(a,r,m,wrong,category='men-doubles');raise AssertionError('unverified doubles scope accepted')
            except ValueError:pass
        try:build_plan(a,r,m,doubles,headerless=True,category='men-doubles');raise AssertionError('headerless doubles accepted')
        except ValueError:pass
        team=p/'team.csv';team.write_text('ranking_date,rank,player_id,points,partner_id\n20240101,1,1,100,2\n')
        try:build_plan(a,team,m,{**doubles,'rankingSha256':digest(team)},category='men-doubles');raise AssertionError('team input accepted')
        except ValueError:pass
        mixed=p/'mixed.csv';mixed.write_text('ranking_date,rank,player_id,points,discipline,gender,ranking_scope\n20240108,2,1,100,singles,men,individual\n20240108,3,2,100,doubles,women,individual\n')
        mr,ms=build_plan(a,mixed,m,{**doubles,'rankingSha256':digest(mixed)},category='men-doubles')
        assert mr[1]['state']=='blocked_invalid_rows' and not ms
        wd={**doubles,'category':'women-doubles'}
        wdr,wds=build_plan(a,r,m,wd,category='women-doubles')
        assert [x['state'] for x in wdr]==[x['state'] for x in rows]
        assert all(x['gender']=='women' and x['discipline']=='doubles' for x in wds)
        assert all(x['recoveryEvidence']['rankingScope']=='individual' for x in wds)
        assert all(x['file'].startswith('review-women-doubles-') for x in stage(wds,p/'review'))
        assert review_summary(a,wdr,wds,'women-doubles')['reviewCompleteCandidates']==1
        try:build_plan(a,r,m,doubles,category='women-doubles');raise AssertionError('mens doubles manifest accepted')
        except ValueError:pass
        wrong_gender=p/'wrong-gender.csv';wrong_gender.write_text('ranking_date,rank,player_id,points,gender,discipline,ranking_scope\n20240108,1,1,100,men,doubles,individual\n')
        gr,gs=build_plan(a,wrong_gender,m,{**wd,'rankingSha256':digest(wrong_gender)},category='women-doubles')
        assert gr[1]['state']=='blocked_invalid_rows' and not gs
        wrong_mapping=p/'wrong-mapping.csv';wrong_mapping.write_text('player_id,player_url,evidence,gender\n1,https://www.tennisexplorer.com/player/example/,https://example.test/identity,men\n')
        try:build_plan(a,r,wrong_mapping,{**wd,'mappingSha256':digest(wrong_mapping)},category='women-doubles');raise AssertionError('wrong gender mapping accepted')
        except ValueError:pass
        dup_header=p/'dup-header.csv';dup_header.write_text('ranking_date,rank,rank,player_id,points\n20240108,5,1,1,100\n')
        try:build_plan(a,dup_header,m,{**wd,'rankingSha256':digest(dup_header)},category='women-doubles');raise AssertionError('duplicate CSV header accepted')
        except ValueError:pass
        try:build_plan(a,team,m,{**wd,'rankingSha256':digest(team)},category='women-doubles');raise AssertionError('team ranking accepted')
        except ValueError:pass
    print('PASS V31 all four categories; women individual doubles, category-tag validation and duplicate header rejection')
    print('PASS V30 individual mens doubles scope, category isolation, team input rejection and staging')
    print('PASS V29 category isolation and WTA singles staging')
    print('PASS V28 reviewed CSV import: exact gaps, identity mapping, partial/full separation, checksums and non-overwrite staging')
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--category',choices=CATEGORIES,default=CATEGORY)
    p.add_argument('--self-test',action='store_true');p.add_argument('--rankings',type=pathlib.Path);p.add_argument('--mapping',type=pathlib.Path);p.add_argument('--manifest',type=pathlib.Path);p.add_argument('--headerless',action='store_true');p.add_argument('--stage-dir',type=pathlib.Path)
    args=p.parse_args()
    if args.self_test:self_test();return
    if not all([args.rankings,args.mapping,args.manifest]):p.error('rankings, mapping and manifest are required')
    archive=json.loads(gzip.decompress((ROOT/'dist/rank-chart-history'/(args.category+'.json.gz')).read_bytes()))
    report,snaps=build_plan(archive,args.rankings,args.mapping,json.loads(args.manifest.read_text()),args.headerless,category=args.category)
    print(json.dumps({'category':args.category,'summary':review_summary(archive,report,snaps,args.category),'rows':report,'staged':stage(snaps,args.stage_dir) if args.stage_dir else []},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
