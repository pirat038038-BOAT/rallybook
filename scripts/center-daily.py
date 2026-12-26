"""Resolve daily schedules to the shared season archive, only on staged copies."""
from collections import defaultdict
from pathlib import Path
from functools import lru_cache
import json, re, runpy
base=Path(__file__).resolve().parent
build=runpy.run_path(str(base/'build-center-leagues.py'))
canonical=runpy.run_path(str(base/'center-canonical.py'))
safe,norm,instant,iso,read=[build[k] for k in ('safe','norm','instant','iso','read')]
overrides={
 'FB': {'2 bundesliga':'D2','2nd bundesliga':'D2','germany 2 bundesliga':'D2','spanish segunda division':'SP2',
        'spain segunda division':'SP2','france ligue 2':'F2','laliga':'SP1','laliga 2':'SP2','spain laliga':'SP1','french ligue 1':'F1','spanish laliga':'SP1',
        'german bundesliga':'D1','liga portugal':'P1','uefa champions league women':'G0420',
        'uefa champions league':'G0416','uefa conference league':'G0418','uefa europa league':'G0417',
        'england premier league':'E0','english premier league':'E0','england national league':'EC',
        'belgium jupiler league':'B1','australia a league':'XFBC5AFBE2C2',
        'italy serie a':'I1','italian serie a':'I1','italy serie b':'I2','italian serie b':'I2',
        'england championship':'E1','efl championship':'E1','efl league one':'E2','efl league two':'E3'},
 'BB': {'national collegiate athletic association ncaa':'XBB0003','national collegiate athletic association':'XBB0003',
        'women s national collegiate athletic association':'XBB0004','wncaa':'XBB0004',
        'nba g league preliminary round':'BX0005','nba g league preliminary round play off':'BX0005',
        'national basketball association g league':'BX0005','australia nbl':'BX0166','australian nbl':'BX0166','national basketball association':'NBA',
        'nba':'NBA','wnba':'WNBA','vtb united league':'XBB0049'},
 'VB': {'italy superlega':'VBM','italy serie a1 women':'VBW','italy serie a2':'VX0003','italy serie a3':'VX0005',
        'italy serie a2 women':'VX0004','japan sv league':'XVB0099'}
}

def status_ok(ref,r):
    a,b=instant(ref.get('utc')),instant(r.get('start'))
    if not a or not b or abs((a-b).total_seconds())>10800:return False
    return r.get('status')!='completed' or build['pair'](r.get('score'))==ref.get('ft')

