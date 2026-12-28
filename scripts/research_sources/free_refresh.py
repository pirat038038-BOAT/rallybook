"""Rotating no-key sources. Only validated candidates may replace the last good local copy."""
import argparse
import datetime as dt
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORLD = ['volleyball','futsal','rugby','chess','handball','badminton','tabletennis','snooker','beachvolleyball']
US = ['baseball','basketball','hockey','americanfootball']
FIGHTS = ['tennis','mma','boxing','muaythai']
FIELD = {'foot':['league-football'],'all':['free-cricket'],'3':['clubuk-football','clubeu-football'],
         '5':['free-football','europe-football','americas-football','asia-football'],'16':['egypt-football']}
PREFIX='window.ResearchFreeStatus='


def plan(day, scope='daily'):
    # Date is the actual run date in Bangkok, independent of runner timezone.
    dow=day.weekday()
    all_jobs=scope=='all'
    if scope in ('daily','all','quick'):
        yield 'field',['--download','--only','foot'],FIELD['foot']
    if scope=='quick':
        return
    if scope in ('daily','all','us'):
        for sport in US:
            yield 'america',['--refresh','--sport',sport],['free-'+sport]
    if scope in ('daily','all','skills'):
        for i,sport in enumerate(FIGHTS):
            if i<2 or dow==i or all_jobs or scope=='skills':
                yield 'fights',['--download','--sports',sport],['free-'+sport]
    if scope in ('daily','all','history'):
        for i,sport in enumerate(WORLD):
            if all_jobs or scope=='history' or dow==i%7:
                # Regular updates append newer releases for archives with a moving end date.
                flags=['--recent'] if sport in WORLD[:4] else []
                yield 'world',['--download','--sport',sport,*flags],['free-'+sport]
        if all_jobs or scope=='history' or dow==2:
            yield 'rugby',['--download'],['vig-rugby']
        for k in ['all','3','5','16']:
            if all_jobs or scope=='history' or (dow in (0,3,6) if k=='all' else dow=={'3':4,'5':5,'16':1}[k]):
                yield 'field',['--download','--only',k],FIELD[k]


def read(path):
    if path.stat().st_size>20_000_000:raise ValueError('oversize file')
    with gzip.open(path,'rb') as f:
        payload=f.read(250_000_001)
    if len(payload)>250_000_000:raise ValueError('oversize data')
    doc=json.loads(payload)
    if not doc.get('sources') or not doc.get('rows') or not 0<len(doc['rows'])<=210000:
        raise ValueError('empty or oversized source')
    return doc


def validated(old, candidate):
    if old['sport']!=candidate.get('sport'):raise ValueError('wrong sport')
    def identity(r):return (r['provider'],r['id'])
    def content(r):return (r['date'],r['ak'],r['bk'],r.get('outcome'),r.get('score'))
    old_rows={identity(r):r for r in old['rows']}
    new_rows={identity(r):r for r in candidate['rows']}
    if len(new_rows)!=len(candidate['rows']):raise ValueError('duplicate fixture')
    # Never silently drop history from a rotating upstream sample. Keep previously verified
    # fixtures, reject conflicting results, and refuse material upstream truncation.
    if len(new_rows)<len(old_rows)*.90:raise ValueError('possible partial feed')
    for k,row in old_rows.items():
        if k not in new_rows:
            new_rows[k]=row
            continue
        if content(row)!=content(new_rows[k]):raise ValueError('identity or score changed')
        for field in ('quotes','periods','stats','profileStats','players'):
            if row.get(field) and not new_rows[k].get(field):
                new_rows[k][field]=row[field]
        previous=row.get('quotes',[])
        def key(q):return (q['book'],q['market'],q['period'],q.get('unit'),q['phase'],q.get('line'))
        current={key(q):q for q in new_rows[k].get('quotes',[])}
        if not all(key(q) in current for q in previous):
            raise ValueError('a previously verified market was removed')
    if len(new_rows)>210000:raise ValueError('archive split needed')
    candidate['rows']=sorted(new_rows.values(),key=lambda r:(r['date'],r['id']),reverse=True)
    present={s['url'] for s in candidate['sources']}
    candidate['sources'].extend(s for s in old['sources'] if s['url'] not in present)
    if new_rows==old_rows and candidate['sources']==old['sources']:return None
    return candidate


