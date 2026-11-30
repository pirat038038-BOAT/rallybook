"""Publish validated supplemental winner observations to the daily board.
No new requests. No fixture creation, result changes, or fabricated timestamps.
"""
import datetime as dt,gzip,json,pathlib,runpy,collections
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1];D=ROOT/'dist'
R=runpy.run_path(str(ROOT/'scripts/report-odds-freshness.py'))
SPORTS=('football','basketball','volleyball','badminton')
PROVIDERS={'football':{'MoviOdds','API-Football'},'basketball':{'MoviOdds','API-Basketball'},'volleyball':{'MoviOdds','API-Volleyball'},'badminton':{'MoviOdds'}}
def valid_price(v):return type(v) in (int,float) and 1<v<100000
def complete_existing(row,sport,now):
    q=row.get('priceInfo') or {};s=q.get('sides') or []
    t=R['instant'](q.get('checkedAt'))
    if not t or t>now or R['historical'](q) or not R['observation_is_current'](q) or R['quote_stage'](q)=='inplay' or q.get('market')!='match_winner' or q.get('identityVerified') is False or len(s)!=2 or not all(isinstance(x,dict) and valid_price(x.get('price')) for x in s):return None
    name=R['named_book'](s[0])
    if not name or R['named_book'](s[1])!=name or q.get('sameBookmaker') is False:return None
    if sport=='football' and (not valid_price(q.get('draw')) or R['named_book']({'bookmaker':q.get('drawBookmaker')})!=name):return None
    return t
