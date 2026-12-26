"""Refresh the free .net data independently of the other sports."""
import datetime as dt
import gzip
import json
import os
from pathlib import Path
import re
import runpy
import subprocess

ROOT=Path(__file__).resolve().parents[1]
feed=runpy.run_path(str(ROOT/'scripts/tennis-net.py'))
push=runpy.run_path(str(ROOT/'scripts/hourly-sport-recovery.py'))['push_assets']


def read(path):
    return (ROOT/path).read_bytes()


def verify(files):
    for path,raw in files.items():
        if path==feed['STATE']:
            for stamp in json.loads(raw).values():
                assert dt.datetime.fromisoformat(stamp).tzinfo
            continue
        if not re.fullmatch(r'dist/tennis-net/(?:20\d\d-\d\d-\d\d(?:-men-(?:singles|doubles)|-edition-teams)?|profiles|history-[0-9a-z])\.json\.gz',path):
            raise ValueError('Unexpected update path')
        doc=json.loads(gzip.decompress(raw))
        if path.endswith('-edition-teams.json.gz'):
            prior=feed['load'](read,path).get('receipts',{})
            receipts=doc.get('receipts')
            if (doc.get('schema')!=1 or doc.get('date')!=Path(path).name[:10]
                    or not isinstance(receipts,dict) or not receipts
                    or any(receipts.get(mid,{}).get(side)!=proof
                           for mid,teams in prior.items() for side,proof in teams.items())):
                raise ValueError('Invalid edition proof or replaced prior evidence')
            for mid,teams in receipts.items():
                if (not re.fullmatch(r'lta-tennis-(?:fixture-)?[1-9][0-9]*',mid)
                        or not isinstance(teams,dict) or not teams or set(teams)-{'a','b'}):
                    raise ValueError('Invalid doubles fixture')
                for proof in teams.values():
                    members=proof.get('memberIds')
                    if (not re.fullmatch('[0-9a-f]{64}',proof.get('binding',''))
                            or not isinstance(members,list) or len(members)!=2 or members[0]==members[1]
                            or not all(re.fullmatch('[a-z0-9-]+',m) for m in members)
                            or not all(dt.datetime.fromisoformat(proof[k]).tzinfo for k in
                                       ('checkedAt','liveCheckedAt','boardCheckedAt','priorCheckedAt','entryCheckedAt'))):
                        raise ValueError('Invalid doubles receipt')
            continue
        if 'matches' not in doc:
            continue
        rows=doc['matches']
        if (not rows or doc.get('date')!=Path(path).name[:10] or doc['provider']!='TennisExplorer.net'
                or len(set(r['id'] for r in rows))!=len(rows)):
            raise ValueError('Invalid board')
        for row in rows:
            clock=dt.datetime.fromisoformat(row['start']).astimezone(feed['TH'])
            if (row['date']!=doc['date'] or clock.date().isoformat()!=doc['date'] or
                    row['time']!=clock.strftime('%H:%M') or not row['source'].startswith(feed['NET']+'/')):
                raise ValueError('Wrong Thai date, clock or origin')
        old=feed['load'](read,path)
        if not {r['id'] for r in old.get('matches',[])}.issubset(r['id'] for r in rows):
            raise ValueError('Missing retained match')


def main():
    if (os.getenv('GITHUB_REPOSITORY')!='pirat038038-BOAT/rallybook' or os.getenv('GITHUB_REF')!='refs/heads/main'
            or os.getenv('GITHUB_ACTIONS')!='true'):
        raise SystemExit('Run on GitHub Actions main only')
    base=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    now=dt.datetime.now(feed['TH'])
    files=feed['refresh'](read,now,audit_profiles=True)
    verify(files)
    today=feed['BASE']+now.date().isoformat()+'.json.gz'
    state=json.loads(files[feed['STATE']]) if feed['STATE'] in files else feed['load'](read,feed['STATE'])
    attempted=state.get('daily')==now.isoformat()
    failed=attempted and state.get('validated:'+now.date().isoformat())!=now.isoformat()
    if today in files:
        report=json.loads(gzip.decompress(files[today]))
        print('Thai day',report['date'],'matches',len(report['matches']),'final scores',
              sum(bool(r.get('final')) for r in report['matches']))
    elif attempted:
        print('::warning::No new Thai-day board. Keeping last verified data.')
    if failed:
        print('::warning::Current TennisExplorer.net page unavailable. Check provider status and retained boards.')
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as summary:
        print('### TennisExplorer.net ·',now.date(),file=summary)
        print(('ไม่ได้รับข้อมูลใหม่จากหน้าวันนี้' if failed else
               'ตรวจหน้าวันนี้แล้ว' if attempted else 'อยู่ในช่วงพักระหว่างการดึงข้อมูล'),file=summary)
        for path,raw in sorted(files.items()):
            if re.fullmatch(r'dist/tennis-net/20[0-9-]{8}\.json\.gz',path):
                doc=json.loads(gzip.decompress(raw))
                print('-',doc['date'],'ตรวจใหม่',doc['accepted'],'แมตช์ · เก็บข้อมูลเดิม',doc['retained'],
                      '· มีผลจบ',sum(bool(m.get('final')) for m in doc['matches']),file=summary)
    if failed:
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as out:
            print('source_missing=true',file=out)
    if not files:
        print('Collection interval already covered')
        return
    commit=push(base,files)
    if commit and any(k.startswith(feed['BASE']) for k in files):
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as out:
            print('commit='+commit,file=out)


if __name__=='__main__':
    main()
