"""Publish new finals from the two historical boards already in the daily run."""
from collections import Counter
import datetime as dt
import re


def bound(row, reports, stamp, api):
    """Require a current native observation, never just the presence of a cached row."""
    provider, mid, day = row['provider'], row['id'], row['date']
    source, checked = row['source'], row['checkedAt']
    relevant = [r for r in reports if r.get('provider') == provider]
    if provider in ('ESPN', 'AiScore'):
        # merge_day has already checked the event ID, kickoff, ordered team
        # IDs and observation time. Exclude legacy provider-only receipts.
        scoped = [r for r in relevant if isinstance(r.get('observations'), dict) and mid in r['observations']]
        if (len(scoped) != 1 or scoped[0].get('retainedObservation')
                or api['receipt'](scoped[0], day) != (provider, len(scoped[0]['observations']))):
            return False
        if provider == 'ESPN':
            return (scoped[0].get('scope') == 'bangkok_day' and checked == stamp
                    and re.fullmatch(r'espn-basketball-\d+', mid)
                    and re.search(r'/gameId/' + mid.split('-')[-1] + r'([/?#]|$)', source)
                    and str(row.get('statusDetail')).startswith('Final'))
        return (scoped[0].get('scope') == 'rolling_observations'
                and source.startswith('https://www.aiscore.com/basketball/match-')
                and mid == 'aiscore-basketball-' + source.split('/')[-1]
                and row.get('statusDetail') in ('FT', 'AET'))
    if len(relevant) != 1:
        return False
    report = relevant[0]
    if provider == 'Betapilive' and report.get('scope') == 'bangkok_day':
        # Validate the same native board, page and final as a direct day.
        report = api['BASKETBALL_WINDOW']['beta_board'](row, report, stamp)
        if not report:
            return False
        day = report['date']
    proof = api['receipt'](report, day)
    if (not proof or not proof[1] or report.get('scope', 'board') != 'board'
            or type(report.get('matches')) is not int or proof[1] != report['matches']
            or not isinstance(report.get('rejected', []), list)):
        return False
    native = mid.removeprefix(provider.lower() + '-basketball-')
    if native == mid or not native or any(str(r.get('id')) in (mid, native)
                                         for r in report.get('rejected', []) if isinstance(r, dict)):
        return False
    if provider == 'Scores24':
        return (report.get('source') == 'https://scores24.live/en/basketball/' + day
                and not report.get('retainedObservation') and report.get('checkedAt', stamp) == checked == stamp
                and source.startswith('https://scores24.live/en/basketball/m-')
                and row.get('statusDetail') in ('ended', 'finished', 'ft')
                and any(c.get('provider') == provider and c.get('source') == source
                        and c.get('providerMatchId') == native and c.get('teamIds') == [row['aId'], row['bId']]
                        for c in row.get('sourceContexts', []) if isinstance(c, dict)))
    if (provider != 'Betapilive' or report.get('source') != 'https://stats.betapilive.com/basketball/' + day
            or row.get('statusDetail') != 'finished' or not re.fullmatch('[a-f0-9]{24}', native)
            or not re.fullmatch(r'https://stats\.betapilive\.com/basketball/match/[a-z0-9-]+-' + native, source)):
        return False
    # Betapilive stamps each page separately. A partial board may contain
    # both retained and current pages. Ambiguous timestamps are ineligible.
    pages, retained = report.get('pageProofs'), report.get('retainedPages', [])
    if (not isinstance(pages, list) or not pages or not isinstance(retained, list)
            or report.get('retainedObservation', False) != bool(retained)
            or any(not isinstance(p, dict) or type(p.get('page')) is not int or p['page'] < 1
                   or p.get('retainedObservation') is not (p['page'] in retained)
                   or not api['instant'](p.get('checkedAt')) for p in pages)
            or len({p['page'] for p in pages}) != len(pages)
            or api['instant'](report.get('checkedAt')) != min(api['instant'](p['checkedAt']) for p in pages)):
        return False
    same_time = [p for p in pages if p['checkedAt'] == checked]
    return bool(same_time) and not any(p['retainedObservation'] for p in same_time)


