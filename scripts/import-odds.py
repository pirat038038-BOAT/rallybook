"""Join CC BY 4.0 historical closing prices to existing result rows.
Usage: python scripts/import-odds.py /path/to/downloads
Download the four atp/wta_matches_2025/2026.csv files from
https://huggingface.co/datasets/minmaxxxer/atp-wta-matches-with-odds
as odds-hf-<filename>. This never changes results or predicts odds.
"""
import csv,json,pathlib,re,sys,unicodedata,datetime,collections,math
ROOT=pathlib.Path(__file__).resolve().parents[1];DIR=pathlib.Path(sys.argv[1]);DIST=ROOT/'dist'
def norm(s):return re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower())
def match_name(short,full):
 if norm(short)==norm(full):return True
 tokens=short.strip().split()
 split=next((i for i,t in enumerate(tokens) if '.' in t),None)
 if split is None:
  return sorted(norm(t) for t in re.split(r'[\s-]+',short) if norm(t))==sorted(norm(t) for t in re.split(r'[\s-]+',full) if norm(t))
 if split==0:return False
 surname=norm(' '.join(tokens[:split]));name=norm(full)
 if not surname or surname not in name:return False
 # Surname boundaries come from the first dotted initial, including compound surnames.
 remaining=name.replace(surname,'',1)
 given=re.findall(r'[A-Za-z]+',' '.join(tokens[split:]))
 # Remove the contiguous surname from the full name before comparing given-name prefixes.
 full_norm=unicodedata.normalize('NFKD',full).encode('ascii','ignore').decode()
 full_words=[norm(t) for t in re.split(r'[\s-]+',full_norm) if norm(t)]
 surname_words=[norm(t) for t in re.split(r'[\s-]+',' '.join(tokens[:split])) if norm(t)]
 for word in surname_words:
  if word in full_words:full_words.remove(word)
 prefixes=[norm(t) for t in given]
 if not prefixes or not remaining:return False
 # A source may omit a first given name (Gabriela Ruse vs Elena Gabriela Ruse).
 pos=0
 for prefix in prefixes:
  found=next((i for i in range(pos,len(full_words)) if full_words[i].startswith(prefix)),None)
  if found is None:return False
  pos=found+1
 return True
def roundkey(r):return {'S':'SF','Q':'QF'}.get(r,r)
def scorekey(s):
 s=re.sub(r'\(\d+\)','',s).upper().replace('RET.','RET')
 # RET is stored separately in existing rows; a final 0-0 set has no played games.
 return ' '.join(t for t in s.split() if t not in ['RET','0-0'])
def day(s):return datetime.date.fromisoformat(s[:10])
def price(s):
 try:
  n=float(s);return n if math.isfinite(n) and n>1 else None
 except:return None
rosters={}
for file in ['players.js','male-data.js']:
 rosters.update({k:json.loads(v) for k,v in re.findall(r'const (\w+)=(.*?);(?:\n|$)',(DIST/file).read_text()) if k in ['players','players25','malePlayers','malePlayers25']})
report={};total=0
for gender,tour in [('men','atp'),('women','wta')]:
 for year in [2025,2026]:
  roster=rosters[('malePlayers' if gender=='men' else 'players')+('25' if year==2025 else '')];players={str(p['id']):p for p in roster}
  src=list(csv.DictReader((DIR/f'odds-hf-{tour}_matches_{year}.csv').open()))
  index=collections.defaultdict(list)
  for m in src:
   if price(m['winner_best_close_odds']) and price(m['loser_best_close_odds']):index[(roundkey(m['round']),scorekey(m['score']))].append(m)
  folder=DIST/'men'/str(year)/'matches' if gender=='men' else DIST/('2025/matches' if year==2025 else 'matches')
  n=ambiguous=0;source_ids=set()
  for f in folder.glob('*.json'):
   b=json.loads(f.read_text());changed=False
   for pid,d in b.items():
    p=players.get(pid)
    if not p:continue
    for row in d['rows']:
     candidates=[]
     if row[4].startswith('Q') and row[4] not in ['Q','QF']:continue # qualifying does not join tour main-draw data
     wn,ln=(p['name'],row[5]) if row[7] else (row[5],p['name'])
     for m in index[(roundkey(row[4]),scorekey(row[8]))]:
      delta=abs((day(m['start_time_utc'])-day(row[16] or row[0])).days)
      if delta>16:continue
      if not(match_name(m['winner_name'],wn) and match_name(m['loser_name'],ln)):continue
      candidates.append(m)
     if len(candidates)>1:ambiguous+=1;continue
     if not candidates:continue
     m=candidates[0];w,l=price(m['winner_best_close_odds']),price(m['loser_best_close_odds'])
     odds={'player':w if row[7] else l,'opponent':l if row[7] else w,'date':m['start_time_utc'][:10],'matchId':m['match_id'],'bookmakers':int(m['bookmakers']) if m['bookmakers'] else None,'source':'minmaxxxer','kind':'best_closing','matchingVersion':2}
     while len(row)<21:row.append(None)
     row[20]=odds;n+=1;source_ids.add(m['match_id']);changed=True
   if changed:f.write_text(json.dumps(b,ensure_ascii=False,separators=(',',':')))
  report[f'{gender}-{year}']={'playerRows':n,'sourceMatches':len(source_ids),'ambiguousSkipped':ambiguous,'sourceRows':len(src)};total+=n
# Count all retained verified prices, including earlier imports that remain valid.
for gender,year,folder in [('men',2025,'men/2025/matches'),('men',2026,'men/2026/matches'),('women',2025,'2025/matches'),('women',2026,'matches')]:
 records=[d for f in (DIST/folder).glob('*.json') for d in json.loads(f.read_text()).values()]
 counts=report[f'{gender}-{year}']
 counts['playersTotal']=len(records)
 counts['playersWithOdds']=sum(any(len(r)>20 and bool(r[20]) for r in d['rows']) for d in records)
 counts['resultRows']=sum(len(d['rows']) for d in records)
 counts['playerRows']=sum(sum(len(r)>20 and bool(r[20]) for r in d['rows']) for d in records)
total=sum(d['playerRows'] for d in report.values())
meta={'source':'Min Maxxxer / Tennis Odds Actor','url':'https://huggingface.co/datasets/minmaxxxer/atp-wta-matches-with-odds','license':'CC BY 4.0','licenseUrl':'https://creativecommons.org/licenses/by/4.0/','sourceUpdated':'2026-10-26','importedOn':'2026-11-02','kind':'best closing price across bookmakers; two sides may come from different bookmakers','matching':'compound surnames and given-name prefixes, both players, winner/loser, round, played-set score, date within 16 days; ambiguous matches excluded','coverage':report,'playerRows':total}
(DIST/'odds-metadata.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2));print(json.dumps(meta,ensure_ascii=False))
