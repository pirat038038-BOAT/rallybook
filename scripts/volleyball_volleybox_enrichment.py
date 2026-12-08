"""Offline, permission-gated Volleybox fixture enrichment.

Consumes an administrator-reviewed, licensed export plus exact Rallybook
bindings. No network calls, no HTML scraping, no public publication.
The input is a local normalized manifest, NOT a claimed Volleybox API schema.
"""
import copy
import datetime as dt
import re
import runpy
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

REC=runpy.run_path(str(Path(__file__).with_name("volleyball-all-column-recovery.py")))
RET=runpy.run_path(str(Path(__file__).with_name("volleyball-result-retention.py")))
FIELDS={"gender","round","pool","periodScores"}
BIND=("id","provider","source","aId","bId","a","b","competition","country","discipline","start","date")
TZ=REC["TZ"]

def url(value):
    if not isinstance(value,str) or len(value)>2048:return False
    try:p=urlsplit(value)
    except ValueError:return False
    return p.scheme=="https" and p.netloc in ("volleybox.net","women.volleybox.net") and bool(p.path.strip("/")) and not p.query and not p.fragment

def text(v,limit=200):
    return isinstance(v,str) and v==v.strip() and 0<len(v)<=limit and not REC["missing"](v) and not re.search(r"[\x00-\x1f<>]",v)

def valid_id(v):
    if type(v) is int:return v>0
    return text(v) and v.casefold() not in ("0","bye","tba") and (not re.fullmatch(r"[-+]?[0-9]+",v) or re.fullmatch(r"[1-9][0-9]*",v) is not None)

def stamp(value):
    return REC["timestamp"](value)

