// Lega Pallavolo Serie A and LVF, official TabellinoGara scorecards.
// Only the event number may vary in a provider URL. Never follow page links.
const competitions={
 VBM:/\bRegular Season SuperLega\b/i,VBW:/\bLVF A1\b|\bSerie A1 Tigotà -/i,
 VX0003:/\bRegular Season Serie A2\b/i,VX0004:/\bLVF A2\b/i,VX0005:/\bRegular Season Serie A3\b/i,
 VX0355:/\bCoppa Italia SuperLega\b/i,VX0356:/\bCoppa Italia A1\b/i,
 VX0357:/\bSupercoppa\b/i,VX0358:/\bSupercoppa (?:Italiana A1|Fineco)\b/i
}
const female=new Set(['VBW','VX0004','VX0356','VX0358'])
// Exact sponsor spellings linked by club ID in the imported Italian schedules.
// Deliberately no partial-name or fuzzy matching.
const titles={
 'Modena Volley':['Valsa Group Modena'],
 'Lube Civitanova':['Cucine Lube Civitanova'],
 Grottazzolina:['Yuasa Battery Grottazzolina'],
 'Pallavolo Padova':['Sonepar Padova'],
 'Cuneo Volley':["Acqua Sant'Anna Cuneo",'MA Acqua S.Bernardo Cuneo'],
 Piacenza:['Gas Sales Bluenergy Piacenza'],
 'Sir Perugia':['Sir Susa Scai Perugia'],
 Pordenone:['Tinet Prata di Pordenone'],
 'HR Macerata':['Cbf Balducci Hr Macerata'],
 'Granda Cuneo':['Granda Volley Cuneo','Honda Cuneo Granda Volley'],
 "Chieri '76":['Reale Mutua Fenera Chieri',"Reale Mutua Fenera Chieri '76"],
 'Monviso Volley':['Wash4green Monviso Volley'],
 Scandicci:['Savino Del Bene Scandicci'],
 'Omag Consolini':['Omag Consolini Volley 1907','Omag-Mt San Giovanni In Marignano'],
 'Igor Novara':['Igor Gorgonzola Novara'],
 'Perugia Volley':['Bartoccini-Mc Restauri Perugia'],
 Vallefoglia:['Megabox Ond. Savio Vallefoglia','Megabox Ondulati Del Savio Vallefoglia'],
 UYBA:['Eurotek Laica Uyba','Laica Cioccolato Uyba'],
 'Imoco Conegliano':['Prosecco Doc A.Carraro Imoco Conegliano'],
 'Vero Volley Milano':['Numia Vero Volley Milano'],
 'Volley Bergamo':['Bergamo','ChorusLife Volley Bergamo'],
 'Brescia Volley':['Banca Valsabbina Millenium Brescia'],
 Talmassons:['Cda Volley Talmassons Fvg']
}
const normalize=s=>s.normalize('NFKD').toLowerCase().replace(/[\u0300-\u036f]/g,'').replace(/[^\p{L}\p{N}]/gu,'')
function club(expected,actual){
 const key=normalize(actual)
 return !!key&&[expected,...(Object.hasOwn(titles,expected)?titles[expected]:[])].some(x=>normalize(x)===key)
}
const entities={nbsp:' ',amp:'&',apos:"'",quot:'"',rsquo:'’',agrave:'à',egrave:'è',eacute:'é',igrave:'ì',ograve:'ò',ugrave:'ù'}
function plain(text){
 return text.replace(/<[^>]{0,1500}>/g,' ').replace(/&(#x[\da-f]{1,6}|#\d{1,7}|[a-z]{2,8});/gi,(full,k)=>{
  if(k[0]!=='#')return Object.hasOwn(entities,k)?entities[k]:full
  const value=k[1]==='x'||k[1]==='X'?parseInt(k.slice(2),16):Number(k.slice(1))
  return value>=32&&value<0x110000?String.fromCodePoint(value):'�'
 }).replace(/\s+/g,' ').trim()
}
function safe(text,max=120){
 return typeof text==='string'&&text.length<=max&&/\p{L}/u.test(text)&&
  !/[\x00-\x1f\x7f<>@�\u202a-\u202e\u2066-\u2069]|https?:|www\.|:\/\/|\b(?:script|javascript|token|password|secret)\b|[0-9]{7,}|^[=+\-]/i.test(text)
}
function parseRows(doc){
 const out=[]
 // Bound both nesting and work on malformed or partial HTML.
 for(const block of doc.split(/<tr\b[^>]{0,600}>/i,164).slice(1)){
  const end=block.search(/<\/tr\s*>/i)
  if(end<0||end>20000)continue
  const html=block.slice(0,end)
  const cells=[]
  for(const td of html.split(/<t[dh]\b/i,32).slice(1)){
   const pos=td.indexOf('>'),close=td.search(/<\/t[dh]\s*>/i)
   if(pos<0||close<pos)continue
   cells.push(plain(td.slice(pos+1,close)))
  }
  if(cells.length)out.push({cells,html})
 }
 return out
}
function verifyDate(cells,game){
 if(!cells||cells.length!==4||!/^\d{1,2}\/\d{1,2}\/\d{4}$/.test(cells[0])||!/^\d{1,2}:\d\d$/.test(cells[1]))return false
 const utc=Date.parse(game.utc)
 if(!Number.isFinite(utc)||new Date(utc+25200000).toISOString().slice(0,10)!==game.date)return false
 const fmt=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Rome',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
 const parts=Object.fromEntries(fmt.formatToParts(utc).map(t=>[t.type,Number(t.value)]))
 const [day,month,year]=cells[0].split('/').map(Number),[hour,minute]=cells[1].split(':').map(Number)
 return parts.day===day&&parts.month===month&&parts.year===year&&parts.hour===hour&&parts.minute===minute
}
function number(value){
 // In the federation statistics table a single dot denotes zero.
 if(value==='.')return 0
 return /^\d{1,3}%?$/.test(value)?parseInt(value,10):null
}
function player(row,nsets){
 const v=row.cells
 if(![23,24].includes(v.length)||!/\bStatistiche Individuali\b/i.test(row.html)||
    !/^\d{1,3}$/.test(v[0])||!safe(v[1],85))return
 const rot=v.slice(-21,-16)
 if(rot.some((p,i)=>!/^(?:[1-6]|\*)?$/.test(p)||i>=nsets&&p))return
 const starter=!!rot[0]&&rot[0]!=='*',subIn=!starter&&rot.some(Boolean)
 const points=number(v.at(-16))
 if(points===null||points>150)return
 return {name:v[1],starter,number:v[0],pos:starter?'P'+rot[0]:subIn?'ลงเล่น':'',subIn,points,rotation:rot.slice(0,nsets)}
}
const columns={breakPoints:1,serves:3,serveErrors:4,aces:5,receptions:6,receptionErrors:7,
 positiveReception:8,attacks:10,attackErrors:11,kills:13,attackPct:14,blocks:15}
