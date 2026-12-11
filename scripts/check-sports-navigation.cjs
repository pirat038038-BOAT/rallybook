const fs=require('node:fs'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.resolve(__dirname,'../dist'),read=f=>fs.readFileSync(path.join(root,f),'utf8');
const ids=['football','tennis','basketball','volleyball','badminton','beachvolleyball','futsal','baseball','hockey','americanfootball','snooker','tabletennis','chess'];
const home=read('sports-home.html'),center=read('sport-center.html'),nav=read('sports-navigation.js');
for(const id of ids){
 assert(home.includes('href="sport-center.html?sport='+id+'"'),id+' missing homepage link');
 assert(center.includes('<section id="'+id+'" class="center"'),id+' missing center');
 assert(center.includes('<option value="'+id+'"'),id+' missing selector');
 assert(nav.includes("['"+id+"',"),id+' missing shared navigation');
}
const checked=new Set();
function check(raw,source){
 const url=new URL(raw.replace(/&amp;/g,'&'),'https://test.invalid/'+source);
 if(url.origin!=='https://test.invalid')return;
 const file=url.pathname.slice(1);
 assert(fs.existsSync(path.join(root,file)),source+' -> '+raw+' missing file');
 if(url.hash){const anchor=decodeURIComponent(url.hash.slice(1));assert(read(file).includes('id="'+anchor+'"'),source+' -> '+raw+' missing anchor')}
 if(file==='sport-center.html')assert(ids.includes(url.searchParams.get('sport')),raw+' invalid sport');
 if(file==='sports.html'&&url.searchParams.has('sport'))assert(ids.includes(url.searchParams.get('sport'))&&!['chess','tennis'].includes(url.searchParams.get('sport')),raw+' invalid daily sport');
 checked.add(source+' -> '+raw);
}
for(const [file,html] of [['sports-home.html',home],['sport-center.html',center]])for(const m of html.matchAll(/(?:href|src)="([^"]+)"/g))check(m[1],file);
for(const m of nav.matchAll(/['"]([a-z][a-z0-9-]*\.html(?:[?#][^'"]*)?)['"]/g)){if(m[1].endsWith('=')||m[1]==='sport-center.html')continue;check(m[1],'sports-home.html')}
for(const id of ids)check('sport-center.html?sport='+id,'sports-home.html');
console.log('PASS: '+ids.length+' sport centers; '+checked.size+' static navigation references');
