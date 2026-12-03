// Static release contract, not a browser or auth test.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const html=fs.readFileSync('dist/sports-research.html','utf8'),gateway=fs.readFileSync('dist/rallybook-systems.html','utf8');
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);assert.equal(new Set(ids).size,ids.length);
const scripts=[...html.matchAll(/<script[^>]+src="([^"]+)"/g)].map(m=>m[1]);
assert.equal(scripts[0],'/runtime-data.js?v=github-20261127');
for(const s of scripts){assert.ok(/^\/(?:api\/data\/|runtime-data\.js)/.test(s),s);assert.ok(fs.existsSync('dist/'+s.split('?')[0].replace(/^\/(?:api\/data\/)?/,'')),s)}
for(const m of html.matchAll(/href="([^"]+)"/g)){const [file,hash]=m[1].split('#'),name=file.split('?')[0];if(!file){assert.ok(ids.includes(hash),'missing anchor '+hash);continue}assert.ok(/^[a-z-]+\.html$/.test(name),name);assert.ok(fs.existsSync(path.join('dist',name)),name);if(hash)assert.ok(fs.readFileSync(path.join('dist',name),'utf8').includes('id="'+hash+'"'),m[1])}
assert.ok(gateway.includes('href="sports-research.html"'));assert.ok(gateway.includes('id="private-workspaces"'));
assert.ok(gateway.includes('href="http://127.0.0.1:8766/sports-entry"'));
for(const s of scripts.filter(s=>s.includes('sports-research'))){const js=fs.readFileSync('dist/'+s.split('/').pop(),'utf8');assert.ok(!/\b(?:localStorage|sessionStorage|indexedDB|document\.cookie|sendBeacon)\b/.test(js),s);assert.ok(!/https?:\/\/127\.0\.0\.1|\/workspace\/api\//.test(js),s);assert.ok(!/method\s*:\s*['"](?:POST|PUT|PATCH|DELETE)/i.test(js),s)}
for(const f of ['sports-research-ui.js','sports-research-history-ui.js']){const js=fs.readFileSync('dist/'+f,'utf8');assert.ok(js.includes("credentials:'omit'"));assert.ok(js.includes("redirect:'error'"))}
console.log('Release static contract passed: anchors, scripts, local-only routes, no public private-store access.');
