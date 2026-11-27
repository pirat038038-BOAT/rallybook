const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
function load(path,name){
 const c={window:{addEventListener(){}},document:{getElementById(id){return id==='section-select'?{value:'history'}:null}},location:{search:''},URLSearchParams,Intl,Date,setInterval(){}};
 vm.createContext(c);vm.runInContext(fs.readFileSync(path,'utf8'),c);return c.window[name];
}
const tennis=load('dist/daily.js','RallybookDaily'),sports=load('dist/sports-daily.js','RallybookSports');
for(const sport of ['tennis','football','basketball','volleyball','badminton','baseball','hockey','americanfootball','futsal','beachvolleyball','snooker','tabletennis']){
 const api=sport==='tennis'?tennis:sports;
 const row=(id,title,country,status,edition='A',gender='men')=>sport==='tennis'?{id,status,event:{title,country,url:'https://example.com/'+edition,level:'ITF W15',gender}}:{id,status,competition:title,country,gender};
 const rows=[row('a','Cup','TH','scheduled'),row('b','Cup','TH','live'),row('c','Cup','TH','completed'),row('d','Cup','JP','cancelled','B'),row('e','Cup','JP','scheduled','B'),row('a','Cup','TH','scheduled')];
 const groups=api.dailyTournamentGroups(rows,[rows[0],rows[3]],api.describeDailyTournament);
 assert.equal(groups.length,2);assert.equal(groups.reduce((n,g)=>n+g.total,0),5);
 const a=groups.find(g=>g.total===3),b=groups.find(g=>g.total===2);
 assert.equal(a.shown,1);assert.equal(a.scheduled,1);assert.equal(a.live,1);assert.equal(a.completed,1);assert.equal(b.other,1);
 assert.equal(api.dailyTournamentGroups(rows,[],api.describeDailyTournament).every(g=>g.shown===0),true);
 const html=api.tournamentDirectoryMarkup(groups,a.key,'Cup');assert(html.includes('3 Match'));assert(html.includes('2 Match'));assert(html.includes('aria-pressed="true"'));assert(!api.tournamentDirectoryMarkup(groups,'','nothing').includes('data-tournament-key='));
 const special=row('z','<script>','TH','scheduled','Z');const h=api.tournamentDirectoryMarkup(api.dailyTournamentGroups([special],[special],api.describeDailyTournament),'');assert(!h.includes('<script>'));assert(h.includes('&lt;script&gt;'));
 assert.equal(api.dailyTournamentGroups([],[],api.describeDailyTournament).length,0);
}
assert.notEqual(sports.describeDailyTournament({competition:'Cup',country:'TH',gender:'men'}).key,sports.describeDailyTournament({competition:'Cup',country:'TH',gender:'women'}).key);
assert.notEqual(tennis.describeDailyTournament({event:{title:'Cup',url:'a'}}).key,tennis.describeDailyTournament({event:{title:'Cup',url:'b'}}).key);
console.log('PASS: tournament directories for all 12 supported daily sports, exact identity, unique match counts, statuses, independent filters, escaped labels and empty days.');
