// Read-only verification of the actual published tennis Daily index.
// No collection providers, secrets, deployment, or mutation.
'use strict';
const fs=require('node:fs');
const assert=require('node:assert/strict');
const LIMIT=60;
const ORIGIN='https://rallybook-wta-th.primebead25.chatgpt.site';
const bangkokDay=now=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now));
function stamp(value){
  return typeof value==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(value)&&Number.isFinite(Date.parse(value))?Date.parse(value):null;
}
function audit(index,local,receipt,now){
  const day=bangkokDay(now),problems=[];
  const publicTime=stamp(index?.lastSuccessAt),localTime=stamp(local?.lastSuccessAt);
  const age=publicTime===null?null:Math.round((now-publicTime)/600)/100;
  const today=index?.dates?.[day],matches=today?.matches,priced=today?.priced;
  if(publicTime===null||publicTime>now)problems.push('invalid_public_source_timestamp');
  else{
    if(bangkokDay(publicTime)!==day||index?.verifiedThrough!==day)problems.push('public_source_not_today');
    if(now-publicTime>LIMIT*60000)problems.push('public_source_older_than_60_minutes');
  }
  if(!Number.isSafeInteger(matches)||matches<=0)problems.push('no_verified_today_fixtures');
  if(localTime!==null&&localTime<=now&&publicTime!==null&&localTime>publicTime){
    // A newer saved snapshot may be in flight. Flag it separately from the public SLA.
    problems.push('newer_saved_source_not_public');
  }
  const verified=receipt?.site===ORIGIN&&receipt?.currentDayPublicationVerified===true&&
    receipt?.verifiedThrough===day&&stamp(receipt?.sourceUpdatedAt)===publicTime&&publicTime!==null;
  const critical=problems.filter(x=>x!=='newer_saved_source_not_public');
  return {checkedAt:new Date(now).toISOString(),site:ORIGIN,date:day,status:critical.length?'attention':'fresh',
    sourceUpdatedAt:index?.lastSuccessAt??null,ageMinutes:age,limitMinutes:LIMIT,
    fixtureCount:Number.isSafeInteger(matches)&&matches>0?matches:null,
    pricedCount:Number.isSafeInteger(priced)&&priced>=0&&priced<=matches?priced:null,
    coveragePct:Number.isSafeInteger(priced)&&priced>=0&&Number.isSafeInteger(matches)&&matches>0&&priced<=matches?Math.round(10000*priced/matches)/100:null,
    localSourceUpdatedAt:local?.lastSuccessAt??null,matchingPublicationReceipt:verified,problems};
}
function selfTest(){
  const now=Date.parse('2026-12-15T08:45:00+07:00');
  const idx={verifiedThrough:'2026-12-15',lastSuccessAt:'2026-12-15T07:45:00+07:00',dates:{'2026-12-15':{matches:10,priced:9}}};
  const receipt={site:ORIGIN,verifiedThrough:idx.verifiedThrough,sourceUpdatedAt:idx.lastSuccessAt,currentDayPublicationVerified:true};
  assert.equal(audit(idx,idx,receipt,now).status,'fresh');
  assert.equal(audit(idx,idx,receipt,now).coveragePct,90);
  assert.equal(audit(idx,idx,receipt,now).matchingPublicationReceipt,true);
  assert.equal(audit(idx,idx,receipt,now+1).status,'attention');
  assert.equal(audit({...idx,lastSuccessAt:'2026-12-15T09:00:00+07:00'},idx,receipt,now).status,'attention');
  assert.equal(audit({...idx,lastSuccessAt:undefined,updatedAt:idx.lastSuccessAt},idx,receipt,now).status,'attention');
  assert.equal(audit({...idx,verifiedThrough:'2026-12-14'},idx,receipt,now).status,'attention');
  assert.equal(audit({...idx,dates:{}},idx,receipt,now).status,'attention');
  assert.equal(audit(idx,{...idx,lastSuccessAt:'2026-12-15T08:30:00+07:00'},receipt,now).status,'fresh');
  assert(audit(idx,{...idx,lastSuccessAt:'2026-12-15T08:30:00+07:00'},receipt,now).problems.includes('newer_saved_source_not_public'));
  assert.equal(audit(idx,idx,{...receipt,currentDayPublicationVerified:false},now).matchingPublicationReceipt,false);
  console.log('PASS public tennis freshness, exact 60-minute boundary, missing/future dates and pending publication');
}
function read(path){try{return JSON.parse(fs.readFileSync(path,'utf8'))}catch{return null}}
async function main(){
  if(process.argv.includes('--self-test')){selfTest();return}
  let index=null,networkProblem=null;
  try{
    const response=await fetch(ORIGIN+'/api/data/daily/index.json?hourly_verify='+Date.now(),{headers:{'Cache-Control':'no-cache','Accept':'application/json'},redirect:'error',signal:AbortSignal.timeout(25000)});
    if(!response.ok)throw Error('HTTP '+response.status);
    index=await response.json();
  }catch(e){networkProblem=String(e.message).slice(0,180)}
  const report=audit(index,read('dist/daily/index.json'),read('data/github-readback.json'),Date.now());
  if(networkProblem){report.status='attention';report.problems.unshift('public_index_unreachable');report.networkError=networkProblem}
  console.log(JSON.stringify(report,null,2));
  if(process.env.GITHUB_STEP_SUMMARY)fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,'## Tennis Daily public freshness: '+report.status+'\n\n'+
    '| Metric | Value |\n|---|---|\n'+Object.entries(report).filter(([k])=>!['networkError','problems'].includes(k)).map(([k,v])=>'| '+k+' | '+(v??'unknown')+' |').join('\n')+
    '\n\nIssues: '+(report.problems.join(', ')||'none')+'\n');
  if(report.status!=='fresh'){console.error('::error::Tennis Daily public freshness failed: '+report.problems.join(', '));process.exitCode=1}
  else if(report.problems.length)console.warn('::warning::'+report.problems.join(', '));
}
main().catch(e=>{console.error(e);process.exitCode=1});
