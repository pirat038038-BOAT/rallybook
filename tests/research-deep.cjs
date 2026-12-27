'use strict';
const assert=require('node:assert/strict');
const {test}=require('node:test');
const {gunzipSync}=require('node:zlib');
const {readFileSync}=require('node:fs');
const C=require('../dist/research-deep-core');
globalThis.ResearchMarkets=require('../dist/research-markets');

const r={date:'2026-01-01',provider:'p',id:'a',ak:'z',bk:'a',a:'Zulu',b:'Alpha',
 league:'L',score:[3,1],periods:[[1,1],[2,0]],home:'unknown',start:'2026-01-01T01:00:00Z'};
const doc=(...rows)=>({sport:'football',schema:1,rows});
test('Reject all duplicate provider ids, impossible dates, pending matches, bad scores and late prices',()=>{
 const q={book:'Example',at:'2026-01-01T00:50:00Z',phase:'snapshot',prices:[2,3,2],market:'1x2',period:'ft'};
 const rows=doc(r,r,{...r,id:'c',status:'scheduled'},{...r,id:'d',date:'2026-02-29'},
  {...r,id:'e',score:[0,null]},{...r,id:'f',periods:[[2,1],[0,0]],quotes:[q,{...q,at:r.start},{...q,prices:[2,1,2]}]});
 const result=C.normalize(rows,'football');
 assert.equal(result.invalid,5);
 assert.equal(result.badPeriods,1);
 assert.equal(result.badQuotes,2);
 assert.deepEqual(result.rows[0].quotes,[q]);
 assert.equal(C.score(result.rows[0],'football','h2'),null);
 assert.throws(()=>C.normalize(rows,'hockey'));
 const audit=C.adapter(rows,'football','2026-01-01','2026-01-02');
 assert.equal(audit.rows.length,1);
 assert.equal(audit.dayAudit[0].rejected,4);
 assert.equal(audit.rejected,audit.sourceRows-audit.rows.length);
 assert.deepEqual(audit.rows[0].scorePair,r.score);
 assert.equal(audit.dayAudit[1].sourceRows,0);
});
test('Home, away, selected participants and unknown venue stay distinct',()=>{
 const match={...r,home:'b'};
 assert.equal(C.orient(match).a,'Alpha');
 assert.equal(C.orient(match,'a','away'),null);
 assert.equal(C.orient(match,'z','away').a,'Zulu');
 assert.equal(C.orient(r,'z','home'),null);
 assert.equal(C.orient(r,'','away'),null);
 assert.equal(C.orient(r,'other'),null);
 assert.equal(C.orient(r).a,'Alpha');
 assert.equal(C.orient({...r,score:[0,9]}).a,'Alpha');
 assert.equal(C.orient({...r,home:'neutral'},'a','neutral').side,'neutral');
 const home=C.orient(match);
 assert.deepEqual(C.value(home,'football','h1'),[1,1]);
 assert.deepEqual(C.value(home,'football','h2'),[0,2]);
 const m=C.stats([home,C.orient(match,'z','away')],'football','h2');
 assert.deepEqual([m.w,m.l,m.ratio],[1,1,.5]);
 assert.ok(m.lo>0&&m.lo<.5&&m.hi>.5&&m.hi<1);
 assert.equal(C.stats([],'football').avg,null);
});
test('Every quote stays with the selected side including handicap sign and Double Chance outcomes',()=>{
 const quotes=[{market:'1x2',prices:[2,3,4]},{market:'dc',prices:[1.1,1.2,1.3]},
  {market:'ah',line:-.75,prices:[1.9,2.1]},{market:'ou',line:2.25,prices:[1.6,2.3]},
  {market:'ml',prices:[1.4,2.4]}];
 const flipped=C.quotes(C.orient({...r,quotes},'a'));
 assert.deepEqual(flipped.map(q=>q.prices),[[4,3,2],[1.3,1.2,1.1],[2.1,1.9],[1.6,2.3],[2.4,1.4]]);
 assert.equal(flipped[2].line,.75);
 assert.equal(flipped[3].line,2.25);
 assert.equal(quotes[2].line,-.75);
});
test('Exclude extra time and unplayed innings from regulation splits, keep game and set units separate',()=>{
 const a={score:[60,57],periods:[[10,12],[15,16],[17,12],[13,15],[5,2]]};
 for(const sport of ['basketball','americanfootball']){
  assert.deepEqual(C.score(a,sport,'h1'),[25,28]);
  assert.deepEqual(C.score(a,sport,'h2'),[30,27]);
  assert.deepEqual(C.score(a,sport,'p5'),[5,2]);
 }
 assert.equal(C.score(r,'basketball','p1'),null);
 assert.equal(C.score(a,'hockey','h2'),null);
 assert.deepEqual(C.score(a,'baseball','f5'),a.score);
 assert.equal(C.score(a,'baseball','l4'),null);
 const match={score:[2,1],periods:[[6,4],[5,7],[6,3]]};
 assert.deepEqual(C.score(match,'tennis','ft','GAMES'),[17,14]);
 assert.deepEqual(C.score(match,'tennis','ft','SETS'),[2,1]);
 assert.equal(C.score({...match,periods:[[6,4],[4,6],[10,7]]},'tennis','ft','GAMES'),null);
 assert.equal(C.score(match,'volleyball','ft','GAMES'),null);
});
for(const sport of C.sports)test('Validate deployed results and pre-game quotes · '+sport,()=>{
 const file=__dirname+'/../dist/research-data/deep-'+sport+'.json.gz';
 const archive=JSON.parse(gunzipSync(readFileSync(file)));
 const result=C.normalize(archive,sport);
 assert.ok(result.sources.length&&result.rows.length&&result.rows.some(x=>x.periods.length));
 assert.equal(result.invalid+result.badPeriods+result.badQuotes,0);
 assert.ok(Number.isFinite(Date.parse(result.generatedAt)));
 const ids=new Set(C.periods(sport,result.rows).map(p=>p[0]));
 for(const row of result.rows){
  for(const q of row.quotes)assert.ok(ids.has(q.period)&&Date.parse(q.at)<Date.parse(row.start));
 }
});
