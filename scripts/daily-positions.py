"""Current positions on daily boards, independent of historical match ranks."""
from pathlib import Path
import gzip,json,runpy,unicodedata
from collections import defaultdict
from fractions import Fraction

HERE=Path(__file__).parent
series=runpy.run_path(str(HERE/'stage-series.py'))
rules=runpy.run_path(str(HERE/'season-tables.py'))
def read(path):
    with gzip.open(path) as stream:return json.load(stream)
def key(v):
    return ' '.join(unicodedata.normalize('NFKC',str(v)).lower().split())
def put(d,k,v):
    if k in d and d[k]!=v:d[k]=None
    else:d[k]=v

def standing(code,m,table,rows):
    if not table or m.get('partial') or m.get('tableOnly'):return
    kind=table.get('type')
    snapshot=table.get('checkedAt') or ''
    badge='source' if kind=='provider' else 'calc'
    # Supersede an old snapshot only when every roster entry and
    # the number of results for each team are covered.
    if kind=='provider' and snapshot and code in ('VB','FB','FS') and len(table['groups'])==1:
        if any(r.get('status')=='completed' and r['date']>snapshot[:10] for r in rows):
            alt=rules['results'](code,m,rows)
            if alt and alt['type']=='computed':
                before={r[1]:r[2] for r in table['groups'][0]['rows']}
                after={r[1]:r[2] for r in alt['groups'][0]['rows']}
                if before.keys()==after.keys() and all(type(v)==int and after[k]>=v for k,v in before.items()) and sum(after.values())>sum(before.values()):
                    table=alt;badge='calc';snapshot=''
    if kind=='summary':
        if code not in ('BB','BS','AF','TT') or key(m['kind'])!='league' or rules['NOT_LEAGUE'].search(m['league']):return
        if any(rules['ELIM'].search(str(r.get('stage',''))+' '+str(r.get('round',''))) for r in rows):return
        badge='pct'
    stamp=snapshot or max((r['date'] for r in rows if r.get('status')=='completed'),default='')
    groups=table['groups']
    index={}
    for g in groups:
        lines=g['rows']
        if badge=='pct':
            lines=[line for line in lines if line[2] and all(type(x)==int for x in line[2:6])]
            ratio=lambda line:Fraction(2*line[3]+line[4],2*line[2])
            lines=sorted(lines,key=ratio,reverse=True)
        for i,r in enumerate(lines):
            if badge=='pct':
                if not i or ratio(r)!=ratio(lines[i-1]):position=i+1
            else:position=r[0]
            if type(position)!=int or position<=0 or not r[1]:continue
            group=(g.get('title') or '') if badge=='source' and (len(groups)>1 or 'Seed' in (g.get('title') or '')) else ''
            put(index,key(r[1]),[position,badge,group,stamp,table.get('provider',''),m['season'],m['id'],m['division']])
    return {k:v for k,v in index.items() if v} if len(index)>1 else None

def supplement(doc):
    lookup={}
    for t in doc.get('tables',[]):
        season=rules['edition'](t.get('season')) or ()
        label=(t.get('competition'),t.get('country'),season,t.get('provider'))
        for g in t['groups']:
            for r in g['rows']:
                rank=r.get('seed')
                if not r.get('team') or type(rank)!=int or rank<1:continue
                v=[rank,'source',g.get('division',''),t.get('checkedAt',''),t.get('provider',''),t.get('season','')]
                if r.get('id'):put(lookup,(label,'id',str(r['id'])),v)
                put(lookup,(label,'name',key(r['team'])),v)
    def get(m,s):
        season=rules['edition'](m.get('season')) or ()
        if not season:return
        label=(m.get('competition'),m.get('country'),season,m.get('provider'))
        if m.get(s+'Id'):
            return lookup.get((label,'id',str(m[s+'Id'])))
        return lookup.get((label,'name',key(m[s])))
    return get

