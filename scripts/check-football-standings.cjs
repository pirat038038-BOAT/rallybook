'use strict';
// Regression smoke test: real inline page script with synthetic DOM and data, no network.

async function checkFootballStandings(html, Encoder=TextEncoder){
 const checks=[];const check=(name,value)=>{if(!value)throw Error('FAIL '+name);checks.push(name)};
 class Element{
  constructor(tag='div',value=''){this.tag=tag;this.value=value;this.children=[];this.textContent='';this.disabled=false;this.hidden=false;this.attrs={};this.listeners={}}
  append(...nodes){this.children.push(...nodes)}
  replaceChildren(...nodes){this.children=[...nodes];this.textContent='';if(this.tag==='select')this.value=nodes[0]?.value??''}
  add(n){this.children.push(n)}
  addEventListener(k,f){this.listeners[k]=f}
  setAttribute(k,v){this.attrs[k]=String(v)}
  removeAttribute(k){delete this.attrs[k];delete this[k]}
  get selectedOptions(){return this.children.filter(n=>n.value===this.value).slice(0,1)}
  click(){if(!this.disabled)this.onclick?.()}
 }
 const ids=new Map([...html.matchAll(/<([a-z]+)\b[^>]*\bid="([^"]+)"[^>]*>/gi)].map(m=>[m[2],new Element(m[1])]));
 const el=id=>{if(!ids.has(id))throw Error('Missing DOM id '+id);return ids.get(id)};
 for(const [id,value] of Object.entries({view:'overall','form-limit':'10','half-period':'0','half-limit':'0','compare-mode':'all','compare-sort':'rank'}))el(id).value=value;
 const document={getElementById:el,createElement:t=>new Element(t),createElementNS:(_,t)=>new Element(t),createTextNode:t=>String(t),hidden:false,addEventListener(){}};
 const Option=function(text,value){return Object.assign(new Element('option',value),{textContent:text})};
 const key=n=>'ESPN|football|men||'+n,stamp='2026-12-16T10:00:00Z',tableKey='ESPN|soccer/eng.1|2026';
 const row=(id,rank,season)=>({name:'Team '+id,teamKey:key(id),teamId:id,scope:'League',season,rank,played:1,wins:rank===1?1:0,draws:0,losses:rank===1?0:1,for:rank===1?2:1,against:rank===1?1:2,difference:rank===1?1:-1,points:rank===1?3:0});
 const table=(season,checkedAt=stamp)=>({key:'ESPN|soccer/eng.1|'+season,leagueName:'Test League',provider:'ESPN',checkedAt,source:'https://example.com/standings',rows:[row(1,season==='2026'?1:2,season),row(2,season==='2026'?2:1,season)]});
 const start='2026-12-15T10:00:00Z',match={id:'espn-football-1',tableKeys:[tableKey],provider:'ESPN',status:'completed',aKey:key(1),bKey:key(2),aId:1,bId:2,a:'Team 1',b:'Team 2',start,date:'2026-12-15',checkedAt:'2026-12-15T13:00:00Z',source:'https://www.espn.com/soccer/match/_/gameId/1',score:[2,1],winner:1,matchMetadata:{provider:'ESPN',eventId:'1',start,homeAwayVerified:true,teamIds:['1','2'],neutralSite:false,regulationHalves:{basis:'ESPN explicit period IDs, regulation final',periods:[1,2],scores:[[0,2],[1,0]]}},preKickoffRanks:{basis:'observed_pre_kickoff',matchId:'espn-football-1',start,tableKey,season:'2026',scope:'League',source:'ESPN',teamIds:['1','2'],ranks:[2,1],checkedAt:'2026-12-15T09:00:00Z'}};
 let tables=[table('2026'),table('2025')],history=[match],failTables=false,failHistory=false,failMaster=false;
 const master={version:'12.0',sport:'football',leagues:[{leagueId:'ESPN|soccer/eng.1',leagueName:'Test League',providerId:'ESPN',observedCountries:['England'],seasons:[{seasonId:tableKey,seasonYear:2026,fixtures:1,standings:{status:'retained'}},{seasonId:'ESPN|soccer/eng.1|2024',seasonYear:2024,fixtures:8,standings:{status:'missing'}}]}]};
 const hub={get:async path=>{if(path.includes('league-master')){if(failMaster)throw Error('test master failure');return master}if(path.includes('weekly-standings/index'))return {schema:1,timezone:'Asia/Bangkok',basis:'source_observed_latest_per_week',weeks:[{week:'2026-12-14'},{week:'2026-12-07'}]};if(path.includes('weekly-standings/2026-12-14'))return {schema:1,week:'2026-12-14',tables:[table('2026')]};if(path.includes('weekly-standings/2026-12-07'))return {schema:1,week:'2026-12-07',tables:[table('2026','2026-12-10T10:00:00Z')]};if(path.includes('tables')){if(failTables)throw Error('test table failure');return {tables}}if(failHistory)throw Error('test history failure');return {matches:history}}};
 const storage=new Map(),localStorage={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)};
 const URL=function(v){this.href=v;this.protocol=v.startsWith('https:')?'https:':'invalid:'};URL.createObjectURL=()=> 'blob:test';URL.revokeObjectURL=()=>{};
 const Blob=function(parts,opts){this.parts=parts;this.type=opts.type};
 const script=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
 const marker='void refreshAll();';if(!script.trimEnd().endsWith(marker))throw Error('startup marker changed');
 const body=script.trimEnd().slice(0,-marker.length)+
 '\nreturn refreshAll().then(()=>({refreshAll,loadForm,loadWeekly,loadTrend,loadGlobalMaster,globalRender,globalSheets,globalDirectory,globalMasterRows,globalSummary,inventory,render,compareRender,workbookSheets,xlsxWorkbook,state:()=>({globalRows,globalCountryRows,globalMasterLoaded,globalMasterError,current,compareOther,visible,formVisible,rankVisible,halfVisible,coverageVisible,weeklyEntry,weeklyVisible,trendModel,venueVisible,reconcileVisible,lastOK,historyOK,selectionBlocked}),setView:v=>{$("view").value=v;render()}}));';
 const api=await new Function('document','Option','RallybookHubCore','localStorage','URL','Blob','setInterval','setTimeout','TextEncoder',body)(document,Option,hub,localStorage,URL,Blob,()=>0,()=>0,Encoder);
 const state=api.state;
 check('initial standings',state().visible.length===2&&state().current.season==='2026');
 check('rendered standings',el('rows').children.length===2);
 check('club link',el('rows').children[0].children[1].children[0].href.includes('football.html?club='));
 check('initial Excel enabled',!el('xlsx-export').disabled);
 check('global dashboard initial retained seasons',state().globalRows.length===2&&el('global-rows').children.length===2&&state().globalCountryRows.length===1);
 check('global dashboard exact league count',api.globalSummary(state().globalRows).leagues===1);
 await api.loadGlobalMaster();
 check('global master includes missing season',state().globalMasterLoaded&&state().globalRows.length===3&&state().globalRows.some(r=>r.season==='2024'&&r.state==='missing'&&r.pct===null&&r.fixtures===8));
 check('global exact master join',state().globalRows.find(r=>r.season==='2026').fixtures===1);
 el('global-state').value='missing';api.globalRender();
 check('global status filter',state().globalRows.length===1&&el('global-rows').children.length===1);
 const gs=api.globalSheets();check('global workbook separate three sheets',gs.length===3&&gs[2].rows.length===1&&new DataView(api.xlsxWorkbook(gs).buffer).getUint32(0,true)===0x04034b50);
 el('global-state').value='';el('global-view').value='away';api.globalRender();
 check('global away missing fields not invented',state().globalRows.filter(r=>r.selectedId).every(r=>r.pct===0));
 el('global-view').value='overall';api.globalRender();
 failMaster=true;await api.loadGlobalMaster();check('global master failure retains previous data',state().globalMasterLoaded&&state().globalRows.length===3&&state().globalMasterError.includes('test master failure'));failMaster=false;
 const gd=api.globalDirectory(api.inventory([table('2026'),table('2026')]),[],'overall',Date.parse('2026-12-16T12:00:00Z'));
 check('global ambiguous snapshots excluded',gd[0].state==='conflict'&&gd[0].pct===null&&gd[0].selectedId===null);
 const missing=state().globalRows.find(r=>r.state==='missing');check('global missing season no drilldown',!missing.selectedId);
 const target=state().globalRows.findIndex(r=>r.season==='2025');el('global-rows').children[target].children[13].children[0].click();
 check('global drilldown exact season',state().current.season==='2025');
 const target2=state().globalRows.findIndex(r=>r.season==='2026');el('global-rows').children[target2].children[13].children[0].click();
 check('global drilldown restores selected season',state().current.season==='2026');
 check('weekly current preview',state().weeklyVisible.length===2&&el('weekly-status').textContent.includes('ตัวอย่าง'));
 await api.loadWeekly(true);
 check('weekly archived source',state().weeklyEntry.checkedAt===stamp&&el('weekly-status').textContent.includes('เก็บจริง'));
 el('weekly-week').value='2026-12-07';await api.loadWeekly();
 check('weekly historical selection',state().weeklyEntry.checkedAt==='2026-12-10T10:00:00Z'&&el('weekly-rows').children.length===2);
 el('trend-limit').value='4';await api.loadTrend();
 check('league trend archive loaded',state().trendModel.weeks.length===4&&state().trendModel.rows.length===2);
 check('league trend evidence gaps',state().trendModel.observations.filter(o=>o.state==='observed').length===2&&state().trendModel.rows.every(r=>r.known===2&&r.delta===null));
 check('league trend graph and table',el('trend-chart').children.length===1&&el('trend-rows').children.length===2&&!el('trend-export').disabled);
 el('team').value='Team 1';api.render();check('league trend shared team filter',state().trendModel.rows.length===1);el('team').value='';api.render();
 api.setView('away');check('league trend no invented away rank',state().trendModel.rows.every(r=>r.known===0)&&el('trend-chart').children.length===0);api.setView('overall');


 check('history initially unloaded',state().formVisible.length===0);
 check('venue official available before archive',state().venueVisible.length===2&&state().venueVisible.every(r=>r.home===null)&&el('venue-official-rows').children.length===2);
 await api.loadForm();
 check('form rendered',state().formVisible[0].points===3&&el('form-rows').children.length===2);
 const home=state().venueVisible.find(r=>r.name==='Team 1'),away=state().venueVisible.find(r=>r.name==='Team 2');
 check('venue exact home away sample',home.home.n===1&&home.home.ppg===3&&home.away.n===0&&away.away.n===1&&away.away.ppg===0);
 check('reconciled split exact counts',state().reconcileVisible.length===2&&state().reconcileVisible.every(r=>r.status==='reconciled'&&r.recovered===14)&&state().reconcileVisible[0].home.played===1);
 check('reconciled table separate',el('reconcile-rows').children.length===4&&!el('reconcile-export').disabled);
 check('venue missing comparison stays blank',home.delta===null&&away.delta===null&&home.sampleStatus==='missing');
 check('venue graph and table',el('venue-chart').children.length===8&&el('venue-archive-rows').children.length===2);
 check('venue table column count',el('venue-official-rows').children[0].children.length===11&&el('venue-archive-rows').children[0].children.length===28);
 api.setView('away');check('venue side-by-side independent of view',state().venueVisible.find(r=>r.name==='Team 1').home.n===1);api.setView('overall');
 check('half verified',state().halfVisible.every(r=>r.n===1));
 check('rank graph rendered',state().rankVisible[0].ranks.own===2&&el('rank-chart').children.length===1);
 check('coverage ratio',state().coverageVisible.every(r=>r.ratio===1));
 check('six coverage target metrics rendered',el('coverage-target-rows').children.length===6);
 check('coverage target history pass',el('coverage-target-rows').children[2].children[5].textContent==='ถึงเป้าหมาย');
 el('compare-snapshot').value=el('compare-snapshot').children[1].value;api.compareRender();
 check('compare selected',state().compareOther.season==='2025'&&el('compare-rows').children.length===2);
 const sheets=api.workbookSheets(),zip=api.xlsxWorkbook(sheets);
 check('nine-sheet export',sheets.length===9&&sheets.every(sh=>sh.rows.length>0)&&new DataView(zip.buffer).getUint32(0,true)===0x04034b50);
 api.setView('away');check('missing away remains null',state().visible.every(r=>r.values[3]===null));api.setView('overall');
 el('team').value='Team 1';api.render();check('shared search',state().visible.length===1&&state().coverageVisible.length===1&&state().formVisible.length===1&&state().halfVisible.length===1&&state().venueVisible.length===1);
 el('team').value='';api.render();
 tables=[table('2025','2026-12-16T11:00:00Z'),table('2026','2026-12-16T11:00:00Z')];await api.refreshAll();
 check('refresh preserves A',state().current.season==='2026'&&state().current.checkedAt.includes('11:00'));
 check('refresh preserves B',state().compareOther.season==='2025'&&state().compareOther.checkedAt.includes('11:00'));
 failTables=true;failHistory=true;await api.refreshAll();
 check('table failure retains data',!state().lastOK&&state().visible.length===2);
 check('history failure retains data',!state().historyOK&&state().formVisible.length===2);
 failTables=false;failHistory=false;tables=[table('2025')];await api.refreshAll();
 check('missing A blocks fallback',state().current===null&&state().selectionBlocked&&state().visible.length===0);
 check('clears stale analysis',state().rankVisible.length===0&&state().halfVisible.length===0&&state().coverageVisible.length===0&&state().venueVisible.length===0&&el('rank-club-link').hidden);
 check('Excel disabled when no selection',el('xlsx-export').disabled);
 el('snapshot').value=el('snapshot').children[1].value;el('snapshot').listeners.change();
 check('manual selection recovers',state().current.season==='2025'&&!state().selectionBlocked);
 return checks;
}

