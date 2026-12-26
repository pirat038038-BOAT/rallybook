"""CC0 competition calendars and scorelines. Never write to the main index."""
import datetime as dt
import json
from pathlib import Path
import re
from urllib.parse import quote

SERIES=json.loads(Path(__file__).with_name('series.json').read_text())

def series_url(series):
    query="""SELECT DISTINCT ?series ?event ?eventLabel ?start ?end ?winner ?winnerLabel WHERE {
      VALUES ?series { """+' '.join('wd:'+qid for qid in series)+""" }
      ?event wdt:P3450|wdt:P31|wdt:P179 ?series ; p:P580/psv:P580 ?sv .
      ?sv wikibase:timeValue ?start ; wikibase:timePrecision ?precision . FILTER(?precision >= 11)
      OPTIONAL { ?event p:P582/psv:P582 ?ev . ?ev wikibase:timeValue ?end ; wikibase:timePrecision ?pr . FILTER(?pr >= 11) }
      OPTIONAL { ?event wdt:P1346 ?winner }
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en,th,fr,de,es,it". }
    } LIMIT 5000"""
    return 'https://query.wikidata.org/sparql?format=json&query='+quote(query,safe='')

def qid(item):
    match=re.fullmatch(r'https?://www\.wikidata\.org/entity/(Q[1-9]\d*)',item)
    return match[1] if match else ''

def text(v):
    return v.strip() if isinstance(v,str) and 0<len(v.strip())<=180 and not re.search(r'[<>\x00-\x1f]',v) else ''

def date(v):
    try:
        return dt.date.fromisoformat(v).isoformat() if isinstance(v,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',v) else ''
    except ValueError:
        return ''

def calendar(raw,series,day):
    doc=json.loads(raw)
    if not {'series','event','eventLabel','start','winner','winnerLabel','end'}<=set(doc['head']['vars']):
        raise ValueError('unexpected query result')
    rows=doc['results']['bindings']
    if not isinstance(rows,list) or len(rows)>=5000:
        raise ValueError('missing or truncated query result')
    grouped={}
    for r in rows:
        v={k:b['value'] for k,b in r.items()}
        key=qid(v['series'])
        event=qid(v['event'])
        if key not in series or not event or event in series:
            continue
        start=date(v['start'].split('T')[0])
        end=date(v.get('end','').split('T')[0])
        title=text(v['eventLabel'])
        if not start or start<'1900-01-01' or start>(day+dt.timedelta(days=548)).isoformat() or not title or (end and end<start) or title==event:
            continue
        main,ends,names=grouped.setdefault(event, [set(),set(),set()])
        main.add((start,title,series[key]))
        if end:ends.add(end)
        winner=qid(v.get('winner',''))
        name=text(v.get('winnerLabel',''))
        if winner and name and name!=winner:names.add(name)
    data=[]
    for event,(main,ends,names) in grouped.items():
        if len(main)!=1 or len(ends)>1:continue
        start,title,category=next(iter(main))
        end=next(iter(ends),'')
        if (end or start)>day.isoformat():names.clear()
        data.append([start,end,title,category,' / '.join(sorted(names)),event])
    return sorted(data,reverse=True)

LEAGUES={'at.1':'Austria','at.2':'Austria 2','be.1':'Belgium','de.1':'Bundesliga','de.2':'2. Bundesliga',
         'en.1':'Premier League','en.2':'Championship','en.3':'League One','en.4':'League Two',
         'es.1':'La Liga','es.2':'Segunda División','fr.1':'Ligue 1','fr.2':'Ligue 2','gr.1':'Greece',
         'it.1':'Serie A','it.2':'Serie B','nl.1':'Eredivisie','pt.1':'Portugal','sco.1':'Scotland','tr.1':'Turkey'}

def pair(values):
    return isinstance(values,list) and len(values)==2 and all(type(n) is int and 0<=n<100 for n in values)

def league_matches(raw,season,day):
    doc=json.loads(raw)
    rows=doc['matches']
    name=text(doc['name'])
    if not name or not isinstance(rows,list) or len(rows)>1200:
        raise ValueError('invalid league')
    seen={}
    year=int(season[:4])
    for m in rows:
        d=date(m.get('date'))
        a,b=text(m.get('team1')),text(m.get('team2'))
        if not a or not b or a==b or not d or d<str(year)+'-07-01' or d>str(year+1)+'-07-31' or d>=day.isoformat():continue
        score=m.get('score') or {}
        if pair(score):
            ft,ht=score,None
        elif isinstance(score,dict):
            ft,ht=score.get('ft'),score.get('ht')
        else:continue
        if not pair(ft):continue
        if ht is not None and (not pair(ht) or ht[0]>ft[0] or ht[1]>ft[1]):continue
        # These league files have no provider IDs. Keep the original label
        # order in the public ID, but detect reversed copies on the same day.
        sides=sorted(' '.join(team.split()).casefold() for team in (a,b))
        if sides[0]==sides[1]:continue
        key=(d,*sides)
        seen[key]=None if key in seen else [d,a,b,*ft,*(ht or [None,None]),d+'|'+a+'|'+b,name]
    return sorted((r for r in seen.values() if r),reverse=True)

def sources(day):
    for sport,series in SERIES.items():
        read=lambda raw,series=series:calendar(raw,series,day)
        yield dict(id='wikidata-'+sport,sport=sport,provider='Wikidata',name='Wikidata · ปฏิทินและผู้ชนะ',
                   url=series_url(series),link='https://www.wikidata.org/wiki/Wikidata:Data_access',unit='รายการ',
                   note='วันเริ่มตามแหล่งข้อมูล เปิดรหัส Q เพื่อตรวจสอบ ผู้ชนะมีเฉพาะบางรายการ',
                   parse=lambda raw,read=read:[r[0] for r in read(raw)],records=read)
    # Fixed editions. A future season must be checked for available files before registration.
    for first,leagues in [(2025,LEAGUES),(2026,['de.1','en.1','en.2','es.1','fr.1','it.1','nl.1','pt.1'])]:
        yield from league_sources(day,first,leagues)

def league_sources(day,first,leagues):
    year=first+1
    season=str(year-1)+'-'+str(year)[-2:]
    for code in leagues:
        label=LEAGUES[code]
        read=lambda raw:league_matches(raw,season,day)
        yield dict(id=f'openfootball-{first}-'+code.replace('.','-'),sport='football',provider='OpenFootball',
                   name='OpenFootball · '+label+' '+season,unit='คู่',
                   url=f'https://raw.githubusercontent.com/openfootball/football.json/master/{season}/{code}.json',
                   link=f'https://github.com/openfootball/football.json/blob/master/{season}/{code}.json',
                   note='ผลจบตามวันที่ต้นทาง เฉพาะฤดูกาลที่ระบุ ยังไม่ได้แปลงวันเป็นเวลาไทย',
                   parse=lambda raw,read=read:[r[0] for r in read(raw)],records=read)
