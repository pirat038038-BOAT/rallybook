"""Player profiles from explicit provider records, not inferred team rosters."""
from collections import defaultdict
from volleyball_freshness import parse_stamp

METRICS=("points","attack_points","block_points","aces","digs","assists","receptions")

def player_views(fixtures, players=(), previous=()):
    ids={(m.get("source"),m["id"]):m for m in fixtures}
    profiles={}
    def entry(source,pid):
        return profiles.setdefault((source,pid),dict(source=source,player_id=pid,name=pid,
            nationality=None,position=None,height_cm=None,appearances=[],current_team=None))
    for p in previous:
        if not isinstance(p,dict) or not p.get("source") or not p.get("player_id"): continue
        r=entry(p["source"],p["player_id"])
        for k in ("name","nationality","position","height_cm","current_team"):
            if k in p: r[k]=p[k]
        r["appearances"]=[a for a in p.get("appearances",[]) if (r["source"],a.get("match_id")) in ids]
    for p in players:
        if not isinstance(p,dict): continue
        source,pid=p.get("source"),p.get("player_id")
        if not all(isinstance(v,str) and v.strip() for v in (source,pid)): continue
        r=entry(source,pid)
        for k in ("name","nationality","position"):
            if isinstance(p.get(k),str) and p[k].strip(): r[k]=p[k]
        h=p.get("height_cm")
        if type(h) in (int,float) and 100<=h<=250: r["height_cm"]=h
        club=p.get("current_team")
        if isinstance(club,dict) and all(isinstance(club.get(k),str) and club[k] for k in ("team_id","name","as_of")):
            try:
                when=parse_stamp(club["as_of"])
                prior=r["current_team"]
                if prior is None or when>=parse_stamp(prior["as_of"]):
                    r["current_team"]={k:club[k] for k in ("team_id","name","as_of")}
            except (ValueError,TypeError,AttributeError): pass
        for a in p.get("appearances",[]) or []:
            if not isinstance(a,dict): continue
            m=ids.get((source,a.get("match_id")))
            if not m or m.get("status")!="finished" or a.get("team_id") not in (m["home_id"],m["away_id"]): continue
            side="home" if a["team_id"]==m["home_id"] else "away"
            stats={k:a[k] for k in METRICS if type(a.get(k)) is int and a[k]>=0}
            r["appearances"].append(dict(match_id=m["id"],date=m["start_at"],team_id=a["team_id"],
                team_name=m.get(side+"_name") or a["team_id"],discipline=m.get("discipline","indoor"),stats=stats))
    result=[]
    for _,r in sorted(profiles.items()):
        by_id={a["match_id"]:a for a in r["appearances"]}
        rows=sorted(by_id.values(),key=lambda a:(parse_stamp(a["date"]),a["match_id"]))
        r["appearances"]=rows
        r["observed_teams"]=[]
        for a in rows:
            if not r["observed_teams"] or r["observed_teams"][-1]["team_id"]!=a["team_id"]:
                r["observed_teams"].append({k:a[k] for k in ("team_id","team_name","date")})
        r["windows"]={}
        for n in (5,10,15,20,25,None):
            sample=rows[-n:] if n else rows
            totals={}
            for k in METRICS:
                values=[a["stats"][k] for a in sample if k in a["stats"]]
                totals[k]=dict(total=sum(values) if values else None,reported_matches=len(values),
                    average=sum(values)/len(values) if values else None)
            r["windows"][str(n) if n else "all"]=dict(appearances=len(sample),metrics=totals)
        result.append(r)
    return result
