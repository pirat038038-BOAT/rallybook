"""Compact weekly ranking coverage and event counts, without external requests."""
import datetime as dt
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TYPES = ('men-singles', 'women-singles', 'men-doubles', 'women-doubles', 'mixed')

def shift(s, n):
    return (dt.date.fromisoformat(s) + dt.timedelta(days=n)).isoformat()

def ranked(row):
    return isinstance(row, dict) and type(row.get('rank')) is int and 0 < row['rank'] <= 9007199254740991

def summarize(manifest, read):
    """Use current roster scope; events are distinct exact player URLs per type."""
    from functools import lru_cache
    @lru_cache(maxsize=12)
    def snapshot(key, date):
        entry = manifest['types'][key]['publications'].get(date)
        if not entry:
            return None
        try:
            s = read(entry['path'])
        except (OSError, EOFError, ValueError, KeyError):
            return None
        if not isinstance(s, dict) or s.get('date') != date:
            return None
        rows = s.get('players')
        if not isinstance(rows, dict) or (type(entry.get('count')) is int and len(rows) != entry['count']) or (entry.get('date') and entry['date'] != date):
            return None
        positive_only = bool(entry.get('positiveOnly') or s.get('positiveOnly'))
        if not positive_only and (s.get('complete') is not True or any(not isinstance(p, dict) or (not ranked(p) and not (('rank' in p and p['rank'] is None) or type(p.get('rank')) is int and p['rank'] == 0)) for p in rows.values())):
            return None
        if entry.get('provider') and s.get('provider') and entry['provider'] != s['provider']:
            return None
        return (s.get('provider') or entry.get('provider') or 'TennisExplorer', {u for u, p in rows.items() if ranked(p)}, not positive_only)
    def at(key, start, end):
        info = manifest['types'][key]
        date = max((d for d in info['expected'] if d <= end), default=None)
        if not date or (date < start and not info.get('calendarVerified')):
            return None
        return snapshot(key, date)
    weeks = sorted(set(manifest['weeks']))
    out = {}
    for typ in TYPES:
        keys = ('men-doubles', 'women-doubles') if typ == 'mixed' else (typ,)
        mixed = set(manifest.get('mixedPlayers', []))
        roster = {k: set(manifest['types'][k].get('exceptionPlayers', manifest['types'][k]['players'])) for k in keys}
        # Mixed is a subset of known mixed participants in each underlying roster.
        if typ == 'mixed':
            roster = {k: mixed & set(manifest['types'][k].get('exceptionPlayers', manifest['types'][k]['players'])) for k in keys}
        seen = {k: {} for k in keys}
        prev = {k: at(k, shift(weeks[0], -7), shift(weeks[0], -1)) for k in keys} if weeks else {}
        for k, s in prev.items():
            if s: seen[k].setdefault(s[0], set()).update(s[1] & mixed if typ == 'mixed' else s[1])
            if s and not s[2]: prev[k] = None
        series, aggregates = [], {}
        for week in weeks:
            end = min(shift(week, 6), manifest['today'])
            dropped, returned, entered, absent = set(), set(), set(), set()
            complete = comparable = 0
            for k in keys:
                s = at(k, week, end); before = prev.get(k)
                if s and s[2]:
                    complete += 1
                    current = s[1] & mixed if typ == 'mixed' else s[1]
                    absent.update(roster[k] - current)
                    if before and before[0] == s[0]:
                        comparable += 1
                        prior = before[1] & mixed if typ == 'mixed' else before[1]
                        dropped.update(prior - current)
                        arrivals = current - prior
                        history = seen[k].get(s[0], set())
                        returned.update(arrivals & history); entered.update(arrivals - history)
                if s:
                    seen[k].setdefault(s[0], set()).update(s[1] & mixed if typ == 'mixed' else s[1])
                prev[k] = s if s and s[2] else None
            status = lambda n: 'complete' if n == len(keys) else 'partial' if n else 'unknown'
            row = dict(week=week, end=end, absenceStatus=status(complete), eventStatus=status(comparable), unranked=len(absent) if complete else None, dropouts=len(dropped) if comparable else None, returns=len(returned) if comparable else None, entries=len(entered) if comparable else None)
            series.append(row)
            # Unique persons observed absent/dropped at least once, not sum of weekly counts.
            for label in (week[:7], 'year'):
                a = aggregates.setdefault(label, dict(weeks=0, absenceCompleteWeeks=0, eventCompleteWeeks=0, absenceKnownWeeks=0, eventKnownWeeks=0, absent=set(), dropped=set()))
                a['weeks'] += 1; a['absenceCompleteWeeks'] += complete == len(keys); a['eventCompleteWeeks'] += comparable == len(keys)
                a['absenceKnownWeeks'] += bool(complete); a['eventKnownWeeks'] += bool(comparable)
                a['absent'].update(absent); a['dropped'].update(dropped)
        periods = {}
        for label, a in aggregates.items():
            periods[label] = {k:v for k,v in a.items() if k not in ('absent','dropped')}
            periods[label].update(uniqueUnranked=len(a['absent']) if a['absenceKnownWeeks'] else None, uniqueDropouts=len(a['dropped']) if a['eventKnownWeeks'] else None)
        out[typ] = dict(weeks=series, periods=periods)
    return dict(schema=1, validationRevision=3, manifestBuiltAt=manifest['builtAt'], today=manifest['today'], year=manifest['year'], types=out, scope='current retained roster; distinct player URLs; mixed uses individual doubles ranks; months grouped by Monday')

def build(manifest=None, dist=ROOT/'dist', if_stale=False):
    def read(name):
        p = (dist/name).resolve()
        if not p.is_relative_to(dist.resolve()): raise ValueError('outside dist')
        raw = p.read_bytes()
        return json.loads(gzip.decompress(raw) if p.suffix == '.gz' else raw)
    manifest = manifest or read('ranking-history.json')
    p = dist/'ranking-weekly-summary.json'; tmp = p.with_suffix('.tmp')
    if if_stale:
        try:
            old = read(p.name)
            if old.get('schema') == 1 and old.get('validationRevision') == 3 and old.get('manifestBuiltAt') == manifest['builtAt'] and old.get('today') == manifest['today'] and all([r['week'] for r in old['types'][k]['weeks']] == manifest['weeks'] for k in TYPES):
                return old
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    data = summarize(manifest, read)
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',',':')), encoding='utf-8'); tmp.replace(p)
    return data

if __name__ == '__main__':
    import sys
    build(if_stale='--if-stale' in sys.argv)
