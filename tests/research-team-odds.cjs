'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const {gunzipSync}=require('node:zlib');
const {readFileSync}=require('node:fs');
const {runInNewContext}=require('node:vm');
const C=require('../dist/research-deep-core');
const M=require('../dist/research-markets');
const {select,bands}=require('../dist/research-team-odds');
const at='2026-11-19T08:00:00Z',early='2026-11-19T14:00:00+07:00',start='2026-11-19T09:00:00Z';
const quote=fields=>({market:'ah',line:-.25,at,phase:'snapshot',period:'ft',book:'A',prices:[1.8,2.1],...fields});
const match=(quotes,team='a',extra={})=>C.orient({a:'A',b:'B',ak:'a',bk:'b',start,quotes,
 score:[1,1],periods:[[1,0],[0,1]],...extra},team);
const pick=(x,o={})=>select(x,'football',{market:'ah',...o});

test('Browser export works with existing score and settlement helpers',()=>{
 const window={ResearchDeep:C,ResearchMarkets:M};
 runInNewContext(readFileSync(require.resolve('../dist/research-team-odds'),'utf8'),{window});
 const api=window.ResearchTeamOdds;
 const entry=api.select(match([quote()]),'football',{market:'ah',index:0});
 assert.equal(entry.grade,'HL');
 assert.equal(api.bands([entry],[1.8])[1].entries[0],entry);
});

test('Choose a single representative before price and role filters, respecting book, clock and signed line',()=>{
 const quotes=[quote({line:.5,book:'B'}),quote({line:.25}),quote({prices:[1.9,2]}),
  quote({phase:'open',book:'B',at:early}),quote({phase:'open',book:'C'}),
  quote({phase:'close',book:'C',at:early}),quote({at:start})];
 for(const list of [quotes,[...quotes].reverse()]){
  const x=match(list);
  const entry=pick(x);
  assert.deepEqual([entry.q.line,entry.q.book,entry.price,entry.role],[-.25,'A',1.9,'fav']);
  assert.equal(pick(x,{minPrice:1.9,maxPrice:1.9}).price,1.9);
  assert.equal(pick(x,{maxPrice:1.8}),null);
  assert.equal(pick(x,{role:'dog'}),null);
  assert.equal(pick(x,{lineMin:.25,lineMax:.25}).q.line,.25);
  assert.equal(pick(x,{phase:'open'}).q.book,'B');
  assert.equal(pick(x,{phase:'close'}).q.book,'C');
  assert.equal(pick(x,{phase:'snapshot',book:'B'}).q.line,.5);
  assert.equal(pick(x,{book:'b'}),null);
 }
});

test('No stale, incomplete, post-start, conflicting or malformed prices substituted',()=>{
 const older=quote({at:early});
 const latest=quote();
 const conflict=quote({prices:[2,1.95]});
 assert.equal(pick(match([older,latest,conflict])),null);
 assert.equal(pick(match([older,quote({prices:[null,2]})])),null);
 assert.equal(pick(match([latest,conflict,quote({book:'B'})])).q.book,'B');
 assert.equal(pick(match([quote({at:start})])),null);
 assert.equal(pick(match([null,quote({line:null})],'b')),null);
 assert.equal(pick(match([quote(),quote({phase:'close',prices:[1.7,2]})])).price,1.7);
 for(const o of [{index:2},{index:-1},{index:'0'},{lineMax:NaN},{lineMin:1,lineMax:-1},{maxPrice:Infinity},
  {minPrice:2,maxPrice:1.5},{role:'win'},{period:'p3'},{phase:'live'}])assert.equal(pick(match([latest]),o),null);
});

test('Reversed quarter lines, zero handicap, double chance and role follow the oriented team',()=>{
 const ah=quote(), dc=quote({market:'dc',line:null,prices:[1.3,1.4,1.6]});
 const reversed=match([ah,dc],'b');
 const entry=pick(reversed,{lineMin:.25,lineMax:.25,role:'dog'});
 assert.deepEqual([entry.grade,entry.price,entry.q.line,entry.score],['HW',2.1,.25,[1,1]]);
 assert.equal(pick(reversed,{index:1}).grade,'HL');
 assert.equal(pick(reversed,{lineMin:-.25,lineMax:-.25}),null);
 assert.equal(pick(match([quote({line:0})]),{role:'even'}).grade,'P');
 const x=match([dc],'b',{score:[2,1]});
 const d=pick(x,{market:'dc'});
 assert.deepEqual([d.price,d.grade,d.role,d.score],[1.6,'L','',[1,2]]);
 assert.equal(pick(x,{market:'dc',index:1}).grade,'W');
 assert.equal(pick(x,{market:'dc',index:2}).price,1.3);
 assert.equal(pick(x,{market:'dc',role:'fav'}),null);
 assert.deepEqual(ah,quote());
 assert.deepEqual(dc.prices,[1.3,1.4,1.6]);
});