def bridge(doc,archive,sport,day,now):
    rows=doc.get('matches',[]);counts=collections.Counter(r.get('id') for r in rows)
    result={'fixtures':len(rows),'eligibleScheduled':0,'updated':0,'filledOrCompleted':0,'refreshed':0,'archiveAvailable':False,'completeRecentBefore':None,'completeRecentAfter':None,'eligibleWithoutRecentPrice':None,'candidateMatches':0,'updatedByProvider':{}}
    if doc.get('sport')!=sport or doc.get('date')!=day:return result
    eligible={r['id']:r for r in rows if r.get('id') and counts[r['id']]==1 and r.get('date')==day and r.get('status')=='scheduled' and not r.get('sourceConflicts') and r.get('a') and r.get('b') and r['a']!=r['b'] and (kick:=R['instant'](r.get('start'))) and kick>now}
    result['eligibleScheduled']=len(eligible)
    def recent(row):
        t=complete_existing(row,sport,now)
        return bool(t and (now-t).total_seconds()<=3600)
    result['completeRecentBefore']=sum(recent(r) for r in eligible.values())
    result['completeRecentAfter']=result['completeRecentBefore']
    result['eligibleWithoutRecentPrice']=len(eligible)-result['completeRecentBefore']
    if not isinstance(archive,dict) or archive.get('sport')!=sport or archive.get('date')!=day or not isinstance(archive.get('records'),list):return result
    result['archiveAvailable']=True
    market='1x2' if sport=='football' else 'moneyline';required={'A','X','B'} if sport=='football' else {'A','B'}
    groups={}
    for q in archive['records']:
        if not isinstance(q,dict) or q.get('matchId') not in eligible or q.get('provider') not in PROVIDERS.get(sport,set()):continue
        row=eligible[q['matchId']]
        # Archive producers already bind fixture IDs and side orientation.
        # Also require exact ordered published names: no fuzzy or reverse join here.
        if q.get('a')!=row['a'] or q.get('b')!=row['b'] or q.get('market')!=market or q.get('period')!='match' or q.get('unit')!='winner' or q.get('line') not in (None,'') or q.get('selection') not in required or not valid_price(q.get('price')):continue
        t=R['instant'](q.get('checkedAt'));book=R['named_book'](q);source=q.get('source')
        if not t or not 0<=(now-t).total_seconds()<=3600 or not book or not isinstance(source,str) or not source.startswith('https://') or R['historical'](q) or not R['observation_is_current'](q) or R['quote_stage'](q)=='inplay' or q.get('identityVerified') is False:continue
        if q.get('observationBasis') not in ('market_polled_at','provider_snapshot_update'):continue
        # API-Sports import is gated upstream by free-plan and publication approval.
        # Accept only explicit source snapshot observations from the scoped adapter.
        if q.get('provider') in ('API-Basketball','API-Volleyball') and (q.get('observationBasis')!='provider_snapshot_update' or source!='https://api-sports.io/sports/'+sport or not q.get('sourceMatchId')):continue
        key=(q['matchId'],q['provider'],book,source,t,q.get('phase'),q.get('stage'),q.get('sourceMatchId'),q.get('observationBasis'))
        groups.setdefault(key,{}).setdefault(q['selection'],[]).append(q)
    best={}
    for key,legs in groups.items():
        if set(legs)!=required or any(len({q['price'] for q in qs})!=1 for qs in legs.values()):continue
        mid,provider,book,source,t,phase,stage,source_id,basis=key
        if mid in best and best[mid][0]>= (t,provider,book,source):continue
        one={k:v[0] for k,v in legs.items()}
        info={'market':'match_winner','sides':[{'price':one[k]['price'],'bookmaker':one[k]['bookmaker']} for k in ('A','B')],'sameBookmaker':True,'provider':provider,'source':source,'checkedAt':t.isoformat(),'phase':phase or 'source_display','observationBasis':basis,'dailyArchiveBridge':True}
        if stage:info['stage']=stage
        if sport=='football':info.update(draw=one['X']['price'],drawBookmaker=one['X']['bookmaker'])
        best[mid]=((t,provider,book,source),info)
    result['candidateMatches']=len(best)
    for mid,(order,info) in best.items():
        row=eligible[mid];old=complete_existing(row,sport,now);t=order[0]
        if old and old>=t:continue
        row['priceInfo']=info;row['prices']=[x['price'] for x in info['sides']]
        quotes=row.get('priceQuotes') or []
        # Keep only the latest bridged observation per provider/book; history stays in the archive.
        row['priceQuotes']=[q for q in quotes if not (q.get('dailyArchiveBridge') is True and q.get('provider')==info['provider'] and (q.get('sides') or [{}])[0].get('bookmaker')==info['sides'][0]['bookmaker'])]+[info]
        row['priceCheck']={'status':'ok','source':info['source'],'checkedAt':info['checkedAt']}
        result['updated']+=1;result['refreshed' if old else 'filledOrCompleted']+=1
        provider=info['provider'];result['updatedByProvider'][provider]=result['updatedByProvider'].get(provider,0)+1
    result['completeRecentAfter']=sum(recent(r) for r in eligible.values())
    result['eligibleWithoutRecentPrice']=len(eligible)-result['completeRecentAfter']
    return result