def apply(document,manifest,now,*,dry_run=True):
    """Return a separate enriched snapshot and aggregate report; never write.
    
    Grant fields are operator attestations, not verification by Volleybox.
    The caller must independently confirm storage/redistribution rights.
    """
    if type(dry_run) is not bool or not isinstance(now,dt.datetime) or now.utcoffset() is None:raise ValueError("Aware clock and boolean dry_run required")
    if not isinstance(document,dict) or document.get("sport")!="volleyball" or not isinstance(document.get("matches"),list):raise ValueError("Invalid daily snapshot")
    if not isinstance(manifest,dict) or manifest.get("source")!="Volleybox":raise ValueError("Expected reviewed Volleybox manifest")
    grant=manifest.get("permission")
    if not isinstance(grant,dict) or grant.get("durableStorage") is not True or not text(grant.get("reference"),500) or not text(grant.get("reviewer"),120):raise PermissionError("Documented storage permission and reviewer required")
    granted=stamp(grant.get("reviewedAt"));expires=stamp(grant.get("expiresAt"))
    if not granted or not expires or not granted<=now<=expires:raise PermissionError("Permission review missing or expired")
    allowed=grant.get("fields")
    if not isinstance(allowed,list) or not allowed or not all(isinstance(x,str) and x in FIELDS for x in allowed):raise PermissionError("Explicit approved fields required")
    items=manifest.get("fixtures")
    if not isinstance(items,list) or not 1<=len(items)<=5000 or not all(isinstance(x,dict) for x in items):raise ValueError("Expected bounded reviewed fixture list")
    if any(not text(x.get("externalId")) or not isinstance(x.get("binding"),dict) or not text(x["binding"].get("id")) for x in items):raise ValueError("Missing reviewed identity")
    if len({x["externalId"] for x in items})!=len(items) or len({x["binding"]["id"] for x in items})!=len(items):raise ValueError("Duplicate reviewed fixture identity")
    result=copy.deepcopy(document)
    rows=result["matches"]
    counts=Counter(r["id"] for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str))
    lookup={r["id"]:r for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str) and counts[r["id"]]==1}
    filled=Counter();rejected=Counter()
    for item in items:
        binding=item["binding"];row=lookup.get(binding["id"])
        if not row or any(k not in binding or REC["missing"](row.get(k)) or binding[k]!=row.get(k) for k in BIND):
            rejected["identity_mismatch"]+=1;continue
        if not all(valid_id(row.get(k)) for k in ("aId","bId")) or str(row["aId"])==str(row["bId"]) or not all(text(row.get(k)) for k in ("a","b","competition","country","provider")) or row["a"].casefold()==row["b"].casefold():
            rejected["identity_mismatch"]+=1;continue
        if row.get("sourceConflicts") or row.get("kickoffConfirmed") is False or row.get("timeValid") is False or row.get("status") not in ("scheduled","live","completed"):
            rejected["disputed_fixture"]+=1;continue
        kickoff=stamp(row.get("start"));observed=stamp(item.get("observedAt"))
        if not kickoff or not observed or not granted<=observed<=now or row["date"]!=document.get("date") or kickoff.astimezone(TZ).date().isoformat()!=row["date"] or stamp(item.get("start"))!=kickoff:
            rejected["time_mismatch"]+=1;continue
        if row["discipline"] not in ("teams","indoor") or item.get("gender") not in ("men","women") or not url(item.get("sourceUrl")):
            rejected["scope_mismatch"]+=1;continue
        if not REC["missing"](row.get("gender")) and row["gender"]!=item["gender"]:
            rejected["gender_conflict"]+=1;continue
        if (item["gender"]=="women")!=(urlsplit(item["sourceUrl"]).netloc=="women.volleybox.net"):
            rejected["source_gender_mismatch"]+=1;continue
        fields=item.get("fields")
        if not isinstance(fields,dict) or not fields or not set(fields)<=set(allowed):
            rejected["unapproved_fields"]+=1;continue
        evidence=row.get("fieldEvidence",{})
        if not isinstance(evidence,dict):
            rejected["invalid_existing_evidence"]+=1;continue
        candidate={}
        conflict=False
        for key,value in fields.items():
            old=row.get(key)
            if key=="periodScores":
                if row["status"]!="completed" or observed<kickoff or item.get("score")!=row.get("score") or item.get("winner")!=row.get("winner"):
                    conflict=True;break
                if not RET["full_sets"](dict(row,periodScores=value)):
                    conflict=True;break
                if old not in (None,[],[[],[]]):
                    if not isinstance(old,list) or len(old)!=2 or any(not isinstance(side,list) or len(side)>len(new) or any(v not in (None,"") and RET["count"](v)!=RET["count"](w) for v,w in zip(side,new)) for side,new in zip(old,value)):
                        conflict=True;break
                    if RET["full_sets"](row):continue
            else:
                if not text(value) or key=="gender" and value!=item["gender"]:
                    conflict=True;break
                if not REC["missing"](old):
                    if old!=value:conflict=True;break
                    continue
            if key in evidence:conflict=True;break
            candidate[key]=value
        if conflict:
            rejected["field_conflict"]+=1;continue
        for key,value in candidate.items():
            row[key]=copy.deepcopy(value)
            row.setdefault("fieldEvidence",{})[key]={"provider":"Volleybox","source":item["sourceUrl"],"checkedAt":item["observedAt"],"externalMatchId":item["externalId"],"basis":"licensed_reviewed_exact_fixture"}
            filled[key]+=1
    # No change to caller's input, even when dry_run=False; caller owns
    # any separately authorized storage/publishing operation.
    return (document if dry_run else result),{"dryRun":dry_run,"matchedInput":len(items),"filledFields":dict(filled),"rejected":dict(rejected),"publicationAuthorized":grant.get("redistribution") is True}


def main():
    import argparse
    import gzip
    import json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("manifest",type=Path)
    p.add_argument("--output-private",type=Path,help="Write a NEW local snapshot only; otherwise dry-run.")
    a=p.parse_args()
    def read(path):
        opener=gzip.open if path.suffix==".gz" else open
        with opener(path,"rb") as f:raw=f.read(32*1024*1024+1)
        if len(raw)>32*1024*1024:raise ValueError("Input too large")
        return json.loads(raw)
    out,report=apply(read(a.snapshot),read(a.manifest),dt.datetime.now(dt.timezone.utc),dry_run=a.output_private is None)
    if a.output_private:
        # Never overwrite an archive, follow a destination symlink or write
        # into the repository. No production or public publishing path.
        root=Path(__file__).resolve().parents[1]
        if a.output_private.resolve().is_relative_to(root):raise ValueError("Private output must be outside repository")
        raw=json.dumps(out,ensure_ascii=False,allow_nan=False).encode()
        with a.output_private.open("xb") as f:f.write(raw)
    print(json.dumps(report,ensure_ascii=False))

if __name__=="__main__":main()
