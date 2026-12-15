'use strict';
// Stage missing historical rank receipts from retained versions of the same archive.
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib'),cp=require('node:child_process');
const {footballPreKickoffRanks,footballValidScore}=require('../dist/football.js');
const ROOT=path.join(__dirname,'..'),FILE='dist/sports-detail/football/history.json.gz';
const keyPattern=/^ESPN\|soccer\/(?!all\|)[a-z0-9._-]+\|\d{4}$/;
function scope(r){
 const keys=[...new Set(Array.isArray(r.tableKeys)?r.tableKeys:[])];
 if(r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(r.id||'')||r.supplemental||(Array.isArray(r.sourceConflicts)?r.sourceConflicts.length:r.sourceConflicts)||r.kickoffConfirmed===false||r.status!=='completed'||!footballValidScore(r)||!['men','women','mixed'].includes(r.gender)||!['aId','bId'].every(k=>/^[1-9]\d*$/.test(String(r[k])))||String(r.aId)===String(r.bId)||keys.length!==1||typeof keys[0]!=='string'||!keyPattern.test(keys[0]))return null;
 if(!['aKey','bKey'].every(k=>typeof r[k]==='string'&&r[k].split('|').at(-1)===String(r[k==='aKey'?'aId':'bId']))||r.aKey===r.bKey)return null;
 const t=Date.parse(r.start);
 if(!Number.isFinite(t)||!/(Z|[+-]\d{2}:\d{2})$/i.test(r.start)||new Date(t+7*3600000).toISOString().slice(0,10)!==r.date)return null;
 const [a,b]=r.score.map(Number);
 if(r.winner!==(a===b?'draw':a>b?1:2))return null;
 return JSON.stringify([r.id,r.provider,r.aKey,r.bKey,String(r.aId),String(r.bId),r.start,r.date,r.country,r.competition,r.gender,keys[0],a,b,r.winner]);
}
function validReceipt(r){
 if(!scope(r))return false;
 const p=r.preKickoffRanks;
 if(!p||typeof p.source!=='string')return false;
 try{
  const u=new URL(p.source);
  if(u.protocol!=='https:'||u.username||u.password||!['site.api.espn.com','site.web.api.espn.com'].includes(u.hostname)||[...u.searchParams.keys()].some(k=>/key|token|secret|password|auth/i.test(k)))return false;
  const [,feed,year]=p.tableKey.split('|');
  if(!u.pathname.endsWith('/'+feed+'/standings')||u.searchParams.get('season')!==year)return false;
 }catch{return false;}
 return Boolean(footballPreKickoffRanks(r,r.aKey)&&footballPreKickoffRanks(r,r.bKey));
}
function index(rows){
 const m=new Map(),dup=new Set();
 for(const r of rows){if(!r||typeof r.id!=='string')continue;if(m.has(r.id))dup.add(r.id);else m.set(r.id,r);}
 for(const id of dup)m.delete(id);
 return {m,dup};
}
function stage(current,baselines){
 const {m,dup}=index(current),targets=new Map(),receipts=new Map(),rejected={};
 const reject=k=>rejected[k]=(rejected[k]||0)+1;
 for(const [id,r] of m){
  if(r.preKickoffRanks!=null)continue;
  const s=scope(r);if(s)targets.set(id,{r,s});
 }
 for(const base of baselines){
  const prior=index(base.matches);
  for(const [id,t] of targets){
   if(prior.dup.has(id)){reject('duplicate_prior_id');continue;}
   const r=prior.m.get(id);if(!r||r.preKickoffRanks==null)continue;
   if(scope(r)!==t.s||!validReceipt(r)){reject('receipt_or_scope_invalid');continue;}
   if(!receipts.has(id))receipts.set(id,new Map());
   const p=r.preKickoffRanks,k=JSON.stringify([p.tableKey,p.scope,p.season,p.ranks,p.checkedAt,p.source]);
   receipts.get(id).set(k,{receipt:p,baselineCommit:base.commit});
  }
 }
 const patches=[];
 for(const [id,choices] of receipts){
  if(choices.size!==1){reject('conflicting_retained_receipts');continue;}
  const {receipt,baselineCommit}=[...choices.values()][0],r=targets.get(id).r;
  if(!validReceipt({...r,preKickoffRanks:receipt})){reject('staged_verification_failed');continue;}
  patches.push({matchId:id,expectedScope:targets.get(id).s,field:'preKickoffRanks',value:receipt,baselineCommit});
 }
 return {scope:'Exact same-provider retained rank receipt; no calculated rank, no current-table substitution, no canonical write. Existing receipt never replaced.',currentRows:current.length,duplicateCurrentIds:dup.size,eligibleMissingReceipts:targets.size,baselinesRead:baselines.length,stagedPatches:patches.length,stagedRankCells:2*patches.length,rejected,canonicalWrites:0,networkRequests:0,patches};
}
function decode(buf){const d=JSON.parse(zlib.gunzipSync(buf));if(!Array.isArray(d.matches))throw Error('Invalid historical archive');return d.matches;}
function git(...args){return cp.spawnSync('git',args,{cwd:ROOT,maxBuffer:128*1024*1024});}
function main(){
 const current=decode(fs.readFileSync(path.join(ROOT,FILE))),log=git('log','--first-parent','-n','6','--format=%H','HEAD','--',FILE),baselines=[];
 if(log.status===0)for(const sha of log.stdout.toString().trim().split(/\s+/).filter(Boolean)){
  const blob=git('show',sha+':'+FILE);if(blob.status!==0)continue;
  baselines.push({commit:sha,matches:decode(blob.stdout)});
 }
 const out=stage(current,baselines);fs.writeFileSync('football-historical-rank-backfill.json',JSON.stringify(out,null,2));console.log('Historical rank backfill:',{...out,patches:undefined});
}
function test(){
 const assert=require('node:assert/strict');
 const r={id:'espn-football-123',provider:'ESPN',aId:1,bId:2,aKey:'ESPN|football|||1',bKey:'ESPN|football|||2',status:'completed',score:[2,1],winner:1,gender:'men',start:'2026-12-14T12:00:00Z',date:'2026-12-14',country:'England',competition:'Example',tableKeys:['ESPN|soccer/eng.1|2026']};
 const p={basis:'observed_pre_kickoff',matchId:r.id,start:r.start,teamIds:['1','2'],ranks:[1,2],tableKey:r.tableKeys[0],scope:'overall',season:'2026',source:'https://site.api.espn.com/apis/v2/sports/soccer/eng.1/standings?season=2026',checkedAt:'2026-12-14T11:00:00Z'};
 assert.equal(stage([r],[{commit:'test',matches:[{...r,preKickoffRanks:p}]}]).stagedPatches,1);
 assert.equal(stage([r],[{commit:'test',matches:[{...r,preKickoffRanks:{...p,checkedAt:r.start}}]}]).stagedPatches,0);
 assert.equal(stage([r],[{commit:'test',matches:[{...r,preKickoffRanks:p},{...r,preKickoffRanks:p}]}]).stagedPatches,0);
 assert.equal(stage([{...r,preKickoffRanks:p}],[{commit:'test',matches:[{...r,preKickoffRanks:p}]}]).stagedPatches,0);
}
if(require.main===module){test();main();}
module.exports={stage,scope,validReceipt};
