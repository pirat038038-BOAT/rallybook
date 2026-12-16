"""Bounded TennisExplorer career-high collection; no career dates are inferred."""
import datetime as dt
import gzip
import json
import pathlib
import re
import runpy
from collections import Counter
import time
import unicodedata
import urllib.error
import urllib.request
from lxml import html

ROOT=pathlib.Path(__file__).resolve().parents[1]
D=ROOT/'dist'
OUT=D/'career-high.json'
MARKET=ROOT/'data/market-refresh-state.json.gz'
BASE='https://www.tennisexplorer.com/player/'
DAILY_PRIORITY_DAYS=30
def url_key(value):
    if not isinstance(value,str):return None
    clean=value.split('?')[0].rstrip('/')+'/'
    return clean if re.fullmatch(r'https://www\.tennisexplorer\.com/player/[a-z0-9-]+/',clean) else None

def name_key(value):
    normalized=unicodedata.normalize('NFKD',str(value).casefold())
    return sorted(re.findall(r'[^\W_]+',''.join(c for c in normalized if not unicodedata.combining(c))))

def parse_identity(body,player,tour,url):
    if not url_key(url) or url_key(player.get('explorerUrl') or player.get('profileUrl'))!=url:
        raise ValueError('Exact profile URL required')
    doc=html.fromstring(body)
    boxes=doc.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," plDetail ")]')
    if len(boxes)!=1:raise ValueError('Profile block not unique')
    box=boxes[0]
    names=box.xpath('.//h3')
    if len(names)!=1 or not name_key(player.get('name','')) or name_key(names[0].text_content())!=name_key(player.get('name','')):
        raise ValueError('Player name mismatch')
    line=' '.join(' '.join(box.itertext()).split())
    sexes=re.findall(r'\bSex:\s*(man|woman)\b',line,re.I)
    if len(re.findall(r'\bSex\s*:',line,re.I))!=1 or len(sexes)!=1:raise ValueError('Player tour missing or ambiguous')
    observed_tour='women' if sexes[0].lower()=='woman' else 'men'
    if tour is not None and tour!=observed_tour:raise ValueError('Player tour mismatch')
    tour=observed_tour
    births=re.findall(r'\bAge:\s*\d+\s*\((\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\)',line)
    if len(re.findall(r'\bAge\s*:',line,re.I))>1 or len(births)>1:raise ValueError('Ambiguous birth date')
    dob=None
    if births:
        day,month,year=map(int,births[0])
        born=dt.date(year,month,day)
        if not dt.date(1900,1,1)<=born<=dt.datetime.now(dt.timezone.utc).date():raise ValueError('Invalid birth date')
        dob=born.isoformat()
    if player.get('birthDate') and player['birthDate']!=dob:raise ValueError('Birth date mismatch')
    return {'provider':'TennisExplorer','source':url,'name':player['name'],'birthDate':dob,'tour':tour},line

def profile_country(line,codes):
    """Use only a single explicit Country label in the verified profile block."""
    if len(re.findall(r'\bCountry\s*:',line,re.I))!=1:return None
    found=re.search(r'\bCountry\s*:\s*(.*?)\s*(?=Height\s*/\s*Weight\s*:|Age\s*:|Current\s*/\s*Highest\s+rank\s*-|Sex\s*:|Plays\s*:|$)',line,re.I)
    if not found:return None
    raw=found[1].strip()
    if not raw or not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ .’'-]+",raw):return None
    key=re.sub(r'[^a-z]','',''.join(ch for ch in unicodedata.normalize('NFKD',raw.casefold()) if not unicodedata.combining(ch)))
    code=codes.get(key)
    return code if isinstance(code,str) and re.fullmatch(r'[A-Z]{2}',code) else None

def profile_fields(line):
    """Explicit physical values only; never infer from rankings or names."""
    out={}
    h=re.findall(r'Height\s*/\s*Weight:\s*(\d{2,3})\s*cm\b',line,re.I)
    w=re.findall(r'Height\s*/\s*Weight:\s*(?:\d{2,3}\s*cm|-)\s*/\s*(\d{2,3}(?:\.\d+)?)\s*kg\b',line,re.I)
    hand=re.findall(r'\bPlays:\s*(left|right)\b',line,re.I)
    if len(re.findall(r'Height\s*/\s*Weight\s*:',line,re.I))==1:
        if len(h)==1 and 100<=int(h[0])<=250:out['heightCm']=int(h[0])
        if len(w)==1 and 25<=float(w[0])<=200:out['weightKg']=float(w[0])
    if len(re.findall(r'\bPlays\s*:',line,re.I))==1 and len(hand)==1:out['hand']=hand[0].lower()
    return out

def parse(body,player,tour,url,allow_empty=False):
    identity,line=parse_identity(body,player,tour,url)
    records={}
    for kind in ('singles','doubles'):
        matches=re.findall(r'Current\s*/\s*Highest\s+rank\s*-\s*'+kind+r'\s*:\s*(\d+\.?|-)\s*/\s*(\d+\.?|-)',line,re.I)
        if len(matches)!=1:continue
        current,high=matches[0]
        if high=='-':continue
        rank=int(high.rstrip('.'))
        if not 1<=rank<=100000:continue
        if current!='-' and not rank<=int(current.rstrip('.')):continue
        records[kind]={'rank':rank,'date':None,'dateBasis':'not provided by TennisExplorer profile'}
    if not records and not allow_empty:raise ValueError('No explicit career high')
    physical=profile_fields(line)
    try:codes=json.loads((ROOT/'scripts/data/country-codes.json').read_text())
    except (OSError,ValueError):codes={}
    country=profile_country(line,codes if isinstance(codes,dict) else {})
    if country:physical['country']=country
    result={**identity,'records':records,'physical':physical}
    # Distinguish omission/explicit blank from a present but unparseable or ambiguous field.
    if allow_empty:
        absent=[]
        if not re.search(r'Height\s*/\s*Weight\s*:',line,re.I):
            absent.extend(('heightCm','weightKg'))
        elif len(re.findall(r'Height\s*/\s*Weight\s*:',line,re.I))==1:
            if re.search(r'Height\s*/\s*Weight:\s*-\s*/',line,re.I):absent.append('heightCm')
            if re.search(r'Height\s*/\s*Weight:\s*(?:\d{2,3}\s*cm|-)\s*/\s*-(?=\s|$)',line,re.I):absent.append('weightKg')
        if not re.search(r'\bPlays\s*:',line,re.I) or (len(re.findall(r'\bPlays\s*:',line,re.I))==1 and re.search(r'\bPlays:\s*-(?=\s|$)',line,re.I)):absent.append('hand')
        if not re.search(r'\bCountry\s*:',line,re.I) or (len(re.findall(r'\bCountry\s*:',line,re.I))==1 and re.search(r'\bCountry:\s*-(?=\s|$)',line,re.I)):absent.append('country')
        result['_absentPhysical']=absent
    return result

def roster(cohorts=None):
    candidates={}
    if cohorts is None:cohorts={}
    for filename,var,tour in [('players.js','players','women'),('male-data.js','malePlayers','men')]:
        raw=(D/filename).read_text()
        for suffix in ('','25'):
            found=re.search(r'const '+var+suffix+r'=(.*?);\n',raw)
            if not found:continue
            for p in json.loads(found[1]):
                url=url_key(p.get('explorerUrl') or p.get('profileUrl'))
                if url:
                    candidates.setdefault(url,(p,tour))
                    cohorts.setdefault(url,'singlesDirectory')
    # Include separately indexed doubles specialists where an exact URL exists.
    idx=D/'doubles-data/index.json.gz'
    if idx.exists():
        for p in json.loads(gzip.decompress(idx.read_bytes()))['players'].values():
            url=url_key(p.get('url'))
            if url and p.get('name'):
                cohorts.setdefault(url,'doublesOnly')
                candidates.setdefault(url,({'name':p['name'],'explorerUrl':url,'birthDate':p.get('birthDate'),'rank':(p.get('ranking') or {}).get('rank')},p.get('gender') if p.get('gender') in ('men','women') else None))
    # The career archive also contains historical and unranked players missing
    # from both current singles and doubles directories.
    idx=D/'careers/index.json.gz'
    if idx.exists():
        for p in json.loads(gzip.decompress(idx.read_bytes()))['players'].values():
            url=url_key(p.get('url'))
            tour=(p.get('native') or {}).get('gender') or p.get('gender')
            if url and p.get('name'):
                cohorts.setdefault(url,'careerOnly')
                candidates.setdefault(url,({'name':p['name'],'explorerUrl':url,'birthDate':p.get('birthDate')},tour if tour in ('men','women') else None))
    return candidates

def daily_roster_candidates(candidates,folder,day,cohorts=None):
    """Admit new daily participants to the profile lookup queue, not to confirmed ranks."""
    observations={}
    rejected=0
    for offset in range(DAILY_PRIORITY_DAYS+1):
        date=(day+dt.timedelta(days=offset)).isoformat()
        try:doc=json.loads(gzip.decompress((folder/(date+'.json.gz')).read_bytes()))
        except (OSError,EOFError,ValueError):continue
        if not isinstance(doc,dict) or doc.get('date')!=date or not isinstance(doc.get('players'),dict) or not isinstance(doc.get('events'),dict) or not isinstance(doc.get('matches'),list):continue
        grouped={}
        for row in doc['matches']:
            if isinstance(row,list) and len(row)>=17 and isinstance(row[0],str):grouped.setdefault(row[0],[]).append(row)
        for mid,rows in grouped.items():
            row=rows[0]
            if not re.fullmatch(r'te-\d+',mid) or any(x!=row for x in rows) or row[10] not in ('singles','doubles') or row[5] not in ('scheduled','live','completed','retired','unconfirmed'):continue
            proof=row[16]
            if not isinstance(proof,dict) or proof.get('participantKeys')!=row[3:5] or proof.get('matchLocalDate')!=date or proof.get('catalogueTournamentConflict'):continue
            event=doc['events'].get(row[2],{}) if isinstance(row[2],str) else {}
            if not isinstance(event,dict):continue
            declared={g for g in (row[15],event.get('gender')) if g in ('men','women','mixed')}
            if len(declared)>1 or (row[10]=='singles' and 'mixed' in declared):continue
            gender=next(iter(declared),None)
            # The canonical fixture keys prove both sides are distinct. A
            # missing profile object on one side must not block a fully
            # bound opposite side from the lookup queue.
            expected_sides=[]
            for key in row[3:5]:
                if not isinstance(key,str):break
                pattern=r'player/([a-z0-9-]+)' if row[10]=='singles' else r'doubles-team/([a-z0-9-]+)/([a-z0-9-]+)'
                match=re.fullmatch(pattern,key)
                if not match:break
                expected_sides.append({'https://www.tennisexplorer.com/player/'+v+'/' for v in match.groups()})
            expected_count=1 if row[10]=='singles' else 2
            if len(expected_sides)!=2 or any(len(x)!=expected_count for x in expected_sides) or expected_sides[0]&expected_sides[1]:continue
            members=[]
            for key,expected in zip(row[3:5],expected_sides):
                side=doc['players'].get(key,{})
                if not isinstance(side,dict):continue
                raw=side.get('url')
                if not isinstance(raw,str) or raw.rstrip('/')!='https://www.tennisexplorer.com/'+key:continue
                if row[10]=='singles':
                    if url_key(raw) not in expected:continue
                    members.append(side)
                else:
                    team=side.get('members')
                    if not isinstance(team,list) or len(team)!=2 or not all(isinstance(m,dict) for m in team):continue
                    if {url_key(m.get('url')) for m in team}!=expected:continue
                    members.extend(team)
            urls=[url_key(m.get('url')) for m in members]
            if not urls or None in urls or len(set(urls))!=len(urls):continue
            for u,m in zip(urls,members):
                if u in candidates:continue
                name=m.get('name')
                # Initials and display aliases are insufficient for a new identity.
                if not isinstance(name,str) or len(name_key(name))<2 or any(len(t)<2 for t in name_key(name)):rejected+=1;continue
                tour=m.get('gender') if m.get('gender') in ('men','women') else gender if gender in ('men','women') else None
                if gender in ('men','women') and tour!=gender:rejected+=1;continue
                dob=m.get('birthDate')
                if dob and not valid_date(dob,day):rejected+=1;continue
                observations.setdefault(u,[]).append((name,tour,dob))
    result=dict(candidates);conflicts=0;added=0
    for u,items in sorted(observations.items()):
        names={tuple(name_key(x[0])) for x in items}
        tours={x[1] for x in items if x[1]};births={x[2] for x in items if x[2]}
        if len(names)!=1 or len(tours)>1 or len(births)>1:conflicts+=1;continue
        result[u]=({'name':items[0][0],'explorerUrl':u,'birthDate':next(iter(births),None)},next(iter(tours),None))
        if cohorts is not None:cohorts.setdefault(u,'dailyOnly')
        added+=1
    return result,{'addedProfiles':added,'conflictingProfiles':conflicts,'rejectedObservations':rejected,'scope':'today and next 30 days; exact retained daily fixture and individually bound side profile URLs; candidate only, requires source profile verification'}

def validated_record(record,player,tour,url):
    """Count only retained evidence still bound to the current roster identity."""
    if not isinstance(record,dict) or record.get('source')!=url or record.get('provider')!='TennisExplorer':return {}
    if record.get('tour') not in ('men','women') or (tour and record['tour']!=tour):return {}
    if not name_key(player.get('name','')) or name_key(record.get('name',''))!=name_key(player['name']):return {}
    if player.get('birthDate') and record.get('birthDate')!=player['birthDate']:return {}
    rows=record.get('records')
    if not isinstance(rows,dict):return {}
    return {k:v for k,v in rows.items() if k in ('singles','doubles') and isinstance(v,dict) and type(v.get('rank')) is int and 1<=v['rank']<=100000}

def retain_partial_physical(record,previous_identity,previous_rank,player,tour,url):
    """Carry missing fields only from the same verified full-date identity and unambiguous evidence."""
    retained=0
    if not verified_profile_identity(record,player,tour,url) or not record.get('birthDate'):return retained
    physical=record.get('physical',{})
    if not isinstance(physical,dict):return retained
    prior=[r for r in (previous_identity,previous_rank) if verified_profile_identity(r,player,tour,url) and r.get('birthDate')==record['birthDate'] and r.get('tour')==record['tour']]
    for k in record.pop('_absentPhysical',[]):
        if k in physical or k not in ('heightCm','weightKg','hand','country'):continue
        values=set()
        for r in prior:
            fields=r.get('physical',{})
            if not isinstance(fields,dict):continue
            v=fields.get(k)
            valid=v in ('left','right') if k=='hand' else isinstance(v,str) and bool(re.fullmatch(r'[A-Z]{2}',v)) if k=='country' else type(v) in (int,float) and (100<=v<=250 if k=='heightCm' else 25<=v<=200)
            if valid:values.add(v)
        if len(values)==1:
            physical[k]=next(iter(values));retained+=1
    return retained

def verified_profile_identity(record,player,tour,url):
    if not isinstance(record,dict) or record.get('source')!=url or record.get('provider')!='TennisExplorer':return False
    if record.get('tour') not in ('men','women') or (tour and record['tour']!=tour):return False
    if not name_key(player.get('name','')) or name_key(record.get('name',''))!=name_key(player['name']):return False
    return not player.get('birthDate') or player['birthDate']==record.get('birthDate')

def recover_identities(candidates,identities,records):
    """Only explicit profile identity evidence may resolve an unconfirmed roster entry."""
    stats={'unconfirmedBefore':0,'resolvedMen':0,'resolvedWomen':0,'unconfirmedAfter':0,'conflicts':0}
    resolved={}
    for url,(player,tour) in candidates.items():
        if tour is None:stats['unconfirmedBefore']+=1
        eligible=[r for r in (identities.get(url),records.get(url)) if verified_profile_identity(r,player,tour,url)]
        tours={r['tour'] for r in eligible}
        births={r['birthDate'] for r in eligible if r.get('birthDate')}
        if len(tours)>1 or len(births)>1:
            stats['conflicts']+=1
        elif eligible:
            if tour is None:
                tour=eligible[0]['tour']
                stats['resolvedMen' if tour=='men' else 'resolvedWomen']+=1
            if not player.get('birthDate') and births:player={**player,'birthDate':next(iter(births))}
        if tour is None:stats['unconfirmedAfter']+=1
        resolved[url]=(player,tour)
    return resolved,stats

def wta_physical_evidence(candidates,official,folder,today):
    """Use exact local WTA IDs plus matching names and birth dates, never name-only joins."""
    import runpy
    parse_fields=runpy.run_path(str(ROOT/'scripts/wta-physical-fields.py'))['physical_fields']
    ids={};ambiguous=set();output={};conflicts=set()
    stats={'publications':0,'matchedProfiles':0,'profilesWithMeasurements':0,'fields':{'heightCm':0,'weightKg':0},'conflicts':0}
    for url,(p,tour) in candidates.items():
        if tour!='women' or p.get('wtaIdentityConflict') or not p.get('birthDate') or not valid_date(p['birthDate'],today) or not str(p.get('id','')).isdigit():continue
        pid=str(p['id'])
        if pid in ids:ambiguous.add(pid)
        ids[pid]=(url,p)
    for pid in ambiguous:ids.pop(pid,None)
    matched=set()
    def add(pid,name,birth,physical,source):
        if pid not in ids:return
        url,p=ids[pid]
        if birth!=p['birthDate'] or not name_key(p.get('name','')) or name_key(name)!=name_key(p['name']):return
        matched.add(url)
        for k,v in physical.items():
            if k not in ('heightCm','weightKg') or type(v) not in (int,float) or not (100<=v<=250 if k=='heightCm' else 25<=v<=200):continue
            prior=output.setdefault(url,{})
            if k in prior and prior[k]['value']!=v:conflicts.add((url,k))
            else:prior[k]={'value':v,'source':source}
    for key,r in official.items():
        if not isinstance(r,dict) or not key.startswith('women:') or r.get('provider')!='WTA':continue
        pid=key.removeprefix('women:')
        if pid not in ids or r.get('explorerUrl')!=ids[pid][0]:continue
        source=r.get('source','')
        if not isinstance(source,str) or not re.fullmatch(r'https://www\.wtatennis\.com/players/'+re.escape(pid)+r'/[^/?#]+/stats',source):continue
        physical=r.get('physical',{})
        if isinstance(physical,dict):add(pid,r.get('name'),r.get('birthDate'),physical,'verified WTA profile')
    for file in sorted(folder.glob('*.json.gz')):
        day=file.name.removesuffix('.json.gz')
        if not valid_date(day,today):continue
        try:rows=json.loads(gzip.decompress(file.read_bytes()))
        except (OSError,EOFError,ValueError):continue
        if not isinstance(rows,list):continue
        stats['publications']+=1
        for r in rows:
            if not isinstance(r,dict) or str(r.get('rankedAt',''))[:10]!=day or not isinstance(r.get('player'),dict):continue
            p=r['player']
            add(str(p.get('id')),p.get('fullName'),str(p.get('dateOfBirth',''))[:10],parse_fields(p),'retained WTA ranking feed')
    for url,k in conflicts:output[url].pop(k,None)
    output={u:r for u,r in output.items() if r}
    stats['matchedProfiles']=len(matched);stats['profilesWithMeasurements']=len(output);stats['conflicts']=len(conflicts)
    for k in stats['fields']:stats['fields'][k]=sum(k in r for r in output.values())
    return output,stats

