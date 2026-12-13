const assert=require('node:assert/strict');
const {form,formComparison}=require('../dist/football-league-center.js');
function row(i,score,winner,home='1',away='2'){
 const date='2026-11-'+String(i).padStart(2,'0'),start=date+'T12:00:00Z';
 return {id:'espn-football-'+i,provider:'ESPN',date,start,status:'completed',score,winner,aId:home,bId:away,aKey:'ESPN|'+home,bKey:'ESPN|'+away,matchMetadata:{provider:'ESPN',eventId:String(i),start,teamIds:[home,away],homeAwayVerified:true,neutralSite:false}};
}
const A='ESPN|1',B='ESPN|2',cutoff='2026-12-01';
const rows=[row(1,[2,0],1),row(2,[1,1],'draw'),row(3,[2,0],1,'2','1'),row(4,[0,1],2,'2','1')];
const f=form(rows,A,B,'overall',5,cutoff);
assert.equal(f.n,4);assert.equal(f.w,2);assert.equal(f.d,1);assert.equal(f.l,1);
assert.equal(f.gf,4);assert.equal(f.ga,3);assert.equal(f.gfAvg,1);assert.equal(f.gaAvg,.75);
assert.equal(f.winPct,50);assert.equal(f.drawPct,25);assert.equal(f.lossPct,25);
assert.equal(f.cleanSheets,2);assert.equal(f.failedToScore,1);
assert.equal(form(rows,A,B,'home',5,cutoff).n,2);
assert.equal(form(rows,A,B,'away',5,cutoff).n,2);
assert.equal(form(rows,A,B,'overall',5,'2026-11-04').n,3);
assert.equal(form(rows,A,B,'overall',5,'2026-02-30').n,0);
assert.equal(form([],A,B,'overall',5,cutoff).gfAvg,null);
assert.equal(form(rows,A,A,'h2h',5,cutoff).n,0);
assert.equal(form([...rows,rows[0]],A,B,'overall',5,cutoff).n,3);
assert.equal(form([...rows,{...rows[0],id:'different-id'}],A,B,'overall',5,cutoff).n,3);
assert.equal(form([{...rows[0],matchMetadata:{...rows[0].matchMetadata,neutralSite:true}}],A,B,'home',5,cutoff).n,0);
const c=formComparison(rows,A,B,'h2h',cutoff);
assert.deepEqual(c.map(r=>r.size),[5,10,15,20]);assert.equal(c[0].b.l,2);
console.log('Team form: 24 assertions passed');
