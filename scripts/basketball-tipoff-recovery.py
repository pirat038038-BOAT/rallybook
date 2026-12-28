"""Realign unpriced ESPN fixtures only after both daily merges succeed."""
from collections import Counter, defaultdict
import gzip
from zoneinfo import ZoneInfo

TZ = ZoneInfo('Asia/Bangkok')
IDENTITY = ('id', 'provider', 'source', 'aId', 'bId', 'a', 'b', 'gender', 'discipline', 'competition')
TIMING = ('date', 'time', 'start', 'kickoffConfirmed', 'statusDetail', 'checkedAt')


def unplayed(r):
    return (r.get('status') == 'scheduled' and r.get('winner') is None
            and r.get('score') in (None, [], [None, None])
            and r.get('periodScores') in (None, [], [[], []], [None, None])
            and r.get('halfScores') in (None, [], [None, None])
            and r.get('prices') in (None, [], [None, None])
            and not any(r.get(k) for k in ('priceInfo', 'priceQuotes', 'closingPrices', 'supplemental',
                                           'sourceConflicts', 'halfScoreConflict', 'periodScoreConflict',
                                           'genderConflict', 'alsoReportedBy')))


def evidence(meta, row, window):
    mid, day = row['id'], row['date']
    scoped = [r for r in meta['sources'] if r.get('provider') == 'ESPN' and r.get('scope') == 'bangkok_day']
    matches = [r for r in scoped if mid in r.get('observations', {})]
    if len(matches) != 1 or any(mid in r.get('conflicts', []) for r in scoped):
        return False
    report = matches[0]
    return (report.get('date') == day and report.get('status') in ('ok', 'partial')
            and not report.get('retainedObservation') and report.get('accepted') == len(report['observations'])
            and window['proven'](row, matches))


def eligible(old, detail, fresh, old_meta, meta, now, window, records):
    """Never infer a time from ESPN's date-only placeholder or rebind a priced event."""
    instant = records['instant']
    stamp = meta['lastAttemptAt']
    start, prior = instant(fresh.get('start')), instant(old.get('start'))
    if (not start or not prior or min(start, prior) <= now or start == prior
            or fresh.get('kickoffConfirmed') is not True or fresh.get('checkedAt') != stamp
            or fresh.get('time') != start.astimezone(TZ).strftime('%H:%M')
            or detail.get('aliasIds', [old['id']]) != [old['id']]
            or any(detail.get(k) != old.get(k) for k in ('start','time','date','kickoffConfirmed'))):
        return False
    ctx = records['context'](fresh)
    if not ctx or not evidence(meta, fresh, window):
        return False
    proof = fresh.get('fieldEvidence', {}).get('time') or {}
    expected = dict(provider='ESPN', source=fresh['source'], sourceMatchId=fresh['id'],
                    checkedAt=stamp, sourceTeamIds=ctx['teamIds'], category=ctx['feed'], basis='native_scoreboard')
    if any(proof.get(k) != v for k,v in expected.items()):
        return False
    for r in (old, detail, fresh):
        context = records['context'](r, allow_pending=True)
        if (not unplayed(r) or not context or context['tableKey'] != ctx['tableKey']
                or any(r.get(k) != fresh.get(k) for k in IDENTITY)
                or not instant(r.get('checkedAt')) or instant(r['checkedAt']) > now):
            return False
    last = max(instant(r['checkedAt']) for r in (old, detail))
    if last >= instant(stamp):
        return False
    if window['pending_time'](old):
        # A failed old board cannot rule out an unresolved double listing.
        previous = [r for r in meta['sources'] if r.get('provider') == 'ESPN'
                    and r.get('scope') == 'bangkok_day' and r.get('date') == old['date']
                    and r.get('feed') == ctx['feed']]
        return (len(previous) == 1 and previous[0].get('status') in ('ok', 'partial')
                and not previous[0].get('retainedObservation'))
    # Replacing a previously confirmed start requires two matching observations.
    if old.get('kickoffConfirmed') is not True or old['date'] != fresh['date']:
        return False
    prev = old_meta.get('dates', {}).get(old['date'], {}).get('checkedAt')
    return (instant(prev) is not None and last < instant(prev) < instant(stamp)
            and evidence(old_meta, dict(fresh, checkedAt=prev), window))


def corrected(old, fresh):
    fields = {**old.get('fieldEvidence', {}), 'time': fresh['fieldEvidence']['time']}
    return {**old, **{k:fresh.get(k) for k in TIMING}, 'fieldEvidence': fields}


def rebound_form(form, old, fresh, detail):
    """Only closed-season ranks may travel across midnight. Keep the original timestamps."""
    if (form.get('start') != old['start'] or form.get('cutoffDate') != old['date']
            or form.get('ids') != [old['aId'], old['bId']]
            or form.get('keys') != [detail['aKey'], detail['bKey']]):
        return None
    if form.get('basis') not in ('closed_season_only_pending_tipoff', 'verified_archive_before_fixture_date'):
        return None
    if old['date'] != fresh['date'] and (form.get('basis') != 'closed_season_only_pending_tipoff'
            or form.get('records') != [None, None] or form.get('hourlyFormEvidence')):
        return None
    return dict(form, start=fresh['start'], cutoffDate=fresh['date'], basis='verified_archive_before_fixture_date')


