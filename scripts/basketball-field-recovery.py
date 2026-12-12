"""Verified basketball field recovery using existing fixture feeds, without new requests."""
import datetime as dt
import re
import unicodedata
import copy

def identity(v):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(v or '')).casefold() if c.isalnum() and not unicodedata.combining(c))

def instant(v):
    try:
        t=dt.datetime.fromisoformat(v.replace('Z','+00:00'))
        return t if t.tzinfo is not None else None
    except (AttributeError,TypeError,ValueError):return None

def points(v):
    if type(v) is int and 0<=v<10000:return v
    if isinstance(v,str) and re.fullmatch(r'[0-9]{1,4}',v):return int(v)
    return None

def final(row):
    s=row.get('score')
    if row.get('status')!='completed' or row.get('sourceConflicts') or not isinstance(s,list) or len(s)!=2:return None
    p=[points(x) for x in s];w=row.get('winner')
    if any(x is None for x in p) or type(w) is not int or w not in (1,2) or p[w-1]<=p[2-w]:return None
    return p

def periods(row,score):
    p=row.get('periodScores')
    if not score or not isinstance(p,list) or len(p)!=2 or not all(isinstance(v,list) and v for v in p) or len(p[0])!=len(p[1]):return None
    n=[[points(x) for x in side] for side in p]
    if any(x is None for side in n for x in side) or [sum(side) for side in n]!=score:return None
    return n

def exact(a,b):
    t=instant(a.get('start'));u=instant(b.get('start'))
    names=[identity(a.get(k)) for k in ('a','b')]
    if not t or not u or t!=u or a.get('date')!=b.get('date') or not all(names) or names[0]==names[1]:return False
    if names!=[identity(b.get(k)) for k in ('a','b')]:return False
    if not identity(a.get('competition')) or identity(a.get('competition'))!=identity(b.get('competition')):return False
    if any(a.get(k) and b.get(k) and a[k]!=b[k] for k in ('gender','discipline')):return False
    return True

def exact_live_fallback(target,source,stamp=None):
    """Accept a newer observed live state, never infer one from kickoff."""
    if not exact(target,source) or target.get('provider')==source.get('provider'):return False
    if target.get('status')!='scheduled' or target.get('score') not in (None,[],[None,None]) or target.get('winner') is not None:return False
    if source.get('status')!='live' or source.get('winner') is not None:return False
    if any(r.get(k) for r in (target,source) for k in ('sourceConflicts','periodScoreConflict','halfScoreConflict')):return False
    for row in (target,source):
        provider=row.get('provider')
        prefix={'ESPN':'espn','Scores24':'scores24','AiScore':'aiscore','Betapilive':'betapilive'}.get(provider)
        host={'ESPN':'www.espn.com','Scores24':'scores24.live','AiScore':'www.aiscore.com','Betapilive':'stats.betapilive.com'}.get(provider)
        url=row.get('source');mid=row.get('id')
        if not prefix or not isinstance(mid,str) or not mid.startswith(prefix+'-basketball-') or not isinstance(url,str) or not url.startswith('https://'+host+'/'):return False
        ids=[row.get('aId'),row.get('bId')]
        if any(not isinstance(v,(str,int)) or isinstance(v,bool) or not str(v).strip() for v in ids) or str(ids[0])==str(ids[1]):return False
    score=source.get('score')
    if not isinstance(score,list) or len(score)!=2 or any(points(v) is None for v in score):return False
    old=instant(target.get('checkedAt'));new=instant(source.get('checkedAt'));start=instant(source.get('start'))
    now=stamp or dt.datetime.now(dt.timezone.utc)
    if not old or not new or not start or not start<=new<=now or new<=old:return False
    # A historic cached live row is not a current live observation.
    return 0<=(now-new).total_seconds()<=3600

def stale_same_source_observation(prior,row):
    """Reject strictly older cached observations for the same exact fixture.
    Fresh reschedules and newer explicit source corrections remain eligible.
    """
    if not exact(prior,row):return False
    if prior.get('provider') not in ('ESPN','Scores24','AiScore','Betapilive'):return False
    if any(not prior.get(k) or prior.get(k)!=row.get(k) for k in ('id','provider','source','aId','bId')):return False
    if prior.get('aId')==prior.get('bId'):return False
    if prior.get('status') not in ('completed','live','postponed','cancelled'):return False
    if row.get('status') not in ('scheduled','unconfirmed','live'):return False
    old=instant(prior.get('checkedAt'));new=instant(row.get('checkedAt'))
    return bool(old and new and new<old)

