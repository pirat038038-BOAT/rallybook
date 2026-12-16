'use strict';
// Derived public report from retained public inputs. No provider calls or canonical writes.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const audit=require('./audit-football-standings-target.cjs');
const VIEWS=['overall','home','away'],COLS=['rank','played','wins','draws','losses','for','against','difference','points'];
function model(html){
 const script=html.match(/<script>\s*([\s\S]*?)<\/script>/)?.[1],end=script?.indexOf('const $=id=>');
 if(!(end>0))throw Error('Standings model missing');
 return new Function(script.slice(0,end)+'\nreturn {inventory,tableRows,globalMasterRows,globalDirectory,snapshotIdentity,formStamp,freshness};')();
}
function build(tables,history,master,html,now=Date.now()){
 const m=model(html),a=audit.report(tables,history,audit.model(html),now),entries=m.inventory(tables);
 const groups=new Map();
 for(const e of entries){const k=m.snapshotIdentity(e);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(e)}
 const snapshots=[];
 for(const group of groups.values()){
  const valid=group.filter(e=>Number.isFinite(m.formStamp({start:e.checkedAt}))&&m.formStamp({start:e.checkedAt})<=now).sort((a,b)=>m.formStamp({start:b.checkedAt})-m.formStamp({start:a.checkedAt}));
  if(!valid.length||valid.length>1&&m.formStamp({start:valid[0].checkedAt})===m.formStamp({start:valid[1].checkedAt}))continue;
  const e=valid[0];
  const views=Object.fromEntries(VIEWS.map(v=>{
   const rows=m.tableRows(e,v,'',''),indices=[0,3,4,5,6,7,8,9,10];
   return [v,Object.fromEntries(COLS.map((k,i)=>[k,{n:rows.filter(r=>Number.isSafeInteger(r.values[indices[i]])).length,d:rows.length}]))];
  }));
  snapshots.push({id:e.id,country:e.country,league:e.league,season:e.season,provider:e.provider,tableKey:e.tableKey??null,checkedAt:e.checkedAt,teamRows:e.rows.length,views});
 }
 if(snapshots.length!==a.audited)throw Error('Audit snapshot count mismatch');
 // Keep audit metrics in their original units and source identities.
 for(let i=0;i<snapshots.length;i++){
  const s=snapshots[i],r=a.snapshots[i];
  for(const k of ['country','league','season','provider','tableKey','checkedAt','teamRows'])if(s[k]!==r[k])throw Error('Audit snapshot binding mismatch: '+k);
  s.metrics=Object.fromEntries(r.views.map(v=>[v.view,v.metrics]));
  s.reconciledSplits=r.reconciledSplits;
  for(const v of VIEWS){const sum=Object.values(s.views[v]).reduce((n,c)=>n+c.n,0),f=s.metrics[v].find(x=>x.id==='fields');if(sum!==f.n||f.d!==s.teamRows*COLS.length)throw Error('Column audit mismatch')}
 }
 const directory=m.globalDirectory(entries,m.globalMasterRows(master),'overall',now).map(r=>({key:r.key,country:r.country,league:r.league,season:r.season,provider:r.provider,state:r.state,checkedAt:r.checkedAt,teamRows:r.teamRows,fixtures:r.fixtures}));
 return {schema:1,sport:'football',basis:'retained_public_source_observations',generatedAt:new Date(now).toISOString(),target:90,historyRows:a.historyRows,sourceIdentities:a.sourceIdentities,audited:a.audited,excluded:a.excluded,unmatchedTableKeys:a.unmatchedTableKeys,columns:COLS,views:VIEWS,snapshots,directory,excludedSnapshots:a.excludedSnapshots,reconciliation:a.reconciliation,networkRequests:0,canonicalWrites:0};
}
function selfTest(html){
 const now=Date.parse('2026-12-16T12:00:00Z'),key='ESPN|soccer/eng.1|2026',row={season:'2026',name:'A',scope:'League',teamId:1,teamKey:'ESPN|football|men||1',rank:1,played:0,wins:0,draws:0,losses:0,for:0,against:0,difference:0,points:0},t={key,provider:'ESPN',leagueName:'Test',checkedAt:'2026-12-16T10:00:00Z',rows:[row]};
 const master={sport:'football',version:'12.0',leagues:[{providerId:'ESPN',leagueId:'ESPN|soccer/eng.1',leagueName:'Test',seasons:[{seasonId:key,seasonYear:2026,fixtures:0},{seasonId:'ESPN|soccer/eng.1|2025',seasonYear:2025,fixtures:3}]}]};
 const a=build([t],[],master,html,now);
 assert.equal(a.audited,1);assert.equal(a.snapshots[0].views.overall.points.n,1);assert.equal(a.snapshots[0].views.home.points.n,0);assert.equal(a.snapshots[0].views.away.rank.d,1);
 assert.equal(a.directory.filter(r=>r.state==='missing').length,1);assert.equal(a.snapshots[0].metrics.overall.find(r=>r.id==='history').status,'unknown');
 assert.equal(build([t,t],[],master,html,now).excluded,1);
 assert.equal(build([{...t,rows:[{...row,rank:false,points:-3}]}],[],master,html,now).snapshots[0].views.overall.rank.n,0);
 assert.equal(build([{...t,rows:[{...row,points:-3}]}],[],master,html,now).snapshots[0].views.overall.points.n,1);
 assert.equal(a.canonicalWrites,0);assert.equal(a.networkRequests,0);
 return 11;
}
if(require.main===module){
 const root=path.resolve(__dirname,'..'),args=process.argv.slice(2),html=fs.readFileSync(path.join(root,'dist/football-standings.html'),'utf8');
 console.log('Football quality report self-test:',selfTest(html),'checks passed');
 if(!args.includes('--self-test')){
  const base=path.resolve(args[args.indexOf('--public')+1]||path.join(root,'dist')),target=path.resolve(args[args.indexOf('--output')+1]||'');
  if(!args.includes('--public')||!args.includes('--output')||target===path.join(root,'dist')||target.startsWith(path.join(root,'dist')+path.sep))throw Error('Explicit public input and noncanonical output required');
  const digests={};const read=(name)=>{const raw=fs.readFileSync(path.join(base,'sports-detail/football',name));digests[name]=crypto.createHash('sha256').update(raw).digest('hex');return JSON.parse(zlib.gunzipSync(raw,{maxOutputLength:64*1024*1024}))};
  const t=read('tables.json.gz'),h=read('history.json.gz'),m=read('league-master.json.gz');
  if(t.sport!=='football'||h.sport!=='football')throw Error('Archive identity');
  const out=build(t.tables,h.matches,m,html);out.inputDigests=digests;
  const packed=zlib.gzipSync(JSON.stringify(out),{level:9});
  if(packed.length>25*1024*1024)throw Error('Report asset limit');
  fs.writeFileSync(target,packed);
  console.log('FOOTBALL_QUALITY_REPORT '+JSON.stringify({audited:out.audited,excluded:out.excluded,directory:out.directory.length,missing:out.directory.filter(r=>r.state==='missing').length,historyRows:out.historyRows,bytes:packed.length}));
 }
}
module.exports={build,selfTest};
