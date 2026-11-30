"""Export normalized volleyball fixtures to CSV with Thai-local date and time."""
import csv
from datetime import datetime, timezone, timedelta

FIELDS=("date","time","source","match_id","country","league","division","season","gender","discipline","home","away","status","home_sets","away_sets","set_scores")
TH=timezone(timedelta(hours=7))

def safe_cell(value):
    if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")):
        return "'"+value
    return value

def export_fixtures(fixtures, stream):
    writer=csv.DictWriter(stream,fieldnames=FIELDS)
    writer.writeheader()
    seen=set()
    for m in fixtures:
        key=(m.get("source"),m["id"],m.get("discipline","indoor"))
        if key in seen: continue
        stamp=datetime.fromisoformat(m["start_at"].replace("Z","+00:00"))
        if stamp.tzinfo is None: raise ValueError("Timestamp requires timezone")
        stamp=stamp.astimezone(TH)
        scores=m.get("sets") or []
        row=dict(date=stamp.date().isoformat(),time=stamp.strftime("%H:%M:%S"),source=m.get("source"),match_id=m["id"],country=m.get("country"),league=m.get("league_name"),division=m.get("division"),season=m.get("season"),gender=m.get("gender"),discipline=key[2],home=m.get("home_name") or m.get("home_id"),away=m.get("away_name") or m.get("away_id"),status=m.get("status"),home_sets=m.get("home_sets"),away_sets=m.get("away_sets"),set_scores="; ".join(f"{a}:{b}" for a,b in scores))
        writer.writerow({k:safe_cell(v) for k,v in row.items()})
        seen.add(key)
    return len(seen)
