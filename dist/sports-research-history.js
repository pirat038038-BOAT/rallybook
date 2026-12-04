/* Public match-level explorer. Source IDs are scoped, not cross-provider canonical IDs. */
(function(root){
'use strict';
const sports=['tennis','football','basketball','volleyball','badminton'];
const dateOk=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
const str=v=>typeof v==='string'?v.trim():'';
const id=v=>typeof v==='string'&&v.trim()===v&&v.length>0&&v.length<=300?v:'';
const gender=v=>['men','women','mixed'].includes(v)?v:'';
const discipline=v=>['singles','doubles','teams'].includes(v)?v:'';
const time=v=>typeof v==='string'&&/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(v)?v:'';
const status=v=>['completed','scheduled','live','unconfirmed','cancelled','postponed','retired','walkover','withdrawn','suspended','abandoned'].includes(v)?v:'unknown';
const price=v=>typeof v==='number'&&Number.isFinite(v)&&v>1?v:null;
function pathFor(sport,date){if(!sports.includes(sport)||!dateOk(date))throw Error('Invalid archive scope');return sport==='tennis'?'daily/dates/'+date+'.json.gz':'sports-daily/'+sport+'/'+date+'.json.gz'}
function datesFor(from,to){if(!dateOk(from)||!dateOk(to)||from>to)throw Error('Invalid dates');const a=Date.parse(from+'T00:00:00Z'),b=Date.parse(to+'T00:00:00Z');if((b-a)/86400000>=14)throw Error('เลือกได้สูงสุด 14 วันต่อครั้ง');const out=[];for(let t=a;t<=b;t+=86400000)out.push(new Date(t).toISOString().slice(0,10));return out}
function parseDay(sport,date,doc){
 pathFor(sport,date);
 if(doc?.date!==date||!Array.isArray(doc.matches)||sport!=='tennis'&&doc.sport!==sport||sport==='tennis'&&(!doc.players||!doc.events))throw Error('Archive schema/date mismatch');
 if(doc.matches.length>20000)throw Error('Archive row limit');
 const rows=[];let rejected=0;
 for(const r of doc.matches){
  let x;
  if(sport==='tennis'){
   if(!Array.isArray(r)||!id(r[0])||!id(r[3])||!id(r[4])||r[3]===r[4]){rejected++;continue}
   const a=Object.hasOwn(doc.players,r[3])?doc.players[r[3]]:null,b=Object.hasOwn(doc.players,r[4])?doc.players[r[4]]:null,e=Object.hasOwn(doc.events,r[2])?doc.events[r[2]]:null;
   if(!str(a?.name)||!str(b?.name)){rejected++;continue}
   x={id:r[0],date,time:time(r[1]),a:str(a.name),b:str(b.name),aId:r[3],bId:r[4],competition:str(e?.title),country:str(e?.country)||str(e?.hostName),gender:gender(r[15])||gender(e?.gender),discipline:discipline(r[10]),surface:str(e?.surface),status:status(r[5]),score:str(r[7]),provider:'TennisExplorer archive',prices:r[8],conflict:!!(r[16]?.sourceConflicts||r[16]?.resultConflict)};
  }else{
   if(!r||r.date!==date||!id(r.id)||!str(r.a)||!str(r.b)||!str(r.provider)){rejected++;continue}
   x={id:r.id,date,time:r.timeConflict||r.timeVerified===false?'':time(r.time),a:str(r.a),b:str(r.b),aId:id(r.aKey)||'',bId:id(r.bKey)||'',competition:str(r.competition),country:str(r.country),gender:gender(r.gender),discipline:discipline(r.discipline),surface:'',status:status(r.status),score:Array.isArray(r.score)&&r.score.length===2&&r.score.every(v=>(typeof v==='number'||typeof v==='string')&&/^\d+$/.test(String(v)))?r.score.join(' : '):'',provider:str(r.provider),prices:r.prices,conflict:!!(r.sourceConflicts||r.periodScoreConflict)};
  }
  const pair=Array.isArray(x.prices)&&x.prices.length===2?x.prices.map(price):[null,null];
  rows.push({...x,prices:pair,priceState:x.conflict?'unknown':pair.every(v=>v!==null)?'complete':pair.some(v=>v!==null)?'partial':'missing'});
 }
 return {rows,rejected,inputCount:doc.matches.length};
}
function reconcile(days){
 const all=days.flatMap(d=>d.rows),seen=new Map();
 // Match IDs are source-scoped; remove every occurrence of a repeated ID, including across dates.
 for(const r of all){const k=JSON.stringify([r.provider,r.id]);seen.set(k,(seen.get(k)||0)+1)}
 const rows=all.filter(r=>seen.get(JSON.stringify([r.provider,r.id]))===1);
 return {rows,duplicates:all.length-rows.length,rejected:days.reduce((n,d)=>n+d.rejected,0),inputCount:days.reduce((n,d)=>n+d.inputCount,0)};
}
const norm=v=>str(v).normalize('NFKC').toLocaleLowerCase();
function filter(rows,q={}){
 const search=norm(q.search),country=norm(q.country),competition=norm(q.competition);
 return rows.filter(r=>(!search||norm([r.a,r.b,r.id,r.aId,r.bId].join(' ')).includes(search))&&(!country||norm(r.country).includes(country))&&(!competition||norm(r.competition).includes(competition))&&(!q.gender||r.gender===q.gender)&&(!q.discipline||r.discipline===q.discipline)&&(!q.status||r.status===q.status)&&(!q.priceState||r.priceState===q.priceState)&&(!q.surface||norm(r.surface).includes(norm(q.surface)))).sort((a,b)=>b.date.localeCompare(a.date)||(a.time||'99:99').localeCompare(b.time||'99:99')||a.id.localeCompare(b.id));
}
const fields=['date','time','id','provider','competition','country','gender','discipline','surface','a','b','aId','bId','status','score','priceA','priceB','priceState','conflict'];
function csv(rows){
 const cell=v=>{let s=v===null||v===undefined?'':String(v);if(typeof v==='string'&&/^[\s\uFEFF]*[=+\-@]|^[\t\r\n]/.test(s))s="'"+s;return '"'+s.replace(/"/g,'""')+'"'};
 return '\uFEFF'+fields.join(',')+'\r\n'+rows.map(r=>fields.map(k=>cell(r.conflict&&['priceA','priceB','score'].includes(k)?null:k==='priceA'?r.prices[0]:k==='priceB'?r.prices[1]:r[k])).join(',')).join('\r\n')+'\r\n';
}
const api={pathFor,datesFor,parseDay,reconcile,filter,csv};if(typeof module==='object'&&module.exports)module.exports=api;root.RallybookResearchHistory=api;
})(typeof globalThis!=='undefined'?globalThis:this);
