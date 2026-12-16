"""Build a read-only, three-day canonical football column dashboard."""
import argparse
import collections
import datetime as dt
import gzip
import json
import pathlib
import runpy

ROOT=pathlib.Path(__file__).resolve().parents[1]
D=runpy.run_path(str(ROOT/'scripts/football-daily-90-demand.py'))
A=D['A']

def freshness(rows,now):
    counts=dict(withinHour=0,olderThanHour=0,unknown=0)
    for r in rows:
        t=A['stamp'](r.get('checkedAt'))
        k='unknown' if not t or t>now else 'withinHour' if now-t<=dt.timedelta(hours=1) else 'olderThanHour'
        counts[k]+=1
    return counts

def summarize(columns):
    out=D['demand']({'columns':columns})
    out['aiAnalysis']=dict(state='unmeasured',eligible=None,available=None,missing=None,coveragePct=None,targetPct=90,minimumRequired=None,missingToTarget=None)
    return out

def display(fields,rows):
    result={}
    for name,keys in D['DISPLAY'].items():
        components={k:fields.get(k) for k in keys}
        observed=[v for v in components.values() if v and v['eligible']]
        state='unmeasured' if name=='ai_analysis' else 'no_data' if not rows else 'not_applicable' if not observed else 'below_target' if any(v['state']=='below_target' for v in observed) else 'measured_components_met'
        result[name]=dict(state=state,components=list(keys))
    return result

def measure(board,forms,day,now):
    if not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):raise ValueError('Board identity mismatch')
    rows=board['matches']
    audit=A['measure'](rows,forms,day,now)
    ids=collections.Counter(r['id'] for r in rows if isinstance(r,dict) and A['text'](r.get('id')))
    eligible=[r for r in rows if isinstance(r,dict) and A['text'](r.get('id')) and ids[r['id']]==1 and r.get('date')==day and not r.get('supplemental')]
    assert len(eligible)==audit['evaluatedRows']
    groups=collections.defaultdict(list)
    providers=collections.defaultdict(list)
    for r in eligible:
        scope=tuple(r[k].strip() if A['text'](r.get(k)) and not (k=='gender' and r.get('genderConflict')) else 'unknown' for k in ('country','competition','gender'))
        groups[scope].append(r)
        providers[r['provider'] if A['text'](r.get('provider')) else 'Unspecified'].append(r)
    leagues=[]
    for (country,competition,gender),rs in sorted(groups.items()):
        fields=summarize(A['measure'](rs,forms,day,now)['columns'])
        leagues.append(dict(country=country,competition=competition,gender=gender,fixtures=len(rs),freshness=freshness(rs,now),fields=fields))
    by_provider=[]
    for provider,v in audit['byFixtureProvider'].items():
        by_provider.append(dict(provider=provider,fixtures=v['rows'],freshness=freshness(providers[provider],now),fields=summarize(v['columns'])))
    fields=summarize(audit['columns'])
    return dict(date=day,state='observed' if eligible else 'empty',inputRows=len(rows),evaluatedRows=len(eligible),excluded=audit['excluded'],
        sourceAttemptedAt=board.get('attemptedAt'),freshness=freshness(eligible,now),fields=fields,displayColumns=display(fields,len(eligible)),
        leagues=leagues,providers=by_provider)

def collect(now,root=ROOT):
    days=[]
    for offset in range(3):
        day=(now.astimezone(A['TZ']).date()+dt.timedelta(days=offset)).isoformat()
        board=root/'dist/sports-daily/football'/(day+'.json.gz')
        form=root/'dist/sports-detail/football/form'/(day+'.json.gz')
        try:
            doc=A['read'](board)
            f=A['read'](form) if form.exists() else {}
            if not isinstance(f,dict) or not isinstance(f.get('matches',{}),dict):raise ValueError('Invalid form')
            item=measure(doc,f.get('matches',{}),day,now)
            item['formFilePresent']=form.exists()
        except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError):
            item=dict(date=day,state='snapshot_unavailable_or_invalid')
        days.append(item)
    return dict(version='13.13',sport='football',checkedAt=now.isoformat(),timezone='Asia/Bangkok',days=days,
        networkRequests=0,canonicalWrites=0,minimumTargetPct=90,
        basis='Canonical stored audit only. Provider means fixture provider, not field supplier. Display headers are component checks, not joint cell completeness. No eligible rows and unmeasured AI are not passes. Freshness is evaluated at report time.')

def write(report,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_bytes(gzip.compress(json.dumps(report,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
    tmp.replace(path)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=pathlib.Path)
    a=p.parse_args()
    result=collect(dt.datetime.now(A['TZ']))
    if a.output:write(result,a.output)
    else:print(json.dumps(result,ensure_ascii=False))
    if a.output:
        print('Football column dashboard',json.dumps([dict(date=d['date'],state=d['state'],fixtures=d.get('evaluatedRows'),belowTarget=sum(v['state']=='below_target' for v in d.get('fields',{}).values())) for d in result['days']]))
if __name__=='__main__':main()