def join(public,s,cat,new,prices,provider_id,stats):
    folder=build['SPORTS'][s]
    files=sorted((public/'sports-daily'/folder).glob('????-??-??.json.gz'))
    aliases=json.loads((base/'center-names.json').read_text(encoding='utf8'))[s]
    aliases={norm(k):norm(v) for k,v in aliases.items()}
    @lru_cache(maxsize=65536)
    def name(value):
        x=norm(value)
        return re.sub(r'^(?:fc )|(?: fc)$','',aliases.get(x,x))
    team_names=json.loads((base/'center-team-names.json').read_text(encoding='utf8'))
    scoped={code:{name(source):name(dest) for dest,variants in names.items() for source in variants}
            for code,names in team_names.items()}
    def team_key(code,value):
        v=name(value)
        return scoped.get(code,{}).get(v,v)
    native,ordered,calendar={},defaultdict(list),{}
    pairs=defaultdict(list)
    def add(m):
        k=provider_id(s,m,prices)
        if k:native[m['date'],k]=m
        code=m['code']
        ref=m.get('eventRef','').split(':')[-1]
        if ref.isdigit() and s!='VB':
            event='espn-'+folder+'-'+ref
            calendar[event]=m
            native[m['date'],event]=m
        ordered[code,m['date'],team_key(code,m['home']),team_key(code,m['away'])].append(m)
        if m.get('utc'):
            pairs[m['date'],instant(m['utc']),name(m['home']),name(m['away'])].append(m)
    # Use retained IDs and the provider's own redirects before matching names.
    hist_file=public/'sports-detail'/folder/'history.json.gz'
    archive=read(hist_file) if hist_file.exists() else {}
    history=defaultdict(list)
    redirect=archive.get('lookup',{})
    reverse=set(archive.get('reversedAliases',[]))
    for row in archive.get('matches',[]):
        if re.fullmatch(r'(?:19|20)\d\d-\d\d-\d\d',row.get('date','')):
            history[row['date']].append(row)
    for month in sorted({p.name[:7] for p in files}|{day[:7] for day in history}):
        path=public/'center/data/months'/(month+'.json.gz')
        if path.exists():
            for board in read(path).values():
                for m in board.get(s,{}).get('rows',[]):add(m)
    for doc in new['seasons'].values():
        for m in doc['rows']:add(m)
    by_primary=defaultdict(list)
    for key,main in redirect.items():
        if key!=main:by_primary[main].append(key)
    by_code={**cat['leagues'],**new['leagues']}
    registry={r['id']:r for r in cat['registry']+new['registry']}
    lookup=build['competition_lookup'](s,cat)
    by_label=defaultdict(set)
    for code,l in by_code.items():
        for label in (l['name'],l.get('sourceName')):
            if label:by_label[l['country'],norm(label)].add(code)

    @lru_cache(maxsize=4000)
    def resolve(provider,title,country,gender):
        title=re.split(r', (?:Northern |Southern )?Group [A-Z0-9]+$|, (?:Quarterfinals|Semifinals|Finals)$',title)[0]
        full=norm(title)
        c=canonical['COUNTRIES'].get(country,country) or 'Unknown'
        rec=lookup(provider,title,country,gender)
        if rec:
            canonical['normalize'](rec)
            c=rec['country']
        short=full.removeprefix(norm(c)+' ')
        force=overrides[s].get(full) or overrides[s].get(norm(c)+' '+short)
        if force in by_code and not (gender=='women' and by_code[force]['gender']=='Men'):return force
        if rec:
            code=cat['leagueAliases'].get(rec['code'],{}).get('code',rec['code'])
            if code in by_code:return code
            registered=registry.get(rec['id'],{}).get('code')
            if registered:return registered
        sex='Women' if gender=='women' or re.search(r'\b(women|female|femenil)\b',full) else 'Men' if gender=='men' else 'Unknown'
        choices=by_label[c,full]|by_label[c,short]
        choices=[k for k in choices if sex=='Unknown' or by_code[k]['gender'] in ('Unknown',sex)]
        if len(choices)==1:return choices[0]
        if not rec:
            code='D'+s+build['digest']('|'.join([s,c,short,sex]))[:9].upper()
            if code in by_code:return code
            rec=dict(id=code,code=code,sport=s,name=title,gender=sex,level='',country=c,
                     continent='Unknown',kind='Cup' if re.search(r'\b(cup|copa|coupe)\b',full) else 'Tournament')
        code=rec['code']
        new['registry'].append(rec)
        registry[rec['id']]=rec
        by_code[code]=new['leagues'][code]=dict({k:v for k,v in rec.items() if k!='code'},partial=True,seasons={})
        by_label[c,full].add(code)
        return code

    extra=defaultdict(list)
    locators=defaultdict(dict)
    moved=defaultdict(dict)
    touched=set()
    review=defaultdict(dict)
    links_by_id={}
    stats.update(dailyRecords=0,dailyAdded=0,dailyLinked=0,dailyRejected=0,dailyMoved=0,
                 historyRecords=sum(map(len,history.values())))
    def feed():
        seen=set()
        for path in files:
            doc=read(path)
            day=path.name[:10]
            if doc.get('date')!=day or doc.get('sport')!=folder:continue
            rows=doc.get('matches',[])
            seen.update((day,r['id']) for r in rows)
            yield day,rows
        for day,rows in sorted(history.items()):
            yield day,[r for r in rows if (day,r['id']) not in seen]
    # Providers can report a postponed game in several daily files. Pick a
    # single destination for its stable ID (including explicit source aliases)
    # and retain the old date as a link. Never group by the two names alone.
    preferred={}
    for day,batch in feed():
        for r in batch:
            key=r.get('id')
            primary=redirect.get(key,key)
            existing=native.get((day,key)) or native.get((day,primary))
            if not existing:
                existing=next((native[day,a] for a in by_primary.get(primary,[]) if (day,a) in native),None)
            valid=(r.get('a') and r.get('b') and r.get('a')!=r.get('b') and r.get('date')==day)
            complete=(r.get('status')=='completed' and build['pair'](r.get('score')) and
                      not r.get('sourceConflicts') and not r.get('conflict') and
                      r.get('timeValid') is not False and r.get('kickoffConfirmed') is not False)
            priority=(bool(valid),bool(existing and existing.get('ft')),bool(complete),
                      bool(existing),str(r.get('checkedAt') or ''),day)
            if primary not in preferred or preferred[primary]<priority:
                preferred[primary]=priority
    relocated=[]
    for day,batch in feed():
        for r in batch:
            stats['dailyRecords']+=1
            key=safe(r.get('id'))
            title=safe(r.get('competition'))
            home,away=(safe(v.strip()) if isinstance(v,str) else '' for v in (r.get('a'),r.get('b')))
            provider=safe(r.get('provider'))
            start=instant(r.get('start'))
            if (not title or not home or not away or home==away or r.get('date')!=day or
                not re.fullmatch(r'[a-z0-9]+-'+folder+r'-[A-Za-z0-9_-]{1,120}',key) or
                provider not in build['PROVIDERS'] or not key.startswith(provider.lower()+'-')):
                if key:
                    review[day][key]=dict(competition=title,a=home,b=away,provider=provider)
                stats['dailyRejected']+=1
                continue
            primary=redirect.get(key,key)
            chosen=preferred[primary][-1]
            if chosen!=day:
                relocated.append((day,key,primary,chosen))
                continue
            m=native.get((day,key)) or native.get((day,primary)) or links_by_id.get((day,primary))
            if not m:
                hits={native[day,alias]['id']:native[day,alias] for alias in by_primary.get(primary,[]) if (day,alias) in native}
                if len(hits)==1:m=next(iter(hits.values()))
            if not m and key in calendar:
                dest=calendar[key]
                moved[day][key]=[dest['date'],dest['id']]
                stats['dailyMoved']+=1
                continue
            if not m and start:
                candidates=pairs[day,start,name(home),name(away)]
                if len(candidates)==1:m=candidates[0]
            if m:
                links_by_id[day,primary]=m
                locators[day][key]=m['id']
                stats['dailyLinked']+=1
                continue
            code=resolve(provider,title,safe(r.get('country')),safe(r.get('gender')))
            # No date-only match. Permit clock changes for one exact pairing
            # in a known competition only, excluding separate source events.
            candidates=ordered[code,day,team_key(code,home),team_key(code,away)]
            if len(candidates)==1:
                ref=candidates[0]
                if (instant(ref.get('utc'))==start or
                    not ref.get('dailyOnly') and code in cat['leagues'] and not key.startswith('espn-')
                    and status_ok(ref,r)):
                    links_by_id[day,primary]=ref
                    locators[day][key]=ref['id']
                    stats['dailyLinked']+=1
                    continue
            league=by_code[code]
            seasons=league['seasons']
            y=int(day[:4])
            first=y-int(day[5:7]<'07')
            split=f'{first%100:02d}{(first+1)%100:02d}'
            label=f'{first}/{(first+1)%100:02d}'
            active=[k for k,v in seasons.items() if v['first']<=day<=v['last']]
            if len(active)==1:season=active[0]
            elif split in seasons or league['id'] in build['SPLIT']:season=split
            elif code in ('NBA','VBM','VBW','VX0003','VX0004','VX0005'):season=str(first)
            else:season=str(y)
            group=code+'/'+season
            valid_time=start and start.astimezone(build['BKK']).date().isoformat()==day and r.get('timeValid') is not False and r.get('kickoffConfirmed') is not False
            utc=iso(start) if valid_time else None
            status=r.get('status')
            if status not in ('scheduled','completed','live','postponed','cancelled') or r.get('conflict') or r.get('sourceConflicts') or not utc:
                status='unconfirmed'
            # Additional rows never contribute points to league tables. A source
            # indicating a final before the start of play is not a result.
            score=build['pair'](r.get('score'))
            checked=instant(r.get('checkedAt'))
            ft=None
            if status=='completed' and score and checked and checked>=start:
                if s=='FB' and max(score)<=40 and not re.search('aet|extra time|pens?|shootout',str(r.get('statusDetail')),re.I):
                    ft=score
                if s=='BB' and 0<min(score)<max(score)<=300:ft=score
                if s=='VB' and max(score)==3 and min(score)<3:ft=score
            if status=='completed' and not ft:status='unconfirmed'
            if season not in seasons:
                seasons[season]=dict(label=label if season==split or code in ('NBA','VBM','VBW','VX0003','VX0004','VX0005') else season,first=day,last=day,teams=[],partial=True,total=0,played=0)
            if code in new['leagues'] and group not in new['seasons']:
                new['seasons'][group]=dict(code=code,season=season,asOf=cat['asOf'],label=seasons[season]['label'],clubs={},rows=[],checked=None,partial=True)
            teams=seasons[season]['teams']
            def canonical_team(team):
                if team in teams:return team
                matches=[t for t in teams if team_key(code,t)==team_key(code,team)]
                return matches[0] if len(matches)==1 else team
            a,b=canonical_team(home),canonical_team(away)
            if a==b:a,b=home,away
            m=dict(id=group+'/d'+build['digest'](key+'|'+day)[:15],nativeId=key,code=code,season=season,date=day,utc=utc,
                   home=a,away=b,ft=ft,live=None,provider=provider,dailyOnly=True,sourceStatus=status)
            if checked:m['checkedAt']=iso(checked)
            if ft and (periods:=build['periods'](s,r,ft)):m['periods']=periods
            if (r.get('matchMetadata') or {}).get('homeAwayVerified') is not True:
                m['unverifiedSides']=True
            if code in new['leagues']:new['seasons'][group]['rows'].append(m)
            else:extra[group].append(m)
            touched.add(group)
            meta=seasons[season]
            meta['first']=min(day,meta['first'])
            meta['last']=max(day,meta['last'])
            meta['teams']=sorted(set(teams)|{a,b})
            meta['total']+=1
            meta['played']+=int(bool(ft))
            meta['dailyAdded']=meta.get('dailyAdded',0)+1
            locators[day][key]=m['id']
            links_by_id[day,primary]=m
            stats['dailyAdded']+=1
            add(m)
    for group in touched:
        if group in new['seasons']:
            new['seasons'][group]['rows'].sort(key=lambda m:(m['date'],m['utc'] or '~',m['id']))
    for code,meta in list(new['leagues'].items()):
        if not meta['seasons']:
            del new['leagues'][code]
            new['registry']=[r for r in new['registry'] if r['code']!=code]
    for (day,primary),game in links_by_id.items():
        for alias in by_primary.get(primary,[]):
            locators[day].setdefault(alias,game['id'])
    for day,key,primary,chosen in relocated:
        target=links_by_id.get((chosen,primary))
        if target:
            moved[day][key]=[chosen,target['id']]
            locators[chosen].setdefault(key,target['id'])
        else:
            dest=moved[chosen].get(key) or moved[chosen].get(primary)
            if not dest:raise ValueError('Missing rescheduled game '+key)
            moved[day][key]=dest
        stats['dailyMoved']+=1
    cat['reversedAliases']=sorted(reverse)
    stats['historyLinked']=sum(r['id'] in locators[d] or r['id'] in moved[d] for d,rows in history.items() for r in rows)
    return extra,locators,moved,review
