'use strict';
const A=require('../dist/basketball-center.js');
const shift=(d,n)=>new Date(Date.parse(d+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
const windows=[7,15,30,60,90];
function build(master,archiveDates,read,now=Date.now()){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||master.leagues.some(l=>!l||typeof l.id!=='string'||!l.id.trim())||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length||!Number.isFinite(now))throw Error('invalid master');
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
 const dates=Array.from({length:90},(_,i)=>shift(today,-i-1));
 const entries=master.leagues.map(l=>({id:l.id,name:l.name,country:l.country,gender:l.gender,provider:A.sourceScope(l)?.provider??null,rows:[]}));
 const archives={},occurrences=new Map(),assignments=new Map();
 for(const kind of ['canonical','api']){
  const manifest=new Set(archiveDates[kind]??[]);
  const scoped=entries.filter(l=>l.provider&&(l.provider==='API-Basketball')===(kind==='api'));
  archives[kind]=[];
  for(const date of dates){
   const state={date,status:'missing'};archives[kind].push(state);
   if(!manifest.has(date))continue;
   try{
    const board=read(kind,date);
    if(board?.sport!=='basketball'||board.date!==date||!Array.isArray(board.matches)||kind==='api'&&(board.provider!=='API-Basketball'||board.source!=='https://api-sports.io/sports/basketball'||board.sourceOnly!==true||!Number.isFinite(Date.parse(board.checkedAt))||Date.parse(board.checkedAt)>now))throw Error('invalid board');
    const selections=scoped.map(l=>A.leagueRows(board,master.leagues.find(x=>x.id===l.id),date));
    state.status='valid';
    for(const r of board.matches)if(typeof r?.id==='string'){const k=kind+'|'+r.id;occurrences.set(k,(occurrences.get(k)||0)+1);}
    scoped.forEach((l,i)=>{for(const r of selections[i]){const k=kind+'|'+r.id;assignments.set(k,(assignments.get(k)||0)+1);l.rows.push({k,r});}});
   }catch{state.status='invalid';}
  }
 }
 const leagues=entries.map(({rows,...l})=>{
  const clean=rows.filter(({k,r})=>occurrences.get(k)===1&&assignments.get(k)===1&&Date.parse(r.start)<=now&&A.final(r));
  const kind=l.provider==='API-Basketball'?'api':'canonical';
  return {...l,windows:windows.map(days=>{
   const from=shift(today,-days),sample=clean.filter(({r})=>r.date>=from),valid=l.provider?archives[kind].slice(0,days).filter(d=>d.status==='valid').length:0;
   const period=sample.filter(({r})=>A.verifiedPeriods(r)).length;
   return {days,from,to:shift(today,-1),validArchiveDays:l.provider?valid:null,missingOrInvalidDays:l.provider?days-valid:null,verifiedFinals:valid?sample.length:null,verifiedPeriods:valid?period:null,periodCoveragePct:sample.length?Math.round(10000*period/sample.length)/100:null,periodCellsTo90:sample.length?Math.max(0,Math.ceil(.9*sample.length)-period):null};
  })};
 });
 return {schema:1,sport:'basketball',basis:'retained_historical_observations_not_fixture_completeness',checkedAt:new Date(now).toISOString(),today,archives,leagues,requestsAttempted:0,worldwideFixtureCoverage:null};
}
function selfTest(){
 const assert=require('node:assert/strict'),now=Date.parse('2026-12-15T04:00:00Z'),day='2026-12-14';
 const m={sport:'basketball',leagues:[{id:'1',name:'NBA',gender:'men',binding:{provider:'ESPN',feed:'basketball/nba'}},{id:'2',name:'Unknown',gender:'women'}]};
 const b=build(m,{canonical:[day],api:[]},()=>({sport:'basketball',date:day,matches:[]}),now);
 assert.equal(b.leagues[0].windows[0].validArchiveDays,1);
 assert.equal(b.leagues[0].windows[0].verifiedFinals,0);
 assert.equal(b.leagues[0].windows[0].missingOrInvalidDays,6);
 assert.equal(b.leagues[1].windows[0].verifiedFinals,null);
 assert.equal(b.leagues[0].windows[0].periodCoveragePct,null);
 assert.equal(b.worldwideFixtureCoverage,null);
}
if(require.main===module){selfTest();console.log('PASS historical coverage');}
module.exports={build,selfTest};
