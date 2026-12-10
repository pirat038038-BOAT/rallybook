// Opt-in short-lived isolate-local cache, scoped to the actual private R2 binding.
// First/final batches always refresh. Never treat cached inventory as current evidence.
const TTL=30000,MAX_ENTRIES=5;
export function createIdentityInventoryCache(){
 const scopes=new WeakMap();
 return async function getInventory(scope,bucket,sport,keepDays,offset,now,preview){
  if(!scope||typeof scope!=='object'||!Number.isFinite(now)||!Number.isSafeInteger(offset)||offset<0)throw Error('INVALID_INVENTORY_CACHE_SCOPE');
  const day=new Date(now).toISOString().slice(0,10),key=keepDays+'/'+day;
  let entries=scopes.get(scope);
  if(!entries){entries=new Map();scopes.set(scope,entries)}
  const saved=entries.get(key);
  if(saved&&now>=saved.at&&now-saved.at<TTL&&offset>0){
   const total=saved.plan.rows.filter(r=>r.sport===sport).length;
   // A final batch or an offset outside the cached inventory always lists again.
   if(offset+10<total)return {...saved.plan,asOf:new Date(now).toISOString(),listCalls:0,inventorySource:'CACHE',inventoryAsOf:saved.plan.asOf};
  }
  // Remove before refresh so a failed list cannot serve stale data on a retry.
  entries.delete(key);
  const plan=await preview(bucket,keepDays,now);
  entries.set(key,{at:now,plan});
  while(entries.size>MAX_ENTRIES)entries.delete(entries.keys().next().value);
  return {...plan,inventorySource:'FRESH',inventoryAsOf:plan.asOf};
 };
}
export const getCachedIdentityInventory=createIdentityInventoryCache();
