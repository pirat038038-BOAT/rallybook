"""Source-scoped team profiles and chart data for available match history."""
from collections import defaultdict
from volleyball_statistics import summarize

def profiles(fixtures):
    indexed=defaultdict(list)
    names={}
    for m in fixtures:
        source=m.get("source")
        if not source: continue
        discipline=m.get("discipline","indoor")
        for side in ("home","away"):
            team=m.get(side+"_id")
            if not team: continue
            key=(source,discipline,team)
            indexed[key].append(m)
            if m.get(side+"_name"): names[key]=m[side+"_name"]
    output=[]
    for (source,discipline,team),matches in sorted(indexed.items()):
        windows={}
        for venue in ("all","home","away","neutral"):
            windows[venue]={}
            for limit in (5,10,15,20,25,None):
                result=summarize(matches,team,limit=limit,venue=venue,discipline=discipline)
                if limit is None:
                    result["trend"]=result["trend"][-25:]
                windows[venue][str(limit) if limit else "all"]=result
        output.append({"source":source,"discipline":discipline,"team_id":team,
            "name":names.get((source,discipline,team),team),"windows":windows})
    return output
