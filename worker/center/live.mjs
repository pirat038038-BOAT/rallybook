// Same-day adapter for the original Rallybook scoreboards. Nothing in a
// request, feed, or asset may choose an endpoint or add arbitrary output.
import {espnLive} from './eslive.mjs'
import {vbLive} from './vblive.mjs'
import {publicText, observed} from './observation.mjs'

const dayOf=t=>new Date(t+7*3600000).toISOString().slice(0,10)
const validId=/^[A-Z0-9]{1,12}\/[0-9]{4}\/[a-zA-Z0-9_-]{1,72}$/
const pair=v=>Array.isArray(v)&&v.length===2&&v.every(n=>Number.isInteger(n)&&n>=0&&n<1000)
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b)
const hostList=new Set(['site.api.espn.com','ww2.legavolley.it','ww5.legavolleyfemminile.it'])
export function requests(report,limit=12){
 const controller=new AbortController()
 let calls=0
 const timer=setTimeout(()=>controller.abort(),6500)
 return {
  close(){clearTimeout(timer);controller.abort()},
  async request(url,max,accept){
   const parsed=new URL(url)
   if(parsed.protocol!=='https:'||!hostList.has(parsed.host)||calls>=limit||controller.signal.aborted)return
   calls++;report.requests=(report.requests||0)+1
   const res=await fetch(url,{signal:controller.signal,redirect:'manual',headers:{accept}})
   if(!res.ok)report.httpStatus=res.status
   if(!res.ok||Number(res.headers.get('content-length'))>max){
    await res.body?.cancel()
    return
   }
   const reader=res.body?.getReader()
   if(!reader)return
   const italian=parsed.hostname.endsWith('legavolley.it')||parsed.hostname.endsWith('legavolleyfemminile.it')
   const encoding=italian&&/iso-8859-1|windows-1252/i.test(res.headers.get('content-type')||'')?'windows-1252':'utf-8'
   const decoder=new TextDecoder(encoding)
   let size=0,text=''
   for(;;){
    const {value,done}=await reader.read()
    if(done)break
    size+=value.byteLength
    if(size>max){await reader.cancel();return}
    text+=decoder.decode(value,{stream:true})
   }
   report.downloaded=(report.downloaded||0)+1
   return text+decoder.decode()
  }
 }
}

function sourceId(m){
 const ref=m.eventRef
 if(typeof ref==='string'&&ref.startsWith(m.code+':'))return ref.slice(m.code.length+1)
 return String(m.sourceId||'')
}
function seasonFor(meta,day,home,away){
 const options=Object.entries(meta?.seasons||{}).filter(([year,s])=>{
  if(!/^\d{4}$/.test(year)||!s)return false
  if(Array.isArray(s.teams)&&s.teams.length&&(!s.teams.includes(home)||!s.teams.includes(away)))return false
  return true
 })
 const exact=options.filter(([,s])=>s.first<=day&&day<=s.last)
 if(exact.length)return exact.length===1?exact[0][0]:null
 // Some boards announce the next round beyond the last archived date.
 const season=options.filter(([,s])=>{
  const label=String(s.label||'')
  if(/^\d{4}$/.test(label))return day.slice(0,4)===label
  if(!/^\d{4}\/\d{2,4}$/.test(label))return false
  const year=Number(label.slice(0,4))
  return day>=year+'-07-01'&&day<(year+1)+'-07-01'
 })
 return season.length===1?season[0][0]:null
}
function project(m,sport,day){
 const {code,season,id}=m,home=publicText(m.home),away=publicText(m.away)
 if(!validId.test(id)||!id.startsWith(code+'/'+season+'/')||!home||!away||home===away||m.date!==day)return
 const stamp=Date.parse(m.utc)
 if(m.utc!=null&&(!Number.isFinite(stamp)||dayOf(stamp)!==day))return
 const utc=Number.isFinite(stamp)?new Date(stamp).toISOString():null
 const ft=pair(m.ft)?m.ft:null,live=!ft&&pair(m.live)?m.live:null
 const row={id,code,season,date:day,home,away,utc,ft,live}
 const ref=sourceId(m)
 if(ref&&!/^\d{1,15}$/.test(ref))return
 if(ref)row.eventRef=code+':'+ref
 if(live&&publicText(m.clock))row.clock=publicText(m.clock)
 if((live||ft)&&Array.isArray(m.periods)&&m.periods.length>0&&m.periods.length<=16&&m.periods.every(pair))row.periods=m.periods
 if((live||ft)&&pair(m.ht))row.ht=m.ht
 if(sport==='FB'&&row.periods?.length===2)row.ht=row.periods[0]
 if(sport==='BB'&&row.periods?.length>=2)row.ht=[0,1].map(i=>row.periods[0][i]+row.periods[1][i])
 for(const key of ['neutral','knockout'])if(m[key]===true)row[key]=true
 for(const key of ['group','stage'])if(publicText(m[key]))row[key]=publicText(m[key])
 if(Array.isArray(m.rank)&&m.rank.length===2&&m.rank.every(n=>n==null||Number.isInteger(n)&&n>0&&n<10000))row.rank=m.rank
 const extra=observed(m.observed)
 if(extra)row.observed=extra
 return row
}
function duplicateKeys(items,key){
 const seen=new Set(),duplicates=new Set()
 for(const m of items){
  const id=key(m)
  if(!id)continue
  if(seen.has(id))duplicates.add(id)
  seen.add(id)
 }
 return duplicates
}

