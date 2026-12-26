// Small, fixed-scope gap fill. Run from a checkout, never from the public worker.
// node scripts/seed-center-facts.mjs --offline DIR [--write]
// node scripts/seed-center-facts.mjs --fetch [--write]
// DIR contains original public response texts decoded to UTF-8 as CODE-EVENT.txt.
// Default is a dry run. Only normalized facts can enter the details archive.
// No score, date, participant, ranking, market or observation field is writable.
import {readFile,stat,writeFile,rename,unlink} from 'node:fs/promises'
import {resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
import {gzipSync,gunzipSync} from 'node:zlib'
import {parseArgs,isDeepStrictEqual as equal} from 'node:util'
import assert from 'node:assert/strict'
import {espnDetail} from '../worker/center/espndetail.mjs'
import {vbDetail} from '../worker/center/vbdetail.mjs'
import {requests} from '../worker/center/live.mjs'

const {values:args}=parseArgs({options:{offline:{type:'string'},fetch:{type:'boolean'},write:{type:'boolean'}}})
if(!!args.offline===!!args.fetch)throw Error('Choose exactly one input: --offline DIR or --fetch. Add --write to save additive facts.')
const root=fileURLToPath(new URL('../dist/center/data/',import.meta.url))
const read=b=>JSON.parse(gunzipSync(b,{maxOutputLength:32*1024*1024}))
const targets={
 FB:{code:'G0021',season:'2026',events:[
  [134,401879791,'2026-12-06','Spartak Moscow','Dinamo Moscow'],
  [125,401879799,'2026-11-29','Krylia Sovetov','Dinamo Moscow'],
  [117,401879807,'2026-11-22','Dinamo Moscow','Krasnodar'],
  [105,401879808,'2026-11-07','Fakel Voronezh','Dinamo Moscow'],
  [97,401879823,'2026-10-31','Dinamo Moscow','Akhmat Grozny']
 ]},
 BB:{code:'BX0166',season:'2026',events:[
  [100,401875333,'2026-12-25','Sydney Kings','Illawarra Hawks'],
  [99,401875347,'2026-12-24','Adelaide 36ers','Perth Wildcats'],
  [41,401875276,'2026-10-25','Cairns Taipans','New Zealand Breakers']
 ]},
 VB:{code:'VBM',season:'2026',events:[
  [65,40350,'2026-12-21','Vero Volley Monza','Lube Civitanova'],
  [63,40349,'2026-12-21','Piacenza','Pordenone'],
  [62,40348,'2026-12-21','Modena Volley','Allianz Milano']
 ]}
}
const fields=['teamInfo','lineups','formation','ref','stadium','capacity','attendance','events','setMinutes']
const statFields=new Set(('shots sot possession corners fouls yellow red xg offsides saves passes accuratePasses blockedShots tackles interceptions rebounds assists fieldGoalPct freeThrowPct threePointPct freeThrowsMade threePointFieldGoalsMade fieldGoalsMade steals turnovers blocks offensiveRebounds defensiveRebounds fastBreakPoints pointsInPaint largestLead breakPoints serves serveErrors aces receptions receptionErrors positiveReception attacks attackErrors kills attackPct points').split(' '))
function addOnly(old,data){
 const result=structuredClone(old),added=[]
 for(const field of fields){
  const v=data[field]
  if(Object.hasOwn(old,field)||v==null||v===''||Array.isArray(v)&&!v.length)continue
  if(field==='capacity'&&old.stadium&&old.stadium!==data.stadium)continue
  result[field]=v
  added.push(field)
 }
 for(const field of ['stats','extraStats']){
  if(Object.hasOwn(old,field)&&(!old[field]||typeof old[field]!=='object'||Array.isArray(old[field])))continue
  for(const [name,pair] of Object.entries(data[field]||{})){
   if(!statFields.has(name)||Object.hasOwn(old[field]||{},name))continue
   if(!Array.isArray(pair)||pair.length!==2||!pair.every(Number.isFinite))continue
   result[field]??={}
   result[field][name]=pair
   added.push(field+'.'+name)
  }
 }
 return {result,added}
}
// Require both local records to match the fixed manifest and one another.
// The worker adapters also verify event, competition, teams, kickoff and score.
function identify(league,games,code,season,[index,event,date,home,away]){
 const id=code+'/'+season+'/'+index,ref=code+':'+event
 const rows=league.rows.filter(r=>r.id===id||r.eventRef===ref)
 assert.equal(rows.length,1,id+' not unique')
 const row=rows[0],details=games[id]
 assert.equal(row.eventRef,ref)
 for(const m of [row,details]){
  for(const [key,value] of Object.entries({id,code,season,date,home,away}))assert.equal(m[key],value,id+' '+key)
  assert(!m.live&&Array.isArray(m.ft)&&m.ft.length===2&&m.ft.every(v=>Number.isInteger(v)&&v>=0))
  assert(!m.eventRef||m.eventRef===ref)
  assert(Date.parse(m.utc)===Date.parse(row.utc)&&Date.parse(m.utc)<Date.now())
 }
 assert(equal(row.ft,details.ft))
 return row
}
async function fetchFacts(row,sport,event){
 const transport=args.fetch?requests({},1):null
 let count=0,loaded=false
 const request=async(url,max,accept)=>{
  assert.equal(++count,1)
  let body
  if(transport)body=await transport.request(url,max,accept)
  else{
   const file=resolve(args.offline,row.code+'-'+event+'.txt')
   const attrs=await stat(file)
   if(!attrs.isFile()||attrs.size>max)return
   body=await readFile(file,'utf8')
  }
  if(!body||body.length>max)return
  loaded=true
  if(sport!=='VB'){
   const header=JSON.parse(body)?.header
   // NBL names its season after the end year. Rallybook uses the start year.
   if(header?.season?.year!==Number(row.season)+(row.code==='BX0166'?1:0))return
   if(header?.competitions?.[0]?.status?.type?.completed!==true)return
  }
  return body
 }
 try{
  const facts=await (sport==='VB'?vbDetail:espnDetail)(row,sport,request)
  if(!facts)throw Error(row.id+(loaded?' rejected by provider identity/score checks':' source unavailable'))
  return facts
 }finally{transport?.close()}
}
async function seed(sport,{code,season,events}){
 assert(['FB','BB','VB'].includes(sport)&&events.length>=2&&events.length<=5)
 const dataPath=kind=>resolve(root,kind,code,season+'.json.gz')
 const path=dataPath('details'),original=await readFile(path)
 const league=read(await readFile(dataPath('league'))),archive=read(original)
 assert(league.code===code&&league.season===season)
 const patch=structuredClone(archive)
 const changes=[]
 for(const spec of events){
  const row=identify(league,archive.games,code,season,spec)
  const facts=await fetchFacts(row,sport,spec[1])
  const old=archive.games[row.id]
  for(const key of ['ht','et','pen','periods']){
   if(facts[key]!=null&&old[key]!=null)assert(equal(facts[key],old[key]),row.id+' inconsistent '+key)
  }
  const {result,added}=addOnly(old,facts)
  console.log(row.id,row.date,row.home,'vs',row.away,added.length?added.join(', '):'no missing facts supplied')
  if(!added.length)continue
  patch.games[row.id]=result
  changes.push({id:row.id,added})
 }
 if(!changes.length)return
 const bytes=gzipSync(JSON.stringify(patch),{level:9})
 // Reverse only the declared additions in the exact serialized output.
 // Every original field, including odds histories and times, must survive.
 const audit=read(bytes)
 for(const {id,added} of changes)for(const key of added){
  const [field,name]=key.split('.')
  if(name){
   delete audit.games[id][field][name]
   if(!Object.hasOwn(archive.games[id],field)&&!Object.keys(audit.games[id][field]).length)delete audit.games[id][field]
  }else delete audit.games[id][field]
 }
 assert.deepStrictEqual(audit,archive)
 if(!args.write)return
 const temp=path+'.seed-'+process.pid
 await writeFile(temp,bytes,{flag:'wx'})
 try{
  assert(original.equals(await readFile(path)),'Details were modified during processing')
  await rename(temp,path)
 }finally{await unlink(temp).catch(()=>{})}
 console.log('Saved',code,season,changes.length,'matches')
}
for(const [sport,target] of Object.entries(targets)){
 try{await seed(sport,target)}
 catch(e){console.error(sport,e.message.slice(0,250));process.exitCode=1}
}
