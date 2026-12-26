const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const seen=[],window={location:{href:'https://rallybook-wta-th.primebead25.chatgpt.site/sports?sport=football',origin:'https://rallybook-wta-th.primebead25.chatgpt.site'},fetch:(...args)=>{seen.push(args);return Promise.resolve('ok')}};
vm.runInNewContext(fs.readFileSync('dist/runtime-data.js','utf8'),{window,URL,Request});
window.fetch('daily/index.json',{cache:'no-store'});assert.equal(String(seen.pop()[0]),window.location.origin+'/api/data/daily/index.json');
window.fetch('/daily/dates/2026-11-27.json.gz?refresh=1');assert.equal(String(seen.pop()[0]),window.location.origin+'/api/data/daily/dates/2026-11-27.json.gz?refresh=1');
window.fetch('https://example.com/data.json');assert.equal(seen.pop()[0],'https://example.com/data.json');
window.fetch('/api/updates/status');assert.equal(seen.pop()[0],'/api/updates/status');
window.fetch('sports.html');assert.equal(seen.pop()[0],'sports.html');
const r=new Request(window.location.origin+'/daily/index.json',{headers:{Accept:'application/json'}});window.fetch(r);const rr=seen.pop()[0];assert(rr instanceof Request);assert(rr.url.endsWith('/api/data/daily/index.json'));assert.equal(rr.headers.get('Accept'),'application/json');

// The standalone calculators use bundled scripts. Never route their private
// data or local catalog through the sports Worker.
const packaged = new Set(require('../offline-risk/assets.json'));
const standalone = new Set([
  'bankroll-risk-studio.html', 'capital-goal-protection.html', 'capital-ledger.html',
  'capital-multi-currency.html', 'capital-multi-portfolio.html', 'deep-sports-risk.html',
  'financial-monte-carlo.html', 'historical-data-quality.html', 'master-capital-growth.html',
  'risk-improvement.html', 'sports-research-evidence.html'
]);
for (const f of fs.readdirSync('dist').filter(f=>f.endsWith('.html'))) {
  const s=fs.readFileSync('dist/'+f,'utf8');
  const sources = [...s.matchAll(/<script\b[^>]*src=["']([^"']+)/gi)].map(m=>m[1]);
  if (standalone.has(f)) {
    assert(packaged.has(f) && !s.includes('runtime-data.js'), f);
    assert(sources.length || (f==='bankroll-risk-studio.html' && s.includes('<script>')), f);
    for (const src of sources) {
      assert(/^[a-z0-9-]+\.js$/.test(src) && packaged.has(src) &&
        fs.statSync('dist/'+src).isFile() && src!=='runtime-data.js', f+': '+src);
    }
    continue;
  }
  assert(s.includes('/runtime-data.js?v=github-20261127'),f);
  for (const src of sources)
    assert(src.startsWith('/api/data/')||src.startsWith('/runtime-data.js')||src.startsWith('https:'), f+': '+src);
}
console.log('Data bridge checks and offline script isolation passed.');
