"""Final hourly tennis coverage after all existing collectors; no network calls."""
import datetime as dt,gzip,json,os,pathlib,runpy,subprocess,time
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parents[1]
DAILY=ROOT/'dist/daily'
JS=r"""
const fs=require('fs'),vm=require('vm');
const c={window:{},Intl,Date};
vm.runInNewContext(fs.readFileSync('dist/career-high-resolver.js','utf8'),c);
const r=c.window.RallybookCareerHigh,h=JSON.parse(fs.readFileSync('dist/career-high.json'));
const rows=JSON.parse(fs.readFileSync(0,'utf8')),idx=r.buildCareerHighWtaIndex(h);
function classify(x,data,index){
 const expected=x.kind==='singles'?1:x.kind==='doubles'?2:0;
 if(!expected||x.members.length!==expected)return 'unlinked';
 const urls=x.members.map(p=>r.url(p?.url));
 if(urls.some(u=>!u)||new Set(urls).size!==expected)return 'unlinked';
 const values=x.members.map(p=>r.resolve(p,x.kind,data,index));
 if(values.some(v=>v?.needsReview))return 'review';
 if(values.some(v=>!v))return 'missing';
 if(values.every(v=>v.confirmed===true))return 'confirmed';
 return 'archiveOnly';
}
if(process.argv.includes('--self-test')){
 const url='https://www.tennisexplorer.com/player/coverage-example/',p={url,name:'Example Player',gender:'women'};
 const record={source:url,provider:'TennisExplorer',tour:'women',name:p.name,records:{singles:{rank:20},doubles:{rank:30}}};
 const data={explorerPlayers:{[url]:record}};
 const row={kind:'singles',members:[p]};
 if(classify(row,data,{})!=='confirmed')throw Error('confirmed profile lost');
 const conflicting={...data,archiveBestPlayers:{[url]:{source:url,tour:'women',name:p.name,records:{singles:{rank:10}}}}};
 if(classify(row,conflicting,{})!=='review')throw Error('conflict counted as confirmed');
 if(classify({kind:'doubles',members:[p]},data,{})!=='unlinked')throw Error('incomplete team counted');
 if(classify({kind:'doubles',members:[p,p]},data,{})!=='unlinked')throw Error('duplicate teammate counted');
 if(classify(row,{}, {})!=='missing')throw Error('missing evidence counted');
 if(classify(row,{archiveBestPlayers:conflicting.archiveBestPlayers},{})!=='archiveOnly')throw Error('archive-only rank counted');
}
console.log(JSON.stringify(rows.map(x=>classify(x,h,idx))));
"""
def metric(n,k):
    return {'eligible':n,'known':k,'missing':n-k,'pct':round(100*k/n,2) if n else None,
            'shortfall90':max(0,(9*n+9)//10-k),'state':'not_applicable' if not n else 'met' if 10*k>=9*n else 'below_target'}
def grouped_rank_coverage(groups, events, cols, fields=None):
    """Disjoint buckets within each axis; use the same eligible IDs as the main audit."""
    axes={'discipline':{},'level':{}}
    if fields is not None:axes['tournament']={}
    tournament_missing=set(cols.get('tournament',{}).get('missingMatchIds',[]))
    for mid,rows in groups.items():
        row=rows[0]
        e=events.get(row[2],{})
        if not isinstance(e,dict):e={}
        unique=all(x==row for x in rows)
        gender=row[15] if len(row)>15 and row[15] in ('men','women','mixed') else e.get('gender')
        kind=row[10]
        category={('men','singles'):'MS',('women','singles'):'WS',('men','doubles'):'MD',('women','doubles'):'WD',('mixed','doubles'):'XD'}.get((gender,kind),'unknown')
        level=e.get('level')
        if not isinstance(level,str) or not level.strip():level='unknown'
        else:level=' '.join(level.strip().upper().replace('_',' ').replace('-',' ').split())
        if not unique:category=level='unknown'
        labels=[('discipline',category),('level',level)]
        if fields is not None:
            event_id=row[2]
            tournament=event_id if unique and isinstance(event_id,str) and event_id.strip() and mid not in tournament_missing and cols.get('tournament',{}).get('state') not in (None,'unavailable') else 'unknown'
            labels.append(('tournament',tournament))
        for axis,key in labels:
            axes[axis].setdefault(key,set()).add(mid)
    result={}
    for axis,buckets in axes.items():
        result[axis]={}
        for name,ids in sorted(buckets.items()):
            columns={}
            for key in (fields if fields is not None else ('numericRankA','numericRankB','careerHighA','careerHighB')):
                c=cols.get(key,{})
                if not isinstance(c.get('eligibleMatchIds'),list) or not isinstance(c.get('missingMatchIds'),list):
                    columns[key]={'state':'unavailable'};continue
                eligible=ids&set(c['eligibleMatchIds'])
                missing=eligible&set(c['missingMatchIds'])
                columns[key]={**metric(len(eligible),len(eligible)-len(missing)),
                              'eligibleMatchIds':sorted(eligible),'missingMatchIds':sorted(missing)}
            result[axis][name]={'matches':len(ids),'columns':columns}
    return result

def group_column_target(groups):
    """Require every applicable field in every identified group to reach 90%."""
    gaps=[];unknown=[];unavailable=[];measured=0
    for axis,buckets in groups.items():
        for name,group in buckets.items():
            if name=='unknown' and group['matches']:
                unknown.append({'axis':axis,'group':name,'matches':group['matches']})
            for field,col in group['columns'].items():
                state=col.get('state')
                if state=='unavailable':
                    unavailable.append({'axis':axis,'group':name,'field':field})
                elif state in ('met','below_target'):
                    measured+=1
                    if state=='below_target':
                        gaps.append({'axis':axis,'group':name,'field':field,
                                     'eligible':col['eligible'],'known':col['known'],
                                     'coveragePct':col['pct'],'shortfall90':col['shortfall90'],
                                     'missingMatchIds':col['missingMatchIds']})
    gaps.sort(key=lambda g:(-g['shortfall90'],g['coveragePct'],g['axis'],g['group'],g['field']))
    return {'state':'unavailable' if not measured else 'below_target' if gaps or unknown else 'unavailable' if unavailable else 'met',
            'measuredGroupColumns':measured,'belowTarget':gaps,
            'unknownGroups':unknown,'unavailableColumns':unavailable}

def match_recovery_plan(day):
    """Deduplicate diagnostic gaps by canonical ID, including group-only failures."""
    if day.get('state')!='checked':return []
    rows={}
    def add(mid,field,group=None):
        row=rows.setdefault(mid,{'matchId':mid,'fields':set(),'groups':set(),'persistentFields':set()})
        row['fields'].add(field)
        if group:row['groups'].add(group)
        if mid in day.get('persistentColumnGaps',{}).get(field,{}).get('priorityMatchIds',[]):
            row['persistentFields'].add(field)
    for field,col in day.get('columns',{}).items():
        if col.get('state')=='below_target':
            for mid in col['missingMatchIds']:add(mid,field)
    for gap in day.get('groupColumnTarget',{}).get('belowTarget',[]):
        for mid in gap['missingMatchIds']:add(mid,gap['field'],(gap['axis'],gap['group']))
    result=[{'matchId':mid,'fields':sorted(r['fields']),
             'groups':[{'axis':a,'group':g} for a,g in sorted(r['groups'])],
             'persistentFields':sorted(r['persistentFields'])} for mid,r in rows.items()]
    return sorted(result,key=lambda r:(-len(r['persistentFields']),-len(r['fields']),r['matchId']))

def source_freshness(stamp, now):
    try:
        observed=dt.datetime.fromisoformat(stamp.replace('Z','+00:00'))
        if observed.tzinfo is None:raise ValueError('naive timestamp')
        seconds=(now-observed).total_seconds()
        if seconds<0:raise ValueError('future timestamp')
        return {'state':'fresh' if seconds<=3600 else 'stale','ageMinutes':round(seconds/60,2)}
    except (AttributeError,TypeError,ValueError,OverflowError):
        return {'state':'unavailable','ageMinutes':None}

def dated_listing_health(reconciliation, day, now):
    """Measure each requested source date independently of the retained Bangkok board."""
    result={'state':'unavailable','checkedAt':None,'ageMinutes':None,'verifiedSourceMatches':None}
    if not isinstance(reconciliation,dict):return result
    pages=reconciliation.get('sourcePages',[])
    failures=reconciliation.get('sourceFailures',[])
    if not isinstance(pages,list) or not isinstance(failures,list):return result
    rows=[p for p in pages if isinstance(p,dict) and p.get('sourceDate')==day]
    failed=[p for p in failures if isinstance(p,dict) and p.get('sourceDate')==day]
    if failed:
        result['state']='source_failed' if not rows else 'conflicting_evidence'
        return result
    if len(rows)!=1:
        if rows:result['state']='conflicting_evidence'
        return result
    p=rows[0]
    try:
        date=dt.date.fromisoformat(day)
        expected=f'https://www.tennisexplorer.com/matches/?type=all&year={date.year}&month={date.month}&day={date.day}'
        n=p['matches'];raw=p.get('rawMatches',n)
        if p.get('url')!=expected or p.get('error') or type(n) is not int or type(raw) is not int or not 0<=n<=raw:return result
        if not isinstance(p.get('sha256'),str) or len(p['sha256'])!=64 or any(c not in '0123456789abcdef' for c in p['sha256']):return result
        freshness=source_freshness(p.get('checkedAt'),now)
        result.update(checkedAt=p.get('checkedAt'),ageMinutes=freshness['ageMinutes'],verifiedSourceMatches=n)
        if freshness['state']!='fresh':
            result['state']=freshness['state'];return result
        if n:
            result['state']='fresh_listing' if n==raw else 'fresh_partial_listing'
        else:
            shape=p.get('listingShape')
            if (date>now.astimezone(ZoneInfo('Asia/Bangkok')).date() and raw==0 and isinstance(shape,dict)
                and type(shape.get('requestedDateTables')) is int and shape['requestedDateTables']>0
                and shape.get('matchRows')==0 and shape.get('requestedDateRows')==0):
                result['state']='fresh_explicit_empty_source_date'
            else:result['state']='empty_unverified'
        return result
    except (KeyError,TypeError,ValueError,OverflowError):return result

def near_term_target(day):
    """An empty or stale source day must not pass the 90% board gate."""
    source=day.get('listingSource',{}).get('state')
    if source=='fresh_explicit_empty_source_date':
        return 'no_listed_matches' if day.get('state')=='missing' or day.get('matches')==0 else 'retained_board_needs_verification'
    if source!='fresh_listing':return 'source_not_verified'
    if day.get('state')!='checked' or not day.get('matches'):return 'board_unavailable'
    if day.get('dataQualityVerification',{}).get('state')!='valid':return 'audit_invalid'
    return 'met' if day.get('allApplicableMet') else 'below_target'

def compare_missing(current, previous, same_high_definition=True):
    """Compare exact eligible match IDs only, not changing denominators."""
    if current.get('state')!='checked' or previous.get('state')!='checked':return {}
    result={}
    for key, col in current.get('columns',{}).items():
        if key in ('careerHighA','careerHighB') and not same_high_definition:continue
        old=previous.get('columns',{}).get(key,{})
        if not all(isinstance(x.get('eligibleMatchIds'),list) and isinstance(x.get('missingMatchIds'),list) for x in (col,old)):continue
        before=set(old['missingMatchIds']);after=set(col['missingMatchIds'])
        common=set(old['eligibleMatchIds'])&set(col['eligibleMatchIds'])
        result[key]={'commonEligible':len(common),'recovered':len((before-after)&common),
                     'regressed':len((after-before)&common),'stillMissing':len(before&after&common),
                     'persistentMissingIds':sorted(before&after&common)}
    return result

def before_after(current,previous,same_high_definition=False):
    """Use common eligible IDs for comparable improvement; separate scope changes."""
    if current.get('state')!='checked' or previous.get('state')!='checked':return {}
    output={}
    for field,col in current.get('columns',{}).items():
        old=previous.get('columns',{}).get(field,{})
        if field in ('careerHighA','careerHighB') and not same_high_definition:
            output[field]={'state':'definition_changed','beforePct':old.get('pct'),'afterPct':col.get('pct')}
            continue
        if not all(isinstance(c.get('eligibleMatchIds'),list) and isinstance(c.get('missingMatchIds'),list) for c in (col,old)):
            output[field]={'state':'unavailable'}
            continue
        a,b=set(old['eligibleMatchIds']),set(col['eligibleMatchIds'])
        ma,mb=set(old['missingMatchIds']),set(col['missingMatchIds'])
        if len(a)!=old.get('eligible') or len(b)!=col.get('eligible') or not ma<=a or not mb<=b or len(ma)!=old.get('missing') or len(mb)!=col.get('missing'):
            output[field]={'state':'invalid_evidence'};continue
        common=a&b
        before,after=len(common-ma),len(common-mb)
        n=len(common)
        output[field]={'state':'comparable' if n else 'no_common_eligible',
            'before':metric(len(a),len(a-ma)),'after':metric(len(b),len(b-mb)),
            'commonEligible':n,'beforeCommonKnown':before,'afterCommonKnown':after,
            'deltaPercentagePoints':round(100*(after-before)/n,2) if n else None,
            'recovered':len((ma-mb)&common),'regressed':len((mb-ma)&common),
            'addedEligible':len(b-a),'removedEligible':len(a-b)}
    return output

def compare_rank_groups(current, previous, same_high_definition=True):
    """Only compare IDs that remain eligible in the same group on the same date."""
    if current.get('state')!='checked' or previous.get('state')!='checked':return {}
    result={}
    for axis,buckets in current.get('rankGroups',{}).items():
        old=previous.get('rankGroups',{}).get(axis,{})
        result[axis]={}
        for name,group in buckets.items():
            if name not in old:continue
            delta=compare_missing({'state':'checked','columns':group['columns']},
                                  {'state':'checked','columns':old[name]['columns']},same_high_definition)
            if delta:result[axis][name]=delta
    return result

def rank_group_before_after(current,previous,same_high_definition):
    """Compare only the same date, axis, group, field and eligible match IDs."""
    if current.get('state')!='checked' or previous.get('state')!='checked':return {}
    result={}
    for axis,buckets in current.get('rankGroups',{}).items():
        prior=previous.get('rankGroups',{}).get(axis,{})
        result[axis]={}
        for name,group in buckets.items():
            if name not in prior:continue
            result[axis][name]=before_after({'state':'checked','columns':group['columns']},
                {'state':'checked','columns':prior[name]['columns']},same_high_definition)
    return result

def rank_recovery_priorities(day):
    """Diagnostic priorities, not provider jobs. Count missing match-side fields."""
    result={}
    for axis,buckets in day.get('rankGroups',{}).items():
        rows=[]
        for name,group in buckets.items():
            cols=group['columns']
            for field,c in cols.items():
                if c.get('state')!='below_target':continue
                rows.append({'group':name,'field':field,'eligible':c['eligible'],
                             'known':c['known'],'coveragePct':c['pct'],
                             'shortfall90':c['shortfall90'],'missingMatchIds':c['missingMatchIds']})
        result[axis]=sorted(rows,key=lambda r:(r['coveragePct'],-r['shortfall90'],r['group'],r['field']))
    return result

def column_recovery_queue(days):
    """Prioritize canonical missing match IDs across all audited dates and fields."""
    priorities = {'careerHighA':0,'careerHighB':0,'numericRankA':0,'numericRankB':0,
                  'rankA':0,'rankB':0,'round':0,'startTime':1,'tournament':1,
                  'country':1,'level':1,'surface':1,'priceAB':1}
    queue = []
    for day in days:
        if day.get('state') != 'checked':
            continue
        for field, col in day.get('columns',{}).items():
            if col.get('state') != 'below_target':
                continue
            ids = col.get('missingMatchIds',[])
            queue.append({'date':day['date'],'field':field,'priority':priorities.get(field,2),
                          'coveragePct':col['pct'],'shortfall90':col['shortfall90'],
                          'missingMatchIds':ids,
                          'persistentPriorityMatchIds':day.get('persistentColumnGaps',{}).get(field,{}).get('priorityMatchIds',[]),
                          'persistentThresholdCounts':day.get('persistentColumnGaps',{}).get(field,{}).get('thresholdCounts',{})})
    return sorted(queue,key=lambda x:(x['date'],x['priority'],-x['shortfall90'],x['field']))

RANK_STREAK_FIELDS=('numericRankA','numericRankB','careerHighA','careerHighB')
RANK_STREAK_THRESHOLDS=(3,6,12,24)

def rank_gap_streaks(current, previous, now_stamp, previous_stamp, same_high_definition):
    """Consecutive observed audits, not provider attempts or elapsed hours."""
    try:
        now=dt.datetime.fromisoformat(now_stamp.replace('Z','+00:00'))
        old=dt.datetime.fromisoformat(previous_stamp.replace('Z','+00:00'))
        contiguous=now.tzinfo is not None and old.tzinfo is not None and 0<(now-old).total_seconds()<=7200
    except (AttributeError,TypeError,ValueError,OverflowError):
        contiguous=False
    result={}
    if current.get('state')!='checked':return result
    def missing_ids(col):
        if not isinstance(col,dict):return None
        a,b=col.get('eligibleMatchIds'),col.get('missingMatchIds')
        if not isinstance(a,list) or not isinstance(b,list):return None
        if not all(isinstance(x,str) for x in a+b):return None
        eligible,missing=set(a),set(b)
        if len(a)!=len(eligible) or len(b)!=len(missing) or len(a)!=col.get('eligible') or len(b)!=col.get('missing') or not missing<=eligible:return None
        return missing
    for field in RANK_STREAK_FIELDS:
        missing=missing_ids(current.get('columns',{}).get(field))
        if missing is None:continue
        can_continue=contiguous and previous.get('state')=='checked' and (not field.startswith('careerHigh') or same_high_definition)
        prior_missing=missing_ids(previous.get('columns',{}).get(field)) if can_continue else None
        old_rows=previous.get('rankGapStreaks',{}).get(field,{}).get('byMatchId',{}) if prior_missing is not None else {}
        if not isinstance(old_rows,dict):old_rows={}
        rows={}
        for mid in sorted(missing):
            prior=old_rows.get(mid) if prior_missing is not None and mid in prior_missing else None
            rows[mid]=prior+1 if type(prior) is int and 1<=prior<1000000 else 1
        result[field]={'byMatchId':rows,'thresholdCounts':{str(n):sum(v>=n for v in rows.values()) for n in RANK_STREAK_THRESHOLDS},'longest':max(rows.values(),default=0)}
    return result

PERSISTENT_HOURS=(3,6,12,24,48)

def persistent_column_gaps(current, previous, now_stamp, previous_stamp, same_high_definition):
    """Track elapsed hours of continuously observed missing cells, not retry counts."""
    def instant(value):
        try:
            t=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
            return t if t.tzinfo is not None else None
        except (AttributeError,TypeError,ValueError,OverflowError):return None
    def missing_ids(c):
        if not isinstance(c,dict):return None
        a,b=c.get('eligibleMatchIds'),c.get('missingMatchIds')
        if not isinstance(a,list) or not isinstance(b,list) or not all(isinstance(x,str) for x in a+b):return None
        aa,bb=set(a),set(b)
        if len(aa)!=len(a) or len(bb)!=len(b) or len(a)!=c.get('eligible') or len(b)!=c.get('missing') or not bb<=aa:return None
        return bb
    now,old=instant(now_stamp),instant(previous_stamp)
    if not now or current.get('state')!='checked':return {}
    contiguous=bool(old and 0<(now-old).total_seconds()<=7200 and previous.get('state')=='checked')
    result={}
    for field,col in current.get('columns',{}).items():
        missing=missing_ids(col)
        if missing is None:continue
        prior=missing_ids(previous.get('columns',{}).get(field)) if contiguous and (not field.startswith('careerHigh') or same_high_definition) else None
        prior_rows=previous.get('persistentColumnGaps',{}).get(field,{}).get('firstObservedByMatchId',{}) if prior is not None else {}
        if not isinstance(prior_rows,dict):prior_rows={}
        first={};ages={}
        for mid in sorted(missing):
            start=instant(prior_rows.get(mid)) if prior is not None and mid in prior else None
            if start is None or start>old:start=now
            first[mid]=start.isoformat()
            ages[mid]=(now-start).total_seconds()/3600
        result[field]={'firstObservedByMatchId':first,
                       'thresholdCounts':{str(h):sum(v>=h for v in ages.values()) for h in PERSISTENT_HOURS},
                       'longestHours':round(max(ages.values(),default=0),2),
                       'priorityMatchIds':sorted((mid for mid in ages if ages[mid]>=3),key=lambda mid:(-ages[mid],mid))}
    return result

def classify_profile_requests(requests, runner=subprocess.run):
    """Resolve identical full requests once, then restore original side order."""
    unique=[];positions=[];seen={}
    for request in requests:
        key=json.dumps(request,sort_keys=True,separators=(',',':'),ensure_ascii=False)
        if key not in seen:
            seen[key]=len(unique)
            unique.append(request)
        positions.append(seen[key])
    if not unique:
        return [],0
    out=runner(['node','-e',JS],input=json.dumps(unique,ensure_ascii=False),text=True,
               capture_output=True,cwd=ROOT,timeout=25,check=True)
    flags=json.loads(out.stdout)
    states=('confirmed','review','archiveOnly','missing','unlinked')
    if not isinstance(flags,list) or len(flags)!=len(unique) or any(x not in states for x in flags):
        raise ValueError('invalid result')
    return [flags[i] for i in positions],len(unique)

def verify_column_integrity(day):
    """Validate audit arithmetic and canonical IDs without treating missing as invalid."""
    if day.get('state')!='checked':
        return {'state':'unavailable','issues':[]}
    issues=[]
    columns=day.get('columns',{})
    if not isinstance(columns,dict) or not columns:
        return {'state':'invalid','issues':[{'field':'*','reason':'missing_columns'}]}
    board_count=day.get('matches')
    if type(board_count) is not int or board_count<0:
        return {'state':'invalid','issues':[{'field':'*','reason':'invalid_board_count'}]}
    board=columns.get('date',{}).get('eligibleMatchIds',[])
    if not isinstance(board,list) or not all(isinstance(x,str) for x in board) or len(board)!=board_count or len(set(board))!=board_count:
        return {'state':'invalid','issues':[{'field':'date','reason':'invalid_board_ids'}]}
    board=set(board)
    for field,c in columns.items():
        if not isinstance(c,dict):
            issues.append({'field':field,'reason':'invalid_column'});continue
        if c.get('state')=='unavailable':continue
        a,b=c.get('eligibleMatchIds'),c.get('missingMatchIds')
        if not isinstance(a,list) or not isinstance(b,list) or not all(isinstance(x,str) for x in a+b):
            issues.append({'field':field,'reason':'invalid_id_lists'});continue
        eligible,missing=set(a),set(b)
        if len(a)!=len(eligible) or len(b)!=len(missing) or not missing<=eligible or not eligible<=board:
            issues.append({'field':field,'reason':'duplicate_or_out_of_scope_ids'});continue
        if field not in ('winner','setScore') and eligible!=board:
            issues.append({'field':field,'reason':'incomplete_denominator'});continue
        expected=metric(len(eligible),len(eligible)-len(missing))
        if any(c.get(k)!=v for k,v in expected.items()):
            issues.append({'field':field,'reason':'arithmetic_mismatch'})
    return {'state':'invalid' if issues else 'valid','issues':issues}

def self_test():
    # Venue and specific court are independent; verified catalogue facts
    # are counted only when retained proof still agrees with the review.
    row=['te-900','08:00','event','a','b','scheduled',None,None,[None,None],None,'singles','Thailand','2026-12-16',[None,None],[],'men',{}]
    def valid_surface(e):return e.get('surface') in ('HARD','CLAY','GRASS','CARPET','MIXED')
    meta={'surface':'CLAY','venue':'O','source':'https://example.invalid/reviewed'}
    row[16]['catalogueMetadata']=meta
    assert court_audit_values(row,{},meta,valid_surface)=={'venue':'O','specificSurface':'CLAY','venueConflict':False,'surfaceConflict':False}
    assert court_audit_values(row,{},None,valid_surface)['venue'] is None
    assert court_audit_values(row,{},dict(meta,venue='I'),valid_surface)['venue'] is None
    assert court_audit_values(row,{'venue':'I','surface':'HARD'},meta,valid_surface)=={'venue':None,'specificSurface':None,'venueConflict':True,'surfaceConflict':True}
    row[16]['catalogueTournamentConflict']=True
    assert court_audit_values(row,{},meta,valid_surface)['venue'] is None
    row[16].pop('catalogueTournamentConflict')
    row[16]['matchFields']={'matchId':row[0],'participants':row[3:5],'sourceDate':row[12],'discipline':row[10],
                            'source':'https://www.tennisexplorer.com/match-detail/?id=900','venue':'I'}
    assert court_audit_values(row,{},meta,valid_surface)['venueConflict']
    row[16]['matchFields']['participants']=['a','c']
    assert court_audit_values(row,{},meta,valid_surface)['venue']=='O'
    assert court_audit_values(row,{'surface':'MIXED'},None,valid_surface)['specificSurface'] is None
    row[16]['matchFields'].update(participants=row[3:5],surface='CLAY')
    assert court_audit_values(row,{'surface':'MIXED'},None,valid_surface)['specificSurface']=='CLAY'
    assert court_audit_values(row,{'surface':'HARD'},None,valid_surface)['surfaceConflict']
    row[16]['matchFields']['participants']=['a','c']
    assert court_audit_values(row,{'surface':'MIXED'},None,valid_surface)['specificSurface'] is None
    prior={'columns':{'venue':{},'specificSurface':{},'round':{}},'persistentColumnGaps':{'venue':{},'round':{}}}
    assert court_comparable_prior(prior,True)==prior
    assert court_comparable_prior(prior,False)=={'columns':{'round':{}},'persistentColumnGaps':{'round':{}}}
    assert metric(0,0)['state']=='not_applicable'
    assert metric(11,9)['shortfall90']==1
    assert metric(10,9)['state']=='met'
    now=dt.datetime(2026,12,13,8,tzinfo=ZoneInfo('Asia/Bangkok'))
    assert source_freshness('2026-12-13T07:00:00+07:00',now)['state']=='fresh'
    assert source_freshness('2026-12-13T06:59:00+07:00',now)['state']=='stale'
    assert source_freshness('2026-12-13T09:00:00+07:00',now)['state']=='unavailable'
    day='2026-12-14'
    page={'sourceDate':day,'url':'https://www.tennisexplorer.com/matches/?type=all&year=2026&month=12&day=14',
          'checkedAt':'2026-12-13T07:30:00+07:00','sha256':'a'*64,'matches':6,'rawMatches':6}
    def health(p=page,failures=None):
        return dated_listing_health({'sourcePages':[p],'sourceFailures':failures or []},day,now)
    assert health()['state']=='fresh_listing'
    assert health(dict(page,matches=5))['state']=='fresh_partial_listing'
    assert health(dict(page,checkedAt='2026-12-13T06:59:00+07:00'))['state']=='stale'
    assert health(dict(page,sourceDate='2026-12-15'))['state']=='unavailable'
    assert health(dict(page,url='https://example.invalid'))['state']=='unavailable'
    assert health(page,[{'sourceDate':day}])['state']=='conflicting_evidence'
    assert dated_listing_health({'sourceFailures':[{'sourceDate':day}]},day,now)['state']=='source_failed'
    assert health(dict(page,matches=0,rawMatches=0))['state']=='empty_unverified'
    empty=dict(page,matches=0,rawMatches=0,listingShape={'requestedDateTables':1,'matchRows':0,'requestedDateRows':0})
    assert health(empty)['state']=='fresh_explicit_empty_source_date'
    board={'state':'checked','matches':6,'listingSource':health(),'allApplicableMet':True,'dataQualityVerification':{'state':'valid'}}
    assert near_term_target(board)=='met'
    assert near_term_target(dict(board,allApplicableMet=False))=='below_target'
    assert near_term_target(dict(board,listingSource=health(empty)))=='retained_board_needs_verification'
    assert near_term_target({'state':'missing','listingSource':health(empty)})=='no_listed_matches'
    assert near_term_target(dict(board,listingSource=health(dict(page,matches=5))))=='source_not_verified'
    def day(eligible,missing):
        return {'state':'checked','columns':{'priceAB':{'eligibleMatchIds':eligible,'missingMatchIds':missing}}}
    delta=compare_missing(day(['a','b','c','new'],['b','c','new']),day(['a','b','c','old'],['a','b','old']))['priceAB']
    assert delta=={'commonEligible':3,'recovered':1,'regressed':1,'stillMissing':1,'persistentMissingIds':['b']}
    assert compare_missing(day(['a'],[]),{'state':'missing'})=={}
    def sample(ids,missing,field='priceAB'):
        return {'state':'checked','columns':{field:{**metric(len(ids),len(ids)-len(missing)),'eligibleMatchIds':ids,'missingMatchIds':missing}}}
    before=sample(['a','b','c','old'],['a','b','old'])
    after=sample(['a','b','c','new'],['b'])
    change=before_after(after,before)['priceAB']
    assert change['commonEligible']==3 and change['beforeCommonKnown']==1 and change['afterCommonKnown']==2
    assert change['deltaPercentagePoints']==33.33 and change['recovered']==1 and change['regressed']==0
    assert change['addedEligible']==change['removedEligible']==1
    assert before_after(sample(['z'],[]),before)['priceAB']['deltaPercentagePoints'] is None
    assert before_after(sample(['a'],[],'careerHighA'),sample(['a'],['a'],'careerHighA'))['careerHighA']['state']=='definition_changed'
    assert before_after(sample(['a'],[],'careerHighA'),sample(['a'],['a'],'careerHighA'),True)['careerHighA']['deltaPercentagePoints']==100
    assert compare_missing(sample(['a'],[],'careerHighA'),sample(['a'],['a'],'careerHighA'),False)=={}
    assert compare_missing(sample(['a'],[],'careerHighA'),sample(['a'],['a'],'careerHighA'),True)['careerHighA']['recovered']==1
    group_before={'state':'checked','rankGroups':{'discipline':{'WS':sample(['a'],['a'],'careerHighA')}}}
    group_after={'state':'checked','rankGroups':{'discipline':{'WS':sample(['a'],[],'careerHighA')}}}
    assert compare_rank_groups(group_after,group_before,False)=={'discipline':{}}
    assert compare_rank_groups(group_after,group_before,True)['discipline']['WS']['careerHighA']['recovered']==1
    assert rank_group_before_after(group_after,group_before,True)['discipline']['WS']['careerHighA']['deltaPercentagePoints']==100
    assert rank_group_before_after(group_after,group_before,False)['discipline']['WS']['careerHighA']['state']=='definition_changed'
    assert rank_group_before_after(group_after,{'state':'checked','rankGroups':{}},True)=={'discipline':{}}
    changed_group={'state':'checked','rankGroups':{'discipline':{'WS':sample(['a','new'],['new'],'careerHighA')}}}
    cg=rank_group_before_after(changed_group,group_before,True)['discipline']['WS']['careerHighA']
    assert cg['commonEligible']==1 and cg['addedEligible']==1 and cg['deltaPercentagePoints']==100
    row=[None]*16;row[2]='event';row[10]='singles';row[15]='women'
    col={'eligibleMatchIds':['te-1'],'missingMatchIds':['te-1']}
    grouped=grouped_rank_coverage({'te-1':[row]},{'event':{'level':'ITF_W15'}},{'numericRankA':col})
    assert grouped['discipline']['WS']['columns']['numericRankA']['missing']==1
    assert grouped['level']['ITF W15']['columns']['careerHighA']['state']=='unavailable'
    # A global 90% can hide a failing tournament; conditional score denominator stays intact.
    row2=row.copy();row2[2]='other';row2[15]='men'
    all_groups={'te-1':[row],'te-2':[row2]}
    all_cols={'tournament':{**metric(2,2),'eligibleMatchIds':['te-1','te-2'],'missingMatchIds':[]},
              'winner':{**metric(1,1),'eligibleMatchIds':['te-1'],'missingMatchIds':[]},
              'round':{**metric(2,1),'eligibleMatchIds':['te-1','te-2'],'missingMatchIds':['te-2']}}
    all_grouped=grouped_rank_coverage(all_groups,{'event':{'level':'ITF_W15'},'other':{'level':'ATP'}},all_cols,sorted(all_cols))
    assert all_grouped['discipline']['MS']['columns']['winner']['state']=='not_applicable'
    assert all_grouped['tournament']['other']['columns']['round']['pct']==0
    target=group_column_target(all_grouped)
    assert target['state']=='below_target'
    plan=match_recovery_plan({'state':'checked','columns':all_cols,'groupColumnTarget':target})
    assert len(plan)==1 and plan[0]['matchId']=='te-2' and plan[0]['fields']==['round'] and len(plan[0]['groups'])==3
    assert group_column_target({})['state']=='unavailable'
    assert group_column_target({'level':{'unknown':{'matches':1,'columns':{'round':metric(1,1)}}}})['state']=='below_target'
    assert group_column_target({'level':{'ATP':{'matches':1,'columns':{'round':metric(1,1)}}}})['state']=='met'
    old={'state':'checked','rankGroups':grouped}
    assert compare_rank_groups(old,old)['discipline']['WS']['numericRankA']['stillMissing']==1
    assert compare_rank_groups(old,{'state':'checked'})=={'discipline':{},'level':{}}
    assert rank_recovery_priorities(old)['discipline'][0]['shortfall90']==1
    assert rank_recovery_priorities(old)['level'][0]['field']=='numericRankA'
    q=column_recovery_queue([{'date':'2026-12-13','state':'checked','columns':{
        'round':{**metric(10,2),'missingMatchIds':['a']},
        'surface':{**metric(10,9),'missingMatchIds':['b']}}}])
    assert len(q)==1 and q[0]['field']=='round' and q[0]['shortfall90']==7
    assert column_recovery_queue([{'date':'2026-12-14','state':'missing'}])==[]
    streak_day=sample(['a','b'],['a'],'careerHighA')
    for i in range(1,25):
        prior=streak_day if i>1 else {}
        now_stamp=(now+dt.timedelta(hours=i)).isoformat()
        old_stamp=(now+dt.timedelta(hours=i-1)).isoformat()
        fresh=sample(['a','b'],['a'],'careerHighA')
        fresh['rankGapStreaks']=rank_gap_streaks(fresh,prior,now_stamp,old_stamp,True)
        streak_day=fresh
    assert streak_day['rankGapStreaks']['careerHighA']['thresholdCounts']=={'3':1,'6':1,'12':1,'24':1}
    fresh=sample(['a','b'],['a'],'careerHighA')
    assert rank_gap_streaks(fresh,streak_day,now_stamp,old_stamp,False)['careerHighA']['longest']==1
    assert rank_gap_streaks(fresh,streak_day,now_stamp,(now-dt.timedelta(hours=3)).isoformat(),True)['careerHighA']['longest']==1
    assert rank_gap_streaks({'state':'unavailable'},streak_day,now_stamp,old_stamp,True)=={}
    assert rank_gap_streaks(sample(['a','b'],[],'careerHighA'),streak_day,now_stamp,old_stamp,True)['careerHighA']['longest']==0
    # Real elapsed time, not number of audits; reset when evidence is interrupted.
    previous_gap={}
    for h in range(49):
        current_gap=sample(['a','b'],['a'])
        stamp=(now+dt.timedelta(hours=h)).isoformat()
        prev_stamp=(now+dt.timedelta(hours=h-1)).isoformat()
        current_gap['persistentColumnGaps']=persistent_column_gaps(current_gap,previous_gap,stamp,prev_stamp,True)
        previous_gap=current_gap
    p=current_gap['persistentColumnGaps']['priceAB']
    assert p['longestHours']==48 and all(p['thresholdCounts'][str(h)]==1 for h in PERSISTENT_HOURS)
    assert p['priorityMatchIds']==['a']
    assert persistent_column_gaps(sample(['a'],[]),current_gap,(now+dt.timedelta(hours=49)).isoformat(),stamp,True)['priceAB']['longestHours']==0
    assert persistent_column_gaps(sample(['a'],['a']),current_gap,(now+dt.timedelta(hours=51)).isoformat(),stamp,True)['priceAB']['longestHours']==0
    assert persistent_column_gaps({'state':'missing'},current_gap,stamp,prev_stamp,True)=={}
    # Audit integrity must never confuse a complete denominator with complete data.
    integrity={'state':'checked','matches':2,'columns':{
        'date':{**metric(2,2),'eligibleMatchIds':['a','b'],'missingMatchIds':[]},
        'priceAB':{**metric(2,1),'eligibleMatchIds':['a','b'],'missingMatchIds':['b']},
        'winner':{**metric(1,0),'eligibleMatchIds':['a'],'missingMatchIds':['a']},
        'careerHighA':{'state':'unavailable'}}}
    assert verify_column_integrity(integrity)=={'state':'valid','issues':[]}
    for bad,reason in [
        ({**metric(2,1),'eligibleMatchIds':['a','a'],'missingMatchIds':['a']},'duplicate_or_out_of_scope_ids'),
        ({**metric(2,1),'eligibleMatchIds':['a','b'],'missingMatchIds':['z']},'duplicate_or_out_of_scope_ids'),
        ({**metric(1,1),'eligibleMatchIds':['a'],'missingMatchIds':[]},'incomplete_denominator'),
        ({**metric(2,2),'eligibleMatchIds':['a','b'],'missingMatchIds':['b']},'arithmetic_mismatch')]:
        modified={**integrity,'columns':{**integrity['columns'],'priceAB':bad}}
        assert verify_column_integrity(modified)=={'state':'invalid','issues':[{'field':'priceAB','reason':reason}]}
    assert verify_column_integrity({'state':'missing'})['state']=='unavailable'
    class Result:
        stdout=''
    calls=[]
    def fake_runner(args,**kwargs):
        req=json.loads(kwargs['input']);calls.append(req)
        result=Result();result.stdout=json.dumps(['confirmed','review'][:len(req)])
        return result
    one={'kind':'singles','members':[{'url':'a','name':'A','gender':'women'}]}
    two={'kind':'singles','members':[{'url':'a','name':'A','gender':'men'}]}
    reordered={'members':[{'gender':'women','name':'A','url':'a'}],'kind':'singles'}
    flags,n=classify_profile_requests([one,two,reordered,one],fake_runner)
    assert n==2 and flags==['confirmed','review','confirmed','confirmed'] and len(calls)==1
    assert classify_profile_requests([],fake_runner)==([],0) and len(calls)==1
    def malformed_runner(*args,**kwargs):
        result=Result();result.stdout='[]';return result
    try:classify_profile_requests([one],malformed_runner)
    except ValueError:pass
    else:raise AssertionError('invalid profile result accepted')
    test=subprocess.run(['node','-e',JS,'--','--self-test'],input='[]',text=True,capture_output=True,cwd=ROOT,timeout=25,check=True)
    assert json.loads(test.stdout)==[]
    print('PASS tennis target arithmetic, freshness, unchanged-ID recovery, exact teams and career-high conflict separation')

COURT_COVERAGE_DEFINITION='identity_bound_specific_detail_over_mixed_edition_v3'
COURT_COLUMNS=('venue','specificSurface')
ROUND_COVERAGE_DEFINITION='explicit_normalized_agreeing_round_v2'

def court_audit_values(row,event,reviewed,verified_surface):
    """Resolve independent court and venue facts; conflicting values stay missing."""
    mid=row[0]
    proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
    detail=proof.get('matchFields') or {}
    if not isinstance(detail,dict) or detail.get('matchId')!=mid or detail.get('participants')!=row[3:5] or detail.get('sourceDate')!=row[12] or detail.get('discipline')!=row[10] or detail.get('source')!='https://www.tennisexplorer.com/match-detail/?id='+mid.removeprefix('te-'):
        detail={}
    # Only retained catalogue metadata that still matches the reviewed
    # edition and exact fixture proof is eligible; never use a stale record.
    meta=reviewed if reviewed and proof.get('catalogueMetadata')==reviewed and not proof.get('catalogueTournamentConflict') else {}
    # MIXED describes the edition, not a contradiction to an exact match court.
    # Two different specific surfaces remain a conflict; never infer a court from MIXED.
    surfaces={x['surface'] for x in (event,meta) if verified_surface(x) and x.get('surface')!='MIXED'}
    if detail.get('surface') in ('HARD','CLAY','GRASS','CARPET'):surfaces.add(detail['surface'])
    venues={x['venue'] for x in (event,detail,meta) if x.get('venue') in ('I','O')}
    return {'venue':next(iter(venues)) if len(venues)==1 else None,
            'specificSurface':next(iter(surfaces)) if len(surfaces)==1 and 'MIXED' not in surfaces else None,
            'venueConflict':len(venues)>1,'surfaceConflict':len(surfaces)>1}

def court_comparable_prior(day, same_definition, same_round=True):
    excluded=set() if same_definition else set(COURT_COLUMNS)
    if not same_round:excluded.add('round')
    if not excluded:return day
    return {**day,'columns':{k:v for k,v in day.get('columns',{}).items() if k not in excluded},
            'persistentColumnGaps':{k:v for k,v in day.get('persistentColumnGaps',{}).items() if k not in excluded}}

def main():
    f=runpy.run_path(str(ROOT/'scripts/tennis-match-fields.py'))
    now=dt.datetime.now(ZoneInfo('Asia/Bangkok'))
    index=json.loads((DAILY/'index.json').read_bytes())
    days=[]
    try:
        reviewed_records=json.loads((ROOT/'scripts/reviewed-tennis-catalogue-metadata.json').read_text())
        if not isinstance(reviewed_records,list):reviewed_records=[]
    except (OSError,ValueError):reviewed_records=[]
    for offset in range(4):
        day=(now.date()+dt.timedelta(days=offset)).isoformat()
        path=DAILY/'dates'/(day+'.json.gz')
        doc,state=f['read_daily_recovery_archive'](path,day)
        if state!='ready':
            days.append({'date':day,'state':state});continue
        base=f['daily_column_coverage'](doc,include_eligible_ids=True)
        cols={key:{**metric(v['eligible'],v['known']),'missingMatchIds':v['missingMatchIds'],'eligibleMatchIds':v['eligibleMatchIds']} for key,v in base['columns'].items()}
        groups={}
        for row in doc['matches']:groups.setdefault(row[0],[]).append(row)
        extras={k:[] for k in ('ageA','ageB','venue','priceAB','careerHighA','careerHighB','numericRankA','numericRankB','numericRankAB','specificSurface')}
        requests=[]
        request_ids=[]
        court_conflicts={'venue':[],'specificSurface':[]}
        surface_gaps={}
        for mid,rows in groups.items():
            row=rows[0]
            unique=all(x==row for x in rows)
            e=doc['events'].get(row[2],{})
            proof=row[16] if len(row)>16 and isinstance(row[16],dict) else {}
            try:
                reviewed=f['reviewed_catalogue_metadata'](doc,row,e,reviewed_records) if proof.get('catalogueMetadata') else {}
            except (KeyError,TypeError,ValueError,AttributeError):reviewed={}
            court=court_audit_values(row,e,reviewed,f['EDITIONS']['verified_surface'])
            if unique and court['venue']:extras['venue'].append(mid)
            if unique and court['specificSurface']:extras['specificSurface'].append(mid)
            if unique and court['venueConflict']:court_conflicts['venue'].append(mid)
            if unique and court['surfaceConflict']:court_conflicts['specificSurface'].append(mid)
            if not unique or not court['specificSurface']:
                lane=('conflicting_duplicate' if not unique else 'conflicting_specific_court' if court['surfaceConflict'] else 'identity_conflict' if proof.get('catalogueTournamentConflict') else 'mixed_edition_needs_match_court' if e.get('surface')=='MIXED' else 'recurring_series_needs_match_court' if '/utr-' in str(e.get('url','')) else 'exact_edition_or_match_detail' if f['EDITIONS']['exact_edition'](e) else 'unlinked_needs_match_detail')
                surface_gaps.setdefault(lane,[]).append(mid)
            if unique and isinstance(row[8],list) and len(row[8])==2 and all(f['valid_daily_price'](v) for v in row[8]):extras['priceAB'].append(mid)
            numeric=[]
            for i,side in enumerate(('A','B')):
                p=doc['players'].get(row[3+i],{})
                gender=row[15] if row[15] in ('men','women','mixed') else e.get('gender')
                members=f['bound_team_members'](p) if row[10]=='doubles' else [p] if row[10]=='singles' else []
                def born(m):
                    try:return '1900-01-01'<=dt.date.fromisoformat(m['birthDate']).isoformat()<=day
                    except (KeyError,TypeError,ValueError):return False
                if unique and members and all(born(m) for m in members):extras['age'+side].append(mid)
                if row[10]=='doubles':
                    ranked=bool(members) and all(type(m.get('matchRank')) is int and m['matchRank']>0 and isinstance(m.get('matchRankDate'),str) and '0000'<m['matchRankDate']<=day for m in members)
                else:
                    ranked=row[10]=='singles' and isinstance(row[13],list) and len(row[13])==2 and type(row[13][i]) is int and row[13][i]>0
                numeric.append(unique and ranked)
                if numeric[-1]:extras['numericRank'+side].append(mid)
                request_ids.append(mid)
                requests.append({'kind':row[10],'members':[{**m,'gender':m.get('gender') or gender} for m in members] if unique else []})
            if all(numeric):extras['numericRankAB'].append(mid)
        profile_status='checked'
        high_states={};unique_requests=None;profile_started=time.monotonic()
        try:
            flags,unique_requests=classify_profile_requests(requests)
            states=('confirmed','review','archiveOnly','missing','unlinked')
            for side,offset in (('A',0),('B',1)):
                subset=flags[offset::2]
                high_states[side]={state:subset.count(state) for state in states}
                extras['careerHigh'+side]=[m for m,state in zip(request_ids[offset::2],subset) if state=='confirmed']
        except (OSError,ValueError,subprocess.SubprocessError):profile_status='unavailable'
        for key,known_ids in extras.items():
            cols[key]={**metric(len(groups),len(known_ids)),'missingMatchIds':sorted(set(groups)-set(known_ids)),'eligibleMatchIds':sorted(groups)} if not key.startswith('careerHigh') or profile_status=='checked' else {'state':'unavailable'}
        all_groups=grouped_rank_coverage(groups,doc['events'],cols,sorted(cols))
        days.append({'specificSurfaceRecovery':{'byLane':{k:len(v) for k,v in sorted(surface_gaps.items())},'matchIdsByLane':{k:sorted(v) for k,v in sorted(surface_gaps.items())},'basis':'Missing specific court only; MIXED edition is not a match court. No inference from venue or location.'},'courtEvidenceConflicts':{k:sorted(v) for k,v in court_conflicts.items()},'groupColumnCoverage':all_groups,'groupColumnTarget':group_column_target(all_groups),'date':day,'state':'checked','matches':len(groups),'snapshotUpdatedAt':doc.get('updatedAt'),
                     'profileAudit':profile_status,'profilePerformance':{'requestedSides':len(requests),'uniqueRequests':unique_requests,'reusedRequests':len(requests)-unique_requests if unique_requests is not None else None,'elapsedMs':round((time.monotonic()-profile_started)*1000)},'careerHighSideStates':high_states,'columns':cols,'rankGroups':grouped_rank_coverage(groups,doc['events'],cols),'below90':[k for k,v in cols.items() if v['state']=='below_target'],
                     'allApplicableMet':bool(groups) and all(v['state'] in ('met','not_applicable') for v in cols.values())})
    report={'date':now.date().isoformat(),'generatedAt':now.isoformat(),'targetPct':90,'fixtureSourceUpdatedAt':index.get('lastSuccessAt') or index.get('updatedAt'),
            'days':days,'basis':'Final retained canonical snapshots; age requires date of birth, career high requires confirmed player-profile evidence without unresolved rank conflicts; both distinct members required for doubles. Numeric ranking excludes explicit unranked zero; rankA/B include verified unranked records. Venue and specific surface use agreeing retained event, exact match and revalidated catalogue evidence; specific surface excludes mixed-only courts; exact match court can refine a mixed edition. Round requires explicit normalized agreeing labels; qualifying is distinct from main draw. Winner/score only completed. AI analysis derived, not a source field. No guarantee of worldwide or provider coverage.'}
    report['sourceFreshness']=source_freshness(report['fixtureSourceUpdatedAt'],now)
    try:reconciliation=json.loads((DAILY/'reconciliation-report.json').read_bytes())
    except (OSError,ValueError):reconciliation={}
    for d in days:
        d['listingSource']=dated_listing_health(reconciliation,d['date'],now)
    report['nearTermSourceBasis']='Independent requested TennisExplorer source dates D0-D+3; counts are not Bangkok-local board counts or worldwide coverage. Explicit empty future source dates are not 90% passes. No extra provider calls.'
    report['auditState']='checked'
    report['careerHighCoverageDefinition']='confirmed_conflict_free_distinct_complete_side_v1'
    report['courtCoverageDefinition']=COURT_COVERAGE_DEFINITION
    report['roundCoverageDefinition']=ROUND_COVERAGE_DEFINITION
    dest=DAILY/'auto-column-coverage.json';tmp=dest.with_suffix('.tmp')
    try:previous=json.loads(dest.read_text())
    except (OSError,ValueError):previous={}
    if isinstance(previous,dict) and previous.get('auditState')=='checked':
        previous_days={d['date']:d for d in previous.get('days',[]) if isinstance(d,dict) and 'date' in d}
        for d in days:
            original_old=previous_days.get(d['date'],{})
            same_court=previous.get('courtCoverageDefinition')==COURT_COVERAGE_DEFINITION
            same_round=previous.get('roundCoverageDefinition')==ROUND_COVERAGE_DEFINITION
            old_day=court_comparable_prior(original_old,same_court,same_round)
            same_definition=previous.get('careerHighCoverageDefinition')==report['careerHighCoverageDefinition']
            d['changeSincePreviousAudit']=compare_missing(d,old_day,same_definition)
            d['rankGroupChanges']=compare_rank_groups(d,old_day,same_definition)
            d['rankGroupBeforeAfter']=rank_group_before_after(d,old_day,same_definition)
            d['beforeAfter']={'beforeGeneratedAt':previous.get('generatedAt'),'afterGeneratedAt':report['generatedAt'],
                'beforeFixtureSourceUpdatedAt':previous.get('fixtureSourceUpdatedAt'),'afterFixtureSourceUpdatedAt':report['fixtureSourceUpdatedAt'],
                'columns':before_after(d,old_day,same_definition)}
            changed_fields=(() if same_court else COURT_COLUMNS)+(() if same_round else ('round',))
            if changed_fields and original_old.get('state')=='checked' and d.get('state')=='checked':
                for field in changed_fields:
                    d['beforeAfter']['columns'][field]={'state':'definition_changed','beforePct':original_old.get('columns',{}).get(field,{}).get('pct'),'afterPct':d['columns'][field].get('pct')}
    prior_days={d['date']:d for d in previous.get('days',[]) if isinstance(d,dict) and 'date' in d} if isinstance(previous,dict) and previous.get('auditState')=='checked' else {}
    prior_stamp=previous.get('generatedAt') if prior_days else None
    same_definition=bool(prior_days) and previous.get('careerHighCoverageDefinition')==report['careerHighCoverageDefinition']
    report['rankGapStreakPolicy']='Consecutive measured audits for same date, field and match ID; reset after unavailable audit, gap over two hours, recovery, or career-high definition change. Not provider attempts.'
    for d in days:
        d['rankRecoveryPriorities']=rank_recovery_priorities(d)
        d['rankGapStreaks']=rank_gap_streaks(d,prior_days.get(d['date'],{}),report['generatedAt'],prior_stamp,same_definition)
        d['persistentColumnGaps']=persistent_column_gaps(d,court_comparable_prior(prior_days.get(d['date'],{}),previous.get('courtCoverageDefinition')==COURT_COVERAGE_DEFINITION,previous.get('roundCoverageDefinition')==ROUND_COVERAGE_DEFINITION),report['generatedAt'],prior_stamp,same_definition)
        d['dataQualityVerification']=verify_column_integrity(d)
        d['matchRecoveryPlan']=match_recovery_plan(d) if d['dataQualityVerification']['state']=='valid' else []
    report['persistentColumnGapPolicy']='Elapsed hours since first continuously observed missing cell; same date and match ID; resets on recovery, unavailable evidence, gap over two hours, or career-high definition change. Not provider attempts.'
    report['columnRecoveryQueue']=column_recovery_queue(days)
    report['todayTargetMet']=report['sourceFreshness']['state']=='fresh' and bool(days and days[0].get('allApplicableMet') and days[0]['dataQualityVerification']['state']=='valid')
    for d in days:
        d['nearTermTargetState']=near_term_target(d)
    report['todayTargetMet']=report['todayTargetMet'] and days[0]['nearTermTargetState']=='met'
    report['todayAllGroupsTargetMet']=report['todayTargetMet'] and days[0].get('groupColumnTarget',{}).get('state')=='met'
    report['upcomingTargetMet']=len(days)==4 and all(d['nearTermTargetState']=='met' for d in days[1:])
    report['nearTermTargetMet']=report['todayTargetMet'] and report['upcomingTargetMet']
    report['groupCoverageBasis']='Retained board only; each applicable field measured per discipline, level and canonical event ID. Unknown group identities prevent group target success. Recovery plan is diagnostic, not provider execution.'
    tmp.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')),encoding='utf-8');os.replace(tmp,dest)
    print(json.dumps({'date':report['date'],'days':[{k:v for k,v in d.items() if k not in ('columns','rankGroups','rankGroupChanges','rankGroupBeforeAfter','rankRecoveryPriorities','beforeAfter','rankGapStreaks','persistentColumnGaps','groupColumnCoverage','groupColumnTarget','matchRecoveryPlan')} for d in days]},ensure_ascii=False),flush=True)
    summary=os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary,'a',encoding='utf-8') as out:
            out.write('\n### Tennis daily 90% coverage (final snapshot)\n')
            for d in days:
                out.write('\n- '+d['date']+': '+d['state']+'; below 90%: '+', '.join(d.get('below90',[]))+'\n')
                comparison=d.get('beforeAfter',{})
                if comparison.get('columns'):
                    out.write('\nBefore: '+str(comparison.get('beforeGeneratedAt'))+'; after: '+str(comparison.get('afterGeneratedAt'))+'\n\n| Column | Before / eligible | After / eligible | Common delta (pp) | Recovered | Regressed | State |\n|---|---:|---:|---:|---:|---:|---|\n')
                    for field,c in comparison['columns'].items():
                        b,a=c.get('before',{}),c.get('after',{})
                        out.write('| '+field+' | '+str(b.get('known','—'))+'/'+str(b.get('eligible','—'))+' | '+str(a.get('known','—'))+'/'+str(a.get('eligible','—'))+' | '+str(c.get('deltaPercentagePoints'))+' | '+str(c.get('recovered','—'))+' | '+str(c.get('regressed','—'))+' | '+c['state']+' |\n')
if __name__=='__main__':
    import sys
    if '--self-test' in sys.argv:self_test()
    else:main()
