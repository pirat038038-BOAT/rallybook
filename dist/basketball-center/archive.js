/* Read-only canonical basketball daily archives. */
(function(root){
"use strict";
const str=v=>typeof v==="string"?v:"";
function fixtures(doc,day){
 if(!Array.isArray(doc?.matches))throw Error("Invalid fixture archive");
 const groups=new Map();
 for(const r of doc.matches){
  if(!r||!str(r.id)||!str(r.a)||!str(r.b)||!Number.isFinite(Date.parse(r.start)))continue;
  const actual=new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Bangkok",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date(r.start));
  const part=k=>actual.find(x=>x.type===k)?.value;
  if([part("year"),part("month"),part("day")].join("-")!==day)continue;
  const item={id:r.id,a:r.a,b:r.b,start:r.start,league:str(r.competition)||"Unknown league",status:str(r.status)||"unconfirmed"};
  if(!groups.has(r.id))groups.set(r.id,[]);
  groups.get(r.id).push(item);
 }
 const rows=[],conflicts=[];
 for(const [id,g] of groups){if(g.every(x=>JSON.stringify(x)===JSON.stringify(g[0])))rows.push(g[0]);else conflicts.push(id)}
 rows.sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||a.id.localeCompare(b.id));
 return {rows,conflicts,sourceRows:doc.matches.length};
}
function quotes(doc,id,now=Date.now()){
 if(!Array.isArray(doc?.records))throw Error("Invalid odds archive");
 const seen=new Set(),out=[];
 for(const r of doc.records){
  if(!r||r.matchId!==id||!str(r.market)||!str(r.selection))continue;
  const t=Date.parse(r.checkedAt),p=typeof r.price==="number"?r.price:typeof r.price==="string"&&r.price.trim()?Number(r.price):NaN;
  if(!Number.isFinite(t)||t>now||!Number.isFinite(p)||p<=1)continue;
  const item={market:r.market,selection:r.selection,price:p,checkedAt:new Date(t).toISOString(),provider:str(r.provider)||"Unknown provider",bookmaker:str(r.bookmaker)||"Unknown bookmaker",period:str(r.period)||"Unknown period",phase:str(r.phase)||"Unknown phase",unit:str(r.unit),line:r.line==null?"":String(r.line)};
  const key=JSON.stringify(item);if(!seen.has(key)){seen.add(key);out.push(item)}
 }
 return out.sort((a,b)=>Date.parse(a.checkedAt)-Date.parse(b.checkedAt));
}
function grouped(rows){const m=new Map();for(const r of rows){const k=JSON.stringify([r.provider,r.bookmaker,r.market,r.period,r.phase,r.unit,r.line,r.selection]);if(!m.has(k))m.set(k,[]);m.get(k).push(r)}return [...m.values()]}

// Compare only identical market, scope, unit, phase and line. Keep selections separate.
function contexts(rows){
 const m=new Map();
 for(const r of rows){
  const key=JSON.stringify([r.market,r.period,r.phase,r.unit,r.line]);
  if(!m.has(key))m.set(key,[]);
  m.get(key).push(r);
 }
 return [...m.entries()].map(([key,records])=>({key,label:JSON.parse(key).map(x=>x||"—").join(" / "),records}));
}
function knownBook(s){return typeof s==="string"&&s.trim()&&!/^(unknown|ไม่ระบุ)/i.test(s.trim())}
function comparisons(rows,mode="bookmaker"){
 if(!["bookmaker","overview"].includes(mode))throw Error("Invalid chart mode");
 if(contexts(rows).length>1)throw Error("Mixed odds contexts");
 const exact=new Map();
 for(const r of rows){
  if(!knownBook(r.bookmaker)||!knownBook(r.provider))continue;
  const key=JSON.stringify([r.provider,r.bookmaker,r.selection,r.checkedAt]);
  if(!exact.has(key))exact.set(key,{...r,conflict:false});
  else if(exact.get(key).price!==r.price)exact.get(key).conflict=true;
 }
 const verified=[...exact.values()].filter(r=>!r.conflict);
 if(mode==="bookmaker"){
  return grouped(verified).map(g=>({label:[g[0].provider,g[0].bookmaker,g[0].selection].join(" / "),selection:g[0].selection,points:g.map(r=>({at:r.checkedAt,value:r.price,n:1}))}));
 }
 // At each exact observation timestamp, count each named bookmaker once.
 // Conflicting prices from different providers for the same book are withheld.
 const observations=new Map();
 for(const r of verified){
  const key=JSON.stringify([r.selection,r.checkedAt,r.bookmaker.trim().toLowerCase()]);
  if(!observations.has(key))observations.set(key,{...r,conflict:false});
  else if(observations.get(key).price!==r.price)observations.get(key).conflict=true;
 }
 const buckets=new Map();
 for(const r of observations.values()){
  if(r.conflict)continue;
  const key=JSON.stringify([r.selection,r.checkedAt]);
  if(!buckets.has(key))buckets.set(key,[]);
  buckets.get(key).push(r.price);
 }
 const series=new Map();
 for(const [key,values] of buckets){
  const [selection,at]=JSON.parse(key);values.sort((a,b)=>a-b);
  const i=Math.floor(values.length/2),value=values.length%2?values[i]:(values[i-1]+values[i])/2;
  if(!series.has(selection))series.set(selection,[]);
  series.get(selection).push({at,value,n:values.length});
 }
 return [...series.entries()].map(([selection,points])=>({label:"Median / "+selection,selection,points:points.sort((a,b)=>Date.parse(a.at)-Date.parse(b.at))}));
}
function csv(rows,matchId){
 const escape=v=>{
  let s=String(v??"");
  if(typeof v==="string"&&/^[\s]*[=+\-@]/.test(s))s="'"+s;
  return '"'+s.replaceAll('"','""')+'"';
 };
 const fmt=new Intl.DateTimeFormat("en-CA",{timeZone:"Asia/Bangkok",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"});
 const header=["Match ID","Date ICT","Time ICT","Checked UTC","Provider","Bookmaker","Market","Period","Phase","Unit","Line","Selection","Decimal odds"];
 return "\uFEFF"+[header,...rows.map(r=>{
 const p=fmt.formatToParts(new Date(r.checkedAt)),get=k=>p.find(x=>x.type===k)?.value;
 return [matchId,[get("year"),get("month"),get("day")].join("-"),[get("hour"),get("minute"),get("second")].join(":"),r.checkedAt,r.provider,r.bookmaker,r.market,r.period,r.phase,r.unit,r.line,r.selection,r.price];
 })].map(row=>row.map(escape).join(",")).join("\r\n");
}
const api={fixtures,quotes,grouped,contexts,comparisons,csv};if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.BasketballArchive=api;
})(globalThis);
