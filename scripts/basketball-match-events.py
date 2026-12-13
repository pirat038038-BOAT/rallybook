"""Conservative source-reported final ESPN play-by-play projection.
No inferred possessions, substitution lineups or play sequence.
"""
import re
def count(v):
    if type(v) is int and 0<=v<=1000:return v
    if isinstance(v,str) and re.fullmatch(r'[0-9]{1,4}',v) and int(v)<=1000:return int(v)
    return None

def clock_value(v):
    if not isinstance(v,str):return None
    m=re.fullmatch(r'(\d{1,2}):([0-5]\d)(?:\.(\d))?',v)
    if m:return (int(m[1])*60+int(m[2]))*10+int(m[3] or 0)
    if re.fullmatch(r'\d{1,2}\.\d',v):
        a,b=v.split('.');return int(a)*10+int(b)
    return None

def parse_events(doc,box,feed):
    if not isinstance(box,dict) or box.get('basis')!='exact_final_espn_boxscore':return None
    if feed not in ('basketball/nba','basketball/wnba','basketball/mens-college-basketball','basketball/womens-college-basketball'):return None
    ids,final=box.get('teamIds'),box.get('score')
    if not isinstance(ids,list) or len(ids)!=2 or len(set(ids))!=2 or not isinstance(final,list) or len(final)!=2 or any(type(v) is not int or v<0 for v in final):return None
    plays=doc.get('plays')
    if not isinstance(plays,list) or not 1<=len(plays)<=4000:return None
    regulation=2 if feed=='basketball/mens-college-basketball' else 4
    length=1200 if regulation==2 else 720 if feed=='basketball/nba' else 600
    seen=set();events=[];previous=[0,0];last_period=0;last_clock=0
    for p in plays:
        if not isinstance(p,dict):return None
        pid=str(p.get('id'));period=p.get('period');clock=p.get('clock');typ=p.get('type')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',pid) or pid=='None' or pid in seen:return None
        if not isinstance(period,dict) or not isinstance(clock,dict):return None
        number=period.get('number');raw_clock=clock.get('displayValue');ticks=clock_value(raw_clock)
        if type(number) is not int or not 1<=number<=20 or ticks is None or ticks>10*(length if number<=regulation else 300):return None
        if number<last_period or number>last_period+1 or number==last_period and ticks>last_clock:return None
        score=[count(p.get('homeScore')),count(p.get('awayScore'))]
        if any(v is None for v in score):return None
        delta=[score[i]-previous[i] for i in range(2)]
        scoring=p.get('scoringPlay')
        if type(scoring) is not bool or min(delta)<0:return None
        team=p.get('team');tid=str(team.get('id')) if isinstance(team,dict) and team.get('id') is not None else None
        if tid is not None and tid not in ids:return None
        if scoring:
            value=count(p.get('scoreValue'))
            if tid not in ids or value not in (1,2,3,4) or delta[ids.index(tid)]!=value or delta[1-ids.index(tid)]!=0:return None
        elif delta!=[0,0]:return None
        text=p.get('text');label=typ.get('text') if isinstance(typ,dict) else None
        if not isinstance(text,str) or not text.strip() or len(text)>1000:return None
        if not isinstance(label,str) or not label.strip() or len(label)>120:return None
        seen.add(pid);events.append({'id':pid,'period':number,'clock':raw_clock,'clockTenths':ticks,'teamId':tid,'type':label,'text':text,'score':score,'scoring':scoring})
        previous=score;last_period=number;last_clock=ticks
    if previous!=final or last_period<regulation:return None
    return {'basis':'exact_final_espn_score_reconciled_plays','regulationPeriods':regulation,'events':events}
