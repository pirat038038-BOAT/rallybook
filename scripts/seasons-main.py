"""Read all primary Sports Center seasons, including fixtures without prices.

Only the local catalog and the same league and details packets as the match
viewer are needed. The competition code and four-character season key are
stable identifiers. The catalog's season label is for display only.
"""
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
import runpy

_WINNER = runpy.run_path(str(Path(__file__).with_name('center-winner.py')))
_packets = _WINNER['_packets']
_instant = _WINNER['_instant']
_status = _WINNER['_status']
_pair = _WINNER['_pair']
_settle = _WINNER['_settle']
_source = _WINNER['_source']
_winner_sheet = _WINNER['_winner_sheet']
THAI = _WINNER['THAI']
CODES = _WINNER['CODES']


def _detail(game, detail, code):
    """Ignore a mismatched auxiliary record without losing the fixture."""
    if not detail:
        return {}
    for field in ('id', 'date', 'sport', 'code', 'season', 'home', 'away', 'ft'):
        expected = game.get(field, code if field == 'sport' else None)
        if detail.get(field) is not None and detail[field] != expected:
            return {}
    if game.get('utc') and detail.get('utc') and _instant(game['utc']) != _instant(detail['utc']):
        return {}
    return detail


def _ranks(out, game, detail, kick, now):
    # Snapshot ranks belong to the two participants in fixture order.
    # Never substitute a current table position for a missing historic rank.
    obj = game if game.get('rank') else detail
    ranks = obj.get('rank')
    if not isinstance(ranks, list) or len(ranks) != 2:
        return
    sources = obj.get('rankSource') or []
    provenance = {}
    for i, field in enumerate(('rankA', 'rankB')):
        rank = ranks[i]
        if type(rank) is not int or rank <= 0:
            continue
        proof = sources[i] if isinstance(sources, list) and len(sources) > i else None
        if proof:
            at = _instant(proof.get('checkedAt')) if isinstance(proof, dict) else None
            if not at or at > now or not kick or at >= kick:
                continue
        out[field] = rank
        provenance[field[-1]] = (proof.get('provider') or 'บันทึกก่อนแข่ง') if proof else 'คำนวณจากผลก่อนแข่ง'
    if provenance:
        out['rankSource'] = (next(iter(provenance.values())) if len(set(provenance.values())) == 1
                             else ' · '.join(f'{side} {label}' for side, label in provenance.items()))


def _slot(g):
    return g.get('utc'), frozenset((g['home'], g['away']))


def records(public: Path, code: str, now: datetime):
    """Yield one row per catalog fixture. No age, price or status filter."""
    if code not in CODES:
        raise ValueError('Unsupported primary sport')
    if now.utcoffset() is None:
        raise ValueError('A timezone-aware clock is required')
    today = now.astimezone(THAI).date().isoformat()
    for key, meta, league, details in _packets(public, code):
        competition, season_id = key.split('/')
        season = meta['seasons'][season_id]
        label = str(season.get('label') or league.get('label') or '').strip()
        # The multi-league daily join sometimes has only the date year.
        by_year = (not label or (code in ('FB','BB','VB') and season.get('partial')
                                 and label == season_id and label[:2] in ('19','20')))
        shared = dict(competitionId=competition, seasonId=season_id,
                      league=meta['name'], country=meta.get('country') or 'Unknown',
                      kind=meta.get('kind') or 'Unknown', gender=meta.get('gender') or 'Unknown')
        games = league.get('rows') or []
        # Keep any unlabelled cross-year edition under a single display year.
        display = label
        if not display and games:
            first = season.get('first') or min(g['date'] for g in games)
            display = first[:4]
        facts = details.get('games') or {}
        books = details.get('books') or {}
        # Keep each distinct source ID, including conflicting A/B schedules.
        # A duplicate slot without a result cannot reliably carry a quote.
        pending = Counter(_slot(g) for g in games if g.get('utc') and not g.get('ft')
                          and g.get('sourceStatus') not in ('cancelled', 'postponed'))
        for g in games:
            if (g.get('code', competition) != competition or g.get('season', season_id) != season_id
                    or g.get('sport', code) != code):
                raise ValueError('Mismatched season for fixture ' + str(g.get('id')))
            mid, day = g['id'], g['date']
            d = _detail(g, facts.get(mid), code)
            kick = _instant(g.get('utc'))
            wrong_day = bool(kick and kick.astimezone(THAI).date().isoformat() != day)
            if wrong_day:
                kick = None
            status = _status(g, kick, now, today)
            ambiguous = bool(kick and not g.get('ft') and pending[_slot(g)] > 1)
            if ambiguous and status not in ('cancelled', 'postponed'):
                status = 'unconfirmed'
            out = dict(shared, id=mid, date=day, a=g['home'], b=g['away'], status=status,
                       season=display, basis='year' if by_year else 'catalog',
                       provider=g.get('provider') or d.get('provider') or 'Rallybook',
                       url='/sports-center.html?' + urlencode(dict(sport=code, day=day, game=mid)))
            if g.get('neutral'):out['court']='neutral'
            elif not g.get('unverifiedSides') and code in ('FB','BB','VB','BS','AF','IH'):out['court']='home'
            out['matchProvider'] = out['provider']
            if kick:
                out['start'] = g['utc']
            round_name = (g.get('round') or d.get('round') or g.get('stage') or d.get('stage')
                          or g.get('group') or d.get('group'))
            if round_name:
                out['round'] = str(round_name)
            for target, keys in (('stage', ('stage',)), ('venue', ('stadium', 'venue')),
                                 ('referee', ('referee', 'ref'))):
                value = next((rec[k] for rec in (g, d) for k in keys if rec.get(k)), None)
                if isinstance(value, str) and value.strip():
                    out[target] = value
            _ranks(out, g, d, kick, now)
            for k in ('stadium','referee'):
                value=g.get(k) or d.get(k)
                if isinstance(value,str) and value:
                    out['venue' if k=='stadium' else k]=value
            if status == 'completed':
                out['score'] = ' - '.join(map(str, g['ft']))
                for part in ('ht','et','pen','periods'):
                    value=g.get(part) or d.get(part)
                    if part=='periods':
                        if isinstance(value,list) and 0<len(value)<=30 and all(_pair(v) for v in value):
                            out[part]=value
                    elif _pair(value):out[part]=value
                _settle(code, g, d, out)
            elif status == 'live' and _pair(g.get('live')):
                out['score'] = ' - '.join(map(str, g['live']))
            checked = _instant(g.get('checkedAt'))
            if checked and checked <= now:
                out['matchCheckedAt'] = g['checkedAt']
            offer = {}
            if (status != 'cancelled' and not ambiguous and not wrong_day
                    and (d or g.get('observed'))):
                offer = _winner_sheet(code, g, d, books, kick, status, now)
            if offer:
                out['matchProvider']=out['provider']
                out.update(offer)
            else:
                if 'matchCheckedAt' in out:
                    out['checkedAt'] = out['matchCheckedAt']
                if d.get('source') or g.get('source'):
                    out['source'] = d.get('source') or g['source']
            if not _source(out.get('source')):
                out.pop('source', None)
            yield out
