// Read-only identity backup retention plan. Never delete or change R2 objects.
import {identitySports} from './identity.mjs';
const PREFIX='research-identity/v1/',MAX_SIZE=2200000,MAX_SCAN=5000,MIN_KEEP=10,PAGE_LIMIT=1000,MAX_LIST_CALLS=20;
const validDay=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;
export function planIdentityRetention(items,keepDays,now){
 if(![30,60,90,180,365].includes(keepDays)||!Number.isFinite(now)||!Array.isArray(items)||items.length>MAX_SCAN)throw Error('INVALID_IDENTITY_RETENTION_POLICY');
 const cutoffUTC=new Date(now-keepDays*86400000).toISOString().slice(0,10),today=new Date(now).toISOString().slice(0,10),groups=new Map(identitySports.map(s=>[s,[]])),seen=new Set();
 let ignored=0;
 for(const o of items){
  if(!o||typeof o.key!=='string'||seen.has(o.key))throw Error('IDENTITY_RETENTION_LIST_FAILED');
  seen.add(o.key);
  const m=o.key.match(/^research-identity\/v1\/(football|tennis|basketball|volleyball|badminton)\/(\d{4}-\d{2}-\d{2})\/r([1-9]\d{0,14})\.json$/);
  if(!m||!validDay(m[2])||m[2]>today||!Number.isSafeInteger(o.size)||o.size<1||o.size>MAX_SIZE){ignored++;continue}
  groups.get(m[1]).push({sport:m[1],dayUTC:m[2],revision:Number(m[3]),size:o.size});
 }
 const rows=[],sports=[];
 for(const [sport,group] of groups){
  group.sort((a,b)=>b.dayUTC.localeCompare(a.dayUTC)||b.revision-a.revision);
  // Protect newest ten dated objects AND newest object for each of the ten latest distinct revisions.
  const revisions=new Set();let listedBytes=0,candidateBytes=0,candidateCount=0;
  for(const [i,o] of group.entries()){
   const distinctProtected=!revisions.has(o.revision)&&revisions.size<MIN_KEEP;
   if(distinctProtected)revisions.add(o.revision);
   const status=i<MIN_KEEP?'KEEP_NEWEST_10':distinctProtected?'KEEP_REVISION_ANCHOR':o.dayUTC>=cutoffUTC?'KEEP_WITHIN_WINDOW':'REVIEW_CANDIDATE';
   rows.push({...o,status});listedBytes+=o.size;
   if(status==='REVIEW_CANDIDATE'){candidateBytes+=o.size;candidateCount++}
  }
  sports.push({sport,listedObjects:group.length,listedBytes,candidateCount,candidateBytes});
 }
 return {schema:'rallybook-identity-retention-v1',mode:'PREVIEW_ONLY',asOf:new Date(now).toISOString(),keepDays,cutoffUTC,minKeepPerSport:MIN_KEEP,scanned:items.length,ignored,listedObjects:rows.length,listedBytes:sports.reduce((s,x)=>s+x.listedBytes,0),candidateCount:sports.reduce((s,x)=>s+x.candidateCount,0),candidateBytes:sports.reduce((s,x)=>s+x.candidateBytes,0),sports,rows};
}
export async function previewIdentityRetention(bucket,keepDays=90,now=Date.now()){
 if(![30,60,90,180,365].includes(keepDays)||!Number.isFinite(now))throw Error('INVALID_IDENTITY_RETENTION_POLICY');
 const items=[],seenCursors=new Set();let cursor,listCalls=0;
 do{
  if(listCalls>=MAX_LIST_CALLS)throw Error('IDENTITY_RETENTION_LIST_BUDGET');
  listCalls++;
  const page=await bucket.list({prefix:PREFIX,limit:Math.min(PAGE_LIMIT,MAX_SCAN-items.length),...(cursor?{cursor}:{})});
  if(!Array.isArray(page?.objects)||page.objects.length>Math.min(PAGE_LIMIT,MAX_SCAN-items.length)||typeof page.truncated!=='boolean')throw Error('IDENTITY_RETENTION_LIST_FAILED');
  items.push(...page.objects.map(o=>({key:o?.key,size:o?.size})));
  if(items.length>MAX_SCAN)throw Error('IDENTITY_RETENTION_SCAN_LIMIT');
  if(!page.truncated)break;
  if(items.length>=MAX_SCAN)throw Error('IDENTITY_RETENTION_SCAN_LIMIT');
  if(typeof page.cursor!=='string'||!page.cursor||seenCursors.has(page.cursor)||!page.objects.length)throw Error('IDENTITY_RETENTION_LIST_FAILED');
  cursor=page.cursor;seenCursors.add(cursor);
 }while(true);
 return {...planIdentityRetention(items,keepDays,now),listCalls,listCallBudget:MAX_LIST_CALLS,pageLimit:PAGE_LIMIT};
}
