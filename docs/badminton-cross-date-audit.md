# Badminton V9.9 cross-date archive review

V9.8 CI run 48216952760 succeeded and PR 1412 merged at e063d87b64ec592c963968751bd5b7aad71bd0c8.

Current stored board index inspected 9 Dec 2026: snapshot 09:47:32 ICT, 180 stored rows on Dec 9, 79 calendar matches, 97 edition conflicts, four country conflicts, 11 same-day review pairs. Dec 8 has 63 rows, 21 calendar matches, 42 edition conflicts and ten same-day review pairs. Index examples show some identical Scores24 fixture IDs on both days. This is a reason for cross-date review, not proof of incorrect scheduling. Existing cross-date archive guard for BWF imports does not cover all public providers.

New audit reads 2–14 stored days, default seven, groups exact provider/source match IDs including non-conflicted aliases, reports groups spanning dates and distinct affected stored rows, including groups with a completed row. Counts source ID groups, not verified unique worldwide matches. Does not guess the correct date, remove old final results, alter calendar associations or import new records. CI runs synthetic tests and measures the checked-out seven-day archive. No raw IDs in output, network calls, quota or active provider changes, paid subscriptions or direct BWF API dependency. Actual aggregate result requires CI completion.
