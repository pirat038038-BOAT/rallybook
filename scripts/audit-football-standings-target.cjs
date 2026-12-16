'use strict';
// Read-only audit of retained canonical archives, using the same validation as the standings page.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
function model(html){
 const script=html.match(/<script>\s*([\s\S]*?)<\/script>/)?.[1],end=script?.indexOf('const $=id=>');
 if(!(end>0))throw Error('Standings model boundary missing');
 return new Function(script.slice(0,end)+'\nreturn {inventory,prepareFormHistory,formIndex,coverageTable,coverageTarget,formBinding,formStamp,snapshotIdentity,reconcileVenue};')();
}
function report(tables,history,m,now=Date.now()){
 if(!Array.isArray(tables)||!Array.isArray(history))throw Error('Invalid archive schema');
 const entries=m.inventory(tables),prepared=m.prepareFormHistory(history),groups=new Map();
 for(const e of entries){const k=m.snapshotIdentity(e);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(e)}
 const snapshots=[],excluded=[];const reconciliation={teams:0,matched:0,missingCells:0,recoveredCells:0,eligibleCells:0,officialCells:0,states:{}};
 for(const group of groups.values()){
  const valid=group.map(e=>({e,t:m.formStamp({start:e.checkedAt})})).filter(x=>Number.isFinite(x.t)&&x.t<=now).sort((a,b)=>b.t-a.t);
  if(!valid.length||valid.length>1&&valid[0].t===valid[1].t){const e=group[0];excluded.push({country:e.country,league:e.league,season:e.season,tableKey:e.tableKey??null,reason:valid.length?'ambiguous_latest':'no_valid_timestamp',snapshots:group.length});continue}
  const e=valid[0].e,index=m.formIndex(history,e,now,prepared);
  const views=['overall','home','away'].map(view=>({view,metrics:m.coverageTarget(m.coverageTable(e,index,view),Boolean(index))}));
  const recovered=m.reconcileVenue(e,index,'','',now),split={teams:recovered.length,matched:0,missingCells:0,recoveredCells:0,eligibleCells:14*recovered.length,officialCells:0,states:{}};
  for(const r of recovered){split.matched+=Number(r.status==='reconciled');split.missingCells+=r.missing;split.recoveredCells+=r.recovered;split.states[r.status]=(split.states[r.status]||0)+1}
  split.officialCells=split.eligibleCells-split.missingCells;
  for(const k of ['teams','matched','missingCells','recoveredCells','eligibleCells','officialCells'])reconciliation[k]+=split[k];
  for(const [k,v] of Object.entries(split.states))reconciliation.states[k]=(reconciliation.states[k]||0)+v;
  snapshots.push({reconciledSplits:split,country:e.country,league:e.league,season:e.season,provider:e.provider,tableKey:e.tableKey??null,checkedAt:e.checkedAt,teamRows:e.rows.length,bound:Boolean(index),candidates:index?.candidates??null,accepted:index?.accepted??null,audit:index?.audit??null,views});
 }
 const totals={};for(const view of ['overall','home','away']){
  totals[view]={};
  for(const s of snapshots)for(const r of s.views.find(v=>v.view===view).metrics){
   const t=totals[view][r.id]??={pass:0,below:0,unknown:0,review:0};t[r.status]++;
  }
 }
 const queue=[];
 for(const s of snapshots)for(const v of s.views)for(const r of v.metrics)if(r.status!=='pass')queue.push({country:s.country,league:s.league,season:s.season,provider:s.provider,tableKey:s.tableKey,checkedAt:s.checkedAt,view:v.view,metric:r.id,status:r.status,coveragePct:r.pct===null?null:Number(r.pct.toFixed(2)),need:r.need,action:r.action,priority:r.status==='review'?0:r.status==='below'?1:2});
 queue.sort((a,b)=>a.priority-b.priority||a.metric.localeCompare(b.metric)||(b.need??-1)-(a.need??-1)||a.country.localeCompare(b.country)||a.league.localeCompare(b.league));
 const tableKeys=new Set(entries.map(e=>e.tableKey).filter(k=>typeof k==='string'));
 const unmatched=[...prepared.byTable].filter(([k])=>!tableKeys.has(k)).map(([tableKey,rows])=>({tableKey,rows:rows.length})).sort((a,b)=>b.rows-a.rows);
 return {generatedAt:new Date(now).toISOString(),target:90,scope:'Latest unambiguous snapshot per source identity; not worldwide completeness. Metrics count team rows or team-match observations; no cross-source summation of coverage percentages.',historyRows:history.length,tableEntries:entries.length,sourceIdentities:groups.size,audited:snapshots.length,excluded:excluded.length,bound:snapshots.filter(s=>s.bound).length,unmatchedTableKeys:unmatched.length,totals,reconciliation,queueCount:queue.length,networkRequests:0,canonicalWrites:0,snapshots,excludedSnapshots:excluded,unmatched,queue};
}
function selfTest(m){
 const now=Date.parse('2026-12-16T12:00:00Z'),key='ESPN|soccer/eng.1|2026',table={key,provider:'ESPN',leagueName:'Test',checkedAt:'2026-12-16T10:00:00Z',rows:[{season:'2026',name:'A',scope:'League',teamId:1,teamKey:'ESPN|football|men||1',rank:1,played:0,wins:0,draws:0,losses:0,for:0,against:0,difference:0,points:0}]};
 const a=report([table,{...table,checkedAt:'2026-12-15T10:00:00Z'}],[],m,now);
 assert.equal(a.audited,1);assert.equal(a.tableEntries,2);assert.equal(a.bound,1);assert.equal(a.totals.overall.fields.pass,1);assert.equal(a.totals.overall.history.unknown,1);assert.equal(a.totals.away.fields.below,1);
 const b=report([table,table],[],m,now);assert.equal(b.excluded,1);assert.equal(b.audited,0);
 const c=report([{...table,checkedAt:'2027-01-01T00:00:00Z'}],[],m,now);assert.equal(c.excludedSnapshots[0].reason,'no_valid_timestamp');
 const d=report([table],[{id:'other',tableKeys:['other']}],m,now);assert.equal(d.unmatchedTableKeys,1);assert.equal(d.canonicalWrites,0);
 const r=(official,before)=>({fieldCount:9,fieldTotal:9,key:'k',official,n:before,before,gap:official-before,half:before,ranks:before,venue:before});
 const g=m.coverageTarget([r(10,10),r(10,8)],true).find(x=>x.id==='history');assert.equal(g.pct,90);assert.equal(g.need,1);assert.equal(g.status,'below');
 const e=m.inventory([{...table,rows:[{...table.rows[0],played:1,wins:1,for:2,difference:2,points:3},{...table.rows[0],teamId:2,teamKey:'ESPN|football|men||2',name:'B',rank:2,played:1,losses:1,against:2,difference:-2}]}])[0];
 const k1=e.rows[0].teamKey,k2=e.rows[1].teamKey,t=now-86400000;
 const x={t,date:'2026-12-15',gf:2,ga:0,result:'W',venue:'home',sourceVerified:true,halves:[[1,0],[1,0]],resultObservedAt:t+7200000,opponentKey:k2};
 const y={...x,gf:0,ga:2,result:'L',venue:'away',opponentKey:k1};
 const idx={teams:new Map([[k1,[x]],[k2,[y]]])};
 const good=m.reconcileVenue(e,idx,'','',now);
 assert.equal(good[0].status,'reconciled');assert.equal(good[0].recovered,14);assert.equal(good[0].away.played,0);
 const check=(change,status)=>assert.equal(m.reconcileVenue(e,{teams:new Map([[k1,[{...x,...change}]]])},'','',now)[0].status,status);
 check({resultObservedAt:now},'match_evidence_incomplete');check({sourceVerified:false},'match_evidence_incomplete');check({venue:'neutral'},'match_evidence_incomplete');check({halves:null},'match_evidence_incomplete');check({opponentKey:'unknown'},'match_evidence_incomplete');check({gf:3},'overall_totals_mismatch');
 assert.equal(m.reconcileVenue(e,{teams:new Map()},'','',now)[0].status,'match_count_mismatch');
 const conflict={...e,rows:[{...e.rows[0],views:{home:{played:0}}},e.rows[1]]};
 assert.equal(m.reconcileVenue(conflict,idx,'','',now)[0].status,'official_split_conflict');
 assert.equal(m.reconcileVenue({...e,rows:[e.rows[0],{...e.rows[1],scope:'Other'}]},idx,'','',now)[0].status,'unverified_scope_or_identity');
 return 26;
}
if(require.main===module){
 const m=model(fs.readFileSync(path.join(root,'dist/football-standings.html'),'utf8'));
 console.log('Coverage target self-test:',selfTest(m),'checks passed');
 if(!process.argv.includes('--self-test')){
  const dir=path.join(root,'dist/sports-detail/football'),read=(name,key)=>JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(dir,name))))[key];
  const out=report(read('tables.json.gz','tables'),read('history.json.gz','matches'),m);
  const {snapshots,excludedSnapshots,unmatched,queue,...summary}=out;
  console.log('FOOTBALL_STANDINGS_COVERAGE '+JSON.stringify(summary));
  if(process.argv.includes('--output')){const target=process.argv[process.argv.indexOf('--output')+1];if(!target||path.resolve(target).startsWith(path.join(root,'dist')+path.sep))throw Error('Output must be outside canonical dist');fs.writeFileSync(target,JSON.stringify(out,null,2)+'\n')}
 }
}
module.exports={model,report,selfTest};
