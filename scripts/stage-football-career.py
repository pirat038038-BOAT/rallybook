"""Materialize football club, player, transfer and appearance views from verified packets.
Each competition-season total remains distinct from the event log. Team IDs and
athlete IDs are ESPN soccer IDs. Unresolved local rows use scoped archive keys.
"""
from collections import defaultdict,Counter
from datetime import datetime,timedelta,timezone
from pathlib import Path
import json,gzip,re,unicodedata,hashlib,runpy
ROOT=Path(__file__).resolve().parents[1]
INSIGHTS=runpy.run_path(str(ROOT/'scripts/football-insights.py'))
DATA=ROOT/'data/football-profiles'
DIST=ROOT/'dist'
FEEDS={'E0':'eng.1','WSL':'eng.w.1','FAC':'eng.1','WFAC':'eng.w.1','SP1':'esp.1','D1':'ger.1','I1':'ita.1','F1':'fra.1'}
ALIASES=runpy.run_path(str(ROOT/'scripts/athletes.py'))['ALIASES']
def read(p):
    with gzip.open(p)as f:return json.load(f)
def write(folder,key,data,optional=False):
    body=gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),mtime=0,compresslevel=5)
    if len(body)>23000000:
        if optional:
            return False
        raise ValueError('football packet too large')
    (folder/('football-'+key+'.json.gz')).write_bytes(body)
    if not key.startswith(('sheet-','player-')):
        print('Football',key,len(body),flush=True)
    return True
ALIASES.update({'Wolves':'Wolverhampton Wanderers','Leicester':'Leicester City',
                'Norwich':'Norwich City','West Brom':'West Bromwich Albion','Luton':'Luton Town'})
# FA Cup short names checked against the corresponding match sheets.
FA_NAMES={n.split()[0]:n for n in ('Bradford City','Wycombe Wanderers','Cheltenham Town',
    'Colchester United','Mansfield Town','Exeter City','Grimsby Town','Oldham Athletic',
    'Stockport County','Rotherham United','Shrewsbury Town','Burton Albion','Wigan Athletic',
    'York City','Carlisle United','Luton Town','Crewe Alexandra','Plymouth Argyle')}
FA_NAMES['Bristol Rvs']='Bristol Rovers'
def norm(name):
    return ''.join(c for c in unicodedata.normalize('NFKD',name or '').casefold() if c.isalnum())
def local(*keys):
    return 'rb-'+hashlib.sha256(json.dumps(keys).encode()).hexdigest()[:20]
def unique(items):
    return next(iter(items)) if len(items)==1 else None
def bangkok(v):
    return datetime.fromisoformat(v.replace('Z','+00:00')).astimezone(timezone(timedelta(hours=7))).date().isoformat()
def scope(g):
    # Only de-duplicate across providers within the identical date, pair and score.
    return (g['day'],g['aId'],g['bId'],tuple(g['score']))
PLAYED=('starter','sub','played')
def lineup_role(p,has_xi,events):
    # Some sheets mark the entire squad SUB. A goal or an exit confirms
    # participation, but only a complete starting XI rules out a start.
    if p.get('starter'):return 'starter'
    if p.get('subIn') or p.get('in') is not None:return 'sub'
    if events or p.get('subOut') or p.get('out') is not None:
        return 'sub' if has_xi else 'played'
    if p.get('dnp'):return 'unused'
    return 'bench' if has_xi else 'listed'
def career_stats(roster):
    if not roster:return {}
    keys='apps subs goals assists shots onTarget yellow red saves conceded own'.split()
    return {k:n for k,n in zip(keys,roster) if type(n)==int and n>=0}
def event_in_play(event,status):
    # Several ESPN archives encode shoot-out goals as 120th-minute penalties.
    if not event.get('scoringPlay') or 'shootout' in str(event.get('type','')).lower():return False
    penalties='pen' in str(status).lower()
    if penalties and (event.get('penaltyKick') or 'penalty' in str(event.get('type','')).lower()):
        return str(event.get('clock','')).strip("'") not in ('','90','120')
    return True

