'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {leagueNavigationGroups}=require('../dist/basketball-center.js');
const master=require('../dist/basketball-api/league-master-priority-a.json');
const groups=leagueNavigationGroups(master.leagues);
const flat=groups.flatMap(g=>g.types.flatMap(t=>t.leagues));
assert.equal(flat.length,master.leagues.length);
assert.equal(new Set(flat.map(l=>l.id)).size,master.leagues.length);
assert.deepEqual(flat.map(l=>l.id).sort(),master.leagues.map(l=>l.id).sort());
for(const g of groups)for(const t of g.types)for(const l of t.leagues){
 assert.equal(l.country||'Unknown scope',g.country);
 assert.equal(l.region||'Unknown region',g.region);
 assert.equal(l.type||'Other',t.type);
 assert.equal(l.gender||'unknown',t.gender);
}
assert.deepEqual(leagueNavigationGroups([]),[]);
const shared=groups.find(g=>g.country==='USA / Canada'&&g.leagues.some(l=>l.id==='BB0001'));
assert.ok(shared,'NBA must keep its cross-border scope');
const html=fs.readFileSync(path.join(__dirname,'../dist/basketball-center.html'),'utf8');
const views=[...html.matchAll(/data-bc-view="([^"]+)"/g)].map(m=>m[1]);
assert.equal(new Set(views).size,views.length);
for(const v of ['league','standings','history','upcoming','daily','seasons','coverage','profile','players'])assert.ok(views.includes(v),v);
console.log('Basketball league navigation:',flat.length,'leagues,',groups.length,'country/region scopes');
