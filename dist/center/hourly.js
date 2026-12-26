;(()=>{
'use strict'
// The public site and the hourly job share the same origin. No provider
// requests are issued from the browser. The season archive remains authoritative
// for already verified results, team identity and historical standings.
const folders={FB:'football',BB:'basketball',VB:'volleyball'}
const leagues={
 'eng.1':'E0','eng.2':'E1','eng.3':'E2','eng.4':'E3','eng.5':'EC','esp.1':'SP1','esp.2':'SP2',
 'ita.1':'I1','ita.2':'I2','ger.1':'D1','ger.2':'D2','fra.1':'F1','fra.2':'F2','sco.1':'SC0',
 'sco.2':'SC1','por.1':'P1','bel.1':'B1','tur.1':'T1','ned.1':'N1','gre.1':'G1','eng.w.1':'WSL',
 'eng.fa':'FAC','eng.w.fa':'WFAC','tha.1':'THA','fifa.world':'WC','fifa.wwc':'WWC',
 'uefa.euro':'EURO','uefa.weuro':'WEURO',nba:'NBA',wnba:'WNBA'
}
const titles={'English Premier League':'E0','EFL Championship':'E1','EFL League One':'E2','EFL League Two':'E3',
 'National League':'EC','SPFL Premiership':'SC0','SPFL Championship':'SC1','Belgian Pro League':'B1',
 'Italian Serie A':'I1','Italian Serie B':'I2','Spanish LALIGA':'SP1','German Bundesliga':'D1',
 'French Ligue 1':'F1','National Basketball Association':'NBA',"Women's National Basketball Association":'WNBA'}
const aliases={
 'AFC Bournemouth':'Bournemouth','Brighton & Hove Albion':'Brighton','Manchester City':'Man City',
 'Manchester United':'Man United','Nottingham Forest':"Nott'm Forest",'West Ham United':'West Ham',
 'Wolverhampton Wanderers':'Wolves','Newcastle United':'Newcastle','Brighton & Hove Albion FC':'Brighton',
 'Ipswich Town':'Ipswich','Tottenham Hotspur':'Tottenham','Coventry City':'Coventry','Hull City':'Hull',
 'Leeds United':'Leeds','Los Angeles Clippers':'LA Clippers'
}
const vbNames={
 VBM:{'tinet prata di pordenone':'Pordenone','prata di pordenone':'Pordenone',padova:'Pallavolo Padova',
 'trentino volley':'Itas Trentino',trentino:'Itas Trentino',cuneo:'Cuneo Volley','verona volley':'Rana Verona',
 'top volley cisterna':'Cisterna Volley','power volley milano':'Allianz Milano','gas sales piacenza':'Piacenza',
 monza:'Vero Volley Monza','volley civitanova':'Lube Civitanova','sir safety perugia':'Sir Perugia'},
 VBW:{macerata:'HR Macerata','helvia recina macerata':'HR Macerata','battistelli s.g. marignano':'Omag Consolini',
 consollini:'Omag Consolini',consolini:'Omag Consolini','volley conegliano':'Imoco Conegliano',
 'cda talmassons':'Talmassons','gorgonzola novara':'Igor Novara','millenium brescia':'Brescia Volley',
 'chieri torino':"Chieri '76",'busto arsizio':'UYBA','yamamay busto arsizio':'UYBA','vero volley':'Vero Volley Milano',
 'vero milano':'Vero Volley Milano','bene scandicci':'Scandicci','savino del bene scandicci':'Scandicci',
 'volley vallefoglia':'Vallefoglia',cuneo:'Granda Cuneo','cuneo granda':'Granda Cuneo','azzurra firenze':'Il Bisonte Firenze'}
}
const memory=new Map(),hour=3600000,dayMS=24*hour
const thai=stamp=>new Date(stamp+7*hour).toISOString().slice(0,10)
const validDay=d=>typeof d==='string'&&/^20\d\d-\d\d-\d\d$/.test(d)&&Number.isFinite(Date.parse(d))
const arr=x=>Array.isArray(x)?x:[]
const integer=v=>/^\d{1,3}$/.test(String(v))?Number(v):null
const pair=v=>arr(v).length===2&&v.every(x=>integer(x)!=null)?v.map(Number):null
const same=(a,b)=>a?.[0]===b?.[0]&&a?.[1]===b?.[1]
const text=x=>typeof x==='string'&&x.length<=140&&!/[<>]|https?:/i.test(x)?x.trim():''
const stamp=x=>Number.isFinite(Date.parse(x))?Date.parse(x):0
const safeStamp=x=>stamp(x)<=Date.now()+60000?stamp(x):0
async function read(path){
 const entry=memory.get(path)
 if(entry&&entry.exp>Date.now())return entry.value
 const entry2={exp:Date.now()+3*60000}
 entry2.value=(async()=>{
  const c=new AbortController(),timeout=setTimeout(()=>c.abort(),4500)
  try{
   const r=await fetch(path,{signal:c.signal,cache:'no-cache'})
   if(!r.ok)throw Error('archive unavailable')
   const bytes=new Uint8Array(await r.arrayBuffer())
   if(bytes.byteLength>8*1024*1024)throw Error('archive size')
   if(bytes[0]===31&&bytes[1]===139){
    const stream=new Response(bytes).body.pipeThrough(new DecompressionStream('gzip'))
    return await new Response(stream).json()
   }
   return JSON.parse(new TextDecoder().decode(bytes))
  }catch{entry2.exp=Date.now()+60000;return null}
  finally{clearTimeout(timeout)}
 })()
 memory.set(path,entry2)
 if(memory.size>26)memory.delete(memory.keys().next().value)
 return entry2.value
}
async function feed(s,d){
 if(!Object.hasOwn(folders,s)||!validDay(d))return null
 const doc=await read('/sports-daily/'+folders[s]+'/'+d+'.json.gz')
 if(doc?.sport!==folders[s]||doc.date!==d||!Array.isArray(doc.matches))return null
 let boxes
 if(s==='BB'&&doc.matches.some(x=>x?.status==='completed'&&x.provider==='ESPN')){
  const raw=await read('/sports-detail/basketball/boxscores/'+d+'.json.gz').catch(()=>null)
  if(raw?.date===d&&raw.sport==='basketball')boxes=raw.matches
 }
 return {doc,boxes}
}
function competition(r,s){
 if(s==='VB'){
  if(r.country!=='Italy'&&!/^Italy\. /i.test(r.competition))return
  if(/^(Italy\. )?Superlega$/i.test(r.competition))return 'VBM'
  if(/^(Italy\. )?Serie A1[,.] women$/i.test(r.competition))return 'VBW'
 }
 const slug=arr(r.sourceContexts).find(c=>c?.provider==='ESPN')?.leagueSlug
 if(Object.hasOwn(leagues,slug))return leagues[slug]
 if(r.provider==='ESPN'&&Object.hasOwn(titles,r.competition))return titles[r.competition]
}
function espnID(r,s){
 const match=/^espn-(football|basketball)-(\d+)$/.exec(r.id)
 return match&&match[1]===folders[s]&&r.provider==='ESPN'?match[2]:null
}
function team(name,k){
 name=text(name)
 if(Object.hasOwn(vbNames,k)){
  name=name.replace(/\s+\((?:W|Women)\)$/i,'')
  return vbNames[k][name.toLowerCase()]||name
 }
 return Object.hasOwn(aliases,name)?aliases[name]:name
}
const equalTeam=(a,b,k)=>team(a,k).toLowerCase()===team(b,k).toLowerCase()
const price=v=>typeof v==='number'&&Number.isFinite(v)&&v>1
function quotes(r,s,finished){
 const out=[]
 function add(q,b,v){
  if(!text(b)||!safeStamp(q.checkedAt)||q.identityVerified===false||q.sameBookmaker===false)return
  const book=({bet365:'B365',draftkings:'DK','1xbet':'1XB'})[b.toLowerCase()]||b
  const phase=q.stage==='inplay'||q.period==='match-inplay'?'live':q.phase==='open'?'0':
   q.stage==='prematch'||stamp(q.checkedAt)<stamp(r.start)?'pre':q.phase==='close'&&finished?'1':'now'
  out.push({phase,at:q.checkedAt,quotes:{[book]:v}})
 }
 for(const q of arr(r.priceQuotes)){
  if(!q||q.period&&!['match','match-inplay'].includes(q.period)||q.sameBookmaker!==true)continue
  const [a,b]=arr(q.sides)
  if(!price(a?.price)||!price(b?.price)||a.bookmaker!==b.bookmaker)continue
  if(q.market==='match_winner'){
   if(s==='FB'&&(!price(q.draw)||q.drawBookmaker!==a.bookmaker))continue
   add(q,a.bookmaker,[a.price,s==='FB'?q.draw:null,b.price,null,null,null,null,null,null])
  }else if(q.market==='handicap'&&q.unit===({FB:'goals',BB:'points',VB:'sets'})[s]&&Number.isFinite(q.line)){
   add(q,a.bookmaker,[null,null,null,q.line,a.price,b.price,null,null,null])
  }
 }
 if(s==='FB'){
  for(const [key,a,b] of [['asianHandicapQuote','A','B'],['goalsTotalQuote','Over','Under'],['doubleChanceQuote','1X','X2']]){
   const q=r[key],p=q?.prices
   if(!p||!price(p[a])||!price(p[b])||!['match','match-inplay'].includes(q.period))continue
   if(a==='1X'){if(price(p['12']))add(q,q.bookmaker,{dc:[p[a],p['12'],p[b]]})}
   else if(Number.isFinite(q.line))add(q,q.bookmaker,a==='A'?[null,null,null,q.line,p[a],p[b],null,null,null]:
    [null,null,null,null,null,null,p[a],p[b],q.line])
  }
 }
 return out.sort((a,b)=>stamp(a.at)-stamp(b.at))
}
function boxStats(box,r,ft){
 const stats={}
 if(!box||box.basis!=='exact_final_espn_boxscore'||String(box.eventId)!==espnID(r,'BB')||
    !same(pair(box.score),ft)||!same(box.teamIds,[r.aId,r.bId])||arr(box.teams).length!==2)return stats
 for(const [k,name] of Object.entries({reb:'rebounds',orb:'offensiveRebounds',drb:'defensiveRebounds',ast:'assists',stl:'steals',blk:'blocks',pf:'fouls',tov:'turnovers'})){
  const values=pair(box.teams.map(t=>t?.[k]))
  if(values)stats[name]=values
 }
 for(const [k,made,pct] of [['fg','fieldGoalsMade','fieldGoalPct'],['three','threePointFieldGoalsMade','threePointPct'],['ft','freeThrowsMade','freeThrowPct']]){
  const values=box.teams.map(t=>pair(t?.[k]))
  if(values.every(p=>p&&p[0]<=p[1])){
   stats[made]=values.map(p=>p[0])
   if(values.every(p=>p[1]>0))stats[pct]=values.map(p=>Math.round(1000*p[0]/p[1])/10)
  }
 }
 return stats
}
function facts(r,s,game,box){
 const data={...game.observed},meta=r.matchMetadata
 const priceRows=quotes(r,s,!!game.ft)
 if(priceRows.length)data.quotes=priceRows.length>12?[priceRows[0],...priceRows.slice(-11)]:priceRows
 if(s==='BB'&&game.ft){
  const values=boxStats(box,r,game.ft)
  if(Object.keys(values).length)data.stats=values
 }
 if(meta&&meta.homeAwayVerified===true&&String(meta.eventId)===espnID(r,s)&&same(meta.teamIds,[r.aId,r.bId])){
  if(text(meta.venue?.name))data.stadium=text(meta.venue.name)
  for(const [key,v] of [['attendance',meta.attendance],['capacity',meta.venue?.capacity]])
   if(Number.isInteger(v)&&v>0)data[key]=v
  const refs=arr(meta.officials).map(x=>text(x?.name||x?.displayName||x)).filter(Boolean)
  if(refs.length)data.ref=refs.join(', ')
  if(typeof meta.neutralSite==='boolean')data.neutral=meta.neutralSite
  if(s==='FB'&&game.ft&&!game.et){
   const list=arr(meta.events).map(x=>{
    const side=meta.teamIds.indexOf(x.teamId),time=text(x.clock).replace(/['′]/g,'')
    const type=x.ownGoal?'own':x.scoringPlay?x.penaltyKick?'penalty':'goal':x.yellowCard?'yellow':x.redCard?'red':''
    if(side<0||!type||!/^\d+(?:\+\d+)?$/.test(time))return
    return {side,time,minute:parseInt(time,10),name:text(x.athletes?.[0]?.name),type}
   }).filter(Boolean)
   const goals=list.filter(e=>['goal','own','penalty'].includes(e.type))
   if(goals.length&&game.ft.every((n,i)=>n===goals.filter(e=>e.side===i).length)){
    const ht=[0,1].map(i=>goals.filter(e=>e.side===i&&e.minute<=45).length)
    if(!game.ht)game.ht=ht
   }
  }
 }
 if(Object.keys(data).length)game.observed=data
}
function patch(row,r,s,box){
 const updated={...row},current=Date.now(),checked=safeStamp(r.checkedAt),kick=stamp(r.start),score=pair(r.score)
 const complete=r.status==='completed'&&score&&kick&&kick<=current&&checked>=kick
 if(complete&&row.ft&&!same(score,row.ft))return row
 const extended=s==='FB'&&(/aet|extra time|pens?|shootout/i.test(r.statusDetail||'')||row.et||row.pen)
 if(!row.ft&&complete&&!extended){
  updated.ft=score;updated.live=null;delete updated.clock
 }else if(!row.ft&&r.status==='live'&&score&&checked&&current-checked<90*60000&&kick&&kick<=current&&current-kick<6*hour){
  updated.live=score;updated.clock=text(r.statusDetail)||'สด'
 }
 if(!row.utc&&kick&&r.kickoffConfirmed!==false)updated.utc=new Date(kick).toISOString()
 if(!updated.periods?.length&&(updated.ft||updated.live)){
  const [a,b]=arr(r.periodScores)
  if(Array.isArray(a)&&Array.isArray(b)&&a.length&&a.length===b.length&&a.length<=16){
   const ps=a.map((n,i)=>pair([n,b[i]]))
   if(ps.every(Boolean)){
    const counts=[0,1].map(i=>ps.reduce((n,p)=>n+(s==='VB'?Number(p[i]>p[1-i]):p[i]),0))
    if(same(counts,updated.ft||updated.live)&&(s!=='FB'||ps.length===2)){
     updated.periods=ps
     if(s==='FB')updated.ht=ps[0]
    }
   }
  }
 }
 facts(r,s,updated,box)
 return updated
}
function unique(list){
 if(list.length<=1)return list[0]
 // Different providers sometimes duplicate a match. Never reconcile conflicting scores.
 const finals=list.filter(r=>r.status==='completed'&&pair(r.score))
 const candidates=finals.length?finals:list
 if(new Set(candidates.map(x=>pair(x.score)?.join('-')).filter(Boolean)).size>1)return
 return candidates.sort((a,b)=>safeStamp(b.checkedAt)-safeStamp(a.checkedAt))[0]
}
function overlay(s,d,base,feedData,target){
 if(!feedData)return base
 const {doc,boxes}=feedData
 const updates=doc.matches.filter(r=>r&&!r.conflict&&!r.sourceConflicts&&r.date===d&&text(r.a)&&text(r.b)&&r.a!==r.b&&
  ['completed','scheduled','live'].includes(r.status)&&stamp(r.start)&&thai(stamp(r.start))===d)
 const byID=new Map()
 for(const r of updates){
  const id=espnID(r,s)
  if(id){if(!byID.has(id))byID.set(id,[]);byID.get(id).push(r)}
 }
 const matched=new Set()
 const rows=base.rows.map(m=>{
  if(m.date!==d||m.sourceStatus==='unconfirmed'||m.sourceStatus==='cancelled'||m.sourceStatus==='postponed')return m
  try{
   const ref=typeof m.eventRef==='string'&&m.eventRef.startsWith(m.code+':')?m.eventRef.split(':')[1]:''
   let candidates=ref?arr(byID.get(ref)).filter(r=>!competition(r,s)||competition(r,s)===m.code):[]
   if(m.nativeId){
    candidates=updates.filter(r=>r.id===m.nativeId&&r.kickoffConfirmed!==false&&!r.sourceConflicts&&!r.conflict&&stamp(m.utc)===stamp(r.start)&&equalTeam(r.a,m.home,m.code)&&equalTeam(r.b,m.away,m.code))
   }else if(!candidates.length){
    candidates=updates.filter(r=>competition(r,s)===m.code&&stamp(m.utc)===stamp(r.start)&&
      (!ref||!espnID(r,s)||espnID(r,s)===ref)&&equalTeam(r.a,m.home,m.code)&&equalTeam(r.b,m.away,m.code))
   }
   const r=unique(candidates)
   if(!r||matched.has(r.id)||!equalTeam(r.a,m.home,m.code)||!equalTeam(r.b,m.away,m.code))return m
   matched.add(r.id)
   return patch(m,r,s,boxes?.[r.id]?.boxscore)
  }catch{return m}
 })
 // Add newly published events only with confirmed competition, season and member identities.
 for(const r of updates){
  try{
   if(matched.has(r.id)||base.sourceIds?.[r.id]||base.moved?.[r.id]||r.kickoffConfirmed===false)continue
   const code=competition(r,s),event=espnID(r,s)
   if(!event||!code||target&&target.code!==code||byID.get(event).length!==1)continue
   const meta=target?.meta||base.leagues?.[code]
   if(!meta||meta.sport&&meta.sport!==s)continue
   const season=target?.season||rows.find(m=>m.code===code&&m.date===d)?.season
   if(!season)continue
   const range=meta.seasons?.[season]
   if(range&&(range.first>d||range.last<d))continue
   const known=range?.teams||[...new Set(rows.filter(m=>m.code===code&&m.season===season).flatMap(m=>[m.home,m.away]))]
   const resolve=name=>{const exact=known.filter(t=>equalTeam(t,name,code));return exact.length===1?exact[0]:null}
   const home=resolve(r.a),away=resolve(r.b)
   if(!home||!away||home===away)continue
   if(rows.some(m=>m.nativeId===r.id||m.code===code&&(m.eventRef===code+':'+event||m.date===d&&
       [m.home,m.away].some(n=>n===home||n===away))))continue
   const utc=new Date(stamp(r.start)).toISOString()
   const row={code,season,id:code+'/'+season+'/e'+event,eventRef:code+':'+event,date:d,home,away,utc,ft:null,live:null}
   rows.push(patch(row,r,s,boxes?.[r.id]?.boxscore))
  }catch{}
 }
 rows.sort((a,b)=>a.date.localeCompare(b.date)||(a.utc||'~').localeCompare(b.utc||'~'))
 const checked=Math.max(safeStamp(base.checked),safeStamp(doc.attemptedAt),...updates.map(r=>safeStamp(r.checkedAt)))
 return {...base,rows,...(!target?{dailyCount:doc.matches.length}:{}),checked:checked?new Date(checked).toISOString():base.checked}
}
async function day(s,date,base){
 if(!base||!Array.isArray(base.rows)||!validDay(date)||!Object.hasOwn(folders,s))return base
 try{return overlay(s,date,base,await feed(s,date))}catch{return base}
}
async function league(code,season,base,meta){
 if(!base||!Array.isArray(base.rows))return base
 try{
  const s=meta?.sport||base.sport||(/^(NBA|WNBA|BX)/.test(code)?'BB':/^(VB|VX)/.test(code)?'VB':'FB')
  const span=meta?.seasons?.[season],included=new Set(base.rows.map(m=>m.date))
  const dates=[-3,-2,-1,0,1,2,3,4,5,6,7].map(i=>thai(Date.now()+i*dayMS)).filter(d=>
    included.has(d)||span&&span.first<=d&&d<=span.last&&Object.values(leagues).includes(code))
  const batches=await Promise.all(dates.map(d=>feed(s,d).catch(()=>null)))
  let response=base
  for(let i=0;i<dates.length;i++){
   try{response=overlay(s,dates[i],response,batches[i],{code,season,meta})}catch{}
  }
  return response
 }catch{return base}
}
// Reuse the exact matching and regulation rules in the offline deployment
// stage. No network, store or browser dependency on this execution path.
if(typeof module!=='undefined'&&module.exports)module.exports={
 competition,equalTeam,espnID,
 reconcile(s,date,rows,doc,boxes){
  if(!doc||doc.sport!==folders[s]||doc.date!==date||!Array.isArray(doc.matches))return []
  const pending=rows.filter(m=>!m.ft&&m.date===date)
  const finished=doc.matches.filter(r=>r?.status==='completed'&&safeStamp(r.checkedAt))
  const result=overlay(s,date,{rows:pending},{doc:{...doc,matches:finished},boxes})
  return result.rows.filter(m=>m.ft&&pending.some(p=>p.id===m.id))
 }
}
if(typeof window!=='undefined')window.hourly={day,league,competition,equalTeam,invalidate:()=>memory.clear()}
})()