def retained_api_halves(target,source):
    """Preserve verified regulation halves through a subsequent canonical
    refresh. Do not infer a new observation time or change a final score.
    """
    if not exact(target,source) or any(r.get(k) for r in (target,source) for k in ('sourceConflicts','periodScoreConflict','halfScoreConflict')):return False
    if target.get('halfScores') not in (None,[],[[],[]]):return False
    old=final(target);new=final(source)
    if old is None or old!=new:return False
    breakdown=periods(source,new)
    if not breakdown or periods(target,old)!=breakdown or len(breakdown[0]) not in (4,5):return False
    regulation=[sum(side[:4]) for side in breakdown]
    if len(breakdown[0])==4 and regulation[0]==regulation[1]:return False
    if len(breakdown[0])==5 and (regulation[0]!=regulation[1] or not any(side[4] for side in breakdown)):return False
    halves=[[sum(side[:2]) for side in breakdown],[sum(side[2:4]) for side in breakdown]]
    if source.get('halfScores')!=halves or source.get('halfScoreBasis')!='verified_quarter_sum':return False
    evidence=source.get('fieldEvidence')
    proof=evidence.get('halfScores') if isinstance(evidence,dict) else None
    if not isinstance(proof,dict) or proof.get('provider')!='API-Basketball' or proof.get('source')!='https://api-sports.io/sports/basketball' or proof.get('basis')!='authorized_exact_fixture' or proof.get('periodBasis')!='verified_quarter_sum' or proof.get('overtimeExcluded') is not True or proof.get('totalBasis') not in ('provider_reported','complete_period_sum'):return False
    sid=proof.get('sourceMatchId');stamp=instant(proof.get('checkedAt'));kickoff=instant(source.get('start'))
    if not isinstance(sid,str) or not re.fullmatch(r'[1-9][0-9]*',sid) or not stamp or not kickoff or stamp<=kickoff:return False
    if target.get('fieldEvidence') is not None and not isinstance(target.get('fieldEvidence'),dict):return False
    # Reject explicitly identified NCAA men's two-half format; its own
    # ESPN recovery is responsible for regulation halves.
    if identity(target.get('competition')) in ('ncaamensbasketball','ncaamen','mensncaabasketball','ncaam') or (identity(target.get('competition'))=='ncaa' and target.get('gender')=='men'):return False
    if target.get('fieldEvidence') is None:target['fieldEvidence']={}
    target['halfScores']=copy.deepcopy(halves)
    target['halfScoreBasis']='verified_quarter_sum'
    target['fieldEvidence']['halfScores']=copy.deepcopy(proof)
    return True

def native_scores24_regulation_halves(row,now):
    """Recover regulation halves only when native retained quarter evidence
    explicitly verifies the regulation format and agrees with the final.
    A generic numbered-slots proof alone does not establish that format.
    """
    if row.get('provider')!='Scores24' or any(row.get(k) for k in ('sourceConflicts','periodScoreConflict','halfScoreConflict')):return False
    if row.get('halfScores') not in (None,[],[[],[]]) or row.get('halfScoreBasis') not in (None,'','verified_quarter_sum'):return False
    if re.search(r'ncaa|ncaam|college',str(row.get('competition','')),re.I):return False
    if row.get('discipline')=='ebasketball':return False
    mid=row.get('id');url=row.get('source')
    if not isinstance(mid,str) or not re.fullmatch(r'scores24-basketball-[A-Za-z0-9_-]{1,120}',mid) or not isinstance(url,str) or not re.fullmatch(r'https://scores24\.live/en/basketball/m-[A-Za-z0-9-]+',url):return False
    total=final(row);p=periods(row,total)
    if not p or len(p[0])!=4:return False
    fields=row.get('fieldEvidence')
    if not isinstance(fields,dict):return False
    proof=fields.get('halfScores')
    if not isinstance(proof,dict) or proof.get('provider')!='Scores24' or proof.get('basis')!='explicit_numbered_regulation_and_final' or proof.get('sourceMatchId')!=mid or proof.get('source')!=url or proof.get('sourceSidesReversed') is True:return False
    at=instant(proof.get('checkedAt'));checked=instant(row.get('checkedAt'));kickoff=instant(row.get('start'))
    if not at or not checked or not kickoff or not kickoff<=at<=checked<=now:return False
    ids=[row.get('aId'),row.get('bId')]
    if any(not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',v) or v.lower() in ('0','none','null','unknown','undefined','-1','-2') for v in ids) or ids[0]==ids[1]:return False
    ctx=row.get('sourceContexts')
    if not isinstance(ctx,list):return False
    own=[c for c in ctx if isinstance(c,dict) and c.get('provider')=='Scores24' and c.get('providerMatchId')==mid.removeprefix('scores24-basketball-')]
    if len(own)!=1:return False
    c=own[0];slug=c.get('leagueSlug')
    if not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9-]+',slug) or re.search(r'ncaa|ncaam|college',slug,re.I) or c.get('tableKey')!='Scores24|basketball|'+slug or c.get('teamIds')!=ids or c.get('sourceTeamIds')!=ids or c.get('source')!=url or c.get('leagueName')!=row.get('competition'):return False
    # Restore only from the original regulation proof, not from a new
    # observation. Preserve the evidence and original timestamp unchanged.
    row['halfScores']=[[sum(side[:2]) for side in p],[sum(side[2:]) for side in p]]
    row['halfScoreBasis']='verified_quarter_sum'
    return True

