"""Validate, pace and persist the quota-bounded LiveTennisAPI supplement."""
from collections import Counter
import datetime as dt
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo('Asia/Bangkok')
ORIGIN = 'https://rallybook-sports.pirat038038.workers.dev'
PREFIX = 'live-tennis-daily/tennis/'
MAX_OUTLOOK_DAYS = 90
# The runner wakes every 20 minutes. Leave one slot of headroom instead
# of deferring a 47-minute-old snapshot to a 67-minute-old refresh.
COLLECT_AFTER = dt.timedelta(minutes=38)
STATUSES = {'scheduled', 'live', 'completed', 'cancelled', 'postponed', 'retired', 'walkover', 'unconfirmed'}


ROUND_MAIN={'F','SF','QF','R16','R32','R64','R128','RR','BR','ER'}


def valid_round(row):
    q=row.get('isQualifying')
    label=row.get('roundLabel')
    code=row.get('roundCode')
    return (('isQualifying' not in row or type(q) is bool) and
            ('roundLabel' not in row or (q is True and isinstance(label,str) and
             0<len(label.strip())<=80 and not re.search(r'[\x00-\x1f\x7f]',label))) and
            ('roundCode' not in row or (q is False and isinstance(code,str) and code in ROUND_MAIN)))


def clock(value):
    parsed = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Explicit source timezone required')
    return parsed


def valid_live_snapshot(row, stamp):
    if 'liveSnapshot' not in row:return True
    score=row['liveSnapshot']
    if row.get('status')!='live' or not isinstance(score,dict) or set(score)!={'at','observedAt','sets','games'}:return False
    try: at, observed=clock(score['at']),clock(score['observedAt'])
    except (ValueError,TypeError,AttributeError):return False
    def numbers(values, maximum):
        return isinstance(values,list) and all(type(n) is int and 0<=n<=maximum for n in values)
    sets,games=score['sets'],score['games']
    return (at>=clock(row['start']) and dt.timedelta(0)<=observed-stamp<=dt.timedelta(minutes=10) and
            dt.timedelta(0)<=observed-at<=dt.timedelta(seconds=120) and
            numbers(sets,3) and len(sets)==2 and isinstance(games,list) and len(games)==2 and
            all(numbers(side,99) and 1<=len(side)<=5 for side in games) and len(games[0])==len(games[1]))


def valid_final_result(row, stamp):
    if 'finalResult' not in row:return True
    result=row['finalResult']
    if row.get('status')!='completed' or 'liveSnapshot' in row or not isinstance(result,dict) or set(result)!={'winnerSide','sets','games','observedAt','version','binding'}:return False
    w,v,b=result['winnerSide'],result['version'],result['binding']
    if type(w) is not int or w not in (1,2) or type(v) is not int or v<1 or not isinstance(b,str) or not re.fullmatch(r'[0-9a-f]{64}',b):return False
    try: seen=clock(result['observedAt'])
    except (ValueError,TypeError,AttributeError):return False
    if not clock(row['start'])<=seen<=stamp+dt.timedelta(minutes=10):return False
    sets,games=result['sets'],result['games']
    if (not isinstance(sets,list) or len(sets)!=2 or not all(type(n) is int and 0<=n<=3 for n in sets) or
            sets[w-1] not in (2,3) or sets[w-1]<=sets[2-w]):return False
    if (not isinstance(games,list) or len(games)!=2 or not all(isinstance(g,list) and 2<=len(g)<=5 and
            all(type(n) is int and 0<=n<=99 for n in g) for g in games) or len(games[0])!=len(games[1])):return False
    played=list(zip(*games))
    return all(a!=b for a,b in played) and sets==[sum(a>b for a,b in played),sum(b>a for a,b in played)]


def valid_match_fields(row,stamp):
    if 'matchFields' not in row:return True
    f=row['matchFields']
    if (not isinstance(f,dict) or set(f)-{'draw','binding','observedAt','surface','indoor','tier','ranks'} or
        f.get('draw') not in ('singles','doubles') or not re.fullmatch(r'[0-9a-f]{64}',str(f.get('binding',''))) or
        not re.fullmatch(r'lta-tennis-[1-9][0-9]*',str(row.get('id',''))) or row.get('start') is None):
        return False
    seen=clock(f['observedAt'])
    if not dt.timedelta(days=-7)<=seen-stamp<=dt.timedelta(minutes=10):return False
    if ('surface' in f and f['surface'] not in ('hard','clay','grass') or
        'indoor' in f and type(f['indoor']) is not bool or
        'tier' in f and (not isinstance(f['tier'],str) or not re.fullmatch(r'[a-z0-9_]{1,30}',f['tier']))):
        return False
    if 'ranks' in f:
        if f['draw']!='singles' or not isinstance(f['ranks'],list) or len(f['ranks'])!=2:return False
        for rank in f['ranks']:
            if rank is None:continue
            if (not isinstance(rank,dict) or set(rank)!={'rank','checkedAt'} or type(rank['rank']) is not int or
                not 1<=rank['rank']<=10000 or not dt.timedelta(0)<=seen-clock(rank['checkedAt'])<=dt.timedelta(days=7)):
                return False
    return True


