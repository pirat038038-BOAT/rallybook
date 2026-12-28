import {requests} from './live.mjs'
import {espnDetail} from './espndetail.mjs'
import {vbDetail} from './vbdetail.mjs'

const sports=['FB','BB','VB']
const dayMs=86400000
const dateOf=t=>new Date(t+25200000).toISOString().slice(0,10)
// The first six minutes of each Bangkok hour cover today and tomorrow
// for all three sports. Keep the remaining nine dates in the same cycle.
const sportSlots=[1,-1,-2,2,-3,3,4,5,6,7]
export function plan(stamp){
 const index=Math.floor(stamp/120000),cycle=Math.floor(index/3)
 return {sport:sports[index%3],today:dateOf(stamp),secondary:dateOf(stamp+sportSlots[cycle%sportSlots.length]*dayMs),cycle}
}
export function historicalDay(cat,today,cycle){
 // Only dates with identifiable events, rotating once through all available days.
 const days=(cat.detailDays||[]).filter(d=>d<today&&Date.parse(today)-Date.parse(d)>3*dayMs)
 return days.length?days[cycle%days.length]:null
}
function sameMatch(m,p){
 return m.id===p.id&&m.season===p.season&&m.code===p.code&&m.date===p.date&&m.home===p.home&&m.away===p.away
}
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b)
const rich=['ht','periods','setMinutes','et','pen','lineups','events','formation','extraStats','teamInfo','stats','ref','stadium','capacity','attendance','neutral','quotes']
export function combineFacts(old={},newer={}){
 const result={...old}
 for(const k of rich){
  const v=newer[k]
  if(v==null||Array.isArray(v)&&!v.length)continue
  if(k==='stats'||k==='extraStats')result[k]={...old[k],...v}
  else if(k==='quotes'){
   const seen=new Set()
   const ordered=[...(old.quotes||[]),...v].filter(x=>{
    if(!x.at||!Number.isFinite(Date.parse(x.at)))return false
    const key=JSON.stringify([x.phase,Date.parse(x.at),x.quotes])
    if(seen.has(key))return false
    seen.add(key);return true
   }).sort((a,b)=>Date.parse(a.at)-Date.parse(b.at))
   // Keep the first observation and the most recent time series.
   result[k]=ordered.length>256?[ordered[0],...ordered.slice(-255)]:ordered
  }else if(k==='teamInfo'&&Array.isArray(v)){
   result[k]=[0,1].map(i=>v[i]?{...old[k]?.[i],...v[i]}:old[k]?.[i]||null)
  }else if(k==='lineups'&&Array.isArray(v)){
   result[k]=[0,1].map(i=>v[i]?.length?v[i]:old[k]?.[i]||[])
  }else result[k]=v
 }
 return result
}
export function mergeScore(old,patch){
 if(!old||!sameMatch(old,patch))return patch
 const row={...old,...patch}
 if(old.ft){row.ft=old.ft;row.live=null;delete row.clock}
 if(old.observed||patch.observed)row.observed=combineFacts(old.observed,patch.observed)
 if(old.rank){row.rank=old.rank;row.rankSource=old.rankSource}
 delete row.updatedAt
 return row
}
export function eligible(m,sport,stamp){
 if(!m.eventRef?.startsWith(m.code+':')||!/^\d+$/.test(m.eventRef.split(':')[1]))return false
 if(m.ft)return true
 const kick=Date.parse(m.utc)
 return Number.isFinite(kick)&&kick<=stamp+(sport==='VB'?0:3*3600000)&&kick>=stamp-86400000
}
// A page request cannot select individual provider URLs or consume an unlimited
// budget. All active fixtures take turns, even on the busiest international days.
export async function enrich(rows,scoreChanges,sport,report,prior,limit){
 const map=new Map(rows.map(g=>[g.id,g])),out=new Map()
 report.scores=0;report.prices=0;report.fixtures=0
 for(const changed of scoreChanges){
  const old=map.get(changed.id)
  if(old&&!sameMatch(old,changed))continue
  const row=mergeScore(old,changed)
  if(!old||old.utc!==row.utc)report.fixtures++
  if((row.ft||row.live)&&(!same(row.ft,old?.ft)||!same(row.live,old?.live)))report.scores++
  if(row.observed?.quotes?.length&&!same(row.observed.quotes,old?.observed?.quotes))report.prices++
  if(old){
   const {updatedAt,...prev}=old
   if(same(prev,row))continue
  }
  out.set(row.id,row);map.set(row.id,row)
 }
 const available=[...map.values()].filter(g=>eligible(g,sport,report.at))
  .sort((a,b)=>Number(!!b.live)-Number(!!a.live)||a.id.localeCompare(b.id))
 report.boardUpdates=out.size
 report.detailUpdates=0
 report.detailRequests=0
 report.candidates=available.length
 report.details=0;report.players=0;report.stats=0;report.venues=0;report.clubs=0;report.events=0
 if(!available.length||!limit)return [...out.values()]
 const start=Number(prior?.cursor||0)%available.length
 const targets=[...available.slice(start),...available.slice(0,start)].slice(0,limit)
 report.cursor=(start+targets.length)%available.length
 const before=report.requests||0
 const {request,close}=requests(report,limit)
 const get=sport==='VB'?vbDetail:espnDetail
 try{
  await Promise.all(targets.map(async g=>{
   try{
    const data=await get(g,sport,request)
    if(!data||!Object.keys(data).length)return
    const observed=combineFacts(g.observed,data)
    if(!Object.keys(observed).length)return
    report.details++
    if(data.lineups?.some(p=>p?.length))report.players++
    if(data.stats)report.stats++
    if(data.stadium||data.ref)report.venues++
    if(data.teamInfo?.some(Boolean))report.clubs++
    if(data.events?.length)report.events++
    if(!same(observed,g.observed)){
     const {updatedAt,...game}=g
     report.detailUpdates++
     out.set(g.id,{...game,observed})
    }
   }catch{report.failedDetails=(report.failedDetails||0)+1}
  }))
 }finally{close();report.detailRequests=(report.requests||0)-before}
 return [...out.values()]
}
