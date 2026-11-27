const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
function load(path,name){
 const c={window:{addEventListener(){}},document:{getElementById(id){return id==='section-select'?{value:'history'}:null}},location:{search:''},URLSearchParams,Intl,Date,setInterval(){}};
 vm.createContext(c);vm.runInContext(fs.readFileSync(path,'utf8'),c);return c.window[name];
}
const tennis=load('dist/daily.js','RallybookDaily'),sports=load('dist/sports-daily.js','RallybookSports');
for(const sport of ['tennis','football','basketball','volleyball','badminton','baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis']){
 const api=sport==='tennis'?tennis:sports;
 const row=(id,title,country,status,edition='A')=>sport==='tennis'?{id,status,event:{title,country,url:'https://example.com/'+edition,level:'ITF W15',gender:'men'}}:{id,status,competition:title,country,gender:'men'};
 const rows=[row('a','Cup','TH','scheduled'),row('b','Cup','TH','live'),row('c','Cup','TH','completed'),row('d','Cup','JP','cancelled','B'),row('e','Cup','JP','scheduled','B'),row('a','Cup','TH','scheduled')];
 const groups=api.tournamentGroups(rows);
 assert.equal(groups.length,2);assert.equal(groups.reduce((n,g)=>n+g.matches,0),5);
 const a=groups.find(g=>g.matches===3),b=groups.find(g=>g.matches===2);
 assert.equal(a.scheduled,1);assert.equal(a.live,1);assert.equal(a.completed,1);assert.equal(b.other,1);
 assert(api.tournamentSearchMatches(a,'cup th'));assert(!api.tournamentSearchMatches(b,'cup th'));assert(api.tournamentSearchMatches({...a,countryLabel:'ไทย'},'ไทย'));
 const html=api.tournamentListHTML(groups,new Set([a.key]));assert(html.includes('3 แมตช์'));assert(html.includes('2 แมตช์'));assert(html.includes('data-tournament-row'));assert(html.includes('data-view-tournament'));assert(html.includes('อื่น ๆ 1'));
 const special=row('z','<script>','TH','scheduled','Z');const h=api.tournamentListHTML(api.tournamentGroups([special]),new Set());assert(!h.includes('<script>'));assert(h.includes('&lt;script&gt;'));
 assert.equal(api.tournamentGroups([]).length,0);
 if(sport!=='tennis')assert.equal(api.filter(rows.slice(0,5),{tournamentKeys:new Set([a.key])}).length,3);
}
console.log('PASS: 12 daily sports, unique match counts, exact tournament identity, status totals, separate multilingual directory search and existing match filtering.');
