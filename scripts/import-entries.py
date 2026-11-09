"""Import published Challenger entry lists and the official Paris acceptance list.
Entries are declarations, not guaranteed appearances; sources retain precedence.
Usage: python scripts/import-entries.py /path/to/downloads
"""
import pathlib,re,json,sys,unicodedata
ROOT=pathlib.Path(__file__).resolve().parents[1];D=pathlib.Path(sys.argv[1]);s=(ROOT/'dist/male-data.js').read_text();ps=json.loads(re.search(r'const malePlayers=(.*?);\n',s).group(1))
def norm(s):return re.sub('[^a-z0-9]','',unicodedata.normalize('NFD',s).encode('ascii','ignore').decode().lower())
lookup={norm(p['name']):p for p in ps}
aliases={'Daniel Merida':'Daniel Merida Aguilar','Aleksandr Shevchenko':'Alexander Shevchenko','Diego Dedura':'Diego Dedura Palomero','Andy Andrade':'Andres Andrade','Igor Marcondes':'Igor Ribeiro Marcondes','Jay Friend':'Jay Dylan Hara Friend','Abdullah Shelbayh':'Abedallah Shelbayh','Alafia Ayeni':'Olukayode Alafia Damina Ayeni','James Trotter':'James Kent Trotter','Duncan CAN CO Chan':'Duncan Chan','Gabriel PR Debru':'Gabriel Debru','Govind PR Nanda':'Govind Nanda','Jack USA JR Kennedy':'Jack Kennedy','Max GER JR Schoenhaus':'Max Schoenhaus','Max SWE CO Dahlin':'Max Dahlin','Niels GER JR McDonald':'Niels McDonald','Nikita UZB JR Belozertsev':'Nikita Belozertsev','Patrick PR Maloney':'Patrick Maloney','Ryan PR Peniston':'Ryan Peniston','Sebastian USA CO Gorzny':'Sebastian Gorzny'}
for alias,name in aliases.items():
 if norm(name) in lookup:lookup[norm(alias)]=lookup[norm(name)]
entries={};unmatched=set();eventnames=set()
def add(name,event,date,status,source,detail='',surface=None,level=None):
 p=lookup.get(norm(name))
 if not p:unmatched.add(name);return
 items=entries.setdefault(str(p['id']),[])
 if any(x['tournament']==event and x['date']==date for x in items):return
 items.append({'tournament':event,'date':date,'status':status,'detail':detail,'source':source,'sourceDate':'2026-11-02','surface':surface,'level':level});eventnames.add(event)
for filename,date,url in [('entry46','2026-11-09','https://www.spaziotennis.com/trn/ent/entry-list-atp-challenger-2026-week-45-orleans-lima-knoxville-brisbane-matsuyama-brisbane-monastir/145160'),('entry47','2026-11-16','https://www.spaziotennis.com/trn/ent/entry-list-atp-challenger-2026-week-46-helsinki-metz-drummondville-kobe-sydney-montevideo-champaign/145488')]:
 text=(D/(filename+'-plain.txt')).read_text();text=text[text.index('ENTRY LIST CHALLENGER WEEK'):]
 event=None;status='entered';level=None
 for line in text.splitlines():
  line=line.strip()
  m=re.fullmatch(r'ENTRY LIST ATP CHALLENGER (\d+) (.+)',line)
  if m:event=m[2].title();level='ATP Challenger '+m[1];status='entered';continue
  if line=='ALTERNATES':status='alternate';continue
  if not event:continue
  m=re.fullmatch(r'(?:\d+\s+)?([A-Za-zÀ-ž .’\-]+),\s*([A-Za-zÀ-ž .’\-]+?)(?:\s+\(\d+\))?\s+(?:[A-Z]{3}\s+)?(?:NG\s+|PR\s+)?\d+',line)
  if m:add(m[2]+' '+m[1],event,date,status,url,'รายชื่อที่ประกาศ อาจสมัครหลายรายการในสัปดาห์เดียวกัน; ยังไม่ยืนยันการลงเล่น',level=level)
