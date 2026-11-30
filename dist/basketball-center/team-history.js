/* Observed team history from existing canonical basketball fixture archives.
No inference of home/away, player identities or official standings. */
(function(root){
"use strict";
const zone="Asia/Bangkok";
const finalStates=new Set(["finished","completed","final"]);
const isText=v=>typeof v==="string"&&v.trim().length>0;
function dayICT(value){
 if(!isText(value)||!/(?:Z|[+-]\d{2}:\d{2})$/i.test(value)||!Number.isFinite(Date.parse(value)))return null;
 const parts=new Intl.DateTimeFormat("en-CA",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(new Date(value));
 return ["year","month","day"].map(k=>parts.find(p=>p.type===k).value).join("-");
}
function days(end,n){
 if(!/^\d{4}-\d{2}-\d{2}$/.test(end)||!Number.isInteger(n)||n<1||n>31)throw Error("Invalid date range (1–31 days)");
 const t=Date.parse(end+"T00:00:00Z");
 if(!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==end)throw Error("Invalid calendar date");
 return Array.from({length:n},(_,i)=>new Date(t-(n-1-i)*86400000).toISOString().slice(0,10));
}
function points(v){
 if(typeof v==="string"&&/^\d{1,6}$/.test(v))v=Number(v);
 return Number.isSafeInteger(v)&&v>=0?v:null;
}
function score(value){
 if(!Array.isArray(value)||value.length!==2)return null;
 const n=value.map(points);
 return n.every(v=>v!==null)&&n[0]!==n[1]?n:null;
}
function breakdown(value,final){
 if(!final||!Array.isArray(value)||value.length!==2||!value.every(Array.isArray))return null;
 const [a,b]=value.map(side=>side.map(points));
 if(!a.length||a.length!==b.length||a.length>20||[...a,...b].some(v=>v===null))return null;
 if(a.reduce((s,v)=>s+v,0)!==final[0]||b.reduce((s,v)=>s+v,0)!==final[1])return null;
 return a.map((v,i)=>[v,b[i]]);
}
function normalize(archives){
 const grouped=new Map(),missing=[],loaded=[];let invalid=0;
 for(const {day,doc} of archives){
  if(!Array.isArray(doc?.matches)){missing.push(day);continue}
  loaded.push(day);
  for(const r of doc.matches){
   if(!r||!["id","a","b","competition"].every(k=>isText(r[k]))||r.a===r.b||dayICT(r.start)!==day){invalid++;continue}
   const item={id:r.id,a:r.a,b:r.b,competition:r.competition,country:isText(r.country)?r.country:"",gender:isText(r.gender)?r.gender:"",start:new Date(r.start).toISOString(),day,status:isText(r.status)?r.status.toLowerCase():"unconfirmed",score:score(r.score),periods:breakdown(r.periodScores,score(r.score))};
   if(!grouped.has(r.id))grouped.set(r.id,[]);
   grouped.get(r.id).push(item);
  }
 }
 const rows=[];let conflicts=0;
 for(const g of grouped.values()){
  if(g.some(r=>JSON.stringify(r)!==JSON.stringify(g[0])))conflicts++;
  else rows.push(g[0]);
 }
 rows.sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)||a.id.localeCompare(b.id));
 return {rows,loaded,missing,invalid,conflicts};
}
function scope(r){return JSON.stringify([r.country,r.competition,r.gender])}
function catalog(rows){
 const groups=new Map();
 for(const r of rows){
  const key=scope(r);
  if(!groups.has(key))groups.set(key,{key,country:r.country,competition:r.competition,gender:r.gender,teams:new Set(),matches:0});
  const g=groups.get(key);g.teams.add(r.a);g.teams.add(r.b);g.matches++;
 }
 return [...groups.values()].map(g=>({...g,teams:[...g.teams].sort()})).sort((a,b)=>a.key.localeCompare(b.key));
}
function history(rows,key,team,opponent=null,limit=null){
 if(limit!==null&&(!Number.isInteger(limit)||limit<1))throw Error("Invalid history limit");
 const all=rows.filter(r=>scope(r)===key&&(r.a===team||r.b===team)&&(!opponent||(r.a===team?r.b:r.a)===opponent));
 const eligible=all.filter(r=>finalStates.has(r.status));
 const recent=limit===null?eligible:eligible.slice(-limit);
 const logs=recent.map(r=>{
  const own=r.a===team?0:1;
  const pf=r.score?.[own]??null,pa=r.score?.[1-own]??null;
  return {...r,opponent:r.a===team?r.b:r.a,periodLog:r.periods?.map(p=>({for:p[own],against:p[1-own]}))??null,pf,pa,margin:pf===null?null:pf-pa,result:pf===null?null:pf>pa?"W":"L"};
 });
 const valid=logs.filter(r=>r.result!==null),wins=valid.filter(r=>r.result==="W").length;
 const avg=k=>valid.length?valid.reduce((n,r)=>n+r[k],0)/valid.length:null;
 return {observed:all.length,selected:logs.length,valid:valid.length,wins,losses:valid.length-wins,winPct:valid.length?100*wins/valid.length:null,avgFor:avg("pf"),avgAgainst:avg("pa"),avgMargin:avg("margin"),verifiedBreakdowns:valid.filter(r=>r.periodLog!==null).length,logs,other:all.filter(r=>!finalStates.has(r.status))};
}
// Observed standings in the loaded date range, never official league rankings.
function standings(rows,key){
 const teams=new Map();
 const selected=rows.filter(r=>scope(r)===key&&finalStates.has(r.status));
 let invalid=0;
 for(const r of selected){
  if(!r.score){invalid++;continue}
  for(const [name,pf,pa] of [[r.a,r.score[0],r.score[1]],[r.b,r.score[1],r.score[0]]]){
   if(!teams.has(name))teams.set(name,{team:name,played:0,wins:0,losses:0,pf:0,pa:0});
   const t=teams.get(name);t.played++;t.wins+=Number(pf>pa);t.losses+=Number(pf<pa);t.pf+=pf;t.pa+=pa;
  }
 }
 const table=[...teams.values()].map(t=>({...t,winPct:100*t.wins/t.played,margin:t.pf-t.pa,avgFor:t.pf/t.played,avgAgainst:t.pa/t.played}));
 table.sort((a,b)=>b.wins/b.played-a.wins/a.played||b.margin-a.margin||a.team.localeCompare(b.team));
 return {official:false,finals:selected.length,invalid,table:table.map((r,i)=>({...r,rank:i+1}))};
}
function rankHistory(rows,key,team,interval="daily"){
 if(!["daily","weekly","monthly"].includes(interval))throw Error("Invalid rank interval");
 function bucket(day){
  if(interval==="daily")return day;
  if(interval==="monthly")return day.slice(0,7);
  // Monday date in UTC represents the Monday of the Bangkok calendar week.
  const d=new Date(day+"T00:00:00Z");d.setUTCDate(d.getUTCDate()-(d.getUTCDay()+6)%7);return d.toISOString().slice(0,10);
 }
 const relevant=rows.filter(r=>scope(r)===key&&finalStates.has(r.status));
 const groups=new Map();for(const r of relevant){const b=bucket(r.day);if(!groups.has(b))groups.set(b,[]);groups.get(b).push(r)}
 const accum=[],series=[];
 for(const period of [...groups.keys()].sort()){
  accum.push(...groups.get(period));
  const table=standings(accum,key),t=table.table.find(x=>x.team===team);
  series.push({period,rank:t?.rank??null,played:t?.played??0,winPct:t?.winPct??null,teams:table.table.length,invalid:table.invalid});
 }
 return {official:false,interval,series};
}
function form(rows,key,team,opponent=null,limit=null){
 const h=history(rows,key,team,opponent,limit);
 let longestWin=0,longestLoss=0,current=null,length=0;
 for(const r of h.logs){
  if(r.result===null){current=null;length=0;continue}
  if(current===r.result)length++;else{current=r.result;length=1}
  if(current==="W")longestWin=Math.max(longestWin,length);else longestLoss=Math.max(longestLoss,length);
 }
 return {current,length,longestWin,longestLoss,sequence:h.logs.map(r=>r.result??"?").join(" ")};
}
const api={days,dayICT,normalize,catalog,history,score,breakdown,standings,rankHistory,form};if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.BasketballTeamHistory=api;
})(globalThis);
