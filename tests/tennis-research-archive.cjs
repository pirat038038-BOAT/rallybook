// Browser smoke against the actual checked-out Rallybook Tennis archive.
// No external odds API, no production writes, no mock match results.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const http=require('node:http');
const path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve('dist'),evidence=path.resolve(process.env.RESEARCH_EVIDENCE_DIR||'tennis-research-evidence');
fs.mkdirSync(evidence,{recursive:true});
const index=JSON.parse(fs.readFileSync(path.join(root,'daily/index.json'),'utf8'));
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
const days=Object.keys(index.dates).filter(d=>d<today&&index.dates[d].matches>0&&fs.existsSync(path.join(root,'daily/dates',d+'.json.gz'))).sort().slice(-14);
assert(days.length>=7,'Insufficient historical days in checkout');
const from=days[0],to=days.at(-1),errors=[],requests=new Map(),checks=[];
let rejectArchive=false;
const server=http.createServer((req,res)=>{
 try{
  let url=decodeURIComponent(new URL(req.url,'http://localhost').pathname).replace(/^\/api\/data\//,'/');
  if(url==='/runtime-data.js'&&!fs.existsSync(path.join(root,'runtime-data.js'))){res.writeHead(200,{'Content-Type':'text/javascript'});return res.end('')}
  const file=path.resolve(root,'.'+url);
  if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);return res.end('not found')}
  if(url.startsWith('/daily/dates/')){requests.set(url,(requests.get(url)||0)+1);if(rejectArchive){res.writeHead(503);return res.end('test transport failure')}}
  const ext=path.extname(file),type=({'.html':'text/html; charset=utf-8','.js':'application/javascript; charset=utf-8','.css':'text/css','.json':'application/json','.gz':'application/octet-stream'})[ext]||'application/octet-stream';
  res.writeHead(200,{'Content-Type':type,'Cache-Control':'no-store'});fs.createReadStream(file).pipe(res);
 }catch{res.writeHead(500);res.end('error')}
});
(async()=>{
 let browser,page;
 try{
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH});
  page=await browser.newPage({timezoneId:'Asia/Bangkok',viewport:{width:1440,height:900}});
  page.on('pageerror',e=>errors.push(e.message));
  page.on('dialog',d=>d.accept());
  await page.goto('http://127.0.0.1:'+server.address().port+'/sports-research.html?sport=tennis#research-module-1',{waitUntil:'domcontentloaded'});
  const ready=()=>page.waitForFunction(()=>!document.getElementById('load').disabled,undefined,{timeout:120000});
  await ready();
  await page.locator('#from').fill(from);await page.locator('#to').fill(to);
  await page.locator('#from').dispatchEvent('change');await page.locator('#to').dispatchEvent('change');
  await page.locator('#load').click();await ready();
  const status=await page.locator('#status').innerText();
  assert.match(status,/Rallybook Tennis/);assert(!status.startsWith('โหลดไม่ได้'),status);
  assert.equal(await page.locator('#tennisModuleReadiness tbody tr').count(),53);
  assert(await page.locator('#scope option').count()>0,'No valid scopes');
  assert(await page.locator('#autoImportTable tbody tr').count()>0,'Shared import snapshot missing');
  checks.push({check:'shared real archive',status,from,to});
  const oldCount=await page.locator('#a option').count();
  rejectArchive=true;await page.locator('#load').click();await ready();rejectArchive=false;
  assert.match(await page.locator('#status').innerText(),/ใช้ snapshot เดิม/);
  assert.equal(await page.locator('#a option').count(),oldCount,'Same-scope reload lost players');
  checks.push({check:'transport failure retains prior data',pass:true});
  const options=await page.locator('#a option').evaluateAll(nodes=>nodes.map(n=>n.value).filter(Boolean));
  assert(options.length>=2,'Insufficient player choices');
  await page.locator('#a').selectOption(options[0]);await page.locator('#b').selectOption(options[1]);
  assert(await page.locator('#form tbody tr').count()>0,'Form calculation missing');
  assert(await page.locator('#qualitytable tbody tr').count()>0,'Quality calculation missing');
  assert(await page.locator('#autoStatsTable tbody tr').count()>0,'Statistics snapshot missing');
  assert(await page.locator('#autoQualityFields tbody tr').count()>0,'Quality snapshot missing');
  assert(await page.locator('#autoCoverageTable tbody tr').count()>0,'Coverage snapshot missing');
  const setRows=await page.locator('#periodTable tbody tr').count();
  checks.push({check:'actual set score rows',rows:setRows,detail:await page.locator('#periodStatus').innerText()});
  await page.evaluate(()=>{location.hash='research-module-5'});
  await page.waitForFunction(()=>document.querySelector('#research-module-5').closest('section').classList.contains('research-view-active-v37'));
  assert(await page.locator('#tennisCareerTable tbody tr').count()>0,'Selected player evidence missing');
  await page.locator('#tennisCareerLoad').click();
  await page.waitForFunction(()=>!document.getElementById('tennisCareerLoad').disabled,undefined,{timeout:90000});
  const careerStatus=await page.locator('#tennisCareerStatus').innerText();
  assert.match(careerStatus,/โหลดคลัง Career High/);
  assert(!careerStatus.includes('อ่านคลังไม่ได้'),careerStatus);
  assert(await page.locator('#tennisCareerCsv').isEnabled(),'Player evidence export disabled');
  const downloadPromise=page.waitForEvent('download');
  await page.locator('#tennisCareerCsv').click();
  const download=await downloadPromise,output=path.join(evidence,'player-evidence.csv');
  await download.saveAs(output);
  const csv=fs.readFileSync(output,'utf8');
  assert.match(csv,/"confirmed_career_high"/);assert.match(csv,/"last_match_rank"/);assert.match(csv,/"archive_best_rank"/);
  checks.push({check:'Career High real archive',status:careerStatus,rows:await page.locator('#tennisCareerTable tbody tr').count(),csv:download.suggestedFilename()});
  const checksByModule=[];
  for(let i=1;i<=53;i++){
   const id='research-module-'+i;
   await page.evaluate(id=>{location.hash=id},id);
   await page.waitForFunction(id=>{const h=document.getElementById(id);return h&&h.closest('section').classList.contains('research-view-active-v37')},id,{timeout:10000});
   const data=await page.locator('#'+id).evaluate(h=>{
    const s=h.closest('section');
    return {title:h.textContent.trim(),tableRows:s.querySelectorAll('tbody tr').length,controls:[...s.querySelectorAll('button')].map(b=>({id:b.id,enabled:!b.disabled})),status:[...s.querySelectorAll('[role=status],p[id]')].map(p=>p.textContent.trim()).filter(Boolean).map(x=>x.slice(0,400))}
   });
   checksByModule.push({module:i,navigation:'PASS',...data});
  }
  checks.push({check:'53 module navigation and control inventory',modules:checksByModule});
  assert.equal(errors.length,0,errors.join('\n'));
  await page.evaluate(()=>{location.hash='research-module-1'});
  await page.screenshot({path:path.join(evidence,'tennis-module-center.png'),fullPage:true});
  await page.waitForFunction(()=>document.querySelector('#research-module-1').closest('section').classList.contains('research-view-active-v37'));
  const expectedStart=n=>new Date(Date.parse(to)-(n-1)*86400000).toISOString().slice(0,10);
  for(const n of [30,60,90,180,365]){
   await page.locator('#tennisHistoryRange').selectOption(String(n));
   assert.equal(await page.locator('#from').inputValue(),expectedStart(n),'Incorrect range '+n);
  }
  const yearly=Object.entries(index.dates).filter(([d])=>d>=expectedStart(365)&&d<=to);
  const yearlyEstimate=yearly.reduce((sum,[,v])=>sum+v.matches,0);
  assert(yearlyEstimate>0&&yearlyEstimate<=200000,'Yearly source rows exceed configured limit');
  await page.locator('#load').click();
  await page.waitForFunction(()=>!document.getElementById('load').disabled,undefined,{timeout:300000});
  const yearlyStatus=await page.locator('#status').innerText();
  assert.match(yearlyStatus,/Rallybook Tennis/);assert(!yearlyStatus.startsWith('โหลดไม่ได้'),yearlyStatus);
  assert.match(yearlyStatus,/\/ 365 วัน/);
  assert(await page.locator('#autoCoverageTable tbody tr').count()>0,'Yearly coverage report missing');
  assert(await page.locator('#autoStatsTable tbody tr').count()>0,'Yearly statistical report missing');
  assert(await page.locator('#tennisModuleReadiness tbody tr').count()===53,'Yearly module inventory missing');
  checks.push({check:'365-day real archive',from:expectedStart(365),to,indexDays:yearly.length,indexRows:yearlyEstimate,status:yearlyStatus});
  assert.equal(errors.length,0,errors.join('\n'));
  await page.screenshot({path:path.join(evidence,'tennis-yearly-history.png'),fullPage:true});
 }catch(e){checks.push({check:'failure',error:e.stack});if(page)await page.screenshot({path:path.join(evidence,'failure.png'),fullPage:true}).catch(()=>{});throw e}
 finally{
  fs.writeFileSync(path.join(evidence,'report.json'),JSON.stringify({basis:'real checkout archive; module navigation is not full functional certification',from,to,checks,errors,requests:[...requests]},null,2));
  if(browser)await browser.close();await new Promise(r=>server.close(r));
 }
})().catch(e=>{console.error(e);process.exitCode=1});
