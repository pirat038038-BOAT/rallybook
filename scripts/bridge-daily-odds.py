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
    if sport=='badminton' and (q.get('identityVerified') is not True or q.get('rowBinding') and q['rowBinding']!={k:row.get(k) for k in ('id','aId','bId','start')} or [v.get('price') for v in s if isinstance(v,dict)]!=row.get('prices')):return None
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
    if sport=='badminton':
        projector=runpy.run_path(str(ROOT/'scripts/sync-badminton-daily-odds.py'))
        stats=projector['apply'](doc,archive,now)
        result['candidateMatches']=stats['eligiblePairs']
        result['updated']=stats['updatedMatches']
        result['filledOrCompleted']=stats['filledMatches']
        result['refreshed']=stats['refreshedMatches']
        result['archiveEvidenceChanged']=stats['changes']>0
        result['newerRetained']=stats['newerRetained']
        result['updatedByProvider']={'MoviOdds':stats['updatedMatches']} if stats['updatedMatches'] else {}
        result['completeRecentAfter']=sum(recent(r) for r in eligible.values())
        result['eligibleWithoutRecentPrice']=len(eligible)-result['completeRecentAfter']
        return result
    market='1x2' if sport=='football' else 'moneyline';required={'A','X','B'} if sport=='football' else {'A','B'}
    groups={}
    for q in archive['records']:
        if not isinstance(q,dict) or q.get('matchId') not in eligible or not isinstance(q.get('provider'),str) or q.get('provider') not in PROVIDERS.get(sport,set()):continue
        row=eligible[q['matchId']]
        # Archive producers already bind fixture IDs and side orientation.
        # Also require exact ordered published names: no fuzzy or reverse join here.
        if q.get('a')!=row['a'] or q.get('b')!=row['b'] or q.get('market')!=market or q.get('period')!='match' or q.get('unit')!='winner' or q.get('line') not in (None,'') or q.get('selection') not in required or not valid_price(q.get('price')):continue
        t=R['instant'](q.get('checkedAt'));book=R['named_book'](q);source=q.get('source')
        if not t or not 0<=(now-t).total_seconds()<=3600 or not book or not isinstance(source,str) or not source.startswith('https://') or R['historical'](q) or not R['observation_is_current'](q) or R['quote_stage'](q)=='inplay' or q.get('identityVerified') is False:continue
        if q.get('observationBasis') not in ('market_polled_at','provider_snapshot_update'):continue
        if q['provider'] in ('API-Basketball','API-Volleyball'):
            # Only the existing, opt-in, publication-approved archive adapter.
            if source!='https://api-sports.io/sports/'+sport or q.get('observationBasis')!='provider_snapshot_update' or not R['valid_id'](q.get('sourceMatchId')):continue
            if q.get('inPlay') is True or R['norm'](q.get('stage')) in ('live','inplay','in_play'):continue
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
        if source_id is not None:info['sourceMatchId']=source_id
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
def live_football_bridge(doc,archive,day,now):
    """Project only explicitly in-play, post-kickoff complete MoviOdds 1X2.
    Keep scheduled counters and existing volleyball live projection independent.
    """
    result={'eligibleLive':0,'candidateLive':0,'updatedLive':0,'completeLiveBefore':0,'completeLiveAfter':0}
    if doc.get('sport')!='football' or doc.get('date')!=day:return result
    rows=doc.get('matches',[]);counts=collections.Counter(r.get('id') for r in rows)
    eligible={}
    for row in rows:
        mid=row.get('id');kick=R['instant'](row.get('start'));checked=R['instant'](row.get('checkedAt'))
        if not mid or counts[mid]!=1 or row.get('date')!=day or row.get('status')!='live' or row.get('sourceConflicts') or not row.get('a') or not row.get('b') or row['a']==row['b'] or not kick or kick>now or not checked or not 0<=(now-checked).total_seconds()<=3600 or checked<kick:continue
        eligible[mid]=(row,kick)
    result['eligibleLive']=len(eligible)
    def existing(row,kick):
        info=row.get('priceInfo') or {};s=info.get('sides') or [];t=R['instant'](info.get('checkedAt'))
        if not t or not kick<=t<=now or R['historical'](info) or R['quote_stage'](info)!='inplay' or not R['observation_is_current'](info) or info.get('market')!='match_winner' or info.get('identityVerified') is False or info.get('sameBookmaker') is False or len(s)!=2 or not all(isinstance(x,dict) and valid_price(x.get('price')) for x in s):return None
        book=R['named_book'](s[0])
        if not book or R['named_book'](s[1])!=book or R['named_book']({'bookmaker':info.get('drawBookmaker')})!=book or not valid_price(info.get('draw')):return None
        return t
    def recent_count():
        return sum(bool(t and (now-t).total_seconds()<=3600) for row,kick in eligible.values() for t in [existing(row,kick)])
    result['completeLiveBefore']=result['completeLiveAfter']=recent_count()
    if not isinstance(archive,dict) or archive.get('sport')!='football' or archive.get('date')!=day or not isinstance(archive.get('records'),list):return result
    groups={}
    for q in archive['records']:
        if not isinstance(q,dict) or q.get('matchId') not in eligible or q.get('provider')!='MoviOdds':continue
        row,kick=eligible[q['matchId']]
        if q.get('a')!=row['a'] or q.get('b')!=row['b'] or q.get('market')!='1x2' or q.get('period')!='match-inplay' or q.get('unit')!='winner' or q.get('line') not in (None,'') or q.get('selection') not in ('A','X','B') or not valid_price(q.get('price')) or q.get('identityVerified') is False:continue
        t=R['instant'](q.get('checkedAt'));quoted=R['instant'](q.get('quotedAt'));source=q.get('source');book=R['named_book'](q);sid=q.get('sourceMatchId')
        if not t or not quoted or not kick<=quoted<=t<=now or (now-t).total_seconds()>3600 or q.get('observationBasis')!='market_polled_at' or R['quote_stage'](q)!='inplay' or R['historical'](q) or not book or not isinstance(source,str) or not source.startswith('https://moviodds.com/') or not isinstance(sid,str) or not sid.strip():continue
        key=(row['id'],book,source,t,sid)
        groups.setdefault(key,{}).setdefault(q['selection'],[]).append(q)
    candidates=collections.defaultdict(list)
    for (mid,book,source,t,sid),legs in groups.items():
        if set(legs)!={'A','X','B'} or any(len({q['price'] for q in qs})!=1 for qs in legs.values()):continue
        candidates[mid].append((t,book,source,sid,legs))
    for mid,options in candidates.items():
        # Contradictory source fixture identities must remain unresolved.
        if len({x[3] for x in options})!=1:continue
        t,book,source,sid,legs=max(options,key=lambda x:x[:4])
        result['candidateLive']+=1
        row,kick=eligible[mid];old=existing(row,kick)
        if old and old>=t:continue
        one={k:v[0] for k,v in legs.items()}
        info={'market':'match_winner','period':'match-inplay','sides':[{'price':one[k]['price'],'bookmaker':one[k]['bookmaker']} for k in ('A','B')],'sameBookmaker':True,'provider':'MoviOdds','source':source,'sourceMatchId':sid,'checkedAt':t.isoformat(),'phase':'live','stage':'inplay','inPlay':True,'observationBasis':'market_polled_at','dailyArchiveBridge':True,'dailyLiveArchiveBridge':True,'draw':one['X']['price'],'drawBookmaker':one['X']['bookmaker']}
        row['prices']=[s['price'] for s in info['sides']];row['priceInfo']=info
        row['priceQuotes']=[q for q in (row.get('priceQuotes') or []) if not (q.get('dailyLiveArchiveBridge') is True and q.get('provider')=='MoviOdds' and (q.get('sides') or [{}])[0].get('bookmaker')==info['sides'][0]['bookmaker'])]+[info]
        row['priceCheck']={'status':'ok','source':source,'checkedAt':t.isoformat()}
        result['updatedLive']+=1
    result['completeLiveAfter']=recent_count()
    return result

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
        for offset in (0,1,2):
            day=(today+dt.timedelta(days=offset)).isoformat();path=D/'sports-daily'/sport/(day+'.json.gz')
            doc=read(path)
            if doc is None:continue
            archive=read(D/'odds-history'/sport/(day+'.json.gz'))
            stats=bridge(doc,archive,sport,day,now)
            if sport=='football':stats['liveRecovery']=live_football_bridge(doc,archive,day,now)
            if stats['updated'] or stats.get('archiveEvidenceChanged') or stats.get('liveRecovery',{}).get('updatedLive'):
                doc['archiveOddsBridgedAt']=now.isoformat();save(path,doc)
            report['sports'][sport][day]=stats
    p=D/'sports-daily/archive-odds-bridge-health.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')));tmp.replace(p)
    print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=='__main__':
    with runpy.run_path(str(ROOT/'scripts/refresh-lock.py'))['exclusive']('sports-writer') as acquired:
        if acquired:main()
        else:print('Skipped: another sports writer is active',flush=True)
