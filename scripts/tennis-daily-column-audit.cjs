#!/usr/bin/env node
// Read-only audit of retained tennis daily snapshots. No provider calls.
'use strict';
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),vm=require('node:vm');
const root=path.resolve(__dirname,'../dist');
const read=(p)=>JSON.parse(p.endsWith('.gz')?zlib.gunzipSync(fs.readFileSync(p)):fs.readFileSync(p,'utf8'));
const snapshot=(p)=>read(fs.existsSync(p+'.gz')?p+'.gz':p);
const positive=v=>Number.isInteger(v)&&v>0;
const present=v=>typeof v==='string'&&v.trim().length>0;
const price=v=>typeof v==='number'&&Number.isFinite(v)&&v>1;
const validDate=v=>present(v)&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
function audit(doc, highResolver, highData, now=Date.now()){
 const fields={},issues=[],ids=new Set(),statuses={};
 const add=(key,ok,id,eligible=true)=>{
  const f=fields[key]??={eligible:0,present:0,missingIds:[],notApplicable:0};
  if(!eligible){f.notApplicable++;return}
  f.eligible++;if(ok)f.present++;else f.missingIds.push(id);
 };
 for(const r of doc.matches){
  if(!Array.isArray(r)||r.length<16){issues.push({reason:'invalid tuple'});continue}
  const [id,time,ek,a,b,status,winner,score,prices,round,kind,basis,sd,ranks,ages,gender,v]=r;
  if(ids.has(id))issues.push({id,reason:'duplicate ID'});ids.add(id);
  const e=doc.events[ek]||{},f=v?.matchFields;
  const detail=f?.matchId===id&&f.sourceDate===sd&&f.discipline===kind&&f.participants?.[0]===a&&f.participants?.[1]===b&&/^te-\d+$/.test(id)&&f.source==='https://www.tennisexplorer.com/match-detail/?id='+id.slice(3)?f:{};
  const t=kind==='singles'?v?.singlesTypeEvidence:v?.doublesTypeEvidence;
  const recovered=t?.matchId===id&&t.localDate===doc.date&&t.sourceDate===sd&&t.discipline===kind&&t.participants?.[0]===a&&t.participants?.[1]===b?t.gender:null;
  const g=['men','women','mixed'].includes(gender)?gender:recovered||e.gender;
  statuses[status]=(statuses[status]||0)+1;
  add('date',validDate(doc.date),id);
  add('time',/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(time||''),id);
  add('namedTournament',present(e.title)&&e.eventIdentity!=='unlinked_source_group',id);
  add('country',present(e.country)||present(e.hostName),id);
  add('level',present(e.level)&&! /unknown|unconfirmed|ยังไม่/i.test(e.level),id);
  add('type',['singles','doubles'].includes(kind)&&['men','women','mixed'].includes(g),id);
  add('round',present(round||detail.round),id);
  add('prize',typeof e.prize==='number'&&e.prize>0&&present(e.currency),id);
  add('surface',['HARD','CLAY','GRASS','CARPET'].includes(detail.surface||(e.venue==='I'&&e.surface==='HARD'&&!e.surfaceSource?null:e.surface)),id);
  add('venue',['I','O'].includes(detail.venue||e.venue),id);
  for(const [i,key] of [a,b].entries()){
   const p=doc.players[key]||{},side=i?'B':'A',members=p.members?.length?p.members:[p];
   add('name'+side,present(p.name),id);
   add('profile'+side,members.every(m=>present(m.url)||positive(m.id)),id);
   add('age'+side,members.every(m=>validDate(m.birthDate)&&m.birthDate<=doc.date||positive(m.snapshotAge)||members.length===1&&positive(ages?.[i])),id);
   add('rank'+side,members.length>1?members.every(m=>positive(m.matchRank)&&validDate(m.matchRankDate)&&m.matchRankDate<=doc.date):positive(ranks?.[i]),id);
   const records=members.map(m=>highResolver?.resolve({...m,gender:m.gender||g},kind,highData));
   add('careerHighAny'+side,records.every(Boolean),id);
   add('careerHighConfirmed'+side,records.every(x=>x?.confirmed===true),id);
   add('price'+side,price(prices?.[i]),id);
  }
  add('priceBoth',price(prices?.[0])&&price(prices?.[1]),id);
  add('status',present(status)&&status!=='unconfirmed',id);
  add('winner',[1,2].includes(winner),id,status==='completed');
  add('setScore',/\d+-\d+/.test(score||''),id,status==='completed');
  add('source',/^https:\/\//.test(v?.source||v?.primarySource||''),id);
  const checked=Date.parse(v?.checkedAt);
  add('checkedAt',Number.isFinite(checked)&&checked<=now,id);
  add('freshActive',Number.isFinite(checked)&&checked<=now&&now-checked<=3600000,id,['scheduled','live','unconfirmed'].includes(status));
  add('detailLink',/^te-\d+$/.test(id),id);
  if(v?.participantKeys&&(v.participantKeys[0]!==a||v.participantKeys[1]!==b))issues.push({id,reason:'participant mapping mismatch'});
  if(v?.freshPrices?.some((p,i)=>p!=null&&p!==prices?.[i]))issues.push({id,reason:'price mapping mismatch'});
 }
 for(const f of Object.values(fields)){f.missing=f.eligible-f.present;f.coverage=f.eligible?Math.round(f.present/f.eligible*10000)/100:null;f.shortfall90=Math.max(0,Math.ceil(f.eligible*.9)-f.present)}
 return {date:doc.date,updatedAt:doc.updatedAt,matches:doc.matches.length,statuses,fields,issues,limitations:['Stored base snapshot only; UI overlays may add metadata and rank fallbacks.','AI analysis and destination link availability require browser checks.','Missing values are not proof of upstream failure.']};
}
if(require.main===module){
 const day=process.argv[2];if(!validDate(day))throw Error('Usage: node scripts/tennis-daily-column-audit.cjs YYYY-MM-DD');
 const doc=snapshot(path.join(root,'daily/dates',day+'.json'));
 const h=snapshot(path.join(root,'career-high.json'));
 const context={window:{},Intl,Date};vm.runInNewContext(fs.readFileSync(path.join(root,'career-high-resolver.js'),'utf8'),context);
 console.log(JSON.stringify(audit(doc,context.window.RallybookCareerHigh,h),null,2));
}
module.exports={audit};
