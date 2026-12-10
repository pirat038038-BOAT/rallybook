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