export async function latest(rows,day,sport,cat,report={}){
 if(!['FB','BB','VB'].includes(sport)||!Array.isArray(rows)||!cat?.leagues||
    typeof day!=='string'||!/^20\d\d-\d\d-\d\d$/.test(day))return []
 const date=Date.parse(day)
 if(!Number.isFinite(date)||dayOf(date)!==day)return []
 const meta=code=>{
  if(typeof code!=='string'||!Object.hasOwn(cat.leagues,code))return
  const league=cat.leagues[code]
  if(league?.sport===sport&&!league.partial)return league
 }
 const base=new Map(),sources=[]
 const blocked=new Set()
 for(const row of rows){
  if(!row||row.date!==day)continue
  const league=meta(row.code)
  if(!league?.seasons||!Object.hasOwn(league.seasons,row.season))continue
  const clean=project(row,sport,day)
  if(!clean||row.ft!=null&&!clean.ft){blocked.add(row.code);continue}
  base.set(row.id,clean)
  sources.push({...clean,sourceId:sourceId(clean)})
 }
 const badIds=duplicateKeys(sources,m=>m.id),badRefs=duplicateKeys(sources,m=>m.eventRef)
 for(const m of sources)if(badIds.has(m.id)||badRefs.has(m.eventRef))blocked.add(m.code)
 const trusted=sources.filter(m=>!blocked.has(m.code))
 const before=report.requests||0
 const {request,close}=requests(report)
 report.validBoards=0
 request.accept=()=>{report.validBoards++}
 let updates
 try {
  updates=sport==='VB'?await vbLive(trusted,day,request):await espnLive(trusted,day,sport,request)
 }catch{report.boardError=true;return []}finally{
  close()
  report.boardRequests=(report.requests||0)-before
 }
 const seen=new Set(base.keys()),refs=new Set(sources.map(m=>m.eventRef).filter(Boolean))
 const full=[],conflicts=duplicateKeys(updates,m=>m.id)
 const stamp=Date.now()
 for(const diff of updates){
  if(!diff||conflicts.has(diff.id))continue
  const prior=base.get(diff.id)
  let source
  if(diff.new){
   const {code,home,away,sourceId}=diff
   const league=meta(code)
   if(!league||blocked.has(code)||!sourceId||refs.has(code+':'+sourceId))continue
   const season=seasonFor(league,day,home,away)
   if(!season)continue
   if(sources.some(m=>m.code===code&&[m.home,m.away].some(n=>n===home||n===away)))continue
   source={id:code+'/'+season+'/e'+sourceId,code,season,date:day,home,away,sourceId}
   if(seen.has(source.id))continue
  }else{
   if(!prior||prior.ft||blocked.has(prior.code))continue
   source={...prior}
   if(diff.sourceId&&!source.eventRef)source.eventRef=source.code+':'+diff.sourceId
  }
  for(const field of ['utc','ft','live','clock','periods','neutral'])if(field in diff)source[field]=diff[field]
  source.observed=observed(prior?.observed,diff,stamp)
  const row=project(source,sport,day)
  if(!row||same(prior,row))continue
  if(row.live&&(!row.utc||Date.parse(row.utc)<stamp-21600000))continue
  if(row.eventRef&&row.eventRef!==prior?.eventRef&&refs.has(row.eventRef))continue
  if(full.some(m=>m.id===row.id||m.code===row.code&&m.home===row.home&&m.away===row.away))continue
  if(diff.new)sources.push(row)
  if(row.eventRef)refs.add(row.eventRef)
  seen.add(row.id);full.push(row)
 }
 return full
}