def apply(boards, history, old_meta, meta, now, window, records, read_form):
    """Use only dates whose regular publication succeeded. Stage all related files together."""
    active, incoming = defaultdict(list), defaultdict(list)
    for day, (doc, draft) in boards.items():
        for row in doc['matches']:
            active[row['id']].append(row)
        for row in draft['matches']:
            if row['provider'] == 'ESPN' and row.get('checkedAt') == meta['lastAttemptAt']:
                incoming[row['id']].append(row)
    details = {r['id']:r for r in history['matches']}
    lookup = history['lookup']
    aliases = Counter(lookup.values())
    changed, forms, touched_forms = set(), {}, set()
    for mid, batch in incoming.items():
        if (len(batch) != 1 or len(active[mid]) != 1 or mid not in details or lookup.get(mid) != mid
                or aliases[mid] != 1 or mid in history.get('reversedAliases', [])):
            continue
        old, fresh, detail = active[mid][0], batch[0], details[mid]
        if old.get('start') == fresh.get('start'):
            continue
        src, dst = old['date'], fresh['date']
        source, dest = boards[src][0], boards[dst][0]
        before, after = source['hourlyRecovery'], dest['hourlyRecovery']
        if (before['retained'] < 1 or after['withheld'] < 1 or src != dst and len(source['matches']) <= 1
                or not eligible(old, detail, fresh, old_meta, meta, now, window, records)):
            continue
        others = [r for r in dest['matches'] if r['id'] != mid]
        if window['same_game'](others, fresh) or any(r.get('competition') == fresh['competition']
                and {r['aId'],r['bId']} == {fresh['aId'],fresh['bId']} for r in others):
            continue
        for day in {src,dst}:
            if day not in forms:
                forms[day] = read_form(day)
        first, last = forms[src]['matches'], forms[dst]['matches']
        if src != dst and mid in last:
            continue
        if mid in first:
            replacement = rebound_form(first[mid], old, fresh, detail)
            if not replacement:
                continue
            del first[mid]
            last[mid] = replacement
            touched_forms.update((src,dst))
        source.setdefault('supersededFixtures', []).append(dict(previous=old, rescheduledTo=dst,
            confirmedStart=fresh['start'], confirmedAt=fresh['checkedAt'], basis='verified_espn_tipoff'))
        source['matches'].remove(old)
        dest['matches'].append(corrected(old, fresh))
        details[mid] = corrected(detail, fresh)
        before['retained'] -= 1
        after['withheld'] -= 1
        if src == dst:
            after['updated'] += 1
        else:
            before['rescheduledOut'] = before.get('rescheduledOut', 0) + 1
            after['added'] += 1
        after['confirmedTipoffs'] = after.get('confirmedTipoffs', 0) + 1
        after['updatedDetails'] = after.get('updatedDetails', 0) + 1
        changed.update((src,dst))
    return changed, details, {day:forms[day] for day in touched_forms}


def reconcile(merged, assets, outcomes, history, old_meta, meta, published, now, read_old, api):
    if not merged:
        return history
    window, records, load, encoded = api
    def form_path(day):
        return 'sports-detail/basketball/form/' + day + '.json.gz'
    def read_form(day):
        path = form_path(day)
        try:
            return load(assets[path] if path in assets else read_old(path), True)
        except FileNotFoundError:
            return {'matches': {}}
    def pack(doc):
        return gzip.compress(encoded(doc), mtime=0)
    # Decode private copies so failures cannot affect even one side of a move.
    boards = {day:(load(assets['sports-daily/basketball/'+day+'.json.gz'], True), draft)
              for day,draft in merged.items()}
    changed, details, forms = apply(boards, history, old_meta, meta, now, window, records, read_form)
    if not changed:
        return history
    pending = {form_path(day):pack(doc) for day,doc in forms.items()}
    entries, reports = {}, {}
    for day in changed:
        doc = boards[day][0]
        rows = doc['matches']
        rows.sort(key=lambda r:(r.get('time') or '99:99', r['id']))
        doc['providerCounts'] = dict(Counter(r['provider'] for r in rows))
        stats = reports[day] = doc['hourlyRecovery']
        stats['matches'] = len(rows)
        if len(rows) != sum(stats[k] for k in ('retained','updated','added')):
            raise ValueError('inconsistent_tipoff_counts')
        entries[day] = dict(published['dates'][day], matches=len(rows), tournaments=window['tournament_count'](rows))
        pending['sports-daily/basketball/'+day+'.json.gz'] = pack(doc)
    archive = sorted(details.values(), key=lambda r:(r.get('start') or '',r['id']), reverse=True)
    assets.update(pending)
    published['dates'].update(entries)
    outcomes.update(reports)
    return dict(history, matches=archive)
