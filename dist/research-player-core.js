// Study a single confirmed identity in one source, independent of the order of play.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const C=node?require('./research-deep-core'):root.ResearchDeep;
const Odds=node?require('./research-team-odds'):root.ResearchTeamOdds;
const Q=node?require('./research-archive'):root.ResearchArchive;
const people=['tennis','badminton','tabletennis','snooker','chess','mma','boxing','muaythai'];
const teams=['football','futsal','basketball','volleyball','beachvolleyball','baseball','hockey','americanfootball','handball','rugby','cricket'];
const sports=[...people,...teams];
const fights=['mma','boxing','muaythai'];
const windows=[5,10,15,20,25,0];
const extras={
 snooker:['สนุกเกอร์','เฟรม'],chess:['หมากรุก','คะแนน'],mma:['MMA',''],boxing:['มวยสากล',''],muaythai:['มวยไทย',''],
 futsal:['ฟุตซอล','ประตู'],handball:['แฮนด์บอล','ประตู'],rugby:['รักบี้','แต้ม'],cricket:['คริกเก็ต','รัน']
};
const profiles={...C.profiles,...extras};
const tags=['season','year','discipline','gender','surface','level','category','league','round','country','method'];
const meta={men:'ชาย',women:'หญิง',mixed:'ผสม',singles:'เดี่ยว',doubles:'คู่',teams:'ทีม',unknown:'ไม่ระบุ',neutral:'สนามกลาง',
 home:'เหย้า',away:'เยือน',white:'หมากขาว',black:'หมากดำ',HARD:'ฮาร์ดคอร์ต',CLAY:'คอร์ตดิน',GRASS:'คอร์ตหญ้า',CARPET:'คอร์ตพรม',MIXED:'หลายพื้นสนาม'};