def basketball_recorded_winners(doc,archive,day,now):
    """Separate historical display field, never a fresh price or a priceCheck success."""
    if doc.get('sport')!='basketball' or doc.get('date')!=day:return 0
    rows=doc.get('matches',[])
    counts=collections.Counter(r.get('id') for r in rows)
    targets={r['id']:r for r in rows if r.get('id') and counts[r['id']]==1 and r.get('date')==day and r.get('a') and r.get('b') and r['a']!=r['b'] and not r.get('sourceConflicts') and r.get('status') in ('scheduled','live','completed') and R['instant'](r.get('start'))}
    if not isinstance(archive,dict) or archive.get('sport')!='basketball' or archive.get('date')!=day or not isinstance(archive.get('records'),list):return 0
    groups={}
    for q in archive['records']:
        if not isinstance(q,dict) or q.get('matchId') not in targets or q.get('provider') not in ('Scores24','MoviOdds','ESPN','GoldEdge','API-Basketball'):continue
        row=targets[q['matchId']]
        if q.get('a')!=row['a'] or q.get('b')!=row['b'] or q.get('market')!='moneyline' or q.get('period')!='match' or q.get('unit')!='winner' or q.get('line') not in (None,'') or q.get('selection') not in ('A','B') or not valid_price(q.get('price')):continue
        if q.get('identityVerified') is False or q.get('phase') not in ('source_display','current','prematch','pre_match') or R['quote_stage'](q)=='inplay' or q.get('inPlay') is True or R['norm'](q.get('stage')) in ('live','inplay','in_play') or R['historical'](q):continue
        t=R['instant'](q.get('checkedAt'));book=R['named_book'](q);source=q.get('source')
        if not t or t>now or t>=R['instant'](row['start']) or not book or not isinstance(source,str) or not source.startswith('https://'):continue
        if q['provider']=='API-Basketball' and (source!='https://api-sports.io/sports/basketball' or q.get('observationBasis')!='provider_snapshot_update' or not q.get('sourceMatchId')):continue
        key=(q['matchId'],q['provider'],book,source,t,q.get('phase'),q.get('stage'),q.get('sourceMatchId'),q.get('observationBasis'))
        groups.setdefault(key,{}).setdefault(q['selection'],[]).append(q)
    best={}
    for key,legs in groups.items():
        if set(legs)!={'A','B'} or any(len({q['price'] for q in v})!=1 for v in legs.values()):continue
        mid,provider,book,source,t,phase,stage,sid,basis=key
        order=(t,provider,book,source)
        if mid in best and best[mid][0]>=order:continue
        best[mid]=(order,{'market':'match_winner','sides':[{'price':legs[k][0]['price'],'bookmaker':legs[k][0]['bookmaker']} for k in ('A','B')],'sameBookmaker':True,'provider':provider,'source':source,'checkedAt':t.isoformat(),'phase':phase,'observationBasis':basis,'recordedOnly':True})
    changed=0
    for row in rows:
        current=row.get('priceInfo') or {}
        has_current=bool(current and len(row.get('prices') or [])==2 and all(valid_price(p) for p in row['prices']))
        info=best[row['id']][1] if not has_current and row.get('id') in targets and row.get('id') in best else None
        if info is not None and row.get('archivedWinnerInfo')!=info:
            row['archivedWinnerInfo']=info;changed+=1
        elif info is None and 'archivedWinnerInfo' in row:
            row.pop('archivedWinnerInfo');changed+=1
    return changed

