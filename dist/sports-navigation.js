(()=>{'use strict';
const sports=[['football','ฟุตบอล'],['tennis','เทนนิส'],['basketball','บาสเกตบอล'],['volleyball','วอลเลย์บอล'],['badminton','แบดมินตัน'],['beachvolleyball','วอลเลย์บอลชายหาด'],['futsal','ฟุตซอล'],['baseball','เบสบอล'],['hockey','ฮอกกี้น้ำแข็ง'],['americanfootball','อเมริกันฟุตบอล'],['snooker','สนุกเกอร์'],['tabletennis','เทเบิลเทนนิส'],['chess','หมากรุก'],['mma','MMA'],['boxing','มวยสากล'],['muaythai','มวยไทย'],['handball','แฮนด์บอล'],['rugby','รักบี้'],['cricket','คริกเก็ต']];
const file=location.pathname.split('/').pop()||'index.html',q=new URLSearchParams(location.search);
const leagues=new Map([['football','FB'],['basketball','BB'],['volleyball','VB'],['beachvolleyball','BV'],['baseball','BS'],['hockey','IH'],['americanfootball','AF'],['tabletennis','TT']]);
const secondary={"futsal": "FS", "snooker": "SN", "chess": "CH", "mma": "MMA", "boxing": "BOX", "muaythai": "MT", "handball": "HB", "rugby": "RG", "cricket": "CR"};
const selectedDay=q.get('day')||q.get('date');
const leaguePath=id=>'sports-center.html?sport='+(leagues.get(id)||secondary[id])+(/^20\d\d-\d\d-\d\d$/.test(selectedDay)?'&day='+selectedDay:'');
const daily=id=>leagues.has(id)||secondary[id]?leaguePath(id):id==='tennis'?'index.html?section=daily':'sports.html?sport='+id;
const center=id=>leagues.has(id)||secondary[id]?leaguePath(id)+'#overview':'sport-center.html?sport='+id;
const sport=['index.html','players.html','player.html','doubles.html','ranking-summary.html','tennis-profile-audit.html'].includes(file)?'tennis':file==='sports.html'?(sports.some(([id])=>id===q.get('sport')&&id!=='chess'&&id!=='tennis')?q.get('sport'):'football'):file==='badminton-league-center.html'?'badminton':q.get('sport');
const leaguePages=[
 ['#overview','ภาพรวมลีกและทีม','overview'],['','ผลรายวัน','scores'],
 ['#catalog','ประเทศ ลีก และถ้วย','country league cup'],['#league','ตารางคะแนน','standings'],
 ['#archive','ผลย้อนหลัง','results'],['#league?view=next','โปรแกรมล่วงหน้า','fixtures'],
 ['#team','ประวัติทีม','team'],['#h2h','สถิติการพบกัน H2H','head to head'],
 ['#players','ผู้เล่น','players'],['#odds','อัตราต่อรอง','odds'],
 ['#saved','ราคาที่บันทึกไว้','bookmarks'],['#quality','ความครบถ้วนของข้อมูล','coverage']
];
const leagueSports=sports.filter(([id])=>leagues.has(id));
const mainSport=id=>leagues.has(id)||id==='badminton'||id==='tennis';
const topic=(id,route,label)=>route==='#team'?id==='tabletennis'?'ประวัติผู้เล่นและคู่แข่งขัน':id==='beachvolleyball'?'ประวัติคู่แข่งขัน':label:label;
const activeLeague=leagues.has(sport)&&file!=='sports-home.html';
const researchGroup='Sport Research';
const groups=[
 ['กีฬาหลัก',sports.filter(([id])=>mainSport(id)).map(([id,name])=>[center(id),name])],
 ['กีฬาเสริม',sports.filter(([id])=>!mainSport(id)).map(([id,name])=>[center(id),name])],
 ['การแข่งขัน',[['daily-overview.html','การแข่งขันทุกกีฬา'],['daily-overview.html?view=tournaments#tournament-center','Global Tournament Center · ลีก / ทัวร์นาเมนต์'],['in-play.html','In-Play Center']]],
 ['วิเคราะห์การแข่งขัน',[['hub.html?view=match','วิเคราะห์ก่อนแข่ง'],['hub.html?view=favorites','รายการโปรด / ปฏิทิน']]],
 [researchGroup,[['sports-research.html','ศูนย์วิจัยกีฬา'],['research-deep.html','เจาะลึก 10 กีฬา · ลีก ทีม และราคา'],['research-deep.html?view=club','วิเคราะห์รายทีมและช่วงราคา'],['research-source-center.html','ค้นผลย้อนหลังและแหล่งข้อมูล']]],
 ['ข้อมูลและระบบ',[['coverage.html','ความครบถ้วนข้อมูล'],['daily-overview.html#quality-panel','Data Quality'],['api-management.html','API Management'],['hub.html?view=status','สถานะอัปเดต'],['rallybook-systems.html','ศูนย์รวมระบบ']]]
];
const el=(tag,txt)=>{const n=document.createElement(tag);if(txt)n.textContent=txt;return n};
function link(url,label){const n=el('a',label);n.href=url;const target=new URL(url,location.href);if(target.pathname===location.pathname&&target.search===location.search&&target.hash===location.hash)n.setAttribute('aria-current','page');return n}
function leagueShortcut(){
 const name=leagueSports.find(([id])=>id===sport)[1];
 const a=link(leaguePath(sport)+'#overview','ศูนย์ลีก'+name+' →');
 a.className='rb-league-shortcut';
 return a;
}
function mount(){if(document.getElementById('rb-global-nav'))return;const header=document.querySelector('body > header');if(!header)return;const shell=el('div');shell.id='rb-global-nav';const nav=el('nav');nav.setAttribute('aria-label','เมนูกลาง Rallybook Sports');nav.append(link('sports-home.html','หน้าแรกกีฬา'));const match=sports.find(([id])=>id===sport);if(match&&!leagues.has(sport)&&!secondary[sport]){const [id,name]=match;const items=[[center(id),'หน้าแรก'+name]];if(id!=='chess')items.push([daily(id),'การแข่งขัน / ผล / ส่งออก'],['daily-overview.html?view=tournaments&sports='+id+'#tournament-center','ลีก / ทัวร์นาเมนต์']);if(id==='tennis')items.push(['index.html?section=tournaments','ปฏิทินทัวร์นาเมนต์'],['players.html?tour=men','อันดับชาย'],['players.html?tour=women','อันดับหญิง'],['players.html?view=unranked','นักเทนนิสไม่มีอันดับ'],['players.html?view=dropouts','นักเทนนิสหลุดอันดับรายสัปดาห์'],['ranking-summary.html','สรุปอันดับทั้ง 5 ประเภท'],['tennis-profile-audit.html','ตรวจสอบความครบถ้วนประวัติ'],['index.html?section=history','ประวัติ / เปรียบเทียบ'],['doubles.html','ประเภทคู่']);if(id==='badminton')items.push(['badminton-league-center.html','ประเทศ / ลีก / ฤดูกาล'],['sports.html?sport=badminton&section=ranking','อันดับโลก BWF']);groups.unshift(['เมนู'+name,items]);}
if(activeLeague){
 nav.append(leagueShortcut());
 groups.unshift(['เมนู'+match[1],leaguePages.slice(1).map(([route,label])=>[leaguePath(sport)+(route==='#catalog'?route+'?sport='+leagues.get(sport):route),topic(sport,route,label)])]);
}
function alignMenu(d){
 const menu=d.querySelector('.rb-nav-menu');
 menu.style.removeProperty('left');
 if(getComputedStyle(menu).position!=='absolute')return;
 const spill=menu.getBoundingClientRect().right-document.documentElement.clientWidth+8;
 if(spill>0)menu.style.left=-Math.ceil(spill)+'px';
}
for(const [name,items] of groups){
 const d=el('details'),summary=el('summary',name),menu=el('div');
 menu.className='rb-nav-menu';
 for(const [url,label] of items)menu.append(link(url,label));
 d.append(summary,menu);
 nav.append(d);
 d.addEventListener('toggle',()=>{
  if(!d.open)return;
  for(const other of nav.querySelectorAll('details[open]'))if(other!==d)other.open=false;
  alignMenu(d);
 });
}
window.addEventListener('resize',()=>{for(const d of nav.querySelectorAll('details[open]'))alignMenu(d)});
shell.append(nav);
const search=el('section');search.className='rb-global-search';search.setAttribute('aria-label','ค้นหาเมนูเว็บไซต์');
const label=el('label','ค้นหากีฬา / เมนู');label.htmlFor='rb-nav-search';
const input=el('input');input.id='rb-nav-search';input.type='search';input.placeholder='เช่น Tennis, อันดับ, API';input.autocomplete='off';input.setAttribute('aria-controls','rb-nav-results');
const result=el('div');result.id='rb-nav-results';result.hidden=true;
const note=el('p');note.setAttribute('role','status');note.className='rb-search-note';
const entries=new Map();
function add(url,name,group,keywords=''){const prior=entries.get(url);if(prior){prior.keywords+=' '+name+' '+group+' '+keywords;return}entries.set(url,{url,name,group,keywords})}
const english=['Football','Tennis','Basketball','Volleyball','Badminton','Beach Volleyball','Futsal','Baseball','Ice Hockey','American Football','Snooker','Table Tennis','Chess','Mixed Martial Arts','Boxing','Muay Thai','Handball','Rugby','Cricket'];
sports.forEach(([id,name],i)=>{add(center(id),'หน้าแรก '+name,'Sport Center',id+' '+english[i]);add(daily(id),name+' · การแข่งขันประจำวัน','Match Center',id+' '+english[i]+' daily fixtures ผล ราคา export')});
for(const [id,name] of sports.filter(([k])=>secondary[k]))for(const [hash,label] of [['catalog','ประเทศและรายการ'],['next','โปรแกรมล่วงหน้า'],['archive','ผลย้อนหลัง'],['team','ประวัติ'],['h2h','H2H'],['league','สถิติ']])
 add(leaguePath(id)+'#'+hash,name+' · '+label,'กีฬาเสริม',id+' '+hash)
for(const [id,name] of leagueSports)for(const [route,label,terms] of leaguePages)
 add(leaguePath(id)+(route==='#catalog'?route+'?sport='+leagues.get(id):route),name+' · '+topic(id,route,label),'Rallybook · '+name,id+' '+terms);
for(const [group,items] of groups)for(const [url,name] of items)
 add(url,name,group,group===researchGroup?'วิจัย sports research':'');
for(const [id,name] of sports.filter(([id])=>['football','tennis','basketball','volleyball','badminton','beachvolleyball','baseball','hockey','americanfootball','tabletennis'].includes(id)))
 add('sports-research.html?sport='+id,'วิจัย'+name,researchGroup,id+' sports research');
add('players.html?tour=men','เทนนิส · อันดับชาย ATP','Ranking Center','tennis ranking player');
add('players.html?tour=women','เทนนิส · อันดับหญิง WTA','Ranking Center','tennis ranking player');
add('players.html?view=unranked','เทนนิส · นักกีฬาไม่มีอันดับ','Ranking Center','tennis unranked player');
add('players.html?view=dropouts','เทนนิส · นักกีฬาหลุดอันดับรายสัปดาห์','Ranking Center','tennis weekly ranking dropouts');
add('ranking-summary.html','เทนนิส · สรุปอันดับทั้ง 5 ประเภท','Ranking Center','tennis ranking summary');
add('tennis-profile-audit.html','เทนนิส · ตรวจสอบความครบถ้วนประวัติ','Ranking Center','tennis profile audit coverage');
add('doubles.html','เทนนิส · ประเภทคู่','Ranking Center','tennis doubles');
add('index.html?section=tournaments','เทนนิส · ปฏิทินทัวร์นาเมนต์','Tournament Center','tennis ATP WTA ITF');
add('index.html?section=history','เทนนิส · ประวัติ / เปรียบเทียบ','Player Center','tennis player H2H');
add('sports.html?sport=badminton&section=ranking','แบดมินตัน · อันดับโลก BWF','Ranking Center','badminton ranking');
const normalize=v=>String(v).normalize('NFKC').toLocaleLowerCase().trim();
function drawSearch(){const q=normalize(input.value);result.replaceChildren();result.hidden=!q;note.textContent='';if(!q)return;
const words=q.split(/\s+/);const matches=[...entries.values()].filter(e=>words.every(w=>normalize(e.name+' '+e.group+' '+e.keywords).includes(w)));
note.textContent='พบ '+matches.length+' เมนู'+(matches.length>12?' · แสดง 12 รายการแรก':'');for(const e of matches.slice(0,12)){const a=link(e.url,e.name);a.append(el('small',e.group));result.append(a)}if(!matches.length)result.append(el('p','ไม่พบเมนู ลองใช้ชื่อกีฬาหรือคำสั้น ๆ'))}
input.addEventListener('input',drawSearch);input.addEventListener('keydown',e=>{if(e.key==='ArrowDown'&&result.querySelector('a')){e.preventDefault();result.querySelector('a').focus()}if(e.key==='Escape'){input.value='';drawSearch()}});
search.append(label,input,note,result);shell.append(search);

const trail=el('div');trail.className='rb-nav-trail';trail.setAttribute('aria-label','ตำแหน่งหน้า');trail.append(link('sports-home.html','Rallybook Sports'));if(match){trail.append(el('span',' / '),link(center(match[0]),match[1]));}trail.append(el('span',' / '+(file==='sports-home.html'?'หน้าแรก':document.title.split('·')[0].split('|')[0].trim())));shell.append(trail);header.after(shell);
const main=document.querySelector('body > main');
if(main){
 const toggle=el('button','☰ เมนูด้านข้าง');toggle.type='button';toggle.className='rb-side-toggle';toggle.setAttribute('aria-controls','rb-sidebar');
 const aside=el('aside');aside.id='rb-sidebar';const side=el('nav');side.setAttribute('aria-label','เมนูด้านข้าง');side.append(link('sports-home.html','หน้าแรกกีฬา'));
 if(activeLeague)side.append(leagueShortcut());
 for(const [name,items] of groups){const d=el('details'),summary=el('summary',name),list=el('div');for(const [url,label] of items)list.append(link(url,label));d.append(summary,list);d.open=name.startsWith('เมนู')||!!list.querySelector('[aria-current="page"]');side.append(d)}
 aside.append(side);main.before(aside);shell.append(toggle);
 const compact=file==='sports-home.html';
 const mobile=window.matchMedia('(max-width: 900px)');let open=!compact&&!mobile.matches;
 function apply(){aside.hidden=!open;toggle.setAttribute('aria-expanded',String(open));document.body.classList.toggle('rb-sidebar-open',open)}
 toggle.addEventListener('click',()=>{open=!open;apply()});mobile.addEventListener('change',e=>{open=!compact&&!e.matches;apply()});apply();
}
document.addEventListener('keydown',e=>{if(e.key==='Escape')for(const d of nav.querySelectorAll('details[open]')){d.open=false;d.querySelector('summary').focus()}});document.addEventListener('click',e=>{if(!nav.contains(e.target))for(const d of nav.querySelectorAll('details[open]'))d.open=false});}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount,{once:true});else mount();
})();
