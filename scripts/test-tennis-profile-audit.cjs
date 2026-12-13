// Run: node scripts/test-tennis-profile-audit.cjs
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path'),ctx={window:{}};
vm.createContext(ctx);vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/tennis-profile-audit.js'),'utf8'),ctx);
const a=ctx.window.RallybookProfileAudit;
assert.equal(a.valid('birthDate','2026-02-30','2026-12-13'),false);
assert.equal(a.valid('photo','portraits/unknown.svg','2026-12-13'),false);
assert.equal(a.aggregate([],false).total,null);
assert.equal(a.aggregate([{status:{photo:true}},{status:{photo:false}}]).fields.photo.to90,1);
assert(a.csv([['=1+1']]).includes("'=1+1"));
const almost=a.aggregate(Array.from({length:459},(_,i)=>({status:{birthDate:i<413}}))).fields.birthDate;
assert.equal(almost.to90,1);assert.equal(almost.met90,false);assert.equal(almost.pct,89.97);
const all={photo:true,birthDate:true,country:true,heightCm:true,weightKg:true,hand:true,careerHigh:true,history:true,archiveBest:false};
assert.equal(a.aggregate([{status:all}]).complete,1);
assert.equal(a.aggregate([{status:{birthDate:true}}]).fields.heightCm.unknown,1);

const h=(day,n,available,hour='12')=>({day,checkedAt:day+'T'+hour+':00:00Z',profiles:n,allFiveAvailable:0,available:Object.fromEntries(['birthDate','country','heightCm','weightKg','hand'].map(k=>[k,available]))});
const hrows=[h('2026-12-01',100,20,'08'),h('2026-12-01',100,22),h('2026-12-07',100,24),h('2026-12-08',120,24),h('2026-12-09',100,110)];
assert.equal(a.normalizeHistory(hrows).length,3);
assert.equal(a.normalizeHistory(hrows)[0].available.heightCm,22);
assert.equal(a.historySeries(hrows,'week',30).length,2);
assert.equal(a.historySeries(hrows,'month',30)[0].day,'2026-12-08');
assert.equal(a.coveragePct(413,459),89.97);
assert.equal(a.coveragePct(0,0),null);
assert.equal(a.sourceRows({bad:{fields:{heightCm:{observed:1,selected:2,conflicted:0,alreadyPresent:0,corroborated:0}}}},'heightCm').length,0);
assert(a.historySVG(a.historySeries(hrows),'heightCm').includes('90%'));

console.log('Profile audit unit fixtures passed');
