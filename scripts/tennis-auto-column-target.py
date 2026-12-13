"""Final hourly tennis coverage after all existing collectors; no network calls."""
import datetime as dt,gzip,json,os,pathlib,runpy,subprocess
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
DAILY=ROOT/'dist/daily'
JS=r"""
const fs=require('fs'),vm=require('vm');
const c={window:{},Intl,Date};
vm.runInNewContext(fs.readFileSync('dist/career-high-resolver.js','utf8'),c);
const r=c.window.RallybookCareerHigh,h=JSON.parse(fs.readFileSync('dist/career-high.json'));
const rows=JSON.parse(fs.readFileSync(0,'utf8')),idx=r.buildCareerHighWtaIndex(h);
console.log(JSON.stringify(rows.map(x=>x.members.length>0&&x.members.every(p=>r.resolve(p,x.kind,h,idx)?.confirmed===true))));
"""
def metric(n,k):
    return {'eligible':n,'known':k,'missing':n-k,'pct':round(100*k/n,2) if n else None,
            'shortfall90':max(0,(9*n+9)//10-k),'state':'not_applicable' if not n else 'met' if 10*k>=9*n else 'below_target'}
def main():
    f=runpy.run_path(str(ROOT/'scripts/tennis-match-fields.py'))
    now=dt.datetime.now(ZoneInfo('Asia/Bangkok'))
    index=json.loads((DAILY/'index.json').read_bytes())
    days=[]
    for offset in range(4):
        day=(now.date()+dt.timedelta(days=offset)).isoformat()
        path=DAILY/'dates'/(day+'.json.gz')
        doc,state=f['read_daily_recovery_archive'](path,day)
        if state!='ready':
            days.append({'date':day,'state':state});continue
        base=f['daily_column_coverage'](doc)
        cols={key:{**metric(v['eligible'],v['known']),'missingMatchIds':v['missingMatchIds']} for key,v in base['columns'].items()}
        groups={}
        for row in doc['matches']:groups.setdefault(row[0],[]).append(row)
        extras={k:[] for k in ('ageA','ageB','venue','priceAB','careerHighA','careerHighB','numericRankA','numericRankB','numericRankAB','specificSurface')}
        requests=[]
        request_ids=[]
        for mid,rows in groups.items():
            row=rows[0]
            unique=all(x==row for x in rows)
            e=doc['events'].get(row[2],{})
            proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
            detail=proof.get('matchFields') or {}
            if not isinstance(detail,dict) or detail.get('matchId')!=mid or detail.get('participants')!=row[3:5] or detail.get('sourceDate')!=row[12] or detail.get('discipline')!=row[10] or detail.get('source')!='https://www.tennisexplorer.com/match-detail/?id='+mid.removeprefix('te-'):detail={}
            if unique and (detail.get('venue') or e.get('venue')) in ('I','O'):extras['venue'].append(mid)
            if unique and isinstance(row[8],list) and len(row[8])==2 and all(f['valid_daily_price'](v) for v in row[8]):extras['priceAB'].append(mid)
            surface=detail.get('surface') or e.get('surface')
            if unique and surface in ('HARD','CLAY','GRASS','CARPET') and (detail.get('surface') or f['EDITIONS']['verified_surface'](e)):extras['specificSurface'].append(mid)
            numeric=[]
            for i,side in enumerate(('A','B')):
                p=doc['players'].get(row[3+i],{})
                gender=row[15] if row[15] in ('men','women','mixed') else e.get('gender')
                members=f['bound_team_members'](p) if row[10]=='doubles' else [p] if row[10]=='singles' else []
                def born(m):
                    try:return '1900-01-01'<=dt.date.fromisoformat(m['birthDate']).isoformat()<=day
                    except (KeyError,TypeError,ValueError):return False
                if unique and members and all(born(m) for m in members):extras['age'+side].append(mid)
                if row[10]=='doubles':
                    ranked=bool(members) and all(type(m.get('matchRank')) is int and m['matchRank']>0 and isinstance(m.get('matchRankDate'),str) and '0000'<m['matchRankDate']<=day for m in members)
                else:
                    ranked=row[10]=='singles' and isinstance(row[13],list) and len(row[13])==2 and type(row[13][i]) is int and row[13][i]>0
                numeric.append(unique and ranked)
                if numeric[-1]:extras['numericRank'+side].append(mid)
                request_ids.append(mid)
                requests.append({'kind':row[10],'members':[{**m,'gender':m.get('gender') or gender} for m in members] if unique else []})
            if all(numeric):extras['numericRankAB'].append(mid)
        profile_status='checked'
        try:
            out=subprocess.run(['node','-e',JS],input=json.dumps(requests),text=True,capture_output=True,cwd=ROOT,timeout=25,check=True)
            flags=json.loads(out.stdout)
            if len(flags)!=len(requests) or any(type(x) is not bool for x in flags):raise ValueError('invalid result')
            extras['careerHighA']=[m for m,ok in zip(request_ids[::2],flags[::2]) if ok];extras['careerHighB']=[m for m,ok in zip(request_ids[1::2],flags[1::2]) if ok]
        except (OSError,ValueError,subprocess.SubprocessError):profile_status='unavailable'
        for key,known_ids in extras.items():
            cols[key]={**metric(len(groups),len(known_ids)),'missingMatchIds':sorted(set(groups)-set(known_ids))} if not key.startswith('careerHigh') or profile_status=='checked' else {'state':'unavailable'}
        days.append({'date':day,'state':'checked','matches':len(groups),'snapshotUpdatedAt':doc.get('updatedAt'),
                     'profileAudit':profile_status,'columns':cols,'below90':[k for k,v in cols.items() if v['state']=='below_target'],
                     'allApplicableMet':bool(groups) and all(v['state'] in ('met','not_applicable') for v in cols.values())})
    report={'date':now.date().isoformat(),'generatedAt':now.isoformat(),'targetPct':90,'fixtureSourceUpdatedAt':index.get('lastSuccessAt') or index.get('updatedAt'),
            'days':days,'basis':'Final retained canonical snapshots; age requires date of birth, career high requires confirmed player-profile evidence. Numeric ranking excludes explicit unranked zero; rankA/B include verified unranked records. Specific surface excludes mixed courts. Winner/score only completed. AI analysis derived, not a source field. No guarantee of worldwide or provider coverage.'}
    dest=DAILY/'auto-column-coverage.json';tmp=dest.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')),encoding='utf-8');os.replace(tmp,dest)
    print(json.dumps({'date':report['date'],'days':[{k:v for k,v in d.items() if k!='columns'} for d in days]},ensure_ascii=False),flush=True)
    summary=os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary,'a',encoding='utf-8') as out:
            out.write('\n### Tennis daily 90% coverage (final snapshot)\n')
            for d in days:
                out.write('\n- '+d['date']+': '+d['state']+'; below 90%: '+', '.join(d.get('below90',[]))+'\n')
if __name__=='__main__':main()
