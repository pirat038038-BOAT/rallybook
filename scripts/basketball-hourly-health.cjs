'use strict';
// Read-only monitor: attempt freshness, provider health and public readback
// are separate. A successful attempt is not proof of fresh underlying odds.
const localDate=ms=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(ms));
const stamp=v=>typeof v==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(v)?Date.parse(v):NaN;
function age(value,now,limit){
 const at=stamp(value);
 if(!Number.isFinite(at)||at>now)return {state:value==null?'missing':'invalid',at:null,ageMinutes:null};
 const minutes=(now-at)/60000;
 return {state:minutes>limit?'stale':'fresh',at:new Date(at).toISOString(),ageMinutes:Math.round(minutes*100)/100};
}
function build(index,receipt,integrity,now=Date.now()){
 if(!Number.isFinite(now))throw Error('invalid clock');
 const date=localDate(now),sport=index?.sports?.basketball,board=sport?.dates?.[date],pub=receipt?.sportsDaily?.basketball;
 const attempt=age(sport?.lastAttemptAt,now,60),snapshot=age(board?.checkedAt,now,60);
 const proof=age(receipt?.readbackAt,now,60),publishedAttempt=stamp(pub?.attemptedAt);
 const validCount=n=>Number.isSafeInteger(n)&&n>=0;
 const publication=pub?.date===date&&pub.readbackVerified===true&&validCount(pub.matches)&&proof.at&&Number.isFinite(publishedAttempt)&&publishedAttempt<=stamp(proof.at)&&localDate(publishedAttempt)===date;
 const matches=validCount(board?.matches)?board.matches:null;
 const aligned=!!publication&&matches!==null&&matches===pub.matches&&stamp(board?.checkedAt)===publishedAttempt;
 const providers={};
 for(const s of Array.isArray(sport?.sources)?sport.sources:[]){
  if(!s||s.date!==date||typeof s.provider!=='string'||!s.provider)continue;
  const row=providers[s.provider]??={ok:0,failed:0,other:0};
  row[s.status==='ok'?'ok':s.status==='failed'?'failed':'other']++;
 }
 const warnings=[];
 if(attempt.state!=='fresh')warnings.push('attempt_'+attempt.state);
 if(snapshot.state!=='fresh'||matches===null)warnings.push('board_not_verified_fresh');
 if(board?.connectionStatus!=='ok')warnings.push('board_connection_'+(board?.connectionStatus==='partial'?'partial':'unverified'));
 if(Object.values(providers).some(p=>p.failed))warnings.push('provider_partial_failure');
 if(!publication||proof.state!=='fresh'||!aligned)warnings.push('public_readback_not_current');
 const lossAge=age(integrity?.checkedAt,now,60),lost=integrity?.totals?.lost,compared=integrity?.comparedDays;
 const measured=integrity?.sport==='basketball'&&lossAge.at&&validCount(lost)&&validCount(compared)&&compared>0;
 if(measured&&lossAge.state==='fresh'&&lost>0)warnings.push('cell_availability_decreased');
 return {schema:1,sport:'basketball',basis:'hourly_retained_evidence_not_live_source_validation',checkedAt:new Date(now).toISOString(),date,thresholdMinutes:60,
  attempt,snapshot:{...snapshot,matches,connectionStatus:board?.connectionStatus??null},providers,
  publication:{...proof,verified:!!publication,alignedWithIndex:aligned,matches:publication?pub.matches:null},
  integrity:{...lossAge,comparedDays:measured?compared:null,lostCells:measured?lost:null},
  warnings,requestsAttempted:0};
}
function selfTest(){
 const now=Date.parse('2026-12-15T03:00:00Z'),date='2026-12-15',at='2026-12-15T02:30:00Z';
 const index={sports:{basketball:{lastAttemptAt:at,dates:{[date]:{checkedAt:at,matches:0,connectionStatus:'ok'}},sources:[{provider:'ESPN',date,status:'ok'},{provider:'Scores24',date,status:'failed'}]}}};
 const receipt={readbackAt:'2026-12-15T02:40:00Z',sportsDaily:{basketball:{date,readbackVerified:true,matches:0,attemptedAt:at}}};
 const integrity={sport:'basketball',checkedAt:at,comparedDays:1,totals:{lost:2}};
 const r=build(index,receipt,integrity,now);
 return {fresh:r.attempt.state==='fresh',emptyBoard:r.snapshot.matches===0,aligned:r.publication.alignedWithIndex,partial:r.warnings.includes('provider_partial_failure'),loss:r.warnings.includes('cell_availability_decreased'),stale:build(index,receipt,integrity,now+3600000).attempt.state==='stale',missing:build(null,null,null,now).snapshot.matches===null,mismatch:!build(index,{...receipt,sportsDaily:{basketball:{...receipt.sportsDaily.basketball,matches:1}}},null,now).publication.alignedWithIndex,future:age('2026-12-16T00:00:00Z',now,60).state==='invalid',midnight:build(index,receipt,integrity,Date.parse('2026-12-15T17:01:00Z')).snapshot.matches===null};
}
module.exports={build,selfTest};
if(require.main===module){const checks=selfTest();console.log(JSON.stringify(checks));if(!Object.values(checks).every(Boolean))process.exitCode=1;}
