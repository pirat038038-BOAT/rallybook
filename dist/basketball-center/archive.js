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
const api={fixtures,quotes,grouped};if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.BasketballArchive=api;
})(globalThis);
