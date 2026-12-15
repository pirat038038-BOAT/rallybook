# V28 — ATP men's singles 2024 recovery

V27 found 41 missing men's singles publications in 2024. Existing original snapshot directories contained no matching files. V28 adds an offline, review-only importer for authorized ranking CSVs. It does not access external websites or publish data.

## Source review

TennisExplorer terms (https://www.tennisexplorer.com/terms-of-use/, sections 2.9–2.11) restrict extraction and automated scraping without permission. Do not run bulk requests or republish material without applicable rights.

Potential research dataset: Jeff Sackmann / Tennis Abstract ATP historical ranking files (https://github.com/JeffSackmann/tennis_atp), and the attributed mirror https://huggingface.co/datasets/jmatarese/atp-data. CC BY-NC-SA 4.0 applies to the dataset. Verify the actual 2024 file, exact dates, completeness, attribution, and permissible use before import; commercial use is not authorized by that license. No claim is made that the available CSV contains all 41 missing dates. Do not combine records with the published database until the applicable licensing and sharing obligations are reviewed.

## Inputs

1. Authorized ranking CSV with columns `ranking_date,rank,player_id,points`. Accept YYYYMMDD or YYYY-MM-DD. Use --headerless only for confirmed four-column original data.
2. Reviewed identity crosswalk CSV: `player_id,player_url,evidence`. The URL must be the exact canonical Rallybook TennisExplorer profile URL. No fuzzy name matching, no guessed slugs.
3. JSON manifest with category, HTTPS source, license, attribution, reuseReviewed=true, SHA256 of both input files, and optional per-date review metadata. Example values below are synthetic placeholders, not verified evidence.

```json
{
  "category": "men-singles",
  "source": "https://example.test/authorized-data",
  "license": "reviewed license",
  "attribution": "reviewed provider",
  "reuseReviewed": true,
  "rankingSha256": "<actual sha256>",
  "mappingSha256": "<actual sha256>",
  "publications": {
    "2024-01-01": {
      "fullListReviewed": true,
      "expectedRows": 2000,
      "evidence": "https://example.test/original-full-list"
    }
  }
}
```

Do not set fullListReviewed unless the original complete publication has independently been checked, including the exact row count. Hashes prove file integrity, not accuracy or permission.

## Commands

```sh
python scripts/import-atp-ranking-v28.py --self-test
python scripts/import-atp-ranking-v28.py --rankings authorized.csv --mapping reviewed-identities.csv --manifest review.json
python scripts/import-atp-ranking-v28.py --rankings authorized.csv --mapping reviewed-identities.csv --manifest review.json --stage-dir recovery-review-v28
```

Only missing expected 2024 dates are considered. Duplicate/invalid records are blocked. Unmapped players remain unresolved. A partial list can only become a positive-only snapshot in the review directory; it must not be interpreted as a complete list or used to infer that absent players are unranked. Existing archive publications and staged files are not overwritten.

No automatic publish. For full-list reviewed candidates, run V20 recovery planner and compare against the archive before any approved import. Do not count staged files as restored coverage. Positive-only files require separate review of the normal builder, data-use rights and effects on other consumers before import.
