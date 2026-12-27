'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {clubTarget}=require('../dist/research-scopes.js');
const sport='football',provider='Primary',key='id:a&private=none',name='United & Town';
const row={provider,ak:'unrelated',bk:key,b:name,date:'2025-11-08',gender:'men',discipline:'teams',season:'2025-26'};
const archive={sport,rows:[row]};
const candidate={sport,provider,key,name,from:'2025-01-01',to:'2026-01-01',gender:'men',discipline:'teams',last:'15',venue:'a',file:'sensitive'};
test('team handoff requires a verified deep ID inside the correct provider, sport, dates and category',()=>{
 const fallback={sport,view:'club',find:name};
 for(const fields of [{key:'wrong'},{provider:'Other'},{from:'2025-12-01'},{gender:'women'},{discipline:'singles'},{query:{season:'2024-25'}}]){
  assert.deepEqual(clubTarget(sport,{...candidate,...fields},archive),fallback);
 }
 assert.deepEqual(clubTarget(sport,candidate),fallback);
 assert.deepEqual(clubTarget(sport,candidate,{...archive,sport:'tennis'}),fallback);
 assert.deepEqual(clubTarget('tennis',candidate,archive),{sport:'tennis',view:'club'});
 assert.deepEqual(clubTarget(sport),{sport,view:'club'});
});
test('only transfer the verified team, actual temporal filter and explicit supported last-N value',()=>{
 const expected={sport,view:'club',provider,team:key};
 for(const last of ['5','10','15','20','25','50','100']){
  const actual=clubTarget(sport,{...candidate,last},archive);
  assert.deepEqual(actual,{...expected,from:candidate.from,to:candidate.to,last});
  assert.equal(new URLSearchParams(actual).get('team'),key);
 }
 const q={season:'2025-26',file:'x',venue:'away',yearStart:'2025',yearEnd:'2026'};
 assert.deepEqual(clubTarget(sport,{...candidate,query:q,last:'all'},archive),{...expected,season:q.season,last:''});
 delete q.season;
 assert.deepEqual(clubTarget(sport,{...candidate,query:q},archive),{...expected,yearStart:'2025',yearEnd:'2026',last:'15'});
});
test('team and form selectors retain all last-N windows',()=>{
 const html=require('node:fs').readFileSync(require('node:path').join(__dirname,'../dist/sports-research.html'),'utf8');
 for(const id of ['n','fi52Window','bi53Window','vi54Window','ba55Window','tennisOpponentWindow','rp46Window','h2hlimit']){
  const choices=html.split('id="'+id+'"')[1].split('</select>')[0];
  assert.deepEqual([...choices.matchAll(/<option[^>]*>([^<]+)/g)].map(x=>x[1]),['5','10','15','20','25','50','100','ทั้งหมด']);
 }
});
