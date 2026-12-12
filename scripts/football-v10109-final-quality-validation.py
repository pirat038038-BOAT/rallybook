"""Read-only daily fixture quality audit; writes only an optional derived report."""
import argparse
import collections
import datetime as dt
import json
import pathlib
import runpy
ROOT=pathlib.Path(__file__).resolve().parents[1]
A=runpy.run_path(str(ROOT/'scripts/football-v913-column-audit.py'))
MARKETS={'doubleChanceQuote':('1X','12','X2'),'asianHandicapQuote':('A','B'),'goalsTotalQuote':('Over','Under')}
TERMINAL={'completed','cancelled','postponed','abandoned','walkover'}
def token(v):
    return type(v) in (str,int) and str(v).strip().casefold() not in ('','0','-1','-2','unknown','none','null','undefined','tbd','tba','n/a','-','—')
def conflicts(r):
    return bool(r.get('sourceConflicts'))
def audit(board,day,now):
    if not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):
        raise ValueError('wrong football board')
    rows=board['matches']
    ids=collections.Counter(r['id'] for r in rows if isinstance(r,dict) and isinstance(r.get('id'),str) and token(r['id']))
    issues=collections.Counter();gaps=collections.Counter();freshness=collections.Counter()
    by_provider=collections.defaultdict(collections.Counter);samples=[];affected=0
    for r in rows:
        found=set();missing=set()
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not token(r['id']):
            issues['invalid_fixture_id']+=1;affected+=1;continue
        mid=r['id'];provider=r.get('provider') if A['text'](r.get('provider')) else 'Unspecified'
        by_provider[provider]['rows']+=1
        if ids[mid]!=1:found.add('duplicate_fixture_id')
        if r.get('date')!=day:found.add('wrong_fixture_date')
        if r.get('supplemental'):found.add('supplemental_in_canonical_board')
        if conflicts(r):found.add('source_conflict')
        if not all(token(r.get(k)) for k in ('aId','bId')) or str(r.get('aId'))==str(r.get('bId')):found.add('invalid_ordered_team_ids')
        if not all(A['text'](r.get(k)) for k in ('a','b')):missing.add('team_name')
        if not A['text'](r.get('competition')):missing.add('competition')
        if not A['text'](r.get('country')):missing.add('country')
        if r.get('gender') not in ('men','women','mixed'):missing.add('gender')
        kick=A['stamp'](r.get('start'));status=r.get('status')
        if not kick or kick.astimezone(A['TZ']).date().isoformat()!=day:found.add('kickoff_date_unverified')
        elif r.get('kickoffConfirmed') is False:missing.add('confirmed_kickoff')
        elif r.get('time')!=kick.astimezone(A['TZ']).strftime('%H:%M'):found.add('kickoff_time_mismatch')
        stamp=A['stamp'](r.get('checkedAt'))
        age='unverified' if not stamp or stamp>now else 'older_than_hour' if now-stamp>dt.timedelta(hours=1) else 'within_hour'
        if status not in TERMINAL:freshness[age]+=1
        if status=='scheduled' and kick and kick<=now:found.add('scheduled_after_kickoff')
        if status=='completed' and A['pair'](r.get('score')):
            a,b=map(int,r['score']);winner=r.get('winner')
            if winner not in (None,1,2,'draw') or type(winner) is bool:found.add('invalid_winner')
            # Equal regulation scores may be decided by extra time or penalties.
            elif (a>b and winner==2) or (b>a and winner==1) or (a!=b and winner=='draw'):found.add('score_winner_review')
        elif status in ('completed','live'):missing.add('score')
        for side,i in (('A',0),('B',1)):
            st=A['getside'](r.get('standings'),i);overall=A['obj'](A['obj'](st.get('views')).get('overall'))
            def v(k):return overall.get(k) if overall.get(k) is not None else st.get(k)
            for k in ('rank','played','wins','draws','losses','points'):
                x=v(k)
                if x is None:missing.add(k+side)
                elif not (A['number'](x) and int(x)==x and (k=='points' or x>=0) and (k!='rank' or x>0)):found.add('invalid_'+k+side)
                if st.get(k) is not None and overall.get(k) is not None and st[k]!=overall[k]:found.add('standing_view_conflict'+side)
            p,w,d,l=(v(k) for k in ('played','wins','draws','losses'))
            if all(A['count'](x) for x in (p,w,d,l)) and p!=w+d+l:found.add('standing_record_arithmetic'+side)
            gf,ga,gd=(overall.get(k) for k in ('for','against','difference'))
            if all(A['number'](x) for x in (gf,ga,gd)) and gf-ga!=gd:found.add('standing_goal_arithmetic'+side)
        if status not in ('cancelled','postponed','abandoned','walkover'):
            prices=A['seq'](r.get('prices'));q=A['obj'](r.get('priceInfo'))
            for i,side in enumerate(('A','B')):
                if len(prices)!=2 or not A['price'](prices[i]):missing.add('price'+side)
            if not A['price'](q.get('draw')):missing.add('priceX')
            if q:
                t=A['stamp'](q.get('checkedAt'))
                if not t or t>now:found.add('price_timestamp_unverified')
                if status in ('scheduled','live') and t and t<=now and now-t>dt.timedelta(hours=1):found.add('price_older_than_hour')
                binding=q.get('rowBinding')
                if binding is not None and (not isinstance(binding,dict) or any(binding.get(k)!=r.get(k) for k in ('id','aId','bId','start')) or ('provider' in binding and binding['provider']!=r.get('provider'))):found.add('price_binding_mismatch')
            for field,keys in MARKETS.items():
                q=r.get(field)
                if q is None:missing.add(field);continue
                if not isinstance(q,dict):found.add(field+'_malformed');continue
                t=A['stamp'](q.get('checkedAt'));p=A['obj'](q.get('prices'))
                if not t or t>now or not all(A['price'](p.get(k)) for k in keys) or not A['text'](q.get('bookmaker')) or q.get('period') not in ('match','match-inplay') or (q.get('period')=='match-inplay')!=(q.get('stage')=='inplay') or (field!='doubleChanceQuote' and (not A['number'](q.get('line')) or (field=='goalsTotalQuote' and q['line']<0))):found.add(field+'_unverified')
                elif status in ('scheduled','live') and now-t>dt.timedelta(hours=1):found.add(field+'_older_than_hour')
                binding=q.get('dailyBinding')
                if binding is not None and (not isinstance(binding,dict) or any(binding.get(k)!=r.get(k) for k in ('id','provider','aId','bId','start'))):found.add(field+'_binding_mismatch')
        if found:
            affected+=1
            by_provider[provider]['reviewRows']+=1
            if len(samples)<200:samples.append(dict(matchId=mid,provider=provider,codes=sorted(found)))
        if missing:by_provider[provider]['gapRows']+=1
        issues.update(found);gaps.update(missing)
    return dict(date=day,inputRows=len(rows),reviewRows=affected,issues=dict(issues),missingByColumn=dict(gaps),
        nonterminalFixtureFreshness=dict(freshness),byFixtureProvider={k:dict(v) for k,v in sorted(by_provider.items())},
        review=samples,reviewTruncated=affected>len(samples),connectionStatus=board.get('connectionStatus'),
        sourceAttemptedAt=board.get('attemptedAt'),networkRequests=0,canonicalWrites=0,
        basis='Review signals only; gaps, timestamp age and structural discrepancies are distinct. No provider outage, historical deletion or live publication inferred.')
def collect(root,now):
    days=[]
    for offset in range(3):
        day=(now.astimezone(A['TZ']).date()+dt.timedelta(days=offset)).isoformat()
        path=root/'dist/sports-daily/football'/(day+'.json.gz')
        try:days.append(audit(A['read'](path),day,now))
        except (OSError,ValueError,TypeError,KeyError,EOFError):days.append(dict(date=day,status='snapshot_unavailable_or_invalid'))
    return dict(checkedAt=now.isoformat(),days=days,networkRequests=0,canonicalWrites=0)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--publish-report',action='store_true');args=p.parse_args()
    report=collect(ROOT,dt.datetime.now(dt.timezone.utc))
    if args.publish_report:
        path=ROOT/'dist/sports-detail/football/final-quality-validation.json'
        path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n');tmp.replace(path)
    for d in report['days']:
        print('FOOTBALL_FINAL_QUALITY '+json.dumps({k:v for k,v in d.items() if k not in ('review','byFixtureProvider','basis')},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