def retained_scores24_halves(target,source):
    """Carry native Scores24 proof across exact refreshes; never invent halves."""
    if not exact(target,source) or any(r.get(k) for r in (target,source) for k in ('sourceConflicts','periodScoreConflict','halfScoreConflict')):return False
    if target.get('halfScores') not in (None,[],[[],[]]):return False
    total=final(target)
    if total is None or total!=final(source):return False
    breakdown=periods(source,total)
    if not breakdown or len(breakdown[0])!=4 or periods(target,total)!=breakdown:return False
    if re.search(r'ncaa|ncaam|college',str(target.get('competition','')),re.I):return False
    halves=[[sum(side[:2]) for side in breakdown],[sum(side[2:]) for side in breakdown]]
    if source.get('halfScores')!=halves or source.get('halfScoreBasis')!='verified_quarter_sum':return False
    fields=source.get('fieldEvidence')
    proof=fields.get('halfScores') if isinstance(fields,dict) else None
    if not isinstance(proof,dict) or proof.get('provider')!='Scores24' or proof.get('basis')!='explicit_numbered_regulation_and_final':return False
    sid=proof.get('sourceMatchId');url=proof.get('source');stamp=instant(proof.get('checkedAt'));kickoff=instant(source.get('start'))
    if not isinstance(sid,str) or not re.fullmatch(r'scores24-basketball-[A-Za-z0-9_-]{1,120}',sid) or not isinstance(url,str) or not re.fullmatch(r'https://scores24\.live/en/basketball/m-[A-Za-z0-9-]+',url) or not stamp or not kickoff or stamp<=kickoff:return False
    if source.get('provider')=='Scores24' and (sid!=source.get('id') or url!=source.get('source')):return False
    if target.get('fieldEvidence') is not None and not isinstance(target.get('fieldEvidence'),dict):return False
    target.setdefault('fieldEvidence',{})
    if target['fieldEvidence'] is None:target['fieldEvidence']={}
    target['halfScores']=copy.deepcopy(halves)
    target['halfScoreBasis']='verified_quarter_sum'
    target['fieldEvidence']['halfScores']=copy.deepcopy(proof)
    return True

def beta_espn_regulation_halves(target,source,now=None):
    """Transfer only verified ESPN quarter-format halves to an exact Beta
    result. Use original ESPN evidence, not the Beta observation timestamp."""
    if target.get('provider')!='Betapilive' or source.get('provider')!='ESPN' or not exact(target,source):return False
    if any(r.get(k) for r in (target,source) for k in ('sourceConflicts','periodScoreConflict','halfScoreConflict')):return False
    if target.get('halfScores') not in (None,[],[[],[]]) or target.get('halfScoreBasis') not in (None,'','verified_quarter_sum') or target.get('periodScoreBasis')=='provider_slots_unverified_format':return False
    if target.get('discipline')=='ebasketball' or not re.fullmatch(r'betapilive-basketball-[A-Za-z0-9_-]+',str(target.get('id',''))) or not str(target.get('source','')).startswith('https://stats.betapilive.com/basketball/'):return False
    for r in (target,source):
        ids=[r.get('aId'),r.get('bId')]
        if any(type(v) not in (int,str) or str(v).strip().casefold() in ('','0','-1','-2','none','null','unknown','undefined') for v in ids) or str(ids[0])==str(ids[1]):return False
    total=final(target)
    if total is None or total!=final(source):return False
    breakdown=periods(source,total)
    if not breakdown or len(breakdown[0]) not in (4,5) or periods(target,total)!=breakdown:return False
    start=instant(source.get('start'));observed=instant(source.get('checkedAt'));target_at=instant(target.get('checkedAt'))
    now=now or dt.datetime.now(dt.timezone.utc)
    if not start or not observed or not target_at or not start<=observed<=now or not start<=target_at<=now:return False
    contexts=source.get('sourceContexts')
    if not isinstance(contexts,list):return False
    native=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='ESPN']
    if len(native)!=1:return False
    scope={'nba':({'nba','nationalbasketballassociation'},'men'),'wnba':({'wnba','womensnationalbasketballassociation'},'women'),'womens-college-basketball':({'ncaaw','wncaa','ncaawomensbasketball','womensncaabasketball','nationalcollegiateathleticassociationwomen'},'women')}.get(native[0].get('leagueSlug'))
    if not scope or identity(target.get('competition')) not in scope[0] or target.get('gender')!=scope[1] or source.get('gender')!=scope[1]:return False
    if any(not isinstance(r.get('fieldEvidence',{}),dict) for r in (target,source)):return False
    if target.get('fieldEvidence',{}).get('halfScores'):return False
    trial=copy.deepcopy(source);trial['halfScores']=None
    if not espn_regulation_halves(trial) or trial.get('halfScoreBasis')!='verified_quarter_sum':return False
    halves=trial['halfScores'];proof=trial['fieldEvidence']['halfScores']
    if source.get('halfScores') not in (None,[],[[],[]],halves):return False
    if source.get('fieldEvidence',{}).get('halfScores') not in (None,proof):return False
    target['halfScores']=copy.deepcopy(halves);target['halfScoreBasis']='verified_quarter_sum'
    target.setdefault('fieldEvidence',{})['halfScores']=copy.deepcopy(proof)
    return True

