function selectFootballMatches(rows,filters={}){
 const {country='',league='',year='',state='',team='',from='',to='',gender='',side='',order='desc'}=filters;
 const query=team.trim().toLocaleLowerCase();
 const validDay=s=>/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;
 if((from&&!validDay(from))||(to&&!validDay(to))||(from&&to&&from>to))return {rows:[],invalidRange:true};
 const has=(value)=>String(value??'').toLocaleLowerCase().includes(query);
 const match=rows.filter(r=>(!country||r.country===country)&&(!league||r.competition===league)&&(!year||String(r.date??'').startsWith(year))&&(!state||r.status===state)&&(!from||r.date>=from)&&(!to||r.date<=to)&&(!gender||(gender==='unknown'?!r.gender:r.gender===gender))&&(!query||(side==='a'?has(r.a):side==='b'?has(r.b):has(r.a)||has(r.b))));
 const stamp=r=>{const n=Date.parse(r.start??'');return Number.isFinite(n)?n:null};
 match.sort((a,b)=>{const x=stamp(a),y=stamp(b);if(x===null||y===null){if(x!==y)return x===null?1:-1;}else if(x!==y)return order==='asc'?x-y:y-x;return String(a.id??'').localeCompare(String(b.id??''));});
 return {rows:match,invalidRange:false};
}
// Source-backed competition directory. Keep unverified divisions and aliases separate.
const FOOTBALL_COUNTRIES={eng:'England',esp:'Spain',ger:'Germany',ita:'Italy',fra:'France',sco:'Scotland',por:'Portugal',ned:'Netherlands',bel:'Belgium',aut:'Austria',den:'Denmark',nor:'Norway',swe:'Sweden',gre:'Greece',tur:'Turkey',arg:'Argentina',bra:'Brazil',chi:'Chile',col:'Colombia',crc:'Costa Rica',aus:'Australia',jpn:'Japan',mex:'Mexico',par:'Paraguay',per:'Peru',uru:'Uruguay',usa:'USA',bol:'Bolivia',ecu:'Ecuador',gua:'Guatemala',hon:'Honduras',ksa:'Saudi Arabia',slv:'El Salvador',ven:'Venezuela',ind:'India',rsa:'South Africa',tha:'Thailand'};
const FOOTBALL_ENGLAND=[
 ['Premier League',1,'senior',['English Premier League','Premier League'],['ESPN|soccer/eng.1|','Scores24|football|england-premier-league']],
 ['Championship',2,'senior',['English League Championship','Championship','EFL Championship'],['ESPN|soccer/eng.2|']],
 ['League One',3,'senior',['English League One','English Football League One','League One','EFL League One'],['ESPN|soccer/eng.3|']],
 ['League Two',4,'senior',['English League Two','League Two','EFL League Two'],['ESPN|soccer/eng.4|']],
 ['National League',5,'senior',['English National League','National League'],['ESPN|soccer/eng.5|']],
 ['National League North',6,'senior',['National League North','English National League North'],[]],
 ['National League South',6,'senior',['National League South','English National League South'],[]],
 ['FA Cup',null,'cup',['FA Cup','English FA Cup'],['ESPN|soccer/eng.fa|']],
 ['EFL Cup',null,'cup',['EFL Cup','English League Cup','Carabao Cup'],['ESPN|soccer/eng.league_cup|']],
 ['EFL Trophy',null,'cup',['EFL Trophy','English EFL Trophy'],['ESPN|soccer/eng.trophy|']],
 ["Women's Super League",1,'women',["Women's Super League","English Women's Super League","English FA Women's Super League"],['ESPN|soccer/eng.w.1|']],
 ['U21 League Cup',null,'youth',['English U21 League Cup','U21 League Cup'],[]],
 ['WSL 2',2,'women',['WSL 2',"Women's Super League 2","Women's Championship"],[]],
 ["Women's National League",null,'women',["Women's National League"],[]],
 ["Women's FA Cup",null,'women',["Women's FA Cup","FA Women's Cup"],[]],
 ['Premier League 2',null,'youth',['Premier League 2'],[]],
 ['U18 Premier League',null,'youth',['U18 Premier League','English U18 Premier League'],[]],
 ['FA Youth Cup',null,'youth',['FA Youth Cup'],[]],
 ['Reserve League',null,'reserve',['Reserve League'],[]]
];
// Explicitly reviewed division labels from the current standings inventory.
// Do not infer the division of an unfamiliar competition from a number in its name.
const FOOTBALL_DIVISIONS={
 Spain:[['La Liga',1,'Spanish LALIGA','LALIGA'],['La Liga 2',2,'Spanish LALIGA 2','Spanish Segunda Division','Segunda Division'],['Primera RFEF',3,'Spanish Primera División RFEF'],['Segunda RFEF',4,'Spanish Segunda División RFEF'],['Tercera RFEF',5,'Spanish Tercera División RFEF']],
 Germany:[['Bundesliga',1,'German Bundesliga'],['2. Bundesliga',2,'German 2. Bundesliga']],
 Italy:[['Serie A',1,'Italian Serie A'],['Serie B',2,'Italian Serie B'],['Serie C',3,'Italian Serie C']],
 France:[['Ligue 1',1,'French Ligue 1'],['Ligue 2',2,'French Ligue 2']],
 Portugal:[['Primeira Liga',1,'Portuguese Primeira Liga','Liga Portugal'],['Liga Portugal 2',2]],
 Netherlands:[['Eredivisie',1,'Dutch Eredivisie'],['Eerste Divisie',2,'Dutch Keuken Kampioen Divisie','Keuken Kampioen Divisie']],
 Scotland:[['Premiership',1,'Scottish Premiership'],['Championship',2,'Scottish Championship']],
 Denmark:[['Superliga',1,'Danish Superliga'],['1st Division',2,'Danish 1st Division']],
 Thailand:[['Thai League 1',1,'Thai League','Thai League 1'],['Thai League 2',2],['Thai League 3',3]],
 Brazil:[['Serie A',1,'Brazilian Serie A'],['Serie B',2,'Brazilian Serie B']],
 Argentina:[['Liga Profesional',1,'Argentine Liga Profesional de Fútbol'],['Primera Nacional',2,'Argentine Nacional B']],
 Mexico:[['Liga MX',1,'Mexican Liga BBVA MX'],['Liga de Expansión MX',2,'Mexican Liga de Expansión MX']],
 Japan:[['J1 League',1,'Japanese J.League'],['J2 League',2],['J3 League',3]],
 Vietnam:[['V.League 1',1,'Vietnam National Champion League'],['V.League 2',2,'Vietnam National First Class League']],
 Turkey:[['Süper Lig',1,'Turkish Super Lig','Super Lig'],['TFF First League',2,'Turkish First League']]
};
function footballLeagueDirectory(matches,tables){
 const normalize=s=>String(s??'').normalize('NFKC').trim().toLowerCase().replace(/\s+/g,' ');
 const countryName=s=>{const k=normalize(s);if(!k)return 'ไม่ระบุประเทศ';return FOOTBALL_COUNTRIES[k]||Object.values(FOOTBALL_COUNTRIES).find(x=>normalize(x)===k)||String(s).trim()};
 const map=new Map(),linked=new Map(),category=(name,gender)=>{
  const n=normalize(name),g=normalize(gender);
  if(/futsal|beach soccer/.test(n))return 'other';
  if(/\bu[ -]?\d{2}\b|under[ -]?\d{2}|junior|juniores|youth|academy/.test(n))return /women|female|girls|femen|femin/.test(n)||['women','female'].includes(g)?'womenYouth':'youth';
  if(/\breserve[s]?\b|\bteam b\b/.test(n))return 'reserve';
  if(/women|female|femen|femin|vrouwen|ladies|liga f\b/.test(n)||['women','female'].includes(g))return 'women';
  if(/\bcup\b|\btrophy\b|\bcopa\b|\bcoupe\b|\bpokal\b/.test(n))return 'cup';
  return 'senior';
 };
 function add(country,name,gender,tableKey,match,table){
  if(!name)return;
  let cat=category(name,gender),tier=null;
  const known=country==='England'&&FOOTBALL_ENGLAND.find(x=>(x[4].some(k=>tableKey&&tableKey.startsWith(k))||x[3].some(a=>normalize(a)===normalize(name)))&&(!['women','womenYouth'].includes(cat)||['women','womenYouth'].includes(x[2])));
  if(known){name=known[0];tier=known[1];cat=known[2]}else if(cat==='senior'){const division=(FOOTBALL_DIVISIONS[country]||[]).find(d=>[d[0],...d.slice(2)].some(a=>normalize(a)===normalize(name)));if(division){name=division[0];tier=division[1]}}
  const key=JSON.stringify([country,cat,normalize(name)]);
  if(!map.has(key))map.set(key,{country,name,category:cat,tier,matches:0,tables:0,seasons:new Set(),providers:new Set()});
  const r=map.get(key);if(match){r.matches++;if(match.provider)r.providers.add(match.provider)}if(table){r.tables++;if(table.provider)r.providers.add(table.provider);for(const row of table.rows||[])if(row.season)r.seasons.add(String(row.season))}
 }
 for(const row of matches){
  const country=countryName(row.country);
  for(const k of row.tableKeys||[]){if(!linked.has(k))linked.set(k,new Set());if(row.country)linked.get(k).add(country)}
  add(country,row.competition,row.gender,null,row,null)
 }
 for(const table of tables){
  const k=String(table.key??''),m=k.match(/^ESPN\|soccer\/([a-z]+)\./);
  const eng=FOOTBALL_ENGLAND.some(x=>x[4].some(p=>k.startsWith(p))||x[3].some(a=>normalize(a)===normalize(table.leagueName)&&/^english\b/i.test(a)));
  let country=eng?'England':m&&FOOTBALL_COUNTRIES[m[1]]||null;
  if(!country&&/^ESPN\|soccer\/(uefa|afc|caf|concacaf|conmebol|fifa)\./.test(k))country='นานาชาติ';
  if(!country){const cs=linked.get(k);if(cs?.size===1)country=[...cs][0]}
  add(country||'ไม่ระบุประเทศ',table.leagueName,'',k,null,table)
 }
 // England is the first target hierarchy; missing entries are explicit, not counted as data.
 for(const [name,tier,cat] of FOOTBALL_ENGLAND){const key=JSON.stringify(['England',cat,normalize(name)]);if(!map.has(key))map.set(key,{country:'England',name,category:cat,tier,matches:0,tables:0,seasons:new Set(),providers:new Set()})}
 const order=['senior','cup','women','youth','womenYouth','reserve','other'];
 return [...map.values()].map(r=>({...r,seasons:[...r.seasons].sort(),providers:[...r.providers].sort()})).sort((a,b)=>a.country.localeCompare(b.country)||order.indexOf(a.category)-order.indexOf(b.category)||(a.tier??999)-(b.tier??999)||a.name.localeCompare(b.name));
}
const FOOTBALL_CATEGORY_LABELS={senior:'ลีกทั่วไป / ดิวิชั่น',cup:'ฟุตบอลถ้วย',women:'ฟุตบอลหญิง',youth:'เยาวชน',womenYouth:'เยาวชนหญิง',reserve:'ทีมสำรอง',other:'รายการอื่น / ตรวจประเภทกีฬา'};
function footballDirectoryHtml(rows,esc){
 const groups=new Map();for(const r of rows){if(!groups.has(r.country))groups.set(r.country,new Map());const g=groups.get(r.country);if(!g.has(r.category))g.set(r.category,[]);g.get(r.category).push(r)}
 return '<h2>ทะเบียนลีกฟุตบอลแยกตามประเทศ</h2><p>เรียงแนวตั้งตามดิวิชั่นที่ยืนยันการจัดประเภทแล้ว · จำนวนแมตช์และชุดตารางเป็นข้อมูลในคลัง ไม่ใช่ยอดครบทุกฤดูกาล · รายการที่ไม่พบข้อมูลเป็นเป้าหมายเท่านั้น</p>'+[...groups].map(([country,cats])=>'<details'+(country==='England'?' open':'')+'><summary><strong>'+esc(country==='England'?'อังกฤษ (England)':country)+'</strong></summary>'+[...cats].map(([cat,rs])=>'<h3>'+esc(FOOTBALL_CATEGORY_LABELS[cat])+'</h3><ul>'+rs.map(r=>'<li style="margin:8px 0">'+(r.tier?'Division '+r.tier+' · ':'')+esc(r.name)+' — '+(r.matches||r.tables?'แมตช์ '+r.matches+' · ตารางคะแนน '+r.tables:'ยังไม่พบข้อมูลในคลัง / เป้าหมาย')+(r.seasons.length?' · '+esc(r.seasons.join(', ')):'')+'</li>').join('')+'</ul>').join('')+'</details>').join('');
}
if(typeof module!=='undefined'&&module.exports)module.exports={selectFootballMatches,footballLeagueDirectory,footballDirectoryHtml};
if(typeof document!=='undefined')(async()=>{'use strict';const $=id=>document.getElementById(id),E=s=>String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),opts=(xs,all=true)=>(all?'<option value="">ทั้งหมด</option>':'')+xs.map(x=>'<option>'+E(x)+'</option>').join(''),grid=(h,rows)=>'<table><thead><tr>'+h.map(x=>'<th>'+E(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';try{const [hist,tables,rosters]=await Promise.all([RallybookHubCore.get('sports-detail/football/history.json.gz').catch(()=>({matches:[],unavailable:true})),RallybookHubCore.get('sports-detail/football/tables.json.gz').catch(()=>({tables:[],unavailable:true})),RallybookHubCore.get('football-rosters.json.gz').catch(()=>({teams:{},unavailable:true}))]);let shown=[],page=0;const all=Array.isArray(hist.matches)?hist.matches:[],header=['วัน','เวลาไทย','ประเทศ','ลีก','A','B','สถานะ','สกอร์','แหล่งข้อมูล','เวลาตรวจ'],vals=r=>[r.date,r.time,r.country,r.competition,r.a,r.b,r.status,r.score?.every(x=>x!=null)?r.score.join(' – '):'ยังไม่ยืนยัน',r.source,r.checkedAt];$('coverage').textContent=(hist.unavailable?'คลังแมตช์โหลดไม่สำเร็จ · ':'')+all.length.toLocaleString()+' แมตช์ · '+new Set(all.map(r=>r.competition)).size+' ชื่อรายการในคลัง · '+tables.tables.length+' ตารางลีก/ฤดูกาล · ขอบเขตเฉพาะแหล่งที่เชื่อมต่อ ไม่ใช่ทุกลีกทั่วโลก';$('country').innerHTML=opts([...new Set(all.map(r=>r.country).filter(Boolean))].sort());$('year').innerHTML=opts([...new Set(all.map(r=>r.date.slice(0,4)))].sort().reverse());$('teams').innerHTML=[...new Set(all.flatMap(r=>[r.a,r.b]))].sort().map(t=>'<option value="'+E(t)+'">').join('');const extra=document.createElement('div');extra.className='filters';extra.innerHTML='<label>ตั้งแต่วันที่<input type="date" id="football-from"></label><label>ถึงวันที่<input type="date" id="football-to"></label><label>เพศ / ประเภทที่ต้นทางระบุ<select id="football-gender"></select></label><label>ตำแหน่งทีมที่ค้นหา<select id="football-side"><option value="">A หรือ B</option><option value="a">เฉพาะ A</option><option value="b">เฉพาะ B</option></select></label><label>เรียงเวลา<select id="football-order"><option value="desc">ล่าสุดก่อน</option><option value="asc">เก่าก่อน</option></select></label><button type="button" id="football-reset">ล้างตัวกรอง</button>';document.querySelector('.filters').after(extra);const directory=footballLeagueDirectory(all,tables.tables);const directoryPanel=document.createElement('section');directoryPanel.id='football-league-directory';directoryPanel.innerHTML=footballDirectoryHtml(directory,E);extra.after?extra.after(directoryPanel):document.querySelector('.filters').after(directoryPanel);$('football-gender').innerHTML=opts([...new Set(all.map(r=>r.gender).filter(Boolean))].sort())+'<option value="unknown">ไม่ระบุ</option>';function leagues(){$('league').innerHTML=opts([...new Set(all.filter(r=>!$('country').value||r.country===$('country').value).map(r=>r.competition))].sort())}function draw(){const result=selectFootballMatches(all,{country:$('country').value,league:$('league').value,year:$('year').value,state:$('state').value,team:$('team').value,from:$('football-from').value,to:$('football-to').value,gender:$('football-gender').value,side:$('football-side').value,order:$('football-order').value});shown=result.rows;const done=shown.filter(r=>r.status==='completed'&&!(Array.isArray(r.sourceConflicts)?r.sourceConflicts.length:r.sourceConflicts)&&[1,2,'draw'].includes(r.winner));$('summary').textContent=result.invalidRange?'ช่วงวันที่ไม่ถูกต้อง':shown.length+' แมตช์ตามตัวกรอง · ผลจบที่ยืนยันได้ '+done.length+' · โปรแกรมที่ยังไม่จบ '+shown.filter(r=>r.status!=='completed').length+' · ผลจบที่ยังไม่ยืนยัน '+(shown.filter(r=>r.status==='completed').length-done.length)+' · จำนวนนี้เป็นคลังที่เก็บได้ ไม่ใช่ยอดฤดูกาลทางการ';const slice=shown.slice(page*100,(page+1)*100);$('results').innerHTML=grid([...header,'รายละเอียด'],slice.map(r=>[...vals(r).map(E),'<a href="sports-match.html?'+new URLSearchParams({sport:'football',date:r.date,id:r.id})+'">แมตช์ / H2H / ราคา</a>']));$('page').textContent=(page+1)+' / '+Math.max(1,Math.ceil(shown.length/100));$('prev').disabled=!page;$('next').disabled=(page+1)*100>=shown.length}function reset(){page=0;draw()}$('country').onchange=()=>{leagues();reset()};for(const id of ['league','year','state','team','football-from','football-to','football-gender','football-side','football-order'])$(id).oninput=reset;$('football-reset').onclick=()=>{for(const id of ['country','year','state','team','football-from','football-to','football-gender','football-side'])$(id).value='';$('football-order').value='desc';leagues();reset()};$('prev').onclick=()=>{page--;draw()};$('next').onclick=()=>{page++;draw()};$('table').innerHTML=tables.tables.map((t,i)=>'<option value="'+i+'">'+E(t.leagueName+' · '+(t.rows[0]?.season||'')+' · '+t.provider)+'</option>').join('');function standing(){const t=tables.tables[Number($('table').value)];if(!t){$('standing').textContent=tables.unavailable?'โหลดตารางคะแนนไม่สำเร็จ':'ยังไม่มีตารางคะแนนที่ยืนยันได้';return}const keys=['rank','played','wins','draws','losses','for','against','difference','points'];$('standing').innerHTML='<p><a href="'+E(t.source)+'" target="_blank" rel="noopener">'+E(t.provider)+'</a> · ตรวจ '+E(t.checkedAt)+'</p>'+grid(['ทีม','กลุ่ม','อันดับ','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','ผลต่าง','คะแนน'],t.rows.map(r=>[E(r.name),E(r.scope),...keys.map(k=>E(r.views?.overall?.[k]??r[k]))]))}$('table').onchange=standing;const teams=Object.values(rosters.teams);$('roster').innerHTML=teams.length?teams.map((t,i)=>'<option value="'+i+'">'+E(t.name)+'</option>').join(''):'<option>ยังไม่มีรายชื่อที่ยืนยันได้</option>';function squad(){const t=teams[Number($('roster').value)];if(!t){$('squad').textContent=rosters.unavailable?'โหลดรายชื่อผู้เล่นไม่สำเร็จ':'รอตรวจแหล่งรายชื่อผู้เล่นตามคิวรายชั่วโมง';return}$('squad').innerHTML='<p><a href="'+E(t.source)+'">ESPN</a> · ตรวจ '+E(t.checkedAt)+'</p>'+grid(['ผู้เล่น','หมายเลข','ตำแหน่ง','เกิด','สัญชาติ','ส่วนสูง','น้ำหนัก'],t.players.map(p=>['displayName','jersey','position','dateOfBirth','nationality','displayHeight','displayWeight'].map(k=>E(p[k]))))}$('roster').onchange=squad;function download(body,type,ext){const u=URL.createObjectURL(new Blob([body],{type})),a=document.createElement('a');a.href=u;a.download='rallybook-football.'+ext;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}const exportSheets=()=>[{name:'League Directory',rows:[['ประเทศ','ประเภท','Division','ลีก','แมตช์ในคลัง','ชุดตารางคะแนน','ฤดูกาลที่พบ','แหล่งข้อมูล','สถานะ'],...directory.map(r=>[r.country,FOOTBALL_CATEGORY_LABELS[r.category],r.tier,r.name,r.matches,r.tables,r.seasons.join('; '),r.providers.join('; '),r.matches||r.tables?'มีข้อมูลในคลัง':'เป้าหมาย / ยังไม่พบ'])]},{name:'Matches',rows:[header,...all.map(vals)]},{name:'Standings',rows:[['ลีก','ทีม','Team ID','ฤดูกาล','กลุ่ม','มุมมอง','อันดับ','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','ผลต่าง','คะแนน','Provider','URL','เวลาตรวจ'],...tables.tables.flatMap(t=>t.rows.flatMap(r=>Object.entries(r.views||{overall:r}).map(([view,v])=>[t.leagueName,r.name,r.teamId,r.season,r.scope,view,...['rank','played','wins','draws','losses','for','against','difference','points'].map(k=>v[k]??null),t.provider,t.source,t.checkedAt])))]},{name:'Players',rows:[['ทีม','Team ID','ลีกต้นทาง','Player ID','ชื่อ','หมายเลข','ตำแหน่ง','วันเกิด','สัญชาติ','สูง','น้ำหนัก','URL','เวลาตรวจ'],...teams.flatMap(t=>t.players.map(p=>[t.name,t.teamId,t.feed,p.id,p.displayName,p.jersey,p.position,p.dateOfBirth,p.nationality,p.displayHeight,p.displayWeight,t.source,t.checkedAt]))]},{name:'Coverage',rows:[['หัวข้อ','รายละเอียด'],['ขอบเขต','ข้อมูลทั้งหมดที่มีในคลัง ไม่ใช่ทุกลีกทั่วโลก'],['คลังแมตช์',hist.unavailable?'โหลดไม่สำเร็จ':'โหลดสำเร็จ'],['ตารางคะแนน',tables.unavailable?'โหลดไม่สำเร็จ':'โหลดสำเร็จ'],['รายชื่อผู้เล่น',rosters.unavailable?'โหลดไม่สำเร็จ':'โหลดสำเร็จ'],['ตลาดซื้อขาย','ยังไม่มีรายการย้ายทีมที่ยืนยันได้'],['ราคา','ส่งออกแยกทุกตลาดและประวัติจากหน้าราคา'],['สร้างไฟล์',new Date().toISOString()]]}];$('all-xlsx').onclick=()=>download(RallybookExcel.workbook(exportSheets()),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','xlsx');$('all-csv').onclick=()=>{const sheets=exportSheets(),width=Math.max(...sheets.map(s=>s.rows[0].length)),rows=[['ประเภทข้อมูล',...Array.from({length:width},(_,i)=>'ช่อง '+(i+1))],...sheets.flatMap(s=>s.rows.map(r=>[s.name,...r,...Array(width-r.length).fill('')]))];download('\uFEFF'+rows.map(r=>r.map(v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"').join(',')).join('\r\n'),'text/csv;charset=utf-8','csv')};$('csv').onclick=()=>download('\uFEFF'+[header,...shown.map(vals)].map(r=>r.map(v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"').join(',')).join('\r\n'),'text/csv;charset=utf-8','csv');$('xlsx').onclick=()=>download(RallybookExcel.workbook([{name:'Football',rows:[header,...shown.map(vals)]}]),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','xlsx');leagues();draw();standing();squad()}catch(e){$('coverage').textContent='โหลดข้อมูลไม่สำเร็จ · '+e.message}})();
