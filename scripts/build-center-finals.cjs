'use strict'
// Deployment step. Reapply retained public final results to the copied season
// and month shards, keeping release size and request count independent of age.
// node scripts/build-center-finals.cjs --check  (read-only, tests real matches)
// node scripts/build-center-finals.cjs .rallybook-deploy/public
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib')
const {reconcile}=require('../dist/center/hourly.js')
const project=path.resolve(__dirname,'..')
const check=process.argv[2]==='--check'
const root=fs.realpathSync(check?path.join(project,'dist'):process.argv[2])
if(!check&&root!==path.join(project,'.rallybook-deploy','public'))throw Error('Expected public staging directory')
const data=path.join(root,'center','data')
const read=file=>JSON.parse(z.gunzipSync(fs.readFileSync(file)))
function write(file,obj){
 const bytes=z.gzipSync(JSON.stringify(obj),{level:6})
 if(bytes.length>25*1024*1024)throw Error('Oversize staged score bundle')
 if(!check)fs.writeFileSync(file,bytes)
}
const folders={FB:'football',BB:'basketball',VB:'volleyball'}
const today=new Date(Date.now()+7*3600000).toISOString().slice(0,10)
const report={check,boards:0,unavailable:0,updated:0,tests:{}}
const same=(m,p)=>m.id===p.id&&m.home===p.home&&m.away===p.away&&m.date===p.date&&m.code===p.code&&m.season===p.season
const files=new Map()
function input(s,date){
 const file=path.join(root,'sports-daily',folders[s],date+'.json.gz')
 if(!fs.existsSync(file))return
 let doc,boxes
 try{doc=read(file)}catch{report.unavailable++;return}
 if(s==='BB'){
  const raw=path.join(root,'sports-detail','basketball','boxscores',date+'.json.gz')
  if(fs.existsSync(raw)){
   try{const b=read(raw);if(b.date===date&&b.sport===folders[s])boxes=b.matches}catch{}
  }
 }
 report.boards++
 return {doc,boxes}
}
// Source shards are immutable. Reconciliation runs from scratch for each release
// so upstream corrections propagate, but existing finals are never overwritten.
for(const file of fs.readdirSync(path.join(data,'months')).sort().reverse()){
 if(!/^20\d\d-\d\d\.json\.gz$/.test(file)||file.slice(0,7)>today.slice(0,7))continue
 const monthFile=path.join(data,'months',file),month=read(monthFile)
 let dirty=false
 for(const [date,days] of Object.entries(month)){
  if(!/^20\d\d-\d\d-\d\d$/.test(date)||date>today)continue
  for(const s of Object.keys(folders)){
   const board=days[s]
   if(!board?.rows?.length)continue
   const pending=board.rows.filter(m=>!m.ft)
   const test=check&&!report.tests[s]&&board.rows.some(m=>m.ft)
   if(!pending.length&&!test)continue
   const src=input(s,date)
   if(!src)continue
   if(test){
    const old=board.rows.filter(m=>m.ft)
    const sample=reconcile(s,date,old.map(m=>({...m,ft:null,periods:null,ht:null})),src.doc,src.boxes)
    const matches=sample.filter(p=>old.some(m=>same(m,p)&&m.ft.join()===p.ft.join()))
    if(matches.length)report.tests[s]={date,matched:matches.length}
   }
   if(!pending.length)continue
   const finals=reconcile(s,date,pending,src.doc,src.boxes)
   for(const final of finals){
    if(!/^[A-Z0-9]{1,12}$/.test(final.code)||!/^\d{4}$/.test(final.season))continue
    const file=path.join(data,'league',final.code,final.season+'.json.gz')
    if(!fs.existsSync(file))continue
    if(!files.has(file))files.set(file,{s,doc:read(file)})
    const bundle=files.get(file).doc
    const a=board.rows.find(m=>same(m,final)),b=bundle.rows.find(m=>same(m,final))
    if(!a||!b||a.ft||b.ft)continue
    Object.assign(a,final);Object.assign(b,final)
    dirty=true
    report.updated++
   }
  }
 }
 if(dirty)write(monthFile,month)
}
const catalogs=new Map()
for(const [file,{doc,s}] of files){
 write(file,doc)
 const fileCat=path.join(data,'catalog',s+'.json.gz')
 if(!catalogs.has(fileCat))catalogs.set(fileCat,read(fileCat))
 const meta=catalogs.get(fileCat).leagues[doc.code]?.seasons?.[doc.season]
 if(meta)meta.played=doc.rows.filter(r=>r.ft).length
}
for(const [file,catalog] of catalogs)write(file,catalog)
console.log(JSON.stringify(report))