def retained_beta_espn_halves(target,source,now=None):
    """Preserve verified ESPN-derived halves across an exact Beta refresh."""
    if any(r.get('provider')!='Betapilive' for r in (target,source)) or not exact(target,source):return False
    if any(r.get(k) for r in (target,source) for k in ('sourceConflicts','periodScoreConflict','halfScoreConflict')):return False
    if any(not target.get(k) or target.get(k)!=source.get(k) for k in ('id','source','aId','bId','gender','competition')):return False
    if not re.fullmatch(r'betapilive-basketball-[A-Za-z0-9_-]+',str(target['id'])) or not isinstance(target['source'],str) or not target['source'].startswith('https://stats.betapilive.com/basketball/'):return False
    ids=[target['aId'],target['bId']]
    if any(type(v) not in (int,str) or str(v).strip().casefold() in ('','0','-1','-2','none','null','unknown','undefined') for v in ids) or str(ids[0])==str(ids[1]):return False
    if target.get('halfScores') not in (None,[],[[],[]]) or target.get('halfScoreBasis') not in (None,'','verified_quarter_sum') or source.get('halfScoreBasis')!='verified_quarter_sum':return False
    if any(r.get('discipline')=='ebasketball' or r.get('periodScoreBasis')=='provider_slots_unverified_format' for r in (target,source)):return False
    if any(not isinstance(r.get('fieldEvidence',{}),dict) for r in (target,source)):return False
    if target.get('fieldEvidence',{}).get('halfScores'):return False
    proof=source.get('fieldEvidence',{}).get('halfScores')
    if not isinstance(proof,dict) or proof.get('provider')!='ESPN' or proof.get('periodBasis')!='verified_quarter_sum' or proof.get('overtimeExcluded') is not True:return False
    sid=proof.get('sourceMatchId');url=proof.get('source')
    if not isinstance(sid,str) or not re.fullmatch(r'[0-9]+',sid) or not isinstance(url,str):return False
    match=re.fullmatch(r'https://www\.espn\.com/(nba|wnba|womens-college-basketball)/game/_/gameId/'+sid+r'(?:/[^?#]*)?',url)
    if not match:return False
    scope={'nba':({'nba','nationalbasketballassociation'},'men'),'wnba':({'wnba','womensnationalbasketballassociation'},'women'),'womens-college-basketball':({'ncaaw','wncaa','ncaawomensbasketball','womensncaabasketball','nationalcollegiateathleticassociationwomen'},'women')}[match[1]]
    if identity(target['competition']) not in scope[0] or target['gender']!=scope[1]:return False
    start=instant(target.get('start'));at=instant(proof.get('checkedAt'));old=instant(source.get('checkedAt'));new=instant(target.get('checkedAt'))
    now=now or dt.datetime.now(dt.timezone.utc)
    if not all((start,at,old,new)) or not start<=at<=now or not start<=old<=new<=now:return False
    total=final(target)
    if total is None or total!=final(source):return False
    breakdown=periods(source,total)
    if not breakdown or len(breakdown[0]) not in (4,5) or periods(target,total)!=breakdown:return False
    if len(breakdown[0])==5 and sum(breakdown[0][:4])!=sum(breakdown[1][:4]):return False
    halves=[[sum(side[:2]) for side in breakdown],[sum(side[2:4]) for side in breakdown]]
    if source.get('halfScores')!=halves:return False
    target['halfScores']=copy.deepcopy(halves);target['halfScoreBasis']='verified_quarter_sum'
    target.setdefault('fieldEvidence',{})['halfScores']=copy.deepcopy(proof)
    return True

def fill(target,source):
    if not exact(target,source) or target.get('sourceConflicts') or source.get('sourceConflicts'):return []
    if source.get('provider') not in ('ESPN','Scores24','AiScore','Betapilive') or not isinstance(source.get('source'),str) or not source['source'].startswith('https://') or not instant(source.get('checkedAt')) or not source.get('id'):return []
    # Reject malformed evidence before attempting any fallback mutation.
    if any(row.get('fieldEvidence') is not None and not isinstance(row.get('fieldEvidence'),dict) for row in (target,source)):return []
    changed=[]
    proof={k:source[k] for k in ('provider','source','checkedAt')};proof['sourceMatchId']=source['id']
    def put(k,v):
        # Preserve the actual origin of previously recovered fields. Never
        # relabel an API-derived value as a fresh observation from the row's
        # canonical fixture provider.
        prior=(source.get('fieldEvidence') or {}).get(k)
        evidence=proof
        if isinstance(prior,dict) and prior.get('provider')=='API-Basketball':
            if prior.get('source')!='https://api-sports.io/sports/basketball' or prior.get('basis')!='authorized_exact_fixture' or not instant(prior.get('checkedAt')) or not isinstance(prior.get('sourceMatchId'),str) or not re.fullmatch(r'[1-9][0-9]*',prior['sourceMatchId']):return
            evidence=prior
        elif isinstance(prior,dict) and prior.get('provider') in ('ESPN','Scores24','AiScore','Betapilive') and isinstance(prior.get('source'),str) and prior['source'].startswith('https://') and instant(prior.get('checkedAt')) and prior.get('sourceMatchId'):
            evidence=prior
        if target.get('fieldEvidence') is None:target['fieldEvidence']={}
        target[k]=copy.deepcopy(v);target.setdefault('fieldEvidence',{})[k]=copy.deepcopy(evidence);changed.append(k)
    for k in ('time','country','gender','discipline','round'):
        if not target.get(k) and isinstance(source.get(k),str) and source[k].strip():
            put(k,source[k])
            if k=='country' and k in changed:target['countryBasis']=source.get('countryBasis') or 'source_reported'
    old=final(target);new=final(source)
    if old is not None and old==new and not target.get('periodScoreConflict') and not source.get('periodScoreConflict'):
        good=periods(source,new);before=target.get('periodScores') or [[],[]]
        if good and not periods(target,old) and isinstance(before,list) and len(before)==2 and all(isinstance(x,list) and len(x)<=len(y) and all(points(v)==z for v,z in zip(x,y)) for x,y in zip(before,good)):
            put('periodScores',[[str(x) for x in side] for side in good])
    if retained_api_halves(target,source) or retained_scores24_halves(target,source) or beta_espn_regulation_halves(target,source) or retained_beta_espn_halves(target,source):changed.append('halfScores')
    return changed