primary='https://www.prod.rolexparismasters.com/en/news/article/2026-edition-entry-list-40-years-stars-zverev-alcaraz-djokovic-rune-french-players'
pdf='https://app-rpm.cdn.prismic.io/app-rpm/dxAW08Ib4LGSTH_1_Entrylist-MainDrawParis2026-27octobre.pdf'
names='Alexander Zverev|Carlos Alcaraz|Ben Shelton|Daniil Medvedev|Flavio Cobolli|Novak Djokovic|Alex de Minaur|Frances Tiafoe|Arthur Fils|Taylor Fritz|Rafael Jodar|Valentin Vacherot|Holger Rune|Jiri Lehecka|Learner Tien|Tommy Paul|Brandon Nakashima|Francisco Cerundolo|Luciano Darderi|Andrey Rublev|Casper Ruud|Lorenzo Musetti|Alejandro Davidovich Fokina|Karen Khachanov|Alexander Blockx|Alejandro Tabilo|Tomas Martin Etcheverry|Ugo Humbert|Arthur Rinderknech|Hubert Hurkacz|Alex Michelsen|Ignacio Buse|Arthur Fery|Matteo Arnaldi|Zizou Bergs|Cameron Norrie|Botic van de Zandschulp|Denis Shapovalov|Stefanos Tsitsipas|Daniel Merida|Luca Van Assche|Matteo Berrettini|Mariano Navone|Quentin Halys'
for name in names.split('|'):add(name,'Rolex Paris Masters','2026-11-02','accepted',pdf,'มีชื่อในรอบหลักตาม Acceptance List / ประกาศผู้จัด',surface='HARD',level='ATP Masters 1000')
for name in ['Titouan Droguet','Arthur Gea','Kyrian Jacquet','Moise Kouame']:
 add(name,'Rolex Paris Masters','2026-11-02','accepted','https://www.rolexparismasters.com/en/news/article/2026-edition-wild-cards-main-draw-qualifying-rounds-wheelchair-tennis','Wild Card รอบหลัก',surface='HARD',level='ATP Masters 1000')
add('Jan-Lennard Struff','Rolex Paris Masters','2026-11-02','accepted','https://www.rolexparismasters.com/en/news/article/2026-edition-wild-cards-main-draw-qualifying-rounds-wheelchair-tennis','Special Exempt',surface='HARD',level='ATP Masters 1000')
for name in ['Jannik Sinner','Felix Auger Aliassime','Joao Fonseca','Alexander Bublik','Jakub Mensik']:
 add(name,'Rolex Paris Masters','2026-11-02','withdrawn',primary if name=='Jannik Sinner' else 'https://www.rolexparismasters.com/en/news/article/2026-edition-wild-cards-main-draw-qualifying-rounds-wheelchair-tennis' if name=='Jakub Mensik' else pdf,'ถอนตัวตามประกาศผู้จัด / รายชื่อที่ขีดออกใน Acceptance List',surface='HARD',level='ATP Masters 1000')
for items in entries.values():items.sort(key=lambda x:(x['date'],x['tournament']))
report={'asOf':'2026-11-02','eventCount':len(eventnames),'entryCount':sum(map(len,entries.values())),'playerCount':len(entries),'players':entries,'coverage':'Paris Masters และ Challenger 14 รายการที่มี Entry List เผยแพร่สำหรับ 9–22 พ.ย. 2026; ยังไม่ครอบคลุม Acceptance List ของ ITF ทุกประเทศ'}
(ROOT/'dist/men/2026/entries.json').write_text(json.dumps(report,ensure_ascii=False,separators=(',',':')))
print({k:v for k,v in report.items() if k!='players'});print('unmatched',len(unmatched),sorted(unmatched)[:30])