def wikidata_measurements(candidates,state):
    records=state.get('records',{}) if isinstance(state,dict) else {}
    if not isinstance(records,dict):return {}
    by_qid={};by_provider={}
    for url,r in records.items():
        if url not in candidates or not isinstance(r,dict):continue
        p,t=candidates[url]
        qid=r.get('qid');pid=r.get('providerId')
        if t not in ('men','women') or r.get('tour')!=t or not isinstance(qid,str) or not re.fullmatch(r'Q[1-9]\d*',qid):continue
        if t=='women' and (p.get('wtaIdentityConflict') or not str(p.get('id','')).isdigit() or pid!=str(p['id'])):continue
        if t=='men' and (not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9]{4,8}',pid)):continue
        if t=='men' and (p.get('atpIdentityConflict') or (p.get('atpId') and pid.upper()!=str(p['atpId']).upper())):continue
        by_qid.setdefault(qid,set()).add(url)
        by_provider.setdefault((t,pid.upper()),set()).add(url)
    output={}
    for url,r in records.items():
        if url not in candidates or not isinstance(r,dict):continue
        p,t=candidates[url]
        qid=r.get('qid')
        if not isinstance(qid,str) or not re.fullmatch(r'Q[1-9]\d*',qid) or len(by_qid.get(qid,()))!=1:continue
        if t not in ('men','women') or r.get('source')!=url or r.get('tour')!=t or r.get('license')!='CC0' or not p.get('birthDate') or p['birthDate']!=r.get('birthDate') or not name_key(p.get('name','')) or name_key(p['name'])!=name_key(r.get('name','')):continue
        pid=r.get('providerId')
        if t=='women' and (p.get('wtaIdentityConflict') or not str(p.get('id','')).isdigit() or pid!=str(p['id'])):continue
        if t=='men' and (not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9]{4,8}',pid)):continue
        if t=='men' and (p.get('atpIdentityConflict') or (p.get('atpId') and pid.upper()!=str(p['atpId']).upper())):continue
        if len(by_provider.get((t,pid.upper()),()))!=1:continue
        fields=r.get('fields')
        if not isinstance(fields,dict):continue
        values={}
        for k,v in fields.items():
            if k in ('heightCm','weightKg'):
                if type(v) not in (int,float) or not (100<=v<=250 if k=='heightCm' else 25<=v<=200):continue
            elif k=='hand':
                if v not in ('left','right'):continue
            elif k=='country':
                if not isinstance(v,str) or not re.fullmatch(r'[A-Z]{2}',v):continue
            else:continue
            values[k]={'value':v,'source':'matched Wikidata CC0'}
        if values:output[url]=values
    return output

def doubles_country_evidence(candidates,index_path,today):
    """Use explicit country codes from the local doubles index, never event hosts."""
    import hashlib
    try:index=json.loads(gzip.decompress(index_path.read_bytes()))
    except (OSError,EOFError,ValueError):return {}
    if not isinstance(index,dict) or not isinstance(index.get('players'),dict):return {}
    result={}
    for url,(p,tour) in candidates.items():
        pid=hashlib.sha256(url.encode()).hexdigest()[:20]
        r=index['players'].get(pid)
        if not isinstance(r,dict) or r.get('url')!=url or r.get('id')!=pid:continue
        if tour not in ('men','women') or r.get('gender')!=tour:continue
        if not name_key(p.get('name','')) or name_key(r.get('name',''))!=name_key(p['name']):continue
        # Require matching full DOB; an unconfirmed historical URL is insufficient.
        dob=p.get('birthDate')
        if not valid_date(dob,today) or dob!=r.get('birthDate'):continue
        code=r.get('countryCode')
        if not isinstance(code,str) or not re.fullmatch(r'[A-Z]{2}',code):continue
        result[url]={'country':{'value':code,'source':'retained doubles player index'}}
    return result

def country_comparison_key(value,codes):
    """Equate only explicitly mapped country codes; keep unknown codes distinct."""
    if not isinstance(value,str) or not re.fullmatch(r'[A-Z]{2,3}',value):return value
    canonical=codes.get(value.lower())
    return canonical if isinstance(canonical,str) and re.fullmatch(r'[A-Z]{2}',canonical) else value

def parse_atp_physical_overview(body,player,url,source,today,country_codes):
    """Only explicit Personal details, exact profile title, full DOB and native ID."""
    pid=player.get('atpId')
    if not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9]{4,8}',pid) or not re.fullmatch(r'https://www\.atptour\.com/(?:en/)?players/[a-z0-9-]+/'+re.escape(pid)+r'/overview/?',source,re.I):raise ValueError('ATP source identity mismatch')
    doc=html.fromstring(body)
    titles=doc.xpath('//title/text()')
    if len(titles)!=1 or name_key(titles[0].split('|')[0])!=name_key(player['name']):raise ValueError('ATP title mismatch')
    headings=[e for e in doc.xpath('//h1|//h2|//h3|//h4|//h5|//h6') if ' '.join(e.text_content().split()).casefold()=='personal details']
    if len(headings)!=1:raise ValueError('ATP personal details not unique')
    # Restrict to the nearest containing section with the explicit date and measurements.
    block=None
    for parent in headings[0].iterancestors():
        if parent.tag in ('body','html'):break
        line=' '.join(' '.join(parent.itertext()).split())
        if len(line)>3000:break
        if re.search(r'\bAge\s+\d+\s*\(\d{4}/\d{2}/\d{2}\)',line) and re.search(r'\b(?:Height|Weight|Plays)\b',line):
            block=line;break
    if not block:raise ValueError('ATP details unavailable')
    dates=re.findall(r'\bAge\s+\d+\s*\((\d{4}/\d{2}/\d{2})\)',block)
    if len(dates)!=1 or dates[0].replace('/','-')!=player.get('birthDate'):raise ValueError('ATP birth date mismatch')
    fields={}
    for k,label,unit,lo,hi in [('heightCm','Height','cm',100,250),('weightKg','Weight','kg',25,200)]:
        values=re.findall(r'\b'+label+r'\s+[^()]{0,40}\(\s*(\d+(?:\.\d+)?)\s*'+unit+r'\s*\)',block,re.I)
        if len(values)==1 and lo<=float(values[0])<=hi:fields[k]=float(values[0])
    hands=re.findall(r'\bPlays\s+(Right|Left)[ -]Handed\b',block,re.I)
    if len(hands)==1:fields['hand']=hands[0].lower()
    countries=re.findall(r'\bCountry\s+([A-Za-z .\'-]+?)\s+(?=Birthplace\b|Plays\b|Coach\b|Height\b|Weight\b|Turned pro\b)',block)
    if len(countries)==1:
        code=country_codes.get(re.sub('[^a-z]','',countries[0].lower()))
        if isinstance(code,str) and re.fullmatch(r'[A-Z]{2}',code):fields['country']=code
    if not fields:raise ValueError('No explicit ATP details')
    canonical=source.rstrip('/')
    if '/en/players/' not in canonical:canonical=canonical.replace('/players/','/en/players/',1)
    absent=[k for k,label in [('heightCm','Height'),('weightKg','Weight'),('hand','Plays'),('country','Country')] if not re.search(r'\b'+label+r'\b',block,re.I)]
    return {'explorerUrl':url,'name':player['name'],'birthDate':player['birthDate'],'atpId':pid.upper(),'source':canonical,'reviewedAt':today.isoformat(),'basis':'explicit ATP personal details, retained page excerpt','fields':fields,'_absentFields':absent}

def refresh_atp_online(candidates,state,now,today,paused=False):
    """At most two independently identified ATP players per day; never bypass a block."""
    if paused or now<max(state.get('retryAfter',0),state.get('lastAttempt',0)+86400):return
    attempts=state.setdefault('attempts',{});records=state.setdefault('records',{})
    owners={}
    for url,(p,tour) in candidates.items():
        pid=p.get('atpId')
        if tour=='men' and isinstance(pid,str) and re.fullmatch(r'[A-Za-z0-9]{4,8}',pid):owners.setdefault(pid.upper(),set()).add(url)
    jobs=[]
    for url,(p,tour) in candidates.items():
        pid=p.get('atpId')
        if tour!='men' or p.get('atpIdentityConflict') or not isinstance(pid,str) or owners.get(pid.upper())!={url} or not valid_date(p.get('birthDate'),today) or not name_key(p.get('name','')):continue
        if url in attempts and now-attempts[url]<30*86400:continue
        jobs.append((url,p))
    jobs.sort(key=lambda j:(attempts.get(j[0],0),-sum(k not in (records.get(j[0],{}).get('fields') or {}) for k in ('heightCm','weightKg','hand','country')),j[0]))
    if not jobs:return
    try:codes=json.loads((ROOT/'scripts/data/country-codes.json').read_text())
    except (OSError,ValueError):codes={}
    state.update(lastAttempt=now,lastStatus='attempted',lastRequested=0,lastAccepted=0,lastErrors=0)
    for url,p in jobs[:2]:
        attempts[url]=now;state['lastRequested']+=1
        source='https://www.atptour.com/en/players/-/'+p['atpId'].upper()+'/overview'
        try:
            req=urllib.request.Request(source,headers={'User-Agent':'RallybookTennis/1.0 (https://github.com/pirat038038-BOAT/rallybook)'})
            with urllib.request.urlopen(req,timeout=10) as response:
                actual=response.geturl()
                body=response.read(2000001)
            if len(body)>2000000:raise ValueError('Oversized ATP response')
            record=parse_atp_physical_overview(body,p,url,actual,today,codes)
            previous=records.get(url);absent=record.pop('_absentFields',[])
            if isinstance(previous,dict) and all(previous.get(k)==record.get(k) for k in ('explorerUrl','name','birthDate','atpId')) and isinstance(previous.get('fields'),dict):
                # Only absent labels qualify; a visible but invalid/conflicting field is not absence.
                for k in absent:
                    if k not in record['fields'] and k in previous['fields']:
                        record['fields'][k]=previous['fields'][k]
            records[url]=record;state['lastAccepted']+=1
        except urllib.error.HTTPError as e:
            state['lastErrors']+=1
            if e.code in (403,429):
                from email.utils import parsedate_to_datetime
                delay=86400
                raw=e.headers.get('Retry-After','') if e.headers else ''
                try:delay=max(delay,int(raw) if raw.isdigit() else parsedate_to_datetime(raw).timestamp()-now)
                except (ValueError,TypeError,OverflowError):pass
                state.update(retryAfter=now+delay,lastStatus='http_backoff',httpStatus=e.code);return
        except (OSError,ValueError,TypeError,KeyError):state['lastErrors']+=1
    state['lastStatus']='completed'

def atp_physical_evidence(candidates,filename,today,rows_override=None,source_label='reviewed ATP profile'):
    """Import reviewed official profile details, independent of career-high rank availability."""
    stats={'eligibleProfiles':0,'fields':0,'conflictingFields':0}
    if rows_override is None:
        try:rows=json.loads(filename.read_text())
        except (OSError,ValueError):return {},stats
    else:rows=rows_override
    if not isinstance(rows,list):return {},stats
    owners={}
    for url,(p,tour) in candidates.items():
        pid=p.get('atpId')
        if tour=='men' and isinstance(pid,str) and re.fullmatch(r'[A-Za-z0-9]{4,8}',pid):owners.setdefault(pid.upper(),set()).add(url)
    observed={}
    for r in rows:
        if not isinstance(r,dict):continue
        url=r.get('explorerUrl')
        if not isinstance(url,str) or url not in candidates or url_key(url)!=url:continue
        p,tour=candidates[url];pid=p.get('atpId');dob=p.get('birthDate')
        if tour!='men' or p.get('atpIdentityConflict') or not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9]{4,8}',pid) or owners.get(pid.upper())!={url}:continue
        if str(r.get('atpId','')).upper()!=pid.upper() or not valid_date(dob,today) or dob!=r.get('birthDate') or not name_key(p.get('name','')) or name_key(p['name'])!=name_key(r.get('name','')):continue
        source=r.get('source')
        if not isinstance(source,str) or not re.fullmatch(r'https://www\.atptour\.com/en/players/[a-z0-9-]+/'+re.escape(pid)+r'/overview',source,re.I):continue
        if r.get('basis')!='explicit ATP personal details, retained page excerpt' or not valid_date(r.get('reviewedAt'),today) or r['reviewedAt']<dob or not isinstance(r.get('fields'),dict):continue
        for k,v in r['fields'].items():
            valid=(type(v) in (int,float) and 100<=v<=250) if k=='heightCm' else (type(v) in (int,float) and 25<=v<=200) if k=='weightKg' else v in ('left','right') if k=='hand' else isinstance(v,str) and bool(re.fullmatch(r'[A-Z]{2}',v)) if k=='country' else False
            if valid:observed.setdefault(url,{}).setdefault(k,set()).add(v)
    output={}
    for url,fields in observed.items():
        for k,values in fields.items():
            if len(values)!=1:stats['conflictingFields']+=1;continue
            output.setdefault(url,{})[k]={'value':next(iter(values)),'source':source_label}
            stats['fields']+=1
    stats['eligibleProfiles']=len(output)
    return output,stats

def combined_atp_physical(candidates,data,today):
    """Keep reviewed and online observations separate until the shared conflict check."""
    reviewed,stats=atp_physical_evidence(candidates,ROOT/'data/atp-physical-evidence.json',today)
    online,online_stats=atp_physical_evidence(candidates,None,today,list(data.get('atpOnlinePhysical',{}).get('records',{}).values()),'verified ATP online profile')
    # Use two collections so an online disagreement cannot silently override reviewed evidence.
    return (reviewed,online),{'reviewed':stats,'online':online_stats}

def supplement_profile_fields(candidates,identities,records,legacy,catalog,today,wta=None,wikidata=None,doubles=None,atp_physical=None):
    """Fill only missing fields from retained, URL-bound sources with explicit provenance."""
    fields=('birthDate','heightCm','weightKg','hand','country')
    counts={k:0 for k in fields}; conflicts={k:0 for k in fields}; result={}
    source_stats={};country_alias_matches=0
    try:country_codes=json.loads((ROOT/'scripts/data/country-codes.json').read_text())
    except (OSError,ValueError):country_codes={}
    if not isinstance(country_codes,dict):country_codes={}
    def source_row(source):
        return source_stats.setdefault(source,{'observedProfiles':0,'selectedProfiles':0,'fields':{k:{'observed':0,'selected':0,'conflicted':0,'alreadyPresent':0,'corroborated':0} for k in fields}})
    wta=wta or {}
    wikidata=wikidata or {}
    doubles=doubles or {}
    atp_physical=atp_physical or {}
    atp_collections=atp_physical if isinstance(atp_physical,tuple) else (atp_physical,)
    def valid(k,v):
        if k=='birthDate':return valid_date(v,today) and v>='1900-01-01'
        if k=='heightCm':return type(v) in (int,float) and 100<=v<=250
        if k=='weightKg':return type(v) in (int,float) and 25<=v<=200
        if k=='hand':return v in ('left','right')
        return isinstance(v,str) and bool(re.fullmatch(r'[A-Z]{2,3}',v))
    for url,(p,tour) in candidates.items():
        choices={k:[] for k in fields}
        for r in (identities.get(url),records.get(url)):
            if not verified_profile_identity(r,p,tour,url):continue
            physical=r.get('physical') or {}
            if not isinstance(physical,dict):physical={}
            for k in fields:
                v=r.get(k) if k=='birthDate' else physical.get(k)
                if valid(k,v):choices[k].append((v,'verified TennisExplorer profile'))
        c=catalog.get(url,{})
        matched=isinstance(c,dict) and bool(name_key(p.get('name',''))) and name_key(c.get('name',''))==name_key(p['name']) and (not tour or not c.get('gender') or c['gender']==tour) and (not p.get('birthDate') or not c.get('birthDate') or p['birthDate']==c['birthDate'])
        if matched:
            for k in ('birthDate','country'):
                v=c.get(k)
                if valid(k,v):choices[k].append((v,'retained profile catalog'))
            physical=legacy.get(url,{})
            if isinstance(physical,dict):
                for k in ('heightCm','weightKg','hand'):
                    v=physical.get(k)
                    if valid(k,v):choices[k].append((v,'retained URL-bound physical profile'))
        for collection in (wta,wikidata,doubles,*atp_collections):
            for k,evidence in collection.get(url,{}).items():
                if k in ('heightCm','weightKg','hand','country') and isinstance(evidence,dict) and valid(k,evidence.get('value')):choices[k].append((evidence['value'],evidence['source']))
        entry={};observed_sources=set();selected_sources=set()
        for k,values in choices.items():
            raw_distinct={v for v,_ in values}
            distinct={country_comparison_key(v,country_codes) for v in raw_distinct} if k=='country' else raw_distinct
            original=p.get(k)
            original_key=country_comparison_key(original,country_codes) if k=='country' else original
            if k=='country' and raw_distinct:
                observed_values=raw_distinct|({original} if valid(k,original) else set())
                if len(observed_values)>1 and len({country_comparison_key(v,country_codes) for v in observed_values})==1:country_alias_matches+=1
            sources={source for _,source in values}
            observed_sources.update(sources)
            for source in sources:source_row(source)['fields'][k]['observed']+=1
            if len(distinct)>1 or (valid(k,original) and distinct and original_key not in distinct):
                conflicts[k]+=1
                for source in sources:source_row(source)['fields'][k]['conflicted']+=1
                continue
            if valid(k,p.get(k)):
                for source in sources:source_row(source)['fields'][k]['alreadyPresent']+=1
                continue
            if not values:continue
            v,source=values[0]
            entry[k]={'value':v,'source':source};counts[k]+=1
            selected_sources.add(source);source_row(source)['fields'][k]['selected']+=1
            for other in sources-{source}:source_row(other)['fields'][k]['corroborated']+=1
        for source in observed_sources:source_row(source)['observedProfiles']+=1
        for source in selected_sources:source_row(source)['selectedProfiles']+=1
        if entry:result[url]={'name':p['name'],'source':url,'fields':entry}
    return result,{'profiles':len(result),'fields':counts,'conflicts':conflicts,'bySource':source_stats,'countryAliasMatches':country_alias_matches,'sourceAuditScope':'retained eligible profile-field evidence, not provider uptime or request success; observed counts can overlap; selected fields have one source'}

def local_profile_sources():
    legacy={};catalog={}
    try:
        raw=(D/'physical-profiles.js').read_text()
        legacy=json.loads(raw.split('=',1)[1].rstrip(';\n'))['profiles']
    except (OSError,ValueError,IndexError,KeyError,TypeError):pass
    try:catalog=json.loads((ROOT/'data/profile-catalog.json').read_text())['players']
    except (OSError,ValueError,KeyError,TypeError):pass
    return legacy if isinstance(legacy,dict) else {},catalog if isinstance(catalog,dict) else {}

LEVEL_GROUPS=('grandSlam','atpTour','wtaTour','challenger','wta125','itfMen','itfWomen','itfUnspecified','utr','noConfirmedLevel')
def competition_level(value,gender):
    """Classify explicit retained level labels only; never infer from the event name."""
    if not isinstance(value,str):return None
    v=re.sub(r'[ _-]+',' ',value.strip().upper())
    if v=='GRAND SLAM':return 'grandSlam'
    if v in ('ATP','ATP FINALS','ATP 250','ATP 500','ATP 1000'):return 'atpTour' if gender=='men' else None
    if v in ('WTA','WTA FINALS','WTA 250','WTA 500','WTA 1000'):return 'wtaTour' if gender=='women' else None
    if re.fullmatch(r'(?:ATP )?CHALLENGER(?: (?:50|75|80|90|100|110|125|150|175))?',v):return 'challenger' if gender=='men' else None
    if v=='WTA 125':return 'wta125' if gender=='women' else None
    if re.fullmatch(r'ITF M(?:15|25|40|50|60|75|80|100|125)',v):return 'itfMen' if gender=='men' else None
    if re.fullmatch(r'ITF W(?:15|25|35|40|50|60|75|80|100|125)',v):return 'itfWomen' if gender=='women' else None
    if v=='ITF':return 'itfUnspecified'
    if v in ('UTR','UTR SERIES','UTR PRO','UTR PRO TENNIS SERIES'):return 'utr'
    return None

