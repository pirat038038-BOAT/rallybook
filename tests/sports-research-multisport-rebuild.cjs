// RC31 additional sport-aware, orientation-preserving rebuild tests.
const assert=require('node:assert/strict'),I=require('../scripts/research-rebuild-impact.cjs');
const date='2026-12-03',base={provider:'Scores24',id:'a',gender:'women',discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',date:'2026-12-01',start:'2026-12-01T10:00:00+07:00',status:'completed',score:[1,1],winner:'draw'};
const doc=(sport,r,lookup={a:'a'},reversedAliases=[])=>({sport,matches:[r],lookup,reversedAliases});
const b=doc('football',base,{a:'a',b:'a'},['b']),a=doc('football',{...base,id:'b',aKey:'B',bKey:'A'},{a:'b',b:'b'},['a']);
const f=I.compare(b,a,date);assert.equal(f.sport,'football');assert.equal(f.accepted.baseline,1);assert.equal(f.accepted.recovery,1);assert.equal(f.aliases.changedResultAliases,0);assert.equal(f.aliases.sharedAliases,2);
assert.throws(()=>I.compare(b,doc('basketball',base),date));
const bad={...base,score:[2,0],winner:1,discipline:'singles'},c=I.compare(doc('badminton',bad),doc('badminton',{...bad,discipline:'doubles'}),date);
assert.equal(c.aliases.changedDisciplineAliases,1);assert.equal(c.accepted.delta,0);assert.equal(c.scopeRows.length,2);
const v=I.compare(doc('volleyball',{...base,gender:'',score:[3,1],winner:1}),doc('volleyball',{...base,score:[3,1],winner:1}),date);
assert.equal(v.accepted.delta,1);assert.equal(v.transitions.gained,1);assert.equal(v.aliases.rejectedToAcceptedAliases,1);
console.log('12 multisport rebuild impact assertions passed');
