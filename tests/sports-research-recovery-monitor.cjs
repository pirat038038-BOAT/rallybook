const assert=require('node:assert/strict'),H=require('../dist/sports-research-recovery-monitor.js'),P=require('../dist/sports-research-performance.js');
const at='2026-12-03T14:20:00Z',src='https://scores24.live/en/basketball/m-a-b',r={id:'scores24-basketball-123',provider:'Scores24',gender:'men',discipline:'teams',competition:'NBA',source:src,aKey:'A',bKey:'B',date:'2026-12-01',start:'2026-12-01T10:00:00+07:00',status:'completed',score:[90,80],winner:1};
const proof={basis:'exact_scores24_basketball_category',provider:'Scores24',category:'NBA',source:src,sourceMatchId:r.id,tableKey:'Scores24|basketball|nba',checkedAt:at},tag={...r,fieldEvidence:{gender:proof}};
const doc=(matches,sport='basketball')=>({sport,generatedAt:at,matches});
const a=H.audit(doc([tag]),'basketball',P);
assert.equal(a.raw,1);assert.equal(a.accepted,1);assert.equal(a.tagged,1);assert.equal(a.consistent,1);assert.equal(a.acceptedTagged,1);
const b=H.audit(doc([{...tag,gender:'women'}]),'basketball',P);
assert.equal(b.inconsistent,1);assert.equal(b.acceptedInconsistent,1);
assert.equal(H.audit(doc([{...tag,status:'scheduled'}]),'basketball',P).rejectedTagged,1);
assert.equal(H.audit(doc([tag,tag]),'basketball',P).acceptedTagged,0);
assert.equal(H.audit(doc([r]),'basketball',P).tagged,0);
const bad={...r,id:'scores24-badminton-123',gender:'mixed',discipline:'doubles',source:'https://scores24.live/en/badminton/m-a-b',score:[2,0],competition:'Cup, XD'};
const bp={basis:'exact_retained_badminton_category',provider:'Scores24',category:'Cup, XD',source:bad.source,sourceMatchId:bad.id,leagueSlug:'cup',checkedAt:at};
const d=H.audit(doc([{...bad,fieldEvidence:{gender:bp,discipline:bp}}],'badminton'),'badminton',P);
assert.equal(d.tagged,1);assert.equal(d.consistent,1);
const io={gz:p=>{if(p.includes('basketball'))return doc([tag]);throw Error('missing')}};
const h=H.build(io,P,at);assert.equal(h.daily.length,1);assert.equal(h.errors.length,3);assert.equal(H.rows(h,'football')[0].raw,null);assert.equal(H.rows(h,'basketball')[0].acceptedConsistent,1);
const h2=H.build(io,P,'2026-12-03T15:00:00Z',h);assert.equal(h2.daily.length,1);
const h3=H.build(io,P,'2026-12-03T17:00:00Z',h2);assert.equal(h3.daily.length,2);
assert.throws(()=>H.build(io,P,at,h3));assert.throws(()=>H.rows(h,'tennis'));
assert.throws(()=>H.validate({...h,daily:[h.daily[0],h.daily[0]]}));
let long=null;for(let i=0;i<35;i++)long=H.build(io,P,new Date(Date.UTC(2026,0,i+1,12)).toISOString(),long);
assert.equal(long.daily.length,30);assert.equal(long.daily[0].day,'2026-01-06');
assert.equal(H.rows(h,'basketball')[0].tagCoveragePct,100);
assert.equal(H.rows(h,'basketball')[0].status,'tagged_observed');
assert.equal(H.rows(h,'volleyball')[0].status,'unavailable');
console.log('26 recovery monitor assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const B=require('../scripts/build-research-auto-analysis.cjs'),r=B.assemble(Date.parse(at)),h=r.recoveryMonitor;assert.ok(h);assert.equal(h.daily.length,1);assert.deepEqual(h.errors,[]);
 const rows=H.rows(h);assert.equal(rows.length,4);
 for(const x of rows){const s=r.sports.find(v=>v.sport===x.sport);assert.equal(x.raw,s.archiveQuality.reduce((n,v)=>n+v.raw,0));assert.equal(x.accepted,s.archiveQuality.reduce((n,v)=>n+v.accepted,0))}
 assert.ok(Buffer.byteLength(JSON.stringify(r))<=900000);console.log('RC32 observed recovery provenance',JSON.stringify(rows));
}
