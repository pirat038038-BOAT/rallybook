"""Compare all audited Daily columns in independent recovery stages, without publishing."""
import argparse,collections,copy,datetime as dt,gzip,hashlib,json,pathlib,runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
A=runpy.run_path(str(ROOT/'scripts/football-v913-column-audit.py'))
O=runpy.run_path(str(ROOT/'scripts/football-1x2-recovery-stage.py'))
META={'time','country','gender','discipline','round','fieldEvidence','countryBasis'}
ODDS={'prices','priceInfo','priceQuotes','priceCheck'}
def compare(base,metadata,odds,forms,now):
    day=base['date'];rows=base['matches'];merged=[]
    for b in (base,metadata,odds):
        if b.get('sport')!='football' or b.get('date')!=day or not isinstance(b.get('matches'),list) or len(b['matches'])!=len(rows):raise ValueError('Board scope mismatch')
        if {k:v for k,v in b.items() if k!='matches'}!={k:v for k,v in base.items() if k!='matches'}:raise ValueError('Header mismatch')
    for old,m,o in zip(rows,metadata['matches'],odds['matches']):
        row=copy.deepcopy(old)
        for new,allowed in ((m,META),(o,ODDS)):
            if {k:v for k,v in new.items() if k not in allowed}!={k:v for k,v in old.items() if k not in allowed}:raise ValueError('Unexpected field mutation')
            for k in allowed:
                if k in new:row[k]=copy.deepcopy(new[k])
                elif k in old:raise ValueError('Retained field removed')
        merged.append(row)
    x=A['measure'](rows,forms,day,now);y=A['measure'](merged,forms,day,now)
    if x['evaluatedRows']!=y['evaluatedRows']:raise ValueError('Cohort changed')
    fields={}
    for k in sorted(set(x['columns'])|set(y['columns'])):
        a,b=x['columns'].get(k),y['columns'].get(k)
        if not a or not b or a['eligible']!=b['eligible']:raise ValueError('Denominator changed: '+k)
        if b['available']<a['available']:raise ValueError('Coverage regression: '+k)
        fields[k]=dict(eligible=a['eligible'],before=a['available'],after=b['available'])
    # Strict complete-set freshness is separate from per-cell presence.
    counts=collections.Counter(r.get('id') for r in rows)
    a=[r for r in rows if counts[r.get('id')]==1 and O['eligible'](r,day,now)]
    baseline_ids={r['id'] for r in a}
    b=[r for r in merged if r.get('id') in baseline_ids and O['eligible'](r,day,now)]
    if [r['id'] for r in a]!=[r['id'] for r in b]:raise ValueError('Baseline odds cohort lost')
    newly_eligible=sum(counts[r.get('id')]==1 and r.get('id') not in baseline_ids and bool(O['eligible'](r,day,now)) for r in merged)
    c,d=O['counts'](a,now),O['counts'](b,now)
    for k in ('complete','freshComplete'):
        if d[k]<c[k]:raise ValueError('Odds coverage regression')
        fields['verified1X2'+('Fresh' if k=='freshComplete' else '')]=dict(eligible=len(a),before=c[k],after=d[k])
    return dict(date=day,rows=len(rows),evaluatedRows=x['evaluatedRows'],newlyEligibleOdds=newly_eligible,fields=fields)
def summarize(days):
    totals=collections.defaultdict(lambda:dict(eligible=0,before=0,after=0))
    for day in days:
        for k,v in day['fields'].items():
            for f in ('eligible','before','after'):totals[k][f]+=v[f]
    for v in totals.values():
        n=v['eligible'];v['target']=90;v['filled']=v['after']-v['before'];v['coveragePct']=round(100*v['after']/n,2) if n else None
        v['shortfall']=max(0,(9*n+9)//10-v['after']) if n else None
        v['state']='unknown' if not n else 'met' if v['after']*100>=90*n else 'belowTarget'
    return dict(totals=dict(totals),belowTarget=sorted(k for k,v in totals.items() if v['state']=='belowTarget'),unknown=sorted(k for k,v in totals.items() if v['state']=='unknown'))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('metadata');p.add_argument('odds');args=p.parse_args()
    inputs={}
    def read(path):
        path=pathlib.Path(path);b=path.read_bytes();inputs[path]=hashlib.sha256(b).hexdigest();return json.loads(gzip.decompress(b) if path.suffix=='.gz' else b)
    m,o=read(args.metadata),read(args.odds)
    for r,prefix in ((m,'rallybook-football-daily-'),(o,'rallybook-football-odds-')):
        if r.get('canonicalWrites')!=0 or r.get('networkRequests')!=0 or r.get('publicationAuthorized') is not False or not isinstance(r.get('stagedDirectory'),str) or not pathlib.Path(r['stagedDirectory']).name.startswith(prefix):raise ValueError('Invalid stage')
    dates=sorted(d['date'] for d in m['days'])
    if dates!=sorted(d['date'] for d in o['days']) or len(dates)!=len(set(dates)):raise ValueError('Date mismatch')
    now=dt.datetime.now(dt.timezone.utc);days=[];missing_forms=[]
    for day in dates:
        if dt.date.fromisoformat(day).isoformat()!=day:raise ValueError('Invalid date')
        file=day+'.json.gz'
        fp=ROOT/'dist/sports-detail/football/form'/file
        forms=read(fp).get('matches',{}) if fp.exists() else {}
        if not fp.exists():missing_forms.append(day)
        days.append(compare(read(ROOT/'dist/sports-daily/football'/file),read(pathlib.Path(m['stagedDirectory'])/file),read(pathlib.Path(o['stagedDirectory'])/file),forms,now))
    for path,h in inputs.items():
        if hashlib.sha256(path.read_bytes()).hexdigest()!=h:raise ValueError('Input changed')
    print(json.dumps(dict(checkedAt=now.isoformat(),days=days,missingDates=m['missingDates'],missingFormDates=missing_forms,**summarize(days),inputFilesVerified=len(inputs),networkRequests=0,canonicalWrites=0,publicationAuthorized=False,note='Stored column audit, not live upstream completeness. Scores are status-dependent; rankings are stored presence, not independent official validation. AI not measured.'),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
