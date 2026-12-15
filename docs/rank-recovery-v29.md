# V29 — WTA singles 2024 recovery readiness

The same review-only importer now supports men's and women's singles. Keep the original script name for backward compatibility.

Run with an authorized WTA singles ranking CSV, a separately reviewed WTA player crosswalk and a WTA-specific manifest:
```sh
python scripts/import-atp-ranking-v28.py --category women-singles --rankings wta-authorized.csv --mapping wta-reviewed-identities.csv --manifest wta-review.json
```
The manifest must identify `women-singles`, source URL, license, attribution, reuseReviewed=true, input SHA-256 values and optional date-level completeness evidence. See V28 documentation for schema. Never reuse ATP player-ID mappings for WTA merely because IDs coincide. The operator must verify the mapping and source independently.

The JSON report includes actual archive coverage, candidate dates with complete-review or positive-only status, unmatched source player IDs by date, a deduplicated identity review queue sorted by number of affected dates, and projected coverage **only if every complete-review candidate is approved and imported**. Positive-only snapshots do not count toward complete-publication coverage.

Add `--stage-dir recovery-review-v29` only after reviewing the report. Staging is outside dist and does not publish or overwrite files. No new data is fetched by the importer.

Run `python scripts/import-atp-ranking-v28.py --self-test` for ATP/WTA category isolation, invalid input, projection and identity queue fixtures.

As established by the V27 audit, 41 women's singles publications from 2024 were missing; 29 complete publications would have been needed to reach 90% at that audit's denominator of 127. These are baseline figures, not a claim of newly restored data.
