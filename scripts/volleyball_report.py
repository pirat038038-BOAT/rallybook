"""Publish a read-only volleyball report from normalized fixture JSON.
Writes atomically; failures leave the previous report intact.
"""
import argparse
import json
import os
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from volleyball_daily import daily_groups, price_coverage, TH
from volleyball_catalog import competition_catalog, team_catalog
from volleyball_freshness import freshness, parse_stamp
from volleyball_profiles import profiles
from volleyball_competition_views import competition_views,h2h_views
from collections import defaultdict
from volleyball_odds import merge_quotes,latest_pairs,eligible_match_prices,daily_prices
from volleyball_odds_overview import aggregate_history
from volleyball_match_mapping import map_prices
from volleyball_players import player_views
from volleyball_points import point_views
from volleyball_quality import diagnostics
from volleyball_coverage_history import snapshot_history,rollup

def build_report(fixtures, odds, now, previous_odds=(), aliases=(), players=(), points=(), previous_players=(), previous_points=(), previous_coverage=()):
    day=now.astimezone(TH).date().isoformat()
    by_day=defaultdict(list)
    for m in fixtures:
        by_day[parse_stamp(m["start_at"]).astimezone(TH).date().isoformat()].append(m)
    dates=sorted(set(by_day)|{day})
    calendar={date:{d:daily_groups(by_day[date],date,d) for d in ("indoor","beach")} for date in dates}
    groups=calendar[day]
    upcoming=[m for m in fixtures if m.get("status") in ("scheduled","live")]
    mapped,mapping_status=map_prices(odds,fixtures,aliases)
    current=merge_quotes([],mapped,fixtures,now)
    mapping_status['valid_unique_quotes']=len(current)
    history=merge_quotes(previous_odds,current,fixtures,now)
    pairs=latest_pairs(current,now)
    eligible_pairs=eligible_match_prices(upcoming,pairs)
    coverage_quotes=[dict(p,side=side,decimal=price) for p in eligible_pairs for side,price in p["prices"].items()]
    point_rows,point_rejected=point_views(fixtures,points,previous_points)
    coverage=price_coverage(upcoming,coverage_quotes,now=now)
    by_discipline={d:price_coverage([m for m in upcoming if m.get("discipline","indoor")==d],coverage_quotes,now=now) for d in ("indoor","beach")}
    coverage_history=snapshot_history(previous_coverage,coverage,by_discipline,now)
    return {"players":player_views(fixtures,players,previous_players),"point_history":point_rows,"point_rejected":point_rejected,"schema_version":1,"generated_at":now.isoformat(),"local_date":day,
            "daily":groups,"calendar":calendar,"competitions":competition_catalog(fixtures),
            "teams":team_catalog(fixtures),"profiles":profiles(fixtures),"standings":competition_views(fixtures),"h2h":h2h_views(fixtures),"coverage":coverage,"coverage_by_discipline":by_discipline,
            "coverage_history":coverage_history,"coverage_daily":rollup(coverage_history,"day"),"coverage_monthly":rollup(coverage_history,"month"),
            "quality":diagnostics(upcoming,current,eligible_pairs,now),"odds_mapping":mapping_status,"odds_history":history,"odds_overview":aggregate_history(history),"latest_odds":pairs,"daily_prices":daily_prices(eligible_pairs),"odds_retention_days":30,"freshness":freshness(upcoming,now)}

def publish(report, destination):
    path=Path(destination)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".volleyball-",suffix=".tmp")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(report,f,ensure_ascii=False,allow_nan=False)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    data=json.loads(Path(a.input).read_text(encoding="utf-8"))
    fixtures=data["fixtures"]
    odds=data.get("odds",[])
    if not isinstance(fixtures,list) or not isinstance(odds,list):
        raise ValueError("Expected fixture and odds arrays")
    if not fixtures:
        raise ValueError("Empty fixture feed; refusing to overwrite prior report")
    publish(build_report(fixtures,odds,datetime.now(timezone.utc),aliases=data.get("match_aliases",[]),players=data.get("players",[]),points=data.get("point_history",[])),a.output)

if __name__=="__main__":
    main()
