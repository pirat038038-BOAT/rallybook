// Run only after the deployed bytes and source release identity are verified.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {gunzipSync}=require('node:zlib');
const {createHash}=require('node:crypto');
const origin='https://rallybook-sports.pirat038038.workers.dev';
const today=process.env.SIDECAR_DAY;

const pathFor=day=>'live-tennis-daily/tennis/'+day+'.json.gz';
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
// A pending deploy may be superseded by a different sport's publication.
// Give that publisher time to finish without increasing the 12-probe limit.
const sharedDelaySeconds=[10,10,15,20,30,40,50,60,60,60,60];
async function waitForRelease(probe,deadline,shared,clock=Date.now,sleep=ms=>new Promise(r=>setTimeout(r,ms))){
 for(let i=0;i<12;i++){
  const bytes=await probe();
  if(bytes)return bytes;
  if(i===11)break;
  const delay=(shared?sharedDelaySeconds[i]:10)*1000;
  // Keep room for a final read. Both Bangkok dates share one wait budget.
  if(clock()+delay+20000>deadline)break;
  if(!i)console.log(shared?'Waiting for shared Workers publication':'Waiting for Workers readback');
  await sleep(delay);
 }
 return null;
}
async function verify(day,deadline){
 const {chromium}=require('playwright');
 const path=pathFor(day);
 const browser=await chromium.launch();
 try{
  const page=await browser.newPage({timezoneId:'Asia/Bangkok'});
  const expected=hash(fs.readFileSync('dist/'+path));
  const raw=await waitForRelease(async()=>{
   const opt={headers:{'Cache-Control':'no-cache','Accept-Encoding':'identity','User-Agent':'Rallybook-Release-Check/1'},timeout:20000};
   try{
    const [data,html]=await Promise.all([page.request.get(origin+'/api/data/'+path,opt),page.request.get(origin+'/index.html',opt)]);
    if(data.ok()&&html.ok()&&new URL(data.url()).origin===origin&&new URL(html.url()).origin===origin&&(await html.text()).includes('id="daily-live-source-summary"')){
     const bytes=await data.body();
     if(hash(bytes)===expected)return bytes;
    }
   }catch(error){console.warn('Workers readback retry:',error.message);}
  },deadline,process.env.TENNIS_DEPLOY_RESULT==='cancelled');
  assert(raw,'Production reader and matching committed sidecar are not both live');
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
  // Initial browser paint can precede the new public edge asset; wait for the exact verified clock.
  await page.waitForFunction(stamp=>document.querySelector('#daily-live-source-summary #daily-live-tennis-source')?.dataset.checkedAt===stamp,doc.checkedAt,{timeout:35000});
  assert.equal(await summary.getAttribute('data-checked-at'),doc.checkedAt);
  assert((await page.locator('#daily-range').innerText()).includes('TennisExplorer (คลังย้อนหลัง)'));
  const heading=await summary.innerText();
  assert(heading.includes('LiveTennisAPI')&&heading.includes(doc.scope.pagesRead===2?'2 หน้า':'หน้าแรก')&&heading.includes('เวลาไทย'));
  const rows=await page.locator('#daily-results tr[data-tennis-source="LiveTennisAPI"]').evaluateAll(r=>r.map(el=>({id:el.dataset.fixtureId,alternate:el.dataset.alternateId,status:el.dataset.fixtureStatus,
   round:el.cells[2].dataset.exportRound,time:el.cells[0].dataset.exportTime,dateLabel:el.cells[0].textContent,resultLabel:el.cells[10].textContent,results:el.cells[11].textContent,prices:[el.cells[8].textContent,el.cells[9].textContent]})));
  // Independently check additional scores and unbranded prices against the
  // exact, side-aligned .net receipt for this release. Never accept plain text.
  const receipts=new Map();
  if(heading.includes('TennisExplorer.net')){
   const res=await page.request.get(origin+'/api/data/tennis-net/'+day+'.json.gz');
   assert(res.ok());
   const net=JSON.parse(gunzipSync(await res.body()));
   assert.equal(net.date,day);assert.equal(net.provider,'TennisExplorer.net');
   for(const m of net.bindings)receipts.set(m.id,m);
  }
  const observed=new Map(rows.map(row=>[row.id,row]));
  for(const row of rows.filter(x=>x.alternate)){
   const n=receipts.get(row.id),alt=n?.alternate;
   assert(alt&&alt.id===row.alternate&&!observed.has(alt.id));
   const raw=doc.matches.find(x=>x.id===alt.id);
   assert(raw&&['scheduled','unconfirmed'].includes(raw.status)&&!raw.finalResult);
   for(const k of ['start','date','gender','competition','a','b','roundCode'])assert.equal(raw[k],alt[k]);
   assert.equal(alt.start,n.liveStart);
   assert(row.round);
   observed.set(alt.id,{merged:true});
  }
  assert.equal(observed.size,doc.matches.length);
  for(const match of doc.matches){
   const row=observed.get(match.id);
   assert(row,'Missing rendered fixture '+match.id);
   if(row.merged)continue;
   const n=receipts.get(match.id);
   if(n){
    assert.equal(n.a,match.a);assert.equal(n.b,match.b);assert.equal(n.liveStart||n.start,match.start);
    assert.equal(n.competition,match.competition);assert.equal(n.gender,match.gender);
   }
   const netFinal=!!n?.final&&row.results.includes('ผลจบจาก TennisExplorer.net');
   const netLive=!!n?.liveGames&&row.status==='live'&&row.results.includes('TennisExplorer.net');
   if(netLive)assert(row.results.includes(n.liveGames[0].map((v,i)=>v+'–'+n.liveGames[1][i]).join(' ')));
   if(netFinal){
    assert.equal(row.status,'completed');
    assert(row.results.includes(n.final.games[0].map((v,i)=>v+'–'+n.final.games[1][i]).join(' ')));
    assert(row.resultLabel.includes('ผู้ชนะ: '+(n.final.winnerSide===1?n.a:n.b)));
   }
   const netNotice=n?.notice&&['retired','cancelled','postponed','walkover'].includes(n.notice)&&row.status===n.notice;
   if(!netFinal&&!netNotice&&['completed','cancelled','live','postponed','retired','walkover'].includes(match.status))assert.equal(row.status,match.status);
   if(!netFinal&&!netNotice&&!netLive&&match.status==='unconfirmed')assert.equal(row.status,'unconfirmed');
   if(match.isQualifying===true)assert.equal(row.round,match.roundLabel||'รอบคัดเลือก');
   if(match.roundCode)assert(row.round);
   if(match.isQualifying===undefined&&!/\s-\sQualification$/i.test(match.competition))assert.equal(row.round,'');
   if(match.dateBasis==='provider_event_date'){
     assert.equal(row.time,'');
     assert(row.dateLabel.includes('วันที่ตามต้นทาง'));
   }
   if(match.finalResult){
     assert.equal(match.status,'completed');
     assert(row.resultLabel.includes('ผู้ชนะ: '+(match.finalResult.winnerSide===1?match.a:match.b)));
     assert(row.results.includes(match.finalResult.games[0].map((v,i)=>v+'–'+match.finalResult.games[1][i]).join(' ')));
     assert(netFinal||row.results.includes('ผลจบจาก LiveTennisAPI'));
   }else if(!netFinal&&!netLive&&!netNotice&&match.liveSnapshot){
     assert.equal(match.status,'live');
     assert(row.results.includes(match.liveSnapshot.games[0].map((v,i)=>v+'–'+match.liveSnapshot.games[1][i]).join(' ')));
     assert(row.results.includes('ไม่ใช่ผลสุดท้าย'));
   }else if(!netFinal&&!netLive)assert(row.results.includes('ไม่มีผลยืนยัน'));
   const missing=row.prices.every(s=>s.includes('ยังไม่มีราคายืนยัน'));
   const retained=row.prices.every(s=>s.includes('ราคาเก็บก่อนแข่ง')&&s.includes('bet365 / MoviOdds'));
   const netPrice=n?.prices?.length===2&&row.prices.every((s,i)=>s.includes('TennisExplorer.net')&&s.includes(n.prices[i].toFixed(2)));
   assert(missing||retained||netPrice,'Expected missing price or two labeled pre-match quotes for '+match.id);
  }
  // Check the rendered projection without publishing any player names.
  // Resizing the same loaded page must preserve its identities and totals.
  await page.waitForFunction(()=>document.querySelector('#daily-results')?.dataset.dailyLoadComplete==='true');
  const measure=()=>page.evaluate(()=>{
   const fields=Object.fromEntries(Array.from(document.querySelectorAll('#daily-live-field-coverage tbody tr'),
    tr=>[tr.cells[0].textContent,tr.cells[1].textContent]));
   const summary=document.querySelector('#daily-profile-summary');
   const slots=summary?Object.fromEntries(['total','linked','external','pending'].map(k=>[k,Number(summary.dataset[k])])):null;
   const ids=Array.from(document.querySelectorAll('#daily-results tr[data-fixture-id]'),tr=>tr.dataset.fixtureId).sort();
   const reviewed=document.querySelectorAll('#daily-results [data-daily-profile][data-binding="reviewed"]').length;
   return {fields,slots,ids,reviewed};
  });
  const desktop=await measure();
  assert(Object.keys(desktop.fields).length>0,'Daily column coverage not rendered');
  if(desktop.slots){
   const {total,linked,external,pending}=desktop.slots;
   assert.equal(linked+external+pending,total);
  }
  await page.setViewportSize({width:390,height:844});
  await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
  const mobile=await measure();
  assert.deepEqual(mobile,desktop,'Tennis Daily changed data on mobile resize');
  console.log(JSON.stringify({verified:true,url:page.url(),checkedAt:doc.checkedAt,rows:rows.length,
   scope:doc.scope,fields:desktop.fields,slots:desktop.slots,reviewed:desktop.reviewed,mobileWidth:390}));
  return doc;
 }finally{await browser.close()}
}
async function run(){
 assert(/^\d{4}-\d{2}-\d{2}$/.test(today||''));
 const deadline=Date.now()+450000;
 const current=await verify(today,deadline);
 const next=new Date(Date.parse(today+'T00:00:00Z')+86400000).toISOString().slice(0,10);
 const file='dist/'+pathFor(next);
 if(!fs.existsSync(file))return;
 const future=JSON.parse(gunzipSync(fs.readFileSync(file)));
 if(future.checkedAt===current.checkedAt)await verify(next,deadline);
}
async function checkReadback(){
 // This workflow checks out the retained feeds. The separate syntax
 // workflow has only test scripts and cannot stage the Daily projection.
 if(process.env.GITHUB_EVENT_NAME==='pull_request'){
  require('node:child_process').execFileSync('python',['scripts/check-tennis-priority-days.py'],{stdio:'inherit'});
 }
 let elapsed=0,attempts=0;
 const runProbe=(ready,shared=true,limit=450000)=>{
  elapsed=0;attempts=0;
  return waitForRelease(()=>{attempts++;return elapsed>=ready?'matching bytes':null;},
   limit,shared,()=>elapsed,ms=>{elapsed+=ms;});
 };
 assert.equal(await runProbe(0),'matching bytes');
 assert.equal(attempts,1);
 assert.equal(await runProbe(210000),'matching bytes');
 assert(elapsed>=210000&&elapsed<450000);
 assert.equal(await runProbe(Infinity),null);
 assert.equal(attempts,12);
 assert.equal(await runProbe(Infinity,false),null);
 assert.equal(elapsed,110000);
 assert.equal(await runProbe(Infinity,true,35000),null);
 assert.equal(attempts,2);
 console.log('PASS immediate, shared publication delay, stale release, 12-probe cap and common deadline');
}
(process.argv[2]==='--self-test'?checkReadback():run()).catch(error=>{console.error(error);process.exitCode=1});
