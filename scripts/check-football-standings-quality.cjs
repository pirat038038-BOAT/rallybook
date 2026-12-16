'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const ui=require('../dist/football-standings-quality.js'),builder=require('./build-football-standings-quality.cjs');
const root=path.resolve(__dirname,'..'),html=fs.readFileSync(path.join(root,'dist/football-standings.html'),'utf8');
const now=Date.parse('2026-12-16T12:00:00Z'),key='ESPN|soccer/eng.1|2026';
const t={key,provider:'ESPN',leagueName:'Test',checkedAt:'2026-12-16T10:00:00Z',rows:[{season:'2026',name:'A',scope:'League',teamId:1,teamKey:'ESPN|football|men||1',rank:1,played:0,wins:0,draws:0,losses:0,for:0,against:0,difference:0,points:0}]};
const master={sport:'football',version:'12.0',leagues:[{providerId:'ESPN',leagueId:'ESPN|soccer/eng.1',leagueName:'Test',seasons:[{seasonId:key,seasonYear:2026,fixtures:0}]}]};
const d=builder.build([t],[],master,html,now);
assert.equal(ui.validate(d,now),d);assert.equal(ui.count(9,10).status,'pass');assert.equal(ui.count(8,10).need,1);assert.equal(ui.count(0,0).pct,null);assert.equal(ui.count(11,10).status,'unknown');
assert.equal(ui.filter(d.snapshots,{country:'not found'}).length,0);assert.equal(ui.filter(d.snapshots,{query:'eng.1'}).length,1);
assert.equal(ui.columnSummary(d.snapshots,'home').find(x=>x.key==='points').pct,0);
assert.equal(ui.columnSummary([],'home')[0].pct,null);
assert.equal(ui.queue(d.snapshots,'overall','audit:history','unknown').length,1);
assert.equal(ui.queue(d.snapshots,'home','column:rank','below').length,1);
assert.equal(ui.queue(d.snapshots,'overall','column:rank','below').length,0);
assert.ok(ui.exportRows([{s:{country:'=1+1'},m:{pct:null}}],'home','column:rank','now').includes("'=1+1"));
assert.throws(()=>ui.validate({...d,generatedAt:'2027-01-01T00:00:00Z'},now));
assert.throws(()=>ui.validate({...d,snapshots:[...d.snapshots,...d.snapshots],audited:2},now));
assert.throws(()=>ui.validate({...d,snapshots:[{...d.snapshots[0],views:{...d.snapshots[0].views,home:{}}}]},now));
console.log('Football quality dashboard:',16,'checks passed; builder:',builder.selfTest(html));
if(process.argv.includes('--retained')){
 const base=path.join(root,'dist/sports-detail/football'),read=n=>JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(base,n)),{maxOutputLength:64*1024*1024}));
 const a=ui.validate(builder.build(read('tables.json.gz').tables,read('history.json.gz').matches,read('league-master.json.gz'),html));
 console.log('FOOTBALL_QUALITY_RETAINED '+JSON.stringify({audited:a.audited,excluded:a.excluded,directory:a.directory.length,missing:a.directory.filter(r=>r.state==='missing').length,historyRows:a.historyRows,columns:Object.fromEntries(a.views.map(v=>[v,ui.columnSummary(a.snapshots,v)]))}));
}
