"""Read-only diagnostics for the published daily football index."""
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Bangkok")
PROVIDERS = ("ESPN", "Scores24", "AiScore", "Betapilive")

def diagnose(index, now):
    if now.tzinfo is None:
        raise ValueError("Offset-aware timestamp required")
    day = now.astimezone(TZ).date().isoformat()
    football = index.get("sports", {}).get("football", {})
    board = football.get("dates", {}).get(day, {})
    try:
        stamp = dt.datetime.fromisoformat(board.get("checkedAt", ""))
        age = (now-stamp).total_seconds()/60 if stamp.tzinfo else None
        if age is not None and age < 0:
            age = None
    except (ValueError, TypeError):
        age = None
    sources = []
    for provider in PROVIDERS:
        reports = [r for r in football.get("sources", [])
                   if r.get("provider") == provider and
                   (r.get("date") == day or (provider == "AiScore" and r.get("date") is None))]
        states = set()
        for r in reports:
            error = str(r.get("error", "")).lower()
            if "budget" in error:
                states.add("budget_deferred")
            elif "403" in error or "access denied" in error:
                states.add("access_denied")
            elif "429" in error or "retry after" in error:
                states.add("respect_backoff")
            elif r.get("status") in ("ok", "partial", "failed", "deferred"):
                states.add(r["status"])
            else:
                states.add("unknown")
        sources.append({"provider": provider, "states": sorted(states) or ["not_observed"]})
    return {"date": day, "storedMatches": board.get("matches"),
            "boardCheckedAt": board.get("checkedAt"), "ageMinutes": round(age, 1) if age is not None else None,
            "freshness": "unknown" if age is None else "fresh" if age <= 60 else "stale",
            "lastAttemptAt": football.get("lastAttemptAt"),
            "sources": sources, "apiRequests": 0,
            "coverageBasis": "Stored board count; worldwide denominator unknown"}

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    args = parser.parse_args()
    print(json.dumps(diagnose(json.loads(args.index.read_text(encoding="utf-8")),
                              dt.datetime.now(TZ)), ensure_ascii=False, indent=2))
