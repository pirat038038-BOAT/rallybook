/* Isolated browser regression; requires Playwright and Chromium. No provider calls. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {chromium}=require('playwright');

async function checkTournamentTimeline(browser){
 const page=await browser.newPage({viewport:{width:1280,height:900}});
 try{
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.setContent('<main id="timeline"></main>');
  await page.addScriptTag({path:path.resolve(__dirname,'../dist/tournament-timeline.js')});
  await page.evaluate(()=>{
   const t=window.RallybookTournamentTimeline;
   const make=(title,sport,fixtures)=>({g:t.snapshotGroup({title,sport,fixtures}),desc:{},checked:true,open:()=>{window.openedLeague=title;}});
   t.mount(document.getElementById('timeline'),{sport:'all',date:'2026-12-17',entries:[
    make('Partial league','football',[{id:'one',time:'18:00'},{id:'two',time:''}]),
    make('Unknown league','tennis',[{id:'three',time:''}]),
    make('Cancelled league','basketball',[{id:'four',status:'cancelled'}])
   ]});
  });
  const gap=page.getByRole('button',{name:/Partial league.*ขาดเวลา 1 คู่/});
  assert.equal(await gap.count(),1);
  assert.equal(await page.getByRole('button',{name:/Unknown league.*ขาดเวลา 1 คู่/}).count(),1);
  assert.equal(await page.getByRole('button',{name:/Cancelled league.*ไม่มีคู่ที่เข้าเกณฑ์เวลา/}).count(),1);
  assert.equal(await page.locator('.rb-tl-point').count(),1);
  await page.locator('select').filter({has:page.locator('option[value="0,360"]')}).selectOption('0,360');
  assert.equal(await page.locator('.rb-tl-point').count(),0);
  assert.equal(await gap.count(),1);
  await gap.click();
  assert.equal(await page.evaluate(()=>window.openedLeague),'Partial league');
  const downloadPromise=page.waitForEvent('download');
  await page.getByRole('button',{name:'Export Timeline CSV'}).click();
  const download=await downloadPromise;
  assert.match(download.suggestedFilename(),/Rallybook-timeline-all-/);
  const fs=require('node:fs/promises');
  const csv=await fs.readFile(await download.path(),'utf8');
  assert.match(csv,/คู่ที่ยังไม่ทราบเวลา \(ทั้งวัน\)/);
  assert.match(csv,/"Partial league".*"1"\r?\n/);
  assert.match(csv,/"Cancelled league".*"0"/);
  // Canvas should retain all three leagues and draw no out-of-window bars.
  await page.evaluate(()=>{
   window.ganttLabels=[];
   const original=CanvasRenderingContext2D.prototype.fillText;
   CanvasRenderingContext2D.prototype.fillText=function(...args){
    window.ganttLabels.push(args[0]);return original.apply(this,args);
   };
  });
  const [png]=await Promise.all([
   page.waitForEvent('download'),
   page.getByRole('button',{name:'Export Gantt PNG'}).click()
  ]);
  assert.match(png.suggestedFilename(),/^Rallybook-gantt-all-.*\.png$/);
  const bytes=await fs.readFile(await png.path());
  assert.equal(bytes.readUInt32BE(20),100+3*52);
  const labels=await page.evaluate(()=>window.ganttLabels);
  assert.equal(labels.filter(text=>text.includes('ขาดเวลา 1 คู่')).length,2);
  assert.equal(labels.filter(text=>text.includes('TBD')).length,2);
  assert(labels.includes('ไม่มีคู่ที่เข้าเกณฑ์เวลา'));
  assert(!labels.some(text=>text.includes('18:00')));
  await page.getByRole('checkbox',{name:/Coverage/}).check();
  assert.equal(await page.getByRole('button',{name:/Cancelled league/}).count(),0);
  assert.equal(await gap.count(),1);
  assert.deepEqual(errors,[]);
  console.log('Tournament timeline browser regression passed');
 }finally{await page.close();}
}
module.exports=checkTournamentTimeline;
if(require.main===module){
 (async()=>{
  const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_PATH?{executablePath:process.env.CHROMIUM_PATH}:{})});
  try{await checkTournamentTimeline(browser);}finally{await browser.close();}
 })().catch(error=>{console.error(error);process.exitCode=1;});
}
