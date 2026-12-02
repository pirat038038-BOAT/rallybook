"""Review NCAA fixture coverage and candidate identities; private offline only.

Similarity is a review hint, never an identity approval. Do not write matches,
prices, aliases, timestamps or provider data. Distinguish lack of NCAA rows
from name/time conflicts and gender/competition conflicts.
"""
import pathlib,runpy,json,re
from collections import Counter
from difflib import SequenceMatcher
ROOT=pathlib.Path(__file__).resolve().parents[1]
R=runpy.run_path(str(ROOT/'scripts/replay-api-basketball-matching.py'))
I=R['I'];M=R['M'];P=R['P']
def ncaa_category(row):
    name=M['textkey'](row.get('competition'))
    gender=M['textkey'](row.get('gender'))
    if 'ncaa' not in name and 'nationalcollegiateathleticassociation' not in name:return None
    # No inferred women's identity from a men's nickname.
    label_women=name=='wncaa' or any(x in name for x in ('women','female'))
    label_men=not label_women and (name.endswith('men') or name.endswith('male'))
    if label_women and gender in ('men','male','m') or label_men and gender in ('women','female','w'):return 'conflict'
    if label_women or gender in ('women','female','w'):return 'women'
    if label_men or gender in ('men','male','m'):return 'men'
    if name in ('ncaa','nationalcollegiateathleticassociationncaa','nationalcollegiateathleticassociation'):return 'unmarked'
    return 'other'
def similarity(a,b):
    a,b=M['textkey'](a),M['textkey'](b)
    if not a or not b:return 0
    if a==b:return 1
    return SequenceMatcher(None,a,b,autojunk=False).ratio()
def score_pair(v):
    if not isinstance(v,list) or len(v)!=2:return None
    if not all(type(x) is int or isinstance(x,str) and x.isascii() and x.isdecimal() and len(x)<5 for x in v):return None
    nums=tuple(int(x) for x in v)
    return nums if all(0<=x<10000 for x in nums) and nums[0]!=nums[1] else None
