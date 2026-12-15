'use strict';
const assert=require('node:assert/strict');
const {createResourceLoader,requiredResources}=require('../dist/football-league-center.js');
async function main(){
 assert.deepEqual(requiredResources('Overview'),[]);
 assert.deepEqual(requiredResources('Daily'),[]);
 assert.deepEqual(requiredResources('Upcoming'),[]);
 assert.deepEqual(requiredResources('Standings'),['history','tables']);
 assert.deepEqual(requiredResources('Coverage'),['history','tables']);
 assert.deepEqual(requiredResources('Player Center'),['history']);
 let now=0,calls=0,invalid=true;
 const loader=createResourceLoader(async key=>{calls++;if(key==='bad'&&invalid)return null;return {key}},{ttl:100,capacity:2,concurrency:2,clock:()=>now});
 const same=await Promise.all([loader.read('a'),loader.read('a')]);
 assert.equal(calls,1);assert.equal(same[0],same[1]);assert.equal(loader.stats().shared,1);
 await loader.read('a');assert.equal(calls,1);assert.equal(loader.stats().hits,1);
 now=100;await loader.read('a');assert.equal(calls,2);
 await loader.read('b');await loader.read('c');assert.equal(loader.stats().cached,2);
 await loader.read('a');assert.equal(calls,5);
 let rejected=false;try{await loader.read('bad',v=>v!==null)}catch{rejected=true}
 assert.equal(rejected,true);invalid=false;await loader.read('bad',v=>v!==null);
 assert.equal(loader.stats().errors,1);
 let active=0,peak=0;
 const pool=createResourceLoader(async key=>{active++;peak=Math.max(peak,active);await Promise.resolve();active--;return key},{concurrency:4});
 const days=Array.from({length:14},(_,i)=>'day'+i);
 await Promise.all(days.map(d=>pool.read(d)));
 assert.equal(pool.stats().requests,14);
 await Promise.all(days.map(d=>pool.read(d)));
 assert.equal(pool.stats().requests,14);assert.equal(pool.stats().hits,14);assert.equal(peak<=4,true);
 assert.equal(pool.stats().peak,4);
 console.log('Performance regression passed: 28 board reads, 14 fetches, max concurrency 4; lazy view dependency checks passed');
}
module.exports=main;if(require.main===module)main().catch(e=>{console.error(e);process.exitCode=1});
