'use strict'
// node scripts/build-center-odds.cjs <public_root> <output_dir>
// Local retained checks only. "at" is when a complete quote was observed,
// never the kickoff, build time or last change of one of its selections.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib')
const {competition,equalTeam,espnID}=require('../dist/center/hourly.js')
const [root,out]=process.argv.slice(2)
if(!root||!out)throw Error('Expected public_root output_dir')
const now=Date.now()
const read=(...parts)=>{
 const file=path.join(root,...parts)
 return fs.existsSync(file)?JSON.parse(z.gunzipSync(fs.readFileSync(file))):null
}
const time=x=>typeof x==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)$/.test(x)?Date.parse(x):NaN
const thai=t=>new Date(t+7*3600000).toISOString().slice(0,10)
const bookNames=new Map([['bet365','B365'],['draftkings','DK'],['1xbet','1XB']])
function namedBook(x){
 if(typeof x!=='string'||!/^[A-Za-z0-9][A-Za-z0-9 &.'_-]{0,44}$/.test(x.trim()))return
 const name=x.trim(),key=name.toLowerCase().replace(/\s/g,'')
 if(/^(?:unknown|none|null|tbd|bookmaker|na|undefined|average|other|unavailable|unspecified|unlisted|notspecified|noinformation|constructor|prototype)$/.test(key))return
 return bookNames.get(key)||name
}
function source(q,r,s,sport){
 if(q.identityVerified===false||q.conflict||q.sameBookmaker===false||!q.source)return
 if(q.dailyBinding&&['id','aId','bId','start','provider'].some(k=>!r[k]||q.dailyBinding[k]!==r[k]))return
 const sid=String(q.sourceMatchId||'')
 if(q.provider==='ESPN'){
  const id=espnID(r,s)
  if(id&&(!sid||sid===id)&&q.source===r.source&&/^https:\/\/www\.espn\.com\//.test(q.source)&&
     /(?:gameId\/|gameId=)(\d+)(?:[/?&#]|$)/.exec(q.source)?.[1]===id)return id
  return
 }
 if(!/^[1-9]\d*$/.test(sid))return
 if(q.provider==='MoviOdds'&&q.source==='https://moviodds.com/odds?sport='+(s==='FB'?'soccer':sport)&&
    q.observationBasis==='market_polled_at'&&(r.provider!=='MoviOdds'||String(r.sourceMatchId)===sid))return sid
 if(q.provider===('API-'+sport[0].toUpperCase()+sport.slice(1))&&q.observationBasis==='provider_snapshot_update'&&
    q.source===(s==='FB'?'https://www.api-football.com/':'https://api-sports.io/sports/'+sport))return sid
 if(q.provider==='Scores24'&&r.provider==='Scores24'&&q.identityVerified&&q.dailyBinding&&
    q.source===r.source&&r.id==='scores24-'+sport+'-'+sid&&q.source.startsWith('https://scores24.live/'))return sid
}
const legs={moneyline:['A','B'],'1x2':['A','X','B'],doubleChance:['1X','12','X2'],totals:['Over','Under'],handicap:['A','B']}
function market(q,s){
 if(!Object.hasOwn(legs,q.market)||!legs[q.market].includes(q.selection))return false
 if(q.market==='totals'||q.market==='handicap'){
  if(!Number.isFinite(q.line)||q.unit!==({FB:'goals',BB:'points',VB:'sets'})[s])return false
  if(q.market==='totals')return q.line>=0
  return s!=='FB'||q.sourceMarketName==='asian handicap'||q.provider==='ESPN'
 }
 return (s==='FB'?q.market!=='moneyline':q.market==='moneyline')&&q.unit==='winner'&&(q.line==null||q.line==='')
}
function observed(q,r,t){
 if(!(t>0&&t<=now))return
 if(q.period==='match-inplay'){
  if(q.phase==='live'&&(!q.stage||q.stage==='inplay')&&t>=r.kick&&q.inPlay!==false)return 'live'
  return
 }
 if(q.period!=='match'||q.inPlay||q.stage&&!['prematch','pre_match'].includes(q.stage))return
 if(q.phase==='open'&&q.provider==='ESPN')return '0'
 if(q.phase==='close'&&q.provider==='ESPN'&&t>=r.kick&&r.status==='completed')return '1'
 if(t<r.kick&&['source_display','current','prematch','pre_match','close'].includes(q.phase))return 'pre'
}
function values(m,v,line){
 if(m==='doubleChance')return {dc:[v['1X'],v['12'],v.X2]}
 if(m==='totals')return [null,null,null,null,null,null,v.Over,v.Under,line]
 if(m==='handicap')return [null,null,null,line,v.A,v.B,null,null,null]
 return [v.A,v.X??null,v.B,null,null,null,null,null,null]
}
function fixtures(sport,file,date){
 const map=new Map()
 for(const dir of ['sports-daily','moviodds-daily']){
  const doc=read(dir,sport,file)
  if(!doc||doc.date!==date||doc.sport!==sport)continue
  for(const r of doc.matches||[]){
   if(!r||r.date!==date||!r.a||!r.b||r.a===r.b||!/^[-a-zA-Z0-9_:.]{4,140}$/.test(r.id)||r.kickoffConfirmed===false||
      r.sourceConflicts?.length||/^(?:e-?basketball|e-?soccer|e-?football|e-?volleyball)\b/i.test(r.discipline||r.competition))continue
   r.kick=time(r.start)
   if(!r.kick||thai(r.kick)!==date)continue
   if(map.has(r.id)){
    const p=map.get(r.id)
    if(!p||dir==='sports-daily'||p.a!==r.a||p.b!==r.b||p.kick!==r.kick)map.set(r.id,null)
   }else map.set(r.id,r)
  }
 }
 return map
}
function groupsFor(doc,map,s,sport){
 const groups=new Map()
 for(const q of doc.records){
  const r=map.get(q?.matchId)
  if(!r||q.a!==r.a||q.b!==r.b||!market(q,s)||!Number.isFinite(q.price)||q.price<=1||q.price>=100000)continue
  const sid=source(q,r,s,sport),book=namedBook(q.bookmaker),at=q.checkedAt,phase=observed(q,r,time(at))
  if(!sid||!book||!phase)continue
  const key=[r.id,q.provider,sid,q.bookmaker,q.period,q.phase,q.stage,q.market,q.line,q.sourceMarketName,at].join('|')
  let g=groups.get(key)
  if(!g)groups.set(key,g={r,at,phase,book,v:{},market:q.market,line:q.line})
  if(g.v[q.selection]!==undefined&&g.v[q.selection]!==q.price)g.conflict=true
  g.v[q.selection]=q.price
 }
 const byId=new Map()
 for(const g of groups.values()){
  if(g.conflict||!legs[g.market].every(k=>g.v[k]))continue
  const {r,phase,at,book}=g
  if(!byId.has(r.id))byId.set(r.id,new Map())
  const entry={phase,at,quotes:{[book]:values(g.market,g.v,g.line)}}
  byId.get(r.id).set(JSON.stringify(entry),entry)
 }
 return byId
}
function aliases(games,byId,map,s,byGame){
 const rows=Array.from(byId.keys(),id=>map.get(id))
 for(const m of games){
  if(m.nativeId&&byId.has(m.nativeId)){byGame[m.id]=m.nativeId;continue}
  const ref=m.eventRef?.startsWith(m.code+':')?m.eventRef.split(':')[1]:null
  const exact=ref&&rows.find(r=>espnID(r,s)===ref&&(!competition(r,s)||competition(r,s)===m.code))
  if(exact){byGame[m.id]=exact.id;continue}
  const kick=time(m.utc)
  if(!kick)continue
  const candidates=rows.filter(r=>r.kick===kick&&competition(r,s)===m.code&&equalTeam(r.a,m.home,m.code)&&equalTeam(r.b,m.away,m.code))
  if(candidates.length===1)byGame[m.id]=candidates[0].id
 }
}
// Suppress unchanged repeated checks, keeping the first, each transition
// and last observation of each bookmaker, period, market and line.
function changes(entries){
 const list=Array.from(entries,entry=>({entry,t:time(entry.at)})).sort((a,b)=>a.t-b.t)
 const last=new Map(),keep=new Set()
 for(const {entry:q} of list){
  const book=Object.keys(q.quotes)[0],v=q.quotes[book]
  const line=v.dc?'dc':v[0]!=null?'winner':v[3]!=null?'ah'+v[3]:'total'+v[8]
  const key=book+'|'+q.phase+'|'+line,sig=JSON.stringify(v)
  if(last.get(key)?.sig!==sig)keep.add(q)
  last.set(key,{q,sig})
 }
 for(const {q} of last.values())keep.add(q)
 return list.filter(x=>keep.has(x.entry)).map(x=>x.entry)
}
fs.mkdirSync(out,{recursive:true})
for(const [s,sport] of Object.entries({VB:'volleyball',BB:'basketball',FB:'football'})){
 const rows=Object.create(null),byGame=Object.create(null),duplicates=new Set()
 const dir=path.join(root,'odds-history',sport)
 let month,archive
 for(const file of fs.readdirSync(dir).filter(f=>/^\d{4}-\d\d-\d\d\.json\.gz$/.test(f)).sort()){
  const doc=read('odds-history',sport,file),date=file.slice(0,10)
  if(doc?.sport!==sport||doc.date!==date||!Array.isArray(doc.records))continue
  const map=fixtures(sport,file,date),byId=groupsFor(doc,map,s,sport)
  if(!byId.size)continue
  if(month!==date.slice(0,7)){
   month=date.slice(0,7)
   archive=read('center','data','months',month+'.json.gz')
  }
  aliases(archive?.[date]?.[s]?.rows||[],byId,map,s,byGame)
  for(const [id,entries] of byId){
   if(rows[id])duplicates.add(id)
   const quotes=changes(entries.values())
   rows[id]={date,quotes}
  }
 }
 for(const id of duplicates)delete rows[id]
 for(const id in byGame)if(!rows[byGame[id]])delete byGame[id]
 const bytes=z.gzipSync(JSON.stringify({sport:s,rows,byGame}),{level:6})
 if(!bytes.length||!Object.keys(rows).length||bytes.length>25*1024*1024)throw Error('Empty or oversized '+s+' odds archive')
 fs.writeFileSync(path.join(out,s+'.json.gz'),bytes)
 console.log(s,'matches',Object.keys(rows).length,'linked',Object.keys(byGame).length,'checks',Object.values(rows).reduce((n,r)=>n+r.quotes.length,0),'bytes',bytes.length)
}