DETAIL_LEVELS={
    'atpTour':('ATP 250','ATP 500','ATP 1000','ATP FINALS'),
    'wtaTour':('WTA 250','WTA 500','WTA 1000','WTA FINALS'),
    'challenger':tuple('ATP CHALLENGER '+str(n) for n in (50,75,80,90,100,110,125,150,175)),
    'itfMen':tuple('ITF M'+str(n) for n in (15,25,40,50,60,75,80,100,125)),
    'itfWomen':tuple('ITF W'+str(n) for n in (15,25,35,40,50,60,75,80,100,125)),
}
def detail_key(value):return 'detail_'+value.lower().replace(' ','_')
DETAIL_GROUPS=tuple(detail_key(v) for values in DETAIL_LEVELS.values() for v in values)
def competition_labels(value,gender):
    parent=competition_level(value,gender)
    if not parent:return set()
    normalized=re.sub(r'[ _-]+',' ',value.strip().upper())
    if normalized.startswith('CHALLENGER '):normalized='ATP '+normalized
    return {parent,detail_key(normalized)} if normalized in DETAIL_LEVELS.get(parent,()) else {parent}

def observed_levels(candidates,folder,today):
    """Read local ledger evidence; groups overlap, but each player counts once per group."""
    import hashlib
    memberships={};audit={'shardsRead':0,'shardsRejected':0,'indexAvailable':False,'eligibleRows':0,'unclassifiedRows':0}
    try:index=json.loads(gzip.decompress((folder/'index.json.gz').read_bytes()))
    except (OSError,EOFError,ValueError):return memberships,audit
    if not isinstance(index,dict) or not isinstance(index.get('players'),dict) or not isinstance(index.get('events'),dict):return memberships,audit
    audit['indexAvailable']=True
    targets={}
    for url,(p,tour) in candidates.items():
        pid=hashlib.sha256(url.encode()).hexdigest()[:20]
        entry=index['players'].get(pid,{})
        if isinstance(entry,dict) and entry.get('url')==url and name_key(p.get('name','')) and name_key(entry.get('name',''))==name_key(p['name']):targets[pid]=url
    events=index['events']
    for shard in sorted(folder.glob('[0-9][0-9][0-9][0-9]/*.json.gz')):
        if not re.fullmatch(r'[a-f0-9]{2}\.json\.gz',shard.name) or int(shard.parent.name)>today.year:continue
        try:rows=json.loads(gzip.decompress(shard.read_bytes()))
        except (OSError,EOFError,ValueError):
            audit['shardsRejected']+=1;continue
        if not isinstance(rows,dict):
            audit['shardsRejected']+=1;continue
        audit['shardsRead']+=1
        for pid in rows.keys() & targets.keys():
            if not pid.startswith(shard.name[:2]) or not isinstance(rows[pid],list):continue
            url=targets[pid];tour=candidates[url][1]
            for row in rows[pid]:
                if not isinstance(row,dict) or row.get('warning') or row.get('discipline') not in ('singles','doubles') or row.get('gender') not in ('men','women') or type(row.get('finished')) is not int or row['finished']<1:continue
                gender=row['gender']
                if tour and tour!=gender:continue
                day=row.get('last')
                if not valid_date(day,today) or day[:4]!=shard.parent.name:continue
                event=events.get(row.get('event'),{})
                if not isinstance(event,dict):continue
                audit['eligibleRows']+=1
                labels=competition_labels(event.get('level'),gender)
                if not labels:
                    audit['unclassifiedRows']+=1;continue
                memberships.setdefault(url,set()).update(labels)
    return memberships,audit

def profile_coverage(base,candidates,supplements,combined,today,cohorts=None,levels=None):
    """Report distinct roster coverage; supplements never count twice."""
    fields=('birthDate','heightCm','weightKg','hand','country')
    def valid(k,v):
        if k=='birthDate':return isinstance(v,str) and v>='1900-01-01' and valid_date(v,today)
        if k=='heightCm':return type(v) in (int,float) and 100<=v<=250
        if k=='weightKg':return type(v) in (int,float) and 25<=v<=200
        if k=='hand':return v in ('left','right')
        return isinstance(v,str) and bool(re.fullmatch(r'[A-Z]{2,3}',v))
    def empty():
        return {'profiles':0,'allFiveAvailable':0,'fields':{k:{'original':0,'recovered':0,'supplemented':0,'available':0,'missing':0} for k in fields}}
    groups={};segments={k:empty() for k in ('singlesDirectory','doublesOnly','careerOnly','dailyOnly','unclassified')}
    level_groups={k:empty() for k in (*LEVEL_GROUPS,*DETAIL_GROUPS)}
    for url,(p,tour) in candidates.items():
        original=base.get(url,(p,tour))[0]
        group=groups.setdefault(tour or 'unconfirmed',empty())
        key=(cohorts or {}).get(url,'unclassified')
        segment=segments.get(key,segments['unclassified'])
        item=supplements.get(url,{})
        supplied=item.get('fields',{}) if item.get('source')==url and name_key(item.get('name',''))==name_key(p.get('name','')) else {}
        outcomes={}
        for k in fields:
            if valid(k,original.get(k)):outcomes[k]='original'
            elif valid(k,p.get(k)):outcomes[k]='recovered'
            elif valid(k,supplied.get(k,{}).get('value')):outcomes[k]='supplemented'
            else:outcomes[k]='missing'
        labels=set((levels or {}).get(url,())) & (set(level_groups)-{'noConfirmedLevel'})
        for bucket in (group,segment,*(level_groups[k] for k in (labels or {'noConfirmedLevel'}))):
            bucket['profiles']+=1
            bucket['allFiveAvailable']+=int('missing' not in outcomes.values())
            for k,status in outcomes.items():
                row=bucket['fields'][k];row[status]+=1
                row['available']+=int(status!='missing')
    total={'profiles':sum(g['profiles'] for g in groups.values()),'allFiveAvailable':sum(g['allFiveAvailable'] for g in groups.values()),'fields':{}}
    for k in fields:
        total['fields'][k]={key:sum(g['fields'][k][key] for g in groups.values()) for key in ('original','recovered','supplemented','available','missing')}
    for g in (total,*groups.values(),*segments.values(),*level_groups.values()):
        for row in g['fields'].values():row['coveragePct']=round(100*row['available']/g['profiles'],2) if g['profiles'] else None
    rank_keys=('singlesRank','doublesRank','singlesOfficialDate','doublesOfficialDate','singlesArchiveRankOnly','doublesArchiveRankOnly','singlesArchiveDateOnly','doublesArchiveDateOnly','singlesMissingRank','doublesMissingRank','singlesMissingDate','doublesMissingDate','allFourOfficialFields','allFourIncludingArchiveFallback')
    ranks={k:sum(g.get(k,0) for g in combined.values()) for k in rank_keys}
    return {'scope':'exact URL-bound roster; available fields, not independent official verification; missing is not evidence of absence','total':total,'byTour':groups,'byRosterSource':segments,'byCompetitionLevel':{k:level_groups[k] for k in LEVEL_GROUPS} if levels is not None else {},'byCompetitionDetail':{k:level_groups[k] for k in DETAIL_GROUPS} if levels is not None else {},'competitionLevelScope':'observed completed matches in local annual archive; overlapping groups, not career classification; noConfirmedLevel means no classified evidence in retained data','rosterSourceScope':'exclusive directory membership: singles first, doubles index only, career archive only, daily fixture only; not competition level or discipline','careerHigh':ranks,'careerHighProfiles':sum(g.get('eligibleProfiles',0) for g in combined.values())}

def competition_evidence(candidates,folder,today):
    """Use played, non-mixed annual ledger entries as category evidence, not profile identity."""
    import hashlib
    stats={'unconfirmedProfiles':0,'matchedMen':0,'matchedWomen':0,'conflicts':0,'insufficient':0,'shardsRead':0}
    targets={hashlib.sha256(url.encode()).hexdigest()[:20]:url for url,(_,tour) in candidates.items() if tour is None}
    stats['unconfirmedProfiles']=len(targets)
    try:index=json.loads(gzip.decompress((folder/'index.json.gz').read_bytes()))
    except (OSError,EOFError,ValueError):return {},stats
    if not isinstance(index,dict) or not isinstance(index.get('players'),dict) or not isinstance(index.get('events'),dict):return {},stats
    events=index['events']; observations={}; conflicts=set()
    targets={pid:url for pid,url in targets.items() if isinstance(index['players'].get(pid),dict) and index['players'][pid].get('url')==url and name_key(index['players'][pid].get('name',''))==name_key(candidates[url][0].get('name',''))}
    for shard in sorted(folder.glob('[0-9][0-9][0-9][0-9]/*.json.gz')):
        if not re.fullmatch(r'[a-f0-9]{2}\.json\.gz',shard.name) or int(shard.parent.name)>today.year:continue
        try:rows=json.loads(gzip.decompress(shard.read_bytes()))
        except (OSError,EOFError,ValueError):continue
        if not isinstance(rows,dict):continue
        stats['shardsRead']+=1
        for pid in rows.keys() & targets.keys():
            if not pid.startswith(shard.name[:2]) or not isinstance(rows[pid],list):continue
            for row in rows[pid]:
                if not isinstance(row,dict) or row.get('warning') or row.get('discipline') not in ('singles','doubles') or row.get('gender') not in ('men','women') or type(row.get('finished')) is not int or row['finished']<1:continue
                day=row.get('last')
                if not valid_date(day,today) or day[:4]!=shard.parent.name:continue
                event=events.get(row.get('event'),{})
                if not isinstance(event,dict):continue
                source=event.get('url','')
                if not isinstance(source,str) or not source.startswith('https://www.tennisexplorer.com/') or '/mix/' in source or 'type=mixed' in source:continue
                # Do not trust a default match gender without an explicit provider route.
                route=re.match(r'https://www\.tennisexplorer\.com/(atp-men|wta-women)/',source)
                if not route:continue
                tour='men' if route[1]=='atp-men' else 'women'
                if tour!=row['gender']:
                    conflicts.add(pid);continue
                observed=observations.setdefault(pid,{'men':{},'women':{}})
                observed[tour][row['event']]=day
    output={}
    for pid,url in targets.items():
        evidence=observations.get(pid,{'men':{},'women':{}})
        if pid in conflicts or (evidence['men'] and evidence['women']):
            stats['conflicts']+=1;continue
        tour='men' if evidence['men'] else 'women'
        if len(evidence[tour])<2:continue
        stats['matchedMen' if tour=='men' else 'matchedWomen']+=1
        output[url]={'name':candidates[url][0]['name'],'source':url,'category':tour,'distinctEvents':len(evidence[tour]),'lastObserved':max(evidence[tour].values()),'basis':'played matches in at least two distinct explicitly classified events; not verified profile identity'}
    stats['insufficient']=stats['unconfirmedProfiles']-stats['matchedMen']-stats['matchedWomen']-stats['conflicts']
    return output,stats

def coverage_report(candidates,records,attempts):
    coverage={}
    for url,(player,tour) in candidates.items():
        record=records.get(url,{})
        verified=validated_record(record,player,tour,url)
        group=tour or (record['tour'] if verified else 'unconfirmed')
        row=coverage.setdefault(group,{'eligibleProfiles':0,'attemptedProfiles':0,'rankFields':{'singles':0,'doubles':0},'bothRanks':0,'atLeastOneRank':0,'missingBothRanks':0})
        row['eligibleProfiles']+=1
        row['attemptedProfiles']+=int(url in attempts)
        for kind in verified:row['rankFields'][kind]+=1
        row['bothRanks']+=int(len(verified)==2)
        row['atLeastOneRank']+=int(bool(verified))
        row['missingBothRanks']+=int(not verified)
    return coverage

def archive_publications(folder,today):
    """Yield only complete, explicitly dated ranking publications."""
    for file in sorted(folder.glob('*.json.gz')):
        match=re.fullmatch(r'(\d{4}-\d{2}-\d{2})-(men|women)-(singles|doubles)\.json\.gz',file.name)
        if not match:continue
        day,tour,kind=match.groups()
        try:
            if dt.date.fromisoformat(day)>today:continue
            pub=json.loads(gzip.decompress(file.read_bytes()))
        except (OSError,ValueError,EOFError):continue
        if not isinstance(pub,dict) or (pub.get('date'),pub.get('gender'),pub.get('discipline'))!=(day,tour,kind) or pub.get('complete') is not True:continue
        route='atp-men' if tour=='men' else 'wta-women'
        base='https://www.tennisexplorer.com/ranking/'+route+'/'
        suffix='?date='+day+'&t='+kind
        if pub.get('source') not in (base+suffix,base+day[:4]+'/'+suffix):continue
        rows=pub.get('players')
        if not isinstance(rows,dict) or len(rows)<100 or not all(isinstance(x,dict) and type(x.get('rank')) is int and 0<x['rank']<=100000 and url_key(u)==u for u,x in rows.items()) or min(x['rank'] for x in rows.values())!=1:continue
        yield day,tour,kind,pub['source'],rows

def archive_name_compatible(player, row, known, tour):
    """Relax name formatting only for the same canonical URL and known tour."""
    left=player.get('name','');right=row.get('name','')
    if name_key(left) and name_key(left)==name_key(right):return True
    if known not in ('men','women') or known!=tour:return False
    def normalized(s):
        return ''.join(c for c in unicodedata.normalize('NFKD',str(s).casefold()) if not unicodedata.combining(c)).replace("'",'').replace('’','').strip()
    def year(s):
        m=re.search(r'\s*\((\d{4})\)$',normalized(s))
        return m[1] if m else None
    def tokens(s):
        return re.findall(r'[^\W_]+',re.sub(r'\s*\(\d{4}\)$','',normalized(s)))
    def remaining(full,part):
        rest=list(full)
        for token in part:
            if token not in rest:return None
            rest.remove(token)
        return rest
    dob=player.get('birthDate');other=row.get('birthDate')
    if dob and other and dob!=other:return False
    years={y for y in (year(left),year(right)) if y}
    if len(years)>1 or (years and (not (dob or other) or (dob or other)[:4] not in years)):return False
    a,b=tokens(left),tokens(right)
    if len(a)<2 or len(b)<2:return False
    if sorted(a)==sorted(b):return True
    for short,full in ((left,b),(right,a)):
        alias=re.fullmatch(r'(.+?)\s+([^\W\d_])\.',normalized(short))
        if alias:
            surname=tokens(alias[1]);rest=remaining(full,surname)
            if surname and rest and any(len(t)>1 and t.startswith(alias[2]) for t in rest):return True
    # A shortened full name needs at least two complete matching tokens and a DOB.
    return bool((dob or other) and all(len(t)>1 for t in a+b) and
                (remaining(a,b) is not None or remaining(b,a) is not None))

def archive_best_ranks(candidates,folder,today):
    """Best observed ranking in retained publications, NOT an all-time career high."""
    names={url:name_key(p.get('name','')) for url,(p,_) in candidates.items()}
    found={};conflicts=set()
    for day,tour,kind,source,rows in archive_publications(folder,today):
        for url in rows.keys() & names.keys():
            p,known=candidates[url]
            row=rows[url]
            if not names[url] or not archive_name_compatible(p,row,known,tour):continue
            if known and known!=tour:continue
            if p.get('birthDate') and row.get('birthDate') and p['birthDate']!=row['birthDate']:continue
            record=found.setdefault(url,{'name':p['name'],'tour':tour,'source':url,'provider':'TennisExplorer ranking archive','records':{}})
            if record['tour']!=tour:
                conflicts.add(url);continue
            prior=record['records'].get(kind)
            if not prior or (row['rank'],day)<(prior['rank'],prior['date']):
                record['records'][kind]={'rank':row['rank'],'date':day,'source':source,'basis':'best observed in retained complete publications; not confirmed career high'}
    return {url:r for url,r in found.items() if url not in conflicts}

def supplement_daily_registry_archive(candidates,archive,registry_file,folder,today,codes):
    """Fill absent observed ranks using directly checked fixture profile identity.
    A source listing alias alone is insufficient: require exact URL, known tour,
    explicit profile provenance, country agreement and compatible names.
    Never overwrite a stored rank or promote an observation to a career high.
    """
    stats={'eligibleProfiles':0,'matchedProfiles':0,'addedFields':0,'addedProfiles':0,'scope':'directly checked registry identities and complete retained ranking publications; archive only'}
    try:doc=json.loads(registry_file.read_text())
    except (OSError,ValueError):return stats
    if not isinstance(doc,dict) or not isinstance(doc.get('players'),dict):return stats
    def country(v):
        if not isinstance(v,str):return None
        key=re.sub(r'[^a-z]','',''.join(c for c in unicodedata.normalize('NFKD',v.casefold()) if not unicodedata.combining(c)))
        code=codes.get(key)
        return code if isinstance(code,str) and re.fullmatch(r'[A-Z]{2}',code) else None
    eligible={}
    for key,p in doc['players'].items():
        if not isinstance(p,dict) or p.get('members'):continue
        url=url_key(p.get('url'));tour=p.get('gender')
        if not url or key!='player/'+url[len(BASE):].rstrip('/') or p.get('url')!=url or p.get('profileSource')!=url or tour not in ('men','women') or not valid_date(p.get('profileChecked'),today):continue
        name=p.get('name');alias=p.get('sourceName');dob=p.get('birthDate');cc=country(p.get('country'))
        if not isinstance(name,str) or not isinstance(alias,str) or not cc or (dob and not valid_date(dob,today)):continue
        if not re.fullmatch(r'.+?\s+[^\W\d_]\.',alias.strip()) or not archive_name_compatible(p,{'name':alias},tour,tour):continue
        known=candidates.get(url)
        if known:
            q,t=known
            if t not in (None,tour) or (dob and q.get('birthDate') and dob!=q['birthDate']) or not archive_name_compatible(p,q,tour,tour):continue
        prior=archive.get(url)
        if prior and (prior.get('tour')!=tour or prior.get('source')!=url or not archive_name_compatible(p,prior,tour,tour)):continue
        if prior and all(k in prior.get('records',{}) for k in ('singles','doubles')):continue
        eligible[url]=(p,tour,cc)
    stats['eligibleProfiles']=len(eligible)
    if not eligible:return stats
    best={}
    for day,tour,kind,source,rows in archive_publications(folder,today):
        for url in rows.keys() & eligible.keys():
            p,t,cc=eligible[url];row=rows[url]
            if t!=tour or country(row.get('country'))!=cc or kind in archive.get(url,{}).get('records',{}):continue
            if p.get('birthDate') and row.get('birthDate') and p['birthDate']!=row['birthDate']:continue
            # Exact or compatible full name is preferred; the verified listing
            # alias may bridge a spelling variant only with the country gate.
            if not archive_name_compatible(p,row,tour,tour):
                if not p.get('birthDate') or not archive_name_compatible({'name':p['sourceName'],'birthDate':p['birthDate']},row,tour,tour):continue
            prev=best.get((url,kind))
            if not prev or (row['rank'],day)<(prev['rank'],prev['date']):
                best[url,kind]={'rank':row['rank'],'date':day,'source':source,'basis':'best observed in retained complete publications; not confirmed career high','identityBasis':'direct registry profile URL, listing alias, tour and country'}
    matched=set()
    for (url,kind),r in best.items():
        p,tour,_=eligible[url]
        if url not in archive:
            archive[url]={'name':p['name'],'tour':tour,'source':url,'provider':'Retained ranking archive','records':{}}
            stats['addedProfiles']+=1
        archive[url]['records'][kind]=r;stats['addedFields']+=1;matched.add(url)
    stats['matchedProfiles']=len(matched)
    return stats

