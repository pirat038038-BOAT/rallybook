"""Build a private, read-only football fallback plan.
Explicit authorization and known remaining credits are required.
This module never calls a provider, reserves credits or enables a collector.
"""
import datetime as dt
import runpy
from pathlib import Path

lifecycle = runpy.run_path(str(Path(__file__).with_name("api-lifecycle.py")))
ORDER = ("api_sports", "football_data", "sportapi_ai")

def plan(env, now, authorization, remaining, health):
    if now.tzinfo is None:
        raise ValueError("Offset-aware timestamp required")
    output = []
    for account in ORDER:
        credits = remaining.get(account)
        if authorization.get(account) is not True:
            reason = "not_authorized"
        elif not lifecycle["request_allowed"](account, env, now):
            reason = "lifecycle_or_credential_blocked"
        elif type(credits) is not int or credits <= 0:
            reason = "quota_unknown_or_exhausted"
        elif health.get(account) not in ("ok", "partial"):
            reason = "health_unconfirmed_or_unavailable"
        else:
            reason = "eligible_for_existing_collector_checks"
        output.append({"account": account, "status": reason})
    return {"checkedAt": now.astimezone(dt.timezone.utc).isoformat(),
            "candidates": [r["account"] for r in output
                           if r["status"] == "eligible_for_existing_collector_checks"],
            "accounts": output, "apiRequests": 0,
            "requiresCollectorQuotaReservation": True}
