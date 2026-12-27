// Adapter for scripts/extra-{cue,combat,field}.py. Retain provider A/B order:
// A may be white, the designated home team or just the first listed entrant.
(function(root){
'use strict';
const sports=Object.freeze(['futsal','snooker','chess','mma','boxing','muaythai','handball','rugby','cricket']);
const combat=new Set(['mma','boxing','muaythai']);
const teams=new Set(['futsal','handball','rugby','cricket']);
const notes={
 futsal:'สกอร์เป็นประตู ผลตัดสินของ UEFA อาจรวมการดวลจุดโทษ',
 handball:'ใช้สกอร์ประตูและผลจบ ครึ่งแรกและครึ่งหลังต้องรวมได้ตรงกับสกอร์',
 rugby:'แยกรักบี้ลีกและรักบี้ยูเนียน เหย้าและเยือนใช้เฉพาะคู่ที่ตรวจสอบแล้ว',
 cricket:'ผลตัดสินตามผู้ให้ข้อมูล ยอดรันอาจไม่ชี้ผู้ชนะเมื่อใช้กฎ D/L หรือ Super Over',
 snooker:'สกอร์เป็นจำนวนเฟรมที่ชนะ แสดงแต้มรายเฟรมเฉพาะเมื่อสอดคล้องกับผลจบ',
 chess:'ขาวอยู่ฝั่ง A ดำอยู่ฝั่ง B ผลเสมอได้ฝ่ายละครึ่งแต้ม เวลาอ้างอิงเวลาเริ่มรอบ',
 mma:'นับเฉพาะผลที่ระบุผู้ชนะหรือเสมอ เวลาเป็นเวลาเริ่มรายการ',
 muaythai:'ผลและวิธีตัดสินตามผู้จัด เวลาเป็นเวลาเริ่มรายการ',
 boxing:'ใช้ผลชกที่ประกาศแล้ว เวลาเป็นเวลาเริ่มรายการ บางคู่มีเฉพาะวันที่ท้องถิ่น'
};
const text=v=>typeof v==='string'?v.trim():'';
const key=v=>Number.isSafeInteger(v)?String(v):text(v);
const norm=v=>v.normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&
 Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
const thai=t=>new Date(t+7*3600000).toISOString();
function instant(v){
 if(typeof v!=='string'||!/^\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-]\d\d:[0-5]\d)$/.test(v)||
    !day(v.slice(0,10)))return NaN;
 return Date.parse(v);
}
function url(sport){
 if(!sports.includes(sport))throw Error('ไม่พบรหัสกีฬาเสริม');
 return '/api/data/center-feeds/EX-'+sport+'.json.gz';
}
function evidence(s){
 if(!/^https:\/\//i.test(text(s)))return null;
 try{
  const u=new URL(s);
  return !u.username&&!u.password&&u.protocol==='https:'?u:null;
 }catch{return null}
}
function identity(sport,provider,id,name,gender){
 // Cricsheet has team names but no provider IDs. Its men's and women's
 // national teams can have identical names and play on the very same day.
 return JSON.stringify([sport,provider,...(key(id)?['id',key(id)]:['name',norm(name),gender])]);
}
const pair=p=>Array.isArray(p)&&p.length===2&&[p[0],p[1]].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=10000);
// These pairs follow the archive's A/B order, independent of the selected player.
function situationFields(m,sport){
 if(sport==='mma'||sport==='muaythai')return {aCountry:text(m.aCountry),bCountry:text(m.bCountry)};
 if(sport!=='chess'&&sport!=='cricket')return {};
 const stats={};
 if(sport==='chess'){
  const elo=m.stats?.Elo;
  if(pair(elo)&&elo.every(n=>n>=100&&n<=4000))stats.Elo=elo.slice();
 }else{
  const lost=m.stats?.['Wickets lost'];
  if(pair(lost)&&lost.every(n=>n<=10))stats['Wickets lost']=lost.slice();
  const fours=m.stats?.Fours,sixes=m.stats?.Sixes;
  // These boundary runs are part of each team's total, never additional runs.
  const valid4=pair(fours),valid6=pair(sixes);
  if(m.score.every((n,i)=>4*(valid4?fours[i]:0)+6*(valid6?sixes[i]:0)<=n)){
   if(valid4)stats.Fours=fours.slice();
   if(valid6)stats.Sixes=sixes.slice();
  }
 }
 return {stats};
}
function validScore(m,sport){
 const p=m.score;
 if(combat.has(sport)){
  const method=text(m.method);
  if(/^(?:n\.?c\.?|no contest|no decision)\b/i.test(method))return false;
  if(/\bdraw\b/i.test(method)&&m.winner!=='draw')return false;
  return p==null;
 }
 if(sport==='chess'){
  if(!Array.isArray(p)||p.length!==2||![0,.5,1].includes(p[0])||p[1]!==1-p[0])return false;
 }else if(!pair(p))return false;
 if(sport==='snooker'&&p[0]+p[1]===0)return false;
 // Cricket's recorded result can reflect a chase, D/L or an eliminator.
 // UEFA's shootout decision is stored separately from a tied match score.
 if(sport==='cricket'||(sport==='futsal'&&m.provider==='UEFA'&&p[0]===p[1]))return true;
 return m.winner===(p[0]>p[1]?'a':p[0]<p[1]?'b':'draw');
}
function verifiedPeriods(m,sport){
 const p=m.periods;
 if(!Array.isArray(p)||!p.length||p.length>50||!p.every(pair))return [];
 if(sport==='snooker'){
  if(p.some(([a,b])=>a===b))return [];
  const a=p.filter(([x,y])=>x>y).length;
  return a===m.score[0]&&p.length-a===m.score[1]?p:[];
 }
 if(!['handball','futsal','rugby'].includes(sport)||p.length!==2)return [];
 return m.score.every((v,i)=>v===p[0][i]+p[1][i])?p:[];
}
function category(m,sport,source){
 if(text(m.division))return text(m.division);
 if(sport==='chess'){
  // Event titles can mention both Rapid & Blitz. Only use an explicit section.
  return text(m.competition.split('|')[1]);
 }
 if(sport==='cricket'){
  if(/\bT20\b/i.test(m.competition))return 'T20';
  if(source.hostname==='cricsheet.org'){
   if(/\/(?:ipl|wpl|icc_(?:men|women)s_t20_world_cup)_json\.zip$/.test(source.pathname))return 'T20';
   if(/\/icc_(?:men|women)s_cricket_world_cup_json\.zip$/.test(source.pathname))return 'ODI';
  }
 }
 return '';
}
function kind(league,sport){
 if(combat.has(sport)||sport==='chess'||sport==='snooker')return 'tournament';
 if(sport==='rugby'&&league==='United Rugby Championship')return 'league';
 if(/\b(?:cup|copa)\b/i.test(league))return 'cup';
 if(/\b(?:champions league|championship|euro|world T20|trophy)\b/i.test(league))return 'tournament';
 if(/\b(?:league|liga|premiership|bundesliga|starligue|serie a)\b/i.test(league))return 'league';
 return 'unknown';
}
function normalize(m,sport,checked){
 const id=key(m.id),a=text(m.a),b=text(m.b),provider=text(m.provider),league=text(m.competition);
 const source=evidence(m.source),seen=instant(m.checkedAt),start=instant(m.start);
 if(!id||!a||!b||norm(a)===norm(b)||!league||!provider||!source||!day(m.date)||
    !Number.isFinite(seen)||seen>checked||m.date>thai(seen).slice(0,10)||
    (m.start!=null&&(!Number.isFinite(start)||start>seen||thai(start).slice(0,10)!==m.date))||
    !['a','b','draw'].includes(m.winner)||!validScore(m,sport))return null;
 const gender=['men','women','mixed'].includes(norm(text(m.gender)))?norm(m.gender):'unknown';
 const ak=identity(sport,provider,m.aId,a,gender),bk=identity(sport,provider,m.bId,b,gender);
 if(ak===bk)return null;
 const discipline=teams.has(sport)?'teams':'singles',country=text(m.country);
 const home=teams.has(sport)&&m.homeAwayVerified===true;
 const chess=sport==='chess';
 const outcome=m.winner==='a'?'w':m.winner==='b'?'l':'d';
 return {
  id,provider,source:source.href,date:m.date,time:Number.isFinite(start)?thai(start).slice(11,16):'',
  start:text(m.start),timeBasis:text(m.timeBasis)||(chess?'round':''),a,b,ak,bk,league,country,
  gender,discipline,kind:kind(league,sport),round:key(m.round),season:key(m.season),surface:'',
  group:JSON.stringify([country,league,gender,discipline]),home:home?'a':'unknown',
  sideA:chess?'white':home?'home':'',sideB:chess?'black':home?'away':'',
  level:text(m.stage),method:text(m.method),category:category(m,sport,source),detail:text(m.detail),
  venue:text(m.venue),outcome,score:m.score??null,periods:verifiedPeriods(m,sport),quotes:[],
  ...situationFields(m,sport)
 };
}
function adapt(doc,sport,now=Date.now()){
 const checked=instant(doc?.checkedAt);
 if(!sports.includes(sport)||doc?.sport!==sport||!Array.isArray(doc.matches)||doc.matches.length>200000||
    !Number.isFinite(now)||!Number.isFinite(checked)||checked>now)throw Error('ชนิดกีฬา โครงสร้างข้อมูล หรือเวลาตรวจสอบไม่ถูกต้อง');
 const rows=[],sources=new Map(),ids=new Map(),fixtures=new Map();
 let invalid=0,pending=0,noResult=0,badPeriods=0,duplicates=0;
 for(const m of doc.matches){
  const id=key(m?.id);
  if(id)ids.set(id,(ids.get(id)||0)+1);
 }
 for(const m of doc.matches){
  if(!m||!key(m.id)){invalid++;continue}
  if(ids.get(key(m.id))>1){duplicates++;continue}
  if(m.status!=='completed'){
   if(['scheduled','live','unconfirmed','postponed','cancelled'].includes(m.status))pending++;
   else invalid++;
   continue;
  }
  if(m.winner==null||m.winner==='nc'){noResult++;continue}
  const row=normalize(m,sport,checked);
  if(!row){invalid++;continue}
  // Distinct IDs may still describe the same event in opposite orientations.
  // Keep legitimate same-day rematches in separate rounds or time slots.
  const fixture=JSON.stringify([row.date,row.time,row.group,row.round,row.level,[norm(row.a),norm(row.b)].sort()]);
  if(fixtures.has(fixture)){
   duplicates+=fixtures.get(fixture)?2:1;
   fixtures.set(fixture,null);
  }else fixtures.set(fixture,row);
  if(m.periods?.length&&!row.periods.length)badPeriods++;
 }
 for(const r of fixtures.values()){
  if(!r)continue;
  rows.push(r);
  if(!sources.has(r.provider)){
   const origin=r.provider==='ESPN'?'https://www.espn.com/mma/':new URL(r.source).origin+'/';
   const note=notes[sport]+(r.provider==='Cricsheet'?
    ' · Cricsheet ODC-By 1.0 https://opendatacommons.org/licenses/by/1-0/ · ดัดแปลงผลและรวมรันจากข้อมูลการส่งลูก':'');
   sources.set(r.provider,{name:r.provider,url:origin,note});
  }
 }
 rows.sort((a,b)=>b.date.localeCompare(a.date)||b.time.localeCompare(a.time)||a.id.localeCompare(b.id));
 return {rows,sources:[...sources.values()],generatedAt:doc.checkedAt,invalid,duplicates,pending,noResult,badPeriods,badQuotes:0};
}
const api=Object.freeze({sports,url,adapt});
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.ResearchPlayerExtra=api;
})(typeof window!=='undefined'?window:globalThis);
