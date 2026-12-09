# Badminton V8.11 — historical field retention preview

Run only on an authorized private Parse match archive outside the repository:
`python3 scripts/badminton-parse-retained-fields.py --match-db PRIVATE.sqlite --date YYYY-MM-DD --authorized-private-use`.

The read-only preview uses the latest snapshot per exact requested tournament/date scope and compares the same match ID with prior observations. It requires identical ordered participant names and nonconflicting known match codes and disciplines. For missing discipline, round, or complete score, it counts a recovery candidate only if the current field is null and historical non-null values agree and meet the field's validation criteria. It never replaces non-null values, restores absent match IDs, or mixes scopes. Score parsing remains provisional and source order is not official player A/B verification. A partial score or conflicting history is blocked rather than overwritten. This deliberately conservative rule can undercount potential recoveries.

Output contains only aggregate per-field before and hypothetical after counts, blockers and prior-only row counts. No API requests, archive writes, raw output, scheduler or public imports. Synthetic CI tests verify missing-field candidates, identity changes, conflicting history, incomplete scores and archive byte preservation. Actual recovered coverage cannot be claimed until the authorized private archive is examined. A subsequent integration must preserve original observations and provenance separately; this preview is not a replacement snapshot.
