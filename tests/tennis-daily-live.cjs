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
// Count actual name cells. A directory search is not a verified player link.
// Validate the A/B side and index against their DOM positions, independently
// of the URL. The existing Daily index also supplies the ordered receipt IDs.
function checkMemberLinks(rows,profiles,summary,day=today){
 const unique=new Set(),unresolvedPositions=[];
 let total=0,linked=0,verified=0,reviewed=0,candidate=null,expected=false;
 for(const {id,sides} of rows){
  const key=day+'|'+id;
  const receipt=profiles.fixtures?.[key]||profiles.sourceMembers?.[key];
  const review=profiles.reviewedMembers?.[key];
  if(review){
   const historical=review.method==='draw-history'&&Array.isArray(review.evidence)&&review.evidence.length&&
    review.evidence.every(mid=>/^net-[1-9]\d*$/.test(mid));
   assert((receipt?receipt.date===day:historical)&&review.date===day,'Review without matching Daily receipt');
   assert(Array.isArray(review.ids)&&[2,4].includes(review.ids.length)&&(!receipt||review.ids.length===receipt.ids.length),'Review width mismatch');
   assert(sides.every(side=>side.length*2===review.ids.length),'Review differs from displayed member count');
   for(const [index,slug] of review.ids.entries()){
    if(!slug)continue;
    assert(!receipt?.ids[index]||slug===receipt.ids[index],'Review conflicts with retained member ID');
    expected=true;
   }
  }
  if(receipt?.ids?.some(Boolean))expected=true;
  const used=new Set();
  for(const [i,side] of sides.entries()){
   for(const [member,cell] of side.entries()){
    total++;
    const position=i===0?'a':'b';
    if(!cell.link){
     assert.equal(cell.href,null,'Unverified name links to a profile');
     assert(!review?.ids[i*side.length+member],'Reviewed profile did not render');
     assert.match(id,/^[a-z0-9-]{1,150}$/);
     unresolvedPositions.push({id,side:position,member});
     continue;
    }
    const url=new URL(cell.href,origin),q=url.searchParams,source=q.get('source');
    assert.equal(url.origin,origin);
    assert.equal(url.pathname,'/player.html');
    assert.equal(q.getAll('source').length,1);
    assert.match(source,/^rb:[a-z0-9-]+$/);
    assert(!used.has(source),'Same player assigned twice to a match');
    used.add(source);unique.add(source);linked++;
    const slug=source.slice(3),tour=profiles.byId[slug];
    assert(typeof tour==='string','Unknown or ambiguous player ID');
    if(tour)assert.equal(q.get('tour'),tour);
    const pointers={day:day,fixture:id,side:position,member:String(member)};
    const slot=i*side.length+member,base=receipt?.ids[slot];
    const saved=base||review?.ids[slot];
    if(saved||Object.keys(pointers).some(k=>q.has(k))){
     for(const [k,v] of Object.entries(pointers))assert.deepEqual(q.getAll(k),[v],'Incorrect profile '+k);
    }
    if(!saved)continue; // Archive and name-only links may have no Daily return receipt.
    assert.equal((receipt||review).date,day);
    assert.equal((receipt||review).ids.length,side.length*2);
    assert.equal(slug,saved,'Linked athlete differs from ordered Daily receipt');
    verified++;
    if(!base)reviewed++;
    // Test a newly reviewed link first, then a second doubles member.
    const priority=(base?0:2)+member;
    if(!candidate||priority>candidate.priority)candidate={href:url.href,id,position,member,width:side.length,priority};
   }
  }
 }
 if(expected)assert(candidate,'No usable profile link for any published receipt');
 if(total){
  const counts=summary?.match(/เชื่อมแล้ว (\d+)\/(\d+) ตำแหน่ง · (\d+) คนไม่ซ้ำ/);
  assert.deepEqual(counts?.slice(1).map(Number),[linked,total,unique.size],'Profile counters differ from visible names');
  if(total>linked)assert(summary.includes('รอยืนยัน '+(total-linked)+' ตำแหน่ง'));
 }
 const status=unresolvedPositions.length?'PARTIAL':total?'ALL_LINKED':'NO_POSITIONS';
 return {counts:{status,total,linked,distinct:unique.size,verified,reviewed,unresolvedPositions},candidate};
}
function profileReport({status,total,linked,distinct,verified,reviewed,unresolvedPositions,external,pending,search},day=today){
 const lines=['## Tennis Daily profile links · '+day+' (Bangkok)',''];
 if(!total)return lines.join('\n')+'\nNo individual player positions to assess.\n';
 lines.push('Linked **'+linked+'/'+total+'** displayed player positions, including supplemental listings. Distinct players '+distinct+'.',
  '', 'Matched to ordered receipts **'+verified+'/'+total+'**, including **'+reviewed+'** reviewed links.');
 if(external!==undefined)lines.push('', 'External TennisExplorer.net links '+external+'. Unconfirmed '+pending+' (search available '+search+').');
 if(status==='PARTIAL'){
  lines.push('','> [!WARNING]','> Partial coverage. '+unresolvedPositions.length+'/'+total+' positions without an internal profile.',
   '', '| Fixture ID | Side | Member (zero-based) |','|---|---|---:|');
  // Keep the job summary bounded. The JSON artifact always contains every gap.
  for(const {id,side,member} of unresolvedPositions.slice(0,200))lines.push('| '+id+' | '+side+' | '+member+' |');
  if(unresolvedPositions.length>200)lines.push('','First 200 shown. See result.json for the full list.');
 }
 return lines.join('\n')+'\n';
}
function checkFallbacks(rows,counts,summary){
 const links=new Set();
 let external=0,search=0;
 for(const {sides} of rows){
  const used=new Set();
  for(const member of sides.flat()){
   assert(Number(!!member.link)+Number(!!member.direct)+Number(!!member.search)<=1,'Multiple player destinations');
   if(member.direct){
    assert.match(member.direct,/^https:\/\/tennisexplorer\.net\/player\/[a-z0-9-]{1,100}\/$/);
    assert(!used.has(member.direct),'External player repeated on one fixture');
    used.add(member.direct);links.add(member.direct);external++;
   }
   if(member.search)search++;
  }
 }
 const pending=counts.total-counts.linked-external;
 assert(pending>=search&&Number(summary.external)===external&&Number(summary.pending)===pending&&
        Number(summary.distinctExternal)===links.size,'TennisExplorer counters differ from visible links');
 return {external,distinctExternal:links.size,pending,search};
}
async function verifyProfileJourney(page,table,profiles,result,day=today){
 const rows=await table.locator('tbody tr').evaluateAll(list=>list.map(r=>({
  id:r.dataset.fixtureId,
  sides:[4,6].map(i=>Array.from(r.cells[i].querySelectorAll('[data-tennis-member]'),el=>({
   link:el.hasAttribute('data-daily-profile'),href:el.getAttribute('href'),
   direct:el.querySelector('[data-explorer-profile]')?.getAttribute('href'),
   search:!!el.querySelector('[data-explorer-search]')
  })))
 })));
 const summary=await page.evaluate(()=>document.getElementById('daily-profile-summary')?.textContent);
 const {counts,candidate}=checkMemberLinks(rows,profiles,summary,day);
 if(counts.total&&profiles.explorerLinks){
  const stats=await page.locator('#daily-profile-summary').evaluate(el=>({...el.dataset}));
  Object.assign(counts,checkFallbacks(rows,counts,stats));
 }
 result.profileLinks=counts;
 result.profileReturnVerified=null;
 if(!candidate)return;
 // Keep the original desktop page for the existing screenshot and timings.
 const mobile=await page.context().newPage();
 try{
  await mobile.setViewportSize({width:390,height:844});
  const response=await mobile.goto(candidate.href,{waitUntil:'domcontentloaded',timeout:60000});
  assert.equal(response.status(),200);
  assert.equal(new URL(mobile.url()).origin,origin);
  const box=mobile.locator('#player-daily-origin');
  await box.waitFor({state:'visible',timeout:60000});
  assert(await box.evaluate(el=>el.getBoundingClientRect().width<=innerWidth),'Profile origin overflows mobile viewport');
  const name=(await mobile.locator('#player-profile h1').innerText()).trim();
  const label='เลือก '+name+' · ฝั่ง '+candidate.position.toUpperCase()+(candidate.width===2?' คนที่ '+(candidate.member+1):'');
  assert(name&&(await box.innerText()).includes(label),'Profile origin shows a different player position');
  const link=box.locator('a'),back=new URL(await link.getAttribute('href'),origin);
  assert.equal(back.origin,origin);
  assert.equal(back.pathname,'/index.html');
  for(const [k,v] of Object.entries({section:'daily',day:day,fixture:candidate.id}))assert.deepEqual(back.searchParams.getAll(k),[v]);
  await link.click();
  const target=mobile.locator('#daily-results[data-daily-load-complete="true"] .daily-return-row');
  await target.waitFor({state:'visible',timeout:90000});
  assert.equal(await target.getAttribute('data-fixture-id'),candidate.id);
  assert.equal(await mobile.locator('#daily-date').inputValue(),day);
  const playerCell=target.locator('td').nth(candidate.position==='a'?4:6);
  const returned=await playerCell.locator('[data-tennis-member]').nth(candidate.member).getAttribute('href');
  assert.equal(new URL(returned,origin).searchParams.get('source'),new URL(candidate.href).searchParams.get('source'),'Returned player changed');
  result.profileReturnVerified=true;
 }finally{await mobile.close()}
}
async function run(){
 fs.mkdirSync(dir,{recursive:true});
 const {chromium}=require('playwright');
 const browser=await chromium.launch();
 const context=await browser.newContext({timezoneId:'Asia/Bangkok',viewport:{width:1600,height:900}});
 const page=await context.newPage();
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
  await verifyProfileJourney(page,table,data.tennisProfiles,result);
  const yesterday=new Date(Date.parse(today+'T00:00:00Z')-86400000).toISOString().slice(0,10);
  const historical=data.tennisProfiles;
  if([historical.fixtures,historical.sourceMembers,historical.reviewedMembers].some(
    group=>Object.keys(group||{}).some(k=>k.startsWith(yesterday+'|')))){
   const history=await context.newPage();
   try{
    const response=await history.goto(origin+'/index.html?section=daily&day='+yesterday,{waitUntil:'domcontentloaded',timeout:60000});
    assert.equal(response.status(),200);
    await history.waitForFunction(()=>document.querySelector('#daily-results')?.dataset.dailyLoadComplete==='true',null,{timeout:90000});
    assert.equal(await history.locator('#daily-date').inputValue(),yesterday);
    const rows=history.locator('#daily-results table.daily-compact-table');
    assert(await rows.locator('tbody tr').count(),'No rows rendered for the retained day');
    result.previousDay={date:yesterday};
    await verifyProfileJourney(history,rows,historical,result.previousDay,yesterday);
   }finally{await history.close()}
  }
 }catch(e){result.failure=String(e).slice(0,800);throw e}
 finally{
  fs.writeFileSync(dir+'/result.json',JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result,null,2));
  await page.screenshot({path:dir+'/daily.png',timeout:10000}).catch(()=>{});
  await browser.close();
  if(process.env.GITHUB_STEP_SUMMARY&&result.profileLinks)
   fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,profileReport(result.profileLinks));
  if(process.env.GITHUB_STEP_SUMMARY&&result.previousDay?.profileLinks)
   fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY,profileReport(result.previousDay.profileLinks,result.previousDay.date));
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
 const key=today+'|'+row.id;
 const profiles={byId:{first:'men',second:'women',third:'men',fourth:'women'},fixtures:{[key]:{date:today,ids:['first',null,null,'second']}}};
 const anchor=(slug,side,member)=>({link:true,href:'/player.html?'+new URLSearchParams({
  source:'rb:'+slug,day:today,fixture:row.id,side,member,tour:profiles.byId[slug]
 })});
 const unknown={link:false,href:null};
 const pair=[{id:row.id,sides:[[anchor('first','a',0),unknown],[unknown,anchor('second','b',1)]]}];
 const label='เชื่อมแล้ว 2/4 ตำแหน่ง · 2 คนไม่ซ้ำ · รอยืนยัน 2 ตำแหน่ง';
 const check=()=>checkMemberLinks(pair,profiles,label);
 assert.equal(check().candidate.member,1);
 assert.equal(check().counts.verified,2);
 assert.throws(()=>checkMemberLinks(pair,profiles,null));
 assert.throws(()=>checkMemberLinks(pair,{...profiles,fixtures:{[key]:{date:today,ids:['first',null,null,'other']}}},label));
 assert.throws(()=>checkMemberLinks(pair,profiles,label.replace('2/4','4/4')));
 assert.equal(checkMemberLinks([{id:'tie',sides:[[],[]]}],profiles,null).candidate,null);
 const partial=check().counts;
 assert.deepEqual(partial.unresolvedPositions,[{id:row.id,side:'a',member:1},{id:row.id,side:'b',member:0}]);
 const sample={direct:'https://tennisexplorer.net/player/test-athlete/'};
 const stats={external:'1',pending:'1',distinctExternal:'1'};
 const verify=cell=>checkFallbacks([{sides:[[cell,sample]]}],partial,stats);
 assert.equal(verify({search:true}).search,1);
 for(const bad of [sample,{direct:'https://example.org/player/test/'},{...sample,link:true}])assert.throws(()=>verify(bad));
 assert.throws(()=>checkFallbacks([],partial,stats));
 const warning=profileReport(partial);
 assert.match(warning,/WARNING[\s\S]*2\/4 positions/);
 assert(warning.includes('| '+row.id+' | b | 0 |'));
 assert(!/first|second|player\.html/.test(warning));
 assert.equal(partial.reviewed,0);
 const review={date:today,ids:['first','fourth','third',null]};
 const linkedPair=[{id:row.id,sides:[[anchor('first','a',0),anchor('fourth','a',1)],[anchor('third','b',0),anchor('second','b',1)]]}];
 const full='เชื่อมแล้ว 4/4 ตำแหน่ง · 4 คนไม่ซ้ำ';
 const reviewed=(record,base=profiles)=>checkMemberLinks(linkedPair,{...base,reviewedMembers:{[key]:record}},full);
 const history={...review,method:'draw-history',evidence:['net-51'],ids:['first','fourth','third','second']};
 assert.equal(reviewed(history,{byId:profiles.byId}).counts.verified,4);
 assert.throws(()=>reviewed({...history,evidence:[]},{byId:profiles.byId}));
 const joined=reviewed(review);
 assert.deepEqual(joined.counts,{status:'ALL_LINKED',total:4,linked:4,distinct:4,verified:4,reviewed:2,unresolvedPositions:[]});
 assert(!profileReport(joined.counts).includes('WARNING'));
 assert.equal(joined.candidate.member,1);
 assert.equal(joined.candidate.position,'a');
 const offers={byId:profiles.byId,sourceMembers:profiles.fixtures};
 assert.equal(reviewed({...review,ids:[null,null,'third',null]},offers).candidate.member,0);
 assert.equal(reviewed({...review,ids:['first',null,null,'second']}).counts.reviewed,0);
 assert.throws(()=>reviewed(review,{byId:profiles.byId}));
 assert.throws(()=>reviewed({...review,date:'wrong'}));
 assert.throws(()=>reviewed({...review,ids:[null,'fourth']}));
 assert.throws(()=>reviewed({...review,ids:['second',null,null,null]}),/conflicts/);
 assert.throws(()=>reviewed({...review,ids:[null,'third','fourth',null]}),/ordered Daily receipt/);
 console.log('PASS reviewed empty slots, retained ID conflicts, mobile priority, anonymous coverage and partial warnings');
 for(const bad of [anchor('second','a',1),anchor('second','b',0),anchor('first','b',1),
  {...unknown,href:'/player.html'},{link:true,href:'https://example.org/player.html'},
  {link:true,href:anchor('second','b',1).href+'&member=0'}]){
  pair[0].sides[1][1]=bad;
  assert.throws(check);
 }
 console.log('PASS Daily profile counters, source identity, doubles positions and invalid pointers');
}else run().catch(e=>{console.error(e);process.exitCode=1});
