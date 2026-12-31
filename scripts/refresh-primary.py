"""Hourly Sports Center refresh with isolated collectors and scoped outputs.

Only validated, changed archives are handed to the hourly publisher. No
collector can overwrite the workflow checkout or another provider's inputs.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 18_000_000
TIMEOUT = 110
# A single ESPN reader shares the provider's 401/403/429 stop across leagues.
GROUPS = (
    ('site.api.espn.com', 'center-americas.py', ('AF', 'IH', 'BS')),
    ('scores24.live', 'center-rackets.py', ('TT',)),
    ('www.volleyballworld.com', 'center-rackets.py', ('BV',)),
)


def stamp(value):
    at = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if at.tzinfo is None:
        raise ValueError('Missing timezone')
    return at


def snapshot(raw, sport):
    if not raw or len(raw) > LIMIT:
        raise ValueError('Invalid archive size')
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as src:
        data = src.read(256_000_001)
    if len(data) > 256_000_000:
        raise ValueError('Oversized JSON')
    doc = json.loads(data)
    if doc['sport'] != sport or not isinstance(doc.get('matches'), list) or not doc['matches']:
        raise ValueError('Wrong or empty feed')
    rows = {}
    for row in doc['matches']:
        mid = row['id']
        if not isinstance(mid, str) or not mid.strip() or mid in rows:
            raise ValueError('Missing or duplicate match ID')
        if not all(row.get(k) for k in ('provider', 'competition', 'a', 'b', 'aId', 'bId', 'status', 'start', 'date')):
            raise ValueError('Incomplete fixture')
        rows[mid] = row
    return doc, rows


def validate(sport, before, after):
    doc, rows = snapshot(after, sport)
    checked = stamp(doc['checkedAt'])
    if checked > datetime.now(timezone.utc):
        raise ValueError('Future observation')
    if before is not None:
        prior, old = snapshot(before, sport)
        if checked < stamp(prior['checkedAt']) or not old.keys() <= rows.keys():
            raise ValueError('Stale or incomplete refresh')
        for mid, saved in old.items():
            row = rows[mid]
            if any(row[k] != saved[k] for k in ('provider', 'aId', 'bId')):
                raise ValueError('Fixture identity changed')
            if saved['status'] == 'completed' and (
                    row['status'] != 'completed' or row.get('score') != saved.get('score')):
                raise ValueError('Lost or conflicting final result')
        if (doc.get('lastRun') or {}).get('successful') == 0:
            # Honor Retry-After without publishing other changes from a failed run.
            cooldown = {}
            if doc.get('retryAfter'):
                stamp(doc['retryAfter'])
                cooldown['retryAfter'] = doc['retryAfter']
            if doc.get('providerBackoff'):
                hosts = {k: v for k,v in doc['providerBackoff'].items()
                         if isinstance(v,(float,int)) and v>time.time()}
                if hosts:
                    cooldown['providerBackoff'] = hosts
            if not cooldown:
                return None
            doc = dict(prior, **cooldown)
            return gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(',', ':')).encode(), mtime=0)
    return after


def collect(group, read_committed):
    host, script, sports = group
    policy = ROOT / 'data/sports-source-backoff.json'
    if policy.exists() and json.loads(policy.read_bytes()).get(host, {}).get('retryAfter', 0) > time.time():
        print('Primary feed deferred for provider backoff', host)
        return {}
    assets = {}
    with tempfile.TemporaryDirectory(prefix='rallybook-primary-') as tmp:
        work = Path(tmp)
        (work / 'scripts').mkdir()
        (work / 'dist/center-feeds').mkdir(parents=True)
        shutil.copyfile(ROOT / 'scripts' / script, work / 'scripts' / script)
        if script == 'center-rackets.py':
            for name in ('scores24-sports.py', 'badminton-data-quality.py', 'badminton-title-level.py'):
                shutil.copyfile(ROOT / 'scripts' / name, work / 'scripts' / name)
            if 'TT' in sports:
                for name in ('dist/sports-extra/index.json', 'dist/sports-daily/index.json'):
                    if (ROOT / name).is_file():
                        (work / name).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(ROOT / name, work / name)
        baselines = {}
        inputs = {sport: f'dist/center-feeds/{sport}.json.gz' for sport in sports}
        supplemental = 'TT' in sports
        if supplemental:
            for name in ('center-extra-primary.py', 'refresh-extra-sports.py'):
                shutil.copyfile(ROOT / 'scripts' / name, work / 'scripts' / name)
            for sport in ('AF', 'IH', 'BS'):
                inputs[sport] = f'dist/center-feeds/{sport}-extra.json.gz'
        for sport, path in inputs.items():
            try:
                raw = read_committed(path)
            except FileNotFoundError:
                raw = None
            if raw is not None:
                if supplemental:
                    retry = json.loads(gzip.decompress(raw)).get('retryAfter')
                    if retry and stamp(retry) > datetime.now(timezone.utc):
                        print('Scores24 shared backoff', sport)
                        return {}
                (work / path).write_bytes(raw)
            baselines[sport] = (path, raw)
        command = [sys.executable, 'scripts/' + script, '--refresh']
        if len(sports) == 1:
            command.extend(['--sport', sports[0]])
        subprocess.run(command, cwd=work, timeout=TIMEOUT, check=True, stdin=subprocess.DEVNULL)
        if supplemental:
            # Same host as TT. Run sequentially and reuse the newly recorded
            # Retry-After in this temporary tree before requesting another day.
            try:
                subprocess.run([sys.executable, 'scripts/center-extra-primary.py', '--refresh'],
                               cwd=work, timeout=70, check=True, stdin=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError) as error:
                print(f'::warning::Retaining supplemental Scores24 feeds ({type(error).__name__})')
                baselines = {'TT': baselines['TT']}
        for sport, (path, before) in baselines.items():
            try:
                with (work / path).open('rb') as src:
                    after = src.read(LIMIT + 1)
                if after != before:
                    verified = validate(sport, before, after)
                    if verified and len(verified) <= LIMIT:
                        assets[path] = verified
            except Exception as error:
                print(f'::warning::Retaining {sport} feed after validation failure ({type(error).__name__})')
    return assets


def archives(read_committed):
    # Run these in sequence to avoid simultaneous traffic to the same host.
    merged={}
    now=int(time.time())
    for name in ('season-free','archive-fb','archive-vb','archive-bb','archive-markets','archive-fiba-prices','archive-bonus'):
        try:
            script=ROOT/'scripts'/(name+'.py')
            if not script.exists():continue
            if name in ('archive-bb','archive-fb','archive-fiba-prices'):
                stamp_path='data/season-gaps/'+name+'-checked.json'
                try:last=json.loads(read_committed(stamp_path))['next']
                except FileNotFoundError:last=0
                if now<last:continue
            proposals=runpy.run_path(str(script))['refresh'](lambda path:merged[path] if path in merged else read_committed(path))
            for path,body in proposals.items():
                if (not path.startswith('data/season-gaps/') or '/' in path[len('data/season-gaps/'):]
                        or not isinstance(body,bytes) or len(body)>18_000_000):raise ValueError('invalid archive')
            merged.update(proposals)
            if name in ('archive-bb','archive-fb','archive-fiba-prices'):
                seconds=86400*(7 if name=='archive-fb' else 1)
                merged[stamp_path]=json.dumps({'next':now+seconds}).encode()
        except Exception as exc:print('::warning::Keeping previous files for',name,type(exc).__name__)
    return merged


RANK_FEEDS={'football-quality':'football-profiles','football-climate':'football-profiles',
            'football-prior-positions':'football-profiles','football-asa':'football-profiles',
            'football-markets':'football-profiles','football-absences':'football-profiles',
            'football-profile-evidence':'football-profiles','football-career-games':'football-profiles','football-career-rosters':'football-profiles',
            'history-tt-more':'history-tt-more','history-tt-prices':'history-tt-prices',
            'history-extra-leagues':'history-extra-leagues','history-ufc':'history-ufc',
            'history-markets':'history-markets',
            'history-fifa':'history-fifa','history-leagues':'history-leagues',
            'history-federations':'history-federations','history-official':'history-official',
            'history_ittf':'history-ittf','history-odds-source':'history-odds-source',
            'tt-positions':'tt-positions','tt-series':'tt-positions','tt-poland':'tt-positions',
            'racket-positions':'racket-ranks','open-positions':'open-positions',
            'league-feed-fi':'open-positions','league-verified':'open-positions'}

def refresh_ranks(read_committed):
    assets={}
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs={name:pool.submit(runpy.run_path(str(ROOT/'scripts'/(name+'.py')))['refresh'],read_committed)
              for name in RANK_FEEDS}
        for name,job in jobs.items():
            try:
                extra=job.result()
                prefix='data/'+RANK_FEEDS[name]+'/'
                if any(not k.startswith(prefix) or '..' in k or not isinstance(v,bytes) or len(v)>LIMIT for k,v in extra.items()):
                    raise ValueError('Invalid ranking update')
                assets.update(extra)
            except Exception as error:
                print('::warning::Keeping previous rankings for',name,type(error).__name__)
    return assets

def refresh(read_committed):
    assets = {}
    world=runpy.run_path(str(ROOT/'scripts/refresh-world.py'))
    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = {pool.submit(collect, group, read_committed): group[0] for group in GROUPS}
        jobs.update({pool.submit(world['lane'],name,read_committed,validate):name for name in world['LANES'] if name!='espn'})
        historical=pool.submit(archives,read_committed)
        extensions={pool.submit(lambda s:runpy.run_path(str(ROOT/'scripts'/(s+'.py')))['refresh'](read_committed),name):name
                    for name in ('world-rank','world-beach','athletes','observe-odds')}
        calendar=pool.submit(runpy.run_path(str(ROOT/'scripts/refresh-racket-calendar.py'))['refresh'],read_committed)
        supplements=pool.submit(runpy.run_path(str(ROOT/'scripts/extra-center.py'))['refresh'],read_committed)
        espn=None
        for job, host in jobs.items():
            try:
                rows=job.result()
                assets.update(rows)
                if host=='site.api.espn.com' and rows:
                    espn=pool.submit(world['lane'],'espn',read_committed,validate,dict(rows))
            except Exception as error:
                print(f'::warning::Retaining {host} feeds ({type(error).__name__})')
        if espn:
            try:assets.update(espn.result())
            except Exception as error:
                print('::warning::Retained international ESPN archives',type(error).__name__)
        for job,name in extensions.items():
            try:
                extra=job.result()
                prefix='data/'+('season-gaps/observations' if name=='observe-odds' else name)+'/'
                if any(not k.startswith(prefix) or '..' in k or not isinstance(v,bytes) or len(v)>LIMIT for k,v in extra.items()):
                    raise ValueError('Invalid stage input')
                assets.update(extra)
            except Exception as exc:print('::warning::Keeping previous data for',name,type(exc).__name__)
        try:assets.update(historical.result())
        except Exception as exc:print('::warning::Keeping previous historical data',type(exc).__name__)
        try:assets.update(calendar.result())
        except Exception as exc:print('::warning::Retaining tournament calendars',type(exc).__name__)
        try:assets.update(supplements.result())
        except Exception as exc:print('::warning::Keeping supplementary feeds',type(exc).__name__)
    return assets