test('Team role ignores draw price, index and unknown opponents. Keep ML draw as ungraded',()=>{
 const one=quote({market:'1x2',line:null,prices:[1.9,3.2,3]});
 const a=pick(match([one],'b'),{market:'1x2',index:1,role:'dog'});
 assert.deepEqual([a.price,a.grade,a.role],[3.2,'W','dog']);
 const ml=quote({market:'ml',line:null,prices:[2,2]});
 const draw=pick(match([ml]),{market:'ml',role:'even'});
 assert.deepEqual([draw.price,draw.score,draw.grade],[2,[1,1],null]);
 const incomplete=match([{...ml,prices:[2,null]}]);
 assert.equal(pick(incomplete,{market:'ml'}).role,'');
 assert.equal(pick(incomplete,{market:'ml',role:'fav'}),null);
});

test('Quoted units and specific periods grade independently of the final result',()=>{
 const ah=quote({unit:'GAMES',line:-.5});
 const ou=quote({market:'ou',line:32.25,unit:'GAMES'});
 const r={score:[2,1],periods:[[7,6],[0,6],[7,6]]};
 const x=match([ah,ou],'a',r);
 assert.deepEqual(C.value(x,'tennis','ft'),[2,1]);
 const o={market:'ah',unit:'GAMES'};
 const entry=select(x,'tennis',o);
 assert.deepEqual([entry.score,entry.grade],[[14,18],'L']);
 assert.equal(select(x,'tennis',{market:'ah'}),null);
 assert.equal(select(match([ah],'a',{...r,periods:[]}),'tennis',o),null);
 assert.equal(select(match([ah],'a',{...r,periods:[[6,3],[2,6],[10,7]]}),'tennis',o),null);
 const total=select(match([ou],'b',r),'tennis',{market:'ou',unit:'GAMES',index:1});
 assert.deepEqual([total.grade,total.price,total.role],['HW',2.1,'']);
 const p=quote({unit:'POINTS',period:'p2',line:-.75});
 const game=match([p],'b',{score:[2,1],periods:[[21,10],[20,22],[21,13]]});
 assert.equal(select(game,'badminton',{market:'ah',period:'p2',unit:'POINTS'}).grade,'W');
 assert.equal(pick(match([quote({period:'h1'})],'b'),{period:'h1'}).grade,'L');
});

test('Price bands are disjoint, exhaustive and preserve input order',()=>{
 const entries=[2,1.9,2.25,1.8,2.2].map(price=>({price}));
 const groups=bands(entries,[1.9,2,2.25,3]);
 assert.deepEqual(groups.map(g=>[g.lo,g.hi,g.entries.map(e=>e.price)]),[
  [null,1.9,[1.8]],[1.9,2,[1.9]],[2,2.25,[2,2.2]],[2.25,3,[2.25]],[3,null,[]]]);
 assert.deepEqual(bands([...entries,{price:null}],[]),[{lo:null,hi:null,entries}]);
 for(const edges of [[2,1],[2,2],[NaN],[1,'2']])assert.deepEqual(bands(entries,edges),[]);
});

for(const sport of C.sports)test('Historical quotes only, one per match per selected market · '+sport,()=>{
 const raw=JSON.parse(gunzipSync(readFileSync(__dirname+'/../dist/research-data/deep-'+sport+'.json.gz')));
 const {rows}=C.normalize(raw,sport);
 const entries=[];
 for(const r of rows){
  const x=C.orient(r,r.bk);
  if(!r.quotes.length){assert.equal(select(x,sport,{market:'ml'}),null);continue}
  const first=r.quotes[0];
  const o={market:first.market,period:first.period,unit:first.unit??null,index:0};
  const e=select(x,sport,o);
  if(!e)continue;
  assert.deepEqual(e.score,C.value(x,sport,o.period,o.unit));
  assert.equal(e.grade,M.grade(o.market,o.index,e.score,e.q.line));
  assert.equal(e.price,e.q.prices[0]);
  assert.ok(Date.parse(e.q.at)<Date.parse(r.start));
  assert.deepEqual(select(x,sport,{...o,minPrice:e.price,maxPrice:e.price}),e);
  assert.equal(select(x,sport,{...o,maxPrice:e.price-.0001}),null);
  entries.push(e);
 }
 assert.equal(entries.length>0,rows.some(r=>r.quotes.length));
 assert.equal(bands(entries,[1.5,2,3]).reduce((n,b)=>n+b.entries.length,0),entries.length);
});
