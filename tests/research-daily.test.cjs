// Read-only daily status, independent of the historical result importer.
const fs=require('node:fs');
const vm=require('node:vm');
const test=require('node:test');
const assert=require('node:assert/strict');
const html=fs.readFileSync('dist/sports-research.html','utf8');
const grab=(a,b)=>html.slice(html.indexOf(a),html.indexOf(b,html.indexOf(a)));
const api=vm.runInNewContext([
 "const day=t=>new Date(t).toISOString().slice(0,10);",
 html.match(/^function rxOddsTime.*$/m)[0],
 grab('function hm58Stamp(', 'async function hm58Read('),
 grab('function snapshotResearchRows(', 'let liveResearchEpoch='),
 grab('function parseResearchRelease(', 'async function checkResearchUpdate('),
 grab('function la61Release(', 'function la61Row('),
 '({researchDailyBoard,hm58Summarize,parseResearchRelease})'
].join('\n'));
const date='2025-02-03',at=date+'T12:00:00Z',now=Date.parse(at)+45000;
const entry={date,id:'lta-tennis-1',provider:'LiveTennisAPI',start:date+'T09:00:00Z',checkedAt:at,status:'completed'};
const live={schema:1,date,sport:'tennis',provider:entry.provider,scope:{endpoint:'/fixtures'},matches:[entry],checkedAt:at};
test('only a missing tennis board may fall back to the same-day supplemental status feed',async()=>{
 const read=(status,doc)=>async path=>{
   if(path==='daily/dates/'+date+'.json.gz')throw Object.assign(Error('HTTP '+status),{status});
   assert.equal(path,'live-tennis-daily/tennis/'+date+'.json.gz');
   return doc;
 };
 const load=(status,doc)=>api.researchDailyBoard('tennis',date,read(status,doc));
 const doc=await load(404,live);
 const summary=api.hm58Summarize(doc,'tennis',date,now);
 assert.equal(summary.source,'LiveTennisAPI');
 assert.equal(summary.connection,'partial');
 assert.equal(summary.validRows,1);
 assert.equal(summary.completed,1);
 assert.equal(doc.matches[0][6],undefined,'do not infer a winner');
 for(const status of [401,403,429,500,503])await assert.rejects(load(status,live),/HTTP/);
 for(const patch of [{date:'2025-02-04'},{provider:'other'},{sport:'football'}])
  await assert.rejects(load(404,{...live,...patch}),/INVALID_TENNIS_SUPPLEMENT/);
 const bad=await load(404,{...live,matches:[entry,entry,{...entry,id:'lta-tennis-2',start:date+'T13:00:00Z'}]});
 assert.equal(api.hm58Summarize(bad,'tennis',date,now).validRows,0);
});
test('report attempts separately from publication and accept both release responses',()=>{
 const board={sport:'football',date,matches:[],attemptedAt:at,connectionStatus:'partial'};
 const state=api.hm58Summarize(board,'football',date,now);
 assert.equal(state.state,'UNKNOWN');
 assert.equal(state.attemptedAt,new Date(at).toISOString());
 const d={commit:'a'.repeat(40),engine:'github-actions',sourceUpdatedAt:at};
 assert.deepEqual(api.parseResearchRelease({...d,status:'served'},now),
  api.parseResearchRelease({...d,sourceUpdatedAt:null,status:'active',proof:{sourceUpdatedAt:at}},now));
 assert.throws(()=>api.parseResearchRelease({...d,status:'active'},now),/INVALID_SOURCE_TIMESTAMP/);
});