def retain_observation(row):
    saved=dict(row,retained=True)
    if saved['status'] in ('live','scheduled'):
        saved['status']='unconfirmed'
        saved.pop('liveSnapshot',None)
    return saved


FORWARD_FIELDS = {'id','date','start','time','a','b','competition','provider','gender','surface',
                  'status','checkedAt','isQualifying','roundLabel','roundCode','contestKind','matchFields'}
MOVE_FIELDS = {'originalStart','originalStartCheckedAt'}
STOPPED = {'cancelled','postponed'}
INVALID = (ValueError,KeyError,TypeError,AttributeError,OSError,EOFError,OverflowError)


def validate(raw, day):
    return validate_document(json.loads(gzip.decompress(raw)), day)


def validate_document(doc, day):
    if doc.get('schema') != 1 or doc.get('date') != day or doc.get('provider') != 'LiveTennisAPI' or doc.get('sport') != 'tennis':
        raise ValueError('Invalid LiveTennisAPI source identity')
    stamp = clock(doc['checkedAt'])
    scope = doc['scope']
    target = dt.date.fromisoformat(day)
    offset=(target-stamp.astimezone(TZ).date()).days
    if (not 0<=offset<=MAX_OUTLOOK_DAYS or scope.get('endpoint') != '/fixtures'
            or scope.get('offset') != 0 or scope.get('limit') != 200):
        raise ValueError('Invalid source day or API scope')
    rows = doc['matches']
    returned = scope.get('rowsReturned')
    retained = scope.get('retainedRowsByDate',{}).get(day,0)
    if (type(retained) is not int or not isinstance(rows,list) or not 0<=retained<len(rows)
            or retained!=sum(r.get('retained') is True for r in rows)):
        raise ValueError('Invalid retained row count')
    supplemental = scope.get('matchRowsByDate',{}).get(day,0)
    if (type(supplemental) is not int or not 0<=supplemental<=401 or not isinstance(rows,list)
            or supplemental!=sum('matchEndpoint' in r and not r.get('retained') for r in rows)):
        raise ValueError('Invalid match source count')
    pages=scope.get('pagesRead',1)  # Legacy observations did not record this field.
    overlap=scope.get('overlapRowsSkipped',0)
    if (type(pages) is not int or pages not in (1,2) or type(overlap) is not int or
            not 0<=overlap<=(200 if pages==2 else 0) or
            (pages==2 and (type(returned) is not int or returned<=200 or scope.get('continuation')!='observed')) or
            not isinstance(rows,list) or type(returned) is not int or not rows or not 0<=len(rows)-supplemental-retained<=returned-overlap<=pages*200 or returned>pages*200):
        raise ValueError('Invalid or empty source rows')
    seen = set()
    for row in rows:
        if 'contestKind' in row and (row['contestKind']!='team' or 'matchFields' in row):
            raise ValueError('Invalid team competition evidence')
        seen_at=clock(row['checkedAt'])
        if offset>1:
            active='unconfirmed' if row.get('retained') else 'scheduled'
            if (not row.get('start') or row.get('status') not in STOPPED|{active}
                    or set(row)-FORWARD_FIELDS-MOVE_FIELDS-{'retained'}
                    or ('matchFields' in row and (row.get('status')!=active or
                        (target-seen_at.astimezone(TZ).date()).days>7))):
                raise ValueError('Invalid forward fixture or supplement')
        if MOVE_FIELDS & row.keys():
            if (clock(row['originalStart']).astimezone(TZ).date()!=target or
                    clock(row['originalStartCheckedAt'])>=seen_at):
                raise ValueError('Invalid original schedule evidence')
        if 'retained' in row and row['retained'] is not True:
            raise ValueError('Invalid retained evidence flag')
        if row.get('retained') is True:
            if seen_at>=stamp or row.get('status') in ('scheduled','live'):
                raise ValueError('Retained observations cannot be live or fresh')
        elif seen_at!=stamp:
            raise ValueError('Mismatched clock')
        mid = row.get('id', '')
        provisional=isinstance(mid,str) and re.fullmatch(r'lta-tennis-fixture-[1-9][0-9]*',mid)
        date_only=row.get('dateBasis')=='provider_event_date'
        start=clock(row['start']).astimezone(TZ) if row.get('start') is not None else None
        timing_ok=(row.get('start') is None and row.get('time') is None and
                   row.get('status') not in ('scheduled','live') and not {'liveSnapshot','finalResult'} & row.keys()) if date_only else (
                   'dateBasis' not in row and start is not None and start.date().isoformat()==day and
                   row.get('time')==start.strftime('%H:%M'))
        if (not re.fullmatch(r'lta-tennis-(?:fixture-)?[1-9][0-9]*', mid) or mid in seen or row.get('date') != day
                or row.get('provider') != doc['provider']
                or row.get('status') not in STATUSES or not valid_round(row) or not timing_ok
                or (provisional and (row.get('status') in ('live','completed') or {'liveSnapshot','finalResult'} & row.keys()))
                or any(not isinstance(row.get(k), str) or not row[k].strip() for k in ('a', 'b', 'competition'))
                or (row['status'] == 'scheduled' and start <= stamp)
                or {'prices', 'score', 'winner'} & row.keys() or not valid_live_snapshot(row,seen_at) or not valid_final_result(row,seen_at) or not valid_match_fields(row,seen_at)):
            raise ValueError('Invalid fixture evidence')
        if 'unclassifiedBinding' in row:
            if (row.get('gender')!='' or row.get('matchFields') or provisional or
                    row.get('matchEndpoint') not in ('upcoming','live','detail') or
                    (row.get('matchEndpoint')=='detail' and not row.get('settlementPending')) or
                    not re.fullmatch('[a-f0-9]{64}',str(row['unclassifiedBinding']))):
                raise ValueError('Invalid unclassified native match')
        if row.get('settlementPending') and (row['status']!='completed' or 'finalResult' in row
                                             or row.get('matchEndpoint')!='detail'):
            raise ValueError('Invalid unsettled result')
        if 'matchEndpoint' in row and not row.get('retained'):
            expected={'upcoming':'scheduled','live':'live','detail':row.get('status')}
            if (row['matchEndpoint'] not in expected or expected[row['matchEndpoint']]!=row['status']
                    or row['status'] not in ('scheduled','live','completed')
                    or not (row.get('matchFields') or row.get('unclassifiedBinding'))
                    or row['status']=='completed' and not row.get('settlementPending') and (
                        not row.get('finalResult') or row['finalResult']['binding']!=row['matchFields']['binding'])
                    or row['status']=='live' and not row.get('liveSnapshot')):
                raise ValueError('Invalid native match evidence')
        seen.add(mid)
    return doc


