"""Full-match goals parity preview and conservative daily recovery."""
import collections
import datetime as dt
import pathlib
import runpy

B=runpy.run_path(str(pathlib.Path(__file__).with_name('bridge-daily-odds.py')))
R=B['R']
def token(v):
    return isinstance(v,str) and bool(v.strip()) and v.strip().casefold() not in ('0','-1','none','null','undefined','unknown','tbd','n/a','-')
def eligible(row,now):
    kick=R['instant'](row.get('start'))
    return bool(kick and not row.get('sourceConflicts') and not row.get('supplemental') and row.get('kickoffConfirmed') is not False and not B['PENDING_ESPN'](row)
        and (row.get('status')=='scheduled' and kick>now or row.get('status')=='live' and dt.timedelta(0)<=now-kick<=dt.timedelta(hours=4)))
def leg(row,q,now):
    keys={'id','provider','aId','bId','start'}
    binding=q.get('dailyBinding')
    if not isinstance(binding,dict) or set(binding)!=keys or any(not token(row.get(k)) or binding[k]!=row[k] for k in keys) or row['aId']==row['bId']:return False
    if (q.get('a'),q.get('b'))!=(row.get('a'),row.get('b')) or not row.get('a') or row['a']==row.get('b') or not row.get('b'):return False
    if q.get('provider')!='MoviOdds' or (q.get('source'),q.get('observationBasis'))!=B['FOOTBALL_QUOTE_SOURCES']['MoviOdds'] or q.get('sourceIdentityBasis')!='unique_exact_league_team_kickoff':return False
    if q.get('market')!='oddEven' or q.get('sourceMarketName') not in ('goals odd/even','total goals odd/even') or q.get('unit')!='goals' or q.get('line') not in (None,''):return False
    if q.get('sourceParitySide') not in ('Odd','Even') or q.get('selection')!=q['sourceParitySide'] or type(q.get('sourceReversed')) is not bool or not all(token(q.get(k)) for k in ('sourceMatchId','sourceSelectionId','sourceMarketGroupId')):return False
    stamp=R['instant'](q.get('checkedAt'))
    return bool(stamp and dt.timedelta(0)<=now-stamp<=dt.timedelta(hours=1) and B['active_double_chance_leg'](row,q,now)
        and q.get('phase')==('source_display' if row['status']=='scheduled' else 'live') and not R['historical'](q) and not R['conflicting_phase'](q)
        and B['valid_price'](q.get('price')) and R['named_book'](q))
