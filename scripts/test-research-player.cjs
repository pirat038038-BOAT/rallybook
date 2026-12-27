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
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),sport);
  if(sport==='chess'){
   await $('toggle').click();
   assert.equal(await page.locator('#role option').count(),3);
  }
  if(['mma','muaythai','boxing'].includes(sport))assert.equal(await $('scoring').isVisible(),false);
 }
 return {sports,filters:true,download:true};
};
