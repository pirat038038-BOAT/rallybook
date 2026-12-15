"""V34: provider-scoped identity registry and exact Rallybook profile validation.
No fuzzy matching, no automatic approvals, no changes to live data.
"""
import argparse,csv,gzip,hashlib,json,pathlib,re,tempfile,datetime as dt
from collections import defaultdict
from urllib.parse import urlparse
ROOT=pathlib.Path(__file__).resolve().parents[1]
KEYS=('men-singles','women-singles','men-doubles','women-doubles')
FIELDS=('provider','category','player_id','player_url','evidence','reviewer','status')
def check(ok,message):
    if not ok:raise ValueError(message)
def positive(s):return isinstance(s,str) and bool(re.fullmatch(r'[1-9][0-9]{0,14}',s))
def canonical(s):return isinstance(s,str) and bool(re.fullmatch(r'https://www\.tennisexplorer\.com/player/[A-Za-z0-9_-]+/',s))
def https(s):
    try:
        u=urlparse(s);return u.scheme=='https' and bool(u.hostname) and not u.username and not u.password
    except (TypeError,ValueError):return False
def valid_date(s):
    if not isinstance(s,str):return None
    if re.fullmatch(r'\d{8}',s):s=s[:4]+'-'+s[4:6]+'-'+s[6:]
    try:return s if dt.date.fromisoformat(s).isoformat()==s else None
    except ValueError:return None
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def inventory(archives):
    out=defaultdict(set)
    for k in KEYS:
        for u in archives[k]['players']:
            if canonical(u):out[u].add(k)
    return out
def read_rows(file,required):
    with file.open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f);fields=r.fieldnames or []
        check(set(required).issubset(fields) and len(fields)==len(set(fields)),'Missing or duplicate CSV headers')
        for row in r:
            check(None not in row and all(row.get(k) is not None for k in required),'Malformed CSV row')
            yield row
def review(archives,category,provider,ranking_file,registry_file):
    check(category in KEYS and bool(re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}',provider)),'Invalid category/provider namespace')
    archive=archives[category];check(archive.get('calendarVerified') is True,'Unverified calendar')
    gender,discipline=category.split('-')
    expected={d for d in archive['expected'] if valid_date(d)==d and d.startswith('2024-') and d<=archive['today']}
    wanted=expected-{p[0] for p in archive['publications']}
    inv=inventory(archives);uses=defaultdict(set);invalid_rows=0;seen=set()
    for row in read_rows(ranking_file,('ranking_date','rank','player_id','points')):
        d=valid_date(row['ranking_date'])
        if d not in wanted:continue
        i=row['player_id']
        if not positive(i) or not positive(row['rank']) or row.get('gender') not in (None,gender) or row.get('discipline') not in (None,discipline) or row.get('ranking_scope') not in (None,'individual') or (d,i) in seen:
            invalid_rows+=1;continue
        seen.add((d,i));uses[i].add(d)
    records=defaultdict(list);reverse=defaultdict(set)
    for row in read_rows(registry_file,FIELDS):
        if row['provider']!=provider or row['category']!=category:continue
        i=row['player_id'];check(positive(i),'Invalid registry player ID')
        records[i].append(row)
        if canonical(row['player_url']) and row['status']=='approved':reverse[row['player_url']].add(i)
    result=[];crosswalk=[]
    for i,dates in sorted(uses.items(),key=lambda x:(-len(x[1]),int(x[0]))):
        entries=records[i];url=None;evidence=None
        if not entries:state='review_needed'
        elif len(entries)!=1:state='duplicate_registry_id'
        else:
            e=entries[0];url=e['player_url'];evidence=e['evidence']
            if e['status']!='approved':state='review_needed'
            elif not canonical(url) or not https(evidence) or not e['reviewer'].strip():state='invalid_review'
            elif len(reverse[url])!=1:state='profile_collision'
            elif url not in inv:state='profile_not_in_archive'
            elif any(k.split('-')[0]!=gender for k in inv[url]):state='gender_conflict'
            else:
                state='approved_existing_profile'
                crosswalk.append({'player_id':i,'player_url':url,'evidence':evidence,'gender':gender,'discipline':discipline})
        result.append({'player_id':i,'dates':sorted(dates),'affectedDates':len(dates),'state':state,'player_url':url,'archiveCategories':sorted(inv.get(url,[]))})
    counts=defaultdict(int)
    for r in result:counts[r['state']]+=1
    return {'provider':provider,'category':category,'asOf':archive['today'],'rankingSha256':digest(ranking_file),'registrySha256':digest(registry_file),'gapDates':len(wanted),'sourceIds':len(uses),'approvedMappings':len(crosswalk),'unresolvedIds':len(uses)-len(crosswalk),'invalidOrDuplicateRankingRows':invalid_rows,'states':dict(counts),'queue':result,'crosswalk':crosswalk,'importedPublications':0}
def export_crosswalk(report,dest):
    dest=dest.resolve();dist=(ROOT/'dist').resolve()
    check(dest!=dist and dist not in dest.parents,'Crosswalk must be outside dist')
    check(report['invalidOrDuplicateRankingRows']==0,'Resolve source row errors before exporting')
    check(bool(report['crosswalk']),'No approved mappings to export')
    with dest.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['player_id','player_url','evidence','gender','discipline']);w.writeheader();w.writerows(report['crosswalk'])
    return {'file':str(dest),'sha256':digest(dest)}
