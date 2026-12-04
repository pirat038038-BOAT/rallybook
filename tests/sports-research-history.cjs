const assert=require('node:assert/strict');
const H=require('../dist/sports-research-history.js');
const date='2026-12-03',p={name:'=A'},b={name:'B'},events={e:{title:'ITF',country:'Thailand',gender:'women',surface:'Hard'}};
const tennis={date,players:{'women:1':p,'women:2':b},events,matches:[['te-1','09:30','e','women:1','women:2','completed',1,'6:2 6:2',[1.8,2.1],'','singles',null,date,[],[],'women']]};
const day=H.parseDay('tennis',date,tennis);
assert.equal(day.rows.length,1);assert.equal(day.rows[0].aId,'women:1');assert.equal(day.rows[0].priceState,'complete');
assert.equal(H.filter(day.rows,{gender:'women',country:'thai',surface:'hard',search:'women:1'}).length,1);
assert.equal(H.filter(day.rows,{gender:'men'}).length,0);
assert.equal(H.csv(day.rows).includes('"\'=A"'),true);
assert.equal(H.pathFor('tennis',date),'daily/dates/2026-12-03.json.gz');
assert.equal(H.datesFor('2026-11-30',date).length,4);
assert.throws(()=>H.datesFor('2026-11-01',date));
assert.throws(()=>H.parseDay('tennis','2026-12-02',tennis));
assert.equal(H.reconcile([day,day]).duplicates,2);
assert.equal(H.reconcile([day,day]).rows.length,0);
const football={sport:'football',date,matches:[{id:'espn-1',date,a:'A',b:'B',provider:'ESPN',score:[0,0],status:'completed',prices:[1.5,null],time:'20:00',country:'England'},{id:'bad',date:'2026-12-02',a:'A',b:'B',provider:'ESPN'}]};
const f=H.parseDay('football',date,football);
assert.equal(f.rejected,1);assert.equal(f.rows[0].score,'0 : 0');assert.equal(f.rows[0].priceState,'partial');
football.matches[0].sourceConflicts=['score'];
const c=H.parseDay('football',date,football).rows[0];
assert.equal(c.priceState,'unknown');assert.equal(H.csv([c]).includes('0 : 0'),false);
assert.equal(H.reconcile([f,{...f,rows:[{...f.rows[0],provider:'Other'}]}]).rows.length,2);
assert.throws(()=>H.pathFor('../foo',date));
console.log('19 history explorer assertions passed');
// Actual tracked snapshot smoke test, no provider network.
if(process.env.RESEARCH_REAL_ARCHIVE==='1'){
 const fs=require('node:fs'),zlib=require('node:zlib');
 for(const sport of ['tennis','football','basketball','volleyball','badminton']){
  const raw=fs.readFileSync('dist/'+H.pathFor(sport,date));
  const doc=JSON.parse(zlib.gunzipSync(raw));
  const r=H.parseDay(sport,date,doc);
  assert.equal(r.inputCount,doc.matches.length);
  assert.ok(r.rows.length>0,sport+' no parseable records');
  assert.equal(r.rows.length+r.rejected,r.inputCount);
  console.log(sport,r.inputCount,r.rows.length,r.rejected);
 }
}