def eligible(prior, final, row, api):
    """Both the retained daily row and its direct detail must advance together."""
    if (prior.get('status') not in ('scheduled', 'live') or prior.get('winner') is not None
            or prior.get('source') != row['source'] or prior.get('start') != row['start']
            or prior.get('kickoffConfirmed') is False or not api['instant'](prior.get('checkedAt'))
            or any(final.get(k) != row.get(k) for k in ('status', 'score', 'winner', 'checkedAt', 'statusDetail'))
            or (final.get('periodScores') not in (None, [], [[], []]) and not api['periods']('basketball', final))
            or any(r.get('sport', 'basketball') != 'basketball' or r.get('supplemental')
                   or r.get('sourceConflicts') or r.get('periodScoreConflict') or r.get('halfScoreConflict')
                   or r.get('sourceFinalScoreMissing') or r.get('genderConflict')
                   or any(not isinstance(p, dict) or p.get('mappingConflict') for p in r.get('alsoReportedBy', []))
                   for r in (prior, row))):
        return False
    before = api['score_pair'](prior.get('score'))
    after = api['score_pair'](row.get('score'))
    return (after and min(after) > 0 and
            (prior.get('score') in (None, [], [None, None])
             or before and all(a <= b for a, b in zip(before, after))))


def result_only(prior, final):
    # No new fixtures, schedule changes, prices, team records or table refresh.
    fields = ('checkedAt', 'status', 'statusDetail', 'score', 'winner', 'periodScores', 'halfScores', 'halfScoreBasis')
    result = {**prior, **{k: final[k] for k in fields if k in final}}
    evidence = {k: v for k, v in (final.get('fieldEvidence') or {}).items() if k in ('periodScores', 'halfScores')}
    if evidence:
        result['fieldEvidence'] = {**(prior.get('fieldEvidence') or {}), **evidence}
    return result


