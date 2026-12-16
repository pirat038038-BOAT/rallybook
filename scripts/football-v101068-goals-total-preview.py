"""Full-match goal total proof preview and conservative daily evidence projection."""
import collections
import datetime as dt
import math
import pathlib
import runpy

B=runpy.run_path(str(pathlib.Path(__file__).with_name('bridge-daily-odds.py')))
R=B['R']
def token(v):
    return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in ('0','-1','none','null','undefined','unknown','tbd','n/a','-')
def quarter(v):
    return type(v) in (int,float) and math.isfinite(v) and 0<=v<=100 and v*4==round(v*4)
def eligible(row,now):
    kick=R['instant'](row.get('start'))
    return bool(kick and not row.get('sourceConflicts') and not row.get('supplemental') and row.get('kickoffConfirmed') is not False and not B['PENDING_ESPN'](row)
        and (row.get('status')=='scheduled' and kick>now or row.get('status')=='live' and dt.timedelta(0)<=now-kick<=dt.timedelta(hours=4)))
def leg(row,q,now,allow_retained=False):
    keys={'id','provider','aId','bId','start'}
    binding=q.get('dailyBinding')
    if not isinstance(binding,dict) or set(binding)!=keys or any(not token(row.get(k)) or binding[k]!=row[k] for k in keys) or row['aId']==row['bId']:return False
    if (q.get('a'),q.get('b'))!=(row.get('a'),row.get('b')) or not row.get('a') or row['a']==row.get('b') or not row.get('b'):return False
    if q.get('provider')!='MoviOdds' or (q.get('source'),q.get('observationBasis'))!=B['FOOTBALL_QUOTE_SOURCES']['MoviOdds'] or q.get('sourceIdentityBasis')!='unique_exact_league_team_kickoff':return False
    if q.get('market')!='totals' or q.get('sourceMarketName') not in ('alternative total goals','goals over/under','goal line','alternative goal line','match goals') or q.get('unit')!='goals' or not quarter(q.get('line')) or not quarter(q.get('sourceTotalLine')) or q['line']!=q['sourceTotalLine']:return False
    if q.get('sourceTotalSide') not in ('Over','Under') or q.get('selection')!=q['sourceTotalSide'] or type(q.get('sourceReversed')) is not bool or not all(token(q.get(k)) for k in ('sourceMatchId','sourceSelectionId','sourceMarketGroupId')):return False
    stamp=R['instant'](q.get('checkedAt'))
    return bool(stamp and dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=24 if allow_retained and row['status']=='scheduled' else 1) and B['active_double_chance_leg'](row,q,now)
        and q.get('phase')==('source_display' if row['status']=='scheduled' else 'live') and not R['historical'](q) and not R['conflicting_phase'](q)
        and B['valid_price'](q.get('price')) and R['named_book'](q))
def valid_fixture(row,now):
    return (eligible(row,now) and all(token(row.get(k)) for k in ('id','provider','aId','bId','a','b'))
        and row['aId']!=row['bId'] and row['a'].strip().casefold()!=row['b'].strip().casefold())

