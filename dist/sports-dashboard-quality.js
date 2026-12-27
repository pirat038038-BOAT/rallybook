(()=>{'use strict';
const supported=['football','tennis','basketball','volleyball','badminton','beachvolleyball','futsal','baseball','hockey','americanfootball','snooker','tabletennis','chess','mma','boxing','muaythai','handball','rugby','cricket'];
const supplementary=new Set(['futsal','snooker','chess','mma','boxing','muaythai','handball','rugby','cricket']);
function dailyExtra(doc,id,date){
 if(doc.sport!==id||!Array.isArray(doc.matches))throw Error('กีฬาไม่ตรง');
 const matches=doc.matches.filter(m=>m.date===date).map(m=>{
  const q=(m.quotes||[]).filter(q=>['1x2','ha'].includes(q.market)&&q.prices?.length===(q.market==='1x2'?3:2)&&
    q.prices.every(v=>typeof v==='number'&&Number.isFinite(v)&&v>1)&&q.provider&&q.source&&q.book&&Number.isFinite(Date.parse(q.checkedAt)))
    .sort((a,b)=>Date.parse(b.checkedAt)-Date.parse(a.checkedAt)||Number(a.phase==='open')-Number(b.phase==='open'))[0];
  return {...m,extraVerified:true,gender:({male:'men',female:'women'})[m.gender]||m.gender,
    winner:m.winner==='a'?1:m.winner==='b'?2:m.winner,priceInfo:q||null,prices:q?[q.prices[0],q.prices.at(-1)]:[]};
 });
 if(!matches.length)throw Error('ยังไม่มีข้อมูลวันที่เลือก');
 return {matches,date,sport:id};
}
const core=new Set(supported.slice(0,5)),validDay=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(d+'T00:00:00Z').toISOString().slice(0,10)===d;
function snapshotPath(id,date){return !supported.includes(id)||!validDay(date)?null:supplementary.has(id)?'center-feeds/EX-'+id+'.json.gz':id==='tennis'?'daily/dates/'+date+'.json.gz':(core.has(id)?'sports-daily':'sports-extra')+'/'+id+'/'+date+'.json.gz'}
function priceState(id,m){if(!core.has(id)&&!(supplementary.has(id)&&m.extraVerified))return 'unsupported';const prices=id==='tennis'?m[8]:m.prices;const n=(Array.isArray(prices)?prices.slice(0,2):[]).filter(v=>typeof v==='number'&&Number.isFinite(v)&&v>1).length;if(id!=='tennis'&&n&&(!m.priceInfo||typeof m.priceInfo!=='object'||Array.isArray(m.priceInfo)))return 'unverified';return n===2?'both':n===1?'partial':'none'}
const priceBands=[{max:1.10,label:'1.00 < x ≤ 1.10'},{max:1.15,label:'1.10 < x ≤ 1.15'},{max:1.30,label:'1.15 < x ≤ 1.30'},{max:1.50,label:'1.30 < x ≤ 1.50'},{max:1.60,label:'1.50 < x ≤ 1.60'},{max:1.70,label:'1.60 < x ≤ 1.70'},{max:1.80,label:'1.70 < x ≤ 1.80'},{max:1.90,label:'1.80 < x ≤ 1.90'},{max:2.00,label:'1.90 < x ≤ 2.00'},{max:3.00,label:'2.00 < x ≤ 3.00'},{max:Infinity,label:'x > 3.00'}];
const emptyPriceSide=()=>({bands:priceBands.map(()=>0),valid:0,missing:0,unverified:0,unsupported:0});
const emptyPriceRanges=()=>({a:emptyPriceSide(),b:emptyPriceSide()});
function priceBand(v){return typeof v==='number'&&Number.isFinite(v)&&v>1?priceBands.findIndex(b=>v<=b.max):-1}
function tallyPriceRanges(out,id,m,state=priceState(id,m)){
 const values=id==='tennis'?m[8]:m.prices;
 for(const [i,key] of ['a','b'].entries()){
  const side=out[key],band=priceBand(Array.isArray(values)?values[i]:null);
  if(state==='unsupported')side.unsupported++;
  else if(band<0)side.missing++;
  else if(state==='unverified')side.unverified++;
  else{side.bands[band]++;side.valid++}
 }
}
function mergePriceRanges(items){const out=emptyPriceRanges();for(const item of items){if(!item?.priceRanges)continue;for(const key of ['a','b']){const to=out[key],from=item.priceRanges[key];for(const k of ['valid','missing','unverified','unsupported'])to[k]+=from[k];from.bands.forEach((n,i)=>to.bands[i]+=n)}}return out}
function rangeRows(ranges){return priceBands.map((band,i)=>({label:band.label,a:ranges.a.bands[i],b:ranges.b.bands[i],aPct:ranges.a.valid?100*ranges.a.bands[i]/ranges.a.valid:null,bPct:ranges.b.valid?100*ranges.b.bands[i]/ranges.b.valid:null}))}
function outcome(id,m){
 const tennis=id==='tennis',status=tennis?m[5]:m.status,winner=tennis?m[6]:m.winner;
 if(status!=='completed')return 'notCompleted';
 if(!tennis&&m.sourceConflicts?.length)return 'conflict';
 if(winner===1)return 'a';if(winner===2)return 'b';if(!tennis&&winner==='draw')return 'draw';
 return 'unknown';
}
const emptyResults=()=>({a:0,b:0,draw:0,unknown:0,conflict:0,notCompleted:0});
function resultMetrics(results){
 const confirmed=results.a+results.b+results.draw,completed=confirmed+results.unknown+results.conflict;
 return {confirmed,completed,coverage:completed?100*confirmed/completed:null,aPct:confirmed?100*results.a/confirmed:null,bPct:confirmed?100*results.b/confirmed:null,drawPct:confirmed?100*results.draw/confirmed:null};
}
function summarize(doc,id){
 if(!supported.includes(id)||!Array.isArray(doc?.matches))throw Error('รูปแบบ snapshot ไม่ถูกต้อง');
 const tennis=id==='tennis',states={scheduled:0,live:0,completed:0,other:0},prices={both:0,partial:0,none:0,unverified:0,unsupported:0},gender={men:0,women:0,mixed:0,unknown:0},countries=new Map(),events=new Map(),results=emptyResults(),priceRanges=emptyPriceRanges();
 const ids=new Set(),integrity={missingIds:0,duplicateIds:0};
 const clean=v=>typeof v==='string'&&v.trim()?v.trim():'ไม่ระบุ';
 const bump=(map,key)=>map.set(key,(map.get(key)||0)+1);
 for(const m of doc.matches){if(tennis?(!Array.isArray(m)||m.length<6):(!m||typeof m!=='object'||Array.isArray(m)))throw Error('แถวการแข่งขันไม่ถูกต้อง');
 const mid=tennis?m[0]:m.id;
 if(typeof mid!=='string'||!mid.trim())integrity.missingIds++;else if(ids.has(mid))integrity.duplicateIds++;else ids.add(mid);
 const event=tennis?doc.events?.[m[2]]||{}:m,st=tennis?m[5]:m.status,g=tennis?(m[15]||event.gender):m.gender;
 states[['scheduled','live','completed'].includes(st)?st:'other']++;results[outcome(id,m)]++;const ps=priceState(id,m);prices[ps]++;tallyPriceRanges(priceRanges,id,m,ps);gender[['men','women','mixed'].includes(g)?g:'unknown']++;
 const country=clean(tennis?(event.country||event.hostName):m.country),title=clean(tennis?event.title:m.competition);bump(countries,country);bump(events,JSON.stringify([country,title]));
 }
 const sort=map=>[...map].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
 const eligible=prices.both+prices.partial+prices.none+prices.unverified;
 return {rows:doc.matches.length,integrity,states,prices,gender,results,priceRanges,resultMetrics:resultMetrics(results),eligible,coverage:eligible?100*prices.both/eligible:null,countries:sort(countries),events:sort(events).map(([key,n])=>[JSON.parse(key).join(' · '),n]),eventGroups:sort(events).map(([key,matches])=>{const [country,title]=JSON.parse(key);return {country,title,matches}})};
}
function combine(items){const out={rows:0,eligible:0,results:emptyResults(),prices:{both:0,partial:0,none:0,unverified:0,unsupported:0},states:{scheduled:0,live:0,completed:0,other:0},gender:{men:0,women:0,mixed:0,unknown:0}};for(const m of items){out.rows+=m.rows;out.eligible+=m.eligible;for(const k of ['prices','states','gender','results'])for(const key of Object.keys(out[k]))out[k][key]+=(m[k]?.[key]??0)}return {...out,priceRanges:mergePriceRanges(items),resultMetrics:resultMetrics(out.results),coverage:out.eligible?100*out.prices.both/out.eligible:null}}
// Target gaps use the current stored board as denominator, not a worldwide
// fixture estimate. Count parity is not proof of identical fixture IDs.
function coverageTargets(items,indexRows){
 const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
 const gap=(n,good)=>n>0?Math.max(0,Math.ceil(n*9/10)-good):null;
 return supported.filter(id=>!supplementary.has(id)).map(id=>{
  const item=items.find(x=>x.id===id),m=item?.value,idx=indexRows.find(x=>x.id===id),indexed=count(idx?.matches);
  const rows=count(m?.rows),both=count(m?.prices?.both),completed=count(m?.resultMetrics?.completed),confirmed=count(m?.resultMetrics?.confirmed);
  const missingIds=count(m?.integrity?.missingIds),duplicateIds=count(m?.integrity?.duplicateIds);
  const priceEligible=core.has(id);
  const valid=rows!==null&&both!==null&&both<=rows&&(priceEligible?m.eligible===rows:m.eligible===0&&both===0)&&completed!==null&&completed<=rows&&confirmed!==null&&confirmed<=completed;
  const state=!m?'load_failed':!valid?'invalid_snapshot':indexed===null?'index_unknown':rows!==indexed?'count_mismatch':missingIds!==0||duplicateIds!==0?'identity_issue':rows===0?'empty':'checked';
  const checked=state==='checked',oddsGap=checked&&priceEligible?gap(rows,both):null,resultGap=checked?gap(completed,confirmed):null;
  return {id,indexed,rows,both:priceEligible?both:null,completed,confirmed,missingIds,duplicateIds,state,
    oddsPct:valid&&priceEligible&&rows?100*both/rows:null,resultPct:valid&&completed?100*confirmed/completed:null,
    oddsGap,resultGap,oddsTarget:oddsGap===null?'unknown':oddsGap===0?'met':'below',
    resultTarget:resultGap===null?'unknown':resultGap===0?'met':'below'};
 });
}
function breakdown(items,options={}){
 const {sport='',country='',query='',mode='league'}=options;
 if(!['league','country'].includes(mode))throw Error('invalid breakdown mode');
 const groups=new Map(),q=String(query).trim().toLowerCase();
 for(const item of items){
  if(!item?.value||!supported.includes(item.id)||sport&&item.id!==sport)continue;
  for(const e of item.value.eventGroups||[]){
   if(country&&e.country!==country)continue;
   if(q&&![e.country,e.title,item.id].some(v=>v.toLowerCase().includes(q)))continue;
   const key=JSON.stringify(mode==='country'?[e.country]:[item.id,e.country,e.title]);
   let g=groups.get(key);
   if(!g){g={sport:mode==='country'?'':item.id,country:e.country,title:mode==='country'?'':e.title,matches:0,sports:new Set()};groups.set(key,g)}
   g.matches+=e.matches;g.sports.add(item.id);
  }
 }
 return [...groups.values()].map(g=>({...g,sports:[...g.sports].sort()})).sort((a,b)=>b.matches-a.matches||a.country.localeCompare(b.country)||a.title.localeCompare(b.title)||a.sport.localeCompare(b.sport));
}
async function readSnapshot(id,date){const path=snapshotPath(id,date);if(!path)throw Error('ไม่รองรับกีฬา / วันที่');const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);const bytes=await r.arrayBuffer(),head=new Uint8Array(bytes,0,Math.min(2,bytes.byteLength));const doc=head[0]===31&&head[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes));if(doc.date&&doc.date!==date)throw Error('วันที่ไม่ตรง');if(doc.sport&&doc.sport!==id)throw Error('กีฬาไม่ตรง');return summarize(supplementary.has(id)?dailyExtra(doc,id,date):doc,id)}
const api={supported,dailyExtra,snapshotPath,summarize,combine,breakdown,readSnapshot,outcome,resultMetrics,priceBand,rangeRows,coverageTargets};if(typeof module!=='undefined'&&module.exports)module.exports=api;else window.RallybookDashboardQuality=api;
})();