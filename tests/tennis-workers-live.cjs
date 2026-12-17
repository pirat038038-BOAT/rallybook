// Run only after the deployed bytes and source release identity are verified.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {gunzipSync}=require('node:zlib');
const {createHash}=require('node:crypto');
const {chromium}=require('playwright');
const origin='https://rallybook-sports.pirat038038.workers.dev';
const day=process.env.SIDECAR_DAY;
assert(/^\d{4}-\d{2}-\d{2}$/.test(day||''));
const path='live-tennis-daily/tennis/'+day+'.json.gz';
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
async function verify(){
 const browser=await chromium.launch();
 try{
  const page=await browser.newPage({timezoneId:'Asia/Bangkok'});
  const response=await page.request.get(origin+'/api/data/'+path+'?verify='+Date.now());
  assert.equal(response.status(),200);
  assert.equal(new URL(response.url()).origin,origin);
  const raw=await response.body();
  assert.equal(hash(raw),hash(fs.readFileSync('dist/'+path)),'Production sidecar differs from committed bytes');
  const doc=JSON.parse(gunzipSync(raw));
  assert.equal(doc.provider,'LiveTennisAPI');
  assert.equal(doc.date,day);
  assert(doc.matches.length>0);
  assert.equal(doc.scope.offset,0);
  assert.equal(doc.scope.limit,200);
  const age=Date.now()-Date.parse(doc.checkedAt);
  assert(age>=0&&age<=3600000,'Production LiveTennisAPI observation is outside the 60-minute window');
  const asset=page.waitForResponse(r=>r.ok()&&new URL(r.url()).origin===origin&&new URL(r.url()).pathname.endsWith('/'+path),{timeout:90000});
  assert.equal((await page.goto(origin+'/index.html?section=daily&day='+day,{waitUntil:'domcontentloaded'})).status(),200);
  await asset;
  const summary=page.locator('#daily-live-source-summary #daily-live-tennis-source');
  await summary.waitFor({state:'visible',timeout:90000});
  assert.equal(await summary.getAttribute('data-checked-at'),doc.checkedAt);
  assert((await page.locator('#daily-range').innerText()).includes('TennisExplorer (ฐานหลัก)'));
  const heading=await summary.innerText();
  assert(heading.includes('LiveTennisAPI')&&heading.includes('หน้าแรก')&&heading.includes('เวลาไทย'));
  const rows=await page.locator('#daily-results tr[data-tennis-source="LiveTennisAPI"]').evaluateAll(r=>r.map(el=>({id:el.dataset.fixtureId,status:el.dataset.fixtureStatus,
   results:el.cells[11].textContent,prices:[el.cells[8].textContent,el.cells[9].textContent]})));
  const observed=new Map(rows.map(row=>[row.id,row]));
  assert.equal(rows.length,doc.matches.length);
  for(const match of doc.matches){
   const row=observed.get(match.id);
   assert(row,'Missing rendered fixture '+match.id);
   if(['completed','cancelled','live','postponed','retired','walkover'].includes(match.status))assert.equal(row.status,match.status);
   if(match.status==='unconfirmed')assert.equal(row.status,'unconfirmed');
   assert(row.results.includes('ไม่มีผลยืนยัน')&&row.prices.every(s=>s.includes('ยังไม่มีราคายืนยัน')));
  }
  console.log(JSON.stringify({verified:true,url:page.url(),checkedAt:doc.checkedAt,rows:rows.length,scope:doc.scope}));
 }finally{await browser.close()}
}
verify().catch(error=>{console.error(error);process.exitCode=1});
