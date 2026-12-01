"""Fill missing indoor volleyball metadata using exact, unique fixture association."""
import datetime as dt
import re
import unicodedata
from collections import Counter

GENDERS = {'men', 'women', 'mixed'}
FIELDS = ('gender', 'discipline', 'round', 'pool')

def norm(v):
    return ' '.join(unicodedata.normalize('NFC', v).casefold().split()) if isinstance(v, str) else ''

def instant(v):
    try:
        t = dt.datetime.fromisoformat(v.replace('Z', '+00:00'))
        return t.astimezone(dt.timezone.utc) if t.tzinfo else None
    except (ValueError, TypeError, AttributeError):
        return None

def identity(a, b, league, start):
    a, b, league = norm(a), norm(b), norm(league)
    t = instant(start)
    if not a or not b or a == b or not league or not t:
        return None
    return (*sorted((a, b)), league, t)

def missing(v):
    return v is None or isinstance(v, str) and norm(v) in ('','-','—','unknown','n/a','tbd','none','null','undefined','ไม่ระบุ','ยังไม่ยืนยัน','ไม่มีข้อมูล')

def needs_metadata(row):
    return not row.get('sourceConflicts') and any(missing(row.get(k)) for k in FIELDS)

def recover(rows, external, checked_at, complete_page=False):
    if not instant(checked_at):
        return 0
    local, remote = {}, {}
    local_ids = Counter(r.get('id') for r in rows if isinstance(r, dict) and isinstance(r.get('id'), str))
    remote_ids = Counter(m.get('id') for m in external if isinstance(m, dict) and isinstance(m.get('id'), str))
    for r in rows:
        if not isinstance(r, dict):
            continue
        k = identity(r.get('a'), r.get('b'), r.get('competition'), r.get('start'))
        if k:
            local.setdefault(k, []).append(r)
    for m in external:
        if not isinstance(m, dict) or m.get('discipline') != 'indoor' or m.get('gender') not in GENDERS:
            continue
        a, b, comp = (m.get(k) for k in ('team_a', 'team_b', 'competition'))
        if not all(isinstance(v, dict) for v in (a, b, comp)):
            continue
        if not all(isinstance(v, str) and re.fullmatch(p, v) for v, p in ((m.get('id'), r'mt_[A-Za-z0-9]+'), (comp.get('id'), r'cp_[A-Za-z0-9]+'), (a.get('id'), r'tm_[A-Za-z0-9]+'), (b.get('id'), r'tm_[A-Za-z0-9]+'))):
            continue
        if a['id'] == b['id']:
            continue
        k = identity(a.get('name'), b.get('name'), comp.get('name'), m.get('start_utc'))
        if k:
            remote.setdefault(k, []).append(m)
    changed = 0
    for k, group in local.items():
        matches = remote.get(k, [])
        if len(group) != 1 or len(matches) != 1:
            continue
        r, m = group[0], matches[0]
        if not isinstance(r.get('id'), str) or not r['id'].strip() or local_ids[r['id']] != 1 or remote_ids[m['id']] != 1:
            continue
        if r.get('sourceConflicts') or not needs_metadata(r):
            continue
        gender = r.get('gender')
        if (not missing(gender) and gender != m['gender']) or (missing(gender) and not complete_page):
            continue
        if not missing(r.get('discipline')) and r['discipline'] not in ('teams', 'indoor'):
            continue
        values = {'gender': m['gender'], 'discipline': 'teams', 'round': m.get('round'), 'pool': m.get('pool')}
        evidence = r.get('fieldEvidence')
        if evidence is not None and not isinstance(evidence, dict):
            continue
        for field, v in values.items():
            if missing(r.get(field)) and isinstance(v, str) and not missing(v) and len(v) <= 200 and not re.search(r'[\x00-\x1f<>]', v):
                r[field] = v.strip()
                if r.get('fieldEvidence') is None:
                    r['fieldEvidence'] = {}
                r['fieldEvidence'][field] = {'provider': 'VolleyballAPI', 'source': 'https://api.volleyballapi.com/v1/matches/' + m['id'], 'checkedAt': checked_at}
                changed += 1
    return changed