def verified_scores24_period_proof(source):
    # Numbered source slots reconcile to the reported final; this proves
    # the scores, not quarter/half/overtime labels or competition format.
    fields=source.get('fieldEvidence')
    if not isinstance(fields,dict):return False
    score=final(source)
    if not periods(source,score) or source.get('periodScoreConflict') or source.get('halfScoreConflict'):return False
    at=instant(source.get('checkedAt'));start=instant(source.get('start'))
    if not at or not start or at<start:return False
    for key,basis in (('periodScores','explicit_numbered_slots_and_final'),('halfScores','explicit_numbered_regulation_and_final')):
        p=fields.get(key)
        if isinstance(p,dict) and p.get('provider')=='Scores24' and p.get('basis')==basis and p.get('sourceMatchId')==source.get('id') and p.get('source')==source.get('source') and p.get('checkedAt')==source.get('checkedAt'):return True
    return False

def scores24_native_board_fields(target,source,now):
    """Reuse a later native Scores24 observation of the same basketball event.
    No new fixture, no cross-provider name-only association, no fabricated score.
    """
    if not exact(target,source) or any(r.get(k) for r in (target,source) for k in ('sourceConflicts','periodScoreConflict','halfScoreConflict')):return []
    mid=target.get('id')
    if not isinstance(mid,str) or not re.fullmatch(r'scores24-basketball-[A-Za-z0-9_-]{1,120}',mid) or source.get('id')!=mid:return []
    if any(r.get('provider')!='Scores24' for r in (target,source)):return []
    url=source.get('source')
    if not isinstance(url,str) or not re.fullmatch(r'https://scores24\.live/en/basketball/m-[A-Za-z0-9-]+',url) or target.get('source')!=url:return []
    ids=[target.get('aId'),target.get('bId')]
    if ids[0]==ids[1] or any(not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',v) or v.lower() in ('0','none','null','unknown','-1','-2') for v in ids) or ids!=[source.get('aId'),source.get('bId')]:return []
    contexts=[]
    for row in (target,source):
        own=[c for c in row.get('sourceContexts',[]) if isinstance(c,dict) and c.get('provider')=='Scores24' and c.get('providerMatchId')==mid.removeprefix('scores24-basketball-')]
        if len(own)!=1:return []
        c=own[0];slug=c.get('leagueSlug')
        if not isinstance(slug,str) or not re.fullmatch(r'[A-Za-z0-9-]+',slug) or c.get('tableKey')!='Scores24|basketball|'+slug or c.get('teamIds')!=ids or c.get('sourceTeamIds')!=ids or c.get('source')!=url:return []
        contexts.append(slug)
    if contexts[0]!=contexts[1]:return []
    before=instant(target.get('checkedAt'));after=instant(source.get('checkedAt'));kickoff=instant(target.get('start'))
    if not before or not after or not kickoff or not before<=after<=now:return []
    if any(not isinstance(r.get('fieldEvidence',{}),dict) for r in (target,source)):return []
    proof={'provider':'Scores24','source':url,'sourceMatchId':mid,'checkedAt':source['checkedAt'],'basis':'exact_native_board_identity'}
    changed=[]
    # Only an explicit, later final with a valid winner can promote a blank
    # scheduled fixture. Do not replace live or terminal results.
    if (target.get('status')=='scheduled' and source.get('status')=='completed' and after>before and after>=kickoff
        and target.get('score') in (None,[],[None,None]) and target.get('winner') is None
        and target.get('periodScores') in (None,[],[[],[]]) and target.get('halfScores') in (None,[],[[],[]])
        and not any(k in target.get('fieldEvidence',{}) for k in ('status','score','winner','periodScores','halfScores'))
        and source.get('statusDetail') in ('ended','finished','ft') and final(source) is not None):
        for k,v in (('status','completed'),('statusDetail',source['statusDetail']),('score',copy.deepcopy(source['score'])),('winner',source['winner'])):
            target[k]=v;target.setdefault('fieldEvidence',{})[k]=dict(proof);changed.append(k)
    # Existing native fill preserves proof. Require native regulation
    # evidence for period recovery from this optional board, not arbitrary slots.
    incoming=copy.deepcopy(source)
    hp=(incoming.get('fieldEvidence') or {}).get('halfScores')
    if not isinstance(hp,dict) or hp.get('basis')!='explicit_numbered_regulation_and_final' or hp.get('provider')!='Scores24' or hp.get('sourceMatchId')!=mid or hp.get('source')!=url or hp.get('checkedAt')!=source['checkedAt']:
        incoming['halfScores']=None
        if not verified_scores24_period_proof(incoming):incoming['periodScores']=[[],[]]
    changed.extend(fill(target,incoming))
    return changed

def project_api_detail_result(record,source):
    """Publish verified API-backed result fields for the same detail ID.
    Do not carry evidence across unverified aliases or disputed results.
    """
    if not isinstance(source,dict) or record.get('id')!=source.get('id') or not exact(record,source):return False
    if any(r.get(k) for r in (record,source) for k in ('sourceConflicts','periodScoreConflict','halfScoreConflict')):return False
    trial=copy.deepcopy(record)
    trial['halfScores']=None
    # If the selected history row has no periods, recover them from the
    # exact daily row using the existing evidence-aware fill path.
    fill(trial,source)
    if trial.get('halfScores')!=source.get('halfScores') or not trial.get('halfScores'):return False
    if not isinstance(trial.get('fieldEvidence'),dict) or trial['fieldEvidence'].get('halfScores')!=(source.get('fieldEvidence') or {}).get('halfScores'):return False
    if record.get('halfScores') not in (None,[],[[],[]],trial['halfScores']):return False
    if record.get('fieldEvidence') is not None and not isinstance(record.get('fieldEvidence'),dict):return False
    # Copy only the two verified score fields and their actual provenance.
    if record.get('fieldEvidence') is None:record['fieldEvidence']={}
    if record.get('periodScores')!=trial.get('periodScores'):
        record['periodScores']=copy.deepcopy(trial['periodScores'])
        record['fieldEvidence']['periodScores']=copy.deepcopy(trial['fieldEvidence']['periodScores'])
    record['halfScores']=copy.deepcopy(trial['halfScores'])
    record['halfScoreBasis']=trial['halfScoreBasis']
    record['fieldEvidence']['halfScores']=copy.deepcopy(trial['fieldEvidence']['halfScores'])
    return True

# Explicit league/feed categories only. Generic NCAA, qualifiers and mixed
# competition names are not sufficient to infer the sex category.
ESPN_GENDER={'basketball/nba':'men','basketball/wnba':'women','basketball/mens-college-basketball':'men','basketball/womens-college-basketball':'women'}
LEAGUE_GENDER={'nba':'men','wnba':'women','wncaa':'women','ncaaw':'women','ncaam':'men','womensncaabasketball':'women','mensncaabasketball':'men','ncaawomensbasketball':'women','ncaamensbasketball':'men','ncaawomen':'women','ncaamen':'men'}

def explicit_category(row):
    """Recover only a blank gender from an explicit existing source category."""
    if '-basketball-' not in str(row.get('id','')) or row.get('gender') or row.get('sourceConflicts'):return False
    if row.get('provider') not in ('ESPN','Scores24','AiScore','Betapilive') or not isinstance(row.get('source'),str) or not row['source'].startswith('https://') or not instant(row.get('checkedAt')):return False
    candidates=[]
    if row.get('provider')=='ESPN':
        for ctx in row.get('sourceContexts') or []:
            if not isinstance(ctx,dict) or ctx.get('provider')!='ESPN':continue
            ids=ctx.get('teamIds')
            if not isinstance(ids,list) or len(ids)!=2 or any(not x for x in ids) or [str(x) for x in ids]!=[str(row.get('aId')),str(row.get('bId'))]:continue
            feed=ctx.get('feed')
            if isinstance(feed,str) and feed in ESPN_GENDER:candidates.append((ESPN_GENDER[feed],'explicit_source_feed',feed))
    category=row.get('competition')
    if isinstance(category,str):
        # Match the whole category, not a substring of an unrelated tournament.
        value=LEAGUE_GENDER.get(identity(category))
        if value:candidates.append((value,'explicit_source_category',category))
        elif re.search(r'\bwomen(?:s|[’\']s)?\b|\bfemale\b',category,re.I) and not re.search(r'\bmixed\b|\bmen(?:s|[’\']s)?\b',category,re.I):
            candidates.append(('women','explicit_source_category',category))
        elif re.search(r'\bmen(?:s|[’\']s)?\b|\bmale\b',category,re.I) and not re.search(r'\bmixed\b|\bwomen(?:s|[’\']s)?\b',category,re.I):
            candidates.append(('men','explicit_source_category',category))
    if not candidates or len({g for g,_,_ in candidates})!=1:return False
    g,basis,label=candidates[0]
    row['gender']=g
    row.setdefault('fieldEvidence',{})['gender']={'provider':row['provider'],'source':row['source'],'checkedAt':row['checkedAt'],'sourceMatchId':row['id'],'basis':basis,'category':label}
    return True


def ncaa_league_country(row,now=None):
    """Classify the verified NCAA league jurisdiction, not the match venue."""
    if row.get('country') or row.get('sourceConflicts') or row.get('provider')!='ESPN':return False
    mid=re.fullmatch(r'espn-basketball-([0-9]+)',str(row.get('id','')))
    observed=instant(row.get('checkedAt'))
    if not mid or not observed or observed>(now or dt.datetime.now(dt.timezone.utc)):return False
    labels={'ncaamensbasketball':'mens-college-basketball','mensncaabasketball':'mens-college-basketball',
            'ncaawomensbasketball':'womens-college-basketball','womensncaabasketball':'womens-college-basketball'}
    slug=labels.get(identity(row.get('competition')))
    if not slug or row.get('gender')!=ESPN_GENDER['basketball/'+slug]:return False
    ids=[str(row.get('aId')),str(row.get('bId'))]
    if ids[0]==ids[1] or any(not re.fullmatch(r'[1-9][0-9]*',v) for v in ids):return False
    source=row.get('source')
    if not isinstance(source,str) or not re.fullmatch(r'https://www\.espn\.com/'+slug+r'/game/_/gameId/'+mid[1]+r'(?:/[^?#]*)?',source):return False
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list):return False
    own=[c for c in contexts if isinstance(c,dict) and c.get('provider')=='ESPN']
    if len(own)!=1:return False
    c=own[0];feed='basketball/'+slug
    if c.get('feed')!=feed or c.get('leagueSlug')!=slug or c.get('source')!=source or c.get('teamIds')!=ids:return False
    if c.get('tableEligible') is False or type(c.get('seasonYear')) is not int or c.get('tableKey')!=f"ESPN|{feed}|{c['seasonYear']}":return False
    if not isinstance(row.get('fieldEvidence',{}),dict) or 'country' in row.get('fieldEvidence',{}):return False
    row['country']='United States'
    row['countryBasis']='league'
    row.setdefault('fieldEvidence',{})['country']={'provider':'ESPN','source':source,'sourceMatchId':row['id'],'checkedAt':row['checkedAt'],
        'basis':'reviewed_league_jurisdiction_not_venue','category':feed,
        'reference':'https://www.ncaa.org/division-i/member-schools/'}
    return True


