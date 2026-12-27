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

const controls=[...html.matchAll(/data-research-sport="([a-z]+)"/g)].map(m=>m[1]);
assert.deepEqual(controls,['football','tennis','basketball','volleyball','badminton','beachvolleyball','baseball','hockey','americanfootball','tabletennis']);
const picker=html.match(/<select id="sport">([\s\S]+?)<\/select>/)[1];
assert.deepEqual([...picker.matchAll(/<option value="([a-z]+)"/g)].map(m=>m[1]),controls);
assert.deepEqual([...html.matchAll(/data-research-switch="([a-z]+)"/g)].map(m=>m[1]),controls);
assert.match(html,/id="research-deep-link" href="research-deep.html\?sport=football"/);
const directory=html.match(/<nav [^>]*id="research-directory-v3"[\s\S]*?<\/nav>/)?.[0];
assert(directory,'Missing research directory');
const links=[...directory.matchAll(/<li><a href="#research-module-(\d+)"/g)].map(m=>Number(m[1]));
assert.deepEqual(links.sort((a,b)=>a-b),sections,'Every module needs exactly one directory entry');
const sources=fs.readFileSync('dist/research-source-center.html','utf8');
for(const m of sources.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g))new vm.Script(m[1],{filename:'research-sources.js'});
for(const body of [html,sources]){
 for(const m of body.matchAll(/<link [^>]*href="([^"]+\.css[^"]*)"/g)){
  const path=new URL(m[1],'https://example.invalid/').pathname;
  assert.ok(fs.statSync('dist'+path).size>0,'Missing stylesheet '+path);
 }
}
new vm.Script(fs.readFileSync('dist/research-workspace.js','utf8'),{filename:'research-workspace.js'});
console.log('PASS: 10 sports, 53 directory links, source center and workspace dependencies.');