def preview(board,archive,day,now,include_candidates=False):
    if not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):raise ValueError('invalid board')
    rows=[r for r in board['matches'] if isinstance(r,dict)]
    counts=collections.Counter(r.get('id') for r in rows)
    fixtures={r['id']:r for r in rows if token(r.get('id')) and counts[r['id']]==1 and r.get('date')==day and eligible(r,now)}
    result=dict(date=day,eligible=len(fixtures),stored=sum(bool(r.get('goalsParityQuote')) for r in fixtures.values()),archiveAvailable=False,
        verifiedFixtures=0,verifiedPairs=0,verifiedFreshMissing=0,reasons={},networkRequests=0,canonicalWrites=0)
    if include_candidates:result['candidates']=[]
    if not isinstance(archive,dict) or archive.get('sport')!='football' or archive.get('date')!=day or not isinstance(archive.get('records'),list):return result
    result['archiveAvailable']=True
    groups=collections.defaultdict(list);observed=collections.defaultdict(list);reasons=collections.Counter()
    for q in archive['records']:
        if not isinstance(q,dict) or q.get('market')!='oddEven' or q.get('provider')!='MoviOdds' or q.get('matchId') not in fixtures:continue
        row=fixtures[q['matchId']];t=R['instant'](q.get('checkedAt'));book=R['named_book'](q)
        if not t or not book or q.get('line') not in (None,'') or q.get('selection') not in ('Odd','Even'):continue
        obs=(row['id'],t,book)
        observed[obs].append(q)
        if not leg(row,q,now):
            reasons['unverified_leg']+=1;continue
        groups[obs+(q['sourceMatchId'],q['sourceMarketGroupId'],q['sourceReversed'],q['period'],q['stage'],q['sourceMarketName'])].append(q)
    accepted=set();pairs=0
    for key,qs in groups.items():
        mid,t,book,sid,gid,rev,period,stage,name=key
        sides=collections.defaultdict(set)
        for q in qs:sides[q['selection']].add((q['price'],q['sourceSelectionId']))
        if set(sides)!={'Odd','Even'} or any(len(v)!=1 for v in sides.values()):
            reasons['partial_or_conflicting_pair']+=1;continue
        values={k:next(iter(v)) for k,v in sides.items()}
        if values['Odd'][1]==values['Even'][1]:
            reasons['duplicate_selection_id']+=1;continue
        if any(str(q.get('sourceMatchId'))!=sid or q.get('period')!=period or q.get('stage')!=stage or q.get('price')!=values[q['selection']][0] or q.get('sourceMarketGroupId') not in (None,'',gid) or q.get('sourceSelectionId') not in (None,'',values[q['selection']][1]) or q.get('sourceMarketName') not in (None,'',name) or ('sourceReversed' in q and q['sourceReversed']!=rev) or ('dailyBinding' in q and q['dailyBinding']!=qs[0]['dailyBinding']) or q.get('identityVerified') is False or q.get('conflict') or q.get('sourceConflicts') for q in observed[key[:3]]):
            reasons['conflicting_observation']+=1;continue
        accepted.add(mid);pairs+=1
        if include_candidates:
            result['candidates'].append(dict(matchId=mid,quote=dict(prices={k:v[0] for k,v in values.items()},
                checkedAt=t.isoformat(),bookmaker=book,provider='MoviOdds',sourceMatchId=sid,period=period,stage=stage,
                identityVerified=True,dailyBinding=dict(qs[0]['dailyBinding']),sourceIdentityBasis='unique_exact_league_team_kickoff',
                sourceMarketName=name,sourceReversed=rev,sourceMarketGroupId=gid,
                sourceSelectionIds={k:v[1] for k,v in values.items()},observationBasis='market_polled_at',source=qs[0]['source'])))
    result.update(verifiedFixtures=len(accepted),verifiedPairs=pairs,verifiedFreshMissing=sum(not fixtures[mid].get('goalsParityQuote') for mid in accepted),reasons=dict(reasons))
    return result



def apply(board,archive,day,now):
    """Add a verified full-match pair only; never erase a prior observation."""
    report=preview(board,archive,day,now,include_candidates=True)
    candidates=collections.defaultdict(list)
    for item in report.pop('candidates'):candidates[item['matchId']].append(item['quote'])
    stats=dict(eligible=report['eligible'],verifiedFixtures=report['verifiedFixtures'],verifiedPairs=report['verifiedPairs'],
               selected=0,filled=0,refreshed=0,evidenceAttached=0,blockedNewerOrDifferent=0,ambiguous=0)
    fields=('prices','bookmaker','provider','sourceMatchId','period','stage')
    def same(a,b):
        return isinstance(a,dict) and all(k in a and a[k]==b[k] for k in fields) and R['instant'](a.get('checkedAt'))==R['instant'](b['checkedAt'])
    for row in board['matches']:
        if not isinstance(row,dict):continue
        options=candidates.get(row.get('id'))
        if not options:continue
        old=row.get('goalsParityQuote')
        latest=max(R['instant'](q['checkedAt']) for q in options)
        pool=[q for q in options if R['instant'](q['checkedAt'])==latest]
        # No arbitrary bookmaker preference for simultaneous observations.
        if len(pool)!=1:
            stats['ambiguous']+=1;continue
        q=pool[0]
        if old is not None:
            t=R['instant'](old.get('checkedAt')) if isinstance(old,dict) else None
            if not t or not all(k in old for k in fields) or t>latest or (t==latest and not same(old,q)):
                stats['blockedNewerOrDifferent']+=1;continue
        stats['selected']+=1
        if old==q:continue
        if old is None:stats['filled']+=1
        elif same(old,q):stats['evidenceAttached']+=1
        else:stats['refreshed']+=1
        row['goalsParityQuote']=q
    return stats
