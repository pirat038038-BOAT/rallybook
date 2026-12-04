const assert=require('node:assert/strict'),V=require('../dist/sports-research-metadata.js'),P=require('../dist/sports-research-performance.js');
const r={provider:'ESPN',id:'espn-basketball-1',gender:'',discipline:'teams',aId:'10',bId:'20',aKey:'A',bKey:'B',a:'A',b:'B',date:'2026-12-01',start:'2026-12-01T10:00:00+07:00',status:'completed',score:[80,70],winner:1},d={...r,gender:'men'};
const cmp=x=>V.compare(r,x,'basketball').status;
assert.equal(cmp(d),'candidate');assert.equal(cmp({...d,bId:'30'}),'identity_mismatch');assert.equal(cmp({...d,start:'2026-12-01T10:01:00+07:00'}),'identity_mismatch');assert.equal(cmp({...d,score:[81,70]}),'result_or_source_conflict');assert.equal(cmp({...d,sourceConflicts:true}),'result_or_source_conflict');assert.equal(cmp({...d,statusDetail:'forfeit'}),'result_or_source_conflict');assert.equal(cmp({...d,gender:''}),'no_explicit_scope');
const c={provider:'ESPN',feed:'basketball/nba',seasonYear:2026,tableKey:'ESPN|basketball/nba|2026',teamIds:['10','20']};
assert.equal(V.compare(r,{...r,sourceContexts:[c]},'basketball').gender,'men');assert.equal(cmp({...d,gender:'women',sourceContexts:[c]}),'scope_conflict');assert.equal(cmp({...r,sourceContexts:[{...c,teamIds:['20','10']}]}),'no_explicit_scope');assert.equal(V.compare({...r,gender:'invalid'},d,'basketball').status,'invalid_existing_scope');
const doc={sport:'basketball',matches:[r]},read=rows=>()=>({sport:'basketball',date:r.date,matches:rows}),dates=[r.date];
const a=V.audit(doc,'basketball',dates,read([d]),P);
assert.equal(a.baselineAccepted,0);assert.equal(a.previewAccepted,1);assert.equal(a.eligibleAdditional,1);assert.equal(a.examples[0].eligible,true);assert.equal(r.gender,'');
assert.equal(V.audit(doc,'basketball',dates,read([d,d]),P).groups[0].status.ambiguous_daily_identity,1);
assert.equal(V.audit({...doc,matches:[r,r]},'basketball',dates,read([d]),P).eligibleAdditional,0);
assert.equal(V.audit(doc,'basketball',[],read([d]),P).groups[0].status.no_indexed_observation,1);
assert.equal(V.audit(doc,'basketball',dates,()=>{throw Error('missing')},P).groups[0].status.daily_unread,1);
const b={...r,provider:'Scores24',id:'bad1',discipline:'',gender:''},bd={...b,gender:'mixed',discipline:'doubles'};
assert.equal(V.compare(b,bd,'badminton').discipline,'doubles');assert.equal(V.compare(b,{...bd,discipline:''},'badminton').status,'no_explicit_scope');
console.log('22 local metadata reconciliation assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){const r=require('../scripts/build-research-auto-analysis.cjs').generateMetadata(Date.parse('2026-12-03T14:20:00Z'));assert.equal(r.sports.length,4);assert.ok(r.sports.every(v=>v.previewAccepted===v.baselineAccepted+v.eligibleAdditional&&v.readDays<=v.selectedDays&&v.examples.length<=30));assert.ok(Buffer.byteLength(JSON.stringify(r))<100000);console.log('Actual metadata recovery preview',JSON.stringify(r.sports.map(({sport,raw,missing,baselineAccepted,previewAccepted,eligibleAdditional,candidateCount,selectedDays,readDays})=>({sport,raw,missing,baselineAccepted,previewAccepted,eligibleAdditional,candidateCount,selectedDays,readDays}))));}