def recover_wta_archive_ids(candidates,folder,today):
    """Attach a missing WTA ID only from exact, independently retained official doubles rows."""
    stats={'publications':0,'eligibleProfiles':0,'addedIds':0,'ambiguousProfiles':0}
    observations={};owners={}
    for url,(p,tour) in candidates.items():
        if tour=='women' and str(p.get('id','')).isdigit():owners.setdefault(str(p['id']),set()).add(url)
    for file in sorted(folder.glob('*.json.gz')):
        day=file.name.removesuffix('.json.gz')
        if not valid_date(day,today):continue
        try:pub=json.loads(gzip.decompress(file.read_bytes()))
        except (OSError,EOFError,ValueError):continue
        if not isinstance(pub,dict) or pub.get('date')!=day or not isinstance(pub.get('players'),dict):continue
        stats['publications']+=1
        for url,r in pub['players'].items():
            if url not in candidates or url_key(url)!=url or not isinstance(r,dict):continue
            p,tour=candidates[url]
            if tour!='women' or not valid_date(p.get('birthDate'),today) or p['birthDate']!=r.get('birthDate') or not name_key(p.get('name','')) or name_key(p['name'])!=name_key(r.get('name','')):continue
            pid=str(r.get('officialId',''));rank=r.get('rank')
            if not re.fullmatch(r'[1-9][0-9]*',pid) or type(rank) is not int or not 1<=rank<=100000:continue
            if r.get('provider')!='WTA Official' or r.get('source')!='https://www.wtatennis.com/rankings/doubles' or r.get('publicationSource')!='https://api.wtatennis.com/tennis/players/ranked?pageSize=100&type=rankDoubles&metric=DOUBLES&sort=asc' or r.get('date')!=day:continue
            observations.setdefault(url,set()).add(pid);owners.setdefault(pid,set()).add(url)
    result=dict(candidates)
    stats['eligibleProfiles']=len(observations)
    disputed=set().union(*(v for v in owners.values() if len(v)>1))
    for url,ids in observations.items():
        p,tour=candidates[url]
        if len(ids)!=1 or (p.get('id') and str(p['id']) not in ids):disputed.add(url)
    for url in disputed:
        p,tour=candidates[url]
        result[url]=({**p,'wtaIdentityConflict':True},tour)
    stats['ambiguousProfiles']=len(disputed)
    for url,ids in observations.items():
        p,tour=candidates[url]
        if url in disputed:continue
        if not p.get('id'):
            result[url]=({**p,'id':int(next(iter(ids)))},tour);stats['addedIds']+=1
    return result,stats

def recover_atp_catalog_ids(candidates,filename,today,evidence=None):
    """Independently reviewed ATP identity-only records; do not infer a career high."""
    stats={'eligibleProfiles':0,'addedIds':0,'ambiguousProfiles':0}
    try:rows=json.loads(filename.read_text())
    except (OSError,ValueError):return dict(candidates),stats
    if not isinstance(rows,list):return dict(candidates),stats
    owners={};observations={}
    for url,(p,tour) in candidates.items():
        pid=p.get('atpId')
        if tour=='men' and isinstance(pid,str) and re.fullmatch(r'[A-Za-z0-9]{4,8}',pid):owners.setdefault(pid.upper(),set()).add(url)
    for row in rows:
        if not isinstance(row,dict):continue
        url=row.get('explorerUrl')
        if not isinstance(url,str) or url not in candidates or url_key(url)!=url:continue
        p,tour=candidates[url];dob=p.get('birthDate');pid=row.get('atpId');source=row.get('source')
        if tour!='men' or not valid_date(dob,today) or dob!=row.get('birthDate') or not name_key(p.get('name','')) or name_key(p['name'])!=name_key(row.get('name','')):continue
        if not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9]{4,8}',pid):continue
        if not isinstance(source,str) or not re.fullmatch(r'https://www\.atptour\.com/en/players/[a-z0-9-]+/'+re.escape(pid)+r'/overview',source,re.I):continue
        if row.get('basis')!='reviewed ATP profile identity' or not valid_date(row.get('reviewedAt'),today) or row['reviewedAt']<dob:continue
        pid=pid.upper();observations.setdefault(url,set()).add(pid);owners.setdefault(pid,set()).add(url)
    if evidence is not None:
        for url,ids in observations.items():evidence.setdefault(url,set()).update(ids)
    result=dict(candidates);stats['eligibleProfiles']=len(observations)
    for url,ids in observations.items():
        p,tour=candidates[url]
        if len(ids)!=1 or any(len(owners[pid])!=1 for pid in ids) or (p.get('atpId') and str(p['atpId']).upper() not in ids):
            stats['ambiguousProfiles']+=1;continue
        if not p.get('atpId'):
            result[url]=({**p,'atpId':next(iter(ids))},tour);stats['addedIds']+=1
    return result,stats

def recover_atp_reviewed_ids(candidates,filename,today,evidence=None):
    """Use only independently reviewed official ATP profile links with matching identity."""
    stats={'eligibleProfiles':0,'addedIds':0,'ambiguousProfiles':0}
    try:rows=json.loads(filename.read_text())
    except (OSError,ValueError):return dict(candidates),stats
    if not isinstance(rows,list):return dict(candidates),stats
    observations={};owners={}
    for url,(p,tour) in candidates.items():
        pid=p.get('atpId')
        if tour=='men' and isinstance(pid,str) and re.fullmatch(r'[A-Za-z0-9]{4,8}',pid):owners.setdefault(pid.upper(),set()).add(url)
    for r in rows:
        if not isinstance(r,dict):continue
        url=url_key(r.get('explorerUrl'))
        if url not in candidates or url!=r.get('explorerUrl'):continue
        p,tour=candidates[url];dob=p.get('birthDate')
        if tour!='men' or not valid_date(dob,today) or dob!=r.get('birthDate') or not name_key(p.get('name','')) or name_key(p['name'])!=name_key(r.get('name','')):continue
        if r.get('basis')!='explicit ATP career high and first attainment' or not valid_date(r.get('reviewedAt'),today) or not valid_date(r.get('date'),today) or not dob<=r['date']<=r['reviewedAt']:continue
        if r.get('discipline') not in ('singles','doubles') or type(r.get('rank')) is not int or not 1<=r['rank']<=100000:continue
        source=r.get('source')
        m=re.fullmatch(r'https://www\.atptour\.com/en/players/[a-z0-9-]+/([a-z0-9]{4,8})/(?:overview|rankings-history)',source,re.I) if isinstance(source,str) else None
        if not m:continue
        pid=m[1].upper();observations.setdefault(url,set()).add(pid);owners.setdefault(pid,set()).add(url)
    if evidence is not None:
        for url,ids in observations.items():evidence.setdefault(url,set()).update(ids)
    result=dict(candidates);stats['eligibleProfiles']=len(observations)
    for url,ids in observations.items():
        p,tour=candidates[url]
        if len(ids)!=1 or any(len(owners[pid])!=1 for pid in ids) or (p.get('atpId') and str(p['atpId']).upper() not in ids):
            stats['ambiguousProfiles']+=1;continue
        if not p.get('atpId'):
            result[url]=({**p,'atpId':next(iter(ids))},tour);stats['addedIds']+=1
    return result,stats

def reconcile_atp_ids(candidates,career_file,catalog_file,today):
    """Reconcile all independently validated claims before selecting any derived ID."""
    observations={}
    _,career=recover_atp_reviewed_ids(candidates,career_file,today,evidence=observations)
    _,catalog=recover_atp_catalog_ids(candidates,catalog_file,today,evidence=observations)
    owners={}
    for url,(p,tour) in candidates.items():
        if tour!='men':continue
        pid=p.get('atpId')
        if isinstance(pid,str) and re.fullmatch(r'[A-Za-z0-9]{4,8}',pid):
            observations.setdefault(url,set()).add(pid.upper())
    for url,ids in observations.items():
        for pid in ids:owners.setdefault(pid,set()).add(url)
    result=dict(candidates);added=0;ambiguous=0
    for url,ids in observations.items():
        p,tour=candidates[url]
        if len(ids)!=1 or any(len(owners[pid])!=1 for pid in ids):
            result[url]=({**p,'atpIdentityConflict':True},tour);ambiguous+=1;continue
        if not p.get('atpId'):
            result[url]=({**p,'atpId':next(iter(ids))},tour);added+=1
    return result,{'eligibleProfiles':len(observations),'addedIds':added,'ambiguousProfiles':ambiguous,'careerEvidence':career,'catalogEvidence':catalog}

def add_wta_doubles_archive(candidates,archive,folder,today):
    """Supplement observed ranks from retained exact WTA positive rows; no absence inference."""
    stats={'publications':0,'matchedProfiles':0,'addedProfiles':0,'addedFields':0,'improvedFields':0,'sameDateConflicts':0}
    best={};disputed=set()
    for file in sorted(folder.glob('*.json.gz')):
        day=file.name.removesuffix('.json.gz')
        if not valid_date(day,today):continue
        try:pub=json.loads(gzip.decompress(file.read_bytes()))
        except (OSError,EOFError,ValueError):continue
        if not isinstance(pub,dict) or pub.get('date')!=day or not isinstance(pub.get('players'),dict):continue
        stats['publications']+=1
        for url,r in pub['players'].items():
            if url not in candidates or url_key(url)!=url or not isinstance(r,dict):continue
            p,tour=candidates[url]
            if tour!='women' or p.get('wtaIdentityConflict') or not name_key(p.get('name','')) or name_key(p['name'])!=name_key(r.get('name','')):continue
            if not p.get('birthDate') or p['birthDate']!=r.get('birthDate'):continue
            if not str(r.get('officialId','')).isdigit() or (p.get('id') and str(p['id'])!=str(r['officialId'])):continue
            rank=r.get('rank')
            if r.get('provider')!='WTA Official' or r.get('source')!='https://www.wtatennis.com/rankings/doubles' or r.get('publicationSource')!='https://api.wtatennis.com/tennis/players/ranked?pageSize=100&type=rankDoubles&metric=DOUBLES&sort=asc' or r.get('date')!=day or type(rank) is not int or not 1<=rank<=100000:continue
            prior=best.get(url)
            if prior and prior['date']==day and prior['rank']!=rank:disputed.add(url)
            if not prior or (rank,day)<(prior['rank'],prior['date']):
                best[url]={'rank':rank,'date':day,'source':r['publicationSource'],'provider':'WTA Official','basis':'best observed in retained ranking publications; not confirmed career high'}
    for url,r in best.items():
        if url in disputed:continue
        stats['matchedProfiles']+=1
        entry=archive.get(url)
        if entry and entry['tour']!='women':continue
        if not entry:
            entry={'name':candidates[url][0]['name'],'tour':'women','source':url,'provider':'Retained ranking archive','records':{}}
            archive[url]=entry;stats['addedProfiles']+=1
        prior=entry['records'].get('doubles')
        if prior and prior['date']==r['date'] and prior['rank']!=r['rank']:
            stats['sameDateConflicts']+=1;continue
        if not prior:
            entry['records']['doubles']=r;stats['addedFields']+=1
        elif (r['rank'],r['date'])<(prior['rank'],prior['date']):
            entry['records']['doubles']=r;stats['improvedFields']+=1
    return stats

def match_archive_ranks(candidates, folder, today, lookback=None):
    """Read published singles-rank proofs attached to played, exact fixtures."""
    fields = runpy.run_path(str(ROOT / 'scripts/tennis-match-fields.py'))
    match_rank_day = fields['RANKS']['match_rank_day']
    source_matches = fields['exact_rank_publication_source']
    observations = {}
    stats = {'daysRead': 0, 'rejectedSnapshots': 0, 'observations': 0, 'sameDateConflicts': 0}
    cutoff = (today - dt.timedelta(days=lookback)).isoformat() if lookback is not None else '1900-01-01'
    for file in sorted(folder.glob('*.json.gz')):
        day = file.name.removesuffix('.json.gz')
        if day < cutoff or not valid_date(day, today):
            continue
        try:
            doc = json.loads(gzip.decompress(file.read_bytes()))
        except (OSError, EOFError, ValueError):
            stats['rejectedSnapshots'] += 1
            continue
        if (not isinstance(doc, dict) or doc.get('date') != day or not isinstance(doc.get('players'), dict)
                or not isinstance(doc.get('events'), dict) or not isinstance(doc.get('matches'), list)):
            stats['rejectedSnapshots'] += 1
            continue
        stats['daysRead'] += 1
        ids = Counter(r[0] for r in doc['matches'] if isinstance(r, list) and r and isinstance(r[0], str))
        for row in doc['matches']:
            if (not isinstance(row, list) or len(row) < 17 or not isinstance(row[0], str)
                    or not re.fullmatch(r'te-\d+', row[0]) or ids[row[0]] != 1
                    or row[5] not in ('completed', 'retired') or row[10] != 'singles'):
                continue
            proof = row[16]
            if (not isinstance(proof, dict) or proof.get('matchLocalDate') != day or
                    proof.get('participantKeys') != row[3:5] or proof.get('catalogueTournamentConflict')):
                continue
            ranks, evidence = row[13], proof.get('singlesRankingEvidence')
            if not isinstance(evidence, dict) or not isinstance(ranks, list) or len(ranks) != 2:
                continue
            keys = row[3:5]
            if not all(isinstance(key, str) and re.fullmatch(r'player/[a-z0-9-]+', key) for key in keys) or keys[0] == keys[1]:
                continue
            event = doc['events'].get(row[2], {}) if isinstance(row[2], str) else {}
            event_gender = event.get('gender') if isinstance(event, dict) else None
            day_for_rank = match_rank_day(day, row[1] if row[11] == 'Thailand' else None, row[12])
            if not valid_date(day_for_rank, today):
                continue
            played = dt.date.fromisoformat(day_for_rank)
            week = (played - dt.timedelta(days=played.weekday())).isoformat()
            for key, rank in zip(keys, ranks):
                url = 'https://www.tennisexplorer.com/' + key + '/'
                if url not in candidates or type(rank) is not int or not 1 <= rank <= 100000:
                    continue
                player, tour = candidates[url]
                obs, profile = evidence.get(key), doc['players'].get(key)
                if tour not in ('men', 'women') or not isinstance(obs, dict) or not isinstance(profile, dict):
                    continue
                stated = {v for v in (event_gender, row[15], profile.get('gender')) if v in ('men', 'women', 'mixed')}
                dob = player.get('birthDate')
                if (stated != {tour} or url_key(profile.get('url')) != url or
                        (dob and profile.get('birthDate') and dob != profile['birthDate']) or
                        not archive_name_compatible(player, profile, tour, tour)):
                    continue
                source = obs.get('source')
                if obs.get('rank') != rank or obs.get('date') != week or not source_matches(source, week, tour, 'singles'):
                    continue
                history = observations.setdefault(url, {})
                if week in history and (history[week] is None or history[week]['rank'] != rank):
                    if history[week] is not None:
                        stats['sameDateConflicts'] += 1
                    history[week] = None
                    continue
                history.setdefault(week, {'rank': rank, 'date': week, 'source': source, 'matchId': row[0],
                                          'matchDate': day, 'basis': 'best observed in retained match ranking evidence'})
                stats['observations'] += 1
    archive = {}
    for url, history in observations.items():
        if None in history.values():
            continue
        player, tour = candidates[url]
        archive[url] = {'name': player['name'], 'source': url, 'tour': tour, 'provider': 'Retained match archive',
                        'records': {'singles': min(history.values(), key=lambda r: (r['rank'], r['date']))}}
    return archive, stats


def merge_retained_archive(previous, incoming, today):
    """Keep locally verified observations when an archive read is incomplete."""
    merged = dict(incoming)
    stats = {'retainedFields': 0, 'conflicts': 0, 'addedFields': 0, 'improvedFields': 0}
    recovered = set()
    for url, old in previous.items():
        if (not isinstance(old, dict) or url_key(url) != url or old.get('source') != url
                or old.get('tour') not in ('men', 'women') or not name_key(old.get('name', ''))
                or not isinstance(old.get('records'), dict)):
            continue
        saved = {kind: rank for kind, rank in old.get('records', {}).items()
                 if kind in ('singles', 'doubles') and isinstance(rank, dict)
                 and type(rank.get('rank')) is int and 1 <= rank['rank'] <= 100000
                 and valid_date(rank.get('date'), today) and isinstance(rank.get('source'), str)
                 and rank['source'].startswith(('https://www.tennisexplorer.com/ranking/',
                                                'https://api.wtatennis.com/tennis/players/ranked?'))}
        if not saved:
            continue
        new = incoming.get(url)
        if new and (new['tour'] != old['tour'] or not archive_name_compatible(new, old, new['tour'], old['tour'])
                    or (old.get('birthDate') and new.get('birthDate') and old['birthDate'] != new['birthDate'])):
            stats['conflicts'] += 1
            # Preserve both identities for review without applying the incoming ranks.
            merged[url] = {**old, 'records': saved, 'identityConflict': new}
            stats['retainedFields'] += len(saved)
            continue
        current = dict(new['records']) if new else {}
        prior_review = old.get('identityConflict')
        for kind, rank in saved.items():
            candidate = current.get(kind)
            if not candidate:
                current[kind] = rank
                stats['retainedFields'] += 1
            elif rank['date'] == candidate['date'] and rank['rank'] != candidate['rank']:
                current[kind] = {**rank, 'conflictingObservation': candidate}
                stats['conflicts'] += 1
                stats['retainedFields'] += 1
            elif rank.get('conflictingObservation') or (rank['rank'], rank['date']) <= (candidate['rank'], candidate['date']):
                current[kind] = rank
                stats['retainedFields'] += 1
            else:
                stats['improvedFields'] += 1
                recovered.add(url)
        stats['addedFields'] += len(current.keys() - saved.keys())
        if current.keys() - saved.keys():
            recovered.add(url)
        merged[url] = {**(new or {}), **old, 'records': current}
        if prior_review:
            merged[url]['identityConflict'] = prior_review
    for url in incoming.keys() - previous.keys():
        stats['addedFields'] += len(incoming[url]['records'])
        recovered.add(url)
    return merged, {**stats, 'recoveredProfiles': len(recovered)}


