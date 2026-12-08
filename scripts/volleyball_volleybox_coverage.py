"""Compare private authorized standings enrichment with the existing column audit.
No public assets, database writes or network access. Counts only.
"""
from pathlib import Path
import runpy
from volleyball_volleybox_prematch import enrich_private, METRICS
from volleyball_source_integration_v2 import _stamp

AUDIT=runpy.run_path(str(Path(__file__).with_name("volleyball-column-audit.py")))["audit"]
ALLOWED={k+s for k in METRICS for s in "AB"}

def compare(conn,source_id,document,manifest,now,form=None):
    clock=_stamp(now)
    if form is None:form={}
    if not isinstance(form,dict):raise ValueError("Expected retained form document")
    enriched,details=enrich_private(conn,source_id,document,manifest,now)
    before=AUDIT(document,form,clock)
    after=AUDIT(enriched,form,clock)
    if before["matches"]!=after["matches"]:raise ValueError("Match count changed")
    changes={}
    for k,a in before["columns"].items():
        b=after["columns"][k]
        if a["notApplicable"]!=b["notApplicable"] or a["available"]+a["missing"]!=b["available"]+b["missing"]:
            raise ValueError("Applicable field denominator changed")
        delta=b["available"]-a["available"]
        if delta<0 or (delta and k not in ALLOWED) or delta>details["candidateFields"].get(k,0):
            raise ValueError("Unexpected audit change")
        if k in ALLOWED:
            changes[k]={"before":a["available"],"after":b["available"],"added":delta,"applicable":a["available"]+a["missing"]}
    applicable=sum(v["available"]+v["missing"] for v in before["columns"].values())
    old=sum(v["available"] for v in before["columns"].values())
    new=sum(v["available"] for v in after["columns"].values())
    return {"scope":"private_authorized_snapshot_only","matches":before["matches"],
        "applicableFields":applicable,"availableBefore":old,"availableAfter":new,
        "addedFields":new-old,"coverageBeforePct":round(100*old/applicable,2) if applicable else None,
        "coverageAfterPct":round(100*new/applicable,2) if applicable else None,
        "remainingTo90":max(0,(90*applicable+99)//100-new),
        "columns":changes,"matchedFixtures":details["matchedFixtures"],
        "candidateFields":details["candidateFields"],"rejected":details["rejected"]}