def review_tokens(name,group):
    # Only a terminal, separated women's marker may be removed for REVIEW.
    # Do not remove school, campus, city, age or division qualifiers.
    text=str(name or '').strip()
    if group=='women':
        text=re.sub(r'(?:\s+\((?:women|w|zh)\)|\s+(?:women|w))
    source=[r for r in source if r.get('leagueId') in ('116','423') and M['country_key'](r.get('country'))=='US']
    canonical=[r for r in canonical if r.get('date')==day and not r.get('sourceConflicts') and M['country_key'](r.get('country'))=='US' and ncaa_category(r)]
    sources=[{'id':r['sourceMatchId'],'home':r['a'],'away':r['b'],'homeId':r.get('aId'),'awayId':r.get('bId'),'league':r['competition'],'leagueId':r['leagueId'],'season':r.get('season'),'country':r.get('country'),'kickoff_utc':r['start'],'status':r.get('sourceStatus'),'reportedTotal':r.get('score') if r.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']} for r in source]
    # The full resolver must see the full canonical board (caller passes it
    # separately to avoid a false claim of a unique cross-league mapping).
    return sources,canonical
def evaluate(src,can,day):
    all_sources=[{'id':r['sourceMatchId'],'home':r['a'],'away':r['b'],'homeId':r.get('aId'),'awayId':r.get('bId'),'league':r['competition'],'leagueId':r['leagueId'],'season':r.get('season'),'country':r.get('country'),'kickoff_utc':r['start'],'status':r.get('sourceStatus'),'reportedTotal':r.get('score') if r.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']} for r in src]
    _,links,_=I['resolve_games'](all_sources,can,'basketball')
    sources,rows=review(src,can,day)
    categories=Counter(ncaa_category(r) for r in rows)
    results={}
    for league,group in [('116','men'),('423','women')]:
        scope=[f for f in sources if f['leagueId']==league]
        eligible=[r for r in rows if ncaa_category(r)==group or group=='men' and ncaa_category(r)=='unmarked']
        counts=Counter();examples=[];extended_counts=Counter();extended_examples=[]
        for f in scope:
            if f['id'] in links:counts['matched']+=1;continue
            t=M['instant'](f.get('kickoff_utc'))
            if not t:counts['invalid_time']+=1;continue
            hints=[]
            near=False
            for row in eligible:
                u=M['instant'](row.get('start'))
                if not u:continue
                delta=abs((u-t).total_seconds())
                if delta<=3600:near=True
                for reverse in (False,True):
                    a,b=(row.get('b'),row.get('a')) if reverse else (row.get('a'),row.get('b'))
                    sims=(similarity(f['home'],a),similarity(f['away'],b))
                    exact=sum(x==1 for x in sims)
                    total=score_pair(f.get('reportedTotal'));score=score_pair(row.get('score'))
                    corroborated=bool(total and score and f['status'] in ('FT','AOT') and row.get('status')=='completed' and total==(score[::-1] if reverse else score))
                    if delta>3600 and exact!=2:continue
                    if not (exact==2 or delta<60 and exact==1 and min(sims)>=0.35 or delta<60 and corroborated and min(sims)>=0.55 or delta<60 and min(sims)>=0.75):continue
                    hints.append((exact,corroborated,delta,min(sims),row,reverse))
            hints.sort(key=lambda h:(-h[0],-h[1],h[2],-h[3],h[4]['id']))
            if hints:
                best=hints[0];kind='exact_pair_review' if best[0]==2 else 'one_exact_review' if best[0]==1 else 'both_names_review'
                counts[kind]+=1
                examples.append({'sourceId':f['id'],'sourceTeamIds':[f['homeId'],f['awayId']],'sourceTeams':[f['home'],f['away']],'sourceStart':f['kickoff_utc'],'sourceStatus':f['status'],'sourceTotal':f['reportedTotal'],'candidateCount':len({h[4]['id'] for h in hints}),'candidates':[{'id':h[4]['id'],'teams':[h[4].get('a'),h[4].get('b')],'competition':h[4].get('competition'),'gender':h[4].get('gender'),'start':h[4].get('start'),'status':h[4].get('status'),'score':h[4].get('score'),'exactTeams':h[0],'sameFinal':h[1],'deltaSeconds':h[2],'minNameSimilarity':round(h[3],3),'reversed':h[5]} for h in hints[:2]]})
            elif not eligible:counts['no_canonical_scope']+=1
            elif near:counts['nearby_but_no_identity_hint']+=1
            else:counts['no_nearby_canonical_fixture']+=1
            if not hints:
                extra=unresolved_review(f,eligible,group)
                extended_counts[extra['reason']]+=1
                extended_examples.append({'sourceId':f['id'],'sourceTeamIds':[f['homeId'],f['awayId']],'sourceTeams':[f['home'],f['away']],'sourceStart':f['kickoff_utc'],'sourceStatus':f['status'],'sourceTotal':f['reportedTotal'],**extra})
        # Prioritize actionable examples, but retain a few genuine no-anchor
        # fixtures to see if the feeds actually contain different opponents.
        extended_examples.sort(key=lambda e:(not bool(e['candidateCount']),e['candidateCount']!=1,e['sourceId']))
        results[group]={'sourceRows':len(scope),'canonicalScopeRows':len(eligible),'counts':dict(counts),'examples':examples[:35],'extendedReviewCounts':dict(extended_counts),'extendedExamples':extended_examples[:25]}
    return {'date':day,'reviewOnly':True,'canonicalCategories':dict(categories),'ncaa':results}
if __name__=='__main__':
    dist=ROOT/'dist'
    for path in sorted((dist/'basketball-api').glob('????-??-??.json.gz'))[-3:]:
        day=path.name[:10]
        src,ss=P['read_input'](M['read'],path,day,'matches')
        can,cs=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
        if ss!='ok' or cs!='ok' or src.get('provider')!='API-Basketball' or src.get('sourceOnly') is not True:continue
        result=evaluate(src['matches'],can['matches'],day)
        print('NCAA_REVIEW '+json.dumps(result,ensure_ascii=True),flush=True)
,'',text,flags=re.I)
    return tuple(k for v in re.findall(r"[^\W_]+",text,flags=re.UNICODE) if (k:=M['textkey'](v)))

def school_anchor(a,b,group):
    x,y=review_tokens(a,group),review_tokens(b,group)
    if not x or not y:return 0
    if x==y:return 3
    # Exact school-token prefix, not substring or fuzzy token overlap.
    # A single generic token is not evidence of a distinct campus.
    short,long=sorted((x,y),key=len)
    if len(short)>=2 and len(long)>len(short) and long[:len(short)]==short:return 2
    if len(short)==1 and len(short[0])>=6 and len(long)>1 and long[:1]==short and short[0] not in ('college','university','central','western','eastern','northern','southern','national','christian'):return 1
    return 0

def unresolved_review(f,eligible,group):
    t=M['instant'](f.get('kickoff_utc'))
    if not t:return {'reason':'invalid_time','candidateCount':0,'candidates':[]}
    total=score_pair(f.get('reportedTotal'));candidates=[];nearest=None
    for row in eligible:
        u=M['instant'](row.get('start'))
        if not u:continue
        delta=abs((u-t).total_seconds())
        nearest=delta if nearest is None else min(nearest,delta)
        if delta>43200:continue
        for reverse in (False,True):
            a,b=(row.get('b'),row.get('a')) if reverse else (row.get('a'),row.get('b'))
            anchors=(school_anchor(f['home'],a,group),school_anchor(f['away'],b,group))
            score=score_pair(row.get('score'))
            same_final=bool(total and score and f.get('status') in ('FT','AOT') and row.get('status')=='completed' and total==(score[::-1] if reverse else score))
            # Both names must have evidence, or a final score plus a strong
            # school anchor. Never use a matching score alone as identity.
            if not (min(anchors)>=2 or min(anchors)>=1 and max(anchors)>=2 or same_final and max(anchors)>=2):continue
            candidates.append({'id':row['id'],'teams':[row.get('a'),row.get('b')],'start':row.get('start'),'status':row.get('status'),'score':row.get('score'),'anchors':list(anchors),'sameFinal':same_final,'deltaSeconds':delta,'reversed':reverse})
    candidates.sort(key=lambda c:(-int(c['sameFinal']),-min(c['anchors']),-max(c['anchors']),c['deltaSeconds'],c['id'],c['reversed']))
    if not candidates:reason='no_school_or_score_anchor' if eligible else 'no_canonical_scope'
    elif len(candidates)!=1:reason='ambiguous_extended_candidates'
    elif candidates[0]['deltaSeconds']>=60:reason='time_difference_review'
    elif candidates[0]['sameFinal']:reason='final_score_and_school_review'
    else:reason='school_name_review'
    return {'reason':reason,'nearestKickoffSeconds':nearest,'candidateCount':len(candidates),'candidates':candidates[:3]}

def review(source,canonical,day):
    source=[r for r in source if r.get('leagueId') in ('116','423') and M['country_key'](r.get('country'))=='US']
    canonical=[r for r in canonical if r.get('date')==day and not r.get('sourceConflicts') and M['country_key'](r.get('country'))=='US' and ncaa_category(r)]
    sources=[{'id':r['sourceMatchId'],'home':r['a'],'away':r['b'],'homeId':r.get('aId'),'awayId':r.get('bId'),'league':r['competition'],'leagueId':r['leagueId'],'season':r.get('season'),'country':r.get('country'),'kickoff_utc':r['start'],'status':r.get('sourceStatus'),'reportedTotal':r.get('score') if r.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']} for r in source]
    # The full resolver must see the full canonical board (caller passes it
    # separately to avoid a false claim of a unique cross-league mapping).
    return sources,canonical
def evaluate(src,can,day):
    all_sources=[{'id':r['sourceMatchId'],'home':r['a'],'away':r['b'],'homeId':r.get('aId'),'awayId':r.get('bId'),'league':r['competition'],'leagueId':r['leagueId'],'season':r.get('season'),'country':r.get('country'),'kickoff_utc':r['start'],'status':r.get('sourceStatus'),'reportedTotal':r.get('score') if r.get('scoreBasis')=='provider_reported' else None,'sport':M['SPORTS']['basketball']} for r in src]
    _,links,_=I['resolve_games'](all_sources,can,'basketball')
    sources,rows=review(src,can,day)
    categories=Counter(ncaa_category(r) for r in rows)
    results={}
    for league,group in [('116','men'),('423','women')]:
        scope=[f for f in sources if f['leagueId']==league]
        eligible=[r for r in rows if ncaa_category(r)==group or group=='men' and ncaa_category(r)=='unmarked']
        counts=Counter();examples=[]
        for f in scope:
            if f['id'] in links:counts['matched']+=1;continue
            t=M['instant'](f.get('kickoff_utc'))
            if not t:counts['invalid_time']+=1;continue
            hints=[]
            near=False
            for row in eligible:
                u=M['instant'](row.get('start'))
                if not u:continue
                delta=abs((u-t).total_seconds())
                if delta<=3600:near=True
                for reverse in (False,True):
                    a,b=(row.get('b'),row.get('a')) if reverse else (row.get('a'),row.get('b'))
                    sims=(similarity(f['home'],a),similarity(f['away'],b))
                    exact=sum(x==1 for x in sims)
                    total=score_pair(f.get('reportedTotal'));score=score_pair(row.get('score'))
                    corroborated=bool(total and score and f['status'] in ('FT','AOT') and row.get('status')=='completed' and total==(score[::-1] if reverse else score))
                    if delta>3600 and exact!=2:continue
                    if not (exact==2 or delta<60 and exact==1 and min(sims)>=0.35 or delta<60 and corroborated and min(sims)>=0.55 or delta<60 and min(sims)>=0.75):continue
                    hints.append((exact,corroborated,delta,min(sims),row,reverse))
            hints.sort(key=lambda h:(-h[0],-h[1],h[2],-h[3],h[4]['id']))
            if hints:
                best=hints[0];kind='exact_pair_review' if best[0]==2 else 'one_exact_review' if best[0]==1 else 'both_names_review'
                counts[kind]+=1
                examples.append({'sourceId':f['id'],'sourceTeamIds':[f['homeId'],f['awayId']],'sourceTeams':[f['home'],f['away']],'sourceStart':f['kickoff_utc'],'sourceStatus':f['status'],'sourceTotal':f['reportedTotal'],'candidateCount':len({h[4]['id'] for h in hints}),'candidates':[{'id':h[4]['id'],'teams':[h[4].get('a'),h[4].get('b')],'competition':h[4].get('competition'),'gender':h[4].get('gender'),'start':h[4].get('start'),'status':h[4].get('status'),'score':h[4].get('score'),'exactTeams':h[0],'sameFinal':h[1],'deltaSeconds':h[2],'minNameSimilarity':round(h[3],3),'reversed':h[5]} for h in hints[:2]]})
            elif not eligible:counts['no_canonical_scope']+=1
            elif near:counts['nearby_but_no_identity_hint']+=1
            else:counts['no_nearby_canonical_fixture']+=1
        results[group]={'sourceRows':len(scope),'canonicalScopeRows':len(eligible),'counts':dict(counts),'examples':examples[:35]}
    return {'date':day,'reviewOnly':True,'canonicalCategories':dict(categories),'ncaa':results}
if __name__=='__main__':
    dist=ROOT/'dist'
    for path in sorted((dist/'basketball-api').glob('????-??-??.json.gz'))[-3:]:
        day=path.name[:10]
        src,ss=P['read_input'](M['read'],path,day,'matches')
        can,cs=P['read_input'](M['read'],dist/'sports-daily'/'basketball'/(day+'.json.gz'),day,'matches')
        if ss!='ok' or cs!='ok' or src.get('provider')!='API-Basketball' or src.get('sourceOnly') is not True:continue
        result=evaluate(src['matches'],can['matches'],day)
        print('NCAA_REVIEW '+json.dumps(result,ensure_ascii=True),flush=True)
