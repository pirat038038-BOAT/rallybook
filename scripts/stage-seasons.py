"""Release all season fixtures, including older matches with no quote.
The registry and calendar-only listings are separate from match counts.
"""
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter,defaultdict
import gzip,hashlib,json,re,runpy,unicodedata

HERE=Path(__file__).resolve().parent
series=runpy.run_path(str(HERE/'stage-series.py'))
backfill=runpy.run_path(str(HERE/'season-recovery.py'))
archives=runpy.run_path(str(HERE/'archive-link.py'))
standings=runpy.run_path(str(HERE/'season-tables.py'))
CODES=series['CODES']
CORE=series['CORE']
STATES=(*series['STATES'],'cancelled')
write=series['write']

def text(x):
    return ' '.join(str(x or '').split())

def norm(x):
    return unicodedata.normalize('NFKC',text(x)).casefold()

def key(*parts):
    return hashlib.sha256(json.dumps(parts,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()[:18]

def identity(r,code):
    league,country,gender,kind=[text(r.get(k)) for k in ('league','country','gender','kind')]
    raw=text(r.get('competitionId'))
    division=code+'-'+(raw if code in CORE and re.fullmatch('[A-Za-z0-9_-]{1,30}',raw)
                       else key(norm(country),norm(league),norm(gender),norm(kind),raw))
    label=text(r.get('season'))
    basis=r.get('basis')
    if not label or basis not in ('source','catalog','year'):
        label,basis=r['date'][:4],'year'
    ref=text(r.get('seasonId'))
    uid=key(division,basis,ref or label,label)
    return dict(id=uid,division=division,code=code,country=country,league=league,gender=gender,
                kind=kind,season=label,basis=basis,ref=ref,competition=raw)

def normalize(r,code,now):
    cancelled=r.get('status')=='cancelled'
    row=series['compact'](dict(r,status='unconfirmed') if cancelled else r,code,now)
    if not row:return
    if cancelled:row['status']='cancelled'
    for field in ('country','league','code'):row.pop(field,None)
    for field in ('rankA','rankB','rankSource','round','venue','referee','stage','matchProvider','court'):
        v=r.get(field)
        if isinstance(v,(str,int,float)) and not isinstance(v,bool) and v:row[field]=v
    return row

def summary(meta,rows):
    states=Counter(r['status'] for r in rows)
    assert sum(states[s] for s in STATES)==len(rows)
    return dict(meta,first=rows[0]['date'] if rows else '',last=rows[-1]['date'] if rows else '',total=len(rows),
                teams=len({norm(r[k]) for r in rows for k in ('a','b') if not re.fullmatch(r'(tbd|tba|unknown)( home| away)?',norm(r[k]))}),
                finished=states['completed'],upcoming=states['scheduled'],live=states['live'],
                pending=states['unconfirmed']+states['postponed'],cancelled=states['cancelled'],
                history=sum(bool(r.get('history',{}).get('opening')) for r in rows),
                timed=sum(bool(r.get('history',{}).get('openAt') and r.get('history',{}).get('closeAt')) for r in rows),
                priced=sum(bool(r.get('prices')) for r in rows),
                scored=sum(bool(r.get('score')) and r['status']=='completed' for r in rows))

def registry(public,code,meta):
    if code not in CORE:return [],0
    with gzip.open(public/'center/data/catalog'/(code+'.json.gz')) as f: catalog=json.load(f)
    names={(norm(x['country']),norm(x['league']),norm(x['gender'])) for x in meta.values()}
    pending={}
    for r in catalog.get('registry',[]):
        if r.get('code') in catalog['leagues'] or not r.get('name'):continue
        token=tuple(norm(r.get(k)) for k in ('country','name','gender'))
        if token in names:continue
        pending.setdefault(token,dict(code=code,league=r['name'],country=text(r.get('country')),gender=text(r.get('gender')),
                                      kind=text(r.get('kind')),ref=text(r.get('id'))))
    expected=sum(int(s.get('total') or 0) for l in catalog['leagues'].values() for s in l['seasons'].values())
    return list(pending.values()),expected

def sport(public,code,items,now,dest):
    meta={};records=defaultdict(list);seen=set();rejected=duplicates=0
    for r in items:
        row=normalize(r,code,now)
        if not row:
            rejected+=1
            continue
        m=identity(r,code)
        uid=m['id']
        # Each provider fixture must be displayed under precisely one league and season.
        if row['id'] in seen:
            duplicates+=1
            continue
        seen.add(row['id'])
        if uid in meta and (meta[uid]['division'],meta[uid]['season'])!=(m['division'],m['season']):
            raise ValueError('Conflicting season labels for '+uid)
        meta[uid]=m
        records[uid].append(row)
    if not seen:raise ValueError('No season data for '+code)
    pending,expected=registry(public,code,meta)
    if expected and expected!=len(seen):
        print(f'::warning::{code} season count {len(seen)} vs {expected} in registry',flush=True)
    linked,changes=backfill['apply'](code,meta,records,pending,now,globals())
    archival=archives['process'](code,meta,records,pending,linked,changes,now,globals())
    if code not in ('FB','BB','VB','BS','IH','AF'):
        prior=runpy.run_path(str(HERE/'archive-others.py'))['supplement'](code,meta,records,globals())
        changes['added']+=prior
        changes['expanded']['otherGames']=prior
    make_table=standings['prepare'](public,code)
    pack={};number=1;count=0;catalog=[]
    def name():return 'sn-'+code+'-'+str(number).zfill(3)
    def save():
        if pack:write(dest/(name()+'.json.gz'),pack)
    for uid in sorted(records,key=lambda k:(meta[k]['division'],meta[k]['season'],k)):
        rows=records[uid]
        rows.sort(key=lambda r:(r['date'],r.get('start') or '~',r['id']))
        info=summary(meta[uid],rows)
        table=archival.get(uid) or make_table(info,rows)
        if not rows:
            assert table
            info['teams']=len({r[1] for g in table['groups'] for r in g['rows']})
            info['tableOnly']=True
        if table:info['tableKind']=table['type']
        parts=[]
        for offset in range(0,max(1,len(rows)),6500):
            block=rows[offset:offset+6500]
            if count and count+len(block)>7000:
                save()
                number+=1;pack={};count=0
            parts.append(name())
            pack[uid]=block
            if offset==0 and table:pack.setdefault('_tables',{})[uid]=table
            count+=max(1,len(block))
        catalog.append(dict(info,parts=parts))
    save()
    runpy.run_path(str(HERE/'meeting-index.py'))['build'](dest,code,catalog,records,write,now)
    totals=dict(leagues=len({m['division'] for m in catalog}),seasons=len(catalog),
                years=sum(m['basis']=='year' for m in catalog),empty=len(pending),packs=number,
                duplicates=duplicates,rejected=rejected,expected=expected or None)
    for k in ('total','finished','upcoming','live','pending','cancelled','priced','scored','history','timed'):
        totals[k]=sum(m[k] for m in catalog)
    all_ids={r['id'] for rows in records.values() for r in rows}
    assert totals['total']==len(seen)+changes['added']==len(all_ids) and seen<=all_ids
    totals['tables']=dict(Counter(m['tableKind'] for m in catalog if m.get('tableKind')))
    print('Recovery',code,changes,flush=True)
    if changes['quotes'] or totals['history']:backfill['publish_quotes'](dest,code,meta,records,write)
    print('Seasons',code,totals,flush=True)
    return catalog,pending,totals,linked,changes

def build(public,now=None,codes=CODES):
    now=now or datetime.now(timezone.utc)
    dest=public/'center/data/tour'
    meta=dict(schema=1,built=now.isoformat(),sports={},seasons=[],empty=[],linked=[],recovery={})
    readers={}
    for code in codes:
        family='main' if code in CORE else 'extra' if code in series['EXTRA'] else 'racket'
        if family not in readers:
            readers[family]=runpy.run_path(str(HERE/('seasons-'+family+'.py')))['records']
        items=readers[family](public,code,now)
        seasons,empty,totals,linked,changes=sport(public,code,items,now,dest)
        meta['sports'][code]=totals
        meta['seasons']+=seasons
        meta['empty']+=empty
        meta['linked']+=linked
        meta['recovery'][code]=changes
    if len({x['id'] for x in meta['seasons']})!=len(meta['seasons']):raise ValueError('Duplicate season key')
    meta['seasons'].sort(key=lambda v:(v['last'],v['league'],v['first']),reverse=True)
    write(dest/'seasons.json.gz',meta)
    return meta['sports']