def rebuild_archive(candidates, data, today, lookback=90):
    ranked = D / 'daily/rankings'
    archive = archive_best_ranks(candidates, ranked, today)
    wta = add_wta_doubles_archive(candidates, archive, D / 'doubles-data/official-rankings', today)
    codes = json.loads((ROOT / 'scripts/data/country-codes.json').read_text())
    registry = supplement_daily_registry_archive(candidates, archive, D / 'daily/upcoming-registry.json',
                                                 ranked, today, codes)
    from_matches, match_stats = match_archive_ranks(candidates, D / 'daily/dates', today, lookback)
    archive, match_changes = merge_retained_archive(archive, from_matches, today)
    archive, changes = merge_retained_archive(data.get('archiveBestPlayers', {}), archive, today)
    data.update(archiveBestPlayers=archive, wtaArchiveSupplement=wta, dailyRegistryArchiveRecovery=registry,
                archiveRecoveryAudit={**changes, 'matchProofs': {**match_stats, **match_changes}})
    data['archiveBestCoverage'] = {
        'profiles': len(archive),
        **{k: sum(k in p['records'] for p in archive.values()) for k in ('singles', 'doubles')},
        'scope': 'best observed in retained TennisExplorer and WTA publications or verified match rank evidence; never an all-time ranking'
    }
    print('TENNIS_CAREER_HIGH_ARCHIVE_RECOVERY ' + json.dumps({**data['archiveRecoveryAudit'], 'registry': registry}, sort_keys=True), flush=True)
    return archive


def offline_archive(apply=False):
    """Replay the collector's archival phase using local evidence only."""
    today = dt.datetime.now(dt.timezone.utc).date()
    local_day = dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
    data = json.loads(OUT.read_text())
    cohorts = {}
    base = roster(cohorts)
    ranking_exception_roster(base, cohorts, D)
    base, _ = daily_roster_candidates(base, D / 'daily/dates', local_day, cohorts)
    candidates, _ = recover_identities(base, data.get('explorerIdentities', {}), data.get('explorerPlayers', {}))
    candidates, _ = recover_wta_archive_ids(candidates, D / 'doubles-data/official-rankings', today)
    candidates, _ = reconcile_atp_ids(candidates, ROOT / 'data/atp-career-high-evidence.json',
                                      ROOT / 'data/atp-identity-catalog.json', today)
    archive = rebuild_archive(candidates, data, today, lookback=None)
    if apply:
        coverage = combined_coverage(candidates, data.get('explorerPlayers', {}), data.get('players', {}),
                                     today, archive, data.get('atpPlayers', {}))
        # This replay does not change the provider check timestamp.
        data['combinedCoverage']['byTour'] = coverage
        save(data)


def observed_high_dates(candidates,records,folder,today,archive=None):
    """Match independent career highs to the best archived observation."""
    if archive is None:archive=archive_best_ranks(candidates,folder,today)
    found={}
    for url,(player,tour) in candidates.items():
        record=records.get(url,{})
        history=archive.get(url,{})
        if history.get('tour')!=record.get('tour'):continue
        for kind,r in validated_record(record,player,tour,url).items():
            proof=history.get('records',{}).get(kind,{})
            if proof.get('rank')==r['rank']:
                found[(url,kind)]={**proof,'basis':'earliest matching archived publication; not first career date'}
    return found

def apply_observed_dates(candidates,records,folder,today,archive=None):
    found=observed_high_dates(candidates,records,folder,today,archive)
    count=0
    for url,record in records.items():
        if not isinstance(record,dict) or not isinstance(record.get('records'),dict):continue
        for kind,r in record['records'].items():
            if not isinstance(r,dict):continue
            r.pop('observedHigh',None)
            proof=found.get((url,kind))
            if proof:r['observedHigh']=proof;count+=1
    return count

def valid_date(value,today):
    if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):return False
    try:return dt.date.fromisoformat(value)<=today
    except ValueError:return False

# Explicit rank-one milestones from ATP official publications reviewed 2026-12-09.
# Rank one cannot be surpassed; dates here refer to the first attainment.
ATP_SEEDS=[
 ('https://www.tennisexplorer.com/player/alcaraz-5ab70/','Carlos Alcaraz','singles','2022-09-12','https://www.atptour.com/en/news/alcaraz-number-one-club-rise'),
 ('https://www.tennisexplorer.com/player/sinner-8b8e8/','Jannik Sinner','singles','2024-06-10','https://www.atptour.com/en/news/jannik-sinner-world-no-1-press-release'),
 ('https://www.tennisexplorer.com/player/djokovic/','Novak Djokovic','singles','2011-07-04','https://www.atptour.com/en/news/djokovic-number-one-profile'),
 ('https://www.tennisexplorer.com/player/heliovaara/','Harri Heliovaara','doubles','2026-06-08','https://www.atptour.com/en/news/heliovaara-patten-doubles-world-no-1-2026'),
 ('https://www.tennisexplorer.com/player/patten-204b5/','Henry Patten','doubles','2026-06-08','https://www.atptour.com/en/news/heliovaara-patten-doubles-world-no-1-2026'),
]

def atp_seed_records(candidates,today):
    output={}
    for url,name,kind,day,source in ATP_SEEDS:
        if url not in candidates or not valid_date(day,today):continue
        p,tour=candidates[url]
        if tour!='men' or name_key(p.get('name',''))!=name_key(name):continue
        entry=output.setdefault(url,{'provider':'ATP','source':url,'name':p['name'],'tour':'men','birthDate':p.get('birthDate'),'checkedAt':'2026-12-09','records':{}})
        entry['records'][kind]={'rank':1,'date':day,'source':source,'dateBasis':'ATP official first world No. 1 date'}
    return output

def parse_atp_overview(body,player):
    """Read an explicit singles career-high statement and independently verify DOB/name.
    Ambiguous discipline blocks are rejected; doubles requires a separate verified source.
    """
    doc=html.fromstring(body)
    for node in doc.xpath('//script|//style|//noscript'):node.drop_tree()
    text=' '.join(' '.join(doc.itertext()).split())
    wanted=name_key(player.get('name',''))
    names=[name_key(x.text_content()) for x in doc.xpath('//h1|//h2|//title')]
    # The page title may carry the ATP suffix, so only an exact heading qualifies.
    if not wanted or wanted not in names:raise ValueError('ATP name mismatch')
    birth=player.get('birthDate')
    if not birth or not re.search(r'\b'+re.escape(birth.replace('-','/'))+r'\b',text):raise ValueError('ATP birth date mismatch')
    blocks=re.findall(r'\b(\d+)\s+Career High Rank\s*\((\d{4}\.\d{2}\.\d{2})\)',text,re.I)
    # Require a unique rank/date pair and the default Singles/Doubles selector.
    if not re.search(r'\bSingles\s+Doubles\b',text,re.I) or len(set(blocks))!=1:raise ValueError('ATP ambiguous career high')
    rank,day=next(iter(set(blocks)));rank=int(rank);day=day.replace('.','-')
    if not 1<=rank<=100000 or not valid_date(day,dt.date.today()) or day<birth:raise ValueError('ATP invalid rank/date')
    return {'rank':rank,'date':day}

def import_atp_evidence(candidates,filename,today,explorer,audit=None):
    """Import reviewed ATP records; non-No.1 evidence needs current profile corroboration."""
    counts={}
    def note(reason):
        counts[reason]=counts.get(reason,0)+1
    if audit is not None:audit.update({'outcomes':counts})
    if not filename.exists():return {}
    try:rows=json.loads(filename.read_text())
    except (OSError,ValueError):
        note('invalid_file');return {}
    if not isinstance(rows,list):
        note('invalid_file');return {}
    output={};conflicts=set()
    for item in rows:
        if not isinstance(item,dict):note('invalid_record');continue
        url=url_key(item.get('explorerUrl'))
        if url not in candidates:note('not_in_roster');continue
        p,tour=candidates[url]
        if tour!='men' or not p.get('birthDate') or p['birthDate']!=item.get('birthDate') or not name_key(p.get('name','')) or name_key(p['name'])!=name_key(item.get('name','')):
            note('identity_mismatch');continue
        kind=item.get('discipline');rank=item.get('rank');day=item.get('date');source=item.get('source')
        reviewed=item.get('reviewedAt')
        if kind not in ('singles','doubles') or type(rank) is not int or not 1<=rank<=100000 or not valid_date(day,today) or not valid_date(reviewed,today) or day>reviewed or day<p['birthDate']:
            note('invalid_rank_or_date');continue
        if not isinstance(source,str) or not re.fullmatch(r'https://www\.atptour\.com/en/(?:news/[a-z0-9-]+|players/[a-z0-9-]+/[a-z0-9]+/(?:overview|rankings-history))',source,re.I):
            note('invalid_source');continue
        if item.get('basis')!='explicit ATP career high and first attainment':
            note('invalid_basis');continue
        current=validated_record(explorer.get(url),p,tour,url).get(kind,{})
        if rank!=1 and not current:
            note('awaiting_profile_corroboration');continue
        if rank!=1 and current.get('rank')!=rank:
            note('rank_conflict');continue
        record={'rank':rank,'date':day,'source':source,'dateBasis':'reviewed explicit ATP career high and first attainment'}
        entry=output.setdefault(url,{'provider':'ATP','source':url,'name':p['name'],'tour':'men','birthDate':p['birthDate'],'checkedAt':reviewed,'records':{}})
        prior=entry['records'].get(kind)
        if prior and (prior['rank'],prior['date'])!=(rank,day):
            conflicts.add((url,kind));note('duplicate_conflict')
        else:entry['records'][kind]=record;note('eligible_evidence')
    for url,kind in conflicts:output[url]['records'].pop(kind,None)
    result={url:r for url,r in output.items() if r['records']}
    if audit is not None:audit.update({'inputRows':len(rows),'acceptedProfiles':len(result),'acceptedFields':sum(len(r['records']) for r in result.values())})
    return result

def merge_atp_evidence(seeds,imported):
    """Never replace a reviewed seed with a conflicting imported value."""
    for url,entry in imported.items():
        if url not in seeds:seeds[url]=entry;continue
        for kind,r in entry['records'].items():
            seeds[url]['records'].setdefault(kind,r)
    return seeds

def combined_coverage(candidates,explorer,official,today,archive=None,atp=None):
    """Count distinct roster players; first dates and archived observations stay separate."""
    archive=archive or {}
    atp=atp or {}
    official_by_url={}
    for key,record in official.items():
        if not isinstance(record,dict) or record.get('provider')!='WTA':continue
        url=url_key(record.get('explorerUrl'))
        if url not in candidates:continue
        p,tour=candidates[url]
        if tour!='women' or p.get('wtaIdentityConflict') or str(p.get('id'))!=key.removeprefix('women:') or not key.startswith('women:'):continue
        if not name_key(p.get('name','')) or name_key(p['name'])!=name_key(record.get('name','')):continue
        if p.get('birthDate') and p['birthDate']!=record.get('birthDate'):continue
        official_by_url[url]=record
    groups={}
    for url,(p,tour) in candidates.items():
        e=validated_record(explorer.get(url),p,tour,url)
        o=official_by_url.get(url,{}).get('records',{})
        a=atp.get(url,{})
        if tour=='men' and a.get('source')==url and a.get('provider')=='ATP' and a.get('tour')=='men' and name_key(a.get('name',''))==name_key(p.get('name','')) and (not p.get('birthDate') or p['birthDate']==a.get('birthDate')):o=a.get('records',{})
        if not isinstance(o,dict):o={}
        historical=archive.get(url,{})
        if not isinstance(historical,dict) or historical.get('source')!=url or historical.get('tour') not in ('men','women') or (tour and historical['tour']!=tour) or name_key(historical.get('name',''))!=name_key(p.get('name','')) or (e and historical['tour']!=explorer[url]['tour']):historical={}
        group=tour or (explorer[url]['tour'] if e else historical.get('tour','unconfirmed'))
        row=groups.setdefault(group,{'eligibleProfiles':0,'singlesRank':0,'singlesOfficialDate':0,'singlesArchiveDateOnly':0,'doublesRank':0,'doublesOfficialDate':0,'doublesArchiveDateOnly':0,'allFourOfficialFields':0,'allFourIncludingArchiveDates':0,'rankConflicts':0,'singlesArchiveRankOnly':0,'doublesArchiveRankOnly':0,'singlesMissingRank':0,'doublesMissingRank':0,'singlesMissingDate':0,'doublesMissingDate':0,'allFourIncludingArchiveFallback':0,'archiveRankConflicts':0})
        row['eligibleProfiles']+=1
        full=observed_full=display_full=True
        for kind in ('singles','doubles'):
            r=o.get(kind,{})
            if not isinstance(r,dict) or type(r.get('rank')) is not int or not 1<=r['rank']<=100000:r={}
            other=e.get(kind,{})
            if r and other and r['rank']!=other['rank']:row['rankConflicts']+=1
            selected=r or other
            rank=bool(selected)
            exact=bool(r and valid_date(r.get('date'),today))
            fallback=historical.get('records',{}).get(kind,{})
            if not isinstance(fallback,dict) or type(fallback.get('rank')) is not int or not 1<=fallback['rank']<=100000 or not valid_date(fallback.get('date'),today):fallback={}
            if rank and fallback and fallback['rank']<selected['rank']:row['archiveRankConflicts']+=1
            proof=fallback or other.get('observedHigh',{})
            observed=bool(not exact and rank and isinstance(proof,dict) and proof.get('rank')==selected['rank'] and valid_date(proof.get('date'),today))
            row[kind+'Rank']+=int(rank)
            row[kind+'OfficialDate']+=int(exact)
            row[kind+'ArchiveDateOnly']+=int(observed)
            archive_only=bool(not rank and fallback)
            row[kind+'ArchiveRankOnly']+=int(archive_only)
            row[kind+'MissingRank']+=int(not rank and not archive_only)
            row[kind+'MissingDate']+=int(not exact and not observed and not archive_only)
            display_full=display_full and (rank or archive_only) and (exact or observed or archive_only)
            full=full and rank and exact
            observed_full=observed_full and rank and (exact or observed)
        row['allFourOfficialFields']+=int(full)
        row['allFourIncludingArchiveDates']+=int(observed_full)
        row['allFourIncludingArchiveFallback']+=int(display_full)
    return groups

def attempt_reason(error):
    if isinstance(error,urllib.error.HTTPError):
        return {403:'access_denied',429:'rate_limited',404:'profile_not_found',410:'profile_not_found'}.get(error.code,'http_error')
    if isinstance(error,TimeoutError):return 'timeout'
    if isinstance(error,OSError):return 'transport_error'
    return {'Player name mismatch':'name_mismatch','Player tour mismatch':'tour_mismatch','Player tour missing':'tour_missing','Birth date mismatch':'birth_date_mismatch','No explicit career high':'no_verified_high','Profile block not unique':'profile_structure','Redirected profile':'redirected_profile','Oversized profile':'oversized_profile','Exact profile URL required':'invalid_profile_url'}.get(str(error),'parse_error')

def summarize_attempts(candidates,attempts,outcomes):
    groups={}
    for url,(_,tour) in candidates.items():
        group=tour or 'unconfirmed'
        row=groups.setdefault(group,{'eligible':0,'neverAttempted':0,'attempted':0,'outcomes':{}})
        row['eligible']+=1
        if url not in attempts:
            row['neverAttempted']+=1
            continue
        row['attempted']+=1
        reason=outcomes.get(url,{}).get('reason','legacy_unknown')
        row['outcomes'][reason]=row['outcomes'].get(reason,0)+1
    return groups

def save(data):
    tmp=OUT.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
    tmp.replace(OUT)

def atp_pending_urls(candidates,verified,filename,today):
    """Select roster-bound non-No.1 ATP evidence still awaiting corroboration."""
    try:rows=json.loads(filename.read_text())
    except (OSError,ValueError):return set()
    if not isinstance(rows,list):return set()
    pending=set()
    for row in rows:
        if not isinstance(row,dict):continue
        url=url_key(row.get('explorerUrl'))
        if url not in candidates:continue
        p,tour=candidates[url]
        kind=row.get('discipline');rank=row.get('rank')
        if tour!='men' or not p.get('birthDate') or p['birthDate']!=row.get('birthDate') or not name_key(p.get('name','')) or name_key(p['name'])!=name_key(row.get('name','')):continue
        if kind not in ('singles','doubles') or type(rank) is not int or not 2<=rank<=100000 or not valid_date(row.get('date'),today):continue
        if not verified.get(url,{}).get(kind):pending.add(url)
    return pending

def missing_profile_fields(candidates,supplements,identities,records,today,validated_supplements=False):
    """Find gaps in existing local evidence; this score controls priority only."""
    def valid(k,v):
        if k=='birthDate':return isinstance(v,str) and v>='1900-01-01' and valid_date(v,today)
        if k=='country':return isinstance(v,str) and bool(re.fullmatch(r'[A-Z]{2,3}',v))
        if k=='hand':return v in ('left','right')
        if k=='heightCm':return type(v) in (int,float) and 100<=v<=250
        if k=='weightKg':return type(v) in (int,float) and 25<=v<=200
        return False
    result={}
    for url,(p,tour) in candidates.items():
        item=supplements.get(url,{})
        supplied=item.get('fields',{}) if isinstance(item,dict) and item.get('source')==url and name_key(item.get('name',''))==name_key(p.get('name','')) else {}
        verified=[r for r in (identities.get(url),records.get(url)) if verified_profile_identity(r,p,tour,url)]
        missing=[]
        for k in ('birthDate','country','heightCm','weightKg','hand'):
            if valid(k,p.get(k)):continue
            evidence=supplied.get(k,{})
            if isinstance(evidence,dict) and evidence.get('source') in ('verified TennisExplorer profile','retained profile catalog','retained URL-bound physical profile','verified WTA profile','retained WTA ranking feed','matched Wikidata CC0','retained doubles player index','reviewed ATP profile','verified ATP online profile') and valid(k,evidence.get('value')):continue
            # When the caller has already reconciled every source, an absent supplement
            # can mean a conflict. Do not bypass that decision with raw profile evidence.
            if not validated_supplements and any(valid(k,r.get(k) if k=='birthDate' else (r.get('physical') or {}).get(k)) for r in verified):continue
            missing.append(k)
        result[url]=missing
    return result

def profile_coverage_history(history,report):
    """Keep the latest measured UTC snapshot per day, capped at 366 days."""
    fields=('birthDate','heightCm','weightKg','hand','country')
    def normalize(row):
        if not isinstance(row,dict):return None
        try:
            stamp=dt.datetime.fromisoformat(row.get('checkedAt','').replace('Z','+00:00'))
            if stamp.tzinfo is None:return None
            stamp=stamp.astimezone(dt.timezone.utc)
        except (ValueError,TypeError,AttributeError,OverflowError):return None
        n=row.get('profiles');full=row.get('allFiveAvailable');counts=row.get('available')
        if type(n) is not int or n<0 or type(full) is not int or not 0<=full<=n or not isinstance(counts,dict):return None
        if any(type(counts.get(k)) is not int or not 0<=counts[k]<=n for k in fields):return None
        return {'day':stamp.date().isoformat(),'checkedAt':stamp.isoformat(),'profiles':n,'allFiveAvailable':full,'available':{k:counts[k] for k in fields}}
    rows={}
    for raw in history if isinstance(history,list) else []:
        row=normalize(raw)
        if row and (row['day'] not in rows or row['checkedAt']>rows[row['day']]['checkedAt']):rows[row['day']]=row
    total=report.get('total',{})
    row=normalize({'checkedAt':report.get('checkedAt'),'profiles':total.get('profiles'),'allFiveAvailable':total.get('allFiveAvailable'),'available':{k:total.get('fields',{}).get(k,{}).get('available') for k in fields}})
    if row and (row['day'] not in rows or row['checkedAt']>=rows[row['day']]['checkedAt']):rows[row['day']]=row
    if rows:
        cutoff=(dt.date.fromisoformat(max(rows))-dt.timedelta(days=365)).isoformat()
        return [rows[k] for k in sorted(rows) if k>=cutoff]
    return []