def decision(raw, day, now):
    if raw is None:
        return 'collect'
    doc = validate(raw, day)
    stamp = clock(doc['checkedAt'])
    age = now - stamp
    if age < dt.timedelta():
        raise ValueError('Saved observation is in the future')
    return 'reuse' if stamp.astimezone(TZ).date().isoformat()==day and age < COLLECT_AFTER else 'collect'


def git(*args, check=True):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, check=check)


def outputs(**fields):
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as handle:
        for k, v in fields.items():
            print(f'{k}={v}', file=handle)


def public_matches(path, raw):
    try:
        req = urllib.request.Request(f'{ORIGIN}/api/data/{path}',
                                     headers={'Cache-Control': 'no-cache', 'Accept-Encoding': 'identity',
                                              'User-Agent': 'Rallybook-Release-Check/1'})
        with urllib.request.urlopen(req, timeout=12) as resp:
            return resp.url.startswith(ORIGIN + '/api/data/') and hashlib.sha256(resp.read(1000000)).digest() == hashlib.sha256(raw).digest()
    except (OSError, TimeoutError):
        return False


def verified_changes(pairs, now):
    changed, boards = {}, []
    for day, old, raw in pairs:
        if raw is None:
            raw = old
        if raw is None:
            continue
        doc = validate(raw, day)
        boards.append({r['id'] for r in doc['matches']})
        if raw == old:
            continue
        stamp = clock(doc['checkedAt'])
        if stamp.astimezone(TZ).date() != now.astimezone(TZ).date() or not dt.timedelta() <= now - stamp < dt.timedelta(minutes=50):
            raise ValueError('New observation outside allowed publication window')
        if old and stamp <= clock(validate(old, day)['checkedAt']):
            raise ValueError('Refusing to roll back source timestamp')
        if any(doc['checkedAt'] != prior['checkedAt'] or doc['scope'] != prior['scope'] for prior in changed.values()):
            raise ValueError('Today and tomorrow must come from one API observation')
        previous={r['id']:r for r in validate(old,day)['matches']} if old else {}
        for row in doc['matches']:
            if row.get('retained') and (row['id'] not in previous or row!=retain_observation(previous[row['id']])):
                raise ValueError('Retained row differs from committed evidence')
            if MOVE_FIELDS & row.keys() and not row.get('retained'):
                prior=previous.get(row['id'])
                candidate={k:v for k,v in row.items() if k not in MOVE_FIELDS}
                if not prior or not prior.get('start') or not row.get('start') or forward_update(candidate,prior)!=row:
                    raise ValueError('Unverified original schedule')
        changed[day] = doc
    if sum(map(len,boards))!=len(set().union(*boards)):
        raise ValueError('Conflicting fixture IDs across Bangkok dates')
    return changed


def pack_snapshot(doc):
    return gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)


