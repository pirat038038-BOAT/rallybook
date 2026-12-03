const assert=require('node:assert/strict'),F=require('../dist/sports-research-football.js'),P=require('../dist/sports-research-performance.js'),M=require('../dist/sports-research-models.js');
const start='2026-11-02T12:00:00Z',id='espn-football-42',key='ESPN|soccer/eng.1|2026';
const row={id,provider:'ESPN',date:'2026-11-02',start,aId:'11',bId:'12',aKey:'A',bKey:'B',a:'A',b:'B',gender:'men',status:'completed',score:[2,1],winner:1,tableKeys:[key],matchMetadata:{provider:'ESPN',eventId:'42',teamIds:['11','12'],start,homeAwayVerified:true,neutralSite:false,regulationHalves:{basis:'ESPN explicit period IDs, regulation final',periods:[1,2],scores:[[1,1],[1,0]]}},preKickoffRanks:{basis:'observed_pre_kickoff',tableKey:key,checkedAt:'2026-11-01T12:00:00Z',source:'ESPN',scope:'League',season:'2026',teamIds:['11','12'],ranks:[2,5],start,matchId:id}};
const a=F.adapt({sport:'football',matches:[row]},P);assert.equal(a.rows.length,1);assert.equal(a.counts.rank,1);assert.equal(a.rows[0].goalsA,2);
assert.equal(F.adapt({sport:'football',matches:[{...row,matchMetadata:{...row.matchMetadata,teamIds:['12','11']}}]},P).rows.length,0);
assert.equal(F.adapt({sport:'football',matches:[{...row,matchMetadata:{...row.matchMetadata,neutralSite:null}}]},P).rows.length,0);
assert.equal(F.adapt({sport:'football',matches:[{...row,preKickoffRanks:{...row.preKickoffRanks,checkedAt:start}}]},P).rows[0].ranks,null);
assert.equal(F.adapt({sport:'football',matches:[{...row,score:[3,1]}]},P).rows.length,0);
const scope=F.scopes(a.rows)[0].key,v=F.venue(a.rows,{scope,team:'A',before:'2026-11-03'});assert.equal(v.groups[0].w,1);assert.equal(v.rankGroups[0].w,1);assert.equal(F.venue(a.rows,{scope,team:'B',before:'2026-11-03'}).groups[1].l,1);
assert.equal(F.venue([{...a.rows[0],neutral:true}],{scope,team:'A',before:'2026-11-03'}).groups[2].n,1);
assert.equal(F.venue(a.rows,{scope,team:'A',before:'2026-11-02'}).n,0);
const p=F.dist(1.5,1.1,0),c=F.dist(1.5,1.1,-.1);assert.ok(Math.abs(p.reduce((s,v)=>s+v,0)-1)<1e-10);assert.ok(c[1]>p[1]);assert.equal(F.dist(8,8,.15),null);
const rows=Array.from({length:100},(_,i)=>({...a.rows[0],id:'m'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),goalsA:i%3,goalsB:i%2}));
const q={scope,from:'2026-01-01',split:'2026-03-12',to:'2026-04-10'},r=F.test(rows,q,M);
assert.equal(r.testN,30);assert.equal(r.trainN,50);assert.equal(r.models.length,2);assert.ok(r.base.every((v,i)=>v.id===r.corrected[i].id&&v.y===r.corrected[i].y));
const changed=F.test(rows.map(v=>v.date>=q.split?{...v,goalsA:7,goalsB:0}:v),q,M);assert.equal(changed.rho,r.rho);assert.equal(JSON.stringify(changed.corrected[0].p),JSON.stringify(r.corrected[0].p));
assert.equal(F.test(rows.map(v=>({...v,neutral:true})),q,M).testN,0);
console.log('22 football evidence/model assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){const fs=require('node:fs'),zlib=require('node:zlib'),doc=JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/sports-detail/football/history.json.gz'))),r=F.adapt(doc,P);assert.ok(r.counts.base>0);assert.equal(r.rows.length,r.counts.league);console.log('Football evidence',JSON.stringify(r.counts));for(const s of F.scopes(r.rows).slice(0,3)){const dates=r.rows.filter(v=>JSON.stringify([v.gender,v.tableKey])===s.key).map(v=>v.date).sort(),from=dates[0],to=dates.at(-1),split=dates[Math.floor(dates.length*.7)];if(from<split&&split<=to){const t=F.test(r.rows,{scope:s.key,from,split,to},M);console.log(s.label,'train',t.trainN,'test',t.testN,'rho',t.rho)}}}
