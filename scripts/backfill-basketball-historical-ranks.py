"""Replay retained pre-kickoff standings into native API-Basketball boards.
No API calls. Dry-run unless --apply is supplied in the sequential writer.
Never edit canonical matches, change fixture timestamps, or replace ranks.
"""
import argparse
import copy
import datetime as dt
import json
import pathlib
import re
import runpy
from collections import Counter
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/api-basketball-source-board.py'))
S=runpy.run_path(str(ROOT/'scripts/api-basketball-standings.py'))
M=B['M'];SOURCE=S['SOURCE'];TZ=ZoneInfo('Asia/Bangkok')

def valid_rank(v,row,side):
    if not isinstance(v,dict):return False
    start=M['instant'](row.get('start'));at=M['instant'](v.get('checkedAt'))
    return bool(start and at and 0<(start-at).total_seconds()<=86400 and
        v.get('provider')=='API-Basketball' and v.get('source')==SOURCE and
        v.get('basis')=='observed_native_standings_before_kickoff' and
        v.get('teamId')==str(row.get(('aId','bId')[side])) and
        v.get('leagueId')==row.get('leagueId') and v.get('league')==row.get('leagueId') and
        v.get('season')==row.get('season') and v.get('stage') and v.get('group') and
        v.get('scope')==v.get('stage') and type(v.get('rank')) is int and v['rank']>0)

def recover(dist,doc,day,now,blocked,priority,lookup=None):
    if lookup is None:lookup=S['historical_fixture_standings']
    at=M['instant'](doc.get('checkedAt'))
    if doc.get('sport')!='basketball' or doc.get('date')!=day or doc.get('provider')!='API-Basketball' or doc.get('source')!=SOURCE or doc.get('sourceOnly') is not True or not at or at>now or not isinstance(doc.get('matches'),list):raise ValueError('board scope')
    rows=doc['matches']
    if any(not isinstance(r,dict) or not isinstance(r.get('sourceMatchId'),str) or not re.fullmatch(r'[1-9][0-9]*',r['sourceMatchId']) or r.get('id')!='api-basketball-'+r['sourceMatchId'] or r.get('date')!=day or r.get('provider')!='API-Basketball' or r.get('source')!=SOURCE or M['instant'](r.get('checkedAt'))!=at for r in rows):raise ValueError('row identity')
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate source identity')
    out=copy.deepcopy(doc);counts=Counter();cache={};eligible=before=after=pairs=0
    for prior,row in zip(rows,out['matches']):
        if row.get('status')!='completed':continue
        kick=M['instant'](row.get('start'));score=row.get('score');ids=[row.get('aId'),row.get('bId')]
        if row['sourceMatchId'] in blocked or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or not kick or not kick<at or kick.astimezone(TZ).date().isoformat()!=day or not isinstance(score,list) or len(score)!=2 or not all(type(x) is int and x>=0 for x in score) or score[0]==score[1] or row.get('winner')!=(1 if score[0]>score[1] else 2) or not all(type(x) is int and x>0 for x in ids) or ids[0]==ids[1]:
            counts['fixture_review']+=1;continue
        expected=priority.get(row.get('leagueId'))
        if not expected or row.get('country')!=expected[0] or row.get('competition') not in expected[1] or row.get('competitionType')!=expected[2] or not S['T']['valid_scope'](row.get('leagueId'),row.get('season')):
            counts['scope_review']+=1;continue
        old=row.get('historicalRanks')
        if old is None:old=[None,None]
        if not isinstance(old,list) or len(old)!=2 or any(v is not None and not valid_rank(v,row,i) for i,v in enumerate(old)):
            counts['rank_proof_review']+=1;continue
        eligible+=2;before+=sum(v is not None for v in old)
        merged=old[:]
        if not all(old):
            diag={}
            fresh=lookup(dist,row,now,cache,diag)
            if not isinstance(fresh,list) or len(fresh)!=2 or any(v is not None and not valid_rank(v,row,i) for i,v in enumerate(fresh)):
                counts['candidate_proof_review']+=1
            elif any(v is not None and fresh[i]!=v for i,v in enumerate(old)):
                # No mixing snapshots, no overwrites, even when a new rank is available.
                counts['existing_proof_preserved']+=1
            else:
                merged=[old[i] if old[i] is not None else fresh[i] for i in (0,1)]
                if all(merged) and any(merged[0].get(k)!=merged[1].get(k) for k in ('checkedAt','stage','group')):
                    merged=old[:];counts['pair_scope_review']+=1
                elif merged!=old:
                    row['historicalRanks']=merged
                    counts['recovered_sides']+=sum(v is None and merged[i] is not None for i,v in enumerate(old))
                    counts['changed_fixtures']+=1
                else:counts[diag.get('reason','no_new_proof')]+=1
        after+=sum(v is not None for v in merged);pairs+=int(all(merged))
        if {k:v for k,v in prior.items() if k!='historicalRanks'}!={k:v for k,v in row.items() if k!='historicalRanks'}:raise ValueError('protected fixture changed')
    if after-before!=counts['recovered_sides']:raise ValueError('coverage delta')
    # Refresh the existing broad source-board summary only on a real change.
    # Keep its completed-fixture denominator distinct from the reviewed subset.
    if counts['changed_fixtures']:
        broad=[r for r in out['matches'] if r.get('status')=='completed']
        ranked=both=0
        for r in broad:
            proof=r.get('historicalRanks')
            if not isinstance(proof,list) or len(proof)!=2 or r['sourceMatchId'] in blocked or r.get('sourceConflicts') or r.get('kickoffConfirmed') is False:continue
            valid=[valid_rank(v,r,i) for i,v in enumerate(proof)]
            ranked+=sum(valid);both+=int(all(valid))
        out['historicalStandingCoverage']={'eligibleSides':2*len(broad),'rankedSides':ranked,'bothRankedFixtures':both,'basis':'observed_native_standings_before_kickoff','maxAgeHours':24}
    return out,{'date':day,'eligibleSides':eligible,'beforeRankedSides':before,'proposedRankedSides':after,'bothRankedFixtures':pairs,'counts':dict(counts),'saved':False,'verifiedRecoveredSides':0}

