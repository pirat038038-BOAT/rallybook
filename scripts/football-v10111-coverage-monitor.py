"""Read-only seven-day football prematch coverage monitor."""
import argparse
import collections
import datetime as dt
import json
import runpy
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
B = runpy.run_path(str(ROOT / 'scripts/bridge-daily-odds.py'))
TZ = ZoneInfo('Asia/Bangkok')


def measure(rows, day, now):
    ids = collections.Counter(r.get('id') for r in rows if isinstance(r, dict))
    excluded = collections.Counter()
    eligible = stored = fresh = 0
    for r in rows:
        if not isinstance(r, dict):
            excluded['invalidRow'] += 1
            continue
        kickoff = B['R']['instant'](r.get('start'))
        if not r.get('id') or ids[r['id']] != 1:
            excluded['invalidOrDuplicateId'] += 1
        elif r.get('status') != 'scheduled' or (kickoff and kickoff <= now):
            excluded['notUpcoming'] += 1
        elif not kickoff or kickoff.astimezone(TZ).date().isoformat() != day or r.get('date') != day:
            excluded['invalidDate'] += 1
        elif r.get('sourceConflicts') or r.get('supplemental') or r.get('kickoffConfirmed') is False or B['PENDING_ESPN'](r) or not r.get('a') or not r.get('b') or r['a'] == r['b']:
            excluded['unverifiedFixture'] += 1
        else:
            eligible += 1
            try:
                t = B['complete_existing'](r, 'football', now)
            except (TypeError, ValueError, AttributeError, KeyError):
                t = None
            if t is not None:
                stored += 1
                fresh += dt.timedelta(0) <= now-t <= dt.timedelta(hours=1)
    target = (9*eligible+9)//10
    return dict(rows=len(rows), eligible=eligible, stored=stored, fresh=fresh,
                missing=eligible-stored, stale=stored-fresh, excluded=dict(excluded),
                target=target, storedShortfall=max(0,target-stored),
                freshShortfall=max(0,target-fresh),
                storedPct=round(100*stored/eligible,2) if eligible else None,
                freshPct=round(100*fresh/eligible,2) if eligible else None,
                state='noEligibleFixtures' if not eligible else ('pass' if fresh>=target else 'belowTarget'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--days', type=int, default=7, choices=range(1,32))
    p.add_argument('--dist', type=Path, default=ROOT/'dist')
    args = p.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(TZ).date()
    report = []
    for i in range(args.days):
        day = (today+dt.timedelta(days=i)).isoformat()
        try:
            board = B['read'](args.dist/'sports-daily'/'football'/(day+'.json.gz'))
            if board is None:
                result = dict(state='missingBoard')
            elif not isinstance(board,dict) or board.get('sport')!='football' or board.get('date')!=day or not isinstance(board.get('matches'),list):
                result = dict(state='invalidBoard')
            else:
                result = measure(board['matches'],day,now)
        except (OSError,ValueError,EOFError):
            result = dict(state='invalidBoard')
        report.append(dict(date=day,**result))
    print(json.dumps(dict(checkedAt=now.isoformat(),timezone=str(TZ),targetPct=90,
                          market='validated prematch 1X2 triplet',networkRequests=0,
                          canonicalWrites=0,days=report),indent=2))


if __name__ == '__main__':
    main()
