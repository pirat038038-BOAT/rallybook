"""Additional verified match attributes for ESPN summaries already bound to a fixture."""
import re
import math

STAT={'foulsCommitted':'fouls','yellowCards':'yellow','redCards':'red','wonCorners':'corners',
      'saves':'saves','possessionPct':'poss','totalShots':'shots','shotsOnTarget':'onTarget',
      'accuratePasses':'accuratePasses','totalPasses':'passes','totalTackles':'tackles',
      'penaltyKickShots':'pens','offsides':'offsides','expectedGoals':'xg'}


def evidence(doc,g):
    formations=[]
    coaches=[]
    stats=[]
    for tid in (g['aId'],g['bId']):
        sheet=next((v for v in doc.get('rosters') or [] if str(v['team']['id'])==tid),{})
        f=sheet.get('formation') or ''
        formations.append(f if isinstance(f,str) and re.fullmatch(r'[1-6](-[1-6]){2,4}',f) and sum(map(int,f.split('-')))==10 else None)
        c=sheet.get('coach') or {}
        coaches.append(c.get('displayName') if isinstance(c,dict) else None)
        line={}
        for box in (doc.get('boxscore') or {}).get('teams') or []:
            if str(box.get('team',{}).get('id'))!=tid:
                continue
            for st in box.get('statistics') or []:
                k=STAT.get(st.get('name'))
                raw=str(st.get('displayValue','')).rstrip('%')
                if k and re.fullmatch(r'\d{1,4}(?:\.\d+)?',raw) and 0<=float(raw)<=(100 if k=='poss' else 2500):
                    line[k]=float(raw) if '.' in raw else int(raw)
        stats.append(line)
    result={}
    for key,pair in [('stats',stats),('formation',formations),('manager',coaches)]:
        if any(pair):result[key]=pair
    clips=[]
    for v in doc.get('videos') or []:
        title=v.get('headline') or ''
        href=((v.get('links') or {}).get('web') or {}).get('href') or ''
        if v.get('source')=='espn' and re.fullmatch(r'https://www\.espn\.com/video/clip/_/id/\d+(?:/[a-z0-9-]+)?',href):
            if href.split('/')[7]==str(v.get('id')) and re.search(r'\b(highlights?|scores?|goal|equaliz\w*|penalty|saves?)\b',title,re.I):
                clips.append(dict(url=href,title=title[:200],licensed=True))
    if clips:result['highlights']=clips[:4]
    return result