def run(dist,day,now,apply=False):
    path=dist/'basketball-api'/(day+'.json.gz')
    doc,status=B['P']['read_input'](M['read'],path,day,'matches')
    if status!='ok':return {'date':day,'status':status,'saved':False}
    blocked,status=B['read_conflict_queue'](dist,day)
    if status not in ('ok','missing'):return {'date':day,'status':'conflict_queue_unavailable','saved':False}
    out,report=recover(dist,doc,day,now,set(blocked),S['priority_scopes'](dist))
    report['status']='ok'
    if apply and out!=doc:
        # Revalidate prior state and verify exact persisted content.
        previous,status=B['P']['read_input'](M['read'],path,day,'matches')
        if status!='ok' or previous!=doc:raise ValueError('board changed')
        M['save'](path,out)
        saved,status=B['P']['read_input'](M['read'],path,day,'matches')
        if status!='ok' or saved!=out:raise ValueError('readback failed')
        report['saved']=True;report['verifiedRecoveredSides']=report['proposedRankedSides']-report['beforeRankedSides']
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(TZ).date();dist=ROOT/'dist'
    dates=[]
    for p in sorted((dist/'basketball-api').glob('*.json.gz')):
        try:day=dt.date.fromisoformat(p.name[:-8])
        except ValueError:continue
        if p.name==day.isoformat()+'.json.gz' and 1<=(today-day).days<=365:dates.append(day.isoformat())
    # One retained board per hourly run; no additional source reservation.
    turn=today.toordinal()*24+now.astimezone(TZ).hour
    results=[]
    for day in ([dates[turn%len(dates)]] if dates else []):
        try:results.append(run(dist,day,now,args.apply))
        except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError) as e:results.append({'date':day,'status':'review_required','saved':None,'errorType':type(e).__name__})
    report={'schema':1,'sport':'basketball','basis':'retained_native_rank_replay_not_canonical_rank_replacement','checkedAt':now.isoformat(),'dryRun':not args.apply,'requestsAttempted':0,'retainedDates':len(dates),'days':results}
    if args.apply:
        target=dist/'basketball-api'/'historical-rank-recovery.json';tmp=target.with_suffix('.tmp')
        tmp.write_text(json.dumps(report,separators=(',',':')),encoding='utf-8');tmp.replace(target)
    print('BASKETBALL_HISTORICAL_RANK_RECOVERY '+json.dumps(report),flush=True)
if __name__=='__main__':main()
