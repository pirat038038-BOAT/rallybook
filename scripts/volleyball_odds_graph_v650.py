"""V6.50 aligned historical price panel for the V6.49 ranking chart.

A single explicit provider and bookmaker are required. Last observed pre-match
pair per match, never a claimed closing price. Missing/ambiguous data stays blank.
"""
from collections import defaultdict
from datetime import date
from html import escape
from volleyball_rank_graph_v649 import build as ranks, svg as rank_svg
from volleyball_league_odds_v647 import build as odds, load_archives

def build(conn,now,*,league_key,season,team_id,odds_source_id,bookmaker,window=25,
          start_day=None,days=366,source_id=None,phase=None,pool=None):
    if type(odds_source_id) is not int or odds_source_id<1 or not isinstance(bookmaker,str) or not bookmaker.strip():
        raise ValueError("Select one odds source and bookmaker")
    bookmaker=" ".join(bookmaker.split())
    report=ranks(conn,now,league_key=league_key,season=season,team_id=team_id,window=window,
        start_day=start_day,days=days,source_id=source_id,phase=phase,pool=pool)
    if report["state"]!="audited":return report
    by_day=defaultdict(list)
    for r in report["rows"]:by_day[r["date"]].append(r["id"])
    matches={};missing=[];invalid=[]
    # Only open files for actual plotted fixture dates, then batch canonical
    # scans within the bridge's bounded 31-day window.
    pending=sorted(by_day)
    while pending:
        first=pending[0]
        batch=[d for d in pending if (date.fromisoformat(d)-date.fromisoformat(first)).days<31]
        pending=pending[len(batch):]
        docs=[]
        for day in batch:
            loaded,absent,bad=load_archives(day,1)
            docs.extend(loaded);missing.extend(absent);invalid.extend(bad)
        mids=[i for d in batch for i in by_day[d]]
        data=odds(conn,now,docs,start_day=first,days=(date.fromisoformat(batch[-1])-date.fromisoformat(first)).days+1,
            league_key=league_key,season=season,source_id=odds_source_id,bookmaker=bookmaker,
            phase_filter="prematch",graph_match_ids=mids)
        if data["state"]!="audited":return data
        matches.update(data["graphRows"])
    for r in report["rows"]:
        q=matches.get(r["id"],{"state":"no_reviewed_pair"})
        state="archive_missing" if r["date"] in missing else "archive_invalid" if r["date"] in invalid else q["state"]
        available=state=="available"
        home=r["side"]=="home"
        r.update(oddsState=state,ownPrice=q["priceA" if home else "priceB"] if available else None,
            opponentPrice=q["priceB" if home else "priceA"] if available else None,
            priceObservedAt=q["checkedAt"] if available else None,
            oddsSourceId=odds_source_id,bookmaker=bookmaker)
    report.update(version="6.50",pricePairs=sum(r["ownPrice"] is not None for r in report["rows"]),
        missingArchiveDays=missing,invalidArchiveDays=invalid,
        oddsNote="Prices are the latest unambiguous observed pre-match pair from the selected source and bookmaker, not official closing prices. Rank and price panels share the same match axis but retain independent scales. Missing or ambiguous quotes are not filled.")
    return report

def price_svg(rows):
    if not rows:return '<p>No stored matches in this selection.</p>'
    n=len(rows);width=max(820,150+n*88);height=340
    left,right,top,bottom=86,width-86,66,240
    prices=[v for r in rows for v in (r["ownPrice"],r["opponentPrice"]) if v is not None]
    low=min(prices,default=1.0);high=max(prices,default=2.0)
    pad=max(.05,(high-low)*.12)
    low=max(1.0,low-pad);high=high+pad
    def x(i):return left+(i+.5)*(right-left)/n
    def y(v):return top+(high-v)*(bottom-top)/(high-low)
    def e(v):return escape(str(v),quote=True)
    def text(xp,yp,label,color="#334155",anchor="middle"):
        return '<text x="%.2f" y="%.2f" text-anchor="%s" fill="%s" stroke="white" stroke-width="2" paint-order="stroke">%s</text>'%(xp,yp,anchor,color,e(label))
    parts=['<div class="scroll"><svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Historical prematch odds aligned chart" width="%s" height="%s" viewBox="0 0 %s %s" font-family="system-ui,sans-serif" font-size="12">'%(width,height,width,height),
        '<title>Historical observed prematch prices</title><rect width="100%" height="100%" fill="white"/>',
        text(left,20,"Decimal odds (observed before kickoff)",anchor="start"),
        text(left,42,"Selected team — green dashed | Opponent — orange dashed",anchor="start")]
    for v in (low,(low+high)/2,high):
        yp=y(v)
        parts.append('<line x1="%s" y1="%.2f" x2="%s" y2="%.2f" stroke="#d8e0e8"/>'%(left,yp,right,yp))
        parts.append(text(left-10,yp+4,format(v,".2f"),anchor="end"))
    for i,r in enumerate(rows):
        xp=x(i)
        parts.extend([text(xp,bottom+24,r["date"][5:]),text(xp,bottom+42,"#"+str(r["id"])),
            text(xp,bottom+60,r["result"] or "—",{"W":"#2563eb","L":"#dc2626"}.get(r["result"],"#64748b"))])
        if r["ownPrice"] is None:parts.append(text(xp,(top+bottom)/2,"—"))
    for field,color,shift in (("ownPrice","#15803d",-13),("opponentPrice","#ea580c",13)):
        prior=None
        for i,r in enumerate(rows):
            val=r[field]
            if val is None:prior=None;continue
            xp,yp=x(i),y(val)
            scope=(r["oddsSourceId"],r["bookmaker"])
            if prior and prior[2]==scope:
                parts.append('<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="2" stroke-dasharray="6 4"/>'%(prior[0],prior[1],xp,yp,color))
            parts.append('<circle cx="%.2f" cy="%.2f" r="4" fill="%s"><title>%s</title></circle>'%(xp,yp,color,e(field+" "+str(val)+" @ "+str(r["priceObservedAt"]))))
            other=r["opponentPrice" if field=="ownPrice" else "ownPrice"]
            parts.append(text(xp+(shift if other is not None and abs(y(other)-yp)<20 else 0),yp-10,format(val,".2f"),color))
            prior=(xp,yp,scope)
    parts.append("</svg></div>")
    return "".join(parts)

def svg(rows):
    return rank_svg(rows)+price_svg(rows)