def contest_key(row):
    # An exclusion key only. Never join records by names or reverse the sides.
    normal=lambda name: ' '.join(row[name].casefold().split())
    return normal('competition'),frozenset((normal('a'),normal('b')))


def forward_update(row, previous):
    """Only the worker can introduce retention and schedule history fields."""
    if previous is None:
        if row['status'] in STOPPED and row['id'].startswith('lta-tennis-fixture-'):
            return None
        return row
    if any(row.get(k)!=previous.get(k) for k in ('a','b','gender','competition','contestKind')):
        return None
    if any(k in previous and k in row and row[k]!=previous[k] for k in ('isQualifying','roundCode','roundLabel')):
        return None
    if previous['status'] in STOPPED and row['status']!=previous['status']:
        return None
    moved=clock(row['start'])!=clock(previous['start'])
    if moved and row['status'] in STOPPED:
        return None
    if 'matchFields' in previous and 'matchFields' in row:
        # The native binding includes ordered player IDs, draw and start.
        old,new=previous['matchFields'],row['matchFields']
        # A changed digest alone cannot distinguish a move from changed IDs.
        if moved or old['draw']!=new['draw'] or old['binding']!=new['binding']:
            return None
        if clock(new['observedAt'])<clock(old['observedAt']):
            return None
    if moved or 'originalStart' in previous:
        # Separate from firstStart which is used to associate old price offers.
        return dict(row,originalStart=previous.get('originalStart',previous['start']),
                    originalStartCheckedAt=previous.get('originalStartCheckedAt',previous['checkedAt']))
    return row


def safe_outlook(pairs, extra, now):
    changed=verified_changes(pairs,now)
    if not changed:return changed
    source=next(iter(changed.values()))
    known={r['id'] for day,old,new in pairs for raw in (old,new) if raw
           for r in validate(raw,day)['matches']}
    pending={}
    seen=Counter()
    for day,old,new in extra:
        try:
            prior=validate(old,day) if old else None
            before={r['id']:r for r in prior['matches']} if prior else {}
            known.update(before)
            if not new or old==new:continue
            doc=json.loads(gzip.decompress(new))
            if (doc['checkedAt']!=source['checkedAt'] or doc['scope']!=source['scope']
                    or prior and clock(prior['checkedAt'])>=clock(doc['checkedAt'])
                    or not 2<=(dt.date.fromisoformat(day)-now.astimezone(TZ).date()).days<=MAX_OUTLOOK_DAYS
                    or not isinstance(doc['matches'],list) or len(doc['matches'])>doc['scope']['rowsReturned']):
                raise ValueError('Unverified forward batch')
            pending[day]=(old,doc,before)
            seen.update(r['id'] for r in doc['matches'] if isinstance(r,dict) and isinstance(r.get('id'),str))
        except INVALID:
            print('::warning::Retained prior schedule after failed future validation',day)
    for day,(old,doc,before) in pending.items():
        accepted={}
        candidates=[]
        for row in doc['matches']:
            try:
                if not isinstance(row,dict) or set(row)-FORWARD_FIELDS:continue
                validate_document(dict(doc,matches=[row]),day)
                key=contest_key(row)
                if len(key[1])!=2 or row['competition']=='ยังไม่ระบุรายการ':continue
                candidates.append((key,row))
            except INVALID:
                continue
        # Reject ambiguous IDs on all affected dates independently of input order.
        counts=Counter(key for key,_ in candidates)
        prior_keys={contest_key(r) for r in before.values()}
        for key,row in candidates:
            mid=row['id']
            if (seen[mid]!=1 or counts[key]!=1 or
                    mid not in before and (mid in known or key in prior_keys)):
                continue
            updated=forward_update(row,before.get(mid))
            if updated:accepted[mid]=updated
        rejected=len(doc['matches'])-len(accepted)
        if rejected:print('::warning::Quarantined forward observations',day,rejected)
        if not accepted:continue  # Never advance the day clock on retained evidence alone.
        saved=[retain_observation(r) for mid,r in before.items() if mid not in accepted]
        scope=dict(doc['scope'])
        if saved:
            scope['retainedRowsByDate']={**scope.get('retainedRowsByDate',{}),day:len(saved)}
        rows=sorted([*accepted.values(),*saved],key=lambda r:(r['time'],r['competition'],r['a'],r['id']))
        merged=dict(doc,scope=scope,matches=rows)
        try:
            changed[day]=verified_changes([(day,old,pack_snapshot(merged))],now)[day]
        except INVALID:
            print('::warning::Retained prior schedule after failed future reconciliation',day)
    return changed


