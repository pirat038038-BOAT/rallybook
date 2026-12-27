'use strict';
// Use the existing release test's local-only Playwright transport.
const assert=require('node:assert/strict');
module.exports=async function testDeep(page,origin,sports){
  const result=[];
  const tab=id=>page.locator('[data-view="'+id+'"]').click();
  const select=(id,k)=>page.locator('#'+id).selectOption(k);
  async function ready(){
    await page.waitForFunction(()=>!document.getElementById('study').hidden||!document.getElementById('retry').hidden);
    assert.equal(await page.locator('#retry').isVisible(),false,await page.locator('#message').textContent());
  }
  await page.goto(origin+'/research-deep.html?sport=football');
  for(const sport of sports){
    if(sport!=='football')await page.locator('[data-sport="'+sport+'"]').click();
    await ready();
    assert.equal(await page.locator('#modules').getAttribute('href'),'sports-research.html?sport='+sport);
    await tab('overview');
    assert.notEqual(await page.locator('#metrics b').first().innerText(),'—');
    await tab('markets');
    if(sport==='football'){
      for(const market of ['1x2','ah','ou','dc']){
        await select('market',market);
        assert.ok(await page.locator('#quoteTable tbody tr').count(),market);
      }
      const download=page.waitForEvent('download');
      await page.locator('#quoteCsv').click();
      assert.match((await download).suggestedFilename(),/football-prices\.csv$/);
    }
    await select('market','ah');
    await select('mode','theory');
    await page.fill('#line','-0.25');
    await page.dispatchEvent('#line','change');
    assert.equal(await page.locator('#marketTable tbody tr').count(),2);
    await tab('periods');
    if(sport==='football'){
      await select('provider','OpenLigaDB');
      await select('period','h1');
      await select('venue','away');
      assert.notEqual(await page.locator('#metrics b').first().innerText(),'—');
    }
    assert.ok(await page.locator('#periodTable tbody tr').count()>=3);
    await tab('leagues');
    await page.locator('#leagueTable button.link').first().click();
    await page.locator('#teamTable button.link').first().click();
    await select('opponent',{index:1});
    await tab('games');
    const match=await page.locator('#gameTable tbody tr').first().innerText();
    if(['football','tabletennis'].includes(sport)){
      await page.reload();
      await ready();
      assert.ok(await page.inputValue('#teamQuery'));
      assert.ok(await page.inputValue('#opponent'));
      assert.equal(await page.locator('#gameTable tbody tr').first().innerText(),match);
    }
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),sport);
    assert.ok(await page.locator('#sports button').evaluateAll(tabs=>
      tabs.every(tab=>tab.scrollWidth<=tab.clientWidth+1)),sport+' labels fit on mobile');
    result.push({sport,verified:true});
    if(sport==='tennis')await page.setViewportSize({width:375,height:850});
  }
  return result;
};