def world_entries(public,code):
    file=public/'center/data/world'/(code+'.json.gz')
    if code not in ('TN','BD','TT','SN','MMA','CH','BV','MT','BOX') or not file.exists():return {}
    book=read(file)
    ranks={}
    for category,editions in book.items():
        if code=='CH' and category!='CH-open':continue
        if code in ('TN','BD','TT') and category.split('-')[1] not in ['MS','WS']:continue
        edition=editions[max(editions)]
        for row in edition['rows']:
            rank,pid,name=row[:3]
            val=[rank,'world',category,edition['date'],edition['source'].split('/')[2],'']
            put(ranks,pid if code=='CH' else key(name),val)
    if code=='BV':
        file=public/'center/data/athletes/BV.json.gz'
        if not file.exists():return {}
        teams=defaultdict(set)
        for p in read(file)['people']:
            if p.get('t') and p.get('count'):teams[key(p['t'])].add(key(p['n']))
        pairs={tuple(sorted(k.split(' / '))):v for k,v in ranks.items() if v and ' / ' in k}
        return {k:pairs[tuple(sorted(v))] for k,v in teams.items() if len(v)==2 and tuple(sorted(v)) in pairs}
    return {k:v for k,v in ranks.items() if v}

def build(public,code,editions,schedule,write):
    tour=public/'center/data/tour'
    world=world_entries(public,code)
    native={};by_id={}
    blocks=defaultdict(dict)
    core=code in series['CORE']
    for m in editions:
        if not m.get('parts') or m.get('tableOnly') or m.get('partial'):continue
        if m.get('tableKind') not in ('computed','provider') and not (m.get('tableKind')=='summary' and code in ('BB','BS','TT','AF')):continue
        if m.get('imported') and not m.get('competition'):continue
        blocks[m['parts'][0]][m['id']]=m
    for part,items in blocks.items():
        pack=read(tour/(part+'.json.gz'))
        for uid,m in items.items():
            table=pack.get('_tables',{}).get(uid)
            rows=pack[uid]
            if len(m['parts'])>1:
                rows=rows+[r for part2 in m['parts'][1:] for r in read(tour/(part2+'.json.gz'))[uid]]
            index=standing(code,m,table,rows)
            if not index:continue
            if core and m.get('competition') and m.get('ref'):
                put(native,m['competition']+'/'+str(m['ref']),index)
            if not core:
                for r in rows:
                    values=[index.get(key(r[s])) for s in 'ab']
                    if any(values):by_id[r['id']]=[r['a'],r['b'],*values]
    if code in series['EXTRA']:
        doc=read(public/'center-feeds'/('EX-'+series['EXTRA'][code]+'.json.gz'))
        direct=supplement(doc)
        for m in doc['matches']:
            values=[direct(m,s) for s in 'ab']
            if any(values):by_id[m['id']]=[m['a'],m['b'],*values]
    for r in schedule:
        game=by_id.get(r['id'])
        tab=native.get('/'.join(r['id'].split('/')[:2])) or {}
        values=[]
        for i,s in enumerate('ab'):
            v=game[i+2] if game and game[i]==r[s] else tab.get(key(r[s]))
            values.append(v or world.get(r.get(s+'Id','') if code=='CH' else key(r[s])))
        r['positions']=values
    write(tour/('positions-'+code+'.json.gz'),dict(code=code,native=native,games=by_id,world=world))
    print('Daily positions',code,sum(bool(x) for r in schedule for x in r['positions']),'of',len(schedule)*2,flush=True)

def stage(public):
    tour=public/'center/data/tour'
    meta=read(tour/'seasons.json.gz')
    schedule=read(tour/'schedule.json.gz')
    for code in meta['sports']:
        build(public,code,[m for m in meta['seasons'] if m['code']==code],[r for r in schedule['rows'] if r['code']==code],series['write'])
    series['write'](tour/'schedule.json.gz',schedule)