def persist_outlook(folder,extra,changed):
    """Replace raw candidate files with exactly the boards authorized for staging."""
    for day,old,new in extra:
        if old==new:continue
        if day in changed:
            raw=pack_snapshot(changed[day])
            if validate(raw,day)!=changed[day]:raise ValueError('Snapshot round-trip failed')
        elif old is not None:
            # A rejected tracked file left dirty blocks push-verified-main.py,
            # including the otherwise valid boards for today and tomorrow.
            raw=old
        else:
            continue  # No prior file. An untracked rejection is never staged.
        path=folder/(day+'.json.gz')
        if path.read_bytes()!=new:
            raise RuntimeError('Forward schedule changed during verification')
        if raw==new:continue
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
            tmp.write(raw)
        try:
            os.replace(tmp.name,path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def checked_no_daily_rows(report,day,now):
    """A complete source check outside both dates cannot refresh a saved match."""
    try:
        stamp=clock(report['dailyCheckedAt'])
        scope=report['dailyScope']
        audit=report['matchRecovery']
        fixtures=report['endpoints'][0]
        tomorrow=(dt.date.fromisoformat(day)+dt.timedelta(days=1)).isoformat()
        return (report['mode']=='hourly_daily_projection' and report['status']=='observed'
                and report['dailyDate']==day and report['dailyNextDate']==tomorrow
                and report['dailyMatches']==[] and report['dailyNextMatches']==[]
                and dt.timedelta(0)<=now-stamp<dt.timedelta(minutes=50)
                and scope['hasMore'] is False and scope['continuation']=='not_needed'
                and fixtures['family']=='fixtures' and fixtures['rejectedRows']==0
                and not any(fixtures['byBangkokDate'].get(d) for d in (day,tomorrow,'unknown_local_date'))
                and audit['state']=='checked' and audit['pending']==0
                and all(audit[s]['rows']==0 and audit[s]['hasMore'] is False for s in ('live','upcoming')))
    except (ValueError,TypeError,AttributeError,KeyError,IndexError):
        return False


def run(mode):
    if os.environ.get('GITHUB_REPOSITORY') != 'pirat038038-BOAT/rallybook' or os.environ.get('GITHUB_REF') != 'refs/heads/main':
        raise SystemExit('Authorized main runner only')
    now = dt.datetime.now(TZ)
    day = os.environ.get('SIDECAR_DAY') if mode == '--persist' else now.date().isoformat()
    if not isinstance(day, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
        raise ValueError('Invalid Bangkok day')
    if day != now.date().isoformat():
        raise SystemExit('Bangkok day changed during collection; retain previous snapshot')
    public = PREFIX + day + '.json.gz'
    relative = 'dist/' + public
    pathname = ROOT / relative
    def committed(path):
        current = git('show', 'HEAD:' + path, check=False)
        return current.stdout if current.returncode == 0 else None
    old = committed(relative)
    tomorrow = (now.date()+dt.timedelta(days=1)).isoformat()
    next_public = PREFIX + tomorrow + '.json.gz'
    next_relative = 'dist/' + next_public
    next_old = committed(next_relative)
    if mode == '--plan':
        action = decision(old, day, now)
        # When only tomorrow had fixtures, use its collection clock for
        # cadence without labelling today's schedule empty or verified.
        if action == 'collect' and next_old:
            next_stamp = clock(validate(next_old, tomorrow)['checkedAt'])
            if (next_stamp.astimezone(TZ).date() == now.date() and
                    dt.timedelta() <= now-next_stamp < COLLECT_AFTER and
                    (not old or next_stamp > clock(validate(old, day)['checkedAt']))):
                outputs(day=tomorrow,collect='false')
                if not public_matches(next_public, next_old):
                    outputs(commit=git('rev-parse', 'HEAD').stdout.decode().strip())
                return
        outputs(day=day, collect=str(action == 'collect').lower())
        if action == 'reuse' and (not public_matches(public, old) or
                                  (next_old is not None and not public_matches(next_public, next_old))):
            outputs(commit=git('rev-parse', 'HEAD').stdout.decode().strip())
        print('LiveTennisAPI Workers cadence:', action, day)
        return
    future = ROOT / next_relative
    extras=[]
    for offset in range(2,MAX_OUTLOOK_DAYS+1):
        date=(now.date()+dt.timedelta(days=offset)).isoformat()
        rel='dist/'+PREFIX+date+'.json.gz'
        if (ROOT/rel).is_file():
            extras.append((date,committed(rel),(ROOT/rel).read_bytes()))
    changed = safe_outlook([(day,old,pathname.read_bytes() if pathname.is_file() else None),
                            (tomorrow,next_old,future.read_bytes() if future.is_file() else None)],extras,now)
    if not changed:
        receipt=ROOT/'live-tennis-private-output'/'summary.json'
        if receipt.is_file() and checked_no_daily_rows(json.loads(receipt.read_bytes()),day,now):
            print('::notice::Verified requests returned no matches for either target date; prior data and clock retained')
            return
        raise SystemExit('No new verified non-empty supplement; keep last published data')
    to_stage = ['dist/' + PREFIX + date + '.json.gz' for date in changed]
    persist_outlook(ROOT/'dist'/PREFIX,extras,changed)
    git('add', '--', *to_stage)
    for date,path in zip(changed,to_stage):
        if validate(git('show',':'+path).stdout,date)!=changed[date]:
            raise RuntimeError('Staged tennis data differs from validated board')
    staged = git('diff', '--cached', '--name-only').stdout.decode().splitlines()
    if sorted(staged) != sorted(to_stage):
        raise RuntimeError('Commit must affect only the LiveTennisAPI sidecar')
    git('commit', '-m', f'Publish LiveTennisAPI Tennis Daily supplement for {day}')
    subprocess.run([sys.executable, str(ROOT / 'scripts/push-verified-main.py')], cwd=ROOT, check=True)
    outputs(commit=git('rev-parse', 'HEAD').stdout.decode().strip(), day=next(iter(changed)))
    print(json.dumps({date:dict(checkedAt=doc['checkedAt'], matches=len(doc['matches']), scope=doc['scope'])
                      for date,doc in changed.items()}))


def self_test():
    day = '2026-12-17'
    row = {'id':'lta-tennis-1','date':day,'provider':'LiveTennisAPI','checkedAt':day+'T06:00:00Z',
           'status':'cancelled','start':day+'T06:05:00Z','time':'13:05','a':'A','b':'B','competition':'Example'}
    doc = {'schema':1,'date':day,'provider':'LiveTennisAPI','sport':'tennis','checkedAt':row['checkedAt'],
           'scope':{'endpoint':'/fixtures','rowsReturned':200,'offset':0,'limit':200},'matches':[row]}
    pack = lambda d: gzip.compress(json.dumps(d).encode())
    t = clock(doc['checkedAt'])
    tomorrow='2026-12-18'
    future=pack({**doc,'date':tomorrow,'matches':[{**row,'date':tomorrow,'start':tomorrow+'T06:05:00Z','status':'scheduled'}]})
    assert list(verified_changes([(day,None,None),(tomorrow,None,future)],t))==[tomorrow]
    try: verified_changes([(day,pack(doc),None),(tomorrow,None,future)],t)
    except ValueError as exc: assert 'Conflicting fixture IDs' in str(exc)
    else: raise AssertionError('duplicate across retained day')
    later='2026-12-20'
    future_row=dict(row,id='lta-tennis-29',date=later,start=later+'T06:05:00Z',status='scheduled')
    def forward(**kw):return pack(dict(doc,date=later,matches=[dict(future_row,**kw)]))
    main=[(day,None,pack(doc))]
    assert list(safe_outlook(main,[(later,None,forward())],t))==[day,later]
    for offset in (31,60,90,91):
        target=(dt.date.fromisoformat(day)+dt.timedelta(days=offset)).isoformat()
        team=dict(future_row,date=target,start=target+'T06:05:00Z',contestKind='team',id='lta-tennis-fixture-20')
        raw=pack(dict(doc,date=target,matches=[team]))
        assert (target in safe_outlook(main,[(target,None,raw)],t))==(offset<=90)
    for patch in [dict(status='live'),dict(contestKind='singles'),dict(id=row['id']),dict(time='01:15')]:
        assert list(safe_outlook(main,[(later,None,forward(**patch))],t))==[day]
    # A bad update cannot withdraw the other fixtures from the same Thai day.
    before=(t-dt.timedelta(hours=2)).isoformat()
    def event(n,**kw):
        base=dict(future_row,id=f'lta-tennis-{n}',a=f'A{n}',b=f'B{n}',gender='women')
        return dict(base,**kw)
    old_rows=[event(n,checkedAt=before) for n in range(31,39)]
    old_board=pack(dict(doc,date=later,checkedAt=before,matches=old_rows))
    def slate(*rows):return pack(dict(doc,date=later,matches=list(rows)))
    def recover(*rows):
        return safe_outlook(main,[(later,old_board,slate(*rows))],t).get(later)
    assert not recover(event(31,gender='men'))
    updated=recover(event(31,start=later+'T09:00:00Z',time='16:00'),
                    event(32,a='B32',b='A32'),event(33,competition='Another Cup'),
                    event(34,status='cancelled'),event(35,status='postponed'),
                    event(36),event(36),event(37),event(39),event(40,time='11:30'),
                    event(41,prices=[1.25,1.25]),event(42,status='cancelled'),
                    event(43,originalStart=later+'T02:00:00Z'),event(44,a='B38',b='A38'),
                    event(45,a='A46',b='B46'),event(46),event(47,status='postponed',id='lta-tennis-fixture-47'))
    by_id={r['id']:r for r in updated['matches']}
    assert set(by_id)=={event(n)['id'] for n in [*range(31,40),42]}
    moved=by_id[event(31)['id']]
    assert moved['originalStart']==future_row['start'] and moved['originalStartCheckedAt']==before
    assert moved['time']=='16:00' and 'firstStart' not in moved and 'prices' not in moved
    assert by_id[event(34)['id']]['status']=='cancelled' and by_id[event(35)['id']]['status']=='postponed'
    assert updated['scope']['retainedRowsByDate']=={later:4}
    for n in (32,33,36,38):
        assert by_id[event(n)['id']]==retain_observation(event(n,checkedAt=before))
    assert by_id[event(37)['id']]==event(37)
    assert by_id[event(39)['id']]==event(39)
    with tempfile.TemporaryDirectory() as folder:
        target=Path(folder)/(later+'.json.gz')
        bad=slate(event(32,a='wrong'))
        target.write_bytes(bad)
        persist_outlook(Path(folder),[(later,old_board,bad)],{})
        assert target.read_bytes()==old_board
        target.write_bytes(bad)
        persist_outlook(Path(folder),[(later,old_board,bad)],{later:updated})
        assert validate(target.read_bytes(),later)==updated
    # Preserve first evidence across multiple changes; don't revive cancellations.
    tick=(t+dt.timedelta(minutes=30)).isoformat()
    def ticked(*rows):
        return pack(dict(doc,date=rows[0]['date'],checkedAt=tick,matches=[dict(r,checkedAt=tick) for r in rows]))
    again=safe_outlook([(day,pack(doc),ticked(row))],
                       [(later,pack(updated),ticked(event(31,start=later+'T10:00:00Z',time='17:00'),event(34)))],
                       clock(tick))[later]
    again_rows={r['id']:r for r in again['matches']}
    assert again_rows[event(31)['id']]['originalStart']==moved['originalStart']
    assert again_rows[event(34)['id']]['status']=='cancelled' and again_rows[event(34)['id']]['retained']
    # Reject a second date for the same provider ID in either order.
    other='2026-12-21'
    crossing=pack(dict(doc,date=other,matches=[event(39,date=other,start=other+'T06:05:00Z')]))
    proposals=[(later,None,slate(event(39),event(48))),(other,None,crossing)]
    for order in (proposals,proposals[::-1]):
        merged=safe_outlook(main,order,t)
        assert other not in merged and merged[later]['matches']==[event(48)]
    # Only the existing /fixtures match ID can carry verified upcoming fields.
    proof=dict(draw='singles',observedAt=row['checkedAt'],binding='a'*64)
    previous=event(39,matchFields=proof)
    assert forward_update(event(39,matchFields=dict(proof,binding='b'*64)),previous) is None
    assert forward_update(event(39,matchFields=proof,start=later+'T06:30:00Z',time='13:30'),previous) is None
    assert forward_update(event(39,matchFields=dict(proof,binding='b'*64),
                                start=later+'T06:30:00Z',time='13:30'),previous) is None
    ranked=recover(event(39,matchFields=proof),event(40,matchFields=proof,contestKind='team'),
                   event(41,matchFields=proof,status='cancelled'),event(42,matchFields=proof,id='lta-tennis-fixture-42'))
    assert [r['id'] for r in ranked['matches'] if not r.get('retained')]==[event(39)['id']]
    print('PASS forward reconciliation, retention, rescheduling, conflicts, timed cancellations and snapshot write')
    dated={**row,'id':'lta-tennis-fixture-1','start':None,'time':None,'status':'unconfirmed','dateBasis':'provider_event_date'}
    assert valid_match_fields(dated,clock(row['checkedAt']))
    assert not valid_match_fields({**dated,'matchFields':{'draw':'singles','binding':'a'*64,'observedAt':row['checkedAt']}},clock(row['checkedAt']))
    assert validate(pack({**doc,'matches':[dated]}),day)['matches'][0]['time'] is None
    assert decision(None,day,t)=='collect'
    assert decision(pack(doc),day,t+dt.timedelta(minutes=37,seconds=59))=='reuse'
    assert decision(pack(doc),day,t+dt.timedelta(minutes=38))=='collect'
    assert decision(pack(doc),day,t+dt.timedelta(minutes=47))=='collect'
    extended={**doc,'scope':{**doc['scope'],'pagesRead':2,'rowsReturned':201,'overlapRowsSkipped':1,'continuation':'observed'}}
    assert validate(pack(extended),day)['scope']['pagesRead']==2
    snapshot={'at':day+'T05:59:00Z','observedAt':day+'T06:00:10Z','sets':[1,0],'games':[[6,3],[4,4]]}
    live_row={**row,'status':'live','start':day+'T05:05:00Z','time':'12:05','liveSnapshot':snapshot}
    assert validate(pack({**doc,'matches':[live_row]}),day)['matches'][0]['liveSnapshot']==snapshot
    final={'winnerSide':1,'sets':[2,0],'games':[[6,7],[4,5]],'observedAt':day+'T06:00:10Z','version':1,'binding':'a'*64}
    completed={**row,'status':'completed','start':day+'T05:05:00Z','time':'12:05','finalResult':final}
    assert validate(pack({**doc,'matches':[completed]}),day)['matches'][0]['finalResult']==final
    assert not valid_final_result({**completed,'status':'retired'},t)
    assert not valid_final_result({**completed,'finalResult':{**final,'winnerSide':2}},t)
    assert not valid_final_result({**completed,'finalResult':{**final,'observedAt':day+'T06:30:00Z'}},t)
    assert not valid_live_snapshot({**live_row,'status':'completed'},t)
    assert not valid_live_snapshot({**live_row,'liveSnapshot':{**snapshot,'at':day+'T05:55:00Z'}},t)
    assert not valid_live_snapshot({**live_row,'liveSnapshot':{**snapshot,'games':[[6,3],[4]]}},t)
    for bad_scope in ({'pagesRead':3},{'rowsReturned':401},{'continuation':'invalid_page'},{'overlapRowsSkipped':201}):
        try:validate(pack({**extended,'scope':{**extended['scope'],**bad_scope}}),day)
        except ValueError:pass
        else:raise AssertionError('Invalid continuation evidence accepted')
    tomorrow='2026-12-18'
    late='2026-12-17T23:55:00+07:00'
    future_row={**row,'date':tomorrow,'start':tomorrow+'T13:05:00+07:00','checkedAt':late}
    future={**doc,'date':tomorrow,'checkedAt':late,'matches':[future_row]}
    assert validate(pack(future),tomorrow)['date']==tomorrow
    assert decision(pack(future),tomorrow,clock(late)+dt.timedelta(minutes=10))=='collect'
    try:validate(pack({**future,'checkedAt':'2026-12-16T23:55:00+07:00'}),tomorrow)
    except ValueError:pass
    else:raise AssertionError('Distant fixture day accepted')
    assert valid_round({'isQualifying':True,'roundLabel':'Qualifying: final round'})
    assert valid_round({'isQualifying':False,'roundCode':'SF'})
    assert not valid_round({'isQualifying':True,'roundCode':'F'})
    assert not valid_round({'isQualifying':False,'roundCode':'Q1'})
    assert not valid_round({'roundLabel':'Unknown round'})
    for rows in [[], [row,row], [{**row,'status':'mystery'}], [{**row,'prices':[1,2]}], [{**row,'time':'06:05'}]]:
        try: validate(pack({**doc,'matches':rows}),day)
        except ValueError: pass
        else: raise AssertionError('accepted invalid observation')
    fresh=dict(row,id='lta-tennis-2',checkedAt=(t+dt.timedelta(minutes=2)).isoformat())
    saved=retain_observation(row)
    mixed=dict(doc,checkedAt=fresh['checkedAt'],scope=dict(doc['scope'],retainedRowsByDate={day:1}),matches=[fresh,saved])
    assert verified_changes([(day,pack(doc),pack(mixed))],clock(fresh['checkedAt']))
    assert retain_observation(dict(row,status='live',liveSnapshot={}))==dict(saved,status='unconfirmed')
    for patch in (dict(a='Different'),dict(checkedAt=fresh['checkedAt']),dict(status='live'),dict(retained='1')):
        try:verified_changes([(day,pack(doc),pack(dict(mixed,matches=[fresh,dict(saved,**patch)])))],clock(fresh['checkedAt']))
        except ValueError:pass
        else:raise AssertionError('Changed retained evidence accepted')
    extra=dict(row,status='scheduled',matchEndpoint='upcoming',matchFields=dict(draw='singles',
               observedAt=row['checkedAt'],binding='a'*64,ranks=[dict(rank=14,checkedAt=row['checkedAt']),None]))
    scope=dict(doc['scope'],rowsReturned=0,matchRowsByDate={day:1})
    assert validate(pack(dict(doc,scope=scope,matches=[extra])),day)
    for patch in ({'matchEndpoint':'unknown'},{'matchFields':None},{'status':'completed'}):
        try:validate(pack(dict(doc,scope=scope,matches=[dict(extra,**patch)])),day)
        except ValueError:pass
        else:raise AssertionError('Unverified match supplement accepted')
    empty=dict(mode='hourly_daily_projection',status='observed',dailyCheckedAt=row['checkedAt'],
               dailyScope=dict(hasMore=False,continuation='not_needed'),dailyDate=day,dailyNextDate=tomorrow,
               dailyMatches=[],dailyNextMatches=[],endpoints=[dict(family='fixtures',rejectedRows=0,byBangkokDate={})],
               matchRecovery=dict(state='checked',pending=0,live=dict(rows=0,hasMore=False),upcoming=dict(rows=0,hasMore=False)))
    assert checked_no_daily_rows(empty,day,t)
    assert not checked_no_daily_rows(dict(empty,status='failed'),day,t)
    assert not checked_no_daily_rows(dict(empty,dailyMatches=[row]),day,t)
    assert not checked_no_daily_rows(empty,day,t+dt.timedelta(hours=1))
    print('PASS Workers sidecar validator, chronology, retry cadence and evidence boundaries')


if __name__ == '__main__':
    mode, = sys.argv[1:]
    if mode == '--self-test': self_test()
    elif mode in ('--plan','--persist'): run(mode)
    else: raise SystemExit('Unknown mode')
