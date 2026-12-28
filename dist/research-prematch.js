// Profile evidence is separate from results. A missing supplement never drops a match.
(function(root){
'use strict';
const leagueProviders=new Set(['OpenFootball','OpenLigaDB','Football-Data.co.uk · ไฟล์ในเครื่อง']);
const venue={I:'indoor',O:'outdoor'};
const tables=new WeakMap();
const dateDay=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
const positive=x=>Number.isSafeInteger(x)&&x>0&&x<100000;
const named=(m,key)=>m&&Object.hasOwn(m,key)?m[key]:null;
function prepare(raw,pack){
 if(raw?.schema!==1||raw.pack!==pack)throw Error('รุ่นข้อมูลอันดับไม่ตรงกับคลัง');
 if(pack==='main'){
  for(const tour of ['men','women']){
   const t=raw.tours?.[tour];
   if(!t?.ranks||!t.hands||!Array.isArray(t.dates)||!t.dates.length||
     !t.dates.every((d,i)=>dateDay(d)&&(!i||d>t.dates[i-1])))throw Error('ปฏิทินอันดับไม่ถูกต้อง');
  }
  return raw;
 }
 if(pack!=='extended'||!Array.isArray(raw.people)||!Array.isArray(raw.records)||raw.records.length>210000)
  throw Error('ไม่พบรายการอันดับที่ยืนยันได้');
 const byId=new Map();
 for(const row of raw.records){
  if(!Array.isArray(row)||![7,12].includes(row.length)||typeof row[0]!=='string'||byId.has(row[0])||
    !Number.isInteger(row[2])||!Number.isInteger(row[3])||!raw.people[row[2]]||!raw.people[row[3]]||row[2]===row[3])
   throw Error('รหัสการแข่งขันไม่ชัดเจน');
  byId.set(row[0],row);
 }
 return {pack,people:raw.people,byId};
}
async function load(sport,pack='main',signal){
 if(sport!=='tennis'||!['main','extended'].includes(pack))return null;
 const controller=new AbortController(),stop=()=>controller.abort();
 if(signal?.aborted)return null;
 signal?.addEventListener?.('abort',stop,{once:true});
 const timer=setTimeout(stop,12500);
 try{
  const res=await fetch('/api/data/research-prematch-'+(pack==='main'?'main':'tennis')+'.json.gz?v=1',
    {signal:controller.signal,cache:'no-cache'});
  if(!res.ok)return null;
  const bytes=new Uint8Array(await res.arrayBuffer());
  const stream=bytes[0]===31&&bytes[1]===139?new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')):bytes;
  const raw=await new Response(stream).json();
  return controller.signal.aborted?null:prepare(raw,pack);
 }catch{return null}
 finally{clearTimeout(timer);signal?.removeEventListener?.('abort',stop)}
}
function matchRanks(result,a,b,flip){
 if(positive(a))result[flip?'oppRank':'rank']=a;
 if(positive(b))result[flip?'rank':'oppRank']=b;
}
function tennisMain(doc,r,flip){
 const group=doc.tours[r.gender];
 if(!group||r.provider!=='Rallybook tennis snapshot'||!dateDay(r.date))return {};
 const start=Date.parse(r.start);
 // The weekly file supplies date precision only. Exclude publications on match day,
 // even if the page claims an earlier local kick-off hour or the date crosses UTC midnight.
 const cutoff=Number.isFinite(start)?Math.min(start,Date.parse(r.date)):Date.parse(r.date);
 const day=new Date(cutoff).toISOString().slice(0,10);
 const idx=group.dates.findLastIndex(d=>d<day);
 const out={};
 if(idx>=0&&Date.parse(day)-Date.parse(group.dates[idx])<=21*86400000){
  const ranks=[r.ak,r.bk].map(k=>named(group.ranks,k)?.[idx]);
  matchRanks(out,ranks[0],ranks[1],flip);
  if(out.rank||out.oppRank)out.rankDate=group.dates[idx];
 }
 for(const [key,attr] of [[r.ak,flip?'oppHand':'hand'],[r.bk,flip?'hand':'oppHand']]){
  const hand=named(group.hands,key);
  if(['left','right','both'].includes(hand))out[attr]=hand;
 }
 const info=named(doc.venues,r.id);
 if(info?.[0]===r.date&&info[1]===r.ak&&info[2]===r.bk&&named(venue,info[3]))out.indoor=venue[info[3]];
 if(out.oppRank)out.origin='weekly';
 if(Object.keys(out).length)out.originLabel='TennisExplorer'+(out.rankDate?' · อันดับเดี่ยวก่อนวันแข่ง '+out.rankDate:'')+
   (out.hand||out.oppHand?' · มือถนัดตามโปรไฟล์':'');
 return out;
}
function serve(out,row,opponent){
 if(!Array.isArray(row)||row.length!==9||!row.slice(0,6).every(n=>Number.isSafeInteger(n)&&n>=0))return;
 const [a,d,s,i,f,b,g,v,t]=row;
 if(!s||i>s||f>i||b+d>s-i||a>f+b)return;
 if(opponent)Object.assign(out,{returnPoints:s,returnWon:s-f-b});
 else Object.assign(out,{aces:a,doubleFaults:d,servicePoints:s,firstServeIn:i,firstServeWon:f,secondServeWon:b});
 if(!positive(g)||![v,t].every(n=>Number.isSafeInteger(n)&&n>=0)||v>t||t-v>g||t>s)return;
 if(opponent)Object.assign(out,{returnGames:g,breaks:t-v,breakPoints:t,breaksConverted:t-v});
 else Object.assign(out,{serviceGames:g,holds:g-t+v,breakPointsSaved:v,breakPointsFaced:t});
}
function tennisExtended(doc,r,flip){
 const row=doc.byId.get(r.id);
 if(!row||row[1]!==r.date||doc.people[row[2]]!==r.ak||doc.people[row[3]]!==r.bk)return {};
 const cito=row.length===12;
 const provider=cito?'Cito API · TennisDataset.com':r.gender==='men'?'dissfya · ATP':'dissfya · WTA';
 if(r.provider!==provider)return {};
 const out={};
 matchRanks(out,row[4],row[5],flip);
 if(named(venue,row[6]))out.indoor=venue[row[6]];
 if(cito){
  if(positive(row[7])&&row[7]<=1440)out.minutes=row[7];
  for(const [key,val] of [['elo',row[flip?9:8]],['oppElo',row[flip?8:9]]]){
   if(Number.isFinite(val)&&val>0&&val<5000)out[key]=val;
  }
  serve(out,row[flip?11:10],false);
  serve(out,row[flip?10:11],true);
 }
 if(out.oppRank)out.origin='source';
 if(Object.keys(out).length)out.originLabel=provider+' · อันดับตามไฟล์การแข่งขัน ไม่ระบุวันประกาศ'+
   (cito?' · CC BY 4.0 · สถิติเสิร์ฟและเวลาที่แข่งทราบหลังจบ':' · CC0');
 return out;
}
// Orders are estimates from the imported results. Group by exact provider, league and
// season. The first result for a club must never receive a rank solely from its presence.
function leagueOrder(bank){
 const byLeague=new Map(),orders=new Map();
 for(const r of bank.rows){
  if(r.provider!==bank.name||r.kind!=='league'||!r.league||!r.season||!dateDay(r.date)||
    !Array.isArray(r.score)||r.score.length!==2||!r.score.every(n=>Number.isSafeInteger(n)&&n>=0)||
    !r.ak||!r.bk||r.ak===r.bk)continue;
  const key=JSON.stringify([r.league,r.season,r.country,r.gender,r.discipline]);
  if(!byLeague.has(key))byLeague.set(key,new Map());
  const days=byLeague.get(key);
  if(!days.has(r.date))days.set(r.date,[]);
  days.get(r.date).push(r);
 }
 for(const days of byLeague.values()){
  const standings=new Map();
  const compare=(a,b)=>b.points-a.points||b.diff-a.diff||b.goals-a.goals;
  function record(id,goals,against){
   const t=standings.get(id)||{id,points:0,diff:0,goals:0};
   t.points+=goals>against?3:goals===against?1:0;
   t.diff+=goals-against;t.goals+=goals;
   standings.set(id,t);
  }
  let through='';
  for(const day of [...days.keys()].sort()){
   const order=[...standings.values()].sort(compare),rank=new Map();
   let place=0;
   order.forEach((t,i)=>{if(i===0||compare(t,order[i-1]))place=i+1;rank.set(t.id,place)});
   const batch=days.get(day),playing=new Set();
   for(const game of batch){
    if(through)orders.set(game,[rank.get(game.ak),rank.get(game.bk),through,order.length]);
    if(playing.has(game.ak)||playing.has(game.bk))continue;
    playing.add(game.ak);playing.add(game.bk);
   }
   // Ambiguous double entries can distort every later day. Suppress those league
   // estimates from the affected date onward rather than count either record twice.
   if(playing.size!==2*batch.length)break;
   for(const game of batch){
    const [x,y]=game.score;
    record(game.ak,x,y);record(game.bk,y,x);
   }
   through=day;
  }
 }
 return orders;
}
function rankLookup(doc,e,sport,bank){
 const r=e?.r,flip=e?.x?.flip;
 if(!r||typeof flip!=='boolean')return {};
 if(sport==='football'&&(leagueProviders.has(bank?.name)||/^(VigArchive · |Club Football · |OpenFootball · หลายฤดูกาล)/.test(bank?.name))&&Array.isArray(bank.rows)){
  if(!tables.has(bank))tables.set(bank,leagueOrder(bank));
  const ranks=tables.get(bank).get(r);
  if(!ranks||(!ranks[0]&&!ranks[1]))return {};
  const result={rankDate:ranks[2],estimated:true,rankTeams:ranks[3],
   originLabel:'อันดับประมาณการจาก '+bank.name+' · '+ranks[3]+' ทีมที่มีผลถึง '+ranks[2]+' · แต้ม ผลต่าง ประตูได้'};
  matchRanks(result,ranks[0],ranks[1],flip);
  if(result.oppRank)result.origin='estimated';
  return result;
 }
 if(r.localArchive||bank?.local)return {};
 if(sport==='chess'&&(['TWIC','FIDE','Lichess','Lichess · Broadcast Dec 2024'].includes(r.provider)||/^Lichess · /.test(r.provider))&&Array.isArray(r.stats?.Elo)&&
   r.stats.Elo.length===2&&r.stats.Elo.every(v=>positive(v)&&v<=4000))
  return {elo:r.stats.Elo[flip?1:0],oppElo:r.stats.Elo[flip?0:1],originLabel:r.provider+' · Elo ที่ระบุในเกม'};
 if(sport!=='tennis'||r.discipline!=='singles'||!['men','women'].includes(r.gender)||!doc)return {};
 return doc.pack==='main'?tennisMain(doc,r,flip):doc.pack==='extended'?tennisExtended(doc,r,flip):{};
}
// Only verified, published fields can enter a profile. Leave the original actor orientation intact.
function lookup(doc,e,sport,bank){
 const base=rankLookup(doc,e,sport,bank);
 if(!e?.r||typeof e?.x?.flip!=='boolean'||bank?.local)return base;
 const {r}=e,i=+e.x.flip;
 if(!r.historical||!r.stats&&!r.profileStats)return base;
 const values={...r.profileStats?.[i]};
 const map={football:{shots:'Shots',onTarget:'Target'},basketball:{possessions:'possessions'},
  baseball:{outs:'outs',earnedRuns:'earnedRuns'},hockey:{powerGoals:'powerGoals'},
  americanfootball:{redZoneTrips:'redZoneTrips',redZoneTD:'redZoneTD'},
  chess:{moves:'Moves'},cricket:{deathRuns:'deathRuns',deathWickets:'deathWickets',deathBalls:'deathBalls'}};
 for(const [field,key] of Object.entries(map[sport]||{})){
  const value=r.stats?.[key]?.[i];
  if(Number.isFinite(value)&&value>=0)values[field]=value
 }
 if(sport==='basketball'&&Number.isFinite(r.stats?.possessions?.[1-i]))values.oppPossessions=r.stats.possessions[1-i];
 if(sport==='chess'&&r.stats?.Moves&&r.detail)values.opening=r.detail;
 if(values.oppRank&&!values.origin)values.origin='source';
 return Object.keys(values).length?{originLabel:r.provider,...values,...base}:base
}
const api={load,lookup,prepare};
if(typeof module!=='undefined'&&module.exports)module.exports=api;
else root.ResearchPrematch=api;
})(globalThis);
