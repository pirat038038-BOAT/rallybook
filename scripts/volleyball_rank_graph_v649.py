"""V6.49 historical rank chart, based solely on V6.41 as-of rank pairs.

A selected team's perspective is preserved even when away. Missing ranks
leave gaps; changing table scope breaks line segments. SVG is local and
requires no client-side dependencies or network.
"""
from html import escape
from volleyball_opponent_rank_v641 import build as rank_audit

WINDOWS=(5,10,15,20,25)

def build(conn,now,*,league_key,season,team_id,window=25,start_day=None,days=366,
          source_id=None,phase=None,pool=None):
    if not league_key or not season or type(team_id) is not int or team_id<1 or window not in WINDOWS:
        raise ValueError("Select league, season, team and a supported window")
    report=rank_audit(conn,now,league_key=league_key,season=season,team_id=team_id,
        source_id=source_id,phase=phase,pool=pool,start_day=start_day,days=days,page_size=window)
    if report["state"]!="audited":return report
    rows=[]
    for r in reversed(report["rows"]):
        home=r["homeId"]==team_id
        own,opp=(r["rankA"],r["rankB"]) if home else (r["rankB"],r["rankA"])
        rows.append({"id":r["id"],"date":r["date"],"time":r["time"],
            "team":r["teamA"] if home else r["teamB"],"opponent":r["teamB"] if home else r["teamA"],
            "side":"home" if home else "away","ownRank":own,"opponentRank":opp,
            "rankDifference":opp-own if own is not None and opp is not None else None,
            "result":r["resultA"] if home else r["resultB"],"rankState":r["rankState"],
            "source":r["source"],"phase":r["phase"],"pool":r["pool"],
            "effectiveAt":r["effectiveAt"],"observedAt":r["observedAt"]})
    return {"version":"6.49","state":"audited","targetCompetitions":report["targetCompetitions"],
        "startDay":report["startDay"],"days":days,"window":window,"storedMatches":report["total"],
        "plottedMatches":len(rows),"rankPairs":sum(r["ownRank"] is not None for r in rows),"rows":rows,
        "note":"Rank 1 is at the top of the right axis. Left axis = opponent rank minus selected team rank. Blue/red bars represent stored W/L, grey unknown. Missing ranks remain gaps. Different source/phase/pool segments are not joined. No current-rank substitution."}

def svg(rows):
    if not rows:return '<p>No stored matches in this selection.</p>'
    n=len(rows);width=max(820,150+n*88);height=440
    left,right,top,bottom=86,width-86,68,340
    plot=bottom-top
    diffs=[abs(r["rankDifference"]) for r in rows if r["rankDifference"] is not None]
    limit=max([1,*diffs])
    maxrank=max([2,*[v for r in rows for v in (r["ownRank"],r["opponentRank"]) if v is not None]])
    def x(i):return left+(i+.5)*(right-left)/n
    def ydiff(v):return top+plot*(limit-v)/(2*limit)
    def yrank(v):return top+plot*(v-1)/(maxrank-1)
    def esc(v):return escape(str(v),quote=True)
    def txt(xp,yp,label,**attrs):
        return '<text x="%.2f" y="%.2f" %s>%s</text>'%(xp,yp," ".join(k.replace("_","-")+'="'+esc(v)+'"' for k,v in attrs.items()),esc(label))
    def line(x1,y1,x2,y2,color,dash=""):
        return '<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="1.5"%s/>'%(x1,y1,x2,y2,color,' stroke-dasharray="'+dash+'"' if dash else "")
    parts=['<div class="scroll"><svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Historical ranking dual axis chart" width="%s" height="%s" viewBox="0 0 %s %s" font-family="system-ui,sans-serif" font-size="12">'%(width,height,width,height),
        '<title>Historical rankings before kickoff</title>','<rect width="100%" height="100%" fill="white"/>']
    parts.extend([txt(left,20,"Rank difference (opponent − own)",fill="#334155"),txt(right,20,"Rank (1 = best)",fill="#334155",text_anchor="end"),
        txt(left,42,"Own rank — blue  |  Opponent rank — orange  |  Bars: W blue / L red / unknown grey",fill="#334155")])
    for v in sorted(set((-limit,0,limit))):
        y=ydiff(v);parts.append(line(left,y,right,y,"#d8e0e8" if v else "#64748b","4 3" if v else ""))
        parts.append(txt(left-10,y+4,v,text_anchor="end",fill="#334155"))
    for rank in sorted(set((1,maxrank,(maxrank+1)//2))):
        parts.append(txt(right+10,yrank(rank)+4,rank,fill="#334155"))
    parts.extend([line(left,top,left,bottom,"#94a3b8"),line(right,top,right,bottom,"#94a3b8")])
    for i,r in enumerate(rows):
        xp=x(i);d=r["rankDifference"]
        if d is not None:
            y0,y1=ydiff(0),ydiff(d)
            fill={"W":"#2563eb","L":"#dc2626"}.get(r["result"],"#64748b")
            parts.append('<rect x="%.2f" y="%.2f" width="34" height="%.2f" fill="%s" opacity=".82"><title>%s</title></rect>'%(xp-17,min(y0,y1)-(1 if d==0 else 0),max(abs(y1-y0),2),fill,esc("Match "+str(r["id"])+" : "+str(d))))
            parts.append(txt(xp,(y0+y1)/2+4,f"{d:+d}" if d else "0",text_anchor="middle",fill="#111827" if abs(y1-y0)<18 else "white",font_weight="700"))
        else:parts.append(txt(xp,ydiff(0)-8,"—",text_anchor="middle",fill="#64748b"))
        parts.append(txt(xp,bottom+24,r["date"][5:],text_anchor="middle"))
        parts.append(txt(xp,bottom+42,"#"+str(r["id"]),text_anchor="middle",fill="#475569"))
        parts.append(txt(xp,bottom+60,r["result"] or "—",text_anchor="middle",fill={"W":"#2563eb","L":"#dc2626"}.get(r["result"],"#64748b"),font_weight="700"))
    for field,color,offset in (("ownRank","#1d4ed8",0),("opponentRank","#ea580c",1)):
        prior=None
        for i,r in enumerate(rows):
            val=r[field]
            if val is None:prior=None;continue
            xp,yp=x(i),yrank(val)
            scope=(r["source"],r["phase"],r["pool"])
            if prior and prior[2]==scope:
                parts.append(line(prior[0],prior[1],xp,yp,color))
            parts.append('<circle cx="%.2f" cy="%.2f" r="4" fill="%s" stroke="white"><title>%s</title></circle>'%(xp,yp,color,esc(field+" "+str(val))))
            # Separate labels horizontally if nearby, keeping both above points.
            other=r["opponentRank" if field=="ownRank" else "ownRank"]
            close=other is not None and abs(yrank(other)-yp)<18
            parts.append(txt(xp+((-12 if offset==0 else 12) if close else 0),yp-9,val,text_anchor="middle",fill=color,font_weight="700",stroke="white",stroke_width="2",paint_order="stroke"))
            prior=(xp,yp,scope)
    parts.append("</svg></div>")
    return "".join(parts)