def archived_espn(rows):
    for m in rows:
        q=m.get('matchMetadata') or {}
        if (m.get('status')!='completed' or m.get('sourceConflicts') or q.get('provider')!='ESPN'
            or q.get('homeAwayVerified') is not True or m.get('id')!='espn-football-'+str(q.get('eventId'))
            or q.get('start')!=m.get('start') or not q.get('start') or not q.get('lineups')):continue
        ids=q['teamIds']
        if ids!=[str(m['aId']),str(m['bId'])] or len(set(ids))!=2 or not all(k.isdigit() for k in ids):continue
        scores=m['score']
        if len(scores)!=2 or any(not str(n).isdigit() for n in scores):continue
        line=q['lineups']
        if len(line)!=2 or {t['teamId'] for t in line}!=set(ids):continue
        keys=[str(p['id']) for t in line for p in t['players']]
        if len(set(keys))!=len(keys) or not all(x.isdigit() for x in keys):continue
        games=[x.split('|') for x in m.get('tableKeys') or [] if re.fullmatch(r'ESPN\|soccer/[\w.\-]+\|\d{4}',x)]
        feed=games[0][1][7:] if len(games)==1 else ''
        players=[]
        for team in line:
            tid=team['teamId']
            for p in team['players']:
                events=[]
                for e in q.get('events') or []:
                    actors=e.get('athletes') or []
                    if not actors or str(actors[0].get('id'))!=str(p['id']):continue
                    if not event_in_play(e,m.get('statusDetail')):continue
                    if not e.get('ownGoal') and str(e.get('teamId'))!=tid:continue
                    kind='own' if e.get('ownGoal') else 'penalty' if e.get('penaltyKick') or 'Penalty' in e.get('type','') else 'goal'
                    events.append(dict(type=kind,minute=(e.get('clock') or '').strip("'")))
                role='starter' if p.get('starter') is True else 'sub' if events and p.get('starter') is False else 'bench' if p.get('starter') is False else 'listed'
                goals=sum(e['type']!='own' for e in events)
                players.append(dict(id=p['id'],name=p['name'],teamId=tid,role=role,events=events,goals=goals or None,position=p.get('position'),jersey=p.get('jersey')))
        venue=q.get('venue') or {}
        yield dict(id=str(q['eventId']),start=m['start'],a=m['a'],b=m['b'],aId=ids[0],bId=ids[1],score=list(map(int,scores)),
            season=games[0][2] if len(games)==1 else '',feed=feed,league=m.get('competition'),players=players,city=venue.get('city'),venue=venue.get('name'),
            source='https://www.espn.com/soccer/match/_/gameId/'+str(q['eventId']))
def player_seasons(games,logs,rows):
    # A recorded team sheet can outlive the club's roster feed. It never
    # supplies a season total. Preserve club, competition and edition identity.
    years={(tid,feed,str(label)[:4]):str(label).replace('-','/')
           for tid,label,feed,*_ in rows if label}
    records=Counter()
    for gi,side,stats in logs:
        g=games[gi]
        tid=g['bId' if side else 'aId']
        raw=str(g.get('season') or g['day'][:4]).replace('-','/')
        code=g['id'].partition('/')[0]
        feed=g.get('feed') or {'FAC':'eng.fa','WFAC':'eng.w.fa'}.get(code,FEEDS.get(code))
        year=years.get((tid,feed,raw[:4]),raw)
        if len(raw)>4 and len(year)>4 and year!=raw:
            year=raw
        records[tid,year]+=int(stats['role'] in PLAYED)
    return [[tid,year,num] for (tid,year),num in sorted(records.items())]