def attach_espn_event_season(row,event,feed,league_meta,source_board):
    """Store only a season explicitly named on an ordered ESPN fixture."""
    s=event.get('season')
    if not isinstance(s,dict) or type(s.get('year')) is not int or not 1900<=s['year']<=2100:return False
    native=re.fullmatch(r'basketball/(nba|wnba|mens-college-basketball|womens-college-basketball)',str(feed or ''))
    if not native or not re.fullmatch(r'https://site\.api\.espn\.com/apis/site/v2/sports/'+feed+r'/scoreboard\?dates=[0-9]{8}&limit=1000(?:&groups=50)?',str(source_board or '')):return False
    eid=event.get('id');team_ids=[str(row.get(k)) for k in ('aId','bId')]
    if (not isinstance(eid,str) or not re.fullmatch(r'[1-9][0-9]*',eid) or
        row.get('id')!='espn-basketball-'+eid or row.get('provider')!='ESPN' or not instant(row.get('checkedAt')) or
        not all(re.fullmatch(r'[1-9][0-9]*',i) for i in team_ids) or team_ids[0]==team_ids[1]):return False
    events=event.get('competitions')
    if not isinstance(events,list) or len(events)!=1 or not isinstance(events[0],dict) or events[0].get('id')!=eid:return False
    competitors=events[0].get('competitors')
    if not isinstance(competitors,list) or len(competitors)!=2 or not all(isinstance(t,dict) for t in competitors):return False
    ordered={t.get('homeAway'):t for t in competitors}
    if set(ordered)!={'home','away'}:return False
    for side,tid in zip(('home','away'),team_ids):
        t=ordered[side];team=t.get('team')
        if str(t.get('id'))!=tid or not isinstance(team,dict) or str(team.get('id'))!=tid:return False
    expected_key=f"ESPN|{feed}|{s['year']}"
    contexts=row.get('sourceContexts',[])
    if (len(contexts)!=1 or contexts[0].get('provider')!='ESPN' or contexts[0].get('feed')!=feed or
        contexts[0].get('teamIds')!=team_ids or contexts[0].get('tableKey')!=expected_key):return False
    values={'year':s['year']}
    phase=s.get('slug')
    if isinstance(phase,str) and re.fullmatch(r'[a-z0-9-]{1,50}',phase):values['phase']=phase
    season_meta=league_meta.get('season')
    if isinstance(season_meta,dict) and season_meta.get('year')==s['year']:
        label=season_meta.get('displayName')
        if isinstance(label,str) and re.fullmatch(r'[0-9]{4}(?:-[0-9]{2,4})?',label):values['displayName']=label
    row['espnSeason']=values
    row.setdefault('fieldEvidence',{})['espnSeason']={'provider':'ESPN','basis':'explicit_espn_event_season',
        'source':source_board,'sourceMatchId':eid,'teamIds':team_ids,'feed':feed,'checkedAt':row['checkedAt'],
        'verificationStatus':'verified'}
    return True


