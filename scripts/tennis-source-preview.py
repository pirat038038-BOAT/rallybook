"""Local, read-only comparison of a normalized sample with the Tennis Daily index."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import json
from pathlib import Path
import re

from tennis_daily_profiles import build

TH = dt.timezone(dt.timedelta(hours=7))
FIELDS = {'sourceId', 'observedAt', 'start', 'date', 'title', 'gender', 'ids'}


def instant(text):
    if not isinstance(text, str):
        raise ValueError
    value = dt.datetime.fromisoformat(text)
    if not value.tzinfo:
        raise ValueError
    return value.astimezone(TH)


def identity(row, today):
    start = instant(row['start'])
    ids = row['ids']
    gender = row['gender']
    title = row['title']
    if (row['date'] != start.date().isoformat() or not 0 <= (start.date()-today).days <= 90
            or gender not in ('men', 'women', 'mixed')
            or not isinstance(title, str) or not title.strip() or title.startswith('ยังไม่ระบุ')
            or not isinstance(ids, list) or len(ids) not in (2, 4)
            or (gender == 'mixed' and len(ids) != 4)
            or not all(isinstance(x, str) and re.fullmatch('[a-z0-9-]+', x) for x in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError
    return start, title, gender, tuple(ids)


def preview(index, sample, now):
    """Require a one-to-one reference. No caller can publish from this report."""
    if (not isinstance(sample, dict) or set(sample) != {'schema', 'fixtures'}
            or sample['schema'] != 'tennis-preview-v1' or not isinstance(sample['fixtures'], list)):
        raise ValueError('Expected a tennis-preview-v1 fixture list')
    today = now.astimezone(TH).date()
    reference = defaultdict(list)
    for row in index['fixtures'].values():
        try:
            key = identity(row, today)
        except (KeyError, ValueError, OverflowError):
            continue  # Unlinked members, missing start, or outside the requested dates.
        reference[frozenset(key[-1])].append(key)

    rows = sample['fixtures']
    native = Counter(r['sourceId'] for r in rows if isinstance(r, dict) and isinstance(r.get('sourceId'), str))
    counts = Counter()
    candidates = Counter()
    for row in rows:
        try:
            if (not isinstance(row, dict) or set(row) != FIELDS
                    or not isinstance(row['sourceId'], str) or not row['sourceId'].strip()
                    or instant(row['observedAt']) > now):
                raise ValueError
            key = identity(row, today)
        except (ValueError, OverflowError):
            counts['invalid'] += 1
            continue
        if native[row['sourceId']] > 1:
            counts['duplicateSourceId'] += 1
        else:
            candidates[key] += 1

    for key, count in candidates.items():
        known = reference.get(frozenset(key[-1]), [])
        if count > 1:
            counts['duplicateFixture'] += count
        elif known.count(key) == 1:
            counts['exactOverlap'] += 1
        elif key in known:
            counts['ambiguous'] += 1
        elif known:
            counts['scopeTimeOrSideReview'] += 1
        else:
            counts['noVerifiedReference'] += 1

    return dict(readOnly=True, referenceRows=sum(map(len, reference.values())),
                sampleRows=len(rows), decisions=dict(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sample', type=Path, help='Local normalized JSON file')
    args = parser.parse_args()
    now = dt.datetime.now(TH)
    sample = json.loads(args.sample.read_text(encoding='utf-8'))
    index = build(Path(__file__).resolve().parents[1]/'dist', now.date().isoformat())
    print(json.dumps(preview(index, sample, now), sort_keys=True))


if __name__ == '__main__':
    main()
