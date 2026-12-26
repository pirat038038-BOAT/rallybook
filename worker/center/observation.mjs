// Publish only recognized fields from public score updates.
export const publicText=x=>typeof x==='string'&&x.length>0&&x.length<=250&&!/[<>@\u0000-\u001f]|:\/\/|www\.|https?:/i.test(x)?x.trim():'';
const allowedStats=new Set('shots sot possession corners fouls yellow red xg offsides saves passes accuratePasses blockedShots tackles interceptions fieldGoalPct fieldGoalsMade threePointPct threePointFieldGoalsMade freeThrowPct freeThrowsMade assists rebounds offensiveRebounds defensiveRebounds turnovers steals blocks pointsInPaint fastBreakPoints largestLead'.split(' '))
function keepStats(obj){
 const extra={}
 for(const key of ['stadium','ref'])if(publicText(obj?.[key]))extra[key]=obj[key]
 for(const key of ['capacity','attendance'])if(Number.isInteger(obj?.[key])&&obj[key]>0&&obj[key]<500000)extra[key]=obj[key]
 const stats={}
 for(const [key,v] of Object.entries(obj?.stats||{}))if(allowedStats.has(key)&&Array.isArray(v)&&v.length===2&&v.every(n=>Number.isFinite(n)&&n>=0&&n<100000))stats[key]=v
 if(Object.keys(stats).length)extra.stats=stats
 return extra
}
function prices(raw){
 const out={}
 for(const [key,v] of Object.entries(raw||{}).slice(0,8)){
  if(!/^[a-zA-Z0-9 ._+-]{1,40}$/.test(key)||Object.hasOwn(Object.prototype,key))continue
  const price=p=>Number.isFinite(p)&&p>1&&p<1e6
  if(Array.isArray(v)&&v.length<=9&&v.length>=3&&v.every((n,i)=>n==null||([3,8].includes(i)?Number.isFinite(n)&&Math.abs(n)<1500:price(n))))out[key]=v
  else if(Array.isArray(v?.dc)&&v.dc.length===3&&v.dc.every(price))out[key]={dc:v.dc}
 }
 return Object.keys(out).length?out:null
}
export function observed(before,change,stamp){
 const prior=keepStats(before),next=keepStats(change)
 const extra={...prior,...next},log=[]
 if(prior.stats&&next.stats)extra.stats={...prior.stats,...next.stats}
 for(const row of (Array.isArray(before?.quotes)?before.quotes:[]).slice(-12)){
  const values=prices(row?.quotes)
  if(values&&['now','pre','live'].includes(row.phase)&&typeof row.at==='string'&&Number.isFinite(Date.parse(row.at))&&Date.parse(row.at)<=Date.now()+60000)log.push({at:new Date(row.at).toISOString(),phase:row.phase,quotes:values})
 }
 if(change&&stamp){
  for(const [phase,quotes] of [['now',change.currentOdds],['pre',change.markets?.pre],['live',change.markets?.live]]){
   const values=prices(quotes)
   if(!values)continue
   const last=log.filter(r=>r.phase===phase).at(-1)
   if(!last||JSON.stringify(last.quotes)!==JSON.stringify(values))log.push({phase,at:new Date(stamp).toISOString(),quotes:values})
  }
 }
 if(log.length)extra.quotes=log.length<=12?log:[log[0],...log.slice(-11)]
 return Object.keys(extra).length?extra:undefined
}
