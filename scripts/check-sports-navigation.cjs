const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.resolve(__dirname,'../dist'),read=f=>fs.readFileSync(path.join(root,f),'utf8');
const ids=['football','tennis','basketball','volleyball','badminton','beachvolleyball','futsal','baseball','hockey','americanfootball','snooker','tabletennis','chess'];
const secondary={"futsal": "FS", "snooker": "SN", "chess": "CH", "mma": "MMA", "boxing": "BOX", "muaythai": "MT", "handball": "HB", "rugby": "RG", "cricket": "CR"};
ids.push('mma','boxing','muaythai','handball','rugby','cricket');
const home=read('sports-home.html'),center=read('sport-center.html'),nav=read('sports-navigation.js');
const unified={football:'FB',basketball:'BB',volleyball:'VB',beachvolleyball:'BV',baseball:'BS',hockey:'IH',americanfootball:'AF',tabletennis:'TT'};
for(const source of [home,center,nav]){
 assert(!/\b(?:football(?:-standings|-leagues)?|basketball-center|volleyball-league-center)\.html\b|League Center V13/.test(source),'Unretired team sport link');
 assert(!/\b(?:sports|sport-center)\.html\?sport=(?:football|basketball|volleyball|beachvolleyball|baseball|hockey|americanfootball|tabletennis)\b/.test(source),'Old daily or center link');
}
for(const id of ids){
 const target=secondary[id]?'sports-center.html?sport='+secondary[id]:unified[id]?'sports-center.html?sport='+unified[id]:'sport-center.html?sport='+id;
 assert(home.includes('href="'+target+'"'),id+' missing homepage link');
 if(!secondary[id])assert(center.includes('<section id="'+id+'" class="center"'),id+' missing center');
 if(!secondary[id])assert(center.includes('<option value="'+id+'"'),id+' missing selector');
 assert(nav.includes("['"+id+"',"),id+' missing shared navigation');
}
const main=home.split('id="main-sports"')[1].split('id="extra-sports"')[0];
const extras=home.split('id="extra-sports"')[1].split('id="follow-games"')[0];
assert.equal((home.match(/data-game="/g)||[]).length,10);
for(const [id,code] of Object.entries(unified)){
 assert(home.includes('data-game="'+id+'"'),id+' missing fixture tab');
 assert(main.includes('data-league="'+id+'"'),id+' missing main sport card');
 assert(!extras.includes('?sport='+id+'"'),id+' shown in two groups');
 for(const page of ['#league','#team','#h2h','#odds','#catalog?sport='+code])
  assert(main.includes('href="sports-center.html?sport='+code+page+'"'),id+' missing route '+page);
}
const sprite=read('center/sport-icons.svg')
for(const id of ids){
 assert(home.includes('sport-icons.svg#'+id+'"'),id+' missing icon')
 assert(sprite.includes('<symbol id="'+id+'"'),id+' missing symbol')
 if(secondary[id])assert(extras.includes('data-secondary="'+id+'"'),id+' missing extra card')
}
const checked=new Set();
function check(raw,source){
 const url=new URL(raw.replace(/&amp;/g,'&'),'https://test.invalid/'+source);
 if(url.origin!=='https://test.invalid')return;
 const file=url.pathname.startsWith('/api/data/')?url.pathname.slice('/api/data/'.length):url.pathname.slice(1);
 assert(fs.existsSync(path.join(root,file)),source+' -> '+raw+' missing file');
 if(file==='sports-center.html'){
  const sport=url.searchParams.get('sport');
  if(url.searchParams.has('hub')){
   assert(['overview','watch','fixtures','odds','results','calendar','live','pending','seasons','world','timeline','athletes','duel','tracked'].includes(url.searchParams.get('hub')),raw+' invalid program');
   assert(!url.hash && (sport===null||[...Object.values(unified),...Object.values(secondary),'TN','BD'].includes(sport)),raw+' invalid program sport');
   checked.add(source+' -> '+raw);return
  }
  if(Object.values(secondary).includes(sport)){
   assert(['','#day','#next','#catalog','#archive','#team','#h2h','#overview'].includes(url.hash),raw);
   checked.add(source+' -> '+raw);return
  }
  assert(Object.values(unified).includes(sport),raw+' invalid sport');
  if(url.hash)assert(['#overview','#league','#team','#h2h','#odds','#catalog?sport='+sport].includes(url.hash),raw+' invalid center route');
 }else if(url.hash){const anchor=decodeURIComponent(url.hash.slice(1));assert(read(file).includes('id="'+anchor+'"'),source+' -> '+raw+' missing anchor')}
 if(file==='sport-center.html')assert(ids.includes(url.searchParams.get('sport')),raw+' invalid sport');
 if(file==='sports.html'&&url.searchParams.has('sport'))assert(ids.includes(url.searchParams.get('sport'))&&!['chess','tennis'].includes(url.searchParams.get('sport')),raw+' invalid daily sport');
 checked.add(source+' -> '+raw);
}
for(const [file,html] of [['sports-home.html',home],['sport-center.html',center]])for(const m of html.matchAll(/(?:href|src)="([^"]+)"/g))check(m[1],file);
for(const m of nav.matchAll(/['"]([a-z][a-z0-9-]*\.html(?:[?#][^'"]*)?)['"]/g)){if(m[1].endsWith('=')||m[1]==='sport-center.html')continue;check(m[1],'sports-home.html')}
for(const id of ids)check('sport-center.html?sport='+id,'sports-home.html');
console.log('PASS: '+ids.length+' sport centers; '+checked.size+' static navigation references');

for(const code of [...Object.values(unified),...Object.values(secondary),'TN','BD']){
 for(const hub of ['overview','watch','fixtures','odds','results','calendar','live','pending','seasons','world','timeline','athletes','duel','tracked'])check('sports-center.html?hub='+hub+'&sport='+code,'sports-home.html');
 assert(read('center/program.js').includes(code+':['),code+' missing program entry')
}
for(const m of read('center/program.html').matchAll(/(?:href|src)="([^"]+)"/g))check(m[1],'center/program.html');
const portal=read('center/navigator.js')
for(const [file,shell] of [['sports-center.html','classic'],['center/extra.html','extra'],['center/program.html','program']]){
 const text=read(file)
 assert(text.includes('id="rb-navigator" data-shell="'+shell+'"'))
 assert.equal((text.match(/center\/navigator\.js/g)||[]).length,1)
 assert(text.includes('/center/navigator.css'))
 assert.equal(text.includes('/center/desk.js'),shell==='program')
}
for(const code of [...Object.values(unified),...Object.values(secondary),'TN','BD'])assert(portal.includes(code+":'"),'missing search scope '+code)
for(const key of ['overview','timeline','seasons','teams','athletes','duel','world','odds'])assert(portal.includes("['"+key+"','"),'missing category '+key)
assert(!read('sports-home-dashboard.js').includes("['players','นักกีฬา']"),'duplicate player menu')
const entry=read('index.html').match(/<script id="rb-root-home">([\s\S]*?)<\/script>/);
assert(entry,'Missing default homepage route guard');
for(const [pathname,search,hash,expected] of [
 ['/','','','/sports-home.html'],['/','?section=daily','',null],['/','','#history',null],
 ['/index.html','','',null],['/index.html','?section=daily','',null],['/sports-home.html','','',null],['/season-2025/','','',null]
]){
 let target=null;new Function('location',entry[1])({pathname,search,hash,replace:v=>target=v});
 assert.equal(target,expected,'Root route '+pathname+search+hash);
}
for(const code of Object.values(unified)){
 let url=null;
 new Function('location',entry[1])({pathname:'/',search:'?sport='+code,hash:'#team',replace:v=>url=v});
 assert.equal(url,'/sports-center.html?sport='+code+'#team');
}
console.log('PASS: homepage routing, 10 main sport tabs and 8 unified sport centers');

require('./check-badminton-league-center.cjs');

// Run the football standings regression before deployment.
require('./check-football-standings.cjs').checkFootballStandings(read('football-standings.html')).then(checks=>console.log('PASS: '+checks.length+' football standings integration checks')).catch(error=>{console.error(error);process.exitCode=1});
