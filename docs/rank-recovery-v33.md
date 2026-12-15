# V33 — Source acquisition register and preflight

The frozen request register `docs/ranking-source-register-v33.json` was generated from the actual V32 CI audit (run 49458520891). It contains 164 missing category-date combinations across 43 distinct dates in 2024. The request status is source_needed; a reference URL is not an acquired file.

Prioritize singles CSV archives for which the publisher permits the intended use, and seek explicit historical individual doubles access and reuse permission from the relevant provider. The ATP sample page for 2024-01-29 was checked as a reference, but the full publication and permission were not verified. The source register records each provider's documented limitations. Do not infer full lists from top-N rankings or from match results. No purchases, API calls, or scraping were made.

After obtaining an authorized local ranking CSV, check the exact date overlap against the current archive (not just the frozen register):

```sh
python scripts/audit-ranking-source-v33.py --category men-singles --csv authorized.csv
python scripts/audit-ranking-source-v33.py --self-test
```

The report lists dates with rows, missing dates, row errors, duplicates, file hash and row counts. It does not establish source identity, permission, completeness or rank accuracy. A date_present_unverified result must undergo V28–V31 mapping and completeness review, followed by V32 isolated rebuild verification. Do not publish or count a source-date match as a completed publication.

No new ranking data was imported in V33. The source register is a dated acquisition backlog, not a live coverage report.