def load_archives():
    return {k:json.loads(gzip.decompress((ROOT/'dist/rank-chart-history'/(k+'.json.gz')).read_bytes())) for k in KEYS}
def self_test():
    base={'today':'2026-12-14','calendarVerified':True,'expected':['2024-01-01','2024-01-08'],'publications':[]}
    u=lambda x:'https://www.tennisexplorer.com/player/'+x+'/'
    archives={k:{**base,'players':{}} for k in KEYS}
    archives['men-singles']['players']={u('a'):[],u('c'):[]}
    archives['women-singles']['players']={u('b'):[]}
    with tempfile.TemporaryDirectory() as tmp:
        p=pathlib.Path(tmp);r=p/'r.csv';m=p/'m.csv'
        r.write_text('ranking_date,rank,player_id,points\n20240101,1,1,100\n20240108,1,1,100\n20240101,2,2,100\n20240101,3,3,100\n20240101,4,4,100\n20240101,5,5,100\n20240101,6,6,100\n')
        with m.open('w',newline='') as f:
            w=csv.writer(f);w.writerow(FIELDS)
            for provider,cat,i,url in [('p','men-doubles','1',u('a')),('p','men-doubles','2',u('b')),('p','men-doubles','3',u('c')),('p','men-doubles','4',u('c')),('p','men-doubles','5',u('unknown')),('other','men-doubles','6',u('a'))]:
                w.writerow([provider,cat,i,url,'https://example.test/evidence','fixture','approved'])
        report=review(archives,'men-doubles','p',r,m)
        assert report['approvedMappings']==1 and report['unresolvedIds']==5
        assert report['queue'][0]['affectedDates']==2
        assert report['states']=={'approved_existing_profile':1,'gender_conflict':1,'profile_collision':2,'profile_not_in_archive':1,'review_needed':1}
        assert export_crosswalk(report,p/'out.csv')['sha256']==digest(p/'out.csv')
        try:export_crosswalk(report,p/'out.csv');raise AssertionError('Overwrite accepted')
        except FileExistsError:pass
    print('PASS V34 provider namespace, same-gender cross-discipline identity, collision and unresolved review queue')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--self-test',action='store_true');p.add_argument('--inventory',action='store_true');p.add_argument('--category',choices=KEYS);p.add_argument('--provider');p.add_argument('--rankings',type=pathlib.Path);p.add_argument('--registry',type=pathlib.Path);p.add_argument('--export',type=pathlib.Path)
    a=p.parse_args()
    if a.self_test:self_test();return
    archives=load_archives()
    if a.inventory:
        inv=inventory(archives);print('V34_INVENTORY '+json.dumps({'uniqueCanonicalProfiles':len(inv),'byCategory':{k:sum(k in v for v in inv.values()) for k in KEYS},'crossGenderConflicts':sum(len({k.split('-')[0] for k in v})>1 for v in inv.values())}));return
    if not all([a.category,a.provider,a.rankings,a.registry]):p.error('category, provider, rankings and registry required')
    report=review(archives,a.category,a.provider,a.rankings,a.registry)
    if a.export:report['export']=export_crosswalk(report,a.export)
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
