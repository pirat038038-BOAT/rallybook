'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {assess,parse,money,defaults,example}=require('../guard.js');

const base={...defaults,balance:'100000',peak:'100000',reserve:'95000',gross:'0',exposure:'0'};
const run=patch=>assess({...base,...patch});
test('Empty, malformed and inconsistent inputs produce no projection',()=>{
  assert.equal(assess(defaults).status,'incomplete');
  for(const patch of [{peak:'0'},{reserve:'0'},{peak:'99999.99'},{gross:'-1'},
    {balance:'1e2'},{exposure:'1,234'},{lossLimit:'100.01'},{exposureLimit:'-2'},
    {dropLimit:'2.998'},{shock:'101'},{shock:'NaN'},{gross:'123456789123456'}]){
    const result=run(patch);
    assert.equal(result.status,'incomplete');
    assert.equal(result.simulated,undefined);
  }
});
test('Realised losses are counted once and reserve is outside the additional shock',()=>{
  const r=assess(example);
  assert.equal(r.status,'pause');
  assert.equal(r.current.balance,9500000n);
  assert.equal(r.current.drawdownBP,500n);
  assert.equal(r.shockLoss,440000n);
  assert.equal(r.additional,740000n);
  assert.equal(r.simulated.balance,8760000n);
  assert.equal(r.simulated.drawdownBP,1240n);
  assert.equal(r.simulated.gross,890000n);
  assert.equal(r.simulated.shortfall,0n);
});
test('All caps are inclusive, including zero',()=>{
  assert.equal(run({}).status,'review');
  for(const patch of [{gross:'2000'},{exposure:'5000'},{balance:'90000',reserve:'50000'},
    {lossLimit:'0'},{exposureLimit:'0'},{dropLimit:'0'},{reserve:base.balance}]){
    assert.equal(run(patch).status,'stop',JSON.stringify(patch));
  }
  assert.equal(run({gross:'1999.99',shock:'0'}).status,'review');
  assert.equal(run({gross:'1999.99',exposure:'0.01',shock:'0'}).status,'pause');
});
test('Reserve gaps and negative balances are preserved',()=>{
  const r=run({balance:'95001',exposure:'1000',shock:'100'});
  assert.equal(r.status,'pause');
  assert.equal(r.shockLoss,0n);
  assert.equal(r.simulated.shortfall,99900n);
  const n=run({balance:'-1.25',exposure:'3'});
  assert.equal(n.status,'stop');
  assert.equal(n.simulated.balance,-425n);
  assert.equal(n.simulated.shortfall,9500425n);
  assert.ok(n.current.drawdown>n.values.peak);
  assert.equal(run({balance:'0'}).status,'stop');
});
test('Satang precision at large amounts, costs round up and limits round down',()=>{
  const s='90071992547409.91';
  assert.equal(parse(s),BigInt(Number.MAX_SAFE_INTEGER));
  assert.equal(money(parse(s),false),s);
  assert.equal(money(-9n),'-0.09');
  const r=run({peak:s,balance:s,reserve:'90071992547409.90',shock:'0.01'});
  assert.equal(r.shockLoss,1n);
  assert.equal(r.simulated.balance,r.values.reserve);
  assert.equal(r.caps.gross,180143985094819n);
  assert.equal(r.status,'pause');
});
