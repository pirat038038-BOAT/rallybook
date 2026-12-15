# V35 — Publication completeness verification

Compare the authorized recovery CSV against a separately prepared and reviewed original full publication list. Both CSVs must use the same verified provider player-ID namespace, category and exact date, with headers ranking_date,rank,player_id,points. Rank and player IDs are compared, not points; this tool does not verify points or full profile metadata.

The review JSON uses V28–V31 category, source, license, attribution, reuseReviewed and doubles scope fields. Also require:
- provider: the V34 registry namespace
- reviewer: the actual reviewer
- referenceSource: HTTPS original reference source
- referenceRightsReviewed: true
- referenceIndependentlyReviewed: true
- rankingSha256, referenceSha256, registrySha256: hashes of the three input files
- publications: per-date fullListReviewed=true, expectedRows, HTTPS evidence

These declarations must be supported by actual review. Different file hashes do not establish independence; the utility cannot independently authenticate external records or permission. It rejects identical input files, row errors, missing or extra players, rank differences, missing full-list evidence and unresolved player identities.

```sh
python scripts/verify-ranking-completeness-v35.py --category women-doubles --provider example --rankings authorized.csv --reference original-reviewed.csv --registry registry.csv --review review.json
```

Add --output recovery-review-v35 to write a new directory outside dist. It contains report.json, crosswalk.csv and manifest.json compatible with V28–V31. Only dates with exact full-list and identity matches receive fullListReviewed in the generated manifest. Other dates may still generate positive-only candidates in the older importer; do not publish them. V32 accepts only explicitly approved complete candidates.

This is a review utility, not an independent source acquisition or mandatory gate in earlier scripts. No production writes, no network requests, and no recovered coverage are claimed. Run --self-test to verify fixtures and importer compatibility.
