const assert=require('node:assert/strict');
const {h2hModel,venueFor}=require('../dist/football-league-center.js');
const A='ESPN|1',B='ESPN|2',C='ESPN|3',cutoff='2026-12-01';
function row(i,score,winner,home='1',away='2',neutral=false){
 const date='2026-11-'+String(i).padStart(2,'0'),start=date+'T12:00:00Z';
 return {id:'espn-football-'+i,provider:'ESPN',date,start,status:'completed',score,winner,aId:home,bId:away,aKey:'ESPN|'+home,bKey:'ESPN|'+away,matchMetadata:{provider:'ESPN',eventId:String(i),start,teamIds:[home,away],homeAwayVerified:true,neutralSite:neutral}};
}
const rows=[row(1,[2,0],1),row(2,[1,1],'draw'),row(3,[2,0],1,'2','1'),row(4,[0,1],2,'2','1'),row(5,[0,0],'draw','1','2',true),{...row(6,[1,0],1),matchMetadata:null},row(7,[3,0],1,'1','3')];
const m=h2hModel(rows,A,B,'all',cutoff);
assert.equal(m.n,6);assert.equal(m.a.w,3);assert.equal(m.b.l,3);assert.equal(m.a.l,1);assert.equal(m.b.w,1);assert.equal(m.a.d,2);assert.equal(m.b.d,2);
assert.equal(m.a.gf,5);assert.equal(m.b.ga,5);assert.equal(m.a.ga,3);assert.equal(m.b.gf,3);
assert.deepEqual(m.venues,{home:2,away:2,neutral:1,unknown:1});
assert.equal(h2hModel(rows,A,B,5,cutoff).n,5);
assert.equal(h2hModel(rows,A,B,10,cutoff,'home').n,2);
assert.equal(h2hModel(rows,A,B,10,cutoff,'away').n,2);
assert.equal(h2hModel(rows,A,B,10,cutoff,'neutral').n,1);
assert.equal(h2hModel(rows,A,B,10,cutoff,'unknown').n,1);
assert.equal(h2hModel(rows,B,A,'all',cutoff,'home').n,2);
assert.equal(h2hModel(rows,A,A,'all',cutoff).n,0);
assert.equal(h2hModel(rows,A,C,'all',cutoff).n,1);
assert.equal(h2hModel(rows,A,B,'all','2026-11-04').n,3);
assert.equal(h2hModel([...rows,rows[0]],A,B,'all',cutoff).n,5);
assert.equal(h2hModel([...rows,{...rows[0],id:'alternate'}],A,B,'all',cutoff).n,5);
assert.equal(h2hModel([],A,B,'all',cutoff).a.winPct,null);
assert.equal(venueFor(rows[4],A),'neutral');
assert.equal(venueFor(rows[5],A),'unknown');
assert.equal(m.matches[0].id,rows[5].id);
console.log('H2H shared-cohort and venue tests passed');
