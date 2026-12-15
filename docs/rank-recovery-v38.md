# V38 — Production ranking release readiness

Run `python scripts/check-ranking-release-v38.py --require-reproducible` for the read-only baseline audit.

The audit copies both original snapshot directories into a temporary directory, runs the existing production ranking builder there, and compares all four compact archives by exact publication date, metadata and player rank. It also compares the calendar, reports added/lost/changed dates and checks SHA-256 of original inputs before and after the audit.

The report separates structural reproducibility, calendar verification, the 90% per-category coverage target and authorization to release recovered data. The regression command fails when the baseline cannot be reproduced; low historical coverage is reported, not used to block ordinary website updates. A matching rebuild proves reproducibility from stored files, not authenticity or completeness of the original source.

Historical recovery release is always reported as not_authorized by this audit. Before approving new historical data, obtain authorized sources, run V36 prepare and approved preview, then V37 downstream verification on that actual preview. Review the diff, source rights and browser behavior and separately authorize production import and deployment. Never use synthetic fixtures as real data.

No production files are rewritten, no provider calls are made, and no deployment is triggered by the audit itself. The regression workflow checks the repository, not the current live website.