const label=v=>!v||v==='~'?'ไม่ระบุ':Object.hasOwn(meta,v)?meta[v]:v;
const canonical=s=>String(s||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^\p{N}\p{L}\p{M}]+/gu,' ').trim();
const at=(r,k)=>k==='year'?r.date.slice(0,4):r[k]&&r[k]!=='unknown'?r[k]:'~';
const distinct=(rows,key)=>[...new Set(rows.map(key))];
function baseRow(r,s){
 // Use explicit grades only. A city or sponsor alone is insufficient evidence.
 const name=r.league;
 if(s==='badminton'){
  const m=name.match(/\b(super\s*(?:1000|750|500|300|100)|world tour finals|international challenge|international series|future series|asian games|china badminton super league)\b/i);
  if(m)r.level=m[1].toLowerCase().replace(/^super\s*/,'super ').replace(/\b\w/g,c=>c.toUpperCase());
 }else if(s==='tabletennis'){
  const m=name.match(/^(WTT Finals|Mixed Team World Cup|Czech Liga Pro|TT Elite Series|Setka Cup|TT Cup)\b/i);
  if(m)r.level=m[1];
  if(/,\s*(?:MD|WD|XD|Doubles)\s*$/i.test(name))r.discipline='doubles';
  else if(/,\s*(?:MS|WS|(?:Women )?Singles)\s*$/i.test(name))r.discipline='singles';
  if(/,\s*(?:Women Singles|WS)$/i.test(name))r.gender='women';
  if(/,\s*MS$/i.test(name))r.gender='men';
  if(/,\s*XD$/i.test(name))r.gender='mixed';
 }else if(s==='beachvolleyball')r.level=name.split(' · ')[0];
 return r;
}
function attachArchive(doc,addition,raw,sport){
 if(!['badminton','chess'].includes(sport)||raw.sport!==sport||!addition.rows.length)throw Error('ไม่มีผลที่ยืนยันได้');
 const levels=new Map();
 if(sport==='badminton')for(const v of raw.rows){
  if(v.provider==='Wikipedia · BWF World Tour'&&v.discipline==='singles'&&v.round==='F'&&
   /^(?:Super (?:100|300|500|750|1000)|World Tour Finals)$/.test(v.level))levels.set(v.id,v.level);
 }
 const all=new Map(doc.rows.map(r=>[JSON.stringify([r.provider,r.id]),r]));
 for(const r of addition.rows){
  if(sport==='badminton'){
   if(!levels.has(r.id))continue;
   r.level=levels.get(r.id);
  }
  const key=JSON.stringify([r.provider,r.id]);
  const previous=all.get(key);
  if(previous){
   if(previous.ak!==r.ak||previous.bk!==r.bk||previous.date!==r.date||previous.outcome!==r.outcome||
    JSON.stringify(previous.score)!==JSON.stringify(r.score))throw Error('ข้อมูลซ้ำขัดแย้งกัน');
   continue;
  }
  all.set(key,r);
 }
 const entries=Array.from(all.values()).sort((a,b)=>b.date.localeCompare(a.date)||b.time.localeCompare(a.time)||a.id.localeCompare(b.id));
 const attribution=sport==='chess'?[{name:'Lichess · ประวัติการแข่งขัน',url:'https://database.lichess.org/#broadcasts',
  note:'Lichess broadcasts · CC BY-SA 4.0 · คัดเฉพาะผลและรหัสนักกีฬา แปลงเวลาเริ่มรอบเป็นเวลาไทย https://creativecommons.org/licenses/by-sa/4.0/'}]:addition.sources;
 return {...doc,rows:entries,sources:doc.sources.concat(attribution),invalid:doc.invalid+addition.invalid};
}
function build(rows,sport){
 if(!sports.includes(sport))throw Error('กีฬาไม่ตรงกับคลัง');
 const providers=new Map();
 for(const r of rows){
  if(!r.provider||!r.ak||!r.bk||r.ak===r.bk||!r.a||!r.b)continue;
  if(!providers.has(r.provider))providers.set(r.provider,{name:r.provider,rows:[],players:new Map(),amount:0});
  const bank=providers.get(r.provider);
  bank.rows.push(r);
  if(r.quotes?.length)bank.amount++;
  for(const side of ['a','b']){
   const id=r[side+'k'],name=r[side];
   if(!bank.players.has(id))bank.players.set(id,{id,name,rows:[],aliases:new Set(),priced:0});
   const person=bank.players.get(id);
   person.aliases.add(name);person.rows.push(r);
   if(r.quotes?.length)person.priced++;
  }
 }
 for(const bank of providers.values()){
  bank.list=[...bank.players.values()].sort((a,b)=>b.rows.length-a.rows.length||b.priced-a.priced||a.name.localeCompare(b.name));
  for(const item of bank.list)item.search=canonical([...item.aliases].join(' '));
 }
 return [...providers.values()].sort((a,b)=>b.rows.length-a.rows.length);
}
function textMatch(person,query){return query.split(' ').every(t=>person.search.includes(t))}
function matches(r,q,except=''){
 if((q.from&&r.date<q.from)||(q.to&&r.date>q.to))return false;
 if(q.yearEnd&&r.date.slice(0,4)>q.yearEnd)return false;
 for(const k of tags){
  if(!q[k]||k===except)continue;
  const v=at(r,k);
  if(k==='year'&&q.yearEnd){if(v<q.year)return false}
  else if(k==='surface'){if(!q.surface.split(',').includes(v))return false}
  else if(v!==q[k])return false;
 }
 return true;
}
function orient(r,id,s,period='ft',unit=''){
 const x=C.orient(r,id);
 if(!x)return null;
 const role=(x.flip?r.sideB:r.sideA)||x.side||'unknown';
 const core=C.sports.includes(s);
 const ft=period==='ft';
 const pair=ft?r.score:r.periods?.[Number(period.slice(1))-1];
 const sc=core?C.value(x,s,period):pair?(x.flip?[pair[1],pair[0]]:pair):null;
 if(!ft&&!sc)return null;
 const result=ft&&r.outcome?(x.flip?({w:'l',d:'d',l:'w'})[r.outcome]:r.outcome):
  sc?(sc[0]===sc[1]?'d':sc[0]>sc[1]?'w':'l'):null;
 if(!['w','d','l'].includes(result))return null;
 const measure=ft&&unit&&core?C.value(x,s,period,unit):sc;
 return {r,x,role,other:x.b,otherId:x.bk,result,sc,measure};
}
function study(person,s,q){
 const valid=[],period=q.period||'ft';
 let eligible=0,missingPeriod=0,priced=0;
 for(const r of person.rows){
  if(!matches(r,q))continue;
  if(q.opponent&&(q.opponent===person.id||r.ak!==q.opponent&&r.bk!==q.opponent))continue;
  const e=orient(r,person.id,s,period,q.unit);
  if(!e){missingPeriod++;continue}
  if(q.role&&e.role!==q.role)continue;
  eligible++;
  const select=q.local===true&&r.localArchive===true?Odds.selectLocal:Odds.describe;
  e.quote=r.quotes?.length&&q.odds?(r.historical?Q.select(e,s,{...q.odds,period}):select(e.x,s,{...q.odds,period})):null;
  if(e.quote)priced++;
  if(q.priced&&!e.quote)continue;
  if(e.measure){
   const [a,b]=e.measure;
   e.value=q.metric==='for'?a:q.metric==='against'?b:a+b;
   if(Number.isFinite(q.cut))e.band=e.value>q.cut?'over':e.value===q.cut?'equal':'under';
  }
  valid.push(e);
 }
 return {all:valid,selected:+q.last?valid.slice(0,+q.last):valid,eligible,priced,missingPeriod};
}
function stats(items){
 const t={n:items.length,w:0,d:0,l:0,points:0,made:0,lost:0,over:0,equal:0,under:0,prices:0,graded:0,W:0,HW:0,P:0,HL:0,L:0};
 let prices=0,extremeMin=Infinity,extremeMax=-Infinity;
 for(const e of items){
  t[e.result]++;
  if(e.measure){
   t.points++;t.made+=e.measure[0];t.lost+=e.measure[1];
   extremeMin=Math.min(extremeMin,e.value);extremeMax=Math.max(extremeMax,e.value);
   if(e.band)t[e.band]++;
  }
  if(e.quote){
   prices+=e.quote.price;t.prices++;
   if(e.quote.grade){t[e.quote.grade]++;t.graded++}
  }
 }
 t.min=t.points?extremeMin:null;t.max=t.points?extremeMax:null;
 t.avg=t.points?t.made/t.points:null;t.conceded=t.points?t.lost/t.points:null;
 t.total=t.points?(t.made+t.lost)/t.points:null;t.price=t.prices?prices/t.prices:null;
 return t;
}
function groups(items,key){
 const bins=new Map();
 for(const e of items){
  const v=key==='opponent'?e.otherId:key==='role'?e.role:at(e.r,key);
  if(!bins.has(v))bins.set(v,[]);
  bins.get(v).push(e);
 }
 return [...bins.entries()].map(([value,list])=>({value,title:key==='opponent'?list[0].other:label(value),list,stats:stats(list)}))
  .sort((a,b)=>key==='year'||key==='season'?b.value.localeCompare(a.value):b.list.length-a.list.length||a.title.localeCompare(b.title));
}
function priceGroups(items,step){
 const listed=items.filter(e=>e.quote);
 if(!listed.length)return [];
 const edges=[1.5,1.75,2,2.25,2.5,3,4,5];
 const map=new Map();
 for(const e of listed){
  const v=e.quote.price,band=step==='line'?String(e.quote.q.line):
    step==='exact'?String(v):step==='role'?e.quote.role:edges.findIndex(i=>v<i);
  if(!map.has(band))map.set(band,[]);
  map.get(band).push(e);
 }
 const title=k=>step==='role'?({fav:'ต่อ',dog:'รอง',even:'ราคาเท่ากัน'})[k]||'ไม่ระบุ':
  step==='exact'||step==='line'?k:k===0?'< 1.50':k<0?'≥ 5.00':edges[k-1].toFixed(2)+' ถึง < '+edges[k].toFixed(2);
 return [...map].map(([k,list])=>({value:title(k),list,stats:stats(list)})).sort((a,b)=>a.stats.price-b.stats.price);
}
function specialties(list,s,period){
 const rate=(name,items,pred)=>[name,items.filter(pred).length,items.length];
 if(['tennis','badminton','tabletennis','volleyball','beachvolleyball'].includes(s)&&period==='ft'){
  const opening=e=>e.r.periods[0][+e.x.flip]>e.r.periods[0][+!e.x.flip];
  const available=list.filter(e=>e.r.periods?.length);
  const name=['badminton','tabletennis'].includes(s)?'เกม':'เซต';
  const win=e=>e.result==='w';
  return [rate('ชนะ'+name+'แรก',available,opening),rate('นำก่อนแล้วชนะ',available.filter(opening),win),
   rate('แพ้'+name+'แรกแล้วกลับมาชนะ',available.filter(e=>!opening(e)),win),
   rate('ชนะโดยไม่เสีย'+name,list,e=>win(e)&&e.sc?.[1]===0)];
 }
 if(s==='chess')return ['white','black'].map(k=>rate('ชนะเมื่อถือ'+label(k),list.filter(e=>e.role===k),e=>e.result==='w'));
 if(fights.includes(s)){
  const wins=list.filter(e=>e.result==='w'&&e.r.method);
  return [rate('ชนะ KO / TKO จากนัดชนะที่ระบุวิธี',wins,e=>/knockout|\bT?KO\b/i.test(e.r.method)),rate('ชนะคะแนนจากนัดชนะที่ระบุวิธี',wins,e=>/decision|\b(?:UD|SD|MD)\b/i.test(e.r.method))];
 }
 if(s==='snooker')return [rate('ชนะโดยไม่เสียเฟรม',list.filter(e=>e.sc),e=>e.sc[1]===0&&e.result==='w'),
  rate('ชนะเกมที่ห่างเฟรมเดียว',list.filter(e=>e.sc&&Math.abs(e.sc[0]-e.sc[1])===1),e=>e.result==='w')];
 return ['home','away'].map(k=>rate('ชนะ'+label(k),list.filter(e=>e.role===k),e=>e.result==='w'));
}
const api={people,teams,sports,profiles,fights,windows,tags,at,distinct,canonical,label,baseRow,attachArchive,build,textMatch,matches,orient,study,stats,groups,priceGroups,specialties};
if(node)module.exports=api;else root.ResearchPlayer=api;
})(globalThis);
