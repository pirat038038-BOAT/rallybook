"""Tennis 11: read-only audit of published career-high coverage."""
import argparse
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]

def audit(data, target=90):
    groups = data["combinedCoverage"]["byTour"]
    if not isinstance(groups, dict) or not groups:
        raise ValueError("Missing coverage groups")
    report = {}
    for tour, row in groups.items():
        n = row["eligibleProfiles"]
        if type(n) is not int or n < 0:
            raise ValueError("Invalid roster count")
        fields = {}
        for kind in ("singles", "doubles"):
            keys = [kind + suffix for suffix in ("Rank", "ArchiveRankOnly", "MissingRank", "OfficialDate", "ArchiveDateOnly", "MissingDate")]
            values = [row[k] for k in keys]
            if any(type(v) is not int or not 0 <= v <= n for v in values):
                raise ValueError(f"{tour}/{kind}: invalid count")
            verified, archive, missing, exact, observed, missing_date = values
            if verified + archive + missing != n or exact + observed + archive + missing_date != n or exact + observed > verified:
                raise ValueError(f"{tour}/{kind}: inconsistent totals")
            pct = round(100 * verified / n, 2) if n else None
            fields[kind] = {"verified": verified, "archiveOnly": archive, "missing": missing,
                            "officialDates": exact, "observedDates": observed,
                            "verifiedCoveragePct": pct,
                            "targetMet": 100 * verified >= target * n if n else None,
                            "additionalVerifiedNeeded": max(0, (target * n + 99) // 100 - verified) if n else None}
        report[tour] = {"eligibleProfiles": n, "disciplines": fields}
    return {"checkedAt": data["combinedCoverage"].get("checkedAt"), "targetPct": target,
            "scope": "Published roster counts, not daily match coverage; archive-only ranks excluded from verified target",
            "byTour": report}

def self_test():
    row = {"eligibleProfiles": 10}
    for kind in ("singles", "doubles"):
        row.update({kind+"Rank": 8, kind+"ArchiveRankOnly": 1, kind+"MissingRank": 1,
                    kind+"OfficialDate": 5, kind+"ArchiveDateOnly": 2, kind+"MissingDate": 2})
    data = {"combinedCoverage": {"byTour": {"men": row}}}
    result = audit(data)["byTour"]["men"]["disciplines"]["singles"]
    assert result["verifiedCoveragePct"] == 80 and result["additionalVerifiedNeeded"] == 1
    assert result["targetMet"] is False
    row["singlesMissingRank"] = 2
    try:
        audit(data)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid totals accepted")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=pathlib.Path, default=ROOT/"dist/career-high.json")
    parser.add_argument("--target", type=int, choices=range(101), default=90)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        print("PASS Tennis 11 coverage audit")
    else:
        print(json.dumps(audit(json.loads(args.input.read_text()), args.target), indent=2))
