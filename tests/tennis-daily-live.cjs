const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require('playwright');
const origin='https://rallybook-wta-th.primebead25.chatgpt.site';
const dir='tennis-daily-live-evidence';
const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
async function run(){
 fs.mkdirSync(dir,{recursive:true});
 const browser=await chromium.launch();
 const page=await browser.newPage({timezoneId:'Asia/Bangkok',viewport:{width:1600,height:900}});
 const result={date:today,browserRenderingVerified:false,careerHighVerified:false,fixtureIndexCount:null,renderedRows:null,errors:[],assetResponses:[]};
 page.on('pageerror',e=>result.errors.push(String(e).slice(0,300)));
 page.on('response',r=>{const u=new URL(r.url());if(u.origin===origin&&/\/(daily\.js|career-high-resolver\.js|career-high\.json(?:\.gz)?|daily\/index\.json|daily\/dates\/[^/]+\.json\.gz)$/.test(u.pathname))result.assetResponses.push({path:u.pathname,status:r.status()})});
 try{
  const idx=await page.request.get(origin+'/api/data/daily/index.json',{timeout:30000});
  assert.equal(idx.status(),200,'Fixture index unavailable');
  const data=await idx.json();
  result.fixtureIndexCount=data.dates?.[today]?.matches??null;
  result.fixtureSourceUpdatedAt=data.lastSuccessAt||data.updatedAt||null;
  assert(Number.isSafeInteger(result.fixtureIndexCount)&&result.fixtureIndexCount>0,'No verified today fixtures in public index');
  const response=await page.goto(origin+'/index.html?section=daily&day='+today,{waitUntil:'domcontentloaded',timeout:60000});
  assert.equal(response.status(),200,'Daily HTML unavailable');
  assert.equal(new URL(page.url()).origin,origin);
  const table=page.locator('#daily-results table.daily-compact-table');
  await table.locator('tbody tr').first().waitFor({state:'visible',timeout:90000});
  assert.equal(await page.locator('#daily-date').inputValue(),today);
  const head=await table.locator('thead th').allTextContents();
  assert.equal(head[6],'อันดับ A');assert.equal(head[8],'อันดับ B');
  result.renderedRows=await table.locator('tbody tr').count();
  assert(result.renderedRows>=result.fixtureIndexCount,'Rendered table has fewer rows than verified public index');
  result.browserRenderingVerified=true;
  // Verify career-high separately so fixture rendering success is reported even if enrichment fails.
  await page.waitForFunction(()=>[...document.querySelectorAll('#daily-results table.daily-compact-table tbody .daily-career-high')].some(el=>/สูงสุด\s*#\d+/.test(el.textContent)),{},{timeout:90000});
  result.careerHighCells=await table.locator('tbody .daily-career-high').count();
  result.availableCareerHighCells=await table.locator('tbody .daily-career-high').evaluateAll(nodes=>nodes.filter(el=>/สูงสุด\s*#\d+/.test(el.textContent)).length);
  result.compressedProfileReceived=result.assetResponses.some(r=>r.path.endsWith('/career-high.json.gz')&&r.status===200);
  assert(result.compressedProfileReceived,'No successful compressed profile request observed');
  result.careerHighVerified=true;
  // Distinguish a rank confirmed by saved profile evidence from archive-only best.
  result.rankAudit=await table.locator('tbody tr').evaluateAll(rows=>{
   const wanted=new Set(['Darwin Blanch','Federico Cina','Martin Landaluce','Joel Schwaerzler','Rei Sakamoto','Pierluigi Basile','Moise Kouame','Jan Kumstat']);
   const audit={confirmed:0,archiveOnly:0,unavailable:0,missing:0,screenshotPlayers:[]};
   for(const row of rows){
    for(const i of [6,8]){
     const cell=row.cells[i],playerCell=row.cells[i-1];if(!cell||!playerCell)continue;
     for(const item of cell.querySelectorAll('.daily-career-high')){
      const text=item.textContent||'';
      const rank=Number(text.match(/สูงสุด\s*#(\d+)/)?.[1])||null;
      const state=rank?(text.includes('ตลอดอาชีพ · ประวัตินักกีฬา')?'confirmed':'archiveOnly'):text.includes('โหลดประวัติไม่สำเร็จ')||text.includes('กำลังโหลด')?'unavailable':'missing';
      audit[state]++;
      const name=playerCell.querySelector('.daily-player-name')?.textContent?.trim();
      if(wanted.has(name)&&playerCell.querySelectorAll('.daily-player-name').length===1){
       const current=Array.from(cell.querySelectorAll('.daily-rank-number')).find(el=>!el.closest('.daily-career-high'))?.textContent||null;
       audit.screenshotPlayers.push({name,side:i===6?'A':'B',current,careerHigh:rank,state,evidence:text.slice(0,220)});
      }
     }
    }
   }
   return audit;
  });
  assert.equal(result.rankAudit.unavailable,0,'Some career-high cells still show loading failure after successful profile request');
  console.log('Screenshot player audit: '+JSON.stringify(result.rankAudit.screenshotPlayers));
 }catch(e){result.failure=String(e).slice(0,800);throw e}
 finally{
  fs.writeFileSync(dir+'/result.json',JSON.stringify(result,null,2)+'\n');
  console.log(JSON.stringify(result,null,2));
  await page.screenshot({path:dir+'/daily.png',timeout:10000}).catch(()=>{});
  await browser.close();
 }
}
run().catch(e=>{console.error(e);process.exitCode=1});
