'use strict';
const assert=require('node:assert/strict');
module.exports=async function testPlayer(page,origin){
 const $=id=>page.locator('#'+id);
 const ready=async()=>{
  await page.waitForFunction(()=>!document.querySelector('#app').hidden||!document.querySelector('#retry').hidden,null,{timeout:85000});
  assert.equal(await $('retry').isVisible(),false,await $('notice').textContent());
  assert.ok(await $('player').innerText());
  assert.ok(await page.locator('#gameTable tbody tr').count());
 };
 await page.setViewportSize({width:1360,height:890});
 await page.goto(origin+'/sports-research.html?sport=tennis');
 await page.locator('#research-player-picker summary').click();
 await page.locator('[data-player-sport=tennis]').click();
 await page.waitForURL(/research-player\.html/);
 await ready();
 const sports=await page.locator('#sport option').evaluateAll(os=>os.map(o=>o.value));
 assert.equal(new Set(sports).size,19);
 await $('focus').selectOption('tennis-comeback');
 await $('given').selectOption('tennis-split');
 await page.locator('#scenarioDetail summary').click();
 await $('sliceBy').selectOption('recent10');
 await page.locator('[data-show=base]').click();
 assert.equal(await $('segment').inputValue(),'scenario-base');
 assert.ok(await page.locator('#gameTable tbody tr').count());
 await page.reload();await ready();
 assert.equal(await $('focus').inputValue(),'tennis-comeback');
 assert.equal(await $('given').inputValue(),'tennis-split');
 assert.equal(await $('sliceBy').inputValue(),'recent10');
 assert.ok(await $('scenarioSplits').isVisible());
 assert.equal(await $('segment').inputValue(),'scenario-base');
 const metrics=page.waitForEvent('download');
 await $('situationCsv').click();assert.match((await metrics).suggestedFilename(),/tennis-scenarios\.csv$/);
 await $('comparePeers').click();
 await page.locator('#peerList table').waitFor();
 await $('peerName').fill('sabalenka');
 await page.locator('#peerList button[aria-current=true]').first().click();
 assert.equal(await $('focus').inputValue(),'tennis-comeback');
 assert.equal(await $('given').inputValue(),'tennis-split');
 assert.equal(await $('sliceBy').inputValue(),'recent10');
 await $('period').selectOption('p1');
 assert.ok(await $('whole').isVisible());
 await $('whole').click();assert.ok(await $('focus').isVisible());
 await $('browse').click();
 await $('dir_level').selectOption('WTA 500');
 await $('nameSearch').fill('leylah fernandez');
 await page.locator('#dirList button.link').first().click();
 assert.equal(await $('level').inputValue(),'WTA 500');
 await page.locator('#surface [data-key=HARD]').click();
 await $('last').selectOption('10');
 assert.ok(await page.locator('#gameTable tbody tr').count()>0);
 await page.locator('#dimensions [data-key=league]').click();
 await page.locator('#groupTable tbody tr').nth(1).locator('button').click();
 const segment=await $('segment').inputValue();
 assert.ok(segment);
 await page.reload();await ready();
 assert.equal(await $('level').inputValue(),'WTA 500');
 assert.equal(await $('segment').inputValue(),segment);
 assert.equal(await page.locator('#surface [data-key=HARD]').getAttribute('aria-pressed'),'true');
 const dl=page.waitForEvent('download');await $('gamesCsv').click();
 assert.match((await dl).suggestedFilename(),/tennis-matches\.csv$/);
 await page.setViewportSize({width:375,height:850});
 for(const sport of sports.slice(1)){
  await $('sport').selectOption(sport);await ready();
  assert.equal(new URL(page.url()).searchParams.get('sport'),sport);
  assert.equal(await page.locator('#focus option').count(),8);
  assert.ok(await $('focus').isVisible(),sport);
  assert.ok(await page.locator('[data-show=base]').isVisible(),sport);
  await page.locator('#scenarioDetail summary').click();
  assert.ok(await $('scenarioSplits').isVisible(),sport);
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),sport);
  if(['football','mma'].includes(sport)){
   await $('archiveTitle').click();
   const count=page.locator('#archiveFigures b').first();
   assert.equal(await count.innerText(),sport==='football'?'3,997':'7,682');
   assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),sport+' archive');
   if(sport==='football'){
    await $('arcMetric').selectOption('dc');
    assert.match(await $('archiveFigures').innerText(),/2,768/);
    await $('arcMetric').selectOption('ahAway');
    await $('arcPhase').selectOption('archiveClose');
    await page.reload();await ready();
    assert.equal(await $('arcMetric').inputValue(),'ahAway');
    assert.equal(await $('arcPhase').inputValue(),'archiveClose');
    assert.equal(await count.innerText(),'3,995');
    await page.locator('#nationLinks button').last().click();
    assert.match(await $('sample').innerText(),/306/);
    const csv='Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,HTHG,HTAG,B365H,B365D,B365A,B365CH,B365CD,B365CA\nE0,01/09/2025,Demo One,Demo Two,2,1,1,1,2,3,4,1.9,3.1,4\n';
    await $('arcFiles').setInputFiles({name:'sample.csv',mimeType:'text/csv',buffer:Buffer.from(csv)});
    await $('arcApply').click();
    assert.ok(await $('share').isDisabled());
    assert.equal(new URL(page.url()).searchParams.has('team'),false);
    assert.equal(await $('advanced').getAttribute('href'),null);
    await $('toggle').click();
    await $('phase').selectOption('archiveClose');
    await $('toggle').click();
    assert.ok(await $('movements').isVisible());
    await $('arcRemove').click();
    assert.ok(await $('share').isEnabled());
   }else{
    await $('arcMetric').selectOption('2020');
    await $('arcPhase').selectOption('2024');
    assert.equal(await page.locator('#archiveTable tbody tr').count(),6);
   }
  }
  if(sport==='chess'){
   await $('toggle').click();
   assert.equal(await page.locator('#role option').count(),3);
  }
  if(['mma','muaythai','boxing'].includes(sport))assert.equal(await $('scoring').isVisible(),false);
 }
 return {sports,filters:true,download:true};
};
