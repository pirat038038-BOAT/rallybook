const assert=require('node:assert/strict'),V=require('../dist/sports-research-route.js'),P=require('../dist/sports-research-performance.js');
const r={provider:'ESPN',id:'espn-basketball-123',gender:'',aId:'10',bId:'20',aKey:'A',bKey:'B',a:'A',b:'B',date:'2026-12-01',start:'2026-12-01T10:00:00+07:00',checkedAt:'2026-12-01T13:00:00+07:00',status:'completed',score:[90,80],winner:1,source:'https://www.espn.com/nba/game/_/gameId/123',tableKeys:['ESPN|basketball/nba|2026']};
const p=x=>V.proof(x,'basketball');
assert.equal(p(r).gender,'men');assert.equal(p({...r,source:'https://www.espn.com/wnba/game/_/gameId/123',tableKeys:['ESPN|basketball/wnba|2026']}).gender,'women');
assert.equal(p({...r,source:r.source+'4'}).status,'no_exact_event_route');assert.equal(p({...r,source:r.source.replace('www.espn.com','www.espn.com.example.org')}).status,'no_exact_event_route');
assert.equal(p({...r,tableKeys:[]}).status,'no_matching_feed_key');assert.equal(p({...r,tableKeys:[...r.tableKeys,'ESPN|basketball/wnba|2026']}).status,'conflicting_feed_key');
assert.equal(p({...r,gender:'women'}).status,'nonblank_gender');assert.equal(p({...r,sourceConflicts:true}).status,'not_confirmed');assert.equal(p({...r,bId:'10'}).status,'invalid_identity');assert.equal(p({...r,checkedAt:'bad'}).status,'invalid_identity');
assert.equal(V.proof(r,'football').status,'unsupported_provider');
const doc={sport:'basketball',matches:[r]},a=V.audit(doc,'basketball',P);
assert.equal(a.baselineAccepted,0);assert.equal(a.previewAccepted,1);assert.equal(a.eligibleAdditional,1);assert.equal(r.gender,'');
assert.equal(V.audit({...doc,matches:[r,r]},'basketball',P).eligibleAdditional,0);assert.equal(V.audit({...doc,matches:[{...r,winner:2}]},'basketball',P).eligibleAdditional,0);
console.log('17 exact route audit assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){const r=require('../scripts/build-research-auto-analysis.cjs').generateRoute(Date.parse('2026-12-03T14:20:00Z'));assert.equal(r.rows.length,2);assert.ok(r.rows.every(v=>v.previewAccepted===v.baselineAccepted+v.eligibleAdditional));console.log('Actual event route audit',JSON.stringify(r.rows.map(({examples,...v})=>v)))}