def repeated_espn_final(prior, board, detail, final, row, api):
    """A new, independently bound final can repair a stale direct detail only."""
    if (row['provider'] != 'ESPN' or prior.get('status') != 'completed'
            or row.get('discipline') != 'teams' or row.get('kickoffConfirmed') is not True
            or prior.get('kickoffConfirmed') is False or prior.get('source') != row['source']
            or prior.get('sport', 'basketball') != 'basketball' or type(prior.get('winner')) is not int
            or prior.get('statusDetail') != row.get('statusDetail')
            or not api['instant'](prior.get('checkedAt'))
            or not api['instant'](row['start']) < api['instant'](prior['checkedAt']) < api['instant'](row['checkedAt'])
            or any(r.get(k) != row.get(k) for r in (prior, board) for k in ('score', 'winner', 'status'))
            or board.get('checkedAt') != row['checkedAt']
            or detail.get('periodScores') not in (None, [], [[], []]) or detail.get('halfScores')):
        return None
    # A changed quarter split is a conflict even if the total stayed the same.
    parts = api['periods']('basketball', row)
    halves = prior.get('halfScores')
    if (not parts or not halves or row.get('halfScores') not in (None, halves)
            or any(api['periods']('basketball', r) != parts for r in (prior, board))):
        return None
    if api['periods']('basketball', final) == parts and final.get('halfScores') == halves:
        return result_only(detail, final)
    # The collector can retain the original proof when unchanged quarters
    # reappear. Preserve its clock, never present these fields as newly sourced.
    evidence = prior.get('fieldEvidence') or {}
    native = (row.get('fieldEvidence') or {}).get('periodScores')
    if (not isinstance(native, dict) or native != evidence.get('periodScores')
            or native.get('basis') != 'native_periods_reconciled_to_final'
            or final.get('periodScores') not in (None, [], [[], []]) or final.get('halfScores')):
        return None
    checked = api['instant'](native.get('checkedAt'))
    if (not checked or not api['instant'](row['start']) < checked <= api['instant'](prior['checkedAt'])
            or native.get('sourceMatchId') != row['id'] or native.get('provider') != 'ESPN'
            or native.get('sourceTeamIds') != [row['aId'], row['bId']] or native.get('source') != row['source']):
        return None
    feed, = [c['feed'] for c in row['sourceContexts'] if c.get('provider') == 'ESPN']
    size = 2 if feed == 'basketball/mens-college-basketball' else 4
    basis = 'reported_halves' if size == 2 else 'verified_quarter_sum'
    if (len(parts) < size or any(sum(a-b for a,b in parts[:i]) for i in range(size,len(parts)))
            or halves != [list(map(sum, zip(*parts[i:i+size//2]))) for i in (0,size//2)]
            or prior.get('halfScoreBasis') != basis or evidence.get('halfScores') != dict(native,basis=basis,feed=feed)):
        return None
    return result_only(detail, dict(prior, checkedAt=final['checkedAt']))


def recover(day, now, old, new, meta, history, api):
    """Apply normal hourly validation, then project only direct, proven final transitions."""
    if (now.astimezone(api['TZ']).date() - dt.date.fromisoformat(day)).days not in (1, 2):
        raise ValueError('outside_basketball_past_window')
    stamp = new.get('attemptedAt')
    if not stamp or stamp != meta.get('lastAttemptAt'):
        raise ValueError('stale_basketball_past_attempt')
    # Validate the full unmodified board and counts. Never synthesize a
    # smaller receipt or restamp observations to make a subset pass.
    merged, entry, archive, reports, _ = api['merge_day']('basketball', day, now, old, new, meta, history)
    incoming = {r['id']: r for r in new['matches'] if r.get('status') == 'completed'}
    board = {r['id']: r for r in merged['matches'] if r.get('status') == 'completed'}
    details = {r['id']: r for r in history['matches'] if r['id'] in board}
    finals = {r['id']: r for r in archive['matches'] if r['id'] in board}
    updates, prior_updates, counts = {}, {}, Counter()
    for prev in old['matches']:
        mid = prev['id']
        if (mid not in incoming or mid not in board or mid not in details or mid not in finals
                or history['lookup'].get(mid) != mid or mid in history.get('reversedAliases', [])
                or details[mid].get('aliasIds', [mid]) != [mid]):
            continue
        row = incoming[mid]
        if (not eligible(details[mid], finals[mid], row, api)
                or not bound(row, reports, stamp, api)):
            continue
        if eligible(prev, board[mid], row, api):
            updates[mid] = result_only(prev, board[mid])
            counts[row['provider']] += 1
            prior_updates[mid] = result_only(details[mid], finals[mid])
        else:
            repair = repeated_espn_final(prev, board[mid], details[mid], finals[mid], row, api)
            if repair:
                prior_updates[mid] = repair
    if not prior_updates:
        raise ValueError('no_verified_basketball_past_final')
    for r in reports:
        provider = r.get('provider')
        if provider == 'Betapilive' and r.get('scope') == 'bangkok_day' and counts[provider]:
            # Two different UTC boards can supply a single Thai day. Enforce
            # each board's completed count separately, including spillovers.
            used = Counter(r['betaEvents'][mid][0] for mid in updates if updates[mid]['provider'] == provider)
            for source_day, count in used.items():
                board = r['betaBoards'][source_day]
                limit = board['periodEvidence']['completedRows']
                if type(limit) is not int or not count <= limit <= board['matches']:
                    raise ValueError('inconsistent_basketball_final_count')
            continue
        if provider in ('Betapilive', 'Scores24') and counts[provider]:
            evidence = r.get('periodEvidence', {})
            if not isinstance(evidence, dict):
                raise ValueError('invalid_basketball_final_evidence')
            limit = evidence.get('completedRows', r.get('matches'))
            if type(limit) is not int or not counts[provider] <= limit <= r['matches']:
                raise ValueError('inconsistent_basketball_final_count')
    rows = [updates.get(r['id'], r) for r in old['matches']]
    detail = [prior_updates.get(r['id'], r) for r in history['matches']]
    completed = [r for r in detail if r.get('status') == 'completed']
    coverage = {**history.get('coverage', {}), 'records': len(detail), 'completed': len(completed),
                'confirmedResults': sum(r.get('winner') in (1, 2) and not r.get('sourceConflicts') for r in completed)}
    fields = Counter(k for r in old['matches'] if r['id'] in updates for k in ('winner', 'periodScores', 'halfScores')
                     if updates[r['id']].get(k) != r.get(k))
    outcome = dict(state='recovered', observedAt=stamp, matches=len(rows), updated=len(updates),
                   retained=len(rows) - len(updates), added=0, updatedDetails=len(prior_updates),
                   withheld=len(new['matches']) - len(prior_updates), recoveredFields=dict(fields), pastFinals=dict(counts))
    archive = dict(history, matches=detail, coverage=coverage)
    if len(prior_updates) > len(updates):
        outcome['espnDetailOnly'] = len(prior_updates) - len(updates)
    if not updates:
        # bundle retains the prior Daily index, sources, and exact board bytes.
        outcome['state'] = 'detail_only'
        return old, None, archive, [], outcome
    doc = dict(old, matches=rows, attemptedAt=stamp, connectionStatus='partial', hourlyRecovery=outcome,
               sourceHealth=merged['sourceHealth'], errors=merged['errors'],
               coverage='Only verified finals for retained basketball fixtures from the prior two Bangkok days')
    entry = dict(entry, matches=len(rows), connectionStatus='partial',
                 tournaments=api['BASKETBALL_WINDOW']['tournament_count'](rows))
    return doc, entry, archive, reports, outcome
