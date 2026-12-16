"""Summarize daily football snapshot age and coverage without writing canonical data."""
import collections
import datetime as dt
import json
import pathlib
import runpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
V = runpy.run_path(str(ROOT/'scripts/football-v10109-final-quality-validation.py'))
A = V['A']

def audit(board, day, now):
    if not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):
        raise ValueError('wrong daily snapshot')
    counts=collections.Counter()
    groups=collections.defaultdict(collections.Counter)
    for r in board['matches']:
        if not isinstance(r,dict):
            counts['malformed']+=1
            continue
        if r.get('status') not in ('scheduled','live'):
            counts['other_status']+=1
            continue
        key=tuple(str(r.get(k) or 'unknown') for k in ('country','competition','gender'))
        at=A['stamp'](r.get('checkedAt'))
        kick=A['stamp'](r.get('start'))
        state='unknown_age' if not at or at>now else 'stale' if now-at>dt.timedelta(hours=1) else 'within_hour'
        counts[state]+=1;groups[key][state]+=1
        if r.get('status')=='scheduled' and kick and kick<=now and r.get('kickoffConfirmed') is not False:
            counts['scheduled_after_kickoff']+=1;groups[key]['scheduled_after_kickoff']+=1
    def summarize(c):
        n=sum(c[k] for k in ('unknown_age','stale','within_hour'))
        return {**{k:c[k] for k in ('unknown_age','stale','within_hour','scheduled_after_kickoff')},'active':n,'freshPct':round(100*c['within_hour']/n,2) if n else None}
    return {'date':day,'inputRows':len(board['matches']),'summary':summarize(counts),'otherRows':counts['other_status'],'malformedRows':counts['malformed'],'leagues':[dict(zip(('country','competition','gender'),k),**summarize(c)) for k,c in sorted(groups.items())]}

def collect(now):
    days=[]
    for offset in range(3):
        day=(now.astimezone(A['TZ']).date()+dt.timedelta(days=offset)).isoformat()
        try:days.append(audit(A['read'](ROOT/'dist/sports-daily/football'/(day+'.json.gz')),day,now))
        except (OSError,ValueError,TypeError,KeyError,EOFError):days.append({'date':day,'status':'snapshot_unavailable_or_invalid'})
    warnings=[]
    for d in days:
        s=d.get('summary')
        if s is None:warnings.append({'date':d['date'],'reason':'snapshot_unavailable_or_invalid'});continue
        for k in ('stale','unknown_age','scheduled_after_kickoff'):
            if s[k]:warnings.append({'date':d['date'],'reason':k,'rows':s[k]})
        if d['malformedRows']:warnings.append({'date':d['date'],'reason':'malformed_rows','rows':d['malformedRows']})
    return {'checkedAt':now.isoformat(),'thresholdMinutes':60,'status':'review_required' if warnings else 'no_age_warning','warnings':warnings,'days':days,'networkRequests':0,'scope':'Stored daily snapshots only; not live provider status or proof of hourly ingestion'}

if __name__=='__main__':
    print(json.dumps(collect(dt.datetime.now(dt.timezone.utc)),ensure_ascii=False,indent=2))
