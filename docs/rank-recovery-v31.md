# V31 — WTA women's doubles 2024 recovery

The shared V28–V31 review-only importer supports all four categories: men-singles, women-singles, men-doubles, women-doubles. For WD use an authorized individual WTA doubles ranking list, not team rankings, doubles race standings or match results.

Use the V28 manifest fields and the V30 reviewed individual-ranking scope fields, with category set to women-doubles. Use a separate reviewed identity crosswalk. If CSV gender or discipline fields exist they must match the selected category; duplicate column headers, team/pair fields and headerless doubles input are rejected. The manifest and structural checks cannot independently prove provenance or correct player identity.

```sh
python scripts/import-atp-ranking-v28.py --category women-doubles --rankings wd-authorized.csv --mapping wd-reviewed-identities.csv --manifest wd-review.json
```

Review actual coverage, projected coverage and unresolved identity queues before staging with --stage-dir recovery-review-v31. No changes to dist, no network requests, no automatic publication. Positive-only candidates do not increase complete-publication coverage.

V27 baseline: 85/126 complete WD publications (67.46%), 41 missing dates in 2024, 29 additional complete dates required to reach at least 90%. These figures are a baseline and not newly recovered data.

Run `python scripts/import-atp-ranking-v28.py --self-test` to verify all four category paths and rejection of category mismatches and duplicate headers.
