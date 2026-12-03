const assert=require('node:assert/strict'),G=require('../dist/sports-research-glicko.js'),M=require('../dist/sports-research-models.js');
const s={mu:0,phi:200/G.scale,sigma:.06,n:0,last:null},op=(r,rd)=>({mu:(r-1500)/G.scale,phi:rd/G.scale});
const r=G.update(s,[{op:op(1400,30),score:1},{op:op(1550,100),score:0},{op:op(1700,300),score:0}]);
assert.ok(Math.abs(1500+G.scale*r.mu-1464.06)<.02);
assert.ok(Math.abs(G.scale*r.phi-151.52)<.02);
assert.ok(Math.abs(r.sigma-.05999)<.00002);
const e=G.create();e.begin('2026-11-01');assert.equal(e.predict('A','B'),.5);e.record('A','B',1);assert.equal(e.predict('A','B'),.5);e.begin('2026-11-02');assert.ok(e.predict('A','B')>.5);assert.ok(Math.abs(e.predict('A','B')+e.predict('B','A')-1)<1e-12);
e.record('A','B',2);const ratings=e.finish();assert.equal(ratings.length,2);assert.equal(ratings[0].n,2);
assert.throws(()=>e.begin('2026-10-31'));
const scope=JSON.stringify(['X','men','teams']),q={sport:'basketball',scope,from:'2026-01-01',split:'2026-02-10',to:'2026-03-01',recent:5,surface:'',advanced:true};
const rows=Array.from({length:60},(_,i)=>({id:'m'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),provider:'X',gender:'men',discipline:'teams',aKey:'A',bKey:'B',a:'A',b:'B',winner:i%3?1:2}));
const b=M.compare(rows,q,G);
assert.equal(b.models.length,7);assert.equal(b.testN,20);assert.equal(b.weightN,35);assert.ok(Math.abs(b.weights.reduce((a,b)=>a+b,0)-1)<1e-12);
assert.ok(b.models.every(m=>m.rows.every((v,i)=>v.id===b.models[0].rows[i].id&&v.y===b.models[0].rows[i].y)));
const modified=rows.map(v=>v.date>=q.split?{...v,winner:3-v.winner}:v),c=M.compare(modified,q,G);
assert.equal(JSON.stringify(c.weights),JSON.stringify(b.weights));assert.equal(JSON.stringify(c.models.map(m=>m.rows[0].p)),JSON.stringify(b.models.map(m=>m.rows[0].p)));
assert.equal(M.compare(rows,{...q,sport:'football'},G).models.length,6);
assert.equal(M.compare(rows,{...q,split:'2026-01-06'},G).weights[0],1/3);
assert.equal(M.sheets(b).length,6);assert.equal(b.ratings.length,2);assert.throws(()=>M.compare(rows,q));
console.log('22 advanced model assertions passed');
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const fs=require('node:fs'),zlib=require('node:zlib'),P=require('../dist/sports-research-performance.js'),E=require('../dist/sports-research-tennis-elo.js');
 for(const sport of ['football','basketball','volleyball','badminton','tennis']){
 const p=sport==='tennis'?P.fromTennis(['2026-11-27','2026-11-28','2026-11-29','2026-11-30','2026-12-01','2026-12-02'].map(date=>E.adapt(JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/daily/dates/'+date+'.json.gz'))),date))):P.fromSports(JSON.parse(zlib.gunzipSync(fs.readFileSync('dist/sports-detail/'+sport+'/history.json.gz'))),sport);
 const scope=P.scopes(p.rows)[0].key,dates=p.rows.filter(x=>JSON.stringify([x.provider,x.gender,x.discipline])===scope).map(x=>x.date).sort(),from=dates[0],to=dates.at(-1),split=dates[Math.floor(dates.length*.6)];
 if(from<split&&split<=to){const result=M.compare(p.rows,{sport,scope,from,split,to,recent:10,surface:'',advanced:true},G);assert.ok(result.count>0);assert.ok(result.ratings.every(v=>Number.isFinite(v.rating)&&Number.isFinite(v.rd)&&v.rd>0));console.log(sport,'eligible',result.testN,'rated IDs',result.ratings.length,'weight training',result.weightN)}
 }
}
