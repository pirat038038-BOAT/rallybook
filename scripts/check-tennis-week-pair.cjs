const fs=require('fs'),assert=require('node:assert/strict'),vm=require('vm'),z=require('zlib');
const c={window:{}};vm.runInNewContext(fs.readFileSync('dist/rankings-view.js','utf8'),c);
const R=c.window.RallybookRankings;
const cache=new Map();
function read(path){
 if(!cache.has(path)){
  const b=fs.readFileSync('dist/'+path);
  cache.set(path,JSON.parse(path.endsWith('.gz')?z.gunzipSync(b):b));
 }
 return cache.get(path);
}
(async()=>{
 const ref='2026-11-30',week='2026-12-14';
 for(const type of Object.keys(R.typeNames)){
  const data=(await R.load(read,{ref,week,type})).data;
  const reverse=(await R.load(read,{ref:week,week:ref,type})).data;
  const back=new Map(reverse.players.map(p=>[p.url,p]));
  const both=data.players.filter(p=>p.rank&&p.previousRank);
  assert(both.length>0);
  for(const p of both){
   assert.equal(p.previousDate,ref);assert.equal(p.rankDate,week);
   assert.equal(p.movement.delta,p.previousRank-p.rank);
   assert(p.movement.delta===-back.get(p.url).movement.delta);
   if(p.pointsChange!=null)assert.equal(p.pointsChange,p.points-p.previousPoints);
  }
  console.log(type,both.length,'/',data.players.length);
 }
 const m=read('ranking-history.json'),type='men-singles',pub=m.types[type].publications[ref];
 for(const patch of [null,{gender:'women'},{discipline:'doubles'}]){
  const load=key=>key!==pub.path?read(key):patch&&{...read(key),...patch};
  const {data}=await R.load(load,{ref,week,type});
  assert(data.players.every(p=>p.movement.delta===null&&p.previousRank===null&&p.pointsChange===null));
 }
 const wta=(await R.load(read,{ref,week:'2026-12-21',type:'women-singles'})).data.players;
 assert(wta.some(p=>p.rank&&p.previousRank));
 for(const p of wta)assert.equal(p.movement.delta,p.rank&&p.previousRank?p.previousRank-p.rank:null);
 console.log('PASS signed, nonconsecutive dates, reversal, partial WTA, missing and incompatible publications');
})().catch(e=>{console.error(e);process.exitCode=1});
