// Join a local pair of Greco1899/scrape_ufc_stats CSVs to verified ESPN fights.
// Keep ESPN identities and result attribution. No network calls, storage or DOM access.
(function(root){
'use strict';
const provider='UFC · ESPN + Greco1899 (นำเข้า)';
const months='January February March April May June July August September October November December'.split(' ');
const methods=new Set(['KO/TKO',"TKO - Doctor's Stoppage",'Submission','Decision - Unanimous',
 'Decision - Split','Decision - Majority','DQ']);
const str=value=>typeof value==='string'?value.trim():'';
const norm=value=>str(value).normalize('NFKD').toLowerCase().replace(/\p{M}/gu,'')
 .replace(/[^\p{L}\p{N}\s]/gu,'').replace(/\s+/gu,' ').trim();
const count=(map,key)=>{if(key)map.set(key,(map.get(key)||0)+1)};
function unique(map,key,value){
 if(key)map.set(key,map.has(key)?null:value);
}
function ref(value,kind){
 const match=/^https?:\/\/(?:www\.)?ufcstats\.com\/(fight|event)-details\/([a-f0-9]{16})\/?$/i.exec(str(value));
 return match&&match[1].toLowerCase()===kind?match[2].toLowerCase():'';
}
function eventDays(value){
 const match=/^([A-Za-z]+) (\d{1,2}), (\d{4})$/.exec(str(value));
 if(!match)return null;
 const month=months.indexOf(match[1]),day=+match[2],year=+match[3];
 if(month<0||year<1993||day<1||day>31)return null;
 const date=new Date(Date.UTC(year,month,day));
 if(date.getUTCMonth()!==month)return null;
 // The feed uses Bangkok dates, while the card lists the event's local day.
 return [date.toISOString().slice(0,10),new Date(+date+86400000).toISOString().slice(0,10)];
}
function key(event,a,b){
 const x=norm(a),y=norm(b);
 return event&&x&&y&&x!==y?JSON.stringify([event,...[x,y].sort()]):'';
}
function filesOf(files){
 const has=(f,fields)=>Array.isArray(f?.headers)&&Array.isArray(f.rows)&&
  new Set(f.headers).size===f.headers.length&&fields.every(k=>f.headers.includes(k));
 const input=Array.isArray(files)?files:[];
 const cards=input.filter(f=>has(f,['EVENT','URL','DATE']));
 const bouts=input.filter(f=>has(f,['EVENT','URL','BOUT','METHOD','ROUND','OUTCOME']));
 if(input.length!==2||cards.length!==1||bouts.length!==1||cards[0]===bouts[0])
  throw Error('เลือกไฟล์ ufc_event_details.csv และ ufc_fight_results.csv พร้อมกัน ตรวจชื่อคอลัมน์ของทั้งสองไฟล์');
 return [cards[0].rows,bouts[0].rows];
}
function build(existing,files){
 const [cards,bouts]=filesOf(files);
 const events=new Map(),cardUrls=new Map(),fightUrls=new Map(),pairs=new Map();
 const local=new Map(),ids=new Map();
 for(const card of cards){
  const url=ref(card?.URL,'event'),days=eventDays(card?.DATE);
  count(cardUrls,url);
  unique(events,norm(card?.EVENT),url&&days?{url,days,source:str(card.URL)}:null);
 }
 const eligible=row=>row?.provider==='ESPN'&&row.league==='UFC'&&/^espn-ufc-\d+$/.test(row.id);
 for(const row of existing){
  if(!eligible(row))continue;
  count(ids,row.id);
  unique(local,key(norm(row.level),row.a,row.b),row);
 }
 // Count repetitions before rejecting rows, including conflicting winners or methods.
 const candidates=bouts.map(row=>{
  const fighters=str(row?.BOUT).split(/\s+vs\.\s+/i);
  const event=norm(row?.EVENT),result=str(row?.OUTCOME);
  const pair=fighters.length===2?key(event,...fighters):'',url=ref(row?.URL,'fight');
  count(fightUrls,url);count(pairs,pair);
  const winner=result==='W/L'?norm(fighters[0]):result==='L/W'?norm(fighters[1]):'';
  return {row,event,winner,pair,url};
 });
 const rows=[];
 let bad=0,ambiguous=0,unmatched=0,known=0;
 for(const {row,event,winner,pair,url} of candidates){
  const card=events.get(event),round=str(row?.ROUND),method=str(row?.METHOD);
  if(!pair||!url||!card||!methods.has(method)||!winner||!/^[1-9]$/.test(round)){
   bad++;continue;
  }
  const r=local.get(pair);
  if(cardUrls.get(card.url)!==1||fightUrls.get(url)!==1||pairs.get(pair)!==1||r===null||r&&ids.get(r.id)!==1){
   ambiguous++;continue;
  }
  if(!r||!card.days.includes(r.date)||r.round!==round||!['w','l'].includes(r.outcome)||
     winner!==norm(r.outcome==='w'?r.a:r.b)){
   unmatched++;continue;
  }
  if(r.method){known++;continue}
  const methodSource=str(row.URL);
  rows.push({...r,provider,method,methodSource,eventSource:card.source,
   detail:[r.detail,'วิธีตัดสินจาก Greco1899/scrape_ufc_stats · '+methodSource].filter(Boolean).join(' · ')});
 }
 rows.sort((a,b)=>b.date.localeCompare(a.date)||b.time.localeCompare(a.time)||a.id.localeCompare(b.id));
 return {provider,rows,read:bouts.length,rejected:bouts.length-rows.length,summary:[
  ['ไฟต์ที่เพิ่มวิธีตัดสินได้',rows.length],['ข้อมูลไม่ครบ วิธีที่ไม่รองรับ หรือระบุรายการไม่ได้',bad],
  ['พบรหัสหรือคู่ชกซ้ำ',ambiguous],['ไม่มีคู่ตรงครบทุกเงื่อนไข',unmatched],['มีวิธีตัดสินอยู่แล้ว',known]]};
}
const api=Object.freeze({build});
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.ResearchImportMma=api;
})(typeof window!=='undefined'?window:globalThis);
