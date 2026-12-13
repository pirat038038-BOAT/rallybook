// Run: node scripts/test-tennis-ranking-exceptions.cjs
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const context={window:{}};vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(__dirname,'../dist/rankings-view.js'),'utf8'),context);
const {load}=context.window.RallybookRankings;
const a='https://example.test/a/',b='https://example.test/b/',c='https://example.test/c/';
const bios=Object.fromEntries([a,b,c].map((url,i)=>[url,{id:String(i),tour:'men',name:'Player '+i}]));
const dates=['2026-11-30','2026-12-07'];
async function run({partial=false,missing=false,provider='TennisExplorer',omitPriorPlayer=false,currentRank}={}){
 const publications={[dates[0]]:{path:'prior',positiveOnly:false},...(missing?{}:{[dates[1]]:{path:'current',positiveOnly:partial}})};
 const manifest={weeks:dates,months:['2026-12'],today:'2026-12-13',year:2026,types:{'men-singles':{publications,expected:dates,players:omitPriorPlayer?[b,c]:[a,b,c],calendarVerified:true,source:'https://example.test'}}};
 const docs={'ranking-history.json':manifest,'ranking-bios.json.gz':bios,prior:{provider:'TennisExplorer',players:{[a]:{rank:123},[b]:{rank:234}}},current:{provider,positiveOnly:partial,players:{[b]:{rank:200},...(currentRank===undefined?{}:{[a]:{rank:currentRank}})}}};
 return (await load(async p=>docs[p],{type:'men-singles',week:dates[1]})).data;
}
(async()=>{let d=await run();assert.equal(d.players.filter(p=>p.verifiedDropout).length,1);assert.equal(d.players.filter(p=>p.rankStatus==='unranked').length,2);assert.equal(d.players.find(p=>p.url===a).previousRank,123);d=await run({partial:true});assert.equal(d.players.filter(p=>p.verifiedDropout).length,0);assert.equal(d.players.filter(p=>p.rankStatus==='unranked').length,0);assert.equal(d.rankingCoverage[0].dropoutsVerified,false);d=await run({missing:true});assert.equal(d.rankingCoverage[0].dropoutsVerified,false);assert.equal(d.players.filter(p=>p.verifiedDropout).length,0);d=await run({provider:'Other'});assert.equal(d.players.filter(p=>p.verifiedDropout).length,0);d=await run({omitPriorPlayer:true});assert.equal(d.players.find(p=>p.url===a).verifiedDropout,true);d=await run({currentRank:0});assert.equal(d.players.find(p=>p.url===a).verifiedDropout,true);d=await run({currentRank:-1});assert.equal(d.players.find(p=>p.url===a).verifiedDropout,false);assert.equal(d.players.find(p=>p.url===a).rankStatus,'unknown');d=await run({currentRank:'123'});assert.equal(d.players.find(p=>p.url===a).verifiedDropout,false);await testEntries();console.log('Ranking exception tests passed')})().catch(e=>{console.error(e);process.exitCode=1});
async function testEntries(){
 const old='2026-11-23',weeks=[old,...dates];
 const manifest={weeks,months:['2026-12'],today:'2026-12-13',year:2026,types:{'men-singles':{publications:{[old]:{path:'older'},[dates[0]]:{path:'prior'},[dates[1]]:{path:'current'}},expected:weeks,players:[a,b,c],calendarVerified:true}}};
 const docs={'ranking-history.json':manifest,'ranking-bios.json.gz':bios,older:{provider:'TennisExplorer',players:{[a]:{rank:310}}},prior:{provider:'TennisExplorer',players:{[b]:{rank:200}}},current:{provider:'TennisExplorer',players:{[a]:{rank:250},[b]:{rank:190},[c]:{rank:500}}}};
 const run=async()=> (await load(async p=>docs[p],{type:'men-singles',week:dates[1],view:'entries'})).data;
 let d=await run();assert.equal(d.players.filter(p=>p.verifiedEntry).length,2);assert.equal(d.players.find(p=>p.url===a).entryStatus,'returned');assert.equal(d.players.find(p=>p.url===a).lastPriorRank,310);assert.equal(d.players.find(p=>p.url===c).entryStatus,'first-observed');
 delete docs.older;d=await run();assert.equal(d.players.find(p=>p.url===a).entryStatus,'history-incomplete');assert.equal(d.players.find(p=>p.url===c).entryStatus,'history-incomplete');
 docs.prior.positiveOnly=true;d=await run();assert.equal(d.players.filter(p=>p.verifiedEntry).length,0);
}
