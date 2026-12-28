"""Publish verified team context for fixtures without a common league table."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import runpy

ROOT = Path(__file__).resolve().parents[1]
RESERVE = runpy.run_path(str(ROOT/'scripts/football-week-reserve.py'))
BASE, WEEK, TZ = RESERVE['BASE'], RESERVE['WEEK'], RESERVE['TZ']
instant, SCRIPT, INVALID = BASE['instant'], WEEK['script'], RESERVE['INVALID']
MODULES = {k:SCRIPT('football-week-'+k) for k in ('clubs','brazil','asia','africa','uae','egypt','ethiopia','vietnam','national')}
BASIS = 'verified_team_context'
FIELDS = ('rank','played','wins','draws','losses')


def native(row, now):
    start,checked = instant(row.get('start')),instant(row.get('checkedAt'))
    if (not start or not checked or checked>now or row.get('kickoffConfirmed') is False
            or row.get('identityVerified') is False or row.get('status') not in
            ('scheduled','live','finished','completed','postponed','unconfirmed','final')
            or any(row.get(k) for k in ('sourceConflicts','genderConflict','competitionConflict',
                                        'kickoffConflict','timeConflict'))
            or start.astimezone(TZ).strftime('%Y-%m-%d %H:%M')!=row['date']+' '+row['time']
            or not row['a'] or not row['b'] or row['a']==row['b']):
        return
    provider,mid,source = row['provider'],row['id'],row['source']
    if provider=='MoviOdds':
        ref = row['sourceMatchId']
        sig = dict(home=row['a'],away=row['b'],league=row['competition'],kickoffUtc=row['start'])
        tag = hashlib.sha256(json.dumps(sig,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
        if (source=='https://moviodds.com/odds?sport=soccer' and row.get('supplemental') is True
                and re.fullmatch('[1-9][0-9]*',ref) and mid==f'mo-football-{ref}-{tag}'
                and row.get('sourceSignature')==sig and not row.get('aId') and not row.get('bId')):
            return provider,ref
        return
    if row.get('supplemental') or row.get('discipline')!='teams' or row['aId']==row['bId']:
        return
    if provider=='Betapilive':
        ref = mid.removeprefix('betapilive-football-')
        if (mid!=ref and all(re.fullmatch('[a-f0-9]{24}',v) for v in (ref,row['aId'],row['bId']))
                and re.fullmatch(r'https://stats\.betapilive\.com/football/match/[^/?#]+-'+ref,source)
                and (row.get('statusDetail')=='postponed')==(row['status']=='postponed')):
            return provider,ref
    elif provider=='ESPN':
        ref = mid.removeprefix('espn-football-')
        proof = row['matchMetadata']
        if (mid!=ref and all(re.fullmatch('[1-9][0-9]*',v) for v in (ref,row['aId'],row['bId']))
                and re.fullmatch(r'https://www\.espn\.com/soccer/match/_/gameId/'+ref+r'(/[^/?#]+)?',source)
                and proof['provider']==provider and proof['homeAwayVerified'] is True
                and proof['source']==source and proof['start']==row['start'] and proof['eventId']==ref
                and proof['teamIds']==[row['aId'],row['bId']]):
            return provider,ref


def plan(boards,now):
    pending,refs = [],Counter()
    for day,board in boards.items():
        for row in board['matches']:
            try:
                ref = native(row,now)
                if not ref or day!=row['date']:
                    continue
                keys = [ref]+[(row['provider'],instant(row['start']),row.get(k+'Id') or row[k])
                              for k in ('a','b')]
                refs.update(keys)
                rules = [(name,urls) for name,mod in MODULES.items() if (urls:=mod['jobs'](row,now))]
                if len(rules)==1:
                    pending.append((row,keys,*rules[0]))
            except INVALID:
                continue
    targets,jobs = {},{}
    year = now.year-int(now.month<7)
    for row,keys,name,urls in pending:
        if any(refs[k]!=1 for k in keys):
            continue
        targets[row['date'],row['id']] = row,name
        for url,prior in urls.items():
            job = (name,year,prior)
            if jobs.setdefault(url,job)!=job:
                raise ValueError('Conflicting source mappings')
    return targets,jobs


def parse(raw,url,checked,job,now):
    name,year,prior = job
    if not isinstance(raw,bytes) or not 0<len(raw)<=10_000_000:
        raise ValueError('Unsupported response')
    data = MODULES[name]['parse'](raw,url,checked,now)
    return dict(data,source=url,adapter=name,year=year,prior=prior)


def valid(table,job,url,now):
    stamp = instant(table.get('checkedAt'))
    return (table.get('source')==url and (table.get('adapter'),table.get('year'),table.get('prior'))==job
            and stamp and stamp<=now and (now-stamp<dt.timedelta(days=7) if job[2] else
                                          stamp.astimezone(TZ).date()==now.astimezone(TZ).date()))


def observed(item):
    return max(instant(item[k]) for k in ('checkedAt','recordCheckedAt') if k in item)


def fact(item,side,prior,row,pages,now):
    if not item:
        return
    stamp = observed(item)
    start = instant(row['start'])
    postponed = row['status']=='postponed'
    if (stamp>now or not all(isinstance(item[k],str) and item[k].strip() for k in
            ('name','teamId','league','scope','season','provider','attribution'))
            or type(item['rank'])!=int or not 1<=item['rank']<=256
            or item['seasonYear']!=now.year-int(now.month<7)-int(prior)
            or pages[item['source']]['checkedAt']!=item['checkedAt']
            or 'recordSource' in item and pages[item['recordSource']]['checkedAt']!=item['recordCheckedAt']):
        raise ValueError('Invalid team facts')
    result = dict(item,basis=BASIS,fixtureTeam=row[side],predictionEligible=False,
                  postponed=postponed,afterKickoff=not postponed and stamp>=start)
    if not prior:
        if (not all(type(item[k])==int and 0<=item[k]<=200 for k in FIELDS[1:])
                or item['played']!=item['wins']+item['draws']+item['losses'] or item['played']==0):
            raise ValueError('Inconsistent record')
        result['views'] = dict(overall={k:item[k] for k in FIELDS})
    return result


def resolve(row,name,form,tables,now):
    mod = MODULES[name]
    pages = {u:tables[u] for u in mod['jobs'](row,now) if u in tables}
    found = mod['lookup'](row,pages,now)
    if not found:
        return
    link = BASE['binding'](row)
    old = form.get('footballContext',{}).get(row['id'],{})
    if old.get('binding')!=link or old.get('postponed')!=(row['status']=='postponed'):
        old = {}
    result = dict(binding=link,postponed=row['status']=='postponed',predictionEligible=False)
    for key in ('standings','previous'):
        pair = list(old.get(key,[None,None]))
        for i,side in enumerate(('a','b')):
            item = fact(found[key][i],side,key=='previous',row,pages,now)
            if not item:
                continue
            prior = pair[i]
            if prior and (prior['teamId']!=item['teamId'] or prior['source']!=item['source']
                    or observed(item)<observed(prior) or item['afterKickoff'] and not prior['afterKickoff']
                    or item.get('played',0)<prior.get('played',0)):
                continue
            pair[i] = item
        result[key] = pair
    if any(result['standings']+result['previous']):
        return result


def run(root, *, write=False, online=False, fetch=None, clock=lambda:dt.datetime.now(TZ), delay=1.6):
    boards, failures = {}, {}
    window = WEEK['ODDS']['scope'](clock(),'football')
    for day in window:
        try:
            doc = BASE['load_day'](root/'dist',day)
            if doc:
                boards[day] = doc
        except INVALID as error:
            failures[day] = type(error).__name__
    path = root/'data/football-week-context.json.gz'
    try:
        saved = BASE['load'](path)
    except INVALID:
        saved = None
    targets, jobs = plan(boards,clock())
    if online and fetch is None:
        fetch = SCRIPT('refresh-sports-context')['fetch']
    tables, cache, report = RESERVE['collect'](
        jobs,saved,fetch if online else None,clock,delay,parse=parse,validate=valid,limits=(90,165))
    now = clock()
    if window!=WEEK['ODDS']['scope'](now,'football'):
        raise ValueError('Bangkok day changed')
    report['errors'].update(failures)
    report['candidates'] = len(targets)
    changed, counts = set(), Counter()
    for (day,mid),(row,code) in targets.items():
        form = boards[day]['form']
        try:
            result = resolve(row,code,form,tables,now)
            if not result:
                continue
            if form.get('footballContext',{}).get(mid)!=result:
                changed.add(day)
                form.setdefault('footballContext',{})[mid] = result
                counts['updated'] += 1
            counts['previousSides'] += sum(map(bool,result['previous']))
            counts['currentPairs'] += int(all(result['standings']))
            counts['afterKickoff'] += int(any(t and t['afterKickoff'] for t in result['standings']))
        except INVALID as exc:
            report['errors'][mid] = type(exc).__name__
    if write:
        for day in sorted(changed):
            doc = boards[day]
            doc['path'].parent.mkdir(exist_ok=True,parents=True)
            BASE['save'](doc['path'], doc['form'])
        if online and saved!=cache and cache['pages']:
            path.parent.mkdir(exist_ok=True,parents=True)
            BASE['save'](path,cache)
    return dict(report,**counts)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fetch',action='store_true')
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    stats = run(ROOT,online=args.fetch,write=args.write)
    print(json.dumps(stats,ensure_ascii=False))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as out:
            print("### สถิติลีกและทีมชาติสำหรับอ้างอิง",file=out)
            print(f"ตรวจสอบ {stats['candidates']} รายการ ใช้ตารางเดิม {stats['reused']} ชุด "
                  f"รับเพิ่ม {stats['accepted']} ชุด พบอันดับฤดูกาลก่อน {stats.get('previousSides',0)} ทีม "
                  f"และพบปัญหา {len(stats['errors'])} แห่ง", file=out)
