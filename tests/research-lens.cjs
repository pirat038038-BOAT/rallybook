'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const L=require('../dist/research-lens-core');
const P=require('../dist/research-player-core');
const S=require('../dist/research-specific-core');
const row=(day,score=[2,1],overrides={})=>({date:'2026-01-'+String(day).padStart(2,'0'),
 id:'m'+day,ak:'a',bk:'b',a:'Alpha',b:'Bravo',league:'A',kind:'league',home:'a',score,periods:[],...overrides});
function setup(rows,lookup,uploaded){
 const actor={rows,id:'a'};
 const bank={players:new Map([['a',actor],['b',{id:'b',rows}]])};
 const c=L.timeline(actor,bank,'football',lookup,uploaded);
 const data=P.study(actor,'football',{last:1});
 return {actor,c,data,entries:data.all};
}
test('prior form, midweek opponent and workload use only earlier calendar days',()=>{
 const rows=[row(13,[0,1]),row(11),row(7,[0,1],{league:'Cup',kind:'cup'}),row(5),row(4),row(3),row(2),row(1)];
 const {c,entries}=setup(rows,e=>({minutes:30,rank:10,oppRank:8,origin:'estimated',rankTeams:19}));
 const m=c(entries[1]);
 assert.equal(m.n7,3);
 assert.equal(m.minutes7,90);
 assert.equal(m.gap,4);
 assert.equal(m.prev,'l');
 assert.equal(m.switchLeague,'other');
 assert.equal(m.prevDay,'wed');
 assert.equal(m.prevWeek,'midweek');
 assert.equal(m.strength,1/6);
 assert.equal(m.relative,'strong');
 assert.equal(m.tableHalf,'upper');
 assert.equal(m.using,'rank');
 assert.equal(c(entries[3]).strength,null);
});
test('incomplete minutes, same-day doubles and the last result cannot invent history',()=>{
 const {c,entries}=setup([row(9),row(8),row(8,[0,3],{id:'extra'}),row(7)],e=>e.r.id==='extra'?{}:{minutes:60});
 assert.equal(c(entries[0]).prev,null);
 assert.equal(c(entries[0]).minutes7,null);
 assert.equal(c(entries[1]).gap,null);
 assert.equal(c(entries[1]).n7,null);
 assert.equal(c(entries[2]).prev,null);
 assert.equal(c(entries[3]).prev,null);
 const runs=L.sequence(entries);
 assert.equal(runs.excluded,2);
 assert.deepEqual(runs.current,{result:'w',n:1});
 assert.equal(runs.peak.w,1);
});
test('apply ranges, provenance and exact fields before taking the last N',()=>{
 const rows=[row(4),row(3),row(2),row(1)];
 const {c,data}=setup(rows,e=>({oppRank:({m4:3,m3:11,m2:30})[e.r.id],origin:e.r.id==='m3'?'source':'weekly',oppHand:'left'}));
 const f=L.sanitize({rankMin:'11',rankMax:'30',oppHand:'left'});
 const filtered=L.apply(data,{last:'1'},f,c,'football');
 assert.deepEqual(filtered.all.map(e=>e.r.id),['m3','m2']);
 assert.equal(filtered.selected[0].r.id,'m3');
 const checked=L.apply(data,{last:1},{...f,rankEvidence:'weekly'},c,'football');
 assert.equal(checked.selected[0].r.id,'m2');
 assert.deepEqual(checked.trace.at(-1),['last',1]);
 assert.throws(()=>L.sanitize({rankMin:30,rankMax:20}));
 assert.throws(()=>L.sanitize({gapMax:'0.5'}));
 assert.throws(()=>L.sanitize({strengthMin:'NaN'}));
});
test('unknown ranks stay missing. Elo at the boundary remains even',()=>{
 const {c,entries}=setup([row(3),row(1)],e=>({elo:2500,oppElo:e.r.id==='m3'?2550:2449}));
 assert.equal(c(entries[0]).using,'elo');
 assert.equal(c(entries[0]).relative,'even');
 assert.equal(c(entries[1]).relative,'weak');
 assert.equal(L.bucket(entries[0],'rank',c,'football',{}),'ไม่ทราบ');
 assert.equal(L.rankBand(10,'tennis'),'1–10');
 assert.equal(L.rankBand(11,'tennis'),'11–20');
});
test('CSV requires exact sport, provider, actor, rival, match, date, and unique rows. 0 is known',()=>{
 const rows=[1,2,3,4,5,6,7,8].reverse().map(d=>row(d));
 const {actor}=setup(rows);
 const line=(i,extra={})=>({sport:'football',source:'Tests',actorId:'a',matchId:'m'+i,date:row(i).date,opponent:'Bravo',...extra});
 const file={headers:[...L.identity,'rank','shots','onTarget','travelKm','venue'],rows:[
  line(1,{travelKm:'0',rank:'99'}),line(2),line(3,{shots:'2',onTarget:'3'}),line(4,{rank:'0'}),
  line(5,{rank:'1'}),line(5,{rank:'2'}),line(6,{opponent:'??'}),line(7,{source:'bad'}),line(8,{venue:'=test'})]};
 const result=L.parseExtra(file,actor,'football','Tests',S);
 assert.equal(result.empty,1);
 assert.equal(result.reject.length,7);
 assert.equal(result.accepted.size,1);
 const {c,entries}=setup(rows,()=>({rank:10}),result.accepted);
 assert.equal(c(entries.at(-1)).extra.rank,10);
 assert.equal(c(entries.at(-1)).extra.travelKm,0);
 assert.equal(L.safeCell(' +123'),"'+123");
 assert.throws(()=>L.parseExtra({...file,headers:['rank']},actor,'football','Tests',S));
});
test('settlement separates pushes, missing outcomes and half results from game win rate',()=>{
 const sample=['W','HW','P','HL','L',null].map(grade=>({result:'w',quote:{price:2,grade}}));
 const t=L.priceStats(sample);
 assert.equal(t.rate,.5);
 assert.equal(t.graded,5);
 assert.equal(t.prices,6);
 assert.equal(t.coverage,5/6);
 assert.equal(L.priceStats([sample[2]]).rate,null);
});
