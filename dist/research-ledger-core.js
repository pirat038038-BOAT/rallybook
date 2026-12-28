// One event, many source records, time series and score segments. No network or storage.
(function(root){
'use strict';
const node=typeof module!=='undefined'&&module.exports;
const U=node?require('./research-import-universal'):root.ResearchImportUniversal;
const A=node?require('./research-archive'):root.ResearchArchive;
const C=node?require('./research-deep-core'):root.ResearchDeep;
const M=node?require('./research-markets'):root.ResearchMarkets;
const P=node?require('./research-player-core'):root.ResearchPlayer;
const E=node?require('./research-player-extra'):root.ResearchPlayerExtra;
const identity=['sport','id','source'];
const required={
 result:[...identity,'date','league','a','b','scoreA','scoreB','outcome'],
 period:[...identity,'segment','scoreA','scoreB'],
 odds:[...identity,'book','market','period','unit','line','phase','at','prices']
};
const fields={
 result:[...required.result,'sourceId','startAt','aId','bId','home','season','round','country','gender','discipline','surface','level','method','category'],
 period:required.period,odds:required.odds
};
const labels={'1x2':['A','X','B'],ml:['A','B'],ah:['A','B'],ou:['Over','Under'],dc:['1X','12','X2']};
const archive={open:'archiveOpen',snapshot:'archiveSnapshot',close:'archiveClose'};
const half=['football','futsal','rugby','handball'];
const wholeOnly=[...P.fights,'chess','cricket'];
const key=(...args)=>JSON.stringify(args);
const bucket=(map,k,v)=>{if(!map.has(k))map.set(k,[]);map.get(k).push(v)};
const clean=x=>x.normalize('NFC').toLowerCase().trim();
const num=x=>/^[+-]?\d+(\.\d+)?$/.test(x)?Number(x):NaN;
function time(x){
 if(!/^\d{4}-\d\d-\d\dT(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.test(x)||!C.validDay(x.slice(0,10)))return NaN;
 return Date.parse(x);
}
function periodOK(s,p){
 if(p==='ft')return true;
 if(wholeOnly.includes(s))return false;
 if(['h1','h2'].includes(p))return half.includes(s)||['basketball','americanfootball'].includes(s);
 if(['f5','l4'].includes(p))return s==='baseball';
 return !half.includes(s)&&/^p([1-9]|[1-4]\d|50)$/.test(p);
}
function validUnit(s,m,p,u){
 if(!['ah','ou'].includes(m)||!C.sets(s))return !u;
 if(p!=='ft')return u===(s==='tennis'?'GAMES':'POINTS');
 if(s==='tennis')return ['SETS','GAMES'].includes(u);
 return ['POINTS',['badminton','tabletennis'].includes(s)?'GAMES':'SETS'].includes(u);
}
function getQuote(x,r,s){
 const {book,market,period,phase}=x,unit=x.unit||null,line=x.line===''?null:num(x.line);
 if(!book||!Object.hasOwn(labels,market)||!periodOK(s,period)||!Object.hasOwn(archive,phase))throw Error('ตรวจเจ้ามือ ตลาด ช่วงแข่งขัน และประเภทราคา');
 if(!validUnit(s,market,period,unit))throw Error('หน่วยราคาไม่ตรงกับกีฬา ตลาด หรือช่วง');
 const values=x.prices.split('|');
 if(values.some(z=>!/^\d+(\.\d+)?$/.test(z)))throw Error('ใช้ราคาทศนิยมครบทุกฝั่ง คั่นด้วย |');
 const prices=values.map(Number);
 const q={book,market,period,phase:archive[phase],unit,line,prices,at:null};
 if(!A.validQuote(q))throw Error('ราคาไม่ครบทุกฝั่ง ราคาอยู่นอกช่วง หรือเส้นไม่ถูกต้อง');
 if(x.at){
  if(!r.start||!(time(x.at)<time(r.start)))throw Error('เวลาเก็บราคาต้องเป็น ISO พร้อมเขตเวลาและก่อนเริ่มแข่ง');
  q.phase=phase;q.at=x.at;
 }
 return q;
}
function build(s,files,decisions=new Map()){
 if(!P.sports.includes(s))throw Error('ไม่รู้จักรหัสกีฬา');
 const results=new Map(),pending=[],bad=[],reviews=[],raw=[];
 let hasResults=false;
 function remove(t,reason){
  if(!t.reason){t.reason=reason;bad.push(t)}
 }
 files.forEach((file,i)=>{
  const type=Object.keys(fields).find(k=>required[k].every(x=>file.headers.includes(x))&&file.headers.every(x=>fields[k].includes(x)));
  if(!type)throw Error('ไฟล์ '+(i+1)+' ใช้หัวคอลัมน์ไม่ตรงแม่แบบผล สกอร์ หรือราคา');
  if(type==='result')hasResults=true;
  file.rows.forEach((x,j)=>{
   const t={file:file.name||String(i+1),line:j+2,row:x,ref:(i+1)+'/'+(j+2),type};
   raw.push(t);
   if(x.sport!==s||!x.id||!x.source||Object.entries(x).some(([k,v])=>v.length>480||/[<>\u0000-\u001f]/.test(v)||k!=='line'&&/^[=+@-]/.test(v)))return remove(t,'ตรวจชนิดกีฬา รหัสกลาง ชื่อแหล่ง และข้อความที่ไม่ปลอดภัย');
   if(type!=='result'){pending.push(t);return}
   const r=U.convert(x,s);
   if(!r)return remove(t,'คู่แข่งขัน วันที่ หรือผลจบไม่ถูกต้อง');
   if(x.startAt&&(!Number.isFinite(time(x.startAt))||time(x.startAt)>Date.now()||x.date!==x.startAt.slice(0,10)))
    return remove(t,'เวลาเริ่มต้องมีเขตเวลา ตรงวันแข่ง และไม่อยู่ในอนาคต');
   r.start=x.startAt||'';r.provider=x.source;r.time=r.start.slice(11,16);r.home=r.home||'unknown';r.quotes=[];
   if(!r.outcome)r.outcome=r.score[0]===r.score[1]?'d':r.score[0]>r.score[1]?'w':'l';
   t.r=r;bucket(results,x.id,t);
  });
 });
 if(!hasResults)throw Error('เลือกไฟล์ผลจบด้วยทุกครั้ง');
 // Different canonical IDs cannot silently claim the same source event.
 const aliases=new Map();
 for(const ts of results.values())for(const t of ts)if(t.row.sourceId)bucket(aliases,key(t.row.source,t.row.sourceId),t);
 for(const ts of aliases.values())if(new Set(ts.map(t=>t.row.id)).size>1)for(const t of ts)remove(t,'รหัสต้นทางเดียวผูกกับหลายนัด ตรวจ id และ sourceId');
 function resolve(code,why,ts,value){
  const alternatives=new Map();
  for(const t of ts)if(!t.reason)bucket(alternatives,value(t),t);
  if(!alternatives.size)return [];
  if(alternatives.size===1)return [...alternatives.values()][0];
  const options=[...alternatives.values()],selected=decisions.get(code);
  const chosen=options.find(group=>group[0].ref===selected);
  reviews.push({code,why,options:options.map(a=>a[0]),choice:chosen?.[0].ref||''});
  for(const group of options)if(group!==chosen)for(const t of group)remove(t,chosen?'ไม่ตรงแถวที่ยืนยัน':why);
  return chosen||[];
 }
 const events=new Map(),pairs=new Map();
 for(const [id,ts] of results){
  const picks=resolve(key('match',id),'ผลจบหรือรายละเอียดนัดขัดแย้ง',ts,({r})=>
   key(r.ak,r.bk,r.score,r.outcome,r.start?time(r.start):null,r.home,r.date,clean(r.league),r.country,r.round,r.season,r.method,r.surface,r.level,r.category));
  if(!picks.length)continue;
  const accepted=[],seen=new Set();
  for(const t of picks){
   if(seen.has(t.row.source)){remove(t,'ผลซ้ำในแหล่งเดียวกัน');continue}
   seen.add(t.row.source);accepted.push(t);
  }
  const entry={r:accepted[0].r,evidence:accepted,segments:[],submitted:new Set(ts.map(t=>t.row.source)),sources:seen};
  const r=entry.r;
  events.set(id,entry);
  bucket(pairs,key(r.date,clean(r.league),r.round,[r.ak,r.bk].sort()),entry);
 }
 // Doubleheaders with two distinct start times are separate. If uncertain, ask.
 for(const [code,entries] of pairs){
  if(entries.length<2)continue;
  const starts=new Set(entries.map(e=>time(e.r.start)));
  if(!starts.has(NaN)&&starts.size===entries.length)continue;
  const k=key('duplicate',code),choice=decisions.get(k);
  const options=entries.map(e=>e.evidence[0]);
  const selected=choice==='both'||options.some(t=>t.ref===choice)?choice:'';
  reviews.push({code:k,why:'อาจเป็นนัดเดียวกันแต่รหัสต่างกัน',options,choice:selected,allowBoth:true});
  if(selected==='both')continue;
  for(const {r,evidence} of entries)if(evidence[0].ref!==selected){
   events.delete(r.id);
   for(const t of evidence)remove(t,selected?'ตัดรายการซ้ำตามที่ยืนยัน':'รอตรวจคู่ซ้ำในวันเดียวกัน');
  }
 }
 const scores=new Map(),slots=new Map(),groups=new Map();
 for(const t of pending){
  const x=t.row,id=x.id,e=events.get(id);
  if(!e){remove(t,'ไม่มีผลจบที่ผ่านการตรวจสำหรับรหัสนี้');continue}
  if(e.submitted.has(x.source)&&!e.sources.has(x.source)){
   remove(t,'ผลจบของแหล่งนี้ไม่ได้รับเลือก');continue
  }
  if(t.type==='period'){
   if(wholeOnly.includes(s)||!/^(?:[1-9]|[1-4]\d|50)$/.test(x.segment)||![x.scoreA,x.scoreB].every(v=>/^\d{1,5}$/.test(v)&&Number(v)<=10000)){
    remove(t,'ตรวจลำดับช่วง หน่วยคะแนน หรือกีฬาที่รองรับ');continue
   }
   t.sc=[Number(x.scoreA),Number(x.scoreB)];
   bucket(scores,key(id,x.segment),t);
  }else{
   try{t.q=getQuote(x,e.r,s)}catch(err){remove(t,err.message);continue}
   const q=t.q;
   t.series=key(id,x.source,q.book,q.market,q.period,q.line,q.unit,!!q.at);
   bucket(slots,key(t.series,x.phase,x.phase==='snapshot'&&q.at?time(q.at):null),t);
  }
 }
 for(const [code,ts] of scores){
  const selected=resolve(key('period',code),'คะแนนรายช่วงต่างกัน',ts,t=>JSON.stringify(t.sc));
  if(selected.length){
   const sources=new Set();
   for(const t of selected){
    if(sources.has(t.row.source))remove(t,'คะแนนช่วงซ้ำ');
    else sources.add(t.row.source);
   }
   events.get(selected[0].row.id).segments.push(selected.filter(t=>!t.reason));
  }
 }
 for(const {r,segments} of events.values())if(segments.length){
  segments.sort((a,b)=>Number(a[0].row.segment)-Number(b[0].row.segment));
  r.periods=segments.map(list=>list[0].sc);
  if(segments.some((list,i)=>Number(list[0].row.segment)!==i+1)||!A.validPeriods(s,r).length){
   for(const t of segments.flat())remove(t,'ช่วงไม่ครบหรือคะแนนรวมไม่ตรงผลจบ');
   r.periods=[];segments.length=0;
  }
 }
 for(const [code,ts] of slots){
  const selected=resolve(key('quote',code),'ราคาในตำแหน่งเดียวกันขัดแย้ง',ts,t=>key(t.q.at?time(t.q.at):null,t.q.prices));
  if(!selected.length)continue;
  for(const t of selected.slice(1))remove(t,'ราคาซ้ำ');
  bucket(groups,selected[0].series,selected[0]);
 }
 const series=[];
 for(const ts of groups.values()){
  const first=ts[0],q=first.q,r=events.get(first.row.id).r;
  const open=ts.find(t=>t.row.phase==='open'),close=ts.find(t=>t.row.phase==='close');
  if(q.at){
   ts.sort((a,b)=>time(a.q.at)-time(b.q.at));
   if((open&&ts[0]!==open)||(close&&ts.at(-1)!==close)||ts.some((t,i)=>i&&time(t.q.at)<=time(ts[i-1].q.at))){
    for(const t of ts)remove(t,'เวลาราคาเปิด ระหว่างทาง และปิด ไม่เรียงตามลำดับ');continue
   }
  }else ts.sort((a,b)=>Object.keys(archive).indexOf(a.row.phase)-Object.keys(archive).indexOf(b.row.phase));
  series.push({r,source:first.row.source,q,open:open?.q,close:close?.q,
   samples:ts.map(t=>t.q),verified:!!q.at,paired:!!(open&&close)});
 }
 const rows=[...events.values()].sort((a,b)=>b.r.date.localeCompare(a.r.date));
 return {sport:s,rows,series,raw,bad,reviews,accepted:raw.length-bad.length};
}


function score(s,r,period,unit=null){
 if(half.includes(s)&&period!=='ft')return r.periods[period==='h1'?0:1]||null;
 if(wholeOnly.includes(s))return null;
 if(s==='snooker'&&period!=='ft')return r.periods[Number(period.slice(1))-1]||null;
 return C.score(r,s,period,unit)||null;
}
function result(s,r,period='ft'){
 if(period==='ft')return r.outcome;
 const pair=score(s,r,period);
 if(!pair)return null;
 return pair[0]===pair[1]?'d':pair[0]>pair[1]?'w':'l';
}
function grade(s,r,q,i){
 if(!Number.isInteger(i)||i<0||i>=labels[q.market].length)return null;
 if(['ah','ou'].includes(q.market))return M.grade(q.market,i,score(s,r,q.period,q.unit),q.line);
 const w=result(s,r,q.period);
 if(!w)return null;
 return M.grade(q.market,i,({w:[1,0],l:[0,1],d:[0,0]})[w]);
}
function study(data,f={}){
 const keep=r=>(!f.from||r.date>=f.from)&&(!f.to||r.date<=f.to)&&(!f.league||r.league===f.league)&&(!f.home||r.home===f.home)&&
   (!f.search||[r.a,r.b,r.id].some(v=>clean(v).includes(clean(f.search))));
 const list=[],ids=new Set(),paired=new Set();
 const within=(n,lo,hi)=>(lo==null||Number.isFinite(n)&&n>=lo)&&(hi==null||Number.isFinite(n)&&n<=hi);
 for(const item of data.series){
  const {q,source,r}=item,i=f.pick??0;
  if(!keep(r)||f.source&&source!==f.source||f.book&&q.book!==f.book||f.market&&f.market!==q.market||
    f.period&&f.period!==q.period||f.unit&&f.unit!==q.unit||!within(q.line,f.lineMin,f.lineMax)||
    f.verified&&!item.verified||f.paired&&!item.paired)continue;
  const sample=f.phase==='open'?item.open:f.phase==='close'?item.close:
    f.phase==='snapshot'?item.samples.filter(o=>['snapshot','archiveSnapshot'].includes(o.phase)).at(-1):item.samples.at(-1);
  const price=sample?.prices[i];
  if(price==null||!within(price,f.min,f.max))continue;
  const diff=item.paired?+(item.close.prices[i]-item.open.prices[i]).toFixed(8):null;
  list.push({item,i,sample,price,diff,grade:grade(data.sport,r,q,i),result:result(data.sport,r,q.period)});
  ids.add(r.id);
  if(item.paired)paired.add(r.id);
 }
 const grades={W:0,HW:0,P:0,HL:0,L:0};
 let graded=0,moved=0,up=0,equal=0,down=0,total=0;
 const outcomes=new Map();
 for(const v of list){
  if(v.grade){grades[v.grade]++;graded++}
  if(v.diff!==null){
   moved++;total+=v.diff;
   if(v.diff>0)up++;else if(v.diff<0)down++;else equal++;
  }
  if(v.result)outcomes.set(key(v.item.r.id,v.item.q.period),v.result);
 }
 const results={w:0,d:0,l:0};
 for(const v of outcomes.values())results[v]++;
 return {list,unique:ids.size,paired:paired.size,moved,up,equal,down,avg:moved?total/moved:null,grades,graded,
  results,known:outcomes.size,events:data.rows.filter(e=>keep(e.r))};
}
function csv(header,rows){
 const safe=x=>{
  const v=String(x??'');
  const cell=typeof x==='string'&&/^\s*[=+@-]/.test(v)&&!/^[+-]\d+(\.\d+)?$/.test(v)?"'"+v:v;
  return '"'+cell.replaceAll('"','""')+'"';
 };
 return '\ufeff'+[header,...rows].map(r=>r.map(safe).join(',')).join('\r\n')+'\r\n';
}
// Retain the provider and up to 30 eligible events in an optional public preview.
// Real prices tagged as archive observations never acquire timestamps here.
function samplePath(s){
 if(!P.sports.includes(s))throw Error('ไม่พบกีฬา');
 if(E.sports.includes(s))return 'center-feeds/EX-'+s+'.json.gz';
 const selection=s==='football'?'deep':['volleyball','badminton','tabletennis','tennis'].includes(s)?'consensus':'extended';
 return 'research-data/'+selection+'-'+s+'.json.gz';
}
function preview(raw,s){
 const source=E.sports.includes(s)?A.enrich(E.adapt(raw,s),raw):s==='football'?C.normalize(raw,s):A.normalize(raw,s);
 const candidates=source.rows.slice().sort((a,b)=>rank(b)-rank(a));
 function rank(r){
  if(r.quotes.some(q=>q.phase==='open'||q.phase==='archiveOpen'))return 3;
  return r.quotes.length?2:r.periods.length?1:0;
 }
 const groups={result:[],period:[],odds:[]};
 const row=(type,obj)=>groups[type].push(Object.fromEntries(fields[type].map(k=>[k,String(obj[k]??'')])));
 for(const r of candidates.slice(0,30)){
  const common={sport:s,id:r.id,source:r.provider};
  const startAt=r.start&&Number.isFinite(time(r.start))?r.start:'';
  row('result',{...r,...common,sourceId:r.id,date:startAt?startAt.slice(0,10):r.date,startAt,
   scoreA:r.score?.[0],scoreB:r.score?.[1],aId:r.ak,bId:r.bk,outcome:({w:'A',l:'B',d:'D'})[r.outcome]||''});
  r.periods.forEach(([scoreA,scoreB],i)=>row('period',{...common,scoreA,scoreB,segment:i+1}));
  for(const q of r.quotes){
   const phase=({archiveOpen:'open',archiveClose:'close',archiveSnapshot:'snapshot'})[q.phase]||q.phase;
   row('odds',{...common,...q,source:q.provider||r.provider,phase,prices:q.prices.join('|')});
  }
 }
 const files=Object.entries(groups).filter(([,rows])=>rows.length).map(([type,rows])=>({headers:fields[type],rows,name:type+'.csv'}));
 files.sources=source.sources;
 files.generatedAt=source.generatedAt;
 return files;
}
const api={fields,labels,build,score,grade,result,study,csv,preview,samplePath};
if(node)module.exports=api;
else root.ResearchLedger=api;
})(globalThis);