function auditGlobalRetained(html,tables,master,now=Date.now()){
 const script=html.match(/<script>\s*([\s\S]*?)<\/script>/)[1],pure=script.slice(0,script.indexOf('const $=id=>'));
 const run=new Function('tables','master','now',pure+'\nconst e=inventory(tables),m=globalMasterRows(master),g=globalDirectory(e,m,"overall",now);if(!e.length||!m.length||!g.length)throw Error("Empty retained dashboard");return {basis:"retained provider league identities, not worldwide coverage",masterSeasons:m.length,tableEntries:e.length,overall:globalSummary(g),home:globalSummary(globalDirectory(e,m,"home",now)),away:globalSummary(globalDirectory(e,m,"away",now)),countries:globalCountries(g).map(r=>({country:r.country,leagues:r.leagues,seasons:r.seasons,missing:r.missing}))};');
 return run(tables,master,now);
}
if(require.main===module){
 const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),root=path.join(__dirname,'../dist'),html=fs.readFileSync(path.join(root,'football-standings.html'),'utf8');
 checkFootballStandings(html).then(c=>{
  console.log('Football standings smoke: '+c.length+' checks passed\n'+c.join('\n'));
  const base=path.join(root,'sports-detail/football'),read=name=>JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(base,name+'.json.gz'))));
  if(fs.existsSync(path.join(base,'league-master.json.gz'))&&fs.existsSync(path.join(base,'tables.json.gz')))console.log('FOOTBALL_GLOBAL_RETAINED '+JSON.stringify(auditGlobalRetained(html,read('tables').tables,read('league-master'))));
  else console.log('FOOTBALL_GLOBAL_RETAINED skipped: retained archive not available');
 }).catch(e=>{console.error(e);process.exitCode=1});
}
module.exports={checkFootballStandings,auditGlobalRetained};