class Registry:
    def __init__(self):
        self.identity_conflicts=[]
        self.teams={};self.people={};self.totals=defaultdict(list);self.games=[];self.logs=defaultdict(list)
        self.appearance_names={}
        self.seen=set();self.matches=defaultdict(list);self.births=defaultdict(set)
        self.clubs=defaultdict(set);self.ids=defaultdict(set)
    def team(self,tid,name,feed=''):
        c=self.teams.setdefault(tid,dict(name=name,feeds=[],aliases=[]))
        if name!=c['name'] and name not in c['aliases']:c['aliases'].append(name)
        if feed and feed not in c['feeds']:c['feeds'].append(feed)
        if feed:self.clubs[(feed,norm(name))].add(tid)
        return c
    def person(self,pid,name,tid,**facts):
        p=self.people.setdefault(pid,dict(name=name,teams=[]))
        if tid not in p['teams']:p['teams'].append(tid)
        for k,v in facts.items():
            if v and not p.get(k):p[k]=v
        if facts.get('dob'):self.births[pid].add(facts['dob'])
        return p
    def rosters(self):
        for key,doc in sorted(read(DATA/'rosters.json.gz').items(),key=lambda x:x[0].split('/')[-1],reverse=True):
            feed,tid,year=key.split('/')
            self.team(tid,doc['name'],feed)
            for pid,raw in doc['players'].items():
                name,dob,nation,country,pos,shirt,height,weight,photo,stats=raw
                self.person(pid,name,tid,dob=dob,nation=nation,country=country,pos=pos,height=height,weight=weight,photo=photo)
                self.ids[tid,year,norm(name)].add(pid)
                self.totals[pid].append([tid,doc['season'],feed,shirt,pos,career_stats(stats),doc['checked'],year])
        for k,rec in read(DIST/'football-rosters.json.gz').get('teams',{}).items():
            tid=str(rec['teamId']);feed=rec['feed'].removeprefix('soccer/')
            if k!=rec['feed']+'|'+tid or not tid.isdigit():continue
            self.team(tid,rec['name'],feed)
            for p in rec['players']:
                pid=str(p['id']);dob=(p.get('dateOfBirth') or '')[:10]
                if not pid.isdigit():continue
                h=re.fullmatch(r"(\d)' (\d+)\"",p.get('displayHeight') or '')
                w=re.fullmatch(r'(\d+) lbs',p.get('displayWeight') or '')
                self.person(pid,p['displayName'],tid,dob=dob,nation=p.get('nationality'),pos=p.get('position'),
                    height=round((int(h[1])*12+int(h[2]))*2.54) if h else None,weight=round(int(w[1])*.453592) if w else None)
                self.totals[pid].append([tid,'',feed,p.get('jersey'),p.get('position'),{},(rec.get('checkedAt') or '')[:10],''])
        for k,v in read(ROOT/'data/athletes/rosters.json.gz').items():
            if not k.startswith('soccer/'):continue
            _,feed,_,tid=k.split('/')
            self.team(tid,v[0],feed)
            for pid,name,dob,nation,country,pos,shirt in v[2]:
                if not pid:continue
                self.person(pid,name,tid,dob=dob,nation=nation,country=country,pos=pos)
                if not any(r[0]==tid and r[7]==str(v[1]) for r in self.totals[pid]):
                    self.totals[pid].append([tid,str(v[1]),feed,shirt,pos,{},'',str(v[1])])
    def add(self,g):
        if g['id'] in self.seen:return
        self.seen.add(g['id'])
        records=g.pop('players')
        gi=len(self.games)
        for k in 'ab':self.team(g[k+'Id'],g[k],g.get('feed'))
        ids=Counter(str(p['id']) for p in records)
        for side,tid in enumerate((g['aId'],g['bId'])):
            team=[p for p in records if str(p['teamId'])==tid]
            # Some continental reports list the scored goals with minutes but
            # omit the total. Retain only positive evidence, never infer zero.
            for p in team:
                scored=sum(e['type'] in ('goal','penalty') for e in p.get('events') or [])
                if scored and p.get('goals') is None and p['role'] in PLAYED:
                    p['goals']=scored
            if sum(p.get('goals') or 0 for p in team)>int(g['score'][side]):
                # Exclude unresolved counts rather than allocating excess goals by guesswork.
                for p in team:p.pop('goals',None);p.pop('events',None)
        for p in records:
            pid=str(p['id']);tid=str(p['teamId'])
            if ids[pid]!=1 or not p.get('name') or tid not in (g['aId'],g['bId']):continue
            self.appearance_names[pid,tid]=p['name']
            self.person(pid,p['name'],tid,pos=p.get('position'))
            row={k:v for k,v in p.items() if k in ('role','enter','exit','goals','assists','yellow','red','shots','own','events','jersey','minutes','saves','conceded','onTarget','position','rating') and v!=None and v!=[]}
            if p.get('subEvidence')=='event':row['subEvidence']='event'
            self.logs[pid].append([gi,int(tid==g['bId']),row])
        self.matches[scope(g)].append(gi)
        self.games.append(g)
    def local_games(self):
        cat=read(DIST/'center/data/catalog/FB.json.gz')
        for code,l in cat['leagues'].items():
            feed=FEEDS.get(code,'')
            for yr,meta in l['seasons'].items():
                path=DIST/'center/data/details'/code/(yr+'.json.gz')
                if not path.is_file():continue
                for g in read(path)['games'].values():
                    if not g.get('ft') or not (g.get('lineups') or g.get('ref') or (g.get('stadium') and not g.get('groundEstimate'))):continue
                    names=[g.get('home'),g.get('away')]
                    if not all(names):continue
                    # Lower-division FA Cup opponents may only be registered under the cup.
                    sources=('eng.fa',feed,code) if code=='FAC' else (feed,code)
                    tids=[]
                    for t in names:
                        canonical=FA_NAMES.get(t,t) if code=='FAC' else t
                        candidates=(unique(self.clubs.get((src,norm(alias)),set()))
                                    for src in sources for alias in (canonical,ALIASES.get(t,t),t))
                        tids.append(next(filter(None,candidates),None) or local(l['country'],l['gender'],t))
                    stage=dict(day=g['date'],id=g['id'],aId=tids[0],bId=tids[1],a=names[0],b=names[1],score=g.get('et') or g['ft'],league=l['name'],season=meta['label'],
                        venue=g.get('stadium') if not g.get('groundEstimate') else None,referee=g.get('ref'),attendance=g.get('attendance'),
                        source='/sports-center.html?sport=FB&day='+g['date']+'&game='+g['id'],players=[])
                    # Do not append a second match if the supplemental source covers the same game.
                    pair=self.matches.get(scope(stage))
                    if pair:
                        other=self.games[pair[0]]
                        # A new detailed report can replace an earlier local match.
                        # Retain bookmarked IDs only on a unique fixture match.
                        if len(pair)==1 and stage['id']!=other['id']:
                            other.setdefault('archiveIds',[]).append(stage['id'])
                        if len(pair)==1:
                            INSIGHTS['local_game'](other,g)
                        for k in ('referee','venue','attendance'):
                            if not other.get(k) and stage.get(k):
                                other[k]=stage[k]
                                if k=='referee':other['refereeSource']=stage['source']
                        continue
                    for side,group in enumerate((g.get('lineups') or [])[:2]):
                        if not group:continue
                        tid=tids[side];year=meta['label'][:4]
                        ev=g.get('events') or []
                        goals=[e for e in ev if e['side']==side and e.get('type') in ('goal','penalty','own')]
                        complete=len(goals)==stage['score'][side]
                        has_xi=sum(bool(r.get('starter')) for r in group)==11
                        for p in group:
                            name=p.get('name')
                            if not name:continue
                            pid=unique(self.ids.get((tid,year,norm(name)),set())) or local(tid,name)
                            events=[dict(minute=str(e.get('time') or e.get('minute') or ''),type=e['type']) for e in ev if e.get('name')==name and
                                    ((e['type']=='own' and e['side']!=side) or (e['side']==side and e['type'] in ('goal','penalty')))]
                            role=lineup_role(p,has_xi,events)
                            count=sum(e['type']!='own' for e in events)
                            stage['players'].append(dict(id=pid,name=name,teamId=tid,position=p.get('pos'),jersey=p.get('number'),role=role,enter=p.get('in'),exit=p.get('out'),
                                events=events,goals=count if complete or count else None,assists=sum(e.get('other')==name for e in goals if e['type']=='goal') or None))
                    if not stage['players'] and not stage.get('referee') and not stage.get('venue'):continue
                    INSIGHTS['local_game'](stage,g)
                    self.add(stage)
    def disambiguate(self):
        # Some match sheets reuse an ESPN ID for a namesake at a different
        # club. Keep verified team registrations, isolate unsupported careers.
        for pid,rows in list(self.logs.items()):
            if pid.startswith('rb-'):continue
            days=defaultdict(set)
            for i,side,_ in rows:
                g=self.games[i]
                days[g['day']].add(g['bId' if side else 'aId'])
            conflicts={t for sides in days.values() if len(sides)>1 for t in sides}
            for tid in self.people[pid]['teams']:
                name=self.appearance_names.get((pid,tid))
                if name and norm(name)!=norm(self.people[pid]['name']):conflicts.add(tid)
            if not conflicts:continue
            registered={r[0] for r in self.totals.get(pid,[])}
            if len(registered&conflicts)==1:conflicts-=registered
            retained=[]
            for i,side,stats in rows:
                tid=self.games[i]['bId' if side else 'aId']
                if tid not in conflicts:retained.append([i,side,stats]);continue
                key=local('espn-lineup',pid,tid)
                self.identity_conflicts.append((pid,tid,self.appearance_names[pid,tid],'แยกชื่อหรือสโมสรที่ขัดแย้งกับรหัสเดิม'))
                self.person(key,self.appearance_names[pid,tid],tid)
                self.logs[key].append([i,side,stats])
            self.people[pid]['teams']=[tid for tid in self.people[pid]['teams'] if tid not in conflicts or tid in registered]
            if not self.people[pid]['teams']:
                del self.people[pid];del self.logs[pid]
            else:self.logs[pid]=retained
    def build(self):
        self.rosters()
        if (DATA/'clubs.json.gz').exists():
            for tid,c in read(DATA/'clubs.json.gz').items():
                self.team(tid,c['name'],FEEDS.get(c.get('league')))['club']=c
                if c.get('archiveName'):
                    self.team(tid,c['archiveName'])
                    for feed in self.teams[tid]['feeds']:
                        self.clubs[feed,norm(c['archiveName'])].add(tid)
                    self.clubs[c.get('league'),norm(c['archiveName'])].add(tid)
        for tid,details in INSIGHTS['read'](DATA/'grounds.json.gz').items():
            venue=self.teams.get(tid,{}).get('club',{}).get('stadium') or {}
            if venue.get('name')==details.get('name'):
                venue['details']=details
        # Load in priority order, keeping fixtures with confirmed starting XIs first.
        history=read(DIST/'sports-detail/football/history.json.gz')['matches']
        def feeds():
            if (DATA/'games.json.gz').exists():
                yield from read(DATA/'games.json.gz')['games']
            yield from runpy.run_path(str(ROOT/'scripts/football-career-archive.py'))['rows'](DATA)
            yield from archived_espn(history)
        for g in feeds():
            g['day']=bangkok(g['start']);g['id']=str(g['id'])
            self.add(g)
        self.local_games()
        self.disambiguate()
        if (DATA/'open.json.gz').exists():
            runpy.run_path(str(ROOT/'scripts/football-career-open.py'))['apply'](self)
        runpy.run_path(str(ROOT/'scripts/football-asa.py'))['apply'](self)
        INSIGHTS['enrich'](self,history)
        for extension in ('football-prior-positions','football-markets'):
            runpy.run_path(str(ROOT/'scripts'/(extension+'.py')))['enrich'](self.games)
        del history
        profiles=read(DATA/'transfers.json.gz')
        profiles['players']={k:v for k,v in profiles['players'].items() if k in self.people and self.births[k]=={v['dob']}}
        for pid,p in self.people.items():
            if len(self.births[pid])>1:p.pop('dob',None)
            if pid in profiles['players']:
                b=profiles['players'][pid]
                if b.get('photo'):p['portrait']=b['photo']
                if b.get('position'):p['detail']=b['position']
                if b.get('transfers'):p['moves']=len(b['transfers'])
            if pid in self.logs:
                p['sheets']=player_seasons(self.games,self.logs[pid],self.totals.get(pid,[]))
                p['played']=sum(row[2] for row in p['sheets'])
        return profiles