def retain_espn_event_season(row,prior):
    """Carry an explicit observation through a same-fixture partial refresh."""
    if row.get('espnSeason') or not prior.get('espnSeason') or not exact(row,prior):return
    if row.get('provider')!='ESPN' or any(row.get(k)!=prior.get(k) for k in ('id','provider','aId','bId')):return
    if row.get('sourceConflicts') or prior.get('sourceConflicts'):return
    prior_evidence=prior.get('fieldEvidence');current_evidence=row.get('fieldEvidence',{})
    if not isinstance(prior_evidence,dict) or not isinstance(current_evidence,dict) or not isinstance(prior['espnSeason'],dict):return
    proof=prior_evidence.get('espnSeason')
    if not isinstance(proof,dict) or proof.get('provider')!='ESPN' or proof.get('basis')!='explicit_espn_event_season' or proof.get('verificationStatus')!='verified':return
    team_ids=[str(row.get(k)) for k in ('aId','bId')]
    if proof.get('teamIds')!=team_ids or ('espn-basketball-'+str(proof.get('sourceMatchId')))!=row.get('id'):return
    contexts=row.get('sourceContexts')
    if not isinstance(contexts,list) or not any(isinstance(c,dict) and c.get('provider')=='ESPN' and c.get('feed')==proof.get('feed') and
               c.get('teamIds')==team_ids and c.get('seasonYear')==prior['espnSeason'].get('year') for c in contexts):return
    original=instant(proof.get('checkedAt'));current=instant(row.get('checkedAt'))
    if not original or not current or original>current:return
    row['espnSeason']=copy.deepcopy(prior['espnSeason'])
    row.setdefault('fieldEvidence',{})['espnSeason']=copy.deepcopy(proof)


