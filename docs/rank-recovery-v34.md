# V34 — Provider-scoped ranking identity review

This offline utility checks a manually reviewed identity registry against the exact canonical profile URLs found in the four existing ranking archives. Same-gender singles/doubles identities may be recognized from either archive. A URL with evidence in both gender groups is blocked for review. Unknown URLs, duplicate IDs, profile collisions and missing review evidence remain unresolved.

The identity registry CSV must contain:
```csv
provider,category,player_id,player_url,evidence,reviewer,status
example,men-singles,1,https://www.tennisexplorer.com/player/example/,https://example.test/identity,reviewer,approved
```
The example is synthetic. Approval must reflect a real identity review; URL membership alone does not establish that a provider ID represents the same person. The registry is scoped by provider and category, so overlapping IDs from different providers are never merged automatically. Only exact canonical URLs are accepted, not guesses or fuzzy name matches.

```sh
python scripts/review-ranking-identities-v34.py --inventory
python scripts/review-ranking-identities-v34.py --category men-singles --provider example --rankings authorized.csv --registry reviewed-registry.csv
python scripts/review-ranking-identities-v34.py --category men-singles --provider example --rankings authorized.csv --registry reviewed-registry.csv --export approved-crosswalk.csv
```

The report lists unresolved IDs sorted by affected missing dates. The optional crosswalk export is compatible with V28–V31, refuses to overwrite an existing file, and cannot write into dist. It contains only approved mappings, may be partial, and is blocked if ranking row errors exist in the audited dates. Recalculate the crosswalk SHA-256 in the V28–V31 manifest. Do not mistake approved identity mappings for complete publications or reuse permission. Players absent from the current archives require separate identity verification and a supported profile onboarding process.

No source data was retrieved or imported. This is an additional review tool, not a mandatory enforcement gate in the earlier importer; use it before preparing recovery candidates. Test with --self-test.
