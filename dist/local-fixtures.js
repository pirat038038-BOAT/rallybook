"use strict";
(() => {
 const KEY="rallybook.score-local.fixtures.v1", sports=["football","tennis","basketball","volleyball","badminton"], states=["scheduled","live","completed","unconfirmed","postponed","cancelled","retired","walkover"];
 const $=id=>document.getElementById(id);
 function validate(rows){
  if(!Array.isArray(rows)||rows.length>5000)throw Error("Expected array of at most 5000 matches");
  const seen=new Set();
  return rows.map(r=>{
   if(!r||typeof r!=="object"||!sports.includes(r.sport)||!/^\d{4}-\d{2}-\d{2}$/.test(r.date)||!Number.isFinite(Date.parse(r.date))||new Date(r.date).toISOString().slice(0,10)!==r.date||typeof r.id!=="string"||!/^[A-Za-z0-9_.:-]{1,80}$/.test(r.id)||!states.includes(r.status))throw Error("Invalid sport/date/id/status");
   const key=r.sport+":"+r.date+":"+r.id;
   if(seen.has(key))throw Error("Duplicate match: "+key);seen.add(key);
   const str=(v,max,required=false)=>{if(typeof v!=="string"||v.length>max||required&&!v.trim())throw Error("Invalid text in "+key);return v.trim();};
   const time=str(r.time??"",5);if(time&&!/^([01]\d|2[0-3]):[0-5]\d$/.test(time))throw Error("Invalid time");
   return {sport:r.sport,date:r.date,id:r.id,status:r.status,time,a:str(r.a,120,true),b:str(r.b,120,true),competition:str(r.competition??"",200),score:str(r.score??"",100),provider:str(r.provider??"Manual entry / imported",100,true),discipline:str(r.discipline??"",40)};
  });
 }
 function read(){const raw=localStorage.getItem(KEY);return raw===null?[]:validate(JSON.parse(raw));}
 function write(rows){const clean=validate(rows);localStorage.setItem(KEY,JSON.stringify(clean));return clean.length;}
 function get(path){
  const rows=read(),info={connectionStatus:"local manual / imported; not live"};
  if(path==="daily/index.json")return {dates:Object.fromEntries(rows.filter(r=>r.sport==="tennis").map(r=>[r.date,info]))};
  if(path==="sports-daily/index.json")return {sports:Object.fromEntries(sports.filter(s=>s!=="tennis").map(s=>[s,{dates:Object.fromEntries(rows.filter(r=>r.sport===s).map(r=>[r.date,info]))}]))};
  const m=/^(?:daily\/dates\/(\d{4}-\d{2}-\d{2})|sports-daily\/(football|basketball|volleyball|badminton)\/(\d{4}-\d{2}-\d{2}))\.json\.gz$/.exec(path);
  if(!m)throw Error("Unsupported local archive path");
  const sport=m[1]?"tennis":m[2],date=m[1]||m[3],matches=rows.filter(r=>r.sport===sport&&r.date===date);
  if(sport!=="tennis")return {sport,date,matches};
  const players={},events={};
  return {sport,date,provider:"Local manual / imported archive",players,events,matches:matches.map((r,i)=>{players["a"+i]={name:r.a};players["b"+i]={name:r.b};events["e"+i]={title:r.competition};return [r.id,r.time,"e"+i,"a"+i,"b"+i,r.status,null,r.score,null,null,r.discipline];})};
 }
 window.ScoreLocalFixtures=Object.freeze({get,validate});
 document.addEventListener("DOMContentLoaded",()=>{
  const status=$("localFixtureStatus"),tell=s=>status.textContent=s;
  const refresh=()=>tell("Local matches: "+read().length+" | ข้อมูลในเบราว์เซอร์นี้เท่านั้น");
  const handle=fn=>async()=>{try{await fn();}catch(e){tell("Error: "+e.message);}};
  $("localFixtureDate").value=new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Bangkok",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
  $("localFixtureAdd").addEventListener("click",handle(()=>{const row={};for(const k of ["Sport","Date","Id","A","B","Competition","Time","Status","Score","Provider"])row[k.toLowerCase()]=$(k==="Status"?"localFixtureStatusInput":"localFixture"+k).value;const old=read();write([...old,row]);refresh();}));
  $("localFixtureImport").addEventListener("click",handle(async()=>{const file=$("localFixtureFile").files[0];if(!file||file.size>5*1024*1024)throw Error("Choose JSON file <= 5 MiB");const raw=JSON.parse(await file.text());const rows=validate(raw);if(!confirm("Replace local match archive with "+rows.length+" matches? Export current archive first."))return;write(rows);refresh();}));
  $("localFixtureExport").addEventListener("click",handle(()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(read(),null,2)],{type:"application/json"})),a=document.createElement("a");a.href=url;a.download="score-local-matches.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}));
  $("localFixtureClear").addEventListener("click",handle(()=>{if(confirm("Clear ONLY local match archive? Export first.")){write([]);refresh();}}));
  try{refresh();}catch(e){tell("Error: "+e.message);}
 });
})();