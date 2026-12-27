'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {grade, validQuote, pick, summarize, theoretical} = require('../dist/research-markets.js');
const close = (a,b) => assert(Math.abs(a-b)<1e-9, a+' != '+b);
const at='2026-06-01T10:00:00Z';
const first='2026-06-01T16:00:00+07:00';
const q = overrides => ({at, market:'ah', prices:[2.2,1.8], line:-0.25, phase:'snapshot', book:'Test', period:'ft', ...overrides});
const ah = {market:'ah'};
const rows = (...quotes) => [{score:[1,1],quotes}];

test('Browser global and CommonJS expose the same surface',()=>{
  const window = {};
  vm.runInNewContext(fs.readFileSync(require.resolve('../dist/research-markets.js'),'utf8'),{window});
  for (const fn of ['grade','validQuote','pick','summarize','theoretical']) assert.equal(typeof window.ResearchMarkets[fn],'function');
  assert.equal(window.ResearchMarkets.grade('ah',0,[0,0],-0.25),'HL');
});

test('Winner, draw and overlapping double chance outcomes',()=>{
  for (const [score, expected] of [
    [[2,0],['WLL','WWL','WL']],[[2,2],['LWL','WLW','??']],[[2,3],['LLW','LWW','LW']]
  ]) {
    for (const [i,m] of ['1x2','dc','ml'].entries()) {
      const result = Array.from(expected[i],(_,index)=>grade(m,index,score)??'?').join('');
      assert.equal(result,expected[i]);
    }
  }
});

test('Quarter grading agrees with independent split-stake settlement',()=>{
  for(const m of ['ah','ou']) for(let a=0;a<=6;a++) for(let b=0;b<=6;b++) {
    for(let i=m==='ah'?-26:0;i<=50;i++) for(const index of [0,1]){
      const line=i/4;
      const legs=[Math.floor(line*2)/2, Math.ceil(line*2)/2];
      const payout=legs.map(x=>Math.sign(m==='ah'?a+x-b:a+b-x)).reduce((s,v)=>s+v,0)*(index?-1:1);
      assert.equal(grade(m,index,[a,b],line),['L','HL','P','HW','W'][payout+2]);
    }
  }
});

test('Reject invalid scores, missing lines, unexpected slots, invalid clocks and prices',()=>{
  for (const score of [null,[],[0],[3,-1],[2,1,3],[2.2,0],[false,0],['2',0],[NaN,1],[1,Infinity],new Array(2)]) {
    assert.equal(grade('ml',1,score),null);
  }
  for(const args of [['ml',2,[2,0]],['ah',1,[1,0]],['ah',0,[1,2],.1],['ou',1,[0,0],-.5],
                      ['1x2',1,[2,2],0],['dc',-1,[1,1]],['toString',0,[1,1]]]) assert.equal(grade(...args),null);
  assert(validQuote(q()));
  assert(validQuote(q({prices:[null,1.1],unit:'POINTS'})));
  for (const input of [{at:'2026-02-30T10:00Z'},{at:'2026-01-01T15:00'},{at:'not a timestamp'},
                       {book:' '},{period:''},{phase:'latest'},{unit:'GOALS'},{market:'1x2'},{prices:[1,2]},
                       {prices:[null,null]},{prices:[NaN,2]},{prices:[,2]},{prices:[2]},{prices:['2',3]},
                       {line:0.3},{line:null},{line:'0'},{prices:[2,100000]}]) assert(!validQuote(q(input)));
  assert(!validQuote(null));
});

test('Scope, normalized quote shape, phase order, price bounds and no stale price fallback',()=>{
  const open=q({phase:'open',at:first,prices:[1.7,2]});
  const current=q(), closing=q({phase:'close',prices:[2.4,1.5]});
  const quotes=[current,open,closing,closing,q({line:0}),q({unit:'SETS'}),q({book:'test'}),q({period:'h2'})];
  const filter={...ah,book:'Test',line:-.25};
  assert.equal(pick(quotes,ah).length,3);
  assert.deepEqual(pick(quotes,filter),[{...closing,unit:null}]);
  assert.deepEqual(pick(quotes,{...filter,phase:'snapshot'})[0].prices,current.prices);
  assert.deepEqual(pick(quotes,{...filter,phase:'open'})[0].prices,open.prices);
  assert.deepEqual(pick(quotes,{...filter,minPrice:1.7,maxPrice:2.2}),[]);
  assert.deepEqual(pick(quotes,{...filter,minPrice:1.5,maxPrice:1.5})[0].prices,[null,1.5]);
  assert.deepEqual(closing.prices,[2.4,1.5]);
  assert.deepEqual(pick(quotes,{...filter,period:'h2'})[0].prices,current.prices);
  assert.equal(pick(quotes,{...filter,unit:'SETS'})[0].unit,'SETS');
  assert.equal(pick(quotes,{...filter,unit:'GAMES'}).length,0);
  assert.equal(pick(quotes,{...filter,book:'unknown'}).length,0);
});

test('Ambiguous latest snapshots are not joined, copied or replaced by older rows',()=>{
  const opening=q({phase:'open',at:first});
  const a=q({prices:[1.8,null]}), b=q({prices:[null,2.1]});
  for (const list of [[opening,a,b],[b,a,opening]]) assert.deepEqual(pick(list,ah),[]);
  assert.deepEqual(pick([opening,a],ah)[0].prices,[1.8,null]);
  assert.equal(pick([a,a],ah).length,1);
});

test('Movements are paired by bookmaker, line, unit, period and earlier opening only',()=>{
  const opening=q({phase:'open',at:first,prices:[2,2]});
  const samples=rows(opening, q(), q({line:1}), q({book:'Other'}), q({period:'h1'}), q({unit:'POINTS'}));
  const result=summarize(samples,ah);
  assert.deepEqual([result.total,result.quotes,result.matches,result.settledMatches],[1,3,1,1]);
  const [a,b]=result.selections;
  assert.equal(a.moveN,1);
  assert.equal(b.moveN,1);
  close(a.avgMove,.2);
  close(b.avgMove,-.2);
  const conflicting=summarize(rows(opening,{...opening,prices:[1.95,2]},q()),ah);
  assert.equal(conflicting.selections[0].avgMove,null);
  assert.equal(summarize(rows({...opening,at},q()),ah).selections[0].moveN,0);
  assert.equal(summarize(rows(q()),{...ah,phase:'open'}).matches,0);
  assert.equal(summarize(samples,{...ah,phase:'open'}).selections[0].moveN,0);
});

test('Incomplete snapshots do not contribute to proportional implied odds or margin',()=>{
  const incomplete=q({prices:[2,null]});
  const filter={...ah,minPrice:2};
  const data=[...rows(q()),{score:null,quotes:[incomplete]}];
  const [a,b]=summarize(data,filter).selections;
  assert.equal(a.n,1);
  assert.equal(a.priced,2);
  close(a.avgPrice,2.1);
  assert.deepEqual([a.minPrice,a.maxPrice,a.impliedN],[2,2.2,1]);
  const sum=1/2.2+1/1.8;
  close(a.impliedPct,100/2.2/sum);
  close(a.marginPct,100*(sum-1));
  assert.deepEqual([b.priced,b.profit,b.impliedPct],[0,null,null]);
});

test('Double chance de-vigs to 200%, ordinary market to 100%',()=>{
  for(const [market,prices,total] of [['dc',[1.4,1.5,1.3],200],['1x2',[2.5,3.4,3.1],100],['ml',[2,2],100]]) {
    const {selections}=summarize(rows(q({market,prices,line:null})),{market});
    close(selections.reduce((s,r)=>s+r.impliedPct,0),total);
    close(selections[0].marginPct,100*(prices.reduce((s,p)=>s+1/p,0)/(total/100)-1));
    if(market==='ml')assert.deepEqual([selections[0].n,selections[0].roiPct],[0,null]);
  }
  const impossible=summarize(rows(q({market:'dc',line:null,prices:[1.1,9,10]})),{market:'dc'});
  assert.equal(impossible.selections[0].impliedN,0);
});

test('Net returns use one stake per grade including pushes, with half wins and half losses',()=>{
  const samples=[-.5,-.25,0,.25,.5].flatMap(line=>rows(q({line})));
  samples.push({score:null,quotes:[q()]});
  const result=summarize(samples,ah);
  assert.deepEqual([result.mode,result.total,result.matches,result.settledMatches],['historical',6,6,5]);
  for(const r of result.selections) assert.deepEqual([r.n,r.W,r.HW,r.P,r.HL,r.L],[5,1,1,1,1,1]);
  close(result.selections[0].profit,.3);
  close(result.selections[1].profit,-.3);
  close(result.selections[0].roiPct,6);
  const pushes=summarize(rows(q({line:0})),ah).selections[0];
  assert.deepEqual([pushes.profit,pushes.roiPct],[0,0]);
});

test('Theory uses scores alone, never fabricates prices or historical returns',()=>{
  const data=[{score:[1,1],quotes:[]},{score:[1,1],quotes:[q()]},{score:null}];
  const result=theoretical(data,{market:'ou',line:2.25,book:'X',phase:'close'});
  assert.deepEqual([result.mode,result.quotes,result.matches,result.settledMatches],['theoretical',0,2,2]);
  assert.equal(result.selections[0].HL,2);
  assert.equal(result.selections[1].HW,2);
  for (const r of result.selections) assert.deepEqual([r.priced,r.profit,r.roiPct,r.avgPrice,r.avgMove],[0,null,null,null,null]);
  assert.equal(theoretical(data,ah).error,'INVALID_OPTIONS');
  assert.equal(summarize(null,ah).error,'INVALID_SAMPLES');
  assert.equal(summarize(data,{...ah,minPrice:2,maxPrice:1.2}).error,'INVALID_OPTIONS');
  assert.equal(summarize(data,{market:'ou',line:2.25}).quotes,0);
});