def basketball_recorded_markets(doc,archive,day,now):
    """Expose complete full-match spread and totals pairs as historical observations."""
    if doc.get('sport')!='basketball' or doc.get('date')!=day:return 0
    if not isinstance(archive,dict) or archive.get('sport')!='basketball' or archive.get('date')!=day or not isinstance(archive.get('records'),list):return 0
    rows=doc.get('matches',[]);counts=collections.Counter(r.get('id') for r in rows)
    targets={r['id']:r for r in rows if r.get('id') and counts[r['id']]==1 and r.get('date')==day and r.get('a') and r.get('b') and r['a']!=r['b'] and not r.get('sourceConflicts') and r.get('status') in ('scheduled','live','completed') and R['instant'](r.get('start'))}
    groups={}
    for q in archive['records']:
        if not isinstance(q,dict) or q.get('matchId') not in targets or q.get('provider') not in ('Scores24','MoviOdds','ESPN','GoldEdge','API-Basketball'):continue
        row=targets[q['matchId']];market=q.get('market');line=q.get('line')
        required={'A','B'} if market=='handicap' else {'Over','Under'} if market=='totals' else set()
        if q.get('a')!=row['a'] or q.get('b')!=row['b'] or q.get('period')!='match' or q.get('unit')!='points' or q.get('selection') not in required or type(line) not in (int,float) or not -1000<line<1000 or (market=='totals' and line<0) or not valid_price(q.get('price')):continue
        if q.get('identityVerified') is False or q.get('inPlay') is True or R['norm'](q.get('stage')) in ('live','inplay','in_play') or R['norm'](q.get('phase')) in ('live','inplay','in_play'):continue
        t=R['instant'](q.get('checkedAt'));book=R['named_book'](q);source=q.get('source');phase=q.get('phase')
        if not t or t>now or not book or not isinstance(source,str) or not source.startswith('https://'):continue
        if phase=='close':
            if row['status']!='completed':continue
        elif phase not in ('source_display','current','prematch','pre_match') or R['historical'](q) or t>=R['instant'](row['start']):continue
        if q['provider']=='API-Basketball' and (source!='https://api-sports.io/sports/basketball' or q.get('observationBasis')!='provider_snapshot_update' or not q.get('sourceMatchId')):continue
        key=(q['matchId'],market,line,q['provider'],book,source,t,phase,q.get('stage'),q.get('sourceMatchId'),q.get('observationBasis'))
        groups.setdefault(key,{}).setdefault(q['selection'],[]).append(q)
    best={}
    for key,legs in groups.items():
        mid,market,line,provider,book,source,t,phase,stage,sid,basis=key
        selections=('A','B') if market=='handicap' else ('Over','Under')
        if set(legs)!=set(selections) or any(len({q['price'] for q in v})!=1 for v in legs.values()):continue
        # Retain one latest complete quote per match/market/line; never join legs.
        k=(mid,market,line);order=(t,provider,book,source)
        if k in best and best[k][0]>=order:continue
        best[k]=(order,{'market':market,'period':'match','unit':'points','line':line,'provider':provider,'bookmaker':legs[selections[0]][0]['bookmaker'],'source':source,'checkedAt':t.isoformat(),'phase':phase,'recordedOnly':True,'prices':{s:legs[s][0]['price'] for s in selections}})
    per=collections.defaultdict(lambda:collections.defaultdict(list))
    for (mid,market,line),(order,info) in best.items():per[mid][market].append((order,info))
    changed=0
    for row in rows:
        values=[]
        if row.get('id') in targets:
            for market in ('handicap','totals'):
                values.extend(info for _,info in sorted(per[row['id']][market],key=lambda x:(x[0],x[1]['line']),reverse=True)[:6])
        if values and row.get('archivedMarketInfo')!=values:
            row['archivedMarketInfo']=values;changed+=1
        elif not values and 'archivedMarketInfo' in row:
            row.pop('archivedMarketInfo');changed+=1
    return changed

def read(path):
    if not path.exists():return None
    return json.loads(gzip.decompress(path.read_bytes()))
def save(path,doc):
    tmp=path.with_suffix('.tmp');tmp.write_bytes(gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0));tmp.replace(path)
def main():
    now=dt.datetime.now(dt.timezone.utc);today=now.astimezone(ZoneInfo('Asia/Bangkok')).date()
    report={'checkedAt':now.isoformat(),'sports':{}}
    for sport in SPORTS:
        report['sports'][sport]={}
        for offset in ((-2,-1,0,1,2) if sport=='basketball' else (0,1,2)):
            day=(today+dt.timedelta(days=offset)).isoformat();path=D/'sports-daily'/sport/(day+'.json.gz')
            doc=read(path)
            if doc is None:continue
            archive=read(D/'odds-history'/sport/(day+'.json.gz'))
            stats=bridge(doc,archive,sport,day,now)
            if sport=='basketball':
                stats['recordedDisplayChanged']=basketball_recorded_winners(doc,archive,day,now)
                stats['recordedDisplayMatches']=sum(bool(r.get('archivedWinnerInfo')) for r in doc['matches'])
                stats['recordedMarketsChanged']=basketball_recorded_markets(doc,archive,day,now)
                stats['recordedMarketMatches']={m:sum(any(q['market']==m for q in r.get('archivedMarketInfo',[])) for r in doc['matches']) for m in ('handicap','totals')}
            if stats['updated'] or stats.get('recordedDisplayChanged') or stats.get('recordedMarketsChanged'):
                doc['archiveOddsBridgedAt']=now.isoformat();save(path,doc)
            report['sports'][sport][day]=stats
    p=D/'sports-daily/archive-odds-bridge-health.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')));tmp.replace(p)
    print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=='__main__':
    with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer') as acquired:
        if acquired:main()
        else:print('Skipped: another sports writer is active',flush=True)
