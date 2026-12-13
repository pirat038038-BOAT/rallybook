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
console.log('Profile audit unit fixtures passed');
