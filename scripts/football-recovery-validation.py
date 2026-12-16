"""Independent validation gate for football recovery artifacts.
Read-only: structural and canonical consistency checks, never automatic approval.
Source bodies are not retained by current collectors; receipts are not independent proof.
"""
import argparse,collections,datetime as dt,gzip,hashlib,json,pathlib,re,runpy,urllib.parse
ROOT=pathlib.Path(__file__).resolve().parents[1]
B=runpy.run_path(str(ROOT/'scripts/football-season-backfill.py'))
MAX_BYTES=64*1024*1024
KEY=B['KEY'];instant=B['instant'];integer=B['integer'];bound=B['bound'];score=B['score'];pair=B['pair']
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def read(p):
    with (gzip.open(p,'rb') if p.suffix=='.gz' else p.open('rb')) as f:
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('Input exceeds decompressed size limit: '+p.name)
    return json.loads(raw)
def native_pair(r):
    t=instant(r.get('start'));a=str(r.get('aId'));b=str(r.get('bId'))
    return (t,tuple(sorted((a,b)))) if r.get('provider')=='ESPN' and t and a!=b and B['native_id'](a) and B['native_id'](b) else None
def unique(rows,key):
    groups=collections.defaultdict(list)
    for r in rows:
        if isinstance(r,dict):groups[r.get(key)].append(r)
    return groups
def one(groups,k):
    rows=groups.get(k,[])
    return rows[0] if len(rows)==1 else None
def result(kind,key,record,reasons):
    return dict(kind=kind,key=key,digest=digest(record),status='review_required' if not reasons else 'quarantined',reasons=sorted(set(reasons)) or ['independent_source_review_required'])
def table_fields(t):
    """Reject contradictory known values; unknown cells remain unknown."""
    errors=[];scopes=collections.defaultdict(lambda:dict(ids=set(),ranks=set()))
    rows=t.get('rows')
    if not isinstance(rows,list) or not rows:return ['empty_table']
    for r in rows:
        if not isinstance(r,dict):errors.append('malformed_team');continue
        i=str(r.get('teamId'));scope=r.get('scope');season=r.get('season')
        if not B['team_key'](r.get('teamKey'),i) or not isinstance(scope,str) or not scope.strip() or season is None or not str(season).strip() or not isinstance(r.get('name'),str) or not r['name'].strip():
            errors.append('team_identity');continue
        views=r.get('views') or {}
        if not isinstance(views,dict):errors.append('invalid_views');continue
        overall=views.get('overall',r)
        if not isinstance(overall,dict):errors.append('invalid_overall');continue
        rank=integer(overall.get('rank',r.get('rank')))
        g=scopes[(scope,str(season))]
        if not rank or i in g['ids'] or rank in g['ranks']:errors.append('duplicate_team_or_rank')
        g['ids'].add(i);g['ranks'].add(rank)
        for view in ('overall','home','away'):
            v=overall if view=='overall' else views.get(view)
            if v is None:continue
            if not isinstance(v,dict):errors.append('invalid_view');continue
            fields={k:integer(v.get(k)) for k in ('played','wins','draws','losses','for','against')}
            if any(v.get(k) is not None and n is None for k,n in fields.items()):errors.append('invalid_statistic')
            if all(fields[k] is not None for k in ('played','wins','draws','losses')) and fields['played']!=sum(fields[k] for k in ('wins','draws','losses')):errors.append('played_total_conflict')
            d=v.get('difference')
            if d is not None:
                if type(d) is int or isinstance(d,str) and re.fullmatch(r'-?\d{1,8}',d):d=int(d)
                else:errors.append('invalid_goal_difference');continue
                if fields['for'] is not None and fields['against'] is not None and d!=fields['for']-fields['against']:errors.append('goal_difference_conflict')
        for k in ('played','wins','draws','losses','for','against'):
            h=views.get('home');a=views.get('away')
            if isinstance(h,dict) and isinstance(a,dict):
                vals=[integer(v.get(k)) for v in (overall,h,a)]
                if None not in vals and vals[0]!=vals[1]+vals[2]:errors.append('venue_total_conflict')
    return errors

