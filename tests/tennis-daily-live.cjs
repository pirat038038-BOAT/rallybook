const assert=require('node:assert/strict');
const fs=require('node:fs');
const {gunzipSync}=require('node:zlib');
function validIds(matches){
 const seen=new Set();
 return matches.every(row=>{
  const id=row?.id;
  if(typeof id!=='string'||seen.has(id)||row.date!==today||row.provider!=='LiveTennisAPI')return false;
  seen.add(id);
  if(/^lta-tennis-[1-9][0-9]*$/.test(id))return true;
  // The fixtures endpoint can list a scheduled event before assigning
  // its match ID. The two namespaces must never share score evidence.
  return /^lta-tennis-fixture-[1-9][0-9]*$/.test(id)&&
   ['scheduled','unconfirmed','cancelled','postponed','retired','walkover'].includes(row.status)&&
   !['liveSnapshot','finalResult','matchFields','score','winner','prices'].some(k=>k in row);
 });
}
// A provider can return two match IDs for the same edition. Require the
// separately published reconciliation receipt for every collapsed row.
function coveredIds(rows,doc,net){
 const covered=new Set(rows.map(r=>r.id));
 assert.equal(covered.size,rows.length,'Duplicate rendered row');
 for(const row of rows.filter(r=>r.alt)){
  assert(net?.provider==='TennisExplorer.net'&&net.date===doc.date);
  const matches=net.bindings.filter(r=>r.id===row.id);
  assert.equal(matches.length,1);
  const n=matches[0],alt=n.alternate,original=doc.matches.find(m=>m.id===row.alt);
  assert(alt&&alt.id===row.alt&&!covered.has(row.alt)&&original&&!original.finalResult);
  assert(['scheduled','unconfirmed'].includes(original.status));
  for(const k of ['start','date','gender','competition','a','b','roundCode'])assert.equal(alt[k],original[k]);
  assert.equal(alt.start,n.liveStart);
  assert.equal(n.date,doc.date);
  assert(row.round);
  covered.add(row.alt);
 }
 return [...covered].sort();
}
const origin=new URL(process.env.RALLYBOOK_SITE_URL||'https://rallybook-sports.pirat038038.workers.dev').origin;
const dir='tennis-daily-live-evidence';
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
async function run(){
 fs.mkdirSync(dir,{recursive:true});
 const {chromium}=require('playwright');
 const browser=await chromium.launch();
 const page=await browser.newPage({timezoneId:'Asia/Bangkok',viewport:{width:1600,height:900}});
 const result={origin,date:today,releaseCommit:null,releaseRunId:null,browserRenderingVerified:false,careerHighVerified:false,fixtureIndexCount:null,renderedRows:null,errors:[],assetResponses:[]};
 page.on('pageerror',e=>result.errors.push(String(e).slice(0,300)));
 page.on('response',r=>{const u=new URL(r.url());if(u.origin===origin&&/\/(daily\.js|career-high-resolver\.js|career-high\.json(?:\.gz)?|daily\/index\.json|daily\/dates\/[^/]+\.json\.gz)$/.test(u.pathname))result.assetResponses.push({path:u.pathname,status:r.status()})});
 try{
  const release=await page.request.get(origin+'/api/updates/status?verify='+Date.now(),{timeout:30000,headers:{'Cache-Control':'no-cache'}});
  assert.equal(release.status(),200,'Published release status unavailable');
  const published=await release.json();
  assert.equal(published.site,origin,'Wrong site release identity');
  assert(/^[0-9a-f]{40}$/.test(published.commit||''),'Missing published commit');
  result.releaseCommit=published.commit;result.releaseRunId=published.runId;
  const idx=await page.request.get(origin+'/api/data/daily/index.json',{timeout:30000});
  assert.equal(idx.status(),200,'Fixture index unavailable');
  const data=await idx.json();
  result.archivedIndexCount=data.dates?.[today]?.matches??0;
  const live=await page.request.get(origin+'/api/data/live-tennis-daily/tennis/'+today+'.json.gz',{timeout:30000});
  assert.equal(live.status(),200,'LiveTennisAPI fixture shard unavailable for '+today);
  const bytes=await live.body(),doc=JSON.parse(bytes[0]===31&&bytes[1]===139?gunzipSync(bytes):bytes);
  assert.equal(doc.provider,'LiveTennisAPI');assert.equal(doc.date,today);
  assert(Array.isArray(doc.matches)&&doc.matches.length>0,'No LiveTennisAPI fixtures to verify');
  const ids=doc.matches.map(m=>m.id);
  assert(validIds(doc.matches),'Invalid/duplicate fixture IDs');
  assert(Number.isFinite(Date.parse(doc.checkedAt))&&Date.parse(doc.checkedAt)<=Date.now(),'Invalid source observation time');
  result.fixtureIndexCount=ids.length;
  result.fixtureSourceUpdatedAt=doc.checkedAt;
  const navigationStarted=Date.now();
  const response=await page.goto(origin+'/index.html?section=daily&day='+today,{waitUntil:'domcontentloaded',timeout:60000});
  assert.equal(response.status(),200,'Daily HTML unavailable');
  assert.equal(new URL(page.url()).origin,origin);
  const table=page.locator('#daily-results table.daily-compact-table');
  await table.locator('tbody tr').first().waitFor({state:'visible',timeout:90000});
  result.firstVisibleMatchMs=Date.now()-navigationStarted;
  await page.waitForFunction(()=>document.querySelector('#daily-results')?.dataset.dailyLoadComplete==='true',{},{timeout:90000});
  result.fullDailyLoadMs=Date.now()-navigationStarted;
  assert.equal(await page.locator('#daily-date').inputValue(),today);
  const dailyScript=await page.locator('script[src*="/api/data/daily.js"]').getAttribute('src');
  result.dailyScript=dailyScript;
  const scriptResponse=await page.request.get(new URL(dailyScript,origin).href,{timeout:30000,headers:{'Cache-Control':'no-cache'}});
  assert.equal(scriptResponse.status(),200,'Daily JavaScript unavailable');
  const scriptText=await scriptResponse.text();
  assert(scriptText.includes('daily-prize-value')&&scriptText.includes('daily-court-value'),'Published script predates merged column styling');
  const head=await table.locator('thead th').allTextContents();
  assert.equal(head.length,14);assert.equal(head[3],'เงินรางวัลรวม / พื้นสนามแข่งขัน');assert.equal(head[5],'อันดับ A');assert.equal(head[7],'อันดับ B');
  assert.equal(await table.locator('tbody tr').first().locator('td').count(),14);
  result.renderedRows=await table.locator('tbody tr').count();
  const mergedRows=await table.locator('tbody tr').evaluateAll(rows=>rows.filter(row=>row.cells.length===14&&row.cells[3].querySelector('.daily-prize-value')?.textContent.trim()&&row.cells[3].querySelector('.daily-court-value')?.textContent.trim()).length);
  result.prizeCourtRows=mergedRows;
  const prizeStyle=await table.locator('tbody .daily-prize-value').first().evaluate(el=>({color:getComputedStyle(el).color,weight:Number(getComputedStyle(el).fontWeight)}));
  result.prizeStyle=prizeStyle;
  assert.equal(prizeStyle.color,'rgb(25, 62, 107)','Prize color not published');
  assert(prizeStyle.weight>=700,'Prize text not bold');
  assert.equal(mergedRows,result.renderedRows,'Missing combined prize/court data or shifted columns');
  const served=await table.locator('tbody tr[data-tennis-source="LiveTennisAPI"]').evaluateAll(rows=>rows.map(r=>({id:r.dataset.fixtureId,alt:r.dataset.alternateId,round:r.cells[2].dataset.exportRound})));
  let net;
  if(served.some(r=>r.alt)){
   const receipt=await page.request.get(origin+'/api/data/tennis-net/'+today+'.json.gz');
   assert(receipt.ok());
   const raw=await receipt.body();
   net=JSON.parse(raw[0]===31&&raw[1]===139?gunzipSync(raw):raw);
  }
  const displayedStamp=await page.locator('#daily-live-tennis-source').getAttribute('data-checked-at');
  assert.equal(displayedStamp,doc.checkedAt,'Displayed source observation does not match the public shard');
  assert.deepEqual(coveredIds(served,doc,net),ids.slice().sort(),'Rendered LiveTennisAPI rows differ from the public source index');
  result.verifiedAliases=served.filter(r=>r.alt).length;
  assert(result.renderedRows>=result.fixtureIndexCount-result.verifiedAliases,'Missing Daily matches');
  result.browserRenderingVerified=true;
  // Verify career-high separately so fixture rendering success is reported even if enrichment fails.
  await page.waitForFunction(()=>document.querySelector('#daily-career-high-coverage')&&!document.querySelector('#daily-career-high-coverage')?.textContent.includes('กำลังโหลด'),{},{timeout:90000});
  result.careerHighCells=await table.locator('tbody .daily-career-high').count();
  result.availableCareerHighCells=await table.locator('tbody .daily-career-high').evaluateAll(nodes=>nodes.filter(el=>/สูงสุด\s*#\d+/.test(el.textContent)).length);
  result.compressedProfileReceived=result.assetResponses.some(r=>r.path.endsWith('/career-high.json.gz')&&r.status===200);
  if(result.availableCareerHighCells>0)assert(result.compressedProfileReceived,'Numbers shown without a successful compressed profile request');
  result.careerHighVerified=result.availableCareerHighCells>0;
  const styled=await table.locator('tbody .daily-career-high-number').evaluateAll(nodes=>nodes.map(el=>({color:getComputedStyle(el).color,weight:Number(getComputedStyle(el).fontWeight),size:parseFloat(getComputedStyle(el).fontSize)})));
  result.blueCareerHighNumbers=styled.filter(v=>v.color==='rgb(21, 85, 182)'&&v.weight>=700&&v.size>=18).length;
  result.visibleCareerHighAvailablePct=result.careerHighCells?Number((100*result.availableCareerHighCells/result.careerHighCells).toFixed(2)):null;
  result.careerHighStyleVerified=result.blueCareerHighNumbers===styled.length&&styled.length===result.availableCareerHighCells;
  assert(result.careerHighStyleVerified,'Career high rank color/size/weight is not fully published');
  const coverage=page.locator('#daily-career-high-coverage');
  await coverage.waitFor({state:'attached',timeout:90000});
  const summary=await coverage.locator('summary').innerText();
  assert(summary.includes('90%'),'New career-high coverage target absent');
  const all=await coverage.locator('tbody tr').evaluateAll(rows=>rows.map(row=>Array.from(row.cells,c=>c.textContent.trim())));
  assert(all.length>=1&&all[0][0]==='ทั้งหมด','Missing coverage total');
  const coverageHead=await coverage.locator('thead th').allTextContents();
  assert.deepEqual(coverageHead,['กลุ่ม','แมตช์','ช่องนักกีฬา','ยืนยันตลอดอาชีพ','ดีที่สุดในคลังเท่านั้น','รอตรวจข้อขัดแย้ง','ยังขาด','ยังไม่เชื่อมตัวตน/ประเภท','Coverage ยืนยัน','รวมหลักฐานในคลัง','A/B ยืนยันครบ (แมตช์)','เป้าหมาย 90% (ช่อง)','ขาดจากเป้าหมายยืนยัน','ขาดจากเป้าหมายรวมคลัง'],'Unexpected career-high coverage schema');
  const parse=(row)=>{
   assert.equal(row.length,coverageHead.length,'Coverage row width mismatch');
   const n=i=>{assert(/^\d+$/.test(row[i]),'Invalid count '+row[i]);const v=Number(row[i]);assert(Number.isSafeInteger(v));return v};
   const [matches,slots,confirmed,archiveOnly,review,missing,unlinked]=[1,2,3,4,5,6,7].map(n);
   const bothSidesConfirmed=n(10),target=n(11),confirmedShortfall=n(12),availableShortfall=n(13);
   assert.equal(confirmed+archiveOnly+review+missing+unlinked,slots,'Coverage denominator mismatch');
   assert(bothSidesConfirmed<=matches,'A/B confirmed match count exceeds total');
   assert.equal(target,Math.ceil(slots*.9));
   assert.equal(confirmedShortfall,Math.max(0,target-confirmed));
   assert.equal(availableShortfall,Math.max(0,target-confirmed-archiveOnly-review));
   const pct=k=>slots?(100*k/slots).toFixed(2)+'%':'—';
   assert.equal(row[8],pct(confirmed),'Confirmed coverage percent mismatch');
   assert.equal(row[9],pct(confirmed+archiveOnly+review),'Available coverage percent mismatch');
   return {group:row[0],matches,slots,confirmed,archiveOnly,review,missing,unlinked,bothSidesConfirmed,target,confirmedShortfall,availableShortfall,confirmedPct:slots?Number((100*confirmed/slots).toFixed(2)):null};
  };
  result.coverageTotal=parse(all[0]);
  result.coverageByDiscipline=all.slice(1).filter(r=>['เดี่ยว','คู่','ยังไม่ยืนยันประเภท'].includes(r[0])).map(parse);
  assert.equal(result.coverageTotal.matches,result.renderedRows);
  for(const field of ['matches','slots','confirmed','archiveOnly','review','missing','unlinked','bothSidesConfirmed']){
   assert.equal(result.coverageByDiscipline.reduce((n,r)=>n+r[field],0),result.coverageTotal[field],'Discipline total mismatch: '+field);
  }
  result.careerHighCoverageVerified=true;
  // Separate actual network waits from frontend work instead of guessing at a speedup.
  result.dailyResourceTiming=await page.evaluate(()=>performance.getEntriesByType('resource').map(e=>{
   const path=new URL(e.name,location.href).pathname;
   return {path,startMs:Math.round(e.startTime),durationMs:Math.round(e.duration),responseEndMs:Math.round(e.responseEnd),transferBytes:e.transferSize,encodedBytes:e.encodedBodySize,decodedBytes:e.decodedBodySize};
  }).filter(e=>/\/(?:daily\.js|runtime-data\.js|daily\/index\.json|daily\/edition-surfaces\.json|daily\/dates\/[^/]+\.json\.gz|career-high(?:-resolver\.js|\.json(?:\.gz)?)|moviodds-daily\/tennis\/[^/]+\.json\.gz)$/.test(e.path)));
  result.navigationTiming=await page.evaluate(()=>{const n=performance.getEntriesByType('navigation')[0];return n?{responseStartMs:Math.round(n.responseStart),domContentLoadedMs:Math.round(n.domContentLoadedEventEnd)}:null});
 }catch(e){result.failure=String(e).slice(0,800);throw e}
 finally{
  fs.writeFileSync(dir+'/result.json',JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result,null,2));
  await page.screenshot({path:dir+'/daily.png',timeout:10000}).catch(()=>{});
  await browser.close();
 }
}
if(process.argv.includes('--self-test')){
 const alt={id:'lta-tennis-2',date:today,status:'scheduled',start:today+'T10:00:00Z',gender:'men',competition:'Test',a:'A',b:'B',roundCode:'F'};
 const rendered=[{id:'lta-tennis-1',alt:alt.id,round:'F'}];
 const doc={date:today,matches:[alt]},net={date:today,provider:'TennisExplorer.net',bindings:[{id:rendered[0].id,date:today,liveStart:alt.start,alternate:{...alt}}]};
 assert.deepEqual(coveredIds(rendered,doc,net),['lta-tennis-1','lta-tennis-2']);
 assert.throws(()=>coveredIds(rendered,doc,null));
 assert.throws(()=>coveredIds([...rendered,...rendered],doc,net));
 net.bindings[0].alternate.a='B';
 assert.throws(()=>coveredIds(rendered,doc,net));
 const row={id:'lta-tennis-fixture-123',provider:'LiveTennisAPI',date:today,status:'scheduled'};
 assert(validIds([row,{...row,id:'lta-tennis-123'}]));
 assert(!validIds([row,row]));
 for(const patch of [{id:'lta-tennis-fixture-0'},{status:'completed'},{status:'live'},{date:'wrong'},
  {provider:'other'},{finalResult:{}},{liveSnapshot:{}},{matchFields:{}}])assert(!validIds([{...row,...patch}]));
 console.log('PASS distinct fixture/match namespaces, duplicate rejection and result isolation');
}else run().catch(e=>{console.error(e);process.exitCode=1});
