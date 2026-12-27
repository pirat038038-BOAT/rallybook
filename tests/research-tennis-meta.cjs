'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const zlib=require('node:zlib');
const path=require('node:path');
const C=require('../dist/research-deep-core');
const M=require('../dist/research-tennis-meta');
const provider='Rallybook tennis snapshot';
const people=[['player/a','Alice'],['player/b','Beth']];
const events=[['Brisbane','AU','2025','women','singles','WTA 500','HARD']];
const card=['te-1','2025-01-02','19:00',0,1,0,'Q-R16',2,0,[[6,2],[6,4]]];
const asset={schema:1,sport:'tennis',provider,events,people,matches:[card]};
const r={provider,id:'te-1',date:card[1],time:card[2],a:'Alice',b:'Beth',ak:'player/a',bk:'player/b',
 score:[2,0],periods:card[9],league:'Brisbane',gender:'women',discipline:'singles',surface:'HARD',quotes:[{}]};
const newer=[{...r,date:'2026-04-08',id:'te-10'}];
const add=matches=>M.merge(newer,{...asset,matches});
const edit=overrides=>Object.assign([...card],overrides);
const [joined]=M.merge([r],asset);
assert.equal(joined.level,'WTA 500');
assert.equal(joined.round,'Q-R16');
assert.equal(joined.quotes,r.quotes);
assert.equal(r.level,undefined);
assert.equal(add([card])[1].surface,'HARD');
assert.equal(add([card])[1].quotes.length,0);
for(const bad of [{1:'2025-02-30'},{3:1},{4:-2},{6:'invented'},{7:3},{9:[[5,1],[6,4]]},{9:[[5,7],[6,1]]}]){
 assert.equal(add([edit(bad)]).length,1);
}
assert.equal(add([card,card]).length,1);
assert.equal(add([card,edit({0:'te-2',2:'19:15',3:1,4:0,7:0,8:2,9:[[2,6],[4,6]]})]).length,1);
for(const stale of [{time:'19:05'},{ak:'player/other'},{score:[2,1]},{periods:[[6,4],[6,4]]}]){
 assert.equal(M.merge([{...r,...stale}],asset)[0].level,'');
}
assert.equal(M.merge([{...r,provider:'LiveTennisAPI',league:'W35 Pune'}],asset)[0].level,'ITF W35');
assert.equal(M.merge([{...r,provider:'LiveTennisAPI',league:'M25 Pune'}],asset)[0].level,'');
assert.throws(()=>M.merge([r],{...asset,sport:'football'}));
const archive=name=>JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(__dirname,'../dist/research-data/'+name+'.json.gz'))));
const current=C.normalize(archive('deep-tennis'),'tennis').rows;
const rows=M.merge(current,archive('player-tennis'));
assert.equal(rows.length,new Set(rows.map(x=>JSON.stringify([x.provider,x.id]))).size);
assert.ok(rows.length>current.length);
assert.ok(rows.every(x=>x.periods.length===x.score[0]+x.score[1]));
assert.ok(rows.filter(x=>x.level==='ITF M25').every(x=>x.gender==='men'&&/^M25 /.test(x.league)));
for(const level of ['WTA 500','ATP 500','ATP Masters 1000','ITF M25','ITF W35','Grand Slam']){
 assert.ok(rows.some(x=>x.level===level&&x.discipline==='singles'&&x.round),level);
}
for(const surface of ['GRASS','HARD','CLAY'])assert.ok(rows.some(x=>x.surface===surface&&x.level==='Grand Slam'));
console.log('Verified',rows.length,'tennis results from',rows.at(-1).date,'to',rows[0].date);
