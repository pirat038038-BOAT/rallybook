'use strict';
// Phase 19: request only exact missing ESPN native season tables from retained fixtures.
// Never attach a table by league name, overwrite canonical data, or backdate ranks.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {spawnSync}=require('node:child_process');
const {matchBinding,validTable}=require('./football-v12-league-master.cjs');
const ROOT=path.resolve(__dirname,'..'),MAX_REQUESTS=24,MAX_BYTES=4*1024*1024;
const stamp=x=>typeof x==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(x)?Date.parse(x):NaN;
function plan(history,tables,now){
 const counts=new Map(),groups=new Map(),existing=new Set(tables.map(t=>t?.key).filter(Boolean));
 for(const r of history)if(r?.id)counts.set(r.id,(counts.get(r.id)||0)+1);
 for(const r of history){
  if(counts.get(r?.id)!==1)continue;
  const b=matchBinding(r,now);
  if(!b||existing.has(b.key))continue;
  if(!groups.has(b.key))groups.set(b.key,{key:b.key,feed:b.feed,year:b.year,ids:new Set(),matches:0,labels:new Set(),countries:new Set(),latest:null});
  const g=groups.get(b.key);b.ids.forEach(id=>g.ids.add(id));g.matches++;
  if(typeof r.competition==='string'&&r.competition.trim())g.labels.add(r.competition);
  if(typeof r.country==='string'&&r.country.trim())g.countries.add(r.country);
  if(g.latest===null||stamp(r.checkedAt)>stamp(g.latest))g.latest=r.checkedAt;
 }
 return [...groups.values()].map(g=>({...g,ids:[...g.ids].sort(),labels:[...g.labels].sort(),countries:[...g.countries].sort()}))
 .sort((a,b)=>b.matches-a.matches||stamp(b.latest)-stamp(a.latest)||a.key.localeCompare(b.key));
}
function urlFor(g){
 if(!/^soccer\/[a-z0-9._-]+$/.test(g.feed)||g.feed==='soccer/all'||!Number.isInteger(g.year)||g.year<1900||g.year>2100||g.key!=='ESPN|'+g.feed+'|'+g.year)throw Error('Invalid native season key');
 return 'https://site.api.espn.com/apis/v2/sports/'+g.feed+'/standings?season='+g.year+'&groups=50&limit=1000';
}
function validate(g,doc,rows,checkedAt,now){
 if(!doc||doc.season?.year!==g.year||typeof doc.name!=='string'||!doc.name.trim())return {status:'season_or_league_unverified'};
 if(!Array.isArray(rows)||!rows.length)return {status:'no_source_standings'};
 if(rows.some(r=>r.seasonYear!==g.year||r.provider!=='ESPN'||r.source!==urlFor(g)||r.checkedAt!==checkedAt||!r.name||!r.scope))return {status:'row_provenance_mismatch'};
 const ids=new Set(rows.map(r=>String(r.teamId))),overlap=g.ids.filter(id=>ids.has(id)).length;
 if(overlap<2)return {status:'insufficient_fixture_team_overlap',overlap};
 const table={key:g.key,leagueName:doc.name,provider:'ESPN',source:urlFor(g),checkedAt,
  rows:rows.map(r=>({teamId:r.teamId,name:r.name,rank:r.rank,points:r.points,wins:r.wins,losses:r.losses,scope:r.scope,season:r.season,views:r.views,teamKey:'ESPN|football|'+(r.gender||'')+'||'+r.teamId}))};
 if(!validTable(table,now))return {status:'invalid_or_conflicting_table',overlap};
 return {status:'verified_candidate',overlap,table};
}
function parse(doc,url,checkedAt){
 const code="import json,runpy,sys; m=runpy.run_path('scripts/sports-context.py'); d=json.load(sys.stdin); print(json.dumps(m['espn_standings'](d,'football',sys.argv[1],sys.argv[2])))";
 const p=spawnSync('python3',['-c',code,url,checkedAt],{cwd:ROOT,input:JSON.stringify(doc),encoding:'utf8',timeout:30000,maxBuffer:MAX_BYTES});
 if(p.status!==0)throw Error('Existing standings parser failed');
 return JSON.parse(p.stdout);
}
async function retrieve(g){
 const url=urlFor(g);
 const response=await fetch(url,{redirect:'error',signal:AbortSignal.timeout(15000),headers:{accept:'application/json','user-agent':'Rallybook-Standings-Research/1'}});
 if(!response.ok)return {status:'http_'+response.status};
 if(!response.headers.get('content-type')?.includes('json'))return {status:'unexpected_content_type'};
 const reader=response.body.getReader(),chunks=[];let bytes=0;
 try{while(true){const {done,value}=await reader.read();if(done)break;bytes+=value.length;if(bytes>MAX_BYTES){await reader.cancel();return {status:'response_too_large'}}chunks.push(Buffer.from(value))}}finally{reader.releaseLock()}
 const doc=JSON.parse(Buffer.concat(chunks).toString('utf8')),checkedAt=new Date().toISOString();
 if(doc.season?.year!==g.year||typeof doc.name!=='string'||!doc.name.trim())return {status:'season_or_league_unverified'};
 return validate(g,doc,parse(doc,url,checkedAt),checkedAt,Date.now());
}
function selfTest(){
 const assert=require('node:assert/strict'),now=Date.parse('2026-12-16T12:00:00Z'),at='2026-12-16T10:00:00Z',key='ESPN|soccer/eng.1|2026';
 const match={id:'espn-football-1',provider:'ESPN',aId:'1',bId:'2',aKey:'ESPN|football|||1',bKey:'ESPN|football|||2',tableKeys:[key],start:at,date:'2026-12-16',checkedAt:at,source:'https://www.espn.com/soccer/match/_/gameId/1',competition:'Test',country:'England'};
 const g=plan([match],[],now)[0];
 assert.equal(g.key,key);assert.equal(g.matches,1);assert.equal(plan([match,match],[],now).length,0);assert.equal(plan([match],[{key}],now).length,0);
 assert.equal(plan([{...match,tableKeys:[key,'other']}],[],now).length,0);
 assert.throws(()=>urlFor({...g,feed:'soccer/all'}));
 const doc={season:{year:2026},name:'Test'},rows=[1,2].map(i=>({teamId:String(i),name:'Team '+i,rank:i,scope:'Overall',season:'2026',seasonYear:2026,provider:'ESPN',source:urlFor(g),checkedAt:at,views:{overall:{rank:i}}}));
 assert.equal(validate(g,doc,rows,at,now).status,'verified_candidate');
 assert.equal(validate(g,{...doc,season:{year:2025}},rows,at,now).status,'season_or_league_unverified');
 assert.equal(validate(g,doc,[],at,now).status,'no_source_standings');
 assert.equal(validate(g,doc,rows.slice(0,1),at,now).status,'insufficient_fixture_team_overlap');
 assert.equal(validate(g,doc,[rows[0],{...rows[1],rank:1,views:{overall:{rank:1}}}],at,now).status,'invalid_or_conflicting_table');
 assert.equal(validate(g,doc,rows.map(r=>({...r,source:'https://example.com'})),at,now).status,'row_provenance_mismatch');
 console.log('PASS missing standings recovery: 12 checks');
}
function parserTest(){
 const assert=require('node:assert/strict'),at='2026-12-16T10:00:00Z',g={key:'ESPN|soccer/eng.1|2026',feed:'soccer/eng.1',year:2026,ids:['1','2']};
 const doc={name:'Test League',season:{year:2026,displayName:'2026'},children:[{name:'Overall',standings:{entries:[1,2].map(i=>({team:{id:String(i),displayName:'Team '+i},stats:[{type:'rank',value:i},{type:'gamesplayed',value:1},{type:'wins',value:i===1?1:0},{type:'draws',value:0},{type:'losses',value:i===1?0:1},{type:'points',value:i===1?3:0}]}))}}]};
 const rows=parse(doc,urlFor(g),at);
 assert.equal(rows.length,2);
 assert.equal(rows[0].views.overall.rank,1);
 assert.equal(validate(g,doc,rows,at,Date.parse(at)+1000).status,'verified_candidate');
 console.log('PASS real Python ESPN parser bridge: 3 checks');
}
async function main(){
 selfTest();if(process.argv.includes('--self-test'))return;
 parserTest();if(process.argv.includes('--parser-test'))return;
 const base=path.join(ROOT,'dist/sports-detail/football'),read=n=>JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(base,n+'.json.gz'))));
 const h=read('history'),t=read('tables');if(h.sport!=='football'||t.sport!=='football')throw Error('Football archives required');
 const queue=plan(h.matches,t.tables,Date.now()),results=[],candidates=[];
 const collect=process.argv.includes('--collect');
 for(const g of queue.slice(0,collect?MAX_REQUESTS:0)){
  let result;try{result=await retrieve(g)}catch(e){result={status:'request_or_parse_failed',error:String(e.message||e).slice(0,200)}}
  const {table,...rest}=result;if(table)candidates.push(table);
  results.push({key:g.key,labels:g.labels,countries:g.countries,matches:g.matches,...rest,teamRows:table?.rows.length??0});
  if(['http_429','http_403'].includes(result.status))break;
  await new Promise(resolve=>setTimeout(resolve,600));
 }
 const counts={};for(const r of results)counts[r.status]=(counts[r.status]||0)+1;
 const out={schema:1,canonicalWrites:0,scope:'Exact ESPN native season keys absent from retained tables; candidates only, no canonical writes',checkedAt:new Date().toISOString(),missingKeys:queue.length,requests:results.length,verifiedCandidates:candidates.length,teamRows:candidates.reduce((n,t)=>n+t.rows.length,0),counts,queue,results};
 const output=process.env.RUNNER_TEMP||process.cwd();
 fs.writeFileSync(path.join(output,'football-missing-standings-report.json'),JSON.stringify(out,null,2));
 fs.writeFileSync(path.join(output,'football-missing-standings-candidates.json.gz'),zlib.gzipSync(JSON.stringify({schema:1,sport:'football',basis:'source_observed_native_candidate',tables:candidates})));
 console.log('FOOTBALL_MISSING_STANDINGS '+JSON.stringify({...out,queue:undefined,results:undefined}));
}
if(require.main===module)main().catch(e=>{console.error(e);process.exitCode=1});
module.exports={plan,urlFor,validate,selfTest};
