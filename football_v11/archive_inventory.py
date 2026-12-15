"""Football V12.2: distinguish retained archive availability from league coverage."""
import argparse
import datetime as dt
import json
from pathlib import Path
from football_v11.league_inventory import inventory
import gzip

ROOT=Path(__file__).resolve().parents[1]
def audit(root, asof):
    files={}
    for path in root.glob("*.json.gz"):
        try:
            day=dt.date.fromisoformat(path.name[:-8])
        except ValueError:
            continue
        files[day]=path
    historical=sorted(d for d in files if d<=asof)
    future=sorted(d for d in files if d>asof)
    missing=[]; boards={}; errors={}
    if historical:
        for i in range((asof-historical[0]).days+1):
            day=historical[0]+dt.timedelta(days=i)
            if day not in files:
                missing.append(day.isoformat()); continue
            try:
                with gzip.open(files[day],"rt",encoding="utf-8") as f:
                    board=json.load(f)
                if board.get("sport")!="football" or board.get("date")!=day.isoformat() or not isinstance(board.get("matches"),list):
                    raise ValueError("Invalid board identity")
                boards[day.isoformat()]=board
            except (OSError,ValueError,TypeError,AttributeError) as e:
                errors[day.isoformat()]=str(e)
    return dict(asOf=asof.isoformat(),historicalFiles=len(historical),
        futureFiles=len(future),firstHistoricalDay=historical[0].isoformat() if historical else None,
        missingHistoricalDays=missing,unreadableHistoricalFiles=errors,
        validHistoricalFiles=len(boards),inventory=inventory(boards),
        networkRequests=0,canonicalWrites=0,
        basis="Historical daily archives only; future schedules excluded; observed scopes are not a world league census.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--as-of",required=True,type=dt.date.fromisoformat)
    p.add_argument("--root",type=Path,default=ROOT/"dist/sports-daily/football")
    a=p.parse_args()
    print(json.dumps(audit(a.root,a.as_of),ensure_ascii=False,indent=2))