def validate_tables(doc,report,history,tables,now):
    candidates=doc.get('tables');queue=report.get('queue');receipts=report.get('results')
    if doc.get('schema')!=1 or doc.get('sport')!='football' or doc.get('basis')!='source_observed_native_candidate' or report.get('schema')!=1 or report.get('canonicalWrites')!=0 or not all(isinstance(x,list) for x in (candidates,queue,receipts)):raise ValueError('Standings artifact schema')
    if report.get('verifiedCandidates')!=len(candidates) or report.get('requests')!=len(receipts) or report.get('teamRows')!=sum(len(t.get('rows',[])) for t in candidates):raise ValueError('Standings artifact count mismatch')
    q=unique(queue,'key');rc=unique(receipts,'key');dupes=unique(candidates,'key');existing={t.get('key') for t in tables}
    hids=collections.Counter(r.get('id') for r in history);teams=collections.defaultdict(set)
    for r in history:
        b=bound(r,now)
        if b and hids[r['id']]==1:teams[b[0]].update(str(r[k]) for k in ('aId','bId'))
    out=[]
    for t in candidates:
        k=t.get('key');m=KEY.fullmatch(k or '');g=one(q,k);receipt=one(rc,k);errors=table_fields(t)
        if not m or t.get('provider')!='ESPN' or not isinstance(t.get('leagueName'),str) or not t['leagueName'].strip():errors.append('native_table_identity')
        if m:
            feed,year=m.groups()
            expected='https://site.api.espn.com/apis/v2/sports/'+feed+'/standings?season='+year+'&groups=50&limit=1000'
            if t.get('source')!=expected:errors.append('source_url_mismatch')
            if not g or g.get('feed')!=feed or g.get('year')!=int(year):errors.append('queue_binding')
        observed=instant(t.get('checkedAt'));reported=instant(report.get('checkedAt'))
        if not observed or not reported or observed>reported or reported>now:errors.append('observation_time')
        if not receipt or receipt.get('status')!='verified_candidate' or receipt.get('teamRows')!=len(t.get('rows',[])):errors.append('receipt_mismatch')
        ids={str(r.get('teamId')) for r in t.get('rows',[]) if isinstance(r,dict)}
        if len(ids & teams[k])<2:errors.append('canonical_team_overlap')
        if not g or not isinstance(g.get('ids'),list) or len(ids & set(g['ids']))<2:errors.append('queue_team_overlap')
        if k in existing:errors.append('canonical_key_already_present')
        if len(dupes[k])!=1:errors.append('duplicate_candidate_key')
        out.append(result('standings',k,t,errors))
    return out

def validate_history(doc,report,history,tables,now):
    candidates=doc.get('matches');queue=report.get('queue');receipts=report.get('receipts')
    basis='exact native season historical candidates; not canonical'
    if doc.get('sport')!='football' or doc.get('basis')!=basis or report.get('schema')!=1 or report.get('basis')!=basis or report.get('canonicalWrites')!=0 or not all(isinstance(x,list) for x in (candidates,queue,receipts)):raise ValueError('History artifact schema')
    if report.get('newCandidates')!=len(candidates) or report.get('requests')!=len(receipts):raise ValueError('History artifact count mismatch')
    q=unique(queue,'key');rc=unique(receipts,'key');tg=unique(tables,'key');ids=unique(candidates,'id')
    existing=set();pairs=set();native_pairs=set()
    for r in history:
        existing.add(r.get('id'));existing.update(x for x in r.get('aliasIds',[]) or [] if isinstance(x,str))
        if pair(r):pairs.add(pair(r))
        if native_pair(r):native_pairs.add(native_pair(r))
    cp=collections.Counter(pair(r) for r in candidates);np=collections.Counter(native_pair(r) for r in candidates)
    by_key=collections.Counter((r.get('historicalRecovery') or {}).get('seasonKey') for r in candidates)
    out=[]
    for r in candidates:
        errors=[];proof=r.get('historicalRecovery') or {};k=proof.get('seasonKey');g=one(q,k);receipt=one(rc,k)
        b=bound(r,now);seen=instant(r.get('checkedAt'));p=pair(r);rid=r.get('id')
        if not b or b[0]!=k or not seen or b[1]>=seen or r.get('status')!='completed' or type(r.get('winner')) not in (int,str) or score(r) is None:errors.append('match_identity_or_result')
        if rid in existing or p in pairs or native_pair(r) in native_pairs:errors.append('canonical_duplicate')
        if len(ids[rid])!=1 or not p or cp[p]!=1 or not native_pair(r) or np[native_pair(r)]!=1:errors.append('candidate_duplicate')
        if any(x in r for x in ('preKickoffRanks','rankA','rankB','priceQuotes','priceInfo')) or r.get('prices')!=[None,None]:errors.append('unsupported_historical_fields')
        try:
            if not g or proof.get('basis')!='native_scoreboard_observed_now' or proof.get('board')!=B['url_for'](g) or proof.get('checkedAt')!=r.get('checkedAt'):errors.append('queue_binding')
            if not b or not g or not g['start']<=b[1].astimezone(dt.timezone.utc).date().isoformat()<=g['end']:errors.append('outside_requested_window')
        except (ValueError,KeyError,TypeError):errors.append('queue_binding')
        if not receipt or receipt.get('url')!=proof.get('board') or receipt.get('checkedAt')!=r.get('checkedAt') or not re.fullmatch(r'[a-f0-9]{64}',str(receipt.get('sha256'))) or type(receipt.get('accepted')) is not int or receipt['accepted']<by_key[k]:errors.append('receipt_mismatch')
        # Revalidate the exact source roster against latest retained canonical table.
        valid=[t for t in tg.get(k,[]) if instant(t.get('checkedAt')) and instant(t['checkedAt'])<=now]
        latest=max((instant(t['checkedAt']) for t in valid),default=None)
        latest_tables=[t for t in valid if instant(t['checkedAt'])==latest]
        roster=B['roster'](latest_tables[0],now) if len(latest_tables)==1 else None
        for side in ('a','b'):
            i=str(r.get(side+'Id'));key=r.get(side+'Key')
            if not roster or roster.get(i,{}).get('key')!=key or not g or g.get('teams',{}).get(i,{}).get('key')!=key:errors.append('canonical_roster_mismatch')
        md=r.get('matchMetadata') or {}
        if md.get('provider')!='ESPN' or md.get('eventId')!=str(rid).rsplit('-',1)[-1] or md.get('teamIds')!=[str(r.get('aId')),str(r.get('bId'))] or md.get('source')!=r.get('source') or md.get('checkedAt')!=r.get('checkedAt') or md.get('start')!=r.get('start') or md.get('homeAwayVerified') is not True:errors.append('match_metadata_mismatch')
        halves=md.get('regulationHalves')
        if halves is not None:
            hs=halves.get('scores') if isinstance(halves,dict) else None
            if not isinstance(halves,dict) or halves.get('basis')!='ESPN explicit period IDs, regulation final' or halves.get('periods')!=[1,2] or not isinstance(hs,list) or len(hs)!=2 or not all(isinstance(side,list) and len(side)==2 and all(type(v) is int and v>=0 for v in side) for side in hs) or tuple(map(sum,hs))!=score(r):errors.append('regulation_halves_conflict')
        if md.get('neutralSite') is not None and type(md['neutralSite']) is not bool:errors.append('neutral_site_invalid')
        out.append(result('history',rid,r,errors))
    return out

