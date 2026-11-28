// Daily overview regression tests. Run: node tests/daily-overview-regression.cjs
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const html=fs.readFileSync(path.join(__dirname,'../dist/daily-overview.html'),'utf8');
const odds=fs.readFileSync(path.join(__dirname,'../dist/odds-history.js'),'utf8');
function run(html,odds){
 const script=html.slice(html.lastIndexOf('<script>')+8,html.lastIndexOf('</script>'));
 new Function(script);
 const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(x=>x[1]);
 assert.equal(new Set(ids).size,ids.length,'duplicate HTML IDs');
 for(const [alias,prefix] of [['\\$','overview-'],['D','directory-'],['M','match-'],['W','watch-']]){
  for(const m of script.matchAll(new RegExp(alias+"\\('([^']+)'\\)",'g')))assert.ok(ids.includes(prefix+m[1]),'missing '+prefix+m[1]);
 }
 const cut=(a,b)=>{const i=script.indexOf(a),j=script.indexOf(b,i);assert.ok(i>=0&&j>i,'missing section '+a);return script.slice(i,j)};
 const code=cut('const SPORTS=','const $=id')+cut('const WATCH_LIMIT','const matchStates')+cut('function snapshotPriceState','function matchFilter')+cut('function directoryGroups','function directoryFilter')+cut('const PRESET_STORAGE','let presets=[];')+cut('function inspectFixtureQuality','function qualityDraw');
 const H=new Function(code+';return {SPORTS,getRows,filterRows,validDay,planWatchRestore,cleanPreset,parsePresets,planPresetImport,snapshotPriceState,directoryGroups,inspectFixtureQuality,inspectPriceCoverage,qualityRows,qualitySummary};')();
 let passed=0;
 const check=(name,fn)=>{fn();passed++;console.log('PASS '+name)};
 const date='2026-11-28',now=Date.parse(date+'T01:00:00Z');
 const row={id:'football',matches:2,state:'available',stamp:date+'T00:30:00Z',cached:false,stale:false};
 const fixture={id:'m',a:'A',b:'B',status:'completed',score:'0:0',priceState:'both'};
 const group=fixtures=>[{matches:fixtures.length,fixtures}];
 const p={name:'A',sports:['football'],query:'',mode:'all',order:'default'};
 const watch={kind:'league',sport:'football',title:'League',country:'TH',level:''};
 const wfile=items=>({format:'rallybook-watchlist',version:1,items});
 const pfile=(items,version=1)=>({format:'rallybook-filter-presets',version,items});
 check('12 supported dashboard sports',()=>assert.equal(H.SPORTS.length,12));
 check('invalid calendar day rejected',()=>assert.equal(H.validDay('2026-02-30'),false));
 check('index zero distinguished from missing',()=>{const rows=H.getRows({core:{data:{sports:{football:{dates:{[date]:{matches:0,checkedAt:row.stamp}}}}}}},date,now);assert.equal(rows[0].state,'zero');assert.equal(rows[0].matches,0);assert.equal(rows.find(r=>r.id==='basketball').matches,null)});
 check('watch merge preserves original',()=>{const a=H.planWatchRestore(wfile([watch]),new Map());const b=H.planWatchRestore(wfile([watch]),a.merged);assert.equal(b.added,0);assert.equal(b.duplicates,1)});
 check('watch duplicate file rejected',()=>assert.throws(()=>H.planWatchRestore(wfile([watch,watch]),new Map())));
 check('preset V1 migrates',()=>assert.equal(H.planPresetImport(pfile([p]),[]).items[0].match.gender,''));
 check('preset V2 round trip',()=>{const x=H.cleanPreset({...p,directory:{country:'TH'},match:{gender:'women'}});assert.deepEqual(H.planPresetImport(pfile([x],2),[]).items[0],x)});
 check('preset V2 malformed rejected',()=>assert.throws(()=>H.planPresetImport(pfile([{...p,directory:{},match:{}}],2),[])));
 check('preset duplicate preserves existing',()=>{const old=H.cleanPreset(p);assert.equal(H.planPresetImport(pfile([{...p,query:'new'}]),[old]).items[0],old)});
 check('price evidence malformed',()=>assert.equal(H.snapshotPriceState('football',{prices:[2,2],priceInfo:'bad'}),'unverified'));
 check('extra sports excluded',()=>assert.equal(H.snapshotPriceState('baseball',{prices:[2,2]}),'unsupported'));
 check('dated tennis metadata precedence',()=>{const g=H.directoryGroups('tennis',{matches:[['m','12:00','e','a','b','scheduled',null,'',[2,2]]],events:{e:{title:'Local',level:'W15'}},players:{a:{name:'Local A'},b:{name:'B'}}},{events:{e:{title:'Old'}},players:{a:{name:'Old A'}}})[0];assert.equal(g.title,'Local');assert.equal(g.fixtures[0].a,'Local A')});
 check('duplicate IDs and zero score',()=>{const a=H.inspectFixtureQuality(group([fixture,fixture]));assert.equal(a.duplicateIds,1);assert.equal(a.missingScores,0)});
 check('missing completed score only',()=>assert.equal(H.inspectFixtureQuality(group([{...fixture,score:''},{...fixture,status:'scheduled',score:''}])).missingScores,1));
 check('coverage denominator excludes unsupported',()=>{const a=H.inspectPriceCoverage(group([fixture,{...fixture,priceState:'none'},{...fixture,priceState:'unsupported'}]));assert.equal(a.coverage,50);assert.equal(a.eligible,2)});
 check('empty coverage unknown',()=>assert.equal(H.inspectPriceCoverage([]).coverage,null));
 check('failed details not treated as zero',()=>{const a=H.qualityRows([row],new Map([['football',{error:true,groups:[]}]]),now)[0];assert.equal(a.actual,null);assert.equal(a.prices,null)});
 check('mismatch warning',()=>assert.equal(H.qualityRows([row],new Map([['football',{groups:group([fixture])}]]),now)[0].delta,-1));
 check('future timestamp unknown',()=>assert.equal(H.qualityRows([{...row,stamp:date+'T02:00:00Z'}],new Map(),now)[0].age,null));
 const w={};new Function('window',odds)(w);
 const O=w.RallybookOddsHistory;
 check('coverage and monitoring exports',()=>{assert.equal(typeof O.mountTournamentMarketCoverage,'function');assert.equal(typeof O.mountMonitoring,'function')});
 check('archive missing vs empty',()=>{const g=[{key:'x',title:'L',fixtures:[fixture]}];const scope={sport:'football',date};assert.equal(O.tournamentMarketCoverage(g,[],{...scope,archiveStatus:'empty'}).rows[0].coverage,0);assert.equal(O.tournamentMarketCoverage(g,[],{...scope,archiveStatus:'unavailable'}).rows[0].coverage,null)});
 console.log('PASS '+passed+' regression cases; syntax and HTML ID checks passed');
 return passed;
}
run(html,odds);
