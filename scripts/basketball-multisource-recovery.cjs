'use strict';
// Offline candidate discovery only: never writes league bindings.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const A=require('../dist/basketball-center.js');
const ROOT=path.resolve(__dirname,'..','dist');
const countries={'เม็กซิโก':'Mexico','เปอร์โตริโก':'Puerto Rico','ชิลี':'Chile','อุรุกวัย':'Uruguay','ญี่ปุ่น':'Japan','ฟิลิปปินส์':'Philippines','อินโดนีเซีย':'Indonesia','ไทย':'Thailand','เลบานอน':'Lebanon','อียิปต์':'Egypt'};
const key=v=>String(v??'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
function discover(master,boards,now=Date.now()){
 if(master?.sport!=='basketball'||!Array.isArray(master.leagues)||!Number.isFinite(now)||new Set(master.leagues.map(l=>l.id)).size!==master.leagues.length)throw Error('invalid master');
 const scopes=new Map(),seen=new Map();let validBoards=0;
 for(const board of boards){
  if(board?.sport!=='basketball'||!A.dateOk(board.date)||!Array.isArray(board.matches))continue;
  validBoards++;
  for(const r of board.matches){
   if(!r||typeof r.id!=='string'||!r.id)continue;
   const id=String(r.provider)+'|'+r.id;seen.set(id,(seen.get(id)||0)+1);
   if(r.provider!=='Scores24'||!['men','women'].includes(r.gender))continue;
   const ctx=(r.sourceContexts??[]).filter(c=>c?.provider==='Scores24');
   if(ctx.length!==1)continue;
   const b={provider:'Scores24',leagueSlug:ctx[0].leagueSlug,leagueName:ctx[0].leagueName,sourceCountry:r.country};
   const candidate={binding:b,gender:r.gender};
   if(!A.leagueRows(board,candidate,board.date).some(x=>x.id===r.id))continue;
   const k=JSON.stringify([b.leagueSlug,b.leagueName,b.sourceCountry,r.gender]);
   if(!scopes.has(k))scopes.set(k,{binding:b,gender:r.gender,rows:[]});
   scopes.get(k).rows.push({id,date:board.date});
  }
 }
 const used=new Set(master.leagues.filter(l=>l.binding?.provider==='Scores24').map(l=>l.binding.leagueSlug));
 const candidates=[...scopes.values()].map(({rows,...s})=>{
  const clean=rows.filter(r=>seen.get(r.id)===1);
  return {...s,observedMatches:clean.length,observedDays:new Set(clean.map(r=>r.date)).size,alreadyBound:used.has(s.binding.leagueSlug)};
 }).filter(s=>s.observedMatches>0);
 const reviews=master.leagues.filter(l=>!l.binding).map(l=>{
  const country=countries[l.country]??l.country;
  const same=candidates.filter(c=>c.gender===l.gender&&(country==='Multi-country'?key(c.binding.leagueName)===key(l.name):key(c.binding.sourceCountry)===key(country)));
  return {id:l.id,name:l.name,country:l.country,gender:l.gender,approved:false,candidates:same.map(c=>({...c,exactName:key(c.binding.leagueName)===key(l.name)})).sort((a,b)=>Number(b.exactName)-Number(a.exactName)||b.observedMatches-a.observedMatches)};
 });
 return {schema:1,sport:'basketball',basis:'retained_native_scope_candidates_not_mapping_approval',checkedAt:new Date(now).toISOString(),validBoards,observedScopes:candidates.length,reviews,requestsAttempted:0,fixtureCoverage:null};
}
function selfTest(){
 const assert=require('node:assert/strict');
 const m={sport:'basketball',leagues:[{id:'1',name:'IBL',country:'อินโดนีเซีย',gender:'men'}]};
 assert.equal(discover(m,[]).reviews[0].candidates.length,0);
 assert.equal(discover(m,[]).reviews[0].approved,false);
 assert.throws(()=>discover({...m,leagues:[m.leagues[0],m.leagues[0]]},[]));
 assert.equal(discover(m,[]).fixtureCoverage,null);
}
if(require.main===module){
 if(process.argv.includes('--self-test')){selfTest();console.log('PASS multisource recovery');}
 else{
  const m=JSON.parse(fs.readFileSync(path.join(ROOT,'basketball-api','league-master-priority-a.json'),'utf8'));
  const folder=path.join(ROOT,'sports-daily','basketball');
  const boards=(function*(){for(const f of fs.readdirSync(folder).filter(f=>/^\d{4}-\d{2}-\d{2}\.json(?:\.gz)?$/.test(f))){try{const raw=fs.readFileSync(path.join(folder,f));yield JSON.parse(f.endsWith('.gz')?zlib.gunzipSync(raw):raw);}catch{}}})();
  console.log(JSON.stringify(discover(m,boards),null,2));
 }
}
module.exports={discover,selfTest};
