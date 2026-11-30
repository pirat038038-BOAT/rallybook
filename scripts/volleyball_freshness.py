"""Data freshness diagnostics for normalized volleyball feeds."""
from datetime import datetime, timezone, timedelta

def parse_stamp(value):
    stamp=datetime.fromisoformat(value.replace("Z","+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Timezone required")
    return stamp.astimezone(timezone.utc)

def freshness(records, now, field="updated_at", max_minutes=60):
    if now.tzinfo is None or max_minutes <= 0:
        raise ValueError("Timezone-aware clock and positive threshold required")
    fresh=[]; stale=[]; missing=[]; invalid=[]
    for row in records:
        key=row.get("id")
        value=row.get(field)
        if not value:
            missing.append(key)
            continue
        try:
            age=(now-parse_stamp(value)).total_seconds()/60
        except (ValueError,TypeError,AttributeError):
            invalid.append(key)
            continue
        if age<0: invalid.append(key)
        elif age>max_minutes: stale.append(key)
        else: fresh.append(key)
    total=len(fresh)+len(stale)+len(missing)+len(invalid)
    return dict(total=total,fresh=len(fresh),fresh_pct=100*len(fresh)/total if total else None,
                stale_ids=stale,missing_ids=missing,invalid_ids=invalid,
                threshold_minutes=max_minutes,status="no_data" if not total else ("ok" if len(fresh)==total else "attention"))