def validate(kind,doc,report,history,tables,now):
    rows=(validate_history if kind=='history' else validate_tables)(doc,report,history,tables,now)
    counts=collections.Counter(r['status'] for r in rows);reasons=collections.Counter(x for r in rows for x in r['reasons'])
    return dict(schema=1,kind=kind,checkedAt=now.isoformat(),basis='structural_and_current_canonical_consistency_only',inputDigest=digest(doc),reportDigest=digest(report),candidates=len(rows),reviewRequired=counts['review_required'],quarantined=counts['quarantined'],approved=0,canonicalWrites=0,networkRequests=0,status='no_candidates' if not rows else 'review_required' if counts['review_required'] else 'all_quarantined',reasonCounts=dict(reasons),records=rows)

def self_test():
    now=dt.datetime.fromisoformat('2026-12-16T12:00:00+00:00');at='2026-12-16T10:00:00Z';key='ESPN|soccer/eng.1|2026';tk=lambda i:'ESPN|football|men||'+str(i)
    row=dict(id='espn-football-1',provider='ESPN',source='https://www.espn.com/soccer/match/_/gameId/1',aId='1',bId='2',aKey=tk(1),bKey=tk(2),tableKeys=[key],start='2026-12-10T10:00:00Z',date='2026-12-10',checkedAt=at,status='completed',score=['2','1'],winner=1)
    table=dict(key=key,provider='ESPN',leagueName='Test',source='https://site.api.espn.com/apis/v2/sports/soccer/eng.1/standings?season=2026&groups=50&limit=1000',checkedAt=at,rows=[dict(teamId=i,teamKey=tk(i),scope='League',season='2026',name='Team '+str(i),rank=i,played=3) for i in (1,2)])
    td=dict(schema=1,sport='football',basis='source_observed_native_candidate',tables=[table]);tr=dict(schema=1,canonicalWrites=0,checkedAt=at,verifiedCandidates=1,requests=1,teamRows=2,queue=[dict(key=key,feed='soccer/eng.1',year=2026,ids=['1','2'])],results=[dict(key=key,status='verified_candidate',teamRows=2)])
    v=lambda d=td,r=tr,h=[row],t=[]:validate('standings',d,r,h,t,now)
    assert v()['reviewRequired']==1 and v()['approved']==0
    assert v(t=[table])['quarantined']==1
    assert v(h=[])['quarantined']==1
    assert v(d=dict(td,tables=[dict(table,source='https://example.com')]))['quarantined']==1
    assert v(d=dict(td,tables=[dict(table,rows=[table['rows'][0],table['rows'][0]])]))['quarantined']==1
    assert v(d=dict(td,tables=[dict(table,rows=[dict(table['rows'][0],played=3,wins=1,draws=0,losses=0),table['rows'][1]])]))['quarantined']==1
    assert v(d=dict(td,tables=[]),r=dict(tr,verifiedCandidates=0,teamRows=0))['status']=='no_candidates'
    g=B['make_plan']([table],[row],now)[0][0];url=B['url_for'](g)
    new=dict(row,id='espn-football-2',source='https://www.espn.com/soccer/match/_/gameId/2',start='2026-12-01T10:00:00Z',date='2026-12-01',prices=[None,None])
    new['historicalRecovery']=dict(basis='native_scoreboard_observed_now',board=url,checkedAt=at,seasonKey=key)
    new['matchMetadata']=dict(provider='ESPN',eventId='2',teamIds=['1','2'],source=new['source'],checkedAt=at,start=new['start'],homeAwayVerified=True)
    basis='exact native season historical candidates; not canonical'
    hd=dict(sport='football',basis=basis,matches=[new]);hr=dict(schema=1,basis=basis,canonicalWrites=0,newCandidates=1,requests=1,queue=[g],receipts=[dict(key=key,url=url,checkedAt=at,sha256='a'*64,accepted=1)])
    hv=lambda d=hd,r=hr,h=[row],t=[table]:validate('history',d,r,h,t,now)
    assert hv()['reviewRequired']==1 and hv()['approved']==0
    assert hv(h=[row,new])['quarantined']==1
    assert hv(t=[])['quarantined']==1
    assert hv(d=dict(hd,matches=[dict(new,preKickoffRanks={})]))['quarantined']==1
    assert hv(d=dict(hd,matches=[dict(new,winner=2)]))['quarantined']==1
    assert hv(d=dict(hd,matches=[dict(new,winner=True)]))['quarantined']==1
    assert hv(h=[row,dict(new,id='espn-football-9',aKey='ESPN|football|||1',bKey='ESPN|football|||2')])['quarantined']==1
    assert hv(d=dict(hd,matches=[dict(new,matchMetadata=dict(new['matchMetadata'],regulationHalves={'basis':'ESPN explicit period IDs, regulation final','periods':[1,2],'scores':[[1,0],[1,0]]}))]))['quarantined']==1
    assert hv(d=dict(hd,matches=[dict(new,matchMetadata={})]))['quarantined']==1
    assert hv(r=dict(hr,receipts=[dict(hr['receipts'][0],sha256='bad')]))['quarantined']==1
    assert hv(d=dict(hd,matches=[new,new]),r=dict(hr,newCandidates=2))['quarantined']==2
    try:v(r=dict(tr,verifiedCandidates=2))
    except ValueError:pass
    else:raise AssertionError('count mismatch accepted')
    print('PASS football recovery validation: 19 checks')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--self-test',action='store_true');p.add_argument('--kind',choices=['history','standings']);p.add_argument('--input',type=pathlib.Path);p.add_argument('--output',type=pathlib.Path)
    a=p.parse_args();self_test()
    if a.self_test:return
    if not a.kind or not a.input or not a.output:raise ValueError('kind, input and output required')
    out=a.output.resolve()
    if any(out==ROOT/x or ROOT/x in out.parents for x in ('dist','data')):raise ValueError('No canonical writes')
    stem='football-season-backfill' if a.kind=='history' else 'football-missing-standings'
    base=ROOT/'dist/sports-detail/football';hp=base/'history.json.gz';tp=base/'tables.json.gz'
    h,t=read(hp),read(tp)
    if h.get('sport')!='football' or t.get('sport')!='football':raise ValueError('Canonical archive identity')
    doc=read(a.input/(stem+'-candidates.json.gz'));report=read(a.input/(stem+'-report.json'))
    r=validate(a.kind,doc,report,h['matches'],t['tables'],dt.datetime.now(dt.timezone.utc))
    r['canonicalDigests']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (hp,tp)}
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
    print('FOOTBALL_RECOVERY_VALIDATION '+json.dumps({k:v for k,v in r.items() if k!='records'},ensure_ascii=False))
if __name__=='__main__':main()
