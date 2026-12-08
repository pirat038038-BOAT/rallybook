"""Preview recovery without changing source files or making API requests."""
import argparse
import collections
import copy
import json
import runpy
from pathlib import Path

rules = runpy.run_path(str(Path(__file__).with_name("football-daily-field-recovery.py")))

def preview(rows):
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise ValueError("Expected fixture array of objects")
    counts = collections.Counter(r["id"] for r in rows if isinstance(r.get("id"), str))
    candidates = [copy.deepcopy(r) for r in rows
                  if isinstance(r.get("id"), str) and counts[r["id"]] == 1
                  and rules["eligible"](r) and not rules["pending_espn_fixture"](r)]
    originals = {r["id"]: copy.deepcopy(r) for r in candidates}
    rules["recover"](candidates)
    for row in candidates:
        rules["recover_verified_competition_type"](row)
    changes = []
    for row in candidates:
        before = originals[row["id"]]
        for field in rules["FIELDS"]:
            evidence = (row.get("fieldEvidence") or {}).get(field)
            if (not before.get(field) and rules["field_value"](row, field)
                    and rules["valid_evidence"](evidence)):
                changes.append({"id": row["id"], "provider": row["provider"],
                                "field": field, "value": row[field],
                                "evidence": evidence})
    changes.sort(key=lambda r: (r["id"], r["field"]))
    return {"eligibleSourceRows": len(candidates),
            "recoverableFields": len(changes),
            "recoverableSourceRows": len({r["id"] for r in changes}),
            "apiRequests": 0, "changes": changes}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    args = parser.parse_args()
    print(json.dumps(preview(json.loads(args.fixtures.read_text(encoding="utf-8"))),
                     ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
