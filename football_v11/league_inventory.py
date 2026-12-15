"""Football V11.8: inventory observed league scopes across archived daily boards.
Read-only, no network calls. Observed scopes are not a global league census.
"""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def label(value):
    if isinstance(value,str) and value.strip().lower() not in ("","unknown","none","null","-","n/a","ไม่ระบุ"):
        return value.strip()
    return None

def inventory(boards):
    groups = defaultdict(lambda: {"fixtures":set(), "days":set(), "providers":set(),
                                  "categories":Counter(), "seasons":set()})
    records = defaultdict(list)
    excluded = Counter()
    for day, board in boards.items():
        if board.get("date") != day or board.get("sport") != "football":
            raise ValueError("Board identity mismatch: "+day)
        for row in board["matches"]:
            if not isinstance(row,dict) or row.get("date") != day or row.get("supplemental") or row.get("sourceConflicts"):
                excluded["invalid_or_conflicted"] += 1
                continue
            mid = label(row.get("id"))
            scope = tuple(label(row.get(k)) for k in ("country","competition","gender"))
            if not mid or not all(scope):
                excluded["missing_identity_or_scope"] += 1
                continue
            records[mid].append((day,scope,row))
    for mid, observations in records.items():
        identities = {(day,scope,str(row.get("aId")),str(row.get("bId")),row.get("start")) for day,scope,row in observations}
        if len(observations)!=1 or len(identities)!=1:
            excluded["duplicate_or_changed_fixture"] += len(observations)
            continue
        day,scope,row = observations[0]
        group = groups[scope]
        group["fixtures"].add(mid)
        group["days"].add(day)
        provider=label(row.get("provider"))
        if provider: group["providers"].add(provider)
        season=label(row.get("season"))
        if season: group["seasons"].add(season)
        group["categories"][label(row.get("teamCategory")) or "unknown"] += 1
    leagues=[]
    for (country,competition,gender),g in groups.items():
        n=len(g["fixtures"])
        leagues.append(dict(country=country,competition=competition,gender=gender,
            fixtures=n, observedDays=len(g["days"]), firstDay=min(g["days"]),lastDay=max(g["days"]),
            providers=sorted(g["providers"]),seasons=sorted(g["seasons"]),teamCategories=dict(g["categories"]),
            priority="A" if n>=100 else "B" if n>=20 else "C"))
    leagues.sort(key=lambda g:(-g["fixtures"],g["country"],g["competition"],g["gender"]))
    return dict(observedLeagueScopes=len(leagues),countries=len({g["country"] for g in leagues}),
        scannedDays=len(boards),excluded=dict(excluded),priorityCounts=dict(Counter(g["priority"] for g in leagues)),
        leagues=leagues,networkRequests=0,priorityBasis="Observed fixture count: A >=100, B >=20, C <20; not league prestige or verified coverage.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start",required=True,type=dt.date.fromisoformat)
    p.add_argument("--end",required=True,type=dt.date.fromisoformat)
    p.add_argument("--root",type=Path,default=ROOT/"dist/sports-daily/football")
    a=p.parse_args()
    if a.end<a.start: p.error("end precedes start")
    boards={}; missing=[]
    day=a.start
    while day<=a.end:
        key=day.isoformat(); path=a.root/(key+".json.gz")
        if path.exists():
            with gzip.open(path,"rt",encoding="utf-8") as f: boards[key]=json.load(f)
        else: missing.append(key)
        day+=dt.timedelta(days=1)
    result=inventory(boards)
    result["missingArchiveDays"]=missing
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
