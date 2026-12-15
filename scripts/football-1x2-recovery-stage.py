"""Stage verified native full-time 1X2 recovery; no provider requests or canonical writes."""
import collections
import copy
import datetime as dt
import gzip
import hashlib
import json
import pathlib
import runpy
import tempfile
import argparse
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
TZ=ZoneInfo('Asia/Bangkok')
B=runpy.run_path(str(ROOT/'scripts/bridge-daily-odds.py'))
R=B['R']
REQUIRED={'A','X','B'}
def eligible(row,day,now):
    kick=R['instant'](row.get('start'))
    return (row.get('date')==day and row.get('status')=='scheduled' and kick and kick>now and
            kick.astimezone(TZ).date().isoformat()==day and not row.get('sourceConflicts') and
            not row.get('supplemental') and row.get('kickoffConfirmed') is not False and
            not B['PENDING_ESPN'](row) and isinstance(row.get('id'),str) and row['id'] and
            row.get('a') and row.get('b') and row['a']!=row['b'])
def approved_cross_provider_leg(row,q,now):
    # Reuse existing adapter registry, but require explicit identity proof and
    # exact row binding. Legacy name-only records remain outside this stage.
    provider=q.get('provider')
    if provider not in B['FOOTBALL_QUOTE_SOURCES'] or q.get('identityVerified') is not True:return False
    if (q.get('source'),q.get('observationBasis'))!=B['FOOTBALL_QUOTE_SOURCES'][provider]:return False
    keys=('id','provider','aId','bId','start')
    binding=q.get('dailyBinding')
    if not isinstance(binding,dict) or set(binding)!=set(keys) or any(not isinstance(row.get(k),str) or not row[k].strip() or binding[k]!=row[k] for k in keys):return False
    if row['aId']==row['bId'] or any(row[k].strip().lower() in ('0','-1','-2','unknown','none','null','undefined','tbd') for k in ('aId','bId')):return False
    sid=q.get('sourceMatchId')
    if not R['valid_id'](sid) or provider=='API-Football' and not str(sid).isdecimal():return False
    if provider=='MoviOdds' and (q.get('sourceIdentityBasis')!='unique_exact_league_team_kickoff' or type(q.get('sourceReversed')) is not bool or not R['valid_id'](q.get('sourceMarketGroupId')) or not R['valid_id'](q.get('sourceSelectionId'))):return False
    t=R['instant'](q.get('checkedAt'));kick=R['instant'](row.get('start'))
    return bool(t and kick and t<kick and dt.timedelta(0)<=now-t<=dt.timedelta(hours=1) and R['named_book'](q) and
        (q.get('a'),q.get('b'))==(row.get('a'),row.get('b')) and q.get('market')=='1x2' and q.get('period')=='match' and q.get('unit')=='winner' and
        q.get('selection') in REQUIRED and B['valid_price'](q.get('price')) and q.get('line') in (None,'') and
        q.get('phase')=='source_display' and q.get('stage')=='prematch' and not R['historical'](q) and R['observation_is_current'](q) and
        not R['conflicting_phase'](q) and R['quote_stage'](q)=='prematch' and not q.get('conflict') and not q.get('sourceConflicts'))

def counts(rows,now):
    out=dict(eligible=len(rows),priceA=0,priceX=0,priceB=0,complete=0,freshComplete=0,retainedComplete=0)
    for row in rows:
        prices=row.get('prices')
        info=row.get('priceInfo') or {}
        if not isinstance(info,dict):info={}
        for k,v in zip(('priceA','priceB'),prices if isinstance(prices,list) and len(prices)==2 else [None,None]):
            out[k]+=int(B['valid_price'](v))
        out['priceX']+=int(B['valid_price'](info.get('draw')))
        stamp=B['complete_existing'](row,'football',now)
        if stamp:
            out['complete']+=1
            out['freshComplete' if now-stamp<=dt.timedelta(hours=1) else 'retainedComplete']+=1
    out['freshCoveragePct']=round(100*out['freshComplete']/len(rows),2) if rows else None
    out['completeCoveragePct']=round(100*out['complete']/len(rows),2) if rows else None
    return out

