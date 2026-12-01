#!/usr/bin/env bash
# Preserve validated data on main without overwriting concurrent source changes.
set -euo pipefail
for attempt in 1 2 3 4; do
  git fetch origin main
  if ! git rebase FETCH_HEAD; then
    git rebase --abort || true
    echo "Verified refresh conflicts with current main; retain published data." >&2
    exit 1
  fi
  # Never force-push or resolve conflicts automatically. Retry only when
  # origin actually advanced after our successful rebase.
  expected=$(git rev-parse FETCH_HEAD)
  if git push origin HEAD:main; then
    exit 0
  fi
  git fetch origin main
  actual=$(git rev-parse FETCH_HEAD)
  if [[ "$actual" == "$expected" ]]; then
    echo "Push failed without an advancing main; refusing blind retry." >&2
    exit 1
  fi
  if [[ "$attempt" == 4 ]]; then
    echo "Concurrent main updates exceeded retry limit." >&2
    exit 1
  fi
  echo "Main advanced during push; rebase the same verified data, without new API calls."
  sleep "$attempt"
done
