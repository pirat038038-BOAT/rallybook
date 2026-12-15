'use strict';
// Offline candidate discovery only: never writes league bindings.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const A=require('../dist/basketball-center.js');
const ROOT=path.resolve(__dirname,'..','dist');
const countries={'เม็กซิโก':'Mexico','เปอร์โตริโก':'Puerto Rico','ชิลี':'Chile','อุรุกวัย':'Uruguay','ญี่ปุ่น':'Japan','ฟิลิปปินส์':'Philippines','อินโดนีเซีย':'Indonesia','ไทย':'Thailand','เลบานอน':'Lebanon','อียิปต์':'Egypt'};
const key=v=>String(v??'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
function discover(master,boards,now=Date.now(),readiness=null){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!master.leagues.length||master.leagues.some(l=>!l||typeof l.id!=='string'||!l.id.trim())||!Number.isFinite(now)||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length)throw Error('invalid master');
 const scopes=new Map(),seen=new Map();let validBoards=0;
 for(const board of boards){
  if(board?.sport!=='basketball'||!A.dateOk(board.date)||!Array.isArray(board.matches))continue;
  validBoards++;
  const nativeScopes=new Map();
  for(const r of board.matches){
   if(!r||typeof r.id!=='string'||!r.id)continue;
   const id=String(r.provider)+'|'+r.id;seen.set(id,(seen.get(id)||0)+1);
   if(r.provider!=='Scores24'||r.sourceConflicts||String(r.genderBasis??'').startsWith('conflicting_')||!['men','women','',null,undefined].includes(r.gender))continue;
   const ctx=(Array.isArray(r.sourceContexts)?r.sourceContexts:[]).filter(c=>c?.provider==='Scores24');
   if(ctx.length!==1)continue;
   const b={provider:'Scores24',leagueSlug:ctx[0].leagueSlug,leagueName:ctx[0].leagueName,sourceCountry:r.country};
   const gender=r.gender||null,candidate={binding:b,gender};
   if(!A.sourceScope(candidate))continue;
   const k=JSON.stringify([b.leagueSlug,b.leagueName,b.sourceCountry,gender]);
   if(!nativeScopes.has(k))nativeScopes.set(k,candidate);
  }
  // One selection per scope/date, rather than rescanning for every match.
  for(const [k,candidate] of nativeScopes){
   if(!scopes.has(k))scopes.set(k,{...candidate,rows:[]});
   for(const r of A.leagueRows(board,candidate,board.date)){
    // Discovery cannot infer gender from a proposed binding.
    if((r.gender||null)!==candidate.gender||String(r.genderBasis??'').startsWith('conflicting_'))continue;
    scopes.get(k).rows.push({id:String(r.provider)+'|'+r.id,date:board.date});
   }
  }
 }
 const used=new Set(master.leagues.filter(l=>l.binding?.provider==='Scores24').map(l=>l.binding.leagueSlug));
 const observedCandidates=[...scopes.values()].map(({rows,...s})=>{
  const clean=rows.filter(r=>seen.get(r.id)===1);
  return {...s,observedMatches:clean.length,observedDays:new Set(clean.map(r=>r.date)).size,alreadyBound:used.has(s.binding.leagueSlug)};
 }).filter(s=>s.observedMatches>0);
 const candidates=observedCandidates.filter(c=>['men','women'].includes(c.gender));
 const unknown=observedCandidates.filter(c=>c.gender===null);
 const slugScopes=new Map();for(const c of observedCandidates)slugScopes.set(c.binding.leagueSlug,(slugScopes.get(c.binding.leagueSlug)||0)+1);
 const observed=readiness?.sport==='basketball'&&Array.isArray(readiness.leagues)&&readiness.leagues.length===master.leagues.length&&new Set(readiness.leagues.map(l=>l?.id)).size===master.leagues.length&&master.leagues.every(l=>readiness.leagues.some(x=>x.id===l.id&&x.provider===(A.sourceScope(l)?.provider??null)))?new Map(readiness.leagues.map(l=>[l.id,l])):null;
 const reviews=master.leagues.filter(l=>!l.binding||observed?.get(l.id)?.status==='no_matching_rows_in_observed_boards').map(l=>{
  const country=countries[l.country]??l.country;
  const same=candidates.filter(c=>c.gender===l.gender&&(country==='Multi-country'?key(c.binding.leagueName)===key(l.name):key(c.binding.sourceCountry)===key(country)));
  const pending=unknown.filter(c=>country==='Multi-country'?key(c.binding.leagueName)===key(l.name):key(c.binding.sourceCountry)===key(country));
  return {id:l.id,name:l.name,country:l.country,gender:l.gender,currentBinding:l.binding??null,reviewReason:l.binding?'mapped_no_observed_matches':'unmapped',approved:false,candidates:same.map(c=>({...c,scopeConflict:slugScopes.get(c.binding.leagueSlug)>1,exactName:key(c.binding.leagueName)===key(l.name)})).sort((a,b)=>Number(b.exactName)-Number(a.exactName)||b.observedMatches-a.observedMatches),genderUnverifiedCandidates:pending.map(c=>({...c,exactName:key(c.binding.leagueName)===key(l.name),scopeConflict:slugScopes.get(c.binding.leagueSlug)>1,reviewRequired:'explicit_gender_and_exact_competition'})).sort((a,b)=>Number(b.exactName)-Number(a.exactName)||b.observedMatches-a.observedMatches)};
 });
 return {schema:1,sport:'basketball',basis:'retained_native_scope_candidates_not_mapping_approval',checkedAt:new Date(now).toISOString(),validBoards,observedScopes:candidates.length,genderUnverifiedScopes:unknown.length,readinessCheckedAt:observed?readiness.checkedAt??null:null,unmappedReviewed:reviews.filter(r=>r.reviewReason==='unmapped').length,mappedWithoutRowsReviewed:reviews.filter(r=>r.reviewReason==='mapped_no_observed_matches').length,reviews,requestsAttempted:0,fixtureCoverage:null};
}
function selfTest(){
 const assert=require('node:assert/strict');
 const m={sport:'basketball',leagues:[{id:'1',name:'IBL',country:'อินโดนีเซีย',gender:'men'}]};
 assert.equal(discover(m,[]).reviews[0].candidates.length,0);
 assert.equal(discover(m,[]).reviews[0].approved,false);
 assert.throws(()=>discover({...m,leagues:[m.leagues[0],m.leagues[0]]},[]));
 assert.equal(discover(m,[]).fixtureCoverage,null);
 const d='2026-12-14',b={sport:'basketball',date:d,matches:[]};
 const row={id:'scores24-basketball-one',provider:'Scores24',date:d,start:d+'T08:00:00Z',aId:'1',bId:'2',a:'A',b:'B',gender:'men',discipline:'teams',country:'Indonesia',competition:'IBL',source:'https://scores24.live/en/basketball/m-one',sourceContexts:[{provider:'Scores24',leagueSlug:'indonesia-ibl',leagueName:'IBL',tableKey:'Scores24|basketball|indonesia-ibl',providerMatchId:'one',teamIds:['1','2'],sourceTeamIds:['1','2'],source:'https://scores24.live/en/basketball/m-one'}]};
 const doc={...b,matches:[row]};
 assert.equal(discover(m,[doc]).reviews[0].candidates[0].observedMatches,1);
 assert.equal(discover(m,[doc,doc]).observedScopes,0);
 const pending=discover(m,[{...b,matches:[{...row,gender:null}]}]);
 assert.equal(pending.observedScopes,0);
 assert.equal(pending.genderUnverifiedScopes,1);
 assert.equal(pending.reviews[0].genderUnverifiedCandidates[0].exactName,true);
 assert.equal(pending.reviews[0].approved,false);
 assert.equal(discover(m,[{...b,matches:[{...row,gender:null,genderBasis:'conflicting_native_gender'}]}]).genderUnverifiedScopes,0);
 assert.equal(discover(m,[{...b,matches:[{...row,gender:'',sourceConflicts:['native_gender_conflict']}]}]).genderUnverifiedScopes,0);
 assert.equal(discover(m,[{...b,matches:[{...row,sourceContexts:{}}]}]).observedScopes,0);
 const mapped={...m,leagues:[{...m.leagues[0],binding:{provider:'API-Basketball',leagueId:'139',sourceCountry:'Indonesia',sourceNames:['NBL']}}]};
 const rd={sport:'basketball',leagues:[{id:'1',provider:'API-Basketball',status:'no_matching_rows_in_observed_boards'}]};
 assert.equal(discover(mapped,[doc],Date.now(),rd).mappedWithoutRowsReviewed,1);
 assert.equal(discover(mapped,[doc],Date.now(),rd).reviews[0].approved,false);
}
if(require.main===module){
 if(process.argv.includes('--self-test')){selfTest();console.log('PASS multisource recovery');}
 else{
  const m=JSON.parse(fs.readFileSync(path.join(ROOT,'basketball-api','league-master-priority-a.json'),'utf8'));
  const folder=path.join(ROOT,'sports-daily','basketball');
  const boards=(function*(){for(const f of fs.readdirSync(folder).filter(f=>/^\d{4}-\d{2}-\d{2}\.json(?:\.gz)?$/.test(f))){try{const raw=fs.readFileSync(path.join(folder,f));yield JSON.parse(f.endsWith('.gz')?zlib.gunzipSync(raw):raw);}catch{}}})();
  let readiness=null;try{readiness=JSON.parse(fs.readFileSync(path.join(ROOT,'basketball-api','league-readiness.json'),'utf8'));}catch{}
  console.log(JSON.stringify(discover(m,boards,Date.now(),readiness),null,2));
 }
}
module.exports={discover,selfTest};