def stage(out,dest,key):
    target=key+'.json.gz'
    doc=validated(read(dest/target),read(out/target))
    if not doc:return 'same'
    raw=json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    packed=gzip.compress(raw,mtime=0,compresslevel=6)
    if len(packed)>20_000_000 or len(raw)>250_000_000:raise ValueError('split required')
    (out/target).write_bytes(packed)
    return 'updated'


SQUADS='research-rugby-players.json.gz'


def compare_squads(out, public):
    def parse(file):
        if file.stat().st_size>18_000_000:raise ValueError('oversized player file')
        with gzip.open(file,'rb') as stream:
            data=stream.read(160_000_001)
        if len(data)>160_000_000:raise ValueError('oversized player data')
        doc=json.loads(data)
        if doc.get('schema')!=1 or not doc.get('rows'):raise ValueError('no player data')
        return doc
    a=parse(public/SQUADS)
    b=parse(out/SQUADS)
    if a['columns']!=b['columns']:raise ValueError('player fields changed')
    if any(b['rows'].get(k)!=v for k,v in a['rows'].items()):
        raise ValueError('existing player stats changed')
    return b!=a


def refresh(public,scope,today):
    file=public/'research-free-status.js'
    data=json.loads(file.read_text().strip().removeprefix(PREFIX).removesuffix(';'))
    status=data['packs']
    dest=public/'research-data'
    failed=[]
    for script,args,keys in plan(today,scope):
        print('checking',*keys,flush=True)
        with tempfile.TemporaryDirectory(dir=public.parent) as tmp:
            folder=Path(tmp);out=folder/'out';out.mkdir()
            for k in keys:
                shutil.copy2(dest/(k+'.json.gz'),out)
            result={}
            try:
                check=subprocess.run([sys.executable,'-B',str(HERE/('free_'+script+'.py')),
                               '--cache',str(folder/'cache'),'--out',str(out),*args],timeout=720,check=False)
                partial=script=='america' and check.returncode==3
                if not partial:check.check_returncode()
                for k in keys:result[k]=stage(out,dest,k)
                squads=script=='rugby' and compare_squads(out,public)
                for k,state in result.items():
                    if state=='updated':(out/(k+'.json.gz')).replace(dest/(k+'.json.gz'))
                if squads:
                    (out/SQUADS).replace(public/SQUADS)
                    result['vig-rugby']='updated'
                if partial:
                    result={k:'partial' for k in keys}
                    print('::warning::Only some upstream feeds responded for '+','.join(keys),flush=True)
            except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
                result={k:'review' if isinstance(e,(ValueError,KeyError,TypeError)) else 'retained' for k in keys}
                print('::warning::Review '+','.join(keys)+' '+type(e).__name__,flush=True)
                failed.extend(keys)
            for k,state in result.items():
                stamp=dt.datetime.now(dt.timezone.utc).date().isoformat()
                item=status[k];item.update(state=state,checked=stamp)
                if state in ('updated','same'):item['lastOK']=stamp
                print(k,state,flush=True)
    file.write_text(PREFIX+json.dumps(data,sort_keys=True,separators=(',',':'))+';\n')
    if failed:print('Retained last verified files:',', '.join(failed))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--scope',choices=['daily','all','quick','history','skills','us'],default='daily')
    cli.add_argument('--public',type=Path,default=ROOT/'dist')
    cli.add_argument('--plan',action='store_true')
    opt=cli.parse_args()
    day=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
    if opt.plan:
        for job in plan(day,opt.scope):print(*job)
    else:refresh(opt.public,opt.scope,day)
