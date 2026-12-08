"""Parse public bookmaker quotes with exact identities and canonical A/B orientation."""
import hashlib,re,urllib.parse
from lxml import html
BASE='https://www.tennisexplorer.com'
def canon(u):return urllib.parse.urljoin(BASE,str(u or '')).split('?')[0].rstrip('/')+'/'
def text(e):return ' '.join(e.text_content().split())
def expected_members(p):
 if p.get('members'):return {canon(m['url']) for m in p['members']}
 u=canon(p['url']);m=re.fullmatch(re.escape(BASE)+r'/doubles-team/([^/]+)/([^/]+)/',u)
 return {BASE+'/player/'+s+'/' for s in m.groups()} if m else {u}
class ParticipantIdentityError(ValueError):
 def __init__(self,reason,expected,observed,scoreboards):
  super().__init__('Source participant identity mismatch; quote rows rejected')
  self.identity_evidence={'reason':reason,'expected':[sorted(x) for x in expected],
   'observed':[sorted(x) for x in observed],'scoreboardCount':len(scoreboards),
   'scoreboards':[[sorted({p['url'] for p in side}) for side in board] for board in scoreboards]}

def sides(doc,players):
 groups=[[],[]];scoreboards=[]
 for t in doc.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," gDetail ")]'):
  heads=t.xpath('./thead/tr/th[contains(@class,"plName")]')
  if len(heads)!=2:continue
  current=[[],[]]
  for i,h in enumerate(heads):
   links=h.xpath('.//a[contains(@href,"/player/")]')
   for a in links:current[i].append({'url':canon(a.get('href')),'name':text(a)})
  scoreboards.append(current)
  for i in range(2):groups[i].extend(current[i])
 source=[{p['url'] for p in group} for group in groups];expected=[expected_members(p) for p in players]
 # Singles and full-team scoreboards must independently confirm the same orientation.
 # TennisExplorer also renders doubles as two player-pair tables. Accept only exactly
 # two disjoint one-player-per-side tables whose union proves both complete teams.
 if not scoreboards:reason='scoreboard_missing'
 elif not all(expected) or expected[0]&expected[1]:reason='invalid_expected_identity'
 elif not all(source):reason='source_participant_missing'
 else:
  candidates=[[{p['url'] for p in group} for group in board] for board in scoreboards]
  if all(pair==expected for pair in candidates):return [0,1],scoreboards[0]
  if all(pair==expected[::-1] for pair in candidates):return [1,0],scoreboards[0]
  split_doubles=(len(candidates)==2 and all(len(team)==2 for team in expected)
   and all(len(side)==1 for pair in candidates for side in pair)
   and all(not(candidates[0][i]&candidates[1][i]) for i in (0,1)))
  if split_doubles:
   if source==expected:return [0,1],groups
   if source==expected[::-1]:return [1,0],groups
  reason='conflicting_or_incomplete_scoreboards' if len(scoreboards)>1 else 'participant_set_mismatch'
 raise ParticipantIdentityError(reason,expected,source,scoreboards)
def value(cell):
 boxes=cell.xpath('./div[contains(concat(" ",normalize-space(@class)," ")," odds-in ")]')
 if not boxes:return None
 box=boxes[0];raw=' '.join(box.xpath('./text()')).strip();m=re.fullmatch(r'(\d+(?:[.,]\d+)?)',raw)
 if not m:return None
 price=float(m[1].replace(',','.'))
 if not 1<price<100000:return None
 changes=[];opening=None;opened=False
 for tr in box.xpath('.//div[contains(@class,"odds-change-div")]/table/tr'):
  cells=tr.xpath('./td')
  if any('Opening odds' in text(c) for c in cells):opened=True;continue
  if len(cells)<2 or not re.fullmatch(r'\d\d\.\d\d\.\s*\d\d:\d\d',text(cells[0])):continue
  try:p=float(text(cells[1]).replace(',','.'))
  except ValueError:continue
  if not 1<p<100000:continue
  item={'time':text(cells[0]),'price':p}
  if opened:opening=item
  else:changes.append(item)
 prior=changes[1] if len(changes)>1 and abs(changes[0]['price']-price)<0.00001 else None
 return {'price':price,'time':changes[0]['time'] if changes and abs(changes[0]['price']-price)<0.00001 else None,'previous':prior,'delta':round(price-prior['price'],4) if prior else None,'opening':opening,'timezone':'unconfirmed'}
