"""Verified duplicate feed identifiers. Never merge on approximate kickoff or name alone."""
from collections import defaultdict
from datetime import datetime, timezone
import re

def consolidate(code,rows,clubs):
    if code!='FB':return {}
    # Primary and replica, competition scope independently reviewed for this edition.
    pair=('G0416/2026/','XFBD5B6B68D1/2026/')
    def side(v):
        name=' '.join(v.casefold().split())
        return clubs.get(name,('',name))[1]
    grouped=defaultdict(lambda:[[],[]])
    for r in rows:
        if not r['id'].startswith(pair) or r['status']!='completed' or not r.get('start'):continue
        if not re.fullmatch(r'\d{1,2}\s*[-:]\s*\d{1,2}',str(r.get('score',''))):continue
        when=datetime.fromisoformat(r['start'].replace('Z','+00:00'))
        if not when.tzinfo or any(re.search(r'\b(tbd|unknown|tba)\b',r[k],re.I) for k in 'ab'):continue
        key=(r['date'],when.astimezone(timezone.utc),side(r['a']),side(r['b']))
        grouped[key][int(r['id'].startswith(pair[1]))].append(r)
    aliases={}
    for main,copy in grouped.values():
        if len(main)!=1 or len(copy)!=1:continue
        left,right=main[0],copy[0]
        if re.findall(r'\d+',left['score'])!=re.findall(r'\d+',right['score']):continue
        if left.get('winner') and right.get('winner') and left['winner']!=right['winner']:continue
        if any(right.get(k) for k in ('prices','history','otherBooks')):continue
        left.setdefault('also',[]).append({k:right[k] for k in ('id','a','b','provider','source','url','matchProvider','matchCheckedAt') if right.get(k)})
        aliases[right['id']]=left['id']
    return aliases