def demand(board,day,now):
    """Measure the selected daily line, not merely the archive's line count."""
    safeguard=runpy.run_path(str(pathlib.Path(__file__).with_name('football-v10107-retained-market-safeguard.py')))
    rows=[r for r in board['matches'] if isinstance(r,dict)]
    counts=collections.Counter(r.get('id') for r in rows)
    out=collections.Counter(eligible=0,verifiedFresh=0,verifiedRetained=0,legacyOrUnverified=0,missing=0)
    leagues=collections.defaultdict(lambda:collections.Counter(eligible=0,verifiedFresh=0,verifiedRetained=0,legacyOrUnverified=0,missing=0))
    for row in rows:
        if counts[row.get('id')]!=1 or row.get('date')!=day or not valid_fixture(row,now):continue
        key=tuple(str(row.get(k) or 'Unknown') for k in ('country','competition','gender'))
        out['eligible']+=1;leagues[key]['eligible']+=1
        q=row.get('goalsTotalQuote')
        if safeguard['valid'](row,q,'totals',now):
            stamp=R['instant'](q['checkedAt'])
            category='verifiedFresh' if now-stamp<=dt.timedelta(hours=1) else 'verifiedRetained'
        elif q:category='legacyOrUnverified'
        else:category='missing'
        out[category]+=1;leagues[key][category]+=1
    def summary(counts):
        n=counts['eligible'];fresh=counts['verifiedFresh'];stored=fresh+counts['verifiedRetained']
        return dict(counts,verifiedFreshPct=round(100*fresh/n,2) if n else None,verifiedStoredPct=round(100*stored/n,2) if n else None,
            freshPairsTo90=max(0,(9*n+9)//10-fresh) if n else None,storedPairsTo90=max(0,(9*n+9)//10-stored) if n else None)
    by_league=[dict(country=k[0],competition=k[1],gender=k[2],**summary(v)) for k,v in leagues.items()]
    by_league.sort(key=lambda x:(-x['freshPairsTo90'],-x['eligible'],x['country'],x['competition'],x['gender']))
    return dict(summary(out),byLeague=by_league)

def preview(board,archive,day,now,include_candidates=False,allow_retained=False):
    if not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):raise ValueError('invalid board')
    rows=[r for r in board['matches'] if isinstance(r,dict)]
    counts=collections.Counter(r.get('id') for r in rows)
    fixtures={r['id']:r for r in rows if token(r.get('id')) and counts[r['id']]==1 and r.get('date')==day and valid_fixture(r,now)}
    result=dict(date=day,eligible=len(fixtures),stored=sum(bool(r.get('goalsTotalQuote')) for r in fixtures.values()),archiveAvailable=False,
        verifiedFixtures=0,verifiedLines=0,verifiedFreshMissing=0,verifiedFreshFixtures=0,verifiedFreshLines=0,verifiedRetainedOnlyFixtures=0,verifiedRetainedOnlyLines=0,reasons={},networkRequests=0,canonicalWrites=0)
    if include_candidates:result['candidates']=[]
    if not isinstance(archive,dict) or archive.get('sport')!='football' or archive.get('date')!=day or not isinstance(archive.get('records'),list):return result
    result['archiveAvailable']=True
    groups=collections.defaultdict(list);observed=collections.defaultdict(list);reasons=collections.Counter()
    for q in archive['records']:
        if not isinstance(q,dict) or q.get('market')!='totals' or q.get('provider')!='MoviOdds' or q.get('matchId') not in fixtures:continue
        row=fixtures[q['matchId']];t=R['instant'](q.get('checkedAt'));book=R['named_book'](q)
        if not t or not book or not quarter(q.get('line')) or q.get('selection') not in ('Over','Under'):continue
        obs=(row['id'],t,book,q['line'])
        observed[obs].append(q)
        if not leg(row,q,now,allow_retained):
            reasons['unverified_leg']+=1;continue
        groups[obs+(q['sourceMatchId'],q['sourceMarketGroupId'],q['sourceReversed'],q['period'],q['stage'],q['sourceMarketName'])].append(q)
    accepted=set();lines=set();fresh=set();fresh_lines=set()
    for key,qs in groups.items():
        mid,t,book,line,sid,gid,rev,period,stage,name=key
        sides=collections.defaultdict(set)
        for q in qs:sides[q['selection']].add((q['price'],q['sourceSelectionId']))
        if set(sides)!={'Over','Under'} or any(len(v)!=1 for v in sides.values()):
            reasons['partial_or_conflicting_pair']+=1;continue
        values={k:next(iter(v)) for k,v in sides.items()}
        if values['Over'][1]==values['Under'][1]:
            reasons['duplicate_selection_id']+=1;continue
        if any(str(q.get('sourceMatchId'))!=sid or q.get('period')!=period or q.get('stage')!=stage or q.get('price')!=values[q['selection']][0] or q.get('sourceMarketGroupId') not in (None,'',gid) or q.get('sourceSelectionId') not in (None,'',values[q['selection']][1]) or q.get('sourceMarketName') not in (None,'',name) or ('sourceReversed' in q and q['sourceReversed']!=rev) or ('dailyBinding' in q and q['dailyBinding']!=qs[0]['dailyBinding']) or ('sourceTotalLine' in q and q['sourceTotalLine']!=line) or ('sourceTotalSide' in q and q['sourceTotalSide']!=q['selection']) or q.get('identityVerified') is False or q.get('conflict') or q.get('sourceConflicts') for q in observed[key[:4]]):
            reasons['conflicting_observation']+=1;continue
        accepted.add(mid);lines.add((mid,line))
        is_fresh=now-t<=dt.timedelta(hours=1)
        if is_fresh:fresh.add(mid);fresh_lines.add((mid,line))
        if include_candidates:
            result['candidates'].append(dict(matchId=mid,quote=dict(prices={k:v[0] for k,v in values.items()},line=line,
                checkedAt=t.isoformat(),bookmaker=book,provider='MoviOdds',sourceMatchId=sid,period=period,stage=stage,
                identityVerified=True,dailyBinding=dict(qs[0]['dailyBinding']),sourceIdentityBasis='unique_exact_league_team_kickoff',
                sourceMarketName=name,sourceReversed=rev,sourceMarketGroupId=gid,
                sourceSelectionIds={k:v[1] for k,v in values.items()},observationBasis='market_polled_at',source=qs[0]['source'])))
            if not is_fresh:result['candidates'][-1]['quote']['retainedPrematch']=True
    result.update(verifiedFixtures=len(accepted),verifiedLines=len(lines),verifiedFreshMissing=sum(not fixtures[mid].get('goalsTotalQuote') for mid in fresh),verifiedFreshFixtures=len(fresh),verifiedFreshLines=len(fresh_lines),verifiedRetainedOnlyFixtures=len(accepted-fresh),verifiedRetainedOnlyLines=len(lines-fresh_lines),reasons=dict(reasons))
    return result


def apply(board,archive,day,now,prior=None):
    """Promote only independently verified current pairs; leave the legacy path intact."""
    prior=prior or {}
    report=preview(board,archive,day,now,include_candidates=True,allow_retained=True)
    candidates=collections.defaultdict(list)
    for item in report.pop('candidates'):candidates[item['matchId']].append(item['quote'])
    stats=dict(eligible=report['eligible'],verifiedFixtures=report['verifiedFixtures'],verifiedLines=report['verifiedLines'],
               selected=0,filled=0,refreshed=0,evidenceAttached=0,blockedNewerOrDifferent=0,ambiguous=0,
               freshSelected=0,retainedPrematchSelected=0,verifiedFreshFixtures=report['verifiedFreshFixtures'],verifiedFreshLines=report['verifiedFreshLines'],
               verifiedRetainedOnlyFixtures=report['verifiedRetainedOnlyFixtures'],verifiedRetainedOnlyLines=report['verifiedRetainedOnlyLines'])
    fields=('prices','line','bookmaker','provider','sourceMatchId','period','stage')
    def same(a,b):
        return isinstance(a,dict) and all(k in a and a[k]==b[k] for k in fields) and R['instant'](a.get('checkedAt'))==R['instant'](b['checkedAt'])
    def safe(old,q):
        if old is None:return True
        if not isinstance(old,dict) or not all(k in old for k in fields):return False
        t=R['instant'](old.get('checkedAt'));new=R['instant'](q['checkedAt'])
        if t==new and any(k in old and old[k]!=q.get(k) for k in ('dailyBinding','sourceMarketGroupId','sourceSelectionIds','sourceReversed','sourceMarketName')):return False
        return bool(t and (t<new or same(old,q)))
    for row in board['matches']:
        options=candidates.get(row.get('id'))
        if not options:continue
        old=row.get('goalsTotalQuote');previous=prior.get(row['id'])
        latest=max(R['instant'](q['checkedAt']) for q in options)
        pool=[q for q in options if R['instant'](q['checkedAt'])==latest]
        # Keep the actual displayed line if it can be verified at that clock.
        # Otherwise only select a unique most-balanced complete line.
        matching=[q for q in pool if same(old,q) or same(previous,q)]
        if matching:pool=matching
        else:
            rank=lambda q:abs(q['prices']['Over']-q['prices']['Under'])
            best=min(rank(q) for q in pool)
            pool=[q for q in pool if rank(q)==best]
        if len(pool)!=1:
            stats['ambiguous']+=1;continue
        q=pool[0]
        retained=q.get('retainedPrematch') is True
        if retained and any(v is not None and not same(v,q) for v in (old,previous)):
            stats['blockedNewerOrDifferent']+=1;continue
        if not safe(old,q) or not safe(previous,q):
            stats['blockedNewerOrDifferent']+=1;continue
        stats['selected']+=1
        stats['retainedPrematchSelected' if retained else 'freshSelected']+=1
        if old==q:continue
        if old is None:stats['filled']+=1
        elif same(old,q):stats['evidenceAttached']+=1
        else:stats['refreshed']+=1
        row['goalsTotalQuote']=q
    stats['demand']=demand(board,day,now)
    return stats
