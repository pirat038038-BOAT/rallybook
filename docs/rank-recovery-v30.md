# V30 — ATP men's doubles 2024 recovery

Use an authorized **individual player** doubles ranking dataset, not team or pair rankings, ATP Race to Turin or match results. The existing importer now supports `men-doubles` while retaining the ATP/WTA singles paths.

The source manifest must use `"category": "men-doubles"` and the V28/V29 source, license, attribution, review and SHA-256 fields. Add:

```json
{
  "rankingScope": "individual",
  "rankingScopeReviewed": true,
  "rankingScopeEvidence": "https://example.test/original-individual-ranking"
}
```

The URL above is a placeholder; the reviewer must replace it with genuine evidence. The script validates declarations and structure, not the accuracy or rights of the source independently.

Use a CSV with headers ranking_date,rank,player_id,points. If present, discipline must be doubles, gender must be men and ranking_scope must be individual. Team/pair/partner fields are rejected; headerless doubles input is not accepted. Supply an independently reviewed player-ID crosswalk as in V28. A shared ATP player ID is not sufficient evidence of a player's correct individual doubles rank.

```sh
python scripts/import-atp-ranking-v28.py --category men-doubles --rankings doubles-authorized.csv --mapping doubles-reviewed-identities.csv --manifest doubles-review.json
```

Review the output and identity queue. Add `--stage-dir recovery-review-v30` only to stage candidates outside dist. Only fully reviewed complete publications count toward the conditional coverage forecast. No automatic imports, provider requests or overwrites are performed.

The V27 baseline for MD was 85/126 complete publications (67.46%), 41 missing dates in 2024 and 29 additional complete publications required for at least 90%. Staging does not change actual coverage.

Regression: `python scripts/import-atp-ranking-v28.py --self-test` tests individual scope, rejection of team inputs, category isolation and staged output.
