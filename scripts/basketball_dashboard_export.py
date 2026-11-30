"""Generate provider-neutral basketball dashboard JSON from normalized match records."""
import argparse
import csv
import tempfile
import os
import json
from datetime import datetime
from pathlib import Path
from collections import Counter
from basketball_period_analytics import summarize, periods, available_periods, head_to_head, score_pair

def timestamp(row):
    try:
        d = datetime.fromisoformat(row["start"].replace("Z", "+00:00"))
        return d.timestamp() if d.tzinfo else None
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        return None

def build(rows, team, opponent=None, league=None, season=None, venue="overall", limit=10):
    if venue not in ("overall","home","away"):
        raise ValueError("invalid venue")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("invalid limit")
    scoped = [r for r in rows if isinstance(r,dict)
              and (league is None or r.get("league_id")==league)
              and (season is None or r.get("season")==season)]
    dated = [(timestamp(r),r) for r in scoped]
    ordered = [r for t,r in sorted((x for x in dated if x[0] is not None),
                                  key=lambda x:x[0],reverse=True)]
    # Reject conflicting final identities/scores before team, venue or H2H selection.
    by_id = {}
    for r in ordered:
        if r.get("status")=="final" and r.get("id"):
            by_id.setdefault(r["id"],[]).append(r)
    def signature(r):
        return (r.get("home_id"),r.get("away_id"),timestamp(r),score_pair(r.get("final")),
                r.get("league_id"),r.get("season"),r.get("format","quarters"),
                r.get("quarters"),r.get("halves"),r.get("overtimes"))
    conflicts = {k for k,g in by_id.items() if any(signature(r)!=signature(g[0]) for r in g[1:])}
    ordered = [r for r in ordered if r.get("id") not in conflicts]
    eligible = [r for r in ordered if r.get("status")=="final" and r.get("id")
                and r.get("home_id") and r.get("away_id")
                and r["home_id"]!=r["away_id"] and team in (r["home_id"],r["away_id"])
                and (venue=="overall" or r[venue+"_id"]==team)]
    unique = {}
    for r in eligible:
        unique.setdefault(r["id"],r)
    selected = list(unique.values())[:limit]
    summary = summarize(selected,team,venue,limit)
    series = []
    for r in reversed(selected):
        p = available_periods(r)
        side = 0 if r["home_id"]==team else 1
        final = score_pair(r.get("final"))
        series.append({"id":r["id"],"start":r["start"],
                       "opponent":r["away_id"] if side==0 else r["home_id"],
                       "venue":"home" if side==0 else "away",
                       "periods":{k:{"for":v[side],"against":v[1-side]} for k,v in (p or {}).items()},
                       "final_reported":[final[side],final[1-side]] if final else None,
                       "breakdown_verified":periods(r) is not None})
    return {"schema_version":1,"team":team,"summary":summary,"series":series,
            "h2h":head_to_head(ordered,team,opponent,limit,venue) if opponent else None,
            "quality":{"scoped":len(scoped),"invalid_start":sum(t is None for t,r in dated),
                       "duplicate_team_finals":len(eligible)-len(unique),
                       "selected_invalid_periods":summary["selected"]-summary["valid"],
                       "conflicting_final_ids":len(conflicts),
                       "status_counts":dict(Counter(str(r.get("status","unknown")) for r in scoped))}}

def export_csv(data, output):
    """One row per match and period; missing data stays blank."""
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Match ID","Date UTC","Time UTC","Opponent ID","Venue","Period","Points For","Points Against","Margin"])
        for row in data["series"]:
            dt = datetime.fromisoformat(row["start"].replace("Z","+00:00"))
            from datetime import timezone
            dt = dt.astimezone(timezone.utc)
            for period in ("Q1","Q2","Q3","Q4","H1","H2","OT","FT"):
                p = row["periods"].get(period)
                w.writerow([row["id"],dt.date().isoformat(),dt.time().isoformat(),row["opponent"],row["venue"],period,
                            p["for"] if p else "",p["against"] if p else "",p["for"]-p["against"] if p else ""])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--team",required=True)
    p.add_argument("--csv",type=Path)
    p.add_argument("--opponent")
    p.add_argument("--league")
    p.add_argument("--season")
    p.add_argument("--venue",choices=["overall","home","away"],default="overall")
    p.add_argument("--limit",type=int,choices=[5,10,15,20,25,30,50])
    args=p.parse_args()
    rows=json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(rows,list):
        p.error("input must be a JSON array")
    out=build(rows,args.team,args.opponent,args.league,args.season,args.venue,args.limit)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent, delete=False) as f:
        tmp=Path(f.name)
        try:
            json.dump(out,f,ensure_ascii=False,indent=2)
            f.close()
            os.replace(tmp,args.output)
        finally:
            tmp.unlink(missing_ok=True)
    if args.csv:
        args.csv.parent.mkdir(parents=True,exist_ok=True)
        export_csv(out,args.csv)

if __name__=="__main__":
    main()