def numeric_line(s):
 # Only normalize a single explicit decimal. Never reinterpret split or
 # text-labelled lines as a single number.
 if not re.fullmatch(r'[+-]?\d+(?:[.,]\d+)?',s.strip()):return None
 from decimal import Decimal
 n=Decimal(s.strip().replace(',','.'))
 return '0' if not n else format(n.normalize(),'f')
def flip_line(s):
 normalized=numeric_line(s)
 if normalized is not None:return normalized[1:] if normalized.startswith('-') else ('-'+normalized if normalized!='0' else '0')
 return re.sub(r'[+-]?\d+(?:\.\d+)?',lambda m:format(-float(m[0]),'g'),s)
def market_scope(family,heading):
 # Interpret only explicit source labels; a set number identifies a period,
 # not the unit of measurement (e.g. "1st Set - Total Games").
 h=heading.casefold().strip()
 sm=re.search(r'\b([1-5])(?:st|nd|rd|th)\s*set\b',h) or re.search(r'\bset\s*([1-5])\b(?![.,]\d)',h) or re.search(r'(?<![+\-\d.,])\b([1-5])\s+set\b',h)
 period='set-'+sm[1] if sm else 'match'
 if family=='moneyline':unit='winner'
 elif family=='correctScore':unit='score'
 elif re.search(r'\bgames?\b',h):unit='games'
 elif period=='match' and re.search(r'\bsets?\b',h):unit='sets'
 else:unit='unconfirmed'
 return period,unit

def add_selection(quote,selection,value):
 # Contradictory prices for the same book/scope/snapshot are not usable
 # current quotes. Preserve a conflict marker even if a later row repeats.
 rejected=quote.setdefault('_conflicts',set())
 if selection in rejected:return
 old=quote['selections'].get(selection)
 if old is not None and old['price']!=value['price']:
  rejected.add(selection);quote['selections'].pop(selection,None)
 elif old is None:quote['selections'][selection]=value

