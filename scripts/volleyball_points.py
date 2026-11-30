"""Validate explicit rally scores, without reconstructing missing points."""

def point_views(fixtures, records=(), previous=()):
    matches={m["id"]:m for m in fixtures}
    result={}
    rejected=0
    for rec in [*previous,*records]:
        if not isinstance(rec,dict): rejected+=1; continue
        mid=rec.get("match_id")
        if not isinstance(mid,str) or mid not in matches: rejected+=1; continue
        m=matches[mid]
        if rec.get("source")!=m.get("source"): rejected+=1; continue
        set_no=rec.get("set")
        max_sets=3 if m.get("discipline")=="beach" else 5
        if type(set_no) is not int or not 1<=set_no<=max_sets: rejected+=1; continue
        scores=rec.get("scores")
        if not isinstance(scores,list) or not scores: rejected+=1; continue
        clean=[]
        last=[0,0]
        valid=True
        target=15 if set_no==max_sets else (21 if max_sets==3 else 25)
        for score in scores:
            if not isinstance(score,list) or len(score)!=2 or any(type(v) is not int or v<0 for v in score):
                valid=False; break
            if max(last)>=target and abs(last[0]-last[1])>=2:
                valid=False; break
            delta=[score[0]-last[0],score[1]-last[1]]
            if delta not in ([1,0],[0,1]):
                valid=False; break
            clean.append(score[:]);last=score
        if not valid: rejected+=1; continue
        final=m.get("sets") or []
        terminal=max(last)>=target and abs(last[0]-last[1])>=2
        if terminal and len(final)>=set_no and list(final[set_no-1])!=last:
            rejected+=1; continue
        complete=bool(terminal and len(final)>=set_no and list(final[set_no-1])==last)
        # A finished match with conflicting partial history is not published as complete.
        if len(final)>=set_no and any(last[i]>final[set_no-1][i] for i in (0,1)):
            rejected+=1; continue
        a=b=0; max_a=max_b=0
        for i,score in enumerate(clean):
            prior=clean[i-1] if i else [0,0]
            if score[0]>prior[0]: a+=1;b=0;max_a=max(max_a,a)
            else: b+=1;a=0;max_b=max(max_b,b)
        prior=result.get((mid,set_no))
        if prior and len(prior["scores"])>len(clean) and prior["scores"][:len(clean)]==clean:
            # A truncated but otherwise identical provider update must not erase rallies.
            continue
        result[(mid,set_no)]=dict(match_id=mid,source=m["source"],set=set_no,scores=clean,
            complete=complete,max_run_a=max_a,max_run_b=max_b,rallies=len(clean))
    return [result[k] for k in sorted(result)],rejected
