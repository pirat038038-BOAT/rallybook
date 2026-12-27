"""Seed domestic futsal and join settled snooker games from licensed TVEvents.
Pass the licensed ZIP from the TVEvents 2026 Kaggle archive. Retain original
game IDs. Exclude potential duplicate leagues and ambiguous match identities.
"""
import argparse,gzip,json,runpy
from collections import defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
field=runpy.run_path(str(ROOT/'scripts/extra-field.py'))
center=runpy.run_path(str(ROOT/'scripts/extra-center.py'))
market=runpy.run_path(str(ROOT/'scripts/extra-markets.py'))
norm=market['name']
titles={'Italian Serie A Futsal':'Serie A','Croatian 1 HMNL':'HMNL','Polish Ekstraklasa Futsal':'Ekstraklasa',
        'Portuguese 1ª divisão Futsal':'1a Divisao','Czech 1 Futsal Liga':'1. Futsal liga',
        'Spanish Primera Division Futsal':'Primera Division','Brazilian Liga Futsal':'Liga Nacional',
        'Hungarian NB I Futsal':'NB I','Romanian Liga I Futsal':'Liga 1','Russian Super League Futsal':'Betcity Superliga',
        'Slovak Extraliga Futsal':'Extraliga'}
def fill(doc,records,at):
    s=doc['sport']
    prior={m['id'] for m in doc['matches']}
    by_date=defaultdict(list)
    for m in doc['matches']:
        by_date[m['date']].append((m,norm(s,m['a']),norm(s,m['b'])))
    for r in records:
        if s!=r['sport'] or not r['match_id'].isdigit() or r['outcome'] not in ('H','A','D'):continue
        mid='tvevents-'+r['match_id']
        if mid in prior:continue
        try:
            kick=center['instant'](r['kickoff_utc'])
            if kick.year!=2026 or kick>=at:continue
            x,y=int(r['home_score']),int(r['away_score'])
            if not 0<=min(x,y)<=max(x,y)<=100 or r['final_score']!=f'{x}:{y}':continue
            if r['outcome']!=('H' if x>y else 'A' if x<y else 'D'):continue
            left,right=r['home_team'].strip(),r['away_team'].strip()
            a,b=norm(s,left),norm(s,right)
            if not a or not b or a==b:continue
        except (TypeError,ValueError):continue
        q=field['tv_quote'](r,market['iso'](at))
        day=str(kick.astimezone(center['TZ']).date())
        dates={day,str(kick.date())}
        existing=[]
        title=titles.get(r['league'],r['league'])
        country=r['country'].replace('Czech-republic','Czech Republic').replace('South-america','South America')
        uncertain=False
        for date in dates:
            for m,ma,mb in by_date.get(date,()):
                if {ma,mb}=={a,b}:
                    reverse=ma==b
                    if m.get('score')==([y,x] if reverse else [x,y]) and m['status']=='completed':
                        if not m.get('start') or center['instant'](m['start'])==kick:existing.append((m,reverse))
                    uncertain=True
                elif m['country']==country and (m['competition']==title or (m.get('score') in ([x,y],[y,x]) and
                        (not m.get('start') or abs((center['instant'](m['start'])-kick).total_seconds())<7200))):
                    if m['provider']!=field['TV_PROVIDER']:uncertain=True
        if len(existing)==1:
            m,reverse=existing[0]
            if reverse and q:q['prices'].reverse()
        elif s=='futsal' and not uncertain and title and country and country not in ('Poland','Europe','World','International'):
            m=dict(id=mid,provider=field['TV_PROVIDER'],source=field['TV_DATA'],checkedAt=market['iso'](at),a=left,b=right,
                   country=country,competition=title,season=str(kick.year),date=day,start=r['kickoff_utc'],score=[x,y],
                   status='completed',winner={'H':'a','A':'b','D':'draw'}[r['outcome']])
            if 'Women' in title:m['gender']='women'
            doc['matches'].append(m);prior.add(mid)
            by_date[day].append((m,a,b))
        else:continue
        if q and not any(t['provider']==field['TV_PROVIDER'] for t in m.get('quotes',[])):
            m.setdefault('quotes',[]).append(q)
    doc['tvEvents']=field['TV_ATTR']
    doc['checkedAt']=max(doc['checkedAt'],market['iso'](at),key=center['instant'])
    doc['matches'].sort(key=lambda m:(m['date'],m.get('start') or '',m['id']))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path)
    source=p.parse_args().archive
    data=list(field['tv_records'](source.read_bytes(),('snooker','futsal')))
    for sport in ['snooker','futsal']:
        path=ROOT/'dist'/center['path'](sport)
        raw=path.read_bytes()
        doc=center['read'](raw,sport)
        fill(doc,data,datetime.fromtimestamp(source.stat().st_mtime,timezone.utc))
        encoded=gzip.compress(json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode(),mtime=0)
        center['validate'](sport,raw,encoded)
        print(sport,len(doc['matches']),sum(len(m.get('quotes',[]))for m in doc['matches']))
        path.write_bytes(encoded)
