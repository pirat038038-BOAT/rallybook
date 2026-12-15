"""V26: replay existing native column evidence without a provider request.

Run sequentially after daily/context writers and before rebuilding details.
Only missing country and regulation halves may be filled. Keep original
observation stamps, fixture identity, odds, standings, score and other fields.
"""
import argparse
import copy
import datetime as dt
import gzip
import json
import pathlib
import runpy
from collections import Counter
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parents[1]
F=runpy.run_path(str(ROOT/'scripts/basketball-field-recovery.py'))
TZ=ZoneInfo('Asia/Bangkok')
MAX_BYTES=16*1024*1024

def read(path):
    with gzip.open(path,'rb') as f:
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('snapshot size')
    return json.loads(raw)

def recover(board,day,now):
    if not isinstance(board,dict) or board.get('sport')!='basketball' or board.get('date')!=day or not isinstance(board.get('matches'),list):raise ValueError('board scope')
    rows=board['matches']
    if any(not isinstance(r,dict) or not isinstance(r.get('id'),str) or not r['id'] or r.get('date')!=day for r in rows):raise ValueError('row scope')
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('duplicate fixture')
    out=copy.deepcopy(board);counts=Counter();changed=0
    for original,row in zip(rows,out['matches']):
        at=F['instant'](row.get('checkedAt'));start=F['instant'](row.get('start'))
        if not at or not start or at>now or start.astimezone(TZ).date().isoformat()!=day or row.get('sourceConflicts') or row.get('kickoffConfirmed') is False or row.get('discipline')=='ebasketball':continue
        evidence=row.get('fieldEvidence',{})
        if not isinstance(evidence,dict):continue
        fields=set()
        if not row.get('country') and F['ncaa_league_country'](row,now):
            fields.add('country')
        if row.get('status')=='completed' and start<=at<=now and not row.get('periodScoreConflict') and not row.get('halfScoreConflict'):
            # Preserve existing half proof; Scores24 recovery uses its original
            # explicit regulation proof, ESPN derives only native verified slots.
            if row.get('provider')=='ESPN' and 'halfScores' not in evidence and F['espn_regulation_halves'](row):
                fields.add('halfScores')
            elif row.get('provider')=='Scores24' and F['native_scores24_regulation_halves'](row,now):
                fields.add('halfScores')
        if not fields:continue
        allowed=fields|{'fieldEvidence'}
        if 'country' in fields:allowed.add('countryBasis')
        if 'halfScores' in fields:allowed.add('halfScoreBasis')
        if {k:v for k,v in original.items() if k not in allowed}!={k:v for k,v in row.items() if k not in allowed}:raise ValueError('protected fields changed')
        old=original.get('fieldEvidence',{});new=row.get('fieldEvidence',{})
        if {k:v for k,v in old.items() if k not in fields}!={k:v for k,v in new.items() if k not in fields}:raise ValueError('protected proof changed')
        for key in fields:
            proof=new.get(key)
            if not isinstance(proof,dict) or not F['instant'](proof.get('checkedAt')) or F['instant'](proof['checkedAt'])>now or original.get(key)==row.get(key):raise ValueError('invalid recovered proof')
            counts[key]+=1
        changed+=1
    return out,{'changedFixtures':changed,'recoveredFields':dict(counts)}

def run(dist,day,now,apply=False):
    path=dist/'sports-daily'/'basketball'/(day+'.json.gz')
    if not path.is_file():return {'date':day,'status':'missing_board','saved':False}
    original=read(path);out,report=recover(original,day,now)
    result={'date':day,'status':'ok','saved':False,**report}
    if apply and report['changedFixtures']:
        if read(path)!=original:raise ValueError('board changed')
        temp=path.with_suffix('.native-recovery.tmp')
        temp.write_bytes(gzip.compress(json.dumps(out,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
        if read(temp)!=out:raise ValueError('temporary readback failed')
        temp.replace(path)
        if read(path)!=out:raise ValueError('published readback failed')
        result['saved']=True
    return result

def historical_slot(dist,now):
    """One retained archive per hour, with bounded 365-day rotation.
    Two of four slots use D-3..30, one D-31..90, one D-91..365.
    If a band is empty, rotate through available historical files instead.
    File presence is not result completeness; readback checks remain unchanged.
    """
    local=now.astimezone(TZ);today=local.date()
    block,slot=divmod(today.toordinal()*24+local.hour,4)
    lo,hi,turn=(3,30,2*block+slot) if slot<2 else (31,90,block) if slot==2 else (91,365,block)
    folder=dist/'sports-daily'/'basketball'
    available=[]
    for p in folder.glob('*.json.gz'):
        try:day=dt.date.fromisoformat(p.name[:-8])
        except ValueError:continue
        if p.name!=day.isoformat()+'.json.gz' or not p.is_file():continue
        offset=(today-day).days
        if 3<=offset<=365:available.append((offset,day.isoformat()))
    available.sort()
    chosen=[d for offset,d in available if lo<=offset<=hi]
    if chosen:return chosen[turn%len(chosen)]
    if available:return available[turn%len(available)][1]
    return (today-dt.timedelta(days=lo+turn%(hi-lo+1))).isoformat()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--apply',action='store_true');args=p.parse_args()
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(TZ).date()
    # Keep the existing four-board cap, even when old archives are available.
    dates=[(today-dt.timedelta(days=n)).isoformat() for n in (2,1,0)]
    dates.append(historical_slot(ROOT/'dist',now))
    results=[]
    for day in dates:
        try:results.append(run(ROOT/'dist',day,now,args.apply))
        except (OSError,ValueError,TypeError,AttributeError,KeyError,EOFError) as e:
            results.append({'date':day,'status':'review_required','errorType':type(e).__name__,'saved':None})
    report={'schema':1,'sport':'basketball','basis':'native_retained_column_recovery','checkedAt':now.isoformat(),'dryRun':not args.apply,'requests':0,'dates':results}
    if args.apply:
        path=ROOT/'dist'/'basketball-api'/'native-column-recovery.json'
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(report,separators=(',',':')),encoding='utf-8');tmp.replace(path)
    print('BASKETBALL_NATIVE_COLUMN_RECOVERY '+json.dumps(report,ensure_ascii=False))

if __name__=='__main__':main()