def espn_regulation_halves(row):
    """Use the documented competition format and reconcile each OT to the final."""
    total=final(row)
    if not total or row.get('halfScores') not in (None,[],[[],[]]) or row.get('halfScoreConflict') or row.get('periodScoreConflict') or row.get('provider')!='ESPN':
        return False
    game=re.fullmatch(r'espn-basketball-([0-9]+)',str(row.get('id','')))
    sources=[v for v in row.get('sourceContexts',[]) if isinstance(v,dict) and v.get('provider')=='ESPN']
    if not game or len(sources)!=1 or not instant(row.get('checkedAt')):
        return False
    ctx=sources[0]
    league=ctx.get('leagueSlug','')
    regular={'mens-college-basketball':2,'womens-college-basketball':4,'nba':4,'wnba':4}.get(league)
    if not regular or ctx.get('feed')!='basketball/'+league or ctx.get('teamIds')!=[row.get('aId'),row.get('bId')]:
        return False
    if ctx.get('source')!=row.get('source') or not re.fullmatch(r'https://www\.espn\.com/'+league+'/game/_/gameId/'+game[1]+r'(?:/[^?#]*)?',str(ctx.get('source'))):
        return False
    checked_at=row['checkedAt']
    proof=(row.get('fieldEvidence') or {}).get('periodScores')
    if proof is not None:
        # A retained period observation can be used only when it belongs to
        # this exact native event. Keep the timestamp of the actual scores.
        ids=[row.get('aId'),row.get('bId')]
        if (not isinstance(proof,dict) or proof.get('provider')!='ESPN' or proof.get('source')!=row.get('source') or
            proof.get('sourceMatchId') not in (game[1], row['id']) or proof.get('sourceSidesReversed') is True or
            proof.get('teamIds') not in (None,ids) or proof.get('sourceTeamIds') not in (None,ids)):
            return False
        start=instant(row.get('start'));observed=instant(proof.get('checkedAt'))
        if not start or not observed or not start<=observed<=instant(checked_at):return False
        checked_at=proof['checkedAt']
    breakdown=periods(row,total)
    if not breakdown or len(breakdown[0])<regular:
        return False
    extra=len(breakdown[0])-regular
    expected='Final' if extra==0 else 'Final/OT' if extra==1 else f'Final/{extra}OT'
    if row.get('statusDetail')!=expected:
        return False
    for end in range(regular,regular+extra):
        if sum(breakdown[0][:end])!=sum(breakdown[1][:end]):
            return False
    half=regular//2
    row['halfScores']=[[sum(side[:half]) for side in breakdown],[sum(side[half:regular]) for side in breakdown]]
    row['halfScoreBasis']='reported_halves' if regular==2 else 'verified_quarter_sum'
    row.setdefault('fieldEvidence',{})['halfScores']={'provider':'ESPN','source':ctx['source'],'sourceMatchId':game[1],
        'checkedAt':checked_at,'periodBasis':'reported_halves' if regular==2 else 'verified_quarter_sum','overtimeExcluded':True}
    return True