def stage(doc,archive,day,now):
    if doc.get('sport')!='football' or doc.get('date')!=day or not isinstance(doc.get('matches'),list):raise ValueError('Invalid board')
    before=doc['matches']
    result=copy.deepcopy(doc)
    ids=collections.Counter(r.get('id') for r in before)
    rows={r['id']:r for r in result['matches'] if ids[r.get('id')]==1 and eligible(r,day,now)}
    report=dict(date=day,archiveAvailable=False,before=counts(list(rows.values()),now),filled=0,freshFilled=0,retainedFilled=0,conflictingGroups=0,partialGroups=0,protectedExisting=0,evidence=[],networkRequests=0,canonicalWrites=0)
    report['filledByProvider']={}
    report['crossProviderLegsAccepted']=0
    groups=collections.defaultdict(lambda:collections.defaultdict(list))
    identities=collections.defaultdict(set)
    valid=isinstance(archive,dict) and archive.get('sport')=='football' and archive.get('date')==day and isinstance(archive.get('records'),list)
    report['archiveAvailable']=valid
    for q in archive['records'] if valid else []:
        if not isinstance(q,dict):continue
        r=rows.get(q.get('matchId'))
        if not r:continue
        native=B['native_football_leg'](r,q,now,allow_retained=True)
        cross=not native and approved_cross_provider_leg(r,q,now)
        if not native and not cross:continue
        report['crossProviderLegsAccepted']+=int(cross)
        stamp=R['instant'](q['checkedAt']);book=R['named_book'](q)
        key=(r['id'],q['provider'],book,stamp,q['source'],q['sourceMatchId'],q['phase'],q['stage'],q['observationBasis'],q.get('sourceMarketGroupId'))
        groups[key][q['selection']].append(q)
        identities[key[:4]].add(key[4:])
    best={}
    for key,legs in groups.items():
        mid,provider,book,stamp,source,sid,phase,stage_name,basis,group_id=key
        if len(identities[key[:4]])!=1 or any(len({q['price'] for q in leg})!=1 for leg in legs.values()):
            report['conflictingGroups']+=1;continue
        if set(legs)!=REQUIRED:
            report['partialGroups']+=1;continue
        one={k:v[0] for k,v in legs.items()}
        if any(q.get(k)!=one['A'].get(k) for ls in legs.values() for q in ls for k in ('dailyBinding','teamIds','sourceTeamIds','sourceIdentityBasis','sourceReversed','sourceMarketGroupId')):
            report['conflictingGroups']+=1;continue
        if provider=='MoviOdds' and len({q.get('sourceSelectionId') for q in one.values()})!=3:
            report['conflictingGroups']+=1;continue
        order=(stamp,provider,book,source)
        if mid not in best or best[mid][0]<order:best[mid]=(order,one)
    for mid,(order,one) in best.items():
        r=rows[mid]
        # Recovery only: do not change any retained observation, even a partial one.
        if not B['empty_football_price'](r):
            report['protectedExisting']+=1;continue
        stamp,provider,book,source=order
        retained=now-stamp>dt.timedelta(hours=1)
        a,x,b=(one[k] for k in ('A','X','B'))
        info=dict(market='match_winner',sides=[dict(price=q['price'],bookmaker=q['bookmaker']) for q in (a,b)],
                  draw=x['price'],drawBookmaker=x['bookmaker'],provider=provider,source=source,checkedAt=stamp.isoformat(),
                  sourceMatchId=a['sourceMatchId'],rowBinding=copy.deepcopy(a['dailyBinding']),phase=a['phase'],
                  stage='prematch',period='match',observationBasis=a['observationBasis'],identityVerified=True,sameBookmaker=True,dailyArchiveBridge=True)
        for k in ('teamIds','sourceTeamIds'):
            if k in a:info[k]=copy.deepcopy(a[k])
        if retained:info['retainedPrematch']=True
        r['prices']=[a['price'],b['price']];r['priceInfo']=info;r['priceQuotes']=[copy.deepcopy(info)]
        r['priceCheck']=dict(status='retained_prematch' if retained else 'ok',source=source,checkedAt=info['checkedAt'])
        if not B['complete_existing'](r,'football',now):raise ValueError('Invalid staged projection')
        report['filledByProvider'][provider]=report['filledByProvider'].get(provider,0)+1
        report['filled']+=1;report['retainedFilled' if retained else 'freshFilled']+=1
        report['evidence'].append(dict(matchId=mid,provider=provider,source=source,checkedAt=info['checkedAt'],fresh=not retained,bookmaker=book))
    allowed={'prices','priceInfo','priceQuotes','priceCheck'}
    for old,new in zip(before,result['matches']):
        if {k:v for k,v in old.items() if k not in allowed}!={k:v for k,v in new.items() if k not in allowed}:raise ValueError('Non-odds mutation')
        if old!=new and not B['empty_football_price'](old):raise ValueError('Existing odds changed')
    report['after']=counts(list(rows.values()),now)
    if report['after']['complete']<report['before']['complete']:raise ValueError('Coverage regression')
    return result,report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--days',type=int,choices=range(1,15),default=3);p.add_argument('--stage',action='store_true');args=p.parse_args()
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(TZ).date();inputs={}
    def read(path):
        if not path.exists():return None
        b=path.read_bytes();inputs[path]=hashlib.sha256(b).hexdigest()
        return json.loads(gzip.decompress(b))
    out=pathlib.Path(tempfile.mkdtemp(prefix='rallybook-football-odds-')) if args.stage else None
    days=[];missing=[]
    for i in range(args.days):
        day=(today+dt.timedelta(days=i)).isoformat()
        board=read(ROOT/'dist/sports-daily/football'/(day+'.json.gz'))
        if board is None:missing.append(day);continue
        archive=read(ROOT/'dist/odds-history/football'/(day+'.json.gz'))
        staged,report=stage(board,archive,day,now);days.append(report)
        if out:
            target=out/(day+'.json.gz');tmp=target.with_suffix('.tmp')
            tmp.write_bytes(gzip.compress(json.dumps(staged,ensure_ascii=False,separators=(',',':')).encode(),mtime=0));tmp.replace(target)
    for path,sha in inputs.items():
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:raise ValueError('Input changed')
    totals={side:{k:sum(d[side][k] for d in days) for k in ('eligible','priceA','priceX','priceB','complete','freshComplete','retainedComplete')} for side in ('before','after')}
    for x in totals.values():x['freshCoveragePct']=round(100*x['freshComplete']/x['eligible'],2) if x['eligible'] else None
    print(json.dumps(dict(checkedAt=now.isoformat(),targetPct=90,days=days,missingDates=missing,totals=totals,filled=sum(d['filled'] for d in days),freshFilled=sum(d['freshFilled'] for d in days),retainedFilled=sum(d['retainedFilled'] for d in days),inputFilesVerified=len(inputs),stagedDirectory=str(out) if out else None,networkRequests=0,canonicalWrites=0,publicationAuthorized=False),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