def player_bucket(pid,size):
    # The ID space is decimal digits or scoped ASCII archive IDs.
    result=0
    for c in pid:
        result=(31*result+ord(c))%size
    return result


def stage_logs(folder,reg):
    # The two projections keep a profile or match report cheap on mobile.
    # Don't let a cached positional index refer to a different game after a refresh.
    generation=hashlib.sha256(json.dumps([g['id'] for g in reg.games],separators=(',',':')).encode()).hexdigest()[:20]
    count=max(16,(sum(map(len,reg.logs.values()))+24999)//25000)
    players=[{} for _ in range(count)]
    sheets=[defaultdict(list) for _ in range(count)]
    for pid,appearances in reg.logs.items():
        players[player_bucket(pid,count)][pid]=appearances
        for gi,side,stat in appearances:
            sheets[gi%count][gi].append([pid,side,stat])
    for i in range(count):
        write(folder,'player-'+str(i),dict(generation=generation,logs=players[i]))
        write(folder,'sheet-'+str(i),dict(generation=generation,sheets=sheets[i]))
    write(folder,'fixtures',dict(generation=generation,games=reg.games))
    return {'count':count,'generation':generation}


def report_days(games):
    # Only provider event IDs and verified local aliases. Never match by team names alone.
    days=defaultdict(list)
    for g in games:
        for key in (g['id'],*g.get('archiveIds',[])):
            if key.isdigit() or '/' in key:
                days[g['day']].append(key)
    return days


def stage(public):
    folder=public/'center/data/athletes'
    folder.mkdir(parents=True,exist_ok=True)
    reg=Registry();profiles=reg.build()
    packets=stage_logs(folder,reg)
    write(folder,'days',report_days(reg.games))
    # Legacy all-in-one download for older clients while it fits on the free plan.
    packets['legacy']=sum(map(len,reg.logs.values()))<1500000 and write(
        folder,'games',dict(games=reg.games,logs=reg.logs),optional=True)
    index=dict(teams=reg.teams,people=reg.people,totals=reg.totals,packets=packets)
    # Verify both fixture and player identities before release. Report coverage
    # against explicit season totals only, with no cross-club compensation.
    audit=runpy.run_path(str(ROOT/'scripts/audit-football-appearances.py'))['audit']
    quality=runpy.run_path(str(ROOT/'scripts/football-quality.py'))
    watch=quality['watchlist']()
    report,clubs,tracked=audit(index,dict(games=reg.games,logs=reg.logs),keep_players=False,watch=watch)
    index['coverage']={k:report[k] for k in ('profiles','playersWithPlayed','matchesWithSheets',
        'teamsWithSheets','competitionsWithSheets','confirmed','covered','expected','coverage','gap','excess')}
    write(folder,'index',index)
    write(folder,'transfers',profiles)
    evidence=quality['record'](index,clubs,reg,audit.__globals__,index['coverage'])
    evidence['recovery']=quality['recovery'](watch,tracked)
    write(folder,'quality',evidence)
    runpy.run_path(str(ROOT/'scripts/football-profile-evidence.py'))['stage'](folder,profiles)
    print('Football data',len(reg.teams),len(reg.people),len(reg.games),sum(map(len,reg.logs.values())),len(profiles['players']),flush=True)
if __name__=='__main__':
    import sys
    stage(Path(sys.argv[1]))