def parse(body,players,mid,checked_at):
 doc=html.fromstring(body)
 try:order,source_people=sides(doc,players)
 except ParticipantIdentityError as error:
  if error.identity_evidence.get('reason')=='scoreboard_missing':
   # Structural evidence only: missing scoreboard never authorizes quotes.
   # Distinguish changed markup from pages with no recognized match content.
   detail_tables=doc.xpath('//table[contains(concat(" ",normalize-space(@class)," ")," gDetail ")]')
   menu=doc.xpath('//*[@id="oddsMenu-1"]')
   rows=doc.xpath('//*[@id="oddsMenu-1-data"]/table//tr/td[contains(concat(" ",normalize-space(@class)," ")," k1 ") or contains(concat(" ",normalize-space(@class)," ")," k2 ")]')
   if rows:shape='winner_cells_without_scoreboard'
   elif detail_tables:shape='detail_table_without_scoreboard'
   elif menu:shape='winner_menu_without_scoreboard'
   else:shape='no_recognized_match_structure'
   error.identity_evidence['pageStructure']=shape
  raise
 reverse=order==[1,0];conflicts={};markets={k:[] for k in ['moneyline','totals','handicap','correctScore','oddEven']}
 for family,tab in [('moneyline',1),('totals',2),('handicap',3),('correctScore',4),('oddEven',5)]:
  if family=='oddEven' and not re.search(r'odd.?even',' '.join(doc.xpath('//*[@id="oddsMenu-5"]//text()')),re.I):continue
  tables=doc.xpath('//*[@id="oddsMenu-'+str(tab)+'-data"]/table');groups={}
  for table in tables:
   heading='Home/Away' if family=='moneyline' else ''
   for tr in table.xpath('./tbody/tr|./tr'):
    if 'odds-type' in (tr.get('class') or '').split():heading=text(tr);continue
    cells=tr.xpath('./td');brands=tr.xpath('./td[1]/a/span[contains(concat(" ",normalize-space(@class)," ")," t ")]')
    if not brands:continue
    book=text(brands[0]);line=text(cells[1]) if family!='moneyline' and len(cells)>1 else ''
    period,unit=market_scope(family,heading)
    if family in ('totals','handicap'):
     normalized=numeric_line(line)
     if normalized is not None:line=normalized
    if family=='handicap' and reverse:line=flip_line(line)
    outcome=None
    if family=='correctScore':
     if not re.fullmatch(r'\d+:\d+',line):continue
     outcome=':'.join(line.split(':')[::-1]) if reverse else line;line=''
    key=(period,unit,line);group=groups.setdefault(key,{'id':hashlib.sha256((family+'|'+ '|'.join(key)).encode()).hexdigest()[:12],'period':period,'unit':unit,'line':line,'sourceLabel':heading,'outcomes':[],'bookmakers':{}})
    quote=group['bookmakers'].setdefault(book,{'name':book,'selections':{}});found={}
    for klass,label in [('k1','A'),('k2','B')]:
     c=tr.xpath('./td[contains(concat(" ",normalize-space(@class)," ")," '+klass+' ")]')
     if c:
      v=value(c[0])
      if v:found[label]=v
    if family in ['moneyline','handicap']:
     for side,i in [('A',0),('B',1)]:
      source_side='A' if order[i]==0 else 'B'
      if source_side in found:add_selection(quote,side,found[source_side])
     group['outcomes']=['A','B']
    elif family=='totals':
     for k,v in found.items():add_selection(quote,'Over' if k=='A' else 'Under',v)
     group['outcomes']=['Over','Under']
    elif family=='correctScore':
     if 'A' in found:add_selection(quote,outcome,found['A']);group['outcomes']=sorted(set(group['outcomes']+[outcome]))
    else:
     for k,v in found.items():add_selection(quote,'Odd' if k=='A' else 'Even',v)
     group['outcomes']=['Odd','Even']
  for g in groups.values():
   for b in g['bookmakers'].values():
    n=len(b.pop('_conflicts',set()))
    if n:conflicts[family]=conflicts.get(family,0)+n
   g['bookmakers']=[b for b in g['bookmakers'].values() if b['selections']]
   if g['bookmakers']:markets[family].append(g)
 statuses={}
 for family,tab in [('moneyline',1),('totals',2),('handicap',3),('correctScore',4),('oddEven',5)]:
  labels=doc.xpath('//*[@id="oddsMenu-'+str(tab)+'"]//text()');label=' '.join(labels);reported=re.search(r'\((\d+)\)',label)
  statuses[family]={'state':'available' if markets[family] else 'not_offered' if reported and int(reported[1])==0 else 'unconfirmed','reportedOffers':int(reported[1]) if reported else None}
 return {'marketStatus':statuses,'conflictingSelectionsRejected':conflicts,'id':mid,'provider':'TennisExplorer','source':BASE+'/match-detail/?id='+mid.removeprefix('te-'),'checkedAt':checked_at,'sourceHash':hashlib.sha256(body).hexdigest(),'participantProof':[[p['url'] for p in expected] for expected in [[{'url':u} for u in sorted(expected_members(p))] for p in players]],'sourceOrder':order,'markets':markets,'limitations':['Quote timestamps use the source clock; its timezone is not confirmed.','Missing markets/bookmakers are unknown, not zero.']}
