"""Bounded pre-match football archive statistics; no provider requests."""
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date, datetime
from zoneinfo import ZoneInfo
import re

WINDOWS=(5,10,15,20,25)
def valid_key(v):
    return isinstance(v,str) and bool(v.strip()) and v.split('|')[-1].strip().lower() not in ('','0','-1','-2','none','null','undefined','unknown')
def day(v):
    try:return date.fromisoformat(v)
    except (TypeError,ValueError):return None
def start_time(r):
    try:
        t=datetime.fromisoformat(r.get('start'))
        return t.timestamp() if t.utcoffset() is not None and t.astimezone(ZoneInfo('Asia/Bangkok')).date()==day(r.get('date')) else None
    except (ValueError,TypeError,OverflowError):return None
def score_pair(v):
    return isinstance(v,list) and len(v)==2 and all(type(x) is int and 0<=x<=999 or isinstance(x,str) and re.fullmatch(r'[0-9]{1,3}',x) for x in v)
def valid_final(r):
    return isinstance(r,dict) and isinstance(r.get('id'),str) and bool(r['id']) and r.get('status')=='completed' and not r.get('sourceConflicts') and not r.get('supplemental') and type(r.get('winner')) in (int,str) and r['winner'] in (1,2,'draw') and score_pair(r.get('score')) and day(r.get('date')) is not None and valid_key(r.get('aKey')) and valid_key(r.get('bKey')) and r['aKey']!=r['bKey']

class Archive:
    def __init__(self,matches):
        ids=Counter(r['id'] for r in matches if isinstance(r,dict) and isinstance(r.get('id'),str))
        teams=defaultdict(list); pairs=defaultdict(list)
        # Same kickoff and canonical pair with multiple history IDs is
        # ambiguous even if scores agree. Exclude all, not just one provider.
        # Include nonfinal observations in collision detection so a disputed
        # sibling cannot be silently ignored by the final-only filter.
        groups=defaultdict(list)
        for r in matches:
            if not isinstance(r,dict) or not valid_key(r.get('aKey')) or not valid_key(r.get('bKey')) or r['aKey']==r['bKey']:continue
            t=start_time(r)
            if t is not None:groups[(t,*sorted((r['aKey'],r['bKey'])))].append(r)
        alias_counts=Counter()
        def aliases(r):
            values=r.get('aliasIds')
            return {r['id'],*(v for v in values if isinstance(v,str) and v.strip())} if isinstance(values,list) else {r['id']}
        for r in matches:
            if isinstance(r,dict) and isinstance(r.get('id'),str):
                alias_counts.update(aliases(r))
        self.integrity=Counter()
        self.accepted_ids=set()
        for r in matches:
            if not valid_final(r) or ids[r['id']]!=1 or r.get('kickoffConfirmed') is False:
                self.integrity['invalidFinalOrDuplicateId']+=1;continue
            a,b=r['aKey'],r['bKey'];d=day(r['date']);stamp=start_time(r)
            if stamp is None:
                self.integrity['invalidKickoff']+=1;continue
            if len(groups[(stamp,*sorted((a,b)))])!=1 or any(alias_counts[v]!=1 for v in aliases(r)):
                self.integrity['ambiguousFixtureOrAlias']+=1;continue
            self.integrity['accepted']+=1
            self.accepted_ids.add(r['id'])
            # Use the stored winner rather than infer from FT in penalty-decided matches.
            outcome='D' if r['winner']=='draw' else 'W' if r['winner']==1 else 'L'
            opposite={'W':'L','D':'D','L':'W'}[outcome]
            teams[(a,'overall')].append((d,stamp,r['id'],outcome))
            teams[(a,'home')].append(teams[(a,'overall')][-1])
            teams[(b,'overall')].append((d,stamp,r['id'],opposite))
            teams[(b,'away')].append(teams[(b,'overall')][-1])
            k=tuple(sorted((a,b)))
            pairs[k].append((d,stamp,r['id'],outcome if a==k[0] else opposite))
        self.teams={k:sorted(v) for k,v in teams.items()}
        self.pairs={k:sorted(v) for k,v in pairs.items()}
    @staticmethod
    def summarize(rows,cutoff,reverse=False):
        end=bisect_left(rows,(cutoff,))
        last=rows[max(0,end-max(WINDOWS)):end]
        result={}
        for n in WINDOWS:
            sample=last[-n:]
            c=Counter(r[3] for r in sample)
            w,l=(c['L'],c['W']) if reverse else (c['W'],c['L'])
            result[str(n)]={'played':len(sample),'wins':w,'draws':c['D'],'losses':l,'complete':len(sample)==n}
        return result
    def project(self,pair,fixture_day):
        cutoff=day(fixture_day)
        if not cutoff or not isinstance(pair,(list,tuple)) or len(pair)!=2 or not all(valid_key(v) for v in pair) or pair[0]==pair[1]:return None
        a,b=pair;k=tuple(sorted(pair))
        return {'basis':'canonical_completed_archive_before_fixture_date','cutoffDate':fixture_day,
                'teams':[{scope:self.summarize(self.teams.get((tid,scope),[]),cutoff) for scope in ('overall','home','away')} for tid in pair],
                'h2h':self.summarize(self.pairs.get(k,[]),cutoff,a!=k[0])}
