"""Compare authorized local CSV publication dates against the actual archive.
Read-only: no download, no rank import, no player identity matching, no live writes.
"""
import argparse,csv,datetime as dt,gzip,hashlib,json,pathlib,re,tempfile
from collections import defaultdict
ROOT=pathlib.Path(__file__).resolve().parents[1]
KEYS=('men-singles','women-singles','men-doubles','women-doubles')
COLS=('ranking_date','rank','player_id','points')
def date_normalize(raw):
    if not isinstance(raw,str):return None
    if re.fullmatch(r'\d{8}',raw):raw=raw[:4]+'-'+raw[4:6]+'-'+raw[6:]
    try:return raw if dt.date.fromisoformat(raw).isoformat()==raw else None
    except ValueError:return None
def positive(v):
    return isinstance(v,str) and bool(re.fullmatch(r'[1-9]\d{0,14}',v))
def audit(archive,category,file,headerless=False):
    if category not in KEYS or archive.get('calendarVerified') is not True:raise ValueError('Verified calendar and category required')
    if headerless and category.endswith('doubles'):raise ValueError('Doubles requires explicit column headers')
    if not date_normalize(archive['today']):raise ValueError('Invalid archive date')
    expected={d for d in archive['expected'] if date_normalize(d)==d and d.startswith('2024-') and d<=archive['today']}
    pubs=defaultdict(list)
    for p in archive['publications']:pubs[p[0]].append(p)
    gaps=sorted(d for d in expected if len(pubs[d])!=1 or pubs[d][0][2] is not True)
    gapset=set(gaps);rows=defaultdict(int);invalid=defaultdict(int);duplicate=defaultdict(int);seen=defaultdict(set);bad_date=0;outside=0
    gender,discipline=category.split('-')
    with file.open(encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f,fieldnames=COLS if headerless else None)
        fields=r.fieldnames or []
        if not set(COLS).issubset(fields) or len(fields)!=len(set(fields)):raise ValueError('Missing or duplicate CSV columns')
        if any(re.search(r'(^|_)(team|pair|partner|player2|player_2|player1|player_1)(_|$)',k.strip().lower()) for k in fields):raise ValueError('Team/pair columns not accepted')
        for row in r:
            d=date_normalize(row.get('ranking_date'))
            if d is None:bad_date+=1;continue
            if d not in gapset:outside+=1;continue
            rows[d]+=1
            i=row.get('player_id')
            if None in row or not positive(i) or not positive(row.get('rank')) or row.get('gender') not in (None,gender) or row.get('discipline') not in (None,discipline) or row.get('ranking_scope') not in (None,'individual'):
                invalid[d]+=1;continue
            if i in seen[d]:duplicate[d]+=1;continue
            seen[d].add(i)
    report=[{'date':d,'rows':rows[d],'validUniqueRows':len(seen[d]),'invalid':invalid[d],'duplicates':duplicate[d],
             'status':'no_rows' if not rows[d] else 'row_errors' if invalid[d] or duplicate[d] else 'date_present_unverified'} for d in gaps]
    return {'category':category,'asOf':archive['today'],'fileSha256':hashlib.sha256(file.read_bytes()).hexdigest(),
            'gapDates':len(gaps),'datesWithRows':sum(bool(rows[d]) for d in gaps),'datesWithoutRows':sum(not rows[d] for d in gaps),
            'datesWithRowErrors':sum(bool(invalid[d] or duplicate[d]) for d in gaps),'invalidDateRows':bad_date,'outsideGapRows':outside,
            'verifiedCompletePublications':0,'importedPublications':0,'rows':report}
def self_test():
    archive={'today':'2026-12-14','calendarVerified':True,'expected':['2024-01-01','2024-01-08','2024-01-15','2024-01-29','2025-01-06'],'publications':[['2024-01-29','x',True]]}
    with tempfile.TemporaryDirectory() as t:
        p=pathlib.Path(t)/'ranking.csv'
        p.write_text('ranking_date,rank,player_id,points,gender,discipline\n20240101,10,1,500,men,singles\n20240101,20,1,500,men,singles\n20240108,7,2,500,men,singles\n20240108,9,3,500,women,singles\n20240129,1,1,500,men,singles\n20240230,1,1,500,men,singles\n')
        r=audit(archive,'men-singles',p)
        assert r['gapDates']==3 and r['datesWithRows']==2 and r['datesWithoutRows']==1 and r['datesWithRowErrors']==2
        assert r['rows'][0]['duplicates']==1 and r['rows'][1]['invalid']==1
        assert r['invalidDateRows']==1 and r['outsideGapRows']==1 and r['verifiedCompletePublications']==0
        try:audit(archive,'men-doubles',p,True);raise AssertionError('headerless doubles accepted')
        except ValueError:pass
    catalog=json.loads((ROOT/'docs/ranking-source-register-v33.json').read_text())
    keys={(r['category'],r['date']) for r in catalog['requests']}
    assert len(keys)==len(catalog['requests'])==164 and len({d for _,d in keys})==43
    for k in KEYS:assert sum(c==k for c,_ in keys)==41
    print('PASS V33 source-date overlap, invalid/duplicate rows, no completeness inference and frozen gap register')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--self-test',action='store_true');p.add_argument('--category',choices=KEYS);p.add_argument('--csv',type=pathlib.Path);p.add_argument('--headerless',action='store_true')
    a=p.parse_args()
    if a.self_test:self_test();return
    if not a.category or not a.csv:p.error('category and csv required')
    archive=json.loads(gzip.decompress((ROOT/'dist/rank-chart-history'/(a.category+'.json.gz')).read_bytes()))
    print(json.dumps(audit(archive,a.category,a.csv,a.headerless),indent=2,ensure_ascii=False))
if __name__=='__main__':main()
