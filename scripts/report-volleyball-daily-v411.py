"""Compare two actual daily boards at a common clock without making provider requests."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
from runpy import run_path

from volleyball_daily_recovery_v411 import TH, present, safe_final, source_url, team_id, time, verified_sets

AUDIT = run_path(str(Path(__file__).with_name('volleyball-column-audit.py')))
STATS = {'VERIFIED', 'RETAINED'}
NA = 'NOT_APPLICABLE'
LIVE = {'scheduled', 'live'}


def read(path):
    with gzip.open(path, 'rt', encoding='utf-8') as handle:
        return json.load(handle)


def coverage_row(row, form, now):
    report = {}
    def mark(label, valid, source='Daily fixture provider', *, applicable=True, retained=False, issue=None):
        status = NA if not applicable else 'RETAINED' if valid and retained else 'VERIFIED' if valid else issue or 'MISSING'
        report[label] = (status, str(source or 'Unknown'))

    conflict = bool(row.get('sourceConflicts'))
    kickoff, checked = time(row.get('start')), time(row.get('checkedAt'))
    local = kickoff.astimezone(TH) if kickoff else None
    clock = bool(local and local.date().isoformat() == row.get('date') and local.strftime('%H:%M') == row.get('time')
                 and row.get('kickoffConfirmed') is not False and row.get('timeValid') is not False and not conflict)
    raw_result = AUDIT['valid_score'](row) if 'valid_score' in AUDIT else (
        isinstance(row.get('score'), list) and len(row['score']) == 2 and all(AUDIT['score_value'](v) for v in row['score']))
    complete = row.get('status') == 'completed'
    phase_known = row.get('status') not in (None, '', 'unconfirmed')
    assigned = all(team_id(row.get(k)) for k in ('aId', 'bId'))
    regulation = safe_final(row)
    source = row.get('provider')
    mark('วัน / เวลาไทย', clock, source, applicable=assigned and row.get('kickoffConfirmed') is not False and row.get('timeValid') is not False,
         issue='CONFLICT' if conflict else None)
    mark('ลีก / ทัวร์นาเมนต์', present(row.get('competition')), source)
    mark('ประเภท', row.get('gender') in ('men', 'women', 'mixed') and present(row.get('discipline')), source)
    mark('สถานะ / ผล', phase_known and (not complete or regulation is not None), source, issue='CONFLICT' if conflict else None)
    mark('สกอร์', raw_result and not conflict, source, applicable=complete, issue='CONFLICT' if conflict else None)
    mark('AI วิเคราะห์', False, applicable=False)
    mark('รายละเอียด / ที่มา', source_url(row.get('source')) and present(source) and checked and checked <= now, source)
    for label, key, valid in (
        ('Match ID','id',present(row.get('id'))), ('Date','date',bool(local and local.date().isoformat()==row.get('date'))),
        ('Country','country',present(row.get('country'))), ('Competition','competition',present(row.get('competition'))),
        ('Season','season',present(row.get('season'))), ('Round','round',present(row.get('round'))),
        ('Gender','gender',row.get('gender') in ('men','women','mixed')), ('Discipline','discipline',present(row.get('discipline'))),
        ('Venue','venue',present(row.get('venue'))), ('Match Status','status',phase_known),
    ):
        proof = row.get('fieldEvidence', {}).get(key, {}) or {}
        mark(label, valid, proof.get('provider') or source, retained=str(proof.get('basis','')).startswith('retained_'))
    mark('Final Score (regulation)', regulation is not None, source, applicable=complete, issue='CONFLICT' if conflict else None)
    for label in ('Winner','Loser'):
        mark(label, regulation is not None, source, applicable=complete, issue='CONFLICT' if conflict else None)
    mark('Completion status', phase_known, source)
    sets = []
    discipline = 'beach' if row.get('discipline') == 'beach' else 'indoor'
    if regulation and not row.get('periodScoreConflict'):
        try:
            sets = verified_sets(row.get('periodScores'), *regulation, discipline)
        except ValueError:
            pass
    # Without a valid completed final, additional set slots have unknown applicability.
    # Set 1 remains eligible for a completed match that requires review.
    for slot in range(1, 6):
        mark(f'Set {slot} Score', len(sets) >= slot, source, applicable=complete and (slot<=sum(regulation) if regulation else slot==1),
             retained=bool(row.get('fieldEvidence', {}).get('periodScores')), issue='CONFLICT' if row.get('periodScoreConflict') else None)
    cutoff = min(kickoff, now) if kickoff and row.get('kickoffConfirmed') is not False else now
    recovery = row.get('volleyballRecovery', {})
    sided = lambda value, i: (value or [None,None])[i] or {} if isinstance(value,list) and len(value)==2 else {}
    valid_num = AUDIT['count']
    bound_form = form if form and form.get('start')==row.get('start') and form.get('ids')==[row.get('aId'),row.get('bId')] else {}
    quote = row.get('priceInfo') or {}
    prices = row.get('prices') or []
    for i, side in enumerate(('A','B')):
        name = row.get(side.lower())
        mark(f'ทีม / ผู้เล่น {side}', present(name) and not (str(row.get(side.lower()+'Id')) in ('-1','-2')),
             source, issue='REVIEW_REQUIRED' if not assigned else None)
        mark(f'Team {side} ID', team_id(row.get(side.lower()+'Id')), source)
        native = sided(row.get('standings'),i)
        standing = native if not conflict and time(native.get('checkedAt')) and time(native['checkedAt'])<cutoff else sided(recovery.get('standings'),i)
        st_source = standing.get('provider')
        kept = standing.get('basis') == 'retained_pre_kickoff_native_table'
        rank = standing.get('rank')
        mark(f'อันดับในลีกปัจจุบัน ทีม {side}', valid_num(rank) and rank>0, st_source, retained=kept,
             issue='REVIEW_REQUIRED' if native and not standing else None)
        verified_previous = sided(recovery.get('previous'),i)
        previous = sided(bound_form.get('previous'),i) or verified_previous
        prev_source = previous.get('provider') or ('Scores24' if 'scores24.live/' in (previous.get('source') or '') else 'Published previous table')
        mark(f'อันดับในลีก/ทัวร์นาเมนต์ก่อน ทีม {side}', valid_num(previous.get('rank')) and previous['rank']>0 and source_url(previous.get('source')),
             prev_source, retained=bool(previous))
        timed_previous = verified_previous or previous
        mark(f'Previous Rank {side} (verified as-of)', time(timed_previous.get('checkedAt')) and time(timed_previous['checkedAt'])<cutoff and valid_num(timed_previous.get('rank')) and timed_previous['rank']>0,
             timed_previous.get('provider') or prev_source, retained=bool(verified_previous), issue='REVIEW_REQUIRED' if previous else None)
        rec = sided(recovery.get('form'),i).get('scopes',{}).get('overall',{}).get('25',{})
        hist = bound_form.get('records') or []
        prior = hist[i] if len(hist)==2 else None
        if not isinstance(prior,list) or len(prior)!=3 or not all(map(valid_num,prior)) or not sum(prior):
            prior = None
        overall = standing.get('views',{}).get('overall',{})
        w, l = (overall.get(k,standing.get(k)) for k in ('wins','losses'))
        for label, official, new, old in (('ชนะ',w,rec.get('wins'), prior[0] if prior else None),('แพ้',l,rec.get('losses'),prior[2] if prior else None)):
            mark(f'{label} ทีม{side}', valid_num(official) or bool(rec.get('played') and valid_num(new)) or valid_num(old),
                 st_source if valid_num(official) else 'Verified archive', retained=kept or not valid_num(official))
        mark(f'เสมอ ทีม{side}', False, applicable=False)
        mark(f'Ranking Points {side}', valid_num(standing.get('points')), st_source, retained=kept)
        mark(f'Played {side}', valid_num(overall.get('played')), st_source, retained=kept)
        for key,label in (('setsWon','Sets Won'),('setsLost','Sets Lost'),('played','Recent Form')):
            mark(f'{label} {side}', bool(rec.get('played') and valid_num(rec.get(key))), 'Verified archive', retained=True)
        mark(f'Win Percentage {side}', bool((valid_num(w) and valid_num(l) and w+l>0) or rec.get('played') or prior),
             st_source if valid_num(w) else 'Verified archive', retained=kept or not valid_num(w))
        valid_price = len(prices)==2 and AUDIT['numeric'](prices[i]) and prices[i]>1 and source_url(quote.get('source')) and bool(time(quote.get('checkedAt')))
        mark(f'ราคา {side}', valid_price, quote.get('provider'), retained=valid_price)
    sides = quote.get('sides') or []
    mark('Bookmaker', len(sides)==2 and all(AUDIT['named_book'](s.get('bookmaker')) for s in sides), quote.get('provider'), retained=True)
    mark('Price Observation Time', bool(time(quote.get('checkedAt'))), quote.get('provider'), retained=True)
    mark('Price Source', source_url(quote.get('source')), quote.get('provider'), retained=True)
    reason = AUDIT['fresh_pair_reason'](row, now) if row.get('status') in LIVE else None
    mark('Fresh verified price A/B', reason is None, quote.get('provider'), applicable=row.get('status') in LIVE,
         issue='STALE' if reason in ('expired_quote','historical_quote') else 'REVIEW_REQUIRED' if reason not in ('no_selected_quote',None) else None)
    mark('Primary Source', source_url(row.get('source')) and present(source), source)
    mark('Secondary Source', any(source_url(s.get('source')) for s in (row.get('alsoReportedBy') or [])), 'Cross-source evidence')
    mark('Last Updated', checked and checked<=now, source)
    mark('Source Conflict Status', not conflict, source, issue='CONFLICT')
    mark('Verification Status', bool(team_id(row.get('aId')) and team_id(row.get('bId')) and clock and not conflict), source,
         issue='CONFLICT' if conflict else 'REVIEW_REQUIRED')
    return report


def summarize(before, after):
    result = []
    fields = dict.fromkeys(label for r in [*before.values(),*after.values()] for label in r)
    for label in fields:
        old = Counter(r[label][0] for r in before.values())
        new = Counter(r[label][0] for r in after.values())
        sources = Counter(r[label][1] for r in after.values() if r[label][0] in STATS)
        previous, current = (sum(c[key] for key in STATS) for c in (old,new))
        base, total = len(before)-old[NA],len(after)-new[NA]
        gains = sum(r[label][0] in STATS and (key not in before or before[key][label][0] not in STATS) for key,r in after.items())
        a,b = (round(n*100/d,4) if d else None for n,d in [(previous,base),(current,total)])
        result.append(dict(column=label, priorApplicable=base, applicable=total, previousVerified=previous,
                           newlyRecovered=gains, currentVerified=current, missing=total-current,
                           missingFields=new['MISSING'], conflicting=new['CONFLICT'], stale=new['STALE'], review=new['REVIEW_REQUIRED'],
                           retained=new['RETAINED'], notApplicable=new[NA], beforePercent=a, afterPercent=b,
                           improvementPp=round(b-a,4) if a is not None and b is not None else None,
                           dataSource=' | '.join(sorted(sources)), blocker='; '.join(f'{k}={new[k]}' for k in ('MISSING','CONFLICT','STALE','REVIEW_REQUIRED') if new[k])))
    return result


def compare(before, after, form, now):
    groups = defaultdict(lambda: [dict(),dict()])
    rows = []
    for i, doc in enumerate((before,after)):
        if doc.get('sport')!='volleyball' or doc.get('date')!=before.get('date'):
            raise ValueError('Expected comparable volleyball daily boards')
        data = {}
        for row in doc['matches']:
            key = row['id']
            if key in data:
                raise ValueError(f'Duplicate match ID {key} in input')
            result = coverage_row(row,form.get('matches', {}).get(key),now)
            data[key] = result
            for name in ('country','competition','gender','discipline','provider','date'):
                groups[(name,str(row.get(name) or 'Unknown'))][i][key] = result
        rows.append(data)
    return {'date':before['date'], 'checkedAt':now.isoformat(), 'beforeFixtures':len(rows[0]), 'afterFixtures':len(rows[1]),
            'removedFromActiveBoard':sorted(rows[0].keys()-rows[1].keys()), 'columns':summarize(*rows),
            'groups':[{'group':k,'value':v,'beforeFixtures':len(b),'afterFixtures':len(a),'columns':summarize(b,a)}
                      for (k,v),(b,a) in sorted(groups.items())]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('before','after','form','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--now',type=time,required=True)
    args=p.parse_args()
    if args.now is None:
        p.error('--now requires a timestamp with timezone')
    report=compare(read(args.before),read(args.after),read(args.form),args.now)
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'coverage.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    def save_csv(filename, rows):
        with (args.out/filename).open('w',encoding='utf-8-sig',newline='') as handle:
            writer=csv.DictWriter(handle,fieldnames=list(rows[0]))
            writer.writeheader()
            for row in rows:
                writer.writerow({k:"'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for k,v in row.items()})
    save_csv('coverage.csv', report['columns'])
    groups = [dict(group=g['group'], value=g['value'], **row) for g in report['groups'] for row in g['columns']]
    if groups:
        save_csv('coverage-by-group.csv', groups)


if __name__=='__main__':
    main()
