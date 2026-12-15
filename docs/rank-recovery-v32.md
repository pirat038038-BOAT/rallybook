# V32 — Isolated ranking recovery verification

This is a preview-only gate for the four ranking categories. It runs the existing production builder against a temporary copy of the original snapshot directories, never against the live database. It rejects missing approval, changed hashes, partial candidates, candidates outside the verified 2024 calendar, existing dates, and any changes to prior published ranks or publication metadata.

## Approval format

After authorized source and identity review using V28–V31, prepare a JSON approval manifest. All hashes are SHA-256 of the original files (not their decompressed contents). Example placeholders must be replaced with actual reviewed values.

```json
{
  "approved": true,
  "reviewer": "<reviewer>",
  "baseline": {
    "men-singles": "<sha256>",
    "women-singles": "<sha256>",
    "men-doubles": "<sha256>",
    "women-doubles": "<sha256>"
  },
  "calendarSha256": "<sha256 of dist/daily/rankings/index.json>",
  "candidates": [
    {
      "file": "review-men-singles-2024-01-01.json.gz",
      "sha256": "<sha256>",
      "category": "men-singles",
      "date": "2024-01-01",
      "sourceReviewed": true
    }
  ]
}
```

`baseline` references the four files in dist/rank-chart-history. Review must include actual source provenance, license, complete list, player mapping and individual doubles scope when relevant. This manifest records an operator's review; it is not independent proof of accuracy or rights.

```sh
python scripts/preview-ranking-recovery-v32.py --self-test
python scripts/preview-ranking-recovery-v32.py --stage-dir recovery-review --approval approval.json --output recovery-preview-v32
```

The output directory must not exist and must be outside dist and the candidate staging directory. A successful preview contains backup copies of the four original compact archives and calendar, the four rebuilt preview archives, copies of approved candidates, approval.json and report.json with file hashes and actual-before versus preview coverage. The preview verifies all existing publication dates, metadata and player ranks by date rather than array index. It also verifies each added publication against its approved snapshot. Do not use a partial output directory after an I/O failure.

This is not a production import or deployment utility. It does not modify original snapshots, add live rankings, verify daily match data, or publish anything. No actual new ranking source has been supplied. Before any later production import, recheck current baselines, source permissions, actual browser behavior, downstream profile/daily data, and review the resulting diff. If no approved complete snapshots exist, stop rather than inventing rankings.

The V27 baseline was 341/505 complete expected publications (67.52%), with 164 missing category-date records and 116 additional complete records needed to bring all four categories to 90%. This is a baseline, not a claim of new coverage.
