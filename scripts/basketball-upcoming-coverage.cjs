'use strict';
// Retained native observations only; no network requests or inferred fixtures.
const A=require('../dist/basketball-center.js');
const shift=(d,n)=>new Date(Date.parse(d+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
const bangkok=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'});
const clock=new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Bangkok',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
function buildUpcoming(master,archiveDates,read,now=Date.now()){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||master.leagues.some(l=>!l||typeof l.id!=='string'||!l.id.trim())||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length||!Number.isFinite(now))throw Error('invalid upcoming scope');
 const today=bangkok.format(new Date(now)),days=Array.from({length:30},(_,i)=>shift(today,i));
 const results=master.leagues.map(l=>({id:l.id,name:l.name,region:l.region,country:l.country,gender:l.gender,binding:A.sourceScope(l),days:[]}));
 const sourceDays={},occurrences=new Map(),candidates=[];
 for(const kind of ['canonical','api']){
  const manifest=new Set((archiveDates[kind]||[]).filter(A.dateOk));
  const subset=results.filter(l=>l.binding&&(l.binding.provider==='API-Basketball')===(kind==='api'));
  sourceDays[kind]=[];
  for(const date of days){
   const item={date,status:'missing_file',checkedAt:null};sourceDays[kind].push(item);
   if(!manifest.has(date))continue;
   try{
    const board=read(kind,date);
    if(board?.sport!=='basketball'||board.date!==date||!Array.isArray(board.matches)||board.matches.some(r=>!r||typeof r!=='object')||kind==='api'&&(board.provider!=='API-Basketball'||board.source!=='https://api-sports.io/sports/basketball'||board.sourceOnly!==true||!Number.isFinite(Date.parse(board.checkedAt))||Date.parse(board.checkedAt)>now))throw Error('invalid board');
    item.status='valid_board';const stamp=kind==='api'?board.checkedAt:board.attemptedAt;
    if(Number.isFinite(Date.parse(stamp))&&Date.parse(stamp)<=now)item.checkedAt=stamp;
    for(const r of board.matches)if(typeof r.id==='string'&&r.id){const key=kind+'|'+r.id;occurrences.set(key,(occurrences.get(key)||0)+1);}
    for(const l of subset)for(const r of A.leagueRows(board,master.leagues.find(x=>x.id===l.id),date))if(r.status==='scheduled'&&Date.parse(r.start)>now)candidates.push({l,date,r,key:kind+'|'+r.id});
   }catch{item.status='unreadable_or_invalid';item.checkedAt=null;}
  }
 }
 const scopes=new Map();for(const c of candidates)scopes.set(c.key,(scopes.get(c.key)||0)+1);
 let duplicateCandidatesExcluded=0;
 for(const c of candidates){
  if(occurrences.get(c.key)!==1||scopes.get(c.key)!==1){duplicateCandidatesExcluded++;continue;}
  let day=c.l.days.find(d=>d.date===c.date);
  if(!day){day={date:c.date,count:0,first:null,last:null};c.l.days.push(day);}
  const t=clock.format(new Date(c.r.start));day.count++;if(day.first===null||t<day.first)day.first=t;if(day.last===null||t>day.last)day.last=t;
 }
 for(const l of results)l.days.sort((a,b)=>a.date.localeCompare(b.date));
 return {schema:1,sport:'basketball',basis:'retained_native_upcoming_observations_not_fixture_inventory',checkedAt:new Date(now).toISOString(),today,days,sourceDays,leagues:results,duplicateCandidatesExcluded,crossProviderDeduplication:false};
}
function selfTest(assert){
 const now=Date.parse('2026-12-14T05:00:00Z'),day='2026-12-14',next='2026-12-15',source='https://api-sports.io/sports/basketball';
 const league={id:'BB0001',gender:'women',binding:{provider:'API-Basketball',leagueId:'360',sourceCountry:'Europe',sourceNames:['EuroCup Women'],competitionType:'cup'}};
 const master={sport:'basketball',leagues:[league,...Array.from({length:118},(_,i)=>({id:'X'+i}))]};
 const row={id:'api-basketball-1',sourceMatchId:'1',provider:'API-Basketball',source,leagueId:'360',country:'Europe',competition:'EuroCup Women',competitionType:'cup',season:'2026-2027',aId:1,bId:2,a:'A',b:'B',date:day,start:day+'T19:00:00+07:00',status:'scheduled'};
 const board={sport:'basketball',date:day,provider:'API-Basketball',source,sourceOnly:true,checkedAt:day+'T04:00:00Z',matches:[row,{...row,id:'api-basketball-2',sourceMatchId:'2',start:day+'T21:00:00+07:00'},{...row,id:'api-basketball-3',sourceMatchId:'3',start:day+'T11:00:00+07:00'}]};
 const make=docs=>buildUpcoming(master,{canonical:[],api:Object.keys(docs)},(k,d)=>docs[d],now);
 const smaller=buildUpcoming({sport:'basketball',leagues:[league]},{canonical:[],api:[day]},(k,d)=>board,now);
 assert.equal(smaller.leagues.length,1);assert.equal(smaller.leagues[0].days[0].count,2);
 assert.throws(()=>buildUpcoming({sport:'basketball',leagues:[league,league]},{},()=>null,now),/invalid upcoming scope/);
 const r=make({[day]:board});
 assert.equal(r.days.length,30);assert.equal(r.days[29],'2027-01-12');assert.equal(r.leagues[0].days[0].count,2);assert.equal(r.leagues[0].days[0].first,'19:00');assert.equal(r.leagues[0].days[0].last,'21:00');assert.equal(r.sourceDays.api[1].status,'missing_file');assert.equal(r.sourceDays.api[0].status,'valid_board');
 assert.equal(make({[day]:{...board,matches:[]}}).leagues[0].days.length,0);
 assert.equal(make({[day]:{...board,checkedAt:next+'T00:00:00Z'}}).sourceDays.api[0].status,'unreadable_or_invalid');
 const dup=make({[day]:board,[next]:{...board,date:next,matches:[{...row,date:next,start:next+'T19:00:00+07:00'}]}});
 assert.equal(dup.leagues[0].days[0].count,1);assert.equal(dup.duplicateCandidatesExcluded,2);
 console.log('PASS upcoming archive coverage');
}
module.exports={buildUpcoming,selfTest};
