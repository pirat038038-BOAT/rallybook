'use strict';
// Read-only independent public website watchdog. Never contacts providers or writes canonical data.
const ORIGIN='https://rallybook-sports.pirat038038.workers.dev';
const LIMIT=60*60*1000, MAX_BYTES=32*1024*1024;
const HISTORY_PATH='/api/data/sports-detail/football/history.json.gz';
// Keep the wire limit. Only the already-compressed football history archive
// needs extra room to check that all current fixture IDs have detail links.
function decode(path,bytes){
 if(bytes.length>MAX_BYTES)throw Error('response size limit');
 if(bytes[0]!==31||bytes[1]!==139)return bytes;
 const maxOutputLength=path===HISTORY_PATH?64*1024*1024:MAX_BYTES;
 return require('node:zlib').gunzipSync(bytes,{maxOutputLength});
}
function stamp(s){
 if(typeof s!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(s))return null;
 const t=Date.parse(s);return Number.isFinite(t)?t:null;
}
function thaiDay(t){return new Date(t+7*3600000).toISOString().slice(0,10)}
function freshness(s,now){
 const t=stamp(s);
 if(t===null||t>now)return {state:'unknown',minutes:null,stamp:s??null};
 return {state:now-t>LIMIT?'stale':'fresh',minutes:Math.floor((now-t)/60000),stamp:s};
}
function assess(input,now){
 const checks=[],today=thaiDay(now);
 const add=(id,status,detail,evidence={})=>checks.push({id,status,detail,evidence});
 const checkTime=(id,value,label)=>{
  const f=freshness(value,now);
  add(id,f.state==='fresh'?'pass':'fail',label+' · '+f.state,f);
 };
 const read=(id)=>input[id]?.ok&&input[id].value!=null?input[id].value:null;
 for(const id of ['page','index','daily','tables','history','weekly']){
  const r=input[id];
  if(!r?.ok||r.value==null)add(id+'_route','fail',r?.error||'missing response payload');
  else add(id+'_route','pass','public route readable',{http:r.http??200});
 }
 if(Object.hasOwn(input,'release')){
  const release=read('release');
  const current=release?.site===ORIGIN&&release.engine==='github-actions'&&release.status==='served'&&release.sportFreshnessDate===today;
  for(const sport of ['tennis','football','basketball','volleyball','badminton']){
   const source=release?.sportFreshness?.[sport],clock=freshness(source?.checkedAt,now);
   const valid=current&&source?.stale===false&&clock.state==='fresh';
   add('hourly_'+sport,valid?'pass':'fail','current public daily board · '+(source?.state||'unverified'),
    {date:today,matches:source?.matches??null,ageMinutes:clock.minutes});
  }
 }
 const page=read('page');
 if(page!==null)add('page_contract',typeof page==='string'&&page.includes('id="weekly-section"')&&page.includes('id="venue-section"')&&page.includes('id="refresh-status"')?'pass':'fail','expected standings UI markers');
 const idx=read('index'),meta=idx?.sports?.football,day=meta?.dates?.[today],daily=read('daily');
 if(idx!==null){
  add('daily_index',day&&Number.isSafeInteger(day.matches)&&day.matches>=0?'pass':'fail','current Bangkok date in index',{date:today,matches:day?.matches??null});
  checkTime('daily_index_age',day?.checkedAt,'daily index observation');
  const sources=Array.isArray(meta?.sources)?meta.sources.filter(x=>x?.date===today):[];
  const counts={ok:sources.filter(x=>x.status==='ok').length,partial:sources.filter(x=>x.status==='partial').length,failed:sources.filter(x=>x.status==='failed').length,total:sources.length};
  add('source_receipts',counts.ok?(counts.ok===counts.total?'pass':'warn'):'fail','dated source receipts (not worldwide coverage)',counts);
 }
 if(daily!==null){
  const matches=Array.isArray(daily.matches)?daily.matches:null;
  const valid=matches&&matches.every(r=>r&&typeof r.id==='string'&&r.id.trim()&&r.date===today&&r.a&&r.b)&&new Set(matches.map(r=>r.id)).size===matches.length;
  add('daily_contract',daily.sport==='football'&&daily.date===today&&valid?'pass':'fail','sport/date/participant identity and duplicate check',{matches:matches?.length??null});
  add('daily_count',day&&matches&&day.matches===matches.length?'pass':'fail','index vs public snapshot count',{index:day?.matches??null,snapshot:matches?.length??null});
  checkTime('daily_attempt_age',daily.attemptedAt,'daily collection attempt (not source success)');
  // A freshly checked tomorrow file is still a forecast until Bangkok midnight.
  const observed=stamp(daily.attemptedAt),indexed=stamp(day?.checkedAt);
  const sameDay=observed!==null&&observed===indexed&&observed<=now&&thaiDay(observed)===today;
  add('football_today_observed',sameDay?'pass':'fail','matching index and board observation on this Bangkok day',
   {date:today,index:day?.checkedAt??null,board:daily.attemptedAt??null});
  const status=daily.connectionStatus;
  add('daily_connection',status==='ok'?'pass':status==='partial'?'warn':'fail','reported connection state',{state:status??null});
 }
 const tables=read('tables'),history=read('history'),weekly=read('weekly');
 if(tables!==null){
  const rows=Array.isArray(tables.tables)?tables.tables:null;
  add('tables_contract',tables.sport==='football'&&rows?.length&&rows.every(t=>t&&typeof t.key==='string'&&Array.isArray(t.rows)&&t.rows.length)?'pass':'fail','football standings snapshots',{snapshots:rows?.length??null});
  checkTime('tables_build_age',tables.generatedAt,'standings build time (not league source time)');
  if(rows?.length){
   const counts={fresh:0,stale:0,unknown:0};for(const t of rows)counts[freshness(t?.checkedAt,now).state]++;
   add('table_source_age',counts.fresh===rows.length?'pass':'warn','all retained snapshots; old seasons may legitimately be stale',{...counts,total:rows.length});
  }
 }
 if(history!==null){
  const matches=Array.isArray(history.matches)?history.matches:null,lookup=history.lookup;
  add('history_contract',history.sport==='football'&&matches?.length&&lookup&&typeof lookup==='object'&&!Array.isArray(lookup)?'pass':'fail','football history archive and lookup',{matches:matches?.length??null});
  checkTime('history_build_age',history.generatedAt,'history build time (not new match count)');
  if(Array.isArray(daily?.matches)){
   const missing=daily.matches.filter(r=>!r||!lookup||!Object.prototype.hasOwnProperty.call(lookup,r.id)).length;
   add('daily_history_links',missing?'fail':'pass','daily match IDs present in public history lookup',{missing,total:daily.matches.length});
  }
 }
 if(weekly!==null){
  const valid=weekly.schema===1&&weekly.timezone==='Asia/Bangkok'&&weekly.basis==='source_observed_latest_per_week'&&Array.isArray(weekly.weeks)&&weekly.weeks.length>0&&weekly.weeks.every(w=>w&&typeof w.week==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(w.week)&&Number.isSafeInteger(w.tables)&&w.tables>0)&&new Set(weekly.weeks.map(w=>w.week)).size===weekly.weeks.length;
  add('weekly_index_contract',valid?'pass':'fail','weekly archive index schema',{weeks:weekly.weeks?.length??null});
  if(valid){
   const d=new Date(today+'T00:00:00Z'),week=new Date(d.getTime()-((d.getUTCDay()+6)%7)*86400000).toISOString().slice(0,10);
   const current=weekly.weeks.find(w=>w.week===week);
   add('weekly_current',current?'pass':'warn','current week index entry (no observation is not invented)',{week,tables:current?.tables??null});
   const shard=read('weeklyShard');
   if(!input.weeklyShard?.ok)add('weekly_shard','fail',input.weeklyShard?.error||'latest weekly shard not read');
   else{
    const expected=[...weekly.weeks].sort((a,b)=>b.week.localeCompare(a.week))[0];
    const validShard=shard?.schema===1&&shard.week===expected.week&&Array.isArray(shard.tables)&&shard.tables.length===expected.tables&&shard.tables.every(t=>{const at=stamp(t?.checkedAt);if(at===null||at>now)return false;const day=new Date(thaiDay(at)+'T00:00:00Z');return new Date(day.getTime()-((day.getUTCDay()+6)%7)*86400000).toISOString().slice(0,10)===expected.week&&Array.isArray(t.rows)&&t.rows.length>0});
    add('weekly_shard',validShard?'pass':'fail','latest weekly shard agrees with index and source week',{week:expected.week,tables:shard?.tables?.length??null});
   }
  }
 }
 const counts={pass:checks.filter(c=>c.status==='pass').length,warn:checks.filter(c=>c.status==='warn').length,fail:checks.filter(c=>c.status==='fail').length};
 const dailyChecks=checks.filter(c=>c.id.startsWith('daily_')||
  ['index_route','history_route','history_contract','football_today_observed','hourly_football','source_receipts'].includes(c.id));
 const dailyStatus=dailyChecks.some(c=>c.status==='fail')?'fail':dailyChecks.some(c=>c.status==='warn')?'warn':'pass';
 return {schema:1,basis:'public_read_only_observation',origin:ORIGIN,dailyStatus,checkedAt:new Date(now).toISOString(),date:today,targetMinutes:60,status:counts.fail?'fail':counts.warn?'warn':'pass',counts,checks};
}
function selfTest(){
 const now=Date.parse('2026-12-16T14:00:00Z'),at='2026-12-16T13:30:00Z',date='2026-12-16',wrap=value=>({ok:true,value});
 const row={id:'a',date,a:'A',b:'B'},table={key:'k',checkedAt:at,rows:[{}]};
 const base={page:wrap('id="weekly-section" id="venue-section" id="refresh-status"'),index:wrap({sports:{football:{dates:{[date]:{matches:1,checkedAt:at}},sources:[{date,status:'ok'}]}}}),daily:wrap({sport:'football',date,attemptedAt:at,connectionStatus:'ok',matches:[row]}),tables:wrap({sport:'football',generatedAt:at,tables:[table]}),history:wrap({sport:'football',generatedAt:at,matches:[row],lookup:{a:0}}),weekly:wrap({schema:1,timezone:'Asia/Bangkok',basis:'source_observed_latest_per_week',weeks:[{week:'2026-12-14',tables:1}]}),weeklyShard:wrap({schema:1,week:'2026-12-14',tables:[table]})};
 const check=(input,id,status)=>assess(input,now).checks.some(c=>c.id===id&&c.status===status);
 const tests={
  pass:assess(base,now).status==='pass',
  boundary:freshness('2026-12-16T13:00:00Z',now).state==='fresh',
  stale:freshness('2026-12-16T12:59:59Z',now).state==='stale',
  future:freshness('2026-12-16T14:00:01Z',now).state==='unknown',
  noOffset:freshness('2026-12-16T13:00:00',now).state==='unknown',
  thaiMidnight:thaiDay(Date.parse('2026-12-16T17:00:00Z'))==='2026-12-17',
  route:check({...base,page:{ok:false,error:'HTTP 503'}},'page_route','fail'),
  nullPayload:check({...base,tables:wrap(null)},'tables_route','fail'),
  marker:check({...base,page:wrap('old page')},'page_contract','fail'),
  mismatch:check({...base,daily:wrap({...base.daily.value,matches:[]})},'daily_count','fail'),
  duplicate:check({...base,daily:wrap({...base.daily.value,matches:[row,row]})},'daily_contract','fail'),
  attempt:check({...base,daily:wrap({...base.daily.value,attemptedAt:'2026-12-16T12:00:00Z'})},'daily_attempt_age','fail'),
  partial:check({...base,daily:wrap({...base.daily.value,connectionStatus:'partial'})},'daily_connection','warn'),
  missingLookup:check({...base,history:wrap({...base.history.value,lookup:{}})},'daily_history_links','fail'),
  historical:check({...base,tables:wrap({...base.tables.value,tables:[{...table,checkedAt:'2026-11-01T00:00:00Z'}]})},'table_source_age','warn'),
  staleBuild:check({...base,tables:wrap({...base.tables.value,generatedAt:'2026-12-16T10:00:00Z'})},'tables_build_age','fail'),
  badWeek:check({...base,weeklyShard:wrap({...base.weeklyShard.value,week:'2026-12-07'})},'weekly_shard','fail'),
  wrongWeekStamp:check({...base,weeklyShard:wrap({...base.weeklyShard.value,tables:[{...table,checkedAt:'2026-12-13T00:00:00Z'}]})},'weekly_shard','fail'),
  noWeek:check({...base,weekly:wrap({...base.weekly.value,weeks:[]})},'weekly_index_contract','fail'),
  noReceipt:check({...base,index:wrap({sports:{football:{...base.index.value.sports.football,sources:[]}}})},'source_receipts','fail')
 };
 const afterMidnight=Date.parse('2026-12-15T17:07:00Z');
 const checkOpening=(boardAt,indexAt)=>assess({...base,
  daily:wrap({...base.daily.value,attemptedAt:boardAt}),
  index:wrap({sports:{football:{dates:{[date]:{matches:1,checkedAt:indexAt}}}}})
 },afterMidnight).checks.find(c=>c.id==='football_today_observed').status;
 const old='2026-12-15T16:59:00Z',fresh='2026-12-15T17:01:00Z';
 tests.yesterdayForecast=checkOpening(old,old)==='fail';
 tests.staleIndex=checkOpening(fresh,old)==='fail';
 tests.freshDay=checkOpening(fresh,'2026-12-16T00:01:00+07:00')==='pass';
 const release=wrap({site:ORIGIN,engine:'github-actions',status:'served',sportFreshnessDate:date,
  sportFreshness:Object.fromEntries(['tennis','football','basketball','volleyball','badminton'].map(sport=>
   [sport,{state:'recent_check_with_ok_source',stale:sport==='tennis',checkedAt:at,matches:12}]))});
 tests.retainedTennis=check({...base,release},'hourly_tennis','fail');
 tests.freshBasketball=check({...base,release},'hourly_basketball','pass');
 tests.missingRelease=check({...base,release:null},'hourly_badminton','fail');
 const staleArchive=assess({...base,tables:wrap({...base.tables.value,generatedAt:'2026-12-16T10:00:00Z'})},now);
 tests.independentFixtureStatus=staleArchive.dailyStatus==='pass'&&staleArchive.status==='fail';
 tests.missingFixtureLink=assess({...base,history:wrap({...base.history.value,lookup:{}})},now).dailyStatus==='fail';
 const block=require('node:zlib').gzipSync(Buffer.alloc(MAX_BYTES+1),{level:1});
 tests.largeHistory=decode(HISTORY_PATH,block).length===MAX_BYTES+1;
 try{decode('/api/data/other.json.gz',block);tests.otherRoutesBounded=false}
 catch(error){tests.otherRoutesBounded=error.code==='ERR_BUFFER_TOO_LARGE'}
 if(Object.values(tests).some(x=>!x))throw Error(JSON.stringify(tests));return Object.keys(tests);
}
async function fetchPublic(path,asText=false){
 try{
  const url=ORIGIN+path+(path.includes('?')?'&':'?')+'watchdog='+Date.now();
  const r=await fetch(url,{redirect:'error',cache:'no-store',headers:{'Cache-Control':'no-cache','User-Agent':'Rallybook-Standings-Watchdog/1'},signal:AbortSignal.timeout(30000)});
  if(!r.ok){await r.body?.cancel();return {ok:false,error:'HTTP '+r.status}}
  const chunks=[];let size=0;
  for await(const chunk of r.body){size+=chunk.length;if(size>MAX_BYTES)throw Error('response size limit');chunks.push(chunk)}
  const bytes=decode(path,Buffer.concat(chunks));
  const value=asText?bytes.toString('utf8'):JSON.parse(bytes.toString('utf8'));
  if(!asText&&(!value||typeof value!=='object'||Array.isArray(value)))throw Error('invalid JSON object');
  return {ok:true,http:r.status,value};
 }catch(e){return {ok:false,error:String(e.message||e).slice(0,200)}}
}
async function main(){
 const fs=require('node:fs'),now=Date.now(),date=thaiDay(now),prefix='/api/data/',root=prefix+'sports-detail/football/';
 const paths={release:'/api/updates/status',page:'/football-standings.html',index:prefix+'sports-daily/index.json',daily:prefix+'sports-daily/football/'+date+'.json.gz',tables:root+'tables.json.gz',history:root+'history.json.gz',weekly:root+'weekly-standings/index.json.gz'};
 const input=Object.fromEntries(await Promise.all(Object.entries(paths).map(async([k,p])=>[k,await fetchPublic(p,k==='page')])));
 const weeks=input.weekly.value?.weeks;
 if(Array.isArray(weeks)){
  const latest=weeks.map(w=>w?.week).filter(w=>typeof w==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(w)).sort().at(-1);
  if(latest)input.weeklyShard=await fetchPublic(root+'weekly-standings/'+latest+'.json.gz');
 }
 // Use the start date for the day selection; compare source times to the end of the read.
 // At Thai midnight rerun rather than evaluate a mixed-date snapshot.
 const finished=Date.now();
 const report=thaiDay(finished)===date?assess(input,finished):{schema:1,basis:'public_read_only_observation',origin:ORIGIN,checkedAt:new Date(finished).toISOString(),date,status:'warn',counts:{pass:0,warn:1,fail:0},checks:[{id:'midnight_boundary',status:'warn',detail:'Thai date changed during read; next scheduled run rechecks'}]};
 const output=process.argv[process.argv.indexOf('--output')+1];if(process.argv.includes('--output')&&output)fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n');
 const summary=['## Football public standings watchdog','', 'Football Daily · '+(report.dailyStatus||'pending').toUpperCase(),'', 'Checked: '+report.checkedAt+' · Thai date '+report.date+' · '+report.status.toUpperCase(),'','| Check | Status | Evidence |','|---|---|---|',...report.checks.map(c=>'| '+c.id+' | '+c.status+' | '+(c.detail+' '+JSON.stringify(c.evidence??{})).replace(/[|\r\n]/g,' ')+' |'),'','A fresh build/attempt is not proof of fresh source data or 90% coverage. Historical source timestamps may be stale.'];
 if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,summary.join('\n')+'\n');
 for(const c of report.checks)if(c.status!=='pass')console.log('::'+(c.status==='fail'?'error':'warning')+'::'+c.id+' '+c.detail.replace(/[\r\n]/g,' '));
 console.log(JSON.stringify(report));if(report.status==='fail')process.exitCode=1;
}
if(require.main===module){if(process.argv.includes('--self-test'))console.log('Football watchdog self-test: '+selfTest().length+' passed');else main().catch(e=>{console.error(e);process.exitCode=1})}
module.exports={assess,freshness,thaiDay,selfTest};
