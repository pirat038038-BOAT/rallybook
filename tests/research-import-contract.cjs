// Exercise the production import boundaries, including consumers sharing one network response.
const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const html=require('node:fs').readFileSync('dist/sports-research.html','utf8');
function chunk(start,end){
 const i=html.indexOf(start),j=html.indexOf(end,i);
 assert(i>=0&&j>i,start);
 return html.slice(i,j);
}
test('only concurrent consumers need copies and failures leave no cached data',async()=>{
 let reads=0,copies=0;
 const api=vm.runInNewContext(chunk(' const researchPendingReads=', 'const researchTeamClock=')+';({get})',{
  $:()=>null,performance,structuredClone:x=>{copies++;return structuredClone(x)},
  readResearchSource:async path=>{reads++;if(path==='fail')throw Error('offline');return {rows:[1]}}
 });
 await api.get('one');
 assert.equal(copies,0);
 const [a,b]=await Promise.all([api.get('one'),api.get('one')]);
 a.rows.push(2);
 assert.deepEqual(b.rows,[1]);
 assert.equal(reads,2);
 assert.equal(copies,2);
 await assert.rejects(api.get('fail'),/offline/);
 await assert.rejects(api.get('fail'),/offline/);
 assert.equal(reads,4);
});

const date='2025-03-01';
const environment={
 today:date,autoImportSports:['tennis'],validDate:d=>d===date,day:()=>date,researchArchiveLimit:()=>500,
 estimateTennisIndex:()=>null,norm:x=>String(x??'').trim(),conflict:x=>!!x,bad:/retired/i,genderGroup:x=>x,
 tennisSurfaceEvidence:()=>({}),verifiedRank:()=>null,tennisRankURL:()=>'',tennisListingObservation:()=>null,
 tennisTourLevel:()=>({}),clean:r=>r,tennisRankEnrich:async()=>({failures:[]})
};
const api=vm.runInNewContext(chunk('function tennisVerifiedSets(', 'function verifiedRank(')+
 chunk('function tennisScorePair(', 'function closedRows(')+chunk('async function collectAutoImport(', 'let autoImportEpoch=')+
 ';({collectAutoImport})',environment);
const fixture=['M','14:00','E','A','B','completed',1,'6-4 6-3',null,null,'singles',null,null,null,null,'men',{resultSummary:[2,0],participantKeys:['A','B']}];
const collect=(matches,count=matches.length)=>api.collectAutoImport('tennis',date,date,async path=>{
 if(path==='daily/index.json')return {dates:{[date]:{matches:count}}};
 if(path==='daily/upcoming-registry.json')return {events:{E:{title:'Open'}},players:{A:{name:'Anne'},B:{name:'Blair'}}};
 if(path==='daily/dates/'+date+'.json.gz')return {date,matches};
 throw Error('Unexpected '+path);
},undefined,undefined,undefined,true);
test('an incomplete or overfilled day cannot replace the indexed snapshot',async()=>{
 for(const n of [0,2])await assert.rejects(collect([fixture],n),/TENNIS_COUNT_MISMATCH/);
});
test('winner, participant order, final summary and set scores must agree',async()=>{
 const change=(i,x)=>fixture.map((v,j)=>j===i?x:v);
 const cases=[change(6,2),change(7,'6-4 3-6'),change(7,'6-4 6-3 2-6'),change(7,'unknown'),
  ...[{participantKeys:['B','A']},{matchFields:{matchId:'Other'}},{winner:2},{resultSummary:[2,1]}].map(meta=>change(16,meta))];
 const v=await collect([fixture,change(5,'scheduled'),...cases]);
 assert.equal(v.rows.length,1);
 assert.equal(v.feeds[0].pending,1);
 assert.equal(v.feeds[0].invalid,cases.length);
 assert.equal(v.feeds[0].accepted,1);
 assert.equal(v.feeds[0].duplicates,0);
 const decider=change(7,'6-4 3-6 10-3');
 decider[16]={resultSummary:[2,1]};
 assert.equal((await collect([decider])).rows.length,1);
 decider[16]={};
 assert.equal((await collect([decider])).rows.length,0);
});