def grouped_profile_history(history,report):
    """Store compact, independently measured group series; never backfill old totals."""
    if not isinstance(history,dict):history={}
    keys={'men','women','unconfirmed',*LEVEL_GROUPS,*DETAIL_GROUPS}
    result={}
    for key in sorted(keys):
        group=report.get('byTour',{}).get(key)
        if group is None:group=report.get('byCompetitionLevel',{}).get(key)
        if group is None:group=report.get('byCompetitionDetail',{}).get(key)
        measured={'checkedAt':report.get('checkedAt'),'total':group} if isinstance(group,dict) else {}
        rows=profile_coverage_history(history.get(key,[]),measured)
        if rows:result[key]=rows
    # Prune inactive groups by the common observation horizon rather than their own last day.
    try:cutoff=(dt.datetime.fromisoformat(report.get('checkedAt','').replace('Z','+00:00')).astimezone(dt.timezone.utc).date()-dt.timedelta(days=365)).isoformat()
    except (ValueError,TypeError,AttributeError,OverflowError):return result
    return {k:kept for k,rows in result.items() if (kept:=[r for r in rows if r['day']>=cutoff])}

def profile_gap_changes(before,after):
    """Compare exact player/field availability in two snapshots of the same refresh."""
    fields=('birthDate','heightCm','weightKg','hand','country')
    common=before.keys() & after.keys()
    changes={k:{'missingBefore':0,'missingAfter':0,'newlyAvailable':0,'newlyMissing':0,'netAvailable':0} for k in fields}
    improved=regressed=0
    for u in common:
        old=set(before[u]);new=set(after[u])
        improved+=int(bool((old-new)&set(fields)))
        regressed+=int(bool((new-old)&set(fields)))
        for k,row in changes.items():
            row['missingBefore']+=int(k in old)
            row['missingAfter']+=int(k in new)
            row['newlyAvailable']+=int(k in old and k not in new)
            row['newlyMissing']+=int(k in new and k not in old)
    for row in changes.values():row['netAvailable']=row['newlyAvailable']-row['newlyMissing']
    return {'comparedProfiles':len(common),'addedProfiles':len(after.keys()-before.keys()),'removedProfiles':len(before.keys()-after.keys()),'profilesImproved':improved,'profilesRegressed':regressed,'fields':changes,'scope':'operational biography gaps on the same player URLs before and after this TennisExplorer refresh; not new matches or lifetime coverage; changes can include local evidence'}

def grouped_gap_changes(before,after,levels):
    """Measure the same retained player URLs within explicit, overlapping event groups."""
    groups={}
    for group in (*LEVEL_GROUPS,*DETAIL_GROUPS):
        if group=='noConfirmedLevel':
            members={u for u in before.keys()|after.keys() if not levels.get(u)}
        else:
            members={u for u,labels in levels.items() if group in labels}
        if not members:continue
        groups[group]=profile_gap_changes({u:v for u,v in before.items() if u in members},{u:v for u,v in after.items() if u in members})
    return groups

def recovery_queue_report(jobs,gaps,verified,attempts):
    counts={'selected':len(jobs),'firstAttempts':0,'retryAttempts':0,'byTour':{},'missingFields':{k:0 for k in ('birthDate','country','heightCm','weightKg','hand','singlesRank','doublesRank')}}
    for url,p,tour in jobs:
        counts['firstAttempts' if url not in attempts else 'retryAttempts']+=1
        group=tour or 'unconfirmed'
        counts['byTour'][group]=counts['byTour'].get(group,0)+1
        for k in gaps.get(url,[]):counts['missingFields'][k]+=1
        for kind in ('singles','doubles'):
            if kind not in verified.get(url,{}):counts['missingFields'][kind+'Rank']+=1
    return counts

def level_physical_gaps(candidates,gaps,levels):
    """Count missing physical cells against each group's own roster denominator."""
    report={}
    for group in ('itfWomen','itfMen','utr'):
        members=[u for u in candidates if group in levels.get(u,())]
        missing=sum(len({'heightCm','weightKg'}&set(gaps.get(u,()))) for u in members)
        cells=2*len(members)
        report[group]={'profiles':len(members),'missingPhysicalFields':missing,'physicalCoveragePct':round(100*(cells-missing)/cells,2) if cells else None}
    return report

def level_queue_coverage(candidates,gaps,levels,jobs):
    """All five biography fields, per explicit event level; unknown gaps are not assumed complete."""
    fields=('birthDate','heightCm','weightKg','hand','country')
    groups={k:{'profiles':0,'measuredProfiles':0,'selected':0,'missing':dict.fromkeys(fields,0)} for k in (*LEVEL_GROUPS,*DETAIL_GROUPS) if k!='noConfirmedLevel'}
    selected={u for u,_,_ in jobs}
    for u in candidates:
        for k in levels.get(u,()):
            if k not in groups:continue
            row=groups[k];row['profiles']+=1
            row['selected']+=int(u in selected)
            if u not in gaps:continue
            row['measuredProfiles']+=1
            for field in set(gaps[u])&set(fields):row['missing'][field]+=1
    report={}
    for k,row in groups.items():
        if not row['profiles']:continue
        n=row['measuredProfiles'];missing=sum(row['missing'].values())
        row['coveragePct']={field:round(100*(n-row['missing'][field])/n,2) if n else None for field in fields}
        row['allFieldCoveragePct']=round(100*(5*n-missing)/(5*n),2) if n else None
        report[k]=row
    return report

