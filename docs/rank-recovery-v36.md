# V36 — Integrated historical recovery pipeline

Use this when authorized ranking source CSVs, independently reviewed reference lists and reviewed provider identity registries are available. This pipeline is local-only and never publishes, writes to dist or calls providers.

Prepare a batch JSON containing one to four different categories. Paths may be relative to the batch file:

```json
{
  "sources": [
    {
      "category": "women-doubles",
      "provider": "example",
      "rankings": "authorized.csv",
      "reference": "original-reviewed.csv",
      "registry": "registry.csv",
      "review": "review.json"
    }
  ]
}
```

Use the V35 review manifest for each category. All source permissions, full-list evidence, player mappings and declared reviews must be genuine. The software checks the supplied evidence structure and exact lists but cannot authenticate external data or licensing independently.

```sh
python scripts/run-ranking-recovery-v36.py prepare --batch batch.json --output recovery-prepared
```

Prepare runs V33 source overlap, V35 completeness and V34 identity review, followed by V28–V31 import planning. It stages only complete dates that passed the comparison and blocks category staging if source row errors remain. Incomplete data is not staged. Output contains candidate files, review reports and an approval-template.json with approved=false and current archive/calendar hashes. An empty batch of eligible dates is reported without any candidates.

After independent review, copy the approval template, select only unchanged candidate entries that are actually approved, identify the reviewer and set approved=true. Do not approve data just to reach a numeric coverage goal.

```sh
python scripts/run-ranking-recovery-v36.py preview --prepared recovery-prepared --approval approved.json --output recovery-preview
```

V32 checks baseline and candidate hashes, rebuilds in a temporary directory using the production builder, verifies that existing ranks are unchanged, and creates backups and a before/preview coverage report. All output directories must be new and outside dist. A preview is not a production import. If source files, archive or calendar change, repeat preparation and review.

Test the full workflow with `python scripts/run-ranking-recovery-v36.py --self-test`. The fixture is synthetic and must never be imported. No real 2024 ranking data has been acquired or restored by this change.