function parse(doc,game,id){
 if(typeof doc!=='string'||doc.length>300000||!doc.includes('Totali squadra'))return null
 const ids=new Set()
 for(const m of doc.matchAll(/(?:[?&]IdGara=|\/gara_|\/tabellini\/)(\d{1,9})(?=[^0-9])/gi))ids.add(m[1])
 if(ids.size!==1||!ids.has(id))return null
 const rows=parseRows(doc)
 const title=rows[0]?.cells[0]||''
 if(!title.startsWith('Stagione '+game.season+'/'+(+game.season+1)+' - ')||!competitions[game.code].test(title))return null
 const field=name=>rows.find(({cells})=>cells[0]===name)?.cells[1]
 const schedule=rows.find(({cells})=>/^\d{1,2}\/\d{1,2}\/\d{4}$/.test(cells[0]))?.cells
 if(!verifyDate(schedule,game))return null
 const scores=rows.filter(r=>r.cells.length===2&&/\bHighCol\b/i.test(r.html)&&/^[0-3]$/.test(r.cells[1]))
 if(scores.length!==2||!club(game.home,scores[0].cells[0])||!club(game.away,scores[1].cells[0]))return null
 const sets=scores.map(r=>Number(r.cells[1]))
 if(Math.max(...sets)!==3||Math.min(...sets)===3)return null
 if(game.ft!=null&&JSON.stringify(game.ft)!==JSON.stringify(sets))return null
 const periods=[],minutes=[],wins=[0,0],points=[0,0]
 for(const {cells:v} of rows){
  if(v.length!==6||!/^[1-5]$/.test(v[0])||v[5]==='0-0')continue
  if(+v[0]!==periods.length+1||!/^\d{1,2}-\d{1,2}$/.test(v[5])||wins.includes(3))return null
  const pair=v[5].split('-').map(Number),goal=periods.length===4?15:25
  if(Math.max(...pair)!==Math.max(goal,Math.min(...pair)+2))return null
  wins[pair[0]>pair[1]?0:1]++
  pair.forEach((n,i)=>points[i]+=n)
  periods.push(pair)
  minutes.push(/^[1-9]\d?'?$/.test(v[1])?parseInt(v[1],10):null)
 }
 if(sets.some((n,i)=>n!==wins[i]))return null
 if(game.periods?.length&&JSON.stringify(game.periods)!==JSON.stringify(periods))return null
 const totals=rows.find(({cells:v})=>v[0]==='TOT'&&v.length===4)
 if(totals&&totals.cells[3]!==points.join('-'))return null
 const extra={periods,stats:{points}}
 if(minutes.every(Number.isInteger))extra.setMinutes=minutes
 for(const [k,label] of [['stadium','Impianto'],['ref','Arbitri']]){
  const value=field(label)
  if(safe(value,200))extra[k]=value
 }
 for(const [k,value] of [['attendance',schedule[2]],['capacity',field('Capienza')]]){
  if(/^(?:\d{1,6}|\d{1,3}\.\d{3})$/.test(value)){
   const n=Number(value.replace('.',''))
   if(n>0&&n<=300000)extra[k]=n
  }
 }
 const groups=[],summaries=[]
 let active=null
 for(const row of rows){
  const v=row.cells
  if(v.includes('SET')&&v.includes('PUNTI')&&v.includes('BATTUTA')){
   if(active||groups.length===2||!club(groups.length?game.away:game.home,v[0]))return null
   active=[]
  }else if(active&&v[0]==='Totali squadra'){
   if(v.length!==17)return null
   groups.push(active);summaries.push(v.slice(1).map(number));active=null
  }else if(active&&/\bSetCol\b/i.test(row.html)&&v.length>=23){
   active.push(player(row,periods.length))
  }
 }
 if(groups.length!==2||active)return null
 for(const [k,index] of Object.entries(columns)){
  const pair=summaries.map(v=>v[index])
  const pct=index===8||index===14
  if(pair.some(n=>n==null||n>(pct?100:400)))continue
  if(pct&&summaries.some(v=>!v[index===8?6:10]))continue
  extra.stats[k]=pair
 }
 // Never report an incomplete roster as the full substitute bench.
 const valid=groups.every((team,i)=>team.length>=6&&team.length<=24&&team.every(Boolean)&&
  new Set(team.map(p=>p.number)).size===team.length&&
  team.filter(p=>p.starter).map(p=>p.rotation[0]).sort().join('')==='123456'&&
  team.reduce((sum,p)=>sum+p.points,0)===summaries[i][0])
 if(valid)extra.lineups=groups
 return extra
}
export async function vbDetail(game,sport,request){
 try{
  if(sport!=='VB'||!game||!Object.hasOwn(competitions,game.code)||!/^20\d{2}$/.test(game.season)||
     !safe(game.home)||!safe(game.away)||game.home===game.away||!game.utc||
     !Number.isFinite(Date.parse(game.utc))||Date.parse(game.utc)>Date.now()||
     !game.eventRef?.startsWith(game.code+':'))return null
  const id=game.eventRef.slice(game.code.length+1)
  if(!/^[1-9]\d{0,8}$/.test(id))return null
  const url=female.has(game.code)
   ?'https://ww5.legavolleyfemminile.it/TabellinoGara_i.asp?IdGara='+id
   :'https://ww2.legavolley.it/TabellinoGara_i.asp?IdGara='+id+'&HT=1'
  return parse(await request(url,300000,'text/html'),game,id)
 }catch{return null}
}