def level_priority_order(candidates,gaps,levels,cycle):
    """Two coverage-first rounds, then a fair rotating first choice."""
    groups=('itfWomen','itfMen','utr')
    rotation=(cycle//3)%len(groups)
    groups=groups[rotation:]+groups[:rotation]
    if cycle%3==2:return groups
    report=level_queue_coverage(candidates,gaps,levels,[])
    def score(k):
        row=report.get(k,{})
        value=row.get('allFieldCoveragePct')
        return value if value is not None else 101
    return tuple(sorted(groups,key=score))

def previous_rank_priority(report, now):
    """Fresh prior audit: missing career-high match sides in below-target groups.
    Return integer urgency in basis points; never treat the audit as rank evidence.
    """
    if not isinstance(report,dict) or report.get('auditState')!='checked':return {}
    try:
        stamp=dt.datetime.fromisoformat(report['generatedAt'].replace('Z','+00:00'))
        if stamp.tzinfo is None or not 0<=(now-stamp).total_seconds()<=86400:return {}
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):return {}
    result={}
    days=report.get('days')
    if not isinstance(days,list):return {}
    for day in days:
        if not isinstance(day,dict) or day.get('state')!='checked':continue
        date=day.get('date')
        if not isinstance(date,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date):continue
        groups=day.get('rankGroups')
        if not isinstance(groups,dict):continue
        for axis in ('level','discipline'):
            buckets=groups.get(axis)
            if not isinstance(buckets,dict):continue
            for group in buckets.values():
                if not isinstance(group,dict) or not isinstance(group.get('columns'),dict):continue
                for side in ('A','B'):
                    c=group['columns'].get('careerHigh'+side)
                    if not isinstance(c,dict) or c.get('state')!='below_target':continue
                    n,k=c.get('eligible'),c.get('known')
                    if type(n) is not int or type(k) is not int or n<=0 or not 0<=k<=n or 10*k>=9*n:continue
                    eligible,missing=c.get('eligibleMatchIds'),c.get('missingMatchIds')
                    if not isinstance(eligible,list) or not isinstance(missing,list):continue
                    if not all(isinstance(v,str) and re.fullmatch(r'te-\d+',v) for v in eligible+missing):continue
                    eset,mset=set(eligible),set(missing)
                    if len(eligible)!=n or len(eset)!=n or len(missing)!=n-k or len(mset)!=n-k or not mset<=eset:continue
                    urgency=9000-(10000*k//n)
                    for mid in mset:
                        key=(date,mid,side)
                        result[key]=max(result.get(key,0),urgency)
    return result

def read_rank_priority(path,now):
    try:return previous_rank_priority(json.loads(path.read_text()),now)
    except (OSError,ValueError):return {}

def previous_rank_streaks(report,now):
    """Fresh, comparable, exact match-side streaks. Scheduling only, not rank evidence."""
    if not isinstance(report,dict) or report.get('auditState')!='checked' or report.get('careerHighCoverageDefinition')!='confirmed_conflict_free_distinct_complete_side_v1':return {}
    try:
        stamp=dt.datetime.fromisoformat(report['generatedAt'].replace('Z','+00:00'))
        if stamp.tzinfo is None or not 0<=(now-stamp).total_seconds()<=7200:return {}
    except (KeyError,TypeError,ValueError,AttributeError,OverflowError):return {}
    result={}
    days=report.get('days')
    if not isinstance(days,list):return {}
    for day in days:
        if not isinstance(day,dict) or day.get('state')!='checked':continue
        date=day.get('date')
        if not isinstance(date,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date):continue
        columns,streaks=day.get('columns'),day.get('rankGapStreaks')
        if not isinstance(columns,dict) or not isinstance(streaks,dict):continue
        for side in ('A','B'):
            field='careerHigh'+side
            c,streak=columns.get(field),streaks.get(field)
            if not isinstance(c,dict) or not isinstance(streak,dict):continue
            eligible,missing=c.get('eligibleMatchIds'),c.get('missingMatchIds')
            n,k=c.get('eligible'),c.get('known')
            if type(n) is not int or type(k) is not int or not 0<=k<=n:continue
            if not isinstance(eligible,list) or not isinstance(missing,list):continue
            if not all(isinstance(v,str) and re.fullmatch(r'te-\d+',v) for v in eligible+missing):continue
            eset,mset=set(eligible),set(missing)
            if len(eligible)!=n or len(eset)!=n or len(missing)!=n-k or len(mset)!=n-k or not mset<=eset:continue
            rows=streak.get('byMatchId')
            if not isinstance(rows,dict) or set(rows)!=mset or not all(type(v) is int and 1<=v<=1000000 for v in rows.values()):continue
            for mid,cycles in rows.items():
                result[(date,mid,side)]=cycles
    return result

def read_rank_streaks(path,now):
    try:return previous_rank_streaks(json.loads(path.read_text()),now)
    except (OSError,ValueError):return {}

def streak_priority(cycles):
    """Cap priority at 24 audits to avoid unbounded starvation."""
    return min(24,cycles) if type(cycles) is int and cycles>=3 else 0

def daily_rank_gaps(candidates,verified,data,folder,day,rank_priority=None,rank_streaks=None):
    """Read today's and next three days' retained Bangkok fixtures; exact roster identity only."""
    result={}
    rank_priority=rank_priority or {}
    rank_streaks=rank_streaks or {}
    stats={'daysRead':0,'matches':0,'expectedSlots':0,'confirmedSlots':0,'unlinkedSlots':0,'missingRankSlots':0,'profilesWithGaps':0}
    stats['bySide']={side:{'expectedSlots':0,'confirmedSlots':0,'unlinkedSlots':0,'missingRankSlots':0} for side in ('A','B')}
    def bump(side,field,count=1):
        stats[field]+=count
        stats['bySide'][side][field]+=count
    official={}
    for key,r in data.get('players',{}).items():
        if not isinstance(r,dict) or r.get('provider')!='WTA' or not re.fullmatch(r'women:\d+',key):continue
        url=url_key(r.get('explorerUrl'));pid=key.split(':')[1]
        if not url or not re.fullmatch(r'https://www\.wtatennis\.com/players/'+pid+r'/[^/?#]+/stats',str(r.get('source',''))):continue
        if url in official:official[url]=None
        else:official[url]=r
    seen=set()
    for offset in range(DAILY_PRIORITY_DAYS+1):
        date=(day+dt.timedelta(days=offset)).isoformat()
        try:doc=json.loads(gzip.decompress((folder/(date+'.json.gz')).read_bytes()))
        except (OSError,EOFError,ValueError):continue
        if not isinstance(doc,dict) or doc.get('date')!=date or not isinstance(doc.get('players'),dict) or not isinstance(doc.get('events'),dict) or not isinstance(doc.get('matches'),list):continue
        stats['daysRead']+=1
        for row in doc['matches']:
            if not isinstance(row,list) or len(row)<11 or row[10] not in ('singles','doubles') or row[5] not in ('scheduled','live','unconfirmed','completed','retired'):continue
            if not isinstance(row[0],str) or not row[0].startswith('te-') or row[0] in seen:continue
            seen.add(row[0]);stats['matches']+=1
            kind=row[10]
            event=doc['events'].get(row[2],{}) if isinstance(row[2],str) else {}
            if not isinstance(event,dict):event={}
            gender=row[15] if len(row)>15 and row[15] in ('men','women','mixed') else event.get('gender')
            raw_level=event.get('level')
            level=' '.join(raw_level.strip().upper().replace('_',' ').replace('-',' ').split()) if isinstance(raw_level,str) and raw_level.strip() else 'unknown'
            if not level or len(level)>100:level='unknown'
            # Keep the expected slot denominator even when a retained side is malformed.
            match_members=[]
            side_missing={'A':[],'B':[]}
            side_confirmed={'A':0,'B':0}
            for side_label,key in zip(('A','B'),row[3:5]):
                bump(side_label,'expectedSlots',2 if kind=='doubles' else 1)
                side=doc['players'].get(key,{}) if isinstance(key,str) else {}
                if not isinstance(side,dict):side={}
                members=side.get('members',[]) if kind=='doubles' else [side]
                if not isinstance(members,list):members=[]
                # An oversized team is ambiguous; do not guess which two played.
                if kind=='doubles' and len(members)>2:members=[]
                bump(side_label,'unlinkedSlots',max(0,(2 if kind=='doubles' else 1)-len(members)))
                match_members.extend((side_label,m) for m in members)
            urls=[url_key(m.get('url')) if isinstance(m,dict) and isinstance(m.get('url'),str) else None for _,m in match_members]
            for (side_label,member),u in zip(match_members,urls):
                # A player cannot occupy multiple participant slots in one match.
                if not u or urls.count(u)>1:bump(side_label,'unlinkedSlots');continue
                candidate=candidates.get(u)
                if not candidate:bump(side_label,'unlinkedSlots');continue
                p,tour=candidate
                known=member.get('gender') or gender
                if not member.get('name') or name_key(member['name'])!=name_key(p.get('name','')) or (known in ('men','women') and tour and known!=tour) or (member.get('birthDate') and p.get('birthDate') and member['birthDate']!=p['birthDate']):
                    bump(side_label,'unlinkedSlots');continue
                if kind in verified.get(u,{}):
                    bump(side_label,'confirmedSlots');side_confirmed[side_label]+=1;continue
                def usable(r,t):
                    if not isinstance(r,dict) or not tour or tour!=t or name_key(r.get('name',''))!=name_key(p.get('name','')) or (p.get('birthDate') and p['birthDate']!=r.get('birthDate')):return False
                    records=r.get('records')
                    rec=records.get(kind,{}) if isinstance(records,dict) else {}
                    return isinstance(rec,dict) and type(rec.get('rank')) is int and 1<=rec['rank']<=100000
                w=official.get(u);a=data.get('atpPlayers',{}).get(u)
                if not p.get('wtaIdentityConflict') and usable(w,'women'):
                    bump(side_label,'confirmedSlots');side_confirmed[side_label]+=1;continue
                if not p.get('atpIdentityConflict') and isinstance(a,dict) and a.get('provider')=='ATP' and a.get('source')==u and a.get('tour')=='men' and usable(a,'men'):
                    bump(side_label,'confirmedSlots');side_confirmed[side_label]+=1;continue
                bump(side_label,'missingRankSlots')
                side_missing[side_label].append(u)
                item=result.setdefault(u,{'firstDay':date,'kinds':set(),'slots':0,'dates':set(),'todaySlots':0,'completableTodaySides':0,'todayPartnerGaps':{}})
                item['kinds'].add(kind);item['slots']+=1;item['dates'].add(date)
                item.setdefault('levelKinds',{}).setdefault(level,set()).add(kind)
                item['auditUrgency']=max(item.get('auditUrgency',0),rank_priority.get((date,row[0],side_label),0))
                item['auditStreak']=max(item.get('auditStreak',0),rank_streaks.get((date,row[0],side_label),0))
                if offset==0:item['todaySlots']+=1
            # A single missing profile can complete the entire visible A/B
            # field only if every other required member is already verified.
            if offset==0:
                expected=2 if kind=='doubles' else 1
                for side_label,missing in side_missing.items():
                    if len(missing)==1 and side_confirmed[side_label]==expected-1:
                        result[missing[0]]['completableTodaySides']+=1
                    elif expected==2 and len(missing)==2 and side_confirmed[side_label]==0:
                        a,b=missing
                        if a!=b:
                            for u,partner in ((a,b),(b,a)):
                                partners=result[u]['todayPartnerGaps']
                                partners[partner]=partners.get(partner,0)+1
    stats['pairedTodaySides']=sum(sum(g['todayPartnerGaps'].values()) for g in result.values())//2
    stats['completableTodaySides']=sum(g['completableTodaySides'] for g in result.values())
    stats['profilesWithGaps']=len(result)
    stats['byPriority']={label:0 for label in ('P1','P2','P3','P4')}
    for gap in result.values():
        distance=(dt.date.fromisoformat(gap['firstDay'])-day).days
        label='P1' if distance==0 else 'P2' if distance==1 else 'P3' if distance<=7 else 'P4'
        gap['priority']=label
        stats['byPriority'][label]+=1
    stats['profilesWithAuditPriority']=sum(g.get('auditUrgency',0)>0 for g in result.values())
    stats['profilesByStreakThreshold']={str(n):sum(g.get('auditStreak',0)>=n for g in result.values()) for n in (3,6,12,24)}
    n=stats['expectedSlots']
    stats['confirmedPct']=round(100*stats['confirmedSlots']/n,2) if n else None
    for totals in stats['bySide'].values():
        n=totals['expectedSlots']
        totals['confirmedPct']=round(100*totals['confirmedSlots']/n,2) if n else None
    return result,stats

def daily_priority_outcome(gaps,attempted,records,candidates):
    """Count newly verified required player/discipline pairs among the attempted daily gaps."""
    attempted=set(attempted)&set(gaps)
    needed=resolved=complete=partial=0
    for u in attempted:
        p,t=candidates[u]
        kinds=set(gaps[u]['kinds'])
        verified=validated_record(records.get(u),p,t,u)
        found=len(kinds&set(verified))
        needed+=len(kinds);resolved+=found
        complete+=int(bool(kinds) and found==len(kinds))
        partial+=int(0<found<len(kinds))
    return {'attemptedProfiles':len(attempted),'requestedRankFields':needed,'resolvedRankFields':resolved,
            'fullyResolvedProfiles':complete,'partiallyResolvedProfiles':partial,
            'unresolvedProfiles':len(attempted)-complete-partial,
            'resolutionPct':round(100*resolved/needed,2) if needed else None}

def ranking_exception_roster(candidates,cohorts,folder):
    """Admit exact ranking archive identities without replacing existing profiles."""
    try:bios=json.loads(gzip.decompress((folder/'ranking-bios.json.gz').read_bytes()))
    except (OSError,ValueError):return 0
    count=0
    for key,p in bios.items():
        url=url_key(key);tour=p.get('tour')
        if not url or tour not in ('men','women') or not p.get('name') or url_key(p.get('url') or key)!=url or url in candidates:continue
        candidates[url]=({'name':p['name'],'explorerUrl':url,'birthDate':p.get('birthDate')},tour)
        cohorts.setdefault(url,'rankingArchiveOnly');count+=1
    return count

def ranking_exception_priority(folder,candidates,gaps,today):
    """Only fresh complete snapshots; never infer dropout from partial/missing data."""
    try:m=json.loads((folder/'ranking-history.json').read_text())
    except (OSError,ValueError):return {}
    cutoff=today.isoformat();monday=(today-dt.timedelta(days=today.weekday())).isoformat()
    previous_end=(dt.date.fromisoformat(monday)-dt.timedelta(days=1)).isoformat()
    previous_start=(dt.date.fromisoformat(monday)-dt.timedelta(days=7)).isoformat()
    result={}
    mixed_members=set(m.get('mixedPlayers',[]))
    for key,info in m.get('types',{}).items():
        if key not in ('men-singles','women-singles','men-doubles','women-doubles'):continue
        pubs=info.get('publications',{});expected=info.get('expected',[])
        def snapshot(end,start):
            date=max((d for d in expected if d<=end),default=None)
            entry=pubs.get(date) or {}
            if not date or (date<start and not info.get('calendarVerified')) or not entry or entry.get('positiveOnly'):return None
            try:
                path=(folder/entry['path']).resolve()
                if not path.is_relative_to(folder.resolve()):return None
                s=json.loads(gzip.decompress(path.read_bytes()))
                if s.get('date')!=date or s.get('complete') is not True or s.get('positiveOnly'):return None
                if not isinstance(s.get('players'),dict) or (type(entry.get('count')) is int and len(s['players'])!=entry['count']):return None
                if entry.get('provider') and s.get('provider') and entry['provider']!=s['provider']:return None
                return s
            except (OSError,ValueError,KeyError):return None
        current=snapshot(cutoff,monday)
        if not current:continue
        previous=snapshot(previous_end,previous_start)
        comparable=previous and previous.get('provider','TennisExplorer')==current.get('provider','TennisExplorer')
        ranks=current['players'];prior=previous['players'] if comparable else {}
        def ranked(row):return type((row or {}).get('rank')) is int and row['rank']>0
        for u in set(info.get('exceptionPlayers',info.get('players',[])))|set(prior):
            if u not in candidates or not gaps.get(u) or ranked(ranks.get(u)):continue
            dropout=bool(comparable and ranked(prior.get(u)))
            item=result.setdefault(u,{'dropout':False,'types':[]})
            item['dropout']|=dropout;item['types'].append(key)
            if key.endswith('-doubles') and u in mixed_members:item['types'].append('mixed')
    return result

def rank_retry_policy(verified,reason):
    """Conservative retry delays; never shorten an existing source cooldown."""
    if reason in ('profile_not_found','no_verified_high','name_mismatch','birth_date_mismatch','tour_mismatch','redirected_profile','invalid_profile_url'):
        return 7*86400,'evidence_or_identity'
    if reason in ('profile_structure','tour_missing','parse_error','oversized_profile'):
        return max(3*86400,7*86400 if len(verified)==2 else 86400),'structure_review'
    if reason in ('access_denied','rate_limited'):
        return max(86400,7*86400 if len(verified)==2 else 86400),'source_restricted'
    if reason in ('timeout','transport_error','http_error'):
        return 7*86400 if len(verified)==2 else 86400,'transient'
    return 7*86400 if len(verified)==2 else 86400,'normal'

def daily_retry_readiness(gaps,verified,attempts,outcomes,now,paused):
    """Disjoint profile counts, not provider requests or verified rank fields."""
    report={'eligibleProfiles':len(gaps),'ready':0,'coolingDown':0,'sourcePaused':0,'byPolicy':{}}
    for url in gaps:
        reason=outcomes.get(url,{}).get('reason')
        delay,policy=rank_retry_policy(verified.get(url,{}),reason)
        if url not in attempts:policy='first_attempt'
        row=report['byPolicy'].setdefault(policy,{'profiles':0,'ready':0,'coolingDown':0,'sourcePaused':0})
        row['profiles']+=1
        state='coolingDown' if url in attempts and now-attempts[url]<delay else 'sourcePaused' if paused else 'ready'
        row[state]+=1;report[state]+=1
    return report

def select_jobs(candidates,verified,attempts,outcomes,now,limit=8,pending=None,gaps=None,levels=None,level_cycle=None,daily_gaps=None,daily_slots=1,ranking_exceptions=None):
    """Prefer first attempts, then retry due gaps; balance new male/female/archive queues."""
    groups={}
    retry=[]
    priority_jobs=[]
    pending=pending or set()
    gaps=gaps or {}
    for url,(p,tour) in candidates.items():
        reason=outcomes.get(url,{}).get('reason')
        delay,_=rank_retry_policy(verified[url],reason)
        if url in attempts and now-attempts[url]<delay:continue
        job=(url,p,tour)
        if url in pending:priority_jobs.append(job)
        if url not in attempts:groups.setdefault(tour or 'unconfirmed',[]).append(job)
        else:retry.append(job)
    def priority(job):
        url,p,_=job
        rank=p.get('rank')
        # Keep ranked players ahead of unknown ranks while prioritizing richer gaps within each band.
        band=0 if type(rank) is int and 0<rank<=250 else 1 if type(rank) is int and 0<rank<=1800 else 2
        return (len(verified[url]),band,-len(gaps.get(url,[])),rank if type(rank) is int and rank>0 else 99999,url)
    from collections import deque
    queues={k:deque(sorted(v,key=priority)) for k,v in groups.items()}
    order=['men','women','unconfirmed']
    # Rotate first slot between cycles based on total prior attempts.
    offset=len(attempts)%len(order)
    order=order[offset:]+order[:offset]
    selected=[]
    # Reserve at most one existing slot for corroboration, never increase the cap.
    if priority_jobs and limit>=4:
        job=min(priority_jobs,key=lambda j:(attempts.get(j[0],0),priority(j)))
        selected.append(job)
        if job[0] in attempts:retry.remove(job)
        else:queues[job[2] or 'unconfirmed'].remove(job)
    # Prioritize today's/tomorrow's missing career highs within the existing cap.
    # Up to five of eight existing slots; put this lane before the optional
    # biography/retry lanes so they cannot crowd out the active daily board.
    # Preserve one slot for periodic rechecks and the existing retry gates.
    for _ in range(max(0,min(5,daily_slots))):
        if not daily_gaps or limit<8 or len(selected)>=limit-1:break
        eligible=[j for q in queues.values() for j in q if j[0] in daily_gaps]+[j for j in retry if j[0] in daily_gaps]
        if eligible:
            # Pair the remaining member of a doubles side with an already
            # selected lookup. This is potential completion, not confirmed data.
            selected_urls={j[0] for j in selected}
            def completion_gain(url):
                gap=daily_gaps[url]
                return gap.get('completableTodaySides',0)+sum(
                    count for partner,count in gap.get('todayPartnerGaps',{}).items()
                    if partner in selected_urls)
            job=min(eligible,key=lambda j:(daily_gaps[j[0]]['firstDay'], -completion_gain(j[0]), -streak_priority(daily_gaps[j[0]].get('auditStreak',0)), -daily_gaps[j[0]].get('auditUrgency',0), -daily_gaps[j[0]].get('todaySlots',0), -len(daily_gaps[j[0]].get('dates',[])), -len(daily_gaps[j[0]]['kinds']), -daily_gaps[j[0]]['slots'], attempts.get(j[0],0),priority(j)))
            selected.append(job)
            if job[0] in attempts:retry.remove(job)
            else:queues[job[2] or 'unconfirmed'].remove(job)
        else:break
    # Reserve at most one slot for a due transient retry with missing biography fields.
    # Do not repeatedly retry permanent identity failures or profiles with no explicit rank.
    if gaps and limit>=6 and len(selected)<limit-1:
        due=[j for j in retry if gaps.get(j[0]) and outcomes.get(j[0],{}).get('reason') in ('timeout','transport_error','http_error','rate_limited','access_denied')]
        if due:
            job=min(due,key=lambda j:(attempts[j[0]],priority(j)))
            selected.append(job);retry.remove(job)
    # Reserve one existing slot for a first-attempt biography gap in ITF/UTR.
    if levels and limit>=8 and len(selected)<limit-1:
        cycle=level_cycle if type(level_cycle) is int and level_cycle>=0 else len(attempts)
        target_groups=level_priority_order(candidates,gaps,levels,cycle)
        biography={'birthDate','heightCm','weightKg','hand','country'}
        physical={'heightCm','weightKg'}
        for group in target_groups:
            eligible=[j for q in queues.values() for j in q if group in levels.get(j[0],set()) and biography&set(gaps.get(j[0],[]))]
            if not eligible:continue
            job=min(eligible,key=lambda j:(-len(biography&set(gaps.get(j[0],[]))),-len(physical&set(gaps.get(j[0],[]))),priority(j)))
            selected.append(job);queues[job[2] or 'unconfirmed'].remove(job)
            break
    # Reserve one existing slot for unranked or newly dropped players with real profile gaps.
    if ranking_exceptions and limit>=8 and len(selected)<limit-1:
        eligible=[j for q in queues.values() for j in q if j[0] in ranking_exceptions]+[j for j in retry if j[0] in ranking_exceptions]
        if eligible:
            # Rotate the discipline preference without increasing the request cap.
            disciplines=('men-singles','women-singles','men-doubles','women-doubles','mixed')
            preferred=disciplines[(level_cycle or 0)%len(disciplines)]
            job=min(eligible,key=lambda j:(not ranking_exceptions[j[0]]['dropout'],preferred not in ranking_exceptions[j[0]]['types'],attempts.get(j[0],0),-len({'heightCm','weightKg'}&set(gaps.get(j[0],[]))),-len(gaps.get(j[0],[])),j[0]))
            selected.append(job)
            if job[0] in attempts:retry.remove(job)
            else:queues[job[2] or 'unconfirmed'].remove(job)
    # Reserve one existing slot for already verified profiles due for periodic recheck.
    # Otherwise a large first-attempt queue can starve past successes forever.
    if limit>=8 and len(selected)<limit:
        due=[j for j in retry if verified[j[0]] and now-attempts[j[0]]>=7*86400 and outcomes.get(j[0],{}).get('reason') not in ('name_mismatch','birth_date_mismatch','tour_mismatch','redirected_profile','profile_not_found')]
        if due:
            job=min(due,key=lambda j:(attempts[j[0]],priority(j)))
            selected.append(job);retry.remove(job)
    while len(selected)<limit and any(queues.values()):
        for group in order:
            if queues.get(group) and len(selected)<limit:selected.append(queues[group].popleft())
    retry.sort(key=lambda job:(len(verified[job[0]]),attempts[job[0]],priority(job)))
    return selected+retry[:max(0,limit-len(selected))]

def explorer_queue_outcomes(selected,attempted_urls,identity_urls,rank_successes,paused):
    """Separate identity acceptance from rank retrieval and unattempted jobs."""
    attempted=set(attempted_urls);accepted=set(identity_urls)
    if not accepted<=attempted or not 0<=rank_successes<=len(accepted)<=len(attempted)<=selected:
        raise ValueError('Inconsistent TennisExplorer queue outcome')
    return {'attempted':len(attempted),'identityAccepted':len(accepted),'rankAccepted':rank_successes,
            'identityOnly':len(accepted)-rank_successes,'identityFailed':len(attempted)-len(accepted),
            'deferred':selected-len(attempted),'sourcePausedAfter':bool(paused),
            'identityAcceptancePct':round(100*len(accepted)/len(attempted),2) if attempted else None}

def merge_verified_rank_observations(record,previous,player,tour,url):
    """Same identity only; preserve a better historical high and each field's observation date."""
    fresh=record.get('records',{})
    valid=validated_record(previous,player,tour,url)
    same=bool(valid and previous.get('birthDate') and previous.get('birthDate')==record.get('birthDate') and previous.get('tour')==record.get('tour'))
    out={}
    for kind in ('singles','doubles'):
        prior=valid.get(kind) if same else None
        new=fresh.get(kind)
        if new:
            new={**new,'checkedAt':record['checkedAt']}
        if prior and (not new or prior['rank']<new['rank']):
            out[kind]={**prior}
            if previous.get('checkedAt'):out[kind].setdefault('checkedAt',previous['checkedAt'])
        elif new:
            if prior and prior['rank']==new['rank'] and not new.get('date') and prior.get('date'):
                new['date']=prior['date']
                if prior.get('dateBasis'):new['dateBasis']=prior['dateBasis']
            out[kind]=new
    return out

def rank_recheck_audit(before,after,selected,attempted,fresh,cycle_start):
    """Count each discipline separately; retained evidence is not a new observation."""
    selected=set(selected);attempted=set(attempted)&selected
    out={'selectedProfiles':len(selected),'attemptedProfiles':len(attempted),'deferredProfiles':len(selected-attempted),'freshRankFields':0,'improvedRankFields':0,'unchangedRankFields':0,'newRankFields':0,'retainedRankFields':0,'sourceWorseFields':0,'missingRankFields':0}
    for url in attempted:
        old=before.get(url,{})
        latest=fresh.get(url,{})
        stored=after.get(url,{})
        for kind in ('singles','doubles'):
            previous=old.get(kind)
            observation=latest.get(kind)
            kept=stored.get(kind)
            if observation:
                if previous and observation['rank']>previous['rank']:
                    out['sourceWorseFields']+=1
                if kept and kept['rank']==observation['rank'] and kept.get('checkedAt') and kept['checkedAt']>=cycle_start:
                    out['freshRankFields']+=1
                    key='newRankFields' if not previous else 'improvedRankFields' if observation['rank']<previous['rank'] else 'unchangedRankFields'
                    out[key]+=1
                    continue
            if previous and kept and previous['rank']==kept['rank']:
                out['retainedRankFields']+=1
            elif not kept:
                out['missingRankFields']+=1
    return out

def rank_refresh_delta(before,after,attempted,fresh):
    """Compare validated ranks on the same attempted URLs, not roster totals."""
    urls=sorted(set(attempted))
    counters=('before','after','new','improved','unchanged','lost','worse','missingBoth','sourceMissing','sourceWorse','retainedWithoutFresh')
    result={'attemptedProfiles':len(urls),'byDiscipline':{k:{c:0 for c in counters} for k in ('singles','doubles')},'regressionDetails':[]}
    for u in urls:
        for kind,counts in result['byDiscipline'].items():
            old=before.get(u,{}).get(kind)
            new=after.get(u,{}).get(kind)
            observed=fresh.get(u,{}).get(kind)
            counts['before']+=int(bool(old));counts['after']+=int(bool(new))
            if not old and not new:counts['missingBoth']+=1
            elif not old:counts['new']+=1
            elif not new:counts['lost']+=1
            elif new['rank']<old['rank']:counts['improved']+=1
            elif new['rank']>old['rank']:counts['worse']+=1
            else:counts['unchanged']+=1
            if old and not observed:counts['sourceMissing']+=1
            if old and observed and observed['rank']>old['rank']:counts['sourceWorse']+=1
            if old and new and old['rank']==new['rank'] and not observed:counts['retainedWithoutFresh']+=1
            if old and (not new or new['rank']>old['rank']):
                result['regressionDetails'].append({'profileUrl':u,'discipline':kind,'beforeRank':old['rank'],'afterRank':new['rank'] if new else None})
    result['total']={c:sum(row[c] for row in result['byDiscipline'].values()) for c in counters}
    return result

def rank_lookup_reasons(attempted,outcomes):
    """One terminal lookup outcome per attempted profile; no unattempted jobs."""
    result={'success':{},'failure':{}}
    for url in set(attempted):
        reason=outcomes.get(url,{}).get('reason','unknown')
        if not isinstance(reason,str) or not re.fullmatch(r'[a-z_]{1,60}',reason):reason='unknown'
        bucket=result['success' if reason in ('verified_both','verified_partial') else 'failure']
        bucket[reason]=bucket.get(reason,0)+1
    return result

def daily_level_recovery(gaps,selected,attempted,records,candidates,outcomes):
    """Measured profile/discipline gaps by explicit fixture level; overlapping groups."""
    groups={}
    for url,gap in gaps.items():
        for level,kinds in gap.get('levelKinds',{}).items():
            if kinds:groups.setdefault(level,{})[url]={'kinds':set(kinds)}
    selected,attempted=set(selected),set(attempted)
    result={}
    for level,group in sorted(groups.items()):
        tried=attempted&set(group)
        outcome=daily_priority_outcome(group,tried,records,candidates)
        result[level]={**outcome,'eligibleProfiles':len(group),'selectedProfiles':len(selected&set(group)),
                       'lookupReasons':rank_lookup_reasons(tried,outcomes)}
    return result

def rank_refresh_history(history,report):
    """Keep at most 800 completed measured cycles within 366 days, including paused/empty cycles."""
    rows={}
    for raw in (history if isinstance(history,list) else [])+[report]:
        if not isinstance(raw,dict) or not isinstance(raw.get('total'),dict):continue
        try:
            stamp=dt.datetime.fromisoformat(raw['checkedAt'].replace('Z','+00:00'))
            if stamp.tzinfo is None:continue
            stamp=stamp.astimezone(dt.timezone.utc)
        except (KeyError,ValueError,TypeError,AttributeError,OverflowError):continue
        rows[stamp.isoformat()]={k:raw[k] for k in ('checkedAt','attemptedProfiles','selectedProfiles','lookupSuccesses','lookupFailures','sourcePaused','total','byDiscipline','lookupReasons','dailyLevelRecovery') if k in raw}
    if not rows:return []
    cutoff=(dt.datetime.fromisoformat(max(rows))-dt.timedelta(days=366)).isoformat()
    return [rows[k] for k in sorted(rows) if k>=cutoff][-800:]

def main():
    data=json.loads(OUT.read_text()) if OUT.exists() else {'players':{}}
    now=time.time()
    paused=False
    if MARKET.exists():
        state=json.loads(gzip.decompress(MARKET.read_bytes()))
        if state.get('sourceBackoffUntil',0)>now:
            print('TennisExplorer source pause active; running offline evidence only')
            paused=True
    if data.get('explorerRetryAfter',0)>now:
        print('TennisExplorer career-high pause active; running offline evidence only')
        paused=True
    records=data.setdefault('explorerPlayers',{})
    identities=data.setdefault('explorerIdentities',{})
    attempts=data.setdefault('explorerAttempts',{})
    outcomes=data.setdefault('explorerAttemptOutcomes',{})
    cohorts={}
    base_candidates=roster(cohorts)
    ranking_archive_admitted=ranking_exception_roster(base_candidates,cohorts,D)
    daily_day=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
    base_candidates,daily_roster_audit=daily_roster_candidates(base_candidates,D/'daily/dates',daily_day,cohorts)
    candidates,_=recover_identities(base_candidates,identities,records)
    candidates,_=recover_wta_archive_ids(candidates,D/'doubles-data/official-rankings',dt.datetime.now(dt.timezone.utc).date())
    candidates,_=reconcile_atp_ids(candidates,ROOT/'data/atp-career-high-evidence.json',ROOT/'data/atp-identity-catalog.json',dt.datetime.now(dt.timezone.utc).date())
    refresh_atp_online(candidates,data.setdefault('atpOnlinePhysical',{}),now,dt.datetime.now(dt.timezone.utc).date(),paused)
    save(data)
    verified={u:validated_record(records.get(u),p,t,u) for u,(p,t) in candidates.items()}
    pending=atp_pending_urls(candidates,verified,ROOT/'data/atp-career-high-evidence.json',dt.datetime.now(dt.timezone.utc).date())
    legacy,catalog=local_profile_sources()
    wta_physical,wta_stats=wta_physical_evidence(candidates,data.get('players',{}),ROOT/'data/wta-ranking-feeds',dt.datetime.now(dt.timezone.utc).date())
    prior_supplements,_=supplement_profile_fields(candidates,identities,records,legacy,catalog,dt.datetime.now(dt.timezone.utc).date(),wta_physical,wikidata_measurements(candidates,data.get('wikidataPhysical',{})),doubles_country_evidence(candidates,D/'doubles-data/index.json.gz',dt.datetime.now(dt.timezone.utc).date()),combined_atp_physical(candidates,data,dt.datetime.now(dt.timezone.utc).date())[0])
    gaps=missing_profile_fields(candidates,prior_supplements,identities,records,dt.datetime.now(dt.timezone.utc).date(),validated_supplements=True)
    queue_candidates=candidates
    queue_today=dt.datetime.now(dt.timezone.utc).date()
    queue_levels,queue_level_audit=observed_levels(candidates,D/'careers',queue_today)
    level_cycle=data.get('levelPriorityCycle',0)
    if type(level_cycle) is not int or level_cycle<0:level_cycle=0
    daily_day=dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).date()
    rank_priority=read_rank_priority(D/'daily/auto-column-coverage.json',dt.datetime.now(dt.timezone.utc))
    rank_streaks=read_rank_streaks(D/'daily/auto-column-coverage.json',dt.datetime.now(dt.timezone.utc))
    daily_gaps,daily_stats=daily_rank_gaps(candidates,verified,data,D/'daily/dates',daily_day,rank_priority,rank_streaks)
    daily_stats['priorStreakMatchSides']=len(rank_streaks)
    daily_stats['priorAuditPriorityMatchSides']=len(rank_priority)
    daily_stats['retryReadiness']=daily_retry_readiness(daily_gaps,verified,attempts,outcomes,now,paused)
    ranking_exceptions=ranking_exception_priority(D,candidates,gaps,daily_day)
    jobs=select_jobs(candidates,verified,attempts,outcomes,now,pending=pending,gaps=gaps,levels=queue_levels,level_cycle=level_cycle,daily_gaps=daily_gaps,daily_slots=5,ranking_exceptions=ranking_exceptions)
    data['profileRecoveryQueue']=recovery_queue_report([] if paused else jobs,gaps,verified,attempts)
    data['profileRecoveryQueue']['rankingExceptionPriority']={'archiveOnlyAdmitted':ranking_archive_admitted,'eligibleProfiles':len(ranking_exceptions),'dropoutProfiles':sum(p['dropout'] for p in ranking_exceptions.values()),'selectedProfiles':sum(u in ranking_exceptions for u,_,_ in ([] if paused else jobs)),'reservedSlotsPerBatch':1,'preferredDiscipline':('men-singles','women-singles','men-doubles','women-doubles','mixed')[(level_cycle or 0)%5],'scope':'latest verified complete ranking publications; rotating discipline preference within dropout priority; existing request budget and retry policy'}
    data['profileRecoveryQueue']['dailyRosterAdmission']=daily_roster_audit
    data['profileRecoveryQueue']['selectedByObservedLevel']={k:sum(k in queue_levels.get(u,set()) for u,_,_ in ([] if paused else jobs)) for k in ('itfWomen','itfMen','utr')}
    data['profileRecoveryQueue']['physicalGapByObservedLevel']=level_physical_gaps(candidates,gaps,queue_levels) if queue_level_audit['indexAvailable'] and queue_level_audit['shardsRead'] else {}
    data['profileRecoveryQueue']['biographyGapByObservedLevel']=level_queue_coverage(candidates,gaps,queue_levels,[] if paused else jobs) if queue_level_audit['indexAvailable'] and queue_level_audit['shardsRead'] else {}
    data['profileRecoveryQueue']['levelPriorityPolicy']={'cycle':level_cycle,'mode':'rotation' if level_cycle%3==2 else 'five_field_coverage','order':list(level_priority_order(candidates,gaps,queue_levels,level_cycle))}
    data['profileRecoveryQueue']['levelScope']='explicit retained completed-event levels; overlapping groups; selected jobs, not completed requests'
    data['profileRecoveryQueue']['periodicRankRechecksSelected']=sum(bool(verified[u]) and u in attempts and now-attempts[u]>=7*86400 for u,_,_ in ([] if paused else jobs))
    data['profileRecoveryQueue']['sourcePaused']=paused
    data['profileRecoveryQueue']['dailyCareerHighPriority']={**daily_stats,'day':daily_day.isoformat(),'selectedProfiles':sum(u in daily_gaps for u,_,_ in ([] if paused else jobs)),'prioritySlotsPerBatch':5,'scope':'today and next 30 days Bangkok; retained exact roster identities; missing confirmed ranks only; up to five existing slots per hourly batch'}
    data['profileRecoveryQueue']['dailyCareerHighPriority']['auditPrioritySelectedProfiles']=sum(daily_gaps.get(u,{}).get('auditUrgency',0)>0 for u,_,_ in ([] if paused else jobs))
    data['profileRecoveryQueue']['dailyCareerHighPriority']['selectedByStreakThreshold']={str(n):sum(daily_gaps.get(u,{}).get('auditStreak',0)>=n for u,_,_ in ([] if paused else jobs)) for n in (3,6,12,24)}
    data['profileRecoveryQueue']['dailyCareerHighPriority']['streakPolicy']='prior audit <=2h and same career-high definition; exact date/match/side; current identity gap; priority capped at 24 rounds, after date and side completion, before group urgency; existing cooldown and budget unchanged'
    data['profileRecoveryQueue']['dailyCareerHighPriority']['auditPriorityPolicy']='prior audit <=24h; exact date/match/side; only current verified identity gaps; date and potential side completion precede below-90 urgency; existing budget and cooldown unchanged'
    data['profileRecoveryQueue']['plannedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
    start=time.monotonic();success=0;failures=0;retained_physical=0
    attempted_urls=[];identity_urls=[]
    cycle_start=dt.datetime.now(dt.timezone.utc).isoformat()
    recheck_urls={u for u,_,_ in ([] if paused else jobs) if verified[u] and u in attempts and now-attempts[u]>=7*86400}
    recheck_before={u:dict(verified[u]) for u in recheck_urls}
    fresh_observations={}
    for url,p,tour in ([] if paused else jobs[:8]):
        if time.monotonic()-start>35:break
        attempts[url]=time.time();attempted_urls.append(url)
        try:
            with urllib.request.urlopen(url,timeout=8) as response:
                if url_key(response.geturl())!=url:raise ValueError('Redirected profile')
                body=response.read(3000001)
            if len(body)>3000000:raise ValueError('Oversized profile')
            record=parse(body,p,tour,url,allow_empty=True)
            record['checkedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
            retained_physical+=retain_partial_physical(record,identities.get(url),records.get(url),p,tour,url)
            record.pop('_absentPhysical',None)
            identities[url]={k:v for k,v in record.items() if k!='records'}
            identity_urls.append(url)
            if not record['records']:
                raise ValueError('No explicit career high')
            previous=records.get(url,{})
            fresh_observations[url]=dict(record['records'])
            record['records']=merge_verified_rank_observations(record,previous,p,tour,url)
            records[url]=record;success+=1
            outcomes[url]={'reason':'verified_both' if len(record['records'])==2 else 'verified_partial','attemptedAt':attempts[url]}
        except urllib.error.HTTPError as e:
            failures+=1
            outcomes[url]={'reason':attempt_reason(e),'attemptedAt':attempts[url]}
            if e.code in (403,429):
                from email.utils import parsedate_to_datetime
                delay=86400 if e.code==403 else 3600
                raw=e.headers.get('Retry-After','')
                try:delay=max(delay,int(raw) if raw.isdigit() else parsedate_to_datetime(raw).timestamp()-time.time())
                except (ValueError,TypeError,OverflowError):pass
                paused=True
                data['explorerRetryAfter']=time.time()+delay
                save(data);break
        except (OSError,ValueError) as e:
            failures+=1
            outcomes[url]={'reason':attempt_reason(e),'attemptedAt':attempts[url]}
        save(data)
    refresh_after={u:validated_record(records.get(u),candidates[u][0],candidates[u][1],u) for u in attempted_urls}
    rank_delta=rank_refresh_delta(verified,refresh_after,attempted_urls,fresh_observations)
    rank_delta.update(checkedAt=dt.datetime.now(dt.timezone.utc).isoformat(),startedAt=cycle_start,
                      selectedProfiles=data['profileRecoveryQueue']['selected'],lookupSuccesses=success,
                      lookupFailures=failures,sourcePaused=paused,
                      scope='TennisExplorer validated rank fields on attempted URLs before and after this batch; not combined source or daily match-side coverage')
    rank_delta['lookupReasons']=rank_lookup_reasons(attempted_urls,outcomes)
    rank_delta['dailyLevelRecovery']=daily_level_recovery(daily_gaps,[u for u,_,_ in jobs] if rank_delta['selectedProfiles'] else [],attempted_urls,records,candidates,outcomes)
    data['careerHighRefreshAudit']=rank_delta
    data['careerHighRefreshHistory']=rank_refresh_history(data.get('careerHighRefreshHistory'),rank_delta)
    print('TENNIS_CAREER_HIGH_REFRESH '+json.dumps(rank_delta,sort_keys=True),flush=True)
    recheck_after={u:validated_record(records.get(u),candidates[u][0],candidates[u][1],u) for u in recheck_urls}
    data['profileRecoveryQueue']['periodicRankRecheckAudit']=rank_recheck_audit(recheck_before,recheck_after,recheck_urls,attempted_urls,fresh_observations,cycle_start)
    data['profileRecoveryQueue']['dailyCareerHighPriority']['attemptedProfiles']=sum(u in daily_gaps for u in attempted_urls)
    # Measure the requested discipline, not just whether any rank was returned.
    daily_outcome=daily_priority_outcome(daily_gaps,attempted_urls,records,candidates)
    data['profileRecoveryQueue']['dailyCareerHighPriority'].update(daily_outcome)
    data['profileRecoveryQueue']['dailyCareerHighPriority']['attemptedByStreakThreshold']={str(n):sum(daily_gaps.get(u,{}).get('auditStreak',0)>=n for u in attempted_urls) for n in (3,6,12,24)}
    data['profileRecoveryQueue']['dailyCareerHighPriority']['outcomeByStreakThreshold']={str(n):daily_priority_outcome(daily_gaps,[u for u in attempted_urls if daily_gaps.get(u,{}).get('auditStreak',0)>=n],records,candidates) for n in (3,6,12,24)}
    print('TENNIS_DAILY_CAREER_HIGH_HOURLY '+json.dumps({'plannedAt':data['profileRecoveryQueue']['plannedAt'],'sourcePaused':paused,**data['profileRecoveryQueue']['dailyCareerHighPriority']},sort_keys=True),flush=True)
    if attempted_urls and queue_levels:data['levelPriorityCycle']=level_cycle+1
    data['profileRecoveryQueue'].update(explorer_queue_outcomes(data['profileRecoveryQueue']['selected'],attempted_urls,identity_urls,success,paused))
    candidates,identity_stats=recover_identities(base_candidates,identities,records)
    candidates,wta_id_stats=recover_wta_archive_ids(candidates,D/'doubles-data/official-rankings',dt.datetime.now(dt.timezone.utc).date())
    candidates,atp_identity_audit=reconcile_atp_ids(candidates,ROOT/'data/atp-career-high-evidence.json',ROOT/'data/atp-identity-catalog.json',dt.datetime.now(dt.timezone.utc).date())
    data['atpIdentityReconciliation']=atp_identity_audit
    data['atpIdentityCatalogCoverage']=atp_identity_audit['catalogEvidence']
    data['wtaArchiveIdentityCoverage']=wta_id_stats
    data['atpReviewedIdentityCoverage']=atp_identity_audit['careerEvidence']
    data['explorerIdentityCoverage']=identity_stats
    data['explorerPhysicalRetention']={'fieldsCarriedForward':retained_physical,'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'scope':'same verified full-date identity; explicit blank or absent field only; not new source observations'}
    category_evidence,category_stats=competition_evidence(candidates,D/'careers',dt.datetime.now(dt.timezone.utc).date())
    data['competitionCategoryEvidence']=category_evidence
    data['competitionCategoryCoverage']=category_stats
    wta_physical,wta_stats=wta_physical_evidence(candidates,data.get('players',{}),ROOT/'data/wta-ranking-feeds',dt.datetime.now(dt.timezone.utc).date())
    data['wtaPhysicalEvidenceCoverage']=wta_stats
    supplements,profile_stats=supplement_profile_fields(candidates,identities,records,legacy,catalog,dt.datetime.now(dt.timezone.utc).date(),wta_physical,wikidata_measurements(candidates,data.get('wikidataPhysical',{})),doubles_country_evidence(candidates,D/'doubles-data/index.json.gz',dt.datetime.now(dt.timezone.utc).date()),combined_atp_physical(candidates,data,dt.datetime.now(dt.timezone.utc).date())[0])
    data['profileRecoveryQueue']['rankingExceptionPriority']['attemptedProfiles']=sum(u in ranking_exceptions for u in attempted_urls)
    data['profileRecoveryQueue']['rankingExceptionPriority']['identityAccepted']=sum(u in ranking_exceptions for u in identity_urls)
    data['profileRecoveryQueue']['rankingExceptionPriority']['byDiscipline']={k:{'eligible':sum(k in p['types'] for p in ranking_exceptions.values()),'selected':sum(u in ranking_exceptions and k in ranking_exceptions[u]['types'] for u,_,_ in ([] if paused else jobs)),'attempted':sum(u in ranking_exceptions and k in ranking_exceptions[u]['types'] for u in attempted_urls),'identityAccepted':sum(u in ranking_exceptions and k in ranking_exceptions[u]['types'] for u in identity_urls)} for k in ('men-singles','women-singles','men-doubles','women-doubles','mixed')}
    data['profileFieldSupplement']=supplements
    data['profileFieldCoverage']=profile_stats
    _,atp_evidence_stats=combined_atp_physical(candidates,data,dt.datetime.now(dt.timezone.utc).date())
    data['atpPhysicalEvidenceCoverage']=atp_evidence_stats['reviewed']
    data['atpOnlineEvidenceCoverage']=atp_evidence_stats['online']
    today=dt.datetime.now(dt.timezone.utc).date()
    atp_audit={}
    atp=merge_atp_evidence(atp_seed_records(candidates,today),import_atp_evidence(candidates,ROOT/'data/atp-career-high-evidence.json',today,records,atp_audit))
    data['atpEvidenceAudit']=atp_audit
    data['atpPlayers']=atp
    archive=rebuild_archive(candidates,data,today)
    observed=apply_observed_dates(candidates,records,D/'daily/rankings',today,archive)
    coverage=coverage_report(candidates,records,attempts)
    data['explorerCoverage']={'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'scope':'exact URL-bound current and historical local roster; rank fields only; unknown or never ranked not counted','byTour':coverage,'archiveObservedDateFields':observed,'sourcePaused':paused}
    data['explorerAttemptCoverage']={'scope':'latest attempt only; prior verified ranks retained independently; legacy attempts have no recorded reason','byTour':summarize_attempts(candidates,attempts,outcomes),'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat()}
    data['combinedCoverage']={'scope':'verified exact roster identities; WTA/ATP official dates and archive-only observations counted separately','byTour':combined_coverage(candidates,records,data.get('players',{}),today,archive,atp),'checkedAt':dt.datetime.now(dt.timezone.utc).isoformat()}
    levels,level_audit=(queue_levels,queue_level_audit) if candidates==queue_candidates and today==queue_today else observed_levels(candidates,D/'careers',today)
    data['playerProfileCoverage']=profile_coverage(base_candidates,candidates,supplements,data['combinedCoverage']['byTour'],today,cohorts,levels if level_audit['indexAvailable'] and level_audit['shardsRead'] else None)
    data['playerProfileCoverage']['competitionLevelAudit']=level_audit
    data['playerProfileCoverage']['checkedAt']=dt.datetime.now(dt.timezone.utc).isoformat()
    final_gaps=missing_profile_fields(candidates,supplements,identities,records,today,validated_supplements=True)
    delta=profile_gap_changes(gaps,final_gaps)
    delta.update(checkedAt=data['playerProfileCoverage']['checkedAt'],sourcePaused=paused,rankLookupSuccesses=success,rankLookupFailures=failures)
    data['profileRefreshAudit']=delta
    data['profileRefreshLevelAudit']={'checkedAt':delta['checkedAt'],'scope':'same player URLs grouped by explicit retained event level at the end of this refresh; groups overlap; not additive','byLevel':grouped_gap_changes(gaps,final_gaps,levels) if level_audit['indexAvailable'] and level_audit['shardsRead'] else {}}
    data['profileCoverageHistory']=profile_coverage_history(data.get('profileCoverageHistory',[]),data['playerProfileCoverage'])
    data['profileCoverageGroupHistory']=grouped_profile_history(data.get('profileCoverageGroupHistory',{}),data['playerProfileCoverage'])
    print('TENNIS_PROFILE_REFRESH_AUDIT '+json.dumps(delta,sort_keys=True),flush=True)
    save(data)
    print(json.dumps({'source':'TennisExplorer','successful':success,'failed':failures,'retained':len(records),'datesInferred':0,'archiveObservedDateFields':observed,'sourcePaused':paused,'coverage':coverage}))

def probe_atp_online():
    """One read-only connection test; no writes, no retries, no authentication."""
    player={'name':'Taylor Fritz','birthDate':'1997-10-28','atpId':'FB98'}
    url='https://www.tennisexplorer.com/player/fritz-f1aa7/'
    source='https://www.atptour.com/en/players/taylor-harry-fritz/fb98/overview'
    report={'source':source,'mode':'read_only','checkedAt':dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        request=urllib.request.Request(source,headers={'User-Agent':'RallybookTennis/1.0 (https://github.com/pirat038038-BOAT/rallybook)'})
        with urllib.request.urlopen(request,timeout=10) as response:
            actual=response.geturl();body=response.read(2000001)
        if len(body)>2000000:raise ValueError('Oversized ATP response')
        codes=json.loads((ROOT/'scripts/data/country-codes.json').read_text())
        record=parse_atp_physical_overview(body,player,url,actual,dt.datetime.now(dt.timezone.utc).date(),codes)
        report.update(status='matched',fields=sorted(record['fields']))
    except urllib.error.HTTPError as e:report.update(status='http_error',httpStatus=e.code)
    except (OSError,ValueError,TypeError,KeyError) as e:report.update(status='transport_or_parse_error',errorType=type(e).__name__)
    print('TENNIS_ATP_LIVE_PROBE '+json.dumps(report,sort_keys=True),flush=True)
    return report

if __name__=='__main__':
    import sys
    args = sys.argv[1:]
    if args == ['--probe-atp-only']:
        probe_atp_online()
    elif args == ['--preview-archive']:
        offline_archive()
    elif args in ([], ['--apply-archive']):
        exclusive = runpy.run_path(str(ROOT / 'scripts/refresh-lock.py'))['exclusive']
        with exclusive('tennis-career-high') as locked:
            if not locked:
                raise SystemExit('Another tennis career-high collector is running')
            if args:
                offline_archive(apply=True)
            else:
                main()
    else:
        raise SystemExit('Use --probe-atp-only, --preview-archive, or --apply-archive')
