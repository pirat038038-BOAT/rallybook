// Static release contract only; not a browser or live D1 integration test.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const html=fs.readFileSync('dist/sports-research.html','utf8');
const sections=[...html.matchAll(/<h2[^>]*>(\d{2}) ·/g)].map(m=>Number(m[1]));
assert.deepEqual(sections,Array.from({length:53},(_,i)=>i+1),'Research module inventory differs');
const ids=[...html.matchAll(/<[^>]*\bid="([^"]+)"/g)].map(m=>m[1]);
assert.equal(new Set(ids).size,ids.length,'Duplicate HTML IDs');
for(const [i,m] of [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].entries())new vm.Script(m[1],{filename:'sports-research-inline-'+i+'.js'});
for(const m of html.matchAll(/<script[^>]*src=["']([^"']+)/g)){
 const u=new URL(m[1],'https://example.invalid/');
 assert.equal(u.origin,'https://example.invalid','Unexpected external script');
 const path=u.pathname.replace(/^\/api\/data\//,'/').replace(/^\//,'');
 assert.ok(fs.existsSync('dist/'+path),'Missing research dependency '+path);
}
for(const p of ['research-source-center.html','rallybook-systems.html'])assert.ok(fs.existsSync('dist/'+p));
console.log('PASS: 53 research module headings, unique IDs, inline JS syntax and local dependencies (static checks only).');

const panelIds=[...html.matchAll(/<section class="panel" id="research-module-(\d{2})" data-research-group="([a-z]+)">/g)].map(m=>[m[1],m[2]]);
assert.equal(panelIds.length,53);
assert.deepEqual(panelIds.map(x=>Number(x[0])),sections);
assert.equal(panelIds[0][1],'scope');
const menuLinks=[...html.matchAll(/data-research-module="(\d{2})" href="#research-module-\1"/g)].map(m=>Number(m[1]));
assert.deepEqual(menuLinks.sort((a,b)=>a-b),sections.slice(1),'Every research module must be reachable exactly once from the category menu');
assert.equal((html.match(/<details data-research-menu=/g)||[]).length,7);
assert.deepEqual([...html.matchAll(/data-research-sport="([a-z]+)" href="sports-research\.html\?sport=\1#research-module-01"/g)].map(m=>m[1]),['football','tennis','basketball','volleyball','badminton']);
assert.match(html,/href="https:\/\/rallybook-research-workspace\.pirat038038\.workers\.dev\/research-workspace" rel="noopener noreferrer"/);
assert.match(html,/href="research-navigation\.css\?v=2"/);
assert.ok(fs.existsSync('dist/research-navigation.css'));
new vm.Script(fs.readFileSync('dist/research-navigation.js','utf8'));
assert.match(fs.readFileSync('dist/research-navigation.css','utf8'),/\[data-research-group\]\[hidden\]/);
console.log('PASS: five sport routes, seven category groups, 53 numbered panels, private workspace link and navigation syntax (static only).');

for(const id of ['research-find-query','research-find-group','research-find-favorite','research-find-results','research-find-status','research-find-clear'])assert.ok(ids.includes(id),id);
assert.match(html,/research-navigation\.js\?v=2/);
