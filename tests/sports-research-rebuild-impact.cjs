const assert=require('node:assert/strict'),I=require('../scripts/research-rebuild-impact.cjs');
const row=(id,gender='men',score=[80,70],winner=1)=>({id,provider:'Scores24',gender,discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',date:'2026-12-01',start:'2026-12-01T10:00:00+07:00',status:'completed',score,winner});
const doc=(matches,lookup,reversedAliases=[])=>({sport:'basketball',matches,lookup,reversedAliases});
const date='2026-12-03',before=doc([row('a'),row('b',''),row('c'),row('old')],{a:'a',aAlias:'a',b:'b',c:'c',old:'old'}),after=doc([row('a'),row('b'),row('c'),row('new')],{a:'a',aAlias:'a',b:'b',c:'c',new:'new'});
const r=I.compare(before,after,date);
assert.equal(r.accepted.baseline,3);assert.equal(r.accepted.recovery,4);assert.equal(r.accepted.delta,1);
assert.equal(r.aliases.sharedAliases,4);assert.equal(r.aliases.removedAliases,1);assert.equal(r.aliases.addedAliases,1);assert.equal(r.aliases.rejectedToAcceptedAliases,1);
assert.equal(r.components.oneToOne,3);assert.equal(r.components.added,1);assert.equal(r.components.removed,1);
assert.equal(r.transitions.gained,2);assert.equal(r.transitions.lost,1);assert.equal(r.aliases.changedResultAliases,0);assert.equal(r.scopeRows[0].baseline.status,'test_only');
const flipped=I.compare(doc([row('a')],{a:'a',b:'a'}),doc([row('b','men',[70,80],2)],{a:'b',b:'b'},['a']),date);
assert.equal(flipped.aliases.changedResultAliases,1); // b was not reversed in baseline.
const aligned=I.compare(doc([row('a')],{a:'a',b:'a'},['b']),doc([row('b','men',[70,80],2)],{a:'b',b:'b'},['a']),date);
assert.equal(aligned.aliases.changedResultAliases,0);
const split=I.compare(doc([row('a')],{a:'a',b:'a'}),doc([row('a'),row('b')],{a:'a',b:'b'}),date);
assert.equal(split.components.split,1);assert.equal(split.transitions.mixed,1);
assert.equal(I.compare(doc([row('a'),row('b')],{a:'a',b:'b'}),doc([row('a')],{a:'a',b:'a'}),date).components.merge,1);
assert.throws(()=>I.compare(before,doc([row('a')],{a:'missing'}),date));
assert.throws(()=>I.compare(before,doc([row('a')],{a:'a'},['a']),date));
console.log('21 rebuild impact assertions passed');
