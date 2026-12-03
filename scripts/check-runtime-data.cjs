const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const seen=[],window={location:{href:'https://rallybook-wta-th.primebead25.chatgpt.site/sports?sport=football',origin:'https://rallybook-wta-th.primebead25.chatgpt.site'},fetch:(...args)=>{seen.push(args);return Promise.resolve('ok')}};
vm.runInNewContext(fs.readFileSync('dist/runtime-data.js','utf8'),{window,URL,Request});
window.fetch('daily/index.json',{cache:'no-store'});assert.equal(String(seen.pop()[0]),window.location.origin+'/api/data/daily/index.json');
window.fetch('/daily/dates/2026-11-27.json.gz?refresh=1');assert.equal(String(seen.pop()[0]),window.location.origin+'/api/data/daily/dates/2026-11-27.json.gz?refresh=1');
window.fetch('https://example.com/data.json');assert.equal(seen.pop()[0],'https://example.com/data.json');
window.fetch('/api/updates/status');assert.equal(seen.pop()[0],'/api/updates/status');
window.fetch('sports.html');assert.equal(seen.pop()[0],'sports.html');
const r=new Request(window.location.origin+'/daily/index.json',{headers:{Accept:'application/json'}});window.fetch(r);const rr=seen.pop()[0];assert(rr instanceof Request);assert(rr.url.endsWith('/api/data/daily/index.json'));assert.equal(rr.headers.get('Accept'),'application/json');
for(const f of fs.readdirSync('dist').filter(f=>f.endsWith('.html'))){const s=fs.readFileSync('dist/'+f,'utf8');if(f==='betting-studio.html'){const scripts=Array.from(s.matchAll(/<script\b[^>]*src=["']([^"']+)/g),m=>m[1]);assert.deepEqual(scripts,['betting-studio-core.js','betting-studio-xlsx.js','betting-studio-dropdowns.js','betting-studio-reports.js','betting-studio-finance.js','betting-studio-vault.js','betting-studio-ui.js'], 'offline Studio dependency contract');for(const p of scripts)assert(fs.existsSync('dist/'+p),p);continue;} assert(s.includes('/runtime-data.js?v=github-20261127'),f);for(const m of s.matchAll(/<script\b[^>]*src=["']([^"']+)/g))assert(m[1].startsWith('/api/data/')||m[1].startsWith('/runtime-data.js')||m[1].startsWith('https:'),f+': '+m[1]);}
console.log('Data bridge: same-origin only, gzip/query support, Request headers, external URLs, and all original page script paths passed.');
