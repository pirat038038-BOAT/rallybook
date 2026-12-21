const assert = require('node:assert/strict');

// Only name links count. Exclude rank/source links, team headings and court filters.
async function tennisProfiles(page, day) {
  const rows = await page.evaluate(() => {
    const side = cell => {
      const names = [...cell.querySelectorAll('a.daily-player-name, a:has(> strong.daily-player-name)')];
      const links = names.filter(a => {
        const u = new URL(a.href);
        return u.origin === location.origin &&
          ((u.pathname === '/player.html' && (u.searchParams.has('source') || u.searchParams.has('player'))) ||
           (u.searchParams.get('section') === 'history' && (u.searchParams.has('a') || u.searchParams.has('ma'))));
      });
      const copy = cell.cloneNode(true);
      copy.querySelectorAll('small').forEach(el => el.remove());
      // The older primary template also adds a break between two surface filters.
      const members = copy.querySelector('br') || copy.textContent.includes('/') || names.length===2 ? 2 : 1;
      if (links.length>members) throw Error('More internal links than players');
      const issues = [...cell.querySelectorAll('span[data-tennis-member]')].map(el=>el.nextElementSibling?.textContent);
      return {members, issues, links:links.map(a => ({name:a.textContent.trim(),href:a.href,binding:a.dataset.binding}))};
    };
    return [...document.querySelectorAll('#daily-results td[data-export-date]')].map(td => {
      const tr = td.parentElement;
      return {provider:tr.dataset.tennisSource || 'primary', a:side(tr.cells[4]), b:side(tr.cells[6])};
    });
  });
  const summary = list => Object.fromEntries(['a','b'].map(side => {
    const sides = list.map(r => r[side]);
    return [side,{linkedRows:sides.filter(x => x.links.length).length,
      issues:sides.flatMap(x=>x.issues).reduce((counts,k)=>({...counts,[k]:(counts[k]||0)+1}),{}),
      linkedMembers:sides.reduce((n,x) => n+x.links.length,0),
      members:sides.reduce((n,x) => n+x.members,0),
      doublesMembers:sides.reduce((n,x) => n+(x.members>1 ? x.members : 0),0),
      linkedDoublesMembers:sides.reduce((n,x) => n+(x.members>1 ? x.links.length : 0),0)}];
  }));
  console.log('TENNIS_LINKS',day,JSON.stringify({rows:rows.length,...summary(rows),
    providers:Object.fromEntries([...new Set(rows.map(r=>r.provider))].map(p=>[p,summary(rows.filter(r=>r.provider===p))]))}));
  if (!rows.length) {
    console.log('TENNIS_EMPTY',day,(await page.locator('#daily-results').innerText()).slice(0,220));
    return;
  }
  const examples = new Set();
  for (const row of rows) {
    const sources = new Set();
    for (const side of ['a','b']) {
      for (const [member,entry] of row[side].links.entries()) {
        const u = new URL(entry.href);
        const source = u.searchParams.get('source');
        if (!source || u.pathname !== '/player.html') continue;
        assert(!sources.has(source), 'same person occupies two positions');
        sources.add(source);
        const group = [row.provider,side,row[side].members,member,entry.binding||'legacy'].join('/');
        if (examples.has(group)) continue;
        examples.add(group);
        const link = page.locator('#daily-results td:nth-child('+(side==='a'?5:7)+') a')
          .filter({hasText:entry.name});
        const i = await link.evaluateAll((nodes,url)=>nodes.findIndex(a=>a.href===url),entry.href);
        assert(i>=0);
        const [detail] = await Promise.all([page.context().waitForEvent('page'),link.nth(i).click({modifiers:['Control']})]);
        try {
          const history = detail.locator('#profile-matches .player-history');
          await history.waitFor({state:'attached',timeout:60000});
          assert.equal(new URL(detail.url()).origin,u.origin);
          assert.equal(await history.getAttribute('data-source'),source);
          const name = await detail.locator('#player-profile h1').innerText();
          assert(name.trim());
          console.log('TENNIS_HISTORY',day,group,entry.name,'=>',name,detail.url());
        } finally {await detail.close();}
      }
    }
  }
}
module.exports = tennisProfiles;
