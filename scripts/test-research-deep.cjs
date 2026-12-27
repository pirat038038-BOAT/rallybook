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
    await page.goto(origin+'/research-deep.html?sport='+sport+'&view=compare');
    await ready();
    assert.ok(await page.locator('#summaryRows .scoreMean').count()>=2,sport);
    await select('preset','year');
    await select('dimension','year');
    await select('measure','for');
    assert.ok(await page.locator('#compareResults').isVisible(),sport);
    await page.check('#completeOnly');
    await page.uncheck('#completeOnly');
    assert.ok(await page.locator('#drillRows tbody tr').count(),sport);
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),sport);
    if(sport==='football'){
      await select('provider','OpenLigaDB');
      await select('preset','year');
      await select('venue','away');
      assert.equal(await page.locator('#summaryRows .scoreMean').count(),3);
      await select('timeline','month');
      await page.locator('#groupRows tbody tr').nth(1).locator('button').first().click();
      assert.equal(await page.inputValue('#drillPeriod'),'h1');
      await page.fill('[data-threshold=h1]','0');
      await page.dispatchEvent('[data-threshold=h1]','change');
      await select('band','over');
      await page.check('#separate');
      await tab('overview');
      await select('preset','30');
      await tab('compare');
      assert.equal(await page.inputValue('#preset'),'year');
      assert.equal(await page.inputValue('#drillPeriod'),'h1');
      assert.equal(await page.inputValue('#band'),'over');
      assert.equal(await page.inputValue('[data-threshold=h1]'),'0');
      await tab('overview');
      assert.equal(await page.inputValue('#preset'),'30');
    }
    await tab('overview');
    await page.goto(origin+'/research-deep.html?sport='+sport+'&view=club');
    await ready();
    await page.locator('#clubChoices button[data-team]').first().click();
    assert.ok(await page.locator('#clubName').innerText(),sport);
    assert.equal(await page.locator('#clubHistory tbody tr').count(),6,sport);
    assert.ok(await page.locator('#clubVenues tbody tr').count()>=3,sport);
    await select('last','15');
    const total=await page.locator('#clubGames tbody tr').count();
    assert.ok(total>0&&total<=15,sport);
    await select('venue','away');
    await select('venue','');
    assert.equal(await page.locator('#clubGames tbody tr').count(),total,sport);
    assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),sport);
    if(sport==='football'){
      await select('clubWidth','0.25');
      await page.locator('#clubPriceTable tbody tr').nth(1).locator('button').click();
      const band=await page.inputValue('#clubBand');
      assert.ok(band);
      await page.reload();
      await ready();
      assert.equal(await page.inputValue('#clubBand'),band);
      const download=page.waitForEvent('download');
      await page.locator('#clubPriceCsv').click();
      assert.match((await download).suggestedFilename(),/football-team-prices\.csv$/);
    }
    await tab('overview');
    result.push({sport,verified:true,compare:true,club:true});
    if(sport==='tennis')await page.setViewportSize({width:375,height:850});
  }
  return result;
};
