function selectFootballMatches(rows,filters={}){
 const {country='',league='',year='',state='',team='',from='',to='',gender='',side='',order='desc'}=filters;
 const query=String(team??'').trim().toLocaleLowerCase();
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
  if(!map.has(key))map.set(key,{country,name,category:cat,tier,matches:0,tables:0,seasons:new Set(),providers:new Set(),matchRows:[],tableSnapshots:[]});
  const r=map.get(key);if(match){r.matches++;r.matchRows.push(match);if(match.provider)r.providers.add(match.provider)}if(table){r.tables++;r.tableSnapshots.push(table);if(table.provider)r.providers.add(table.provider);for(const row of table.rows||[])if(row.season)r.seasons.add(String(row.season))}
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
 for(const [name,tier,cat] of FOOTBALL_ENGLAND){const key=JSON.stringify(['England',cat,normalize(name)]);if(!map.has(key))map.set(key,{country:'England',name,category:cat,tier,matches:0,tables:0,seasons:new Set(),providers:new Set(),matchRows:[],tableSnapshots:[]})}
 const order=['senior','cup','women','youth','womenYouth','reserve','other'];
 return [...map.values()].map(r=>({...r,seasons:[...r.seasons].sort(),providers:[...r.providers].sort()})).sort((a,b)=>a.country.localeCompare(b.country)||order.indexOf(a.category)-order.indexOf(b.category)||(a.tier??999)-(b.tier??999)||a.name.localeCompare(b.name));
}
const FOOTBALL_CATEGORY_LABELS={senior:'ลีกทั่วไป / ดิวิชั่น',cup:'ฟุตบอลถ้วย',women:'ฟุตบอลหญิง',youth:'เยาวชน',womenYouth:'เยาวชนหญิง',reserve:'ทีมสำรอง',other:'รายการอื่น / ตรวจประเภทกีฬา'};
function footballLeagueCoverage(rows){
 const countries=new Map();
 for(const r of rows){
  const country=r.country||'ไม่ระบุประเทศ';if(!countries.has(country))countries.set(country,{country,total:0,withMatches:0,withTables:0,both:0,missing:0,matches:0});
  const c=countries.get(country);c.total++;if(r.matches>0)c.withMatches++;if(r.tables>0)c.withTables++;if(r.matches>0&&r.tables>0)c.both++;if(!r.matches&&!r.tables)c.missing++;c.matches+=r.matches||0;
 }
 return [...countries.values()].sort((a,b)=>b.missing-a.missing||b.total-a.total||a.country.localeCompare(b.country));
}
function footballLeagueCoverageHtml(rows,esc){
 const groups=footballLeagueCoverage(rows);if(!groups.length)return '<p>ยังไม่มีทะเบียนลีก</p>';
 const total=groups.reduce((n,r)=>n+r.total,0),missing=groups.reduce((n,r)=>n+r.missing,0),both=groups.reduce((n,r)=>n+r.both,0);
 return '<details><summary>Monitoring ความครอบคลุมทะเบียนลีกตามประเทศ</summary><p>มีข้อมูลอย่างน้อยหนึ่งประเภท '+(total-missing)+' / '+total+' · มีทั้งแมตช์และตาราง '+both+' · ยังไม่พบ '+missing+' · ตัวหารคือรายการในทะเบียนนี้เท่านั้น ไม่ใช่ทุกลีกทั่วโลกหรือความครอบคลุมราคา</p>'+groups.map(r=>{const pct=100*(r.total-r.missing)/r.total;return '<p>'+esc(r.country)+' · '+(r.total-r.missing)+' / '+r.total+' ('+pct.toFixed(2)+'%) · แมตช์ '+r.withMatches+' ลีก · ตารางคะแนน '+r.withTables+' ลีก · มีทั้งคู่ '+r.both+' · ยังไม่พบ '+r.missing+'</p><div style="display:flex;height:12px;background:rgba(128,128,128,.15)"><div style="background:#1767c5;width:'+pct.toFixed(2)+'%"></div></div>'}).join('')+'</details>';
}
function footballDirectoryHtml(rows,esc){
 const groups=new Map(),indices=new Map(rows.map((r,i)=>[r,i]));for(const r of rows){if(!groups.has(r.country))groups.set(r.country,new Map());const g=groups.get(r.country);if(!g.has(r.category))g.set(r.category,[]);g.get(r.category).push(r)}
 return '<h2>ทะเบียนลีกฟุตบอลแยกตามประเทศ</h2><p>เรียงแนวตั้งตามดิวิชั่นที่ยืนยันการจัดประเภทแล้ว · จำนวนแมตช์และชุดตารางเป็นข้อมูลในคลัง ไม่ใช่ยอดครบทุกฤดูกาล · รายการที่ไม่พบข้อมูลเป็นเป้าหมายเท่านั้น</p>'+footballLeagueCoverageHtml(rows,esc)+[...groups].map(([country,cats])=>'<details'+(country==='England'?' open':'')+'><summary><strong>'+esc(country==='England'?'อังกฤษ (England)':country)+'</strong></summary>'+[...cats].map(([cat,rs])=>'<h3>'+esc(FOOTBALL_CATEGORY_LABELS[cat])+'</h3><ul>'+rs.map(r=>'<li style="margin:8px 0">'+(r.tier?'Division '+r.tier+' · ':'')+esc(r.name)+' — '+(r.matches||r.tables?'แมตช์ '+r.matches+' · ตารางคะแนน '+r.tables:'ยังไม่พบข้อมูลในคลัง / เป้าหมาย')+(r.seasons.length?' · '+esc(r.seasons.join(', ')):'')+' <button type="button" data-league-index="'+indices.get(r)+'">ดูลีก</button></li>').join('')+'</ul>').join('')+'</details>').join('');
}
// Calendar-year archive and source season are different concepts. Only an
// explicit season-bearing ESPN table key can establish a historical association.
function footballConfirmedResult(r){return r.status==='completed'&&!(Array.isArray(r.sourceConflicts)?r.sourceConflicts.length:r.sourceConflicts)&&[1,2,'draw'].includes(r.winner)}
function footballValidScore(r){return Array.isArray(r.score)&&r.score.length===2&&r.score.every(x=>(typeof x==='number'||typeof x==='string'&&/^\d+$/.test(x))&&Number.isSafeInteger(Number(x))&&Number(x)>=0)}
function footballLeaguePage(matches,page=0,size=100){
 const limit=[25,50,100].includes(size)?size:100,pages=Math.max(1,Math.ceil(matches.length/limit));
 const index=Number.isInteger(page)?Math.min(pages-1,Math.max(0,page)):0;
 return {index,pages,limit,rows:matches.slice(index*limit,(index+1)*limit)};
}
// Match history retains A/B orientation, not verified home/away designation.
function footballKnownTeamKey(key){return typeof key==='string'&&!!key&&!['None','','null','undefined','-1','-2','0'].includes(key.split('|').at(-1))}
// Venue classification requires explicit, side-aligned ESPN event evidence.
function footballBoundMetadata(r,key){
 const m=r?.matchMetadata;
 if(!m||r.provider!=='ESPN'||m.provider!=='ESPN'||r.id!=='espn-football-'+m.eventId||m.start!==r.start||m.homeAwayVerified!==true||!Array.isArray(m.teamIds)||m.teamIds.length!==2||m.teamIds[0]!==String(r.aId)||m.teamIds[1]!==String(r.bId)||m.teamIds[0]===m.teamIds[1]||!m.teamIds.every(x=>typeof x==='string'&&/^\d+$/.test(x)&&!/^0+$/.test(x))||!footballKnownTeamKey(key)||r.aKey===r.bKey||![r.aKey,r.bKey].includes(key))return null;
 return m;
}
function footballVerifiedVenue(r,key){
 const m=footballBoundMetadata(r,key);if(!m)return 'unknown';
 if(m.neutralSite===true)return 'neutral';
 if(m.neutralSite!==false)return 'unknown';
 return r.aKey===key?'home':'away';
}
// Counts of explicitly reported goal events, not reconstructed half-time scores.
const FOOTBALL_GOAL_BUCKETS=['1–15','16–30','31–45+','46–60','61–75','76–90+','91–105+','106–120+'];
function footballGoalBucket(clock){
 const m=/^(\d{1,3})\s*(?:['’′])?\s*(?:\+\s*(\d{1,2})\s*(?:['’′])?)?$/.exec(String(clock??'').trim());
 if(!m)return -1;
 const n=Number(m[1]);if(n<1||n>120||(m[2]&&![45,90,105,120].includes(n)))return -1;
 return n<=90?Math.ceil(n/15)-1:n<=105?6:7;
}
function footballGoalEvents(r,key){
 const m=footballBoundMetadata(r,key);
 if(!footballConfirmedResult(r)||!m||!Array.isArray(m.events))return null;
 const ownId=String(r.aKey===key?r.aId:r.bId),groups=new Map(),excluded={count:0};
 for(const e of m.events){
  if(e?.scoringPlay!==true)continue;
  if(typeof e.id!=='string'||!e.id.trim()){excluded.count++;continue}
  if(!groups.has(e.id))groups.set(e.id,[]);
  groups.get(e.id).push(e);
 }
 const events=[];
 for(const group of groups.values()){
  const e=group[0],same=group.every(x=>JSON.stringify([x.teamId,x.clock,x.type,x.ownGoal])===JSON.stringify([e.teamId,e.clock,e.type,e.ownGoal]));
  const bucket=footballGoalBucket(e.clock);
  if(!same||!m.teamIds.includes(e.teamId)||e.ownGoal===true||!/^(goal|penalty goal|penalty - goal|penalty scored)$/i.test(String(e.type??'').trim())||bucket<0){excluded.count++;continue}
  events.push({bucket,side:e.teamId===ownId?'for':'against'});
 }
 return {events,excluded:excluded.count};
}
function footballGoalTiming(model){
 const rows=FOOTBALL_GOAL_BUCKETS.map(label=>({label,for:0,against:0}));let reports=0,excluded=0,accepted=0;
 for(const r of model.rows){if(!r.goalEvents)continue;reports++;excluded+=r.goalEvents.excluded;for(const e of r.goalEvents.events){rows[e.bucket][e.side]++;accepted++}}
 return {rows,reports,total:model.rows.length,excluded,accepted};
}
function footballGoalTimingHtml(model,esc){
 const m=footballGoalTiming(model);if(!m.total)return '';
 const head='<h4>ช่วงเวลาประตูที่ต้นทางรายงาน</h4><p>มีชุดเหตุการณ์ '+m.reports+' / '+m.total+' นัด · รับ '+m.accepted+' เหตุการณ์ · คัดออก '+m.excluded+' เหตุการณ์ · ไม่ใช่สกอร์ครึ่งแรก/ครึ่งหลังที่ยืนยัน และข้อมูลอาจไม่ครบ</p>';
 if(!m.accepted)return head+'<p>ยังไม่มีเหตุการณ์ประตูที่ผ่านเงื่อนไข ไม่ได้แปลว่าไม่มีประตู</p>';
 const max=Math.max(1,...m.rows.flatMap(r=>[r.for,r.against]));
 return head+'<p>น้ำเงิน: ทีมที่เลือก · แดง: คู่แข่ง · เวลาทดเจ็บอยู่ในช่วงนาทีฐาน</p>'+m.rows.map(r=>'<p>'+esc(r.label)+' นาที · ได้ '+r.for+' / เสีย '+r.against+'</p>'+[['for','#1767c5'],['against','#c53030']].map(([key,color])=>'<div style="height:10px;background:rgba(128,128,128,.12);margin-bottom:3px"><div style="height:10px;background:'+color+';width:'+(100*r[key]/max).toFixed(2)+'%"></div></div>').join('')).join('');
}
function footballVerifiedHalves(r,key){
 const h=footballBoundMetadata(r,key)?.regulationHalves;
 if(!footballConfirmedResult(r)||!footballValidScore(r)||!h||h.basis!=='ESPN explicit period IDs, regulation final'||!Array.isArray(h.periods)||h.periods.length!==2||h.periods[0]!==1||h.periods[1]!==2||!Array.isArray(h.scores)||h.scores.length!==2||!h.scores.every(a=>Array.isArray(a)&&a.length===2&&a.every(v=>Number.isSafeInteger(v)&&v>=0))||h.scores.some((a,i)=>a[0]+a[1]!==Number(r.score[i])))return null;
 const i=r.aKey===key?0:1,j=1-i;
 return [[h.scores[i][0],h.scores[j][0]],[h.scores[i][1],h.scores[j][1]]];
}
function footballHalfMetrics(model){
 const known=model.rows.filter(r=>r.halves),outcome=s=>s[0]>s[1]?'W':s[0]<s[1]?'L':'D',transitions={};
 const periods=[0,1].map(i=>{let w=0,d=0,l=0,gf=0,ga=0;for(const r of known){const score=r.halves[i],v=outcome(score);if(v==='W')w++;else if(v==='D')d++;else l++;gf+=score[0];ga+=score[1]}return {w,d,l,gf,ga}});
 for(const r of known){const ht=outcome(r.halves[0]),ft=outcome([r.halves[0][0]+r.halves[1][0],r.halves[0][1]+r.halves[1][1]]),k=ht+'/'+ft;transitions[k]=(transitions[k]||0)+1}
 return {n:known.length,total:model.rows.length,periods,transitions};
}
function footballHalfGoalChart(model,esc){
 const rows=model.rows.slice().reverse(),n=rows.length;if(!rows.some(r=>r.halves))return '';
 const w=Math.max(360,n*76+50),step=(w-48)/n,top=28,height=140,max=Math.max(1,...rows.flatMap(r=>r.halves?r.halves.flat():[])),y=v=>top+height-height*v/max;
 const series=[['1H ได้','#1767c5',0,0],['1H เสีย','#c53030',0,1],['2H ได้','#319795',1,0],['2H เสีย','#d97706',1,1]];
 let svg='<svg role="img" aria-label="ประตูแต่ละครึ่งรายแมตช์" viewBox="0 0 '+w+' 210" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of [...new Set([0,Math.round(max/2),max])])svg+='<line x1="36" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".2"/><text x="30" y="'+(y(tick)+4)+'" text-anchor="end" font-size="10" fill="currentColor">'+tick+'</text>';
 rows.forEach((r,i)=>{const x=36+(i+.5)*step;svg+='<text x="'+x+'" y="196" font-size="10" text-anchor="middle" fill="currentColor">'+esc(String(r.date??'').slice(5))+'</text>';if(!r.halves){svg+='<text x="'+x+'" y="110" text-anchor="middle" fill="currentColor">—</text>';return}
 series.forEach(([label,color,p,k],j)=>{const v=r.halves[p][k],bx=x-28+j*14;svg+='<rect x="'+bx+'" y="'+y(v)+'" width="12" height="'+(height*v/max)+'" fill="'+color+'"><title>'+esc(r.date+' · '+r.opponent+' · '+label+' '+v)+'</title></rect><text x="'+(bx+6)+'" y="'+(y(v)-5)+'" font-size="10" text-anchor="middle" fill="currentColor">'+v+'</text>'});
 });
 return '<h5>กราฟประตูครึ่งแรกและครึ่งหลังรายแมตช์</h5><p>'+series.map(([label,color])=>'<span style="color:'+color+'">■ '+esc(label)+'</span>').join(' · ')+' · — ไม่ทราบ</p><div class="scroll" style="overflow-x:auto">'+svg+'</svg></div>';
}
function footballHalfHtml(model,esc){
 const m=footballHalfMetrics(model);if(!m.total)return '';
 const head='<h4>วิเคราะห์ครึ่งแรก / ครึ่งหลัง และ HT/FT</h4><p>สกอร์สองครึ่งที่ยืนยัน '+m.n+' / '+m.total+' นัด · เฉพาะจบ 90 นาทีและยอดตรงกับสกอร์เต็มเวลา</p>';
 if(!m.n)return head+'<p>ยังไม่มีสกอร์สองครึ่งที่ยืนยันได้ ไม่ใช้เหตุการณ์ประตูบางส่วนมาประมาณ</p>';
 const bars=m.periods.map((p,i)=>'<h5>ครึ่งที่ '+(i+1)+'</h5><p>ประตูได้ '+p.gf+' · เสีย '+p.ga+' · เฉลี่ย '+(p.gf/m.n).toFixed(2)+' / '+(p.ga/m.n).toFixed(2)+'</p>'+[['w','ชนะ','#1767c5'],['d','เสมอ','#777'],['l','แพ้','#c53030']].map(([k,label,color])=>'<p>'+label+' '+p[k]+' ('+(100*p[k]/m.n).toFixed(2)+'%)</p><div style="height:12px;background:rgba(128,128,128,.15)"><div style="height:12px;background:'+color+';width:'+(100*p[k]/m.n).toFixed(2)+'%"></div></div>').join('')).join('');
 const cells=['W','D','L'].flatMap(a=>['W','D','L'].map(b=>{const k=a+'/'+b,n=m.transitions[k]||0;return '<tr><td>'+k+'</td><td>'+n+'</td><td>'+(100*n/m.n).toFixed(2)+'%</td></tr>'})).join('');
 return head+bars+footballHalfGoalChart(model,esc)+'<h5>HT/FT (มุมมองทีมที่เลือก)</h5><div class="scroll"><table><thead><tr><th>HT/FT</th><th>จำนวน</th><th>%</th></tr></thead><tbody>'+cells+'</tbody></table></div>';
}
const FOOTBALL_TEAM_STATS=[['possessionPct','ครองบอล (%)'],['totalShots','ยิงทั้งหมด'],['shotsOnTarget','ยิงตรงกรอบ'],['wonCorners','เตะมุม'],['foulsCommitted','ฟาวล์'],['yellowCards','ใบเหลือง'],['redCards','ใบแดง'],['offsides','ล้ำหน้า'],['expectedGoals','xG']];
function footballVerifiedTeamStats(r,key){
 const m=footballBoundMetadata(r,key),raw=m?.teamStats;
 if(!footballConfirmedResult(r)||!raw||typeof raw!=='object'||Array.isArray(raw))return null;
 const ids=r.aKey===key?m.teamIds:m.teamIds.slice().reverse();
 const read=id=>Object.fromEntries(FOOTBALL_TEAM_STATS.flatMap(([k])=>{const v=raw[id]?.[k],fraction=k==='possessionPct'||k==='expectedGoals';return typeof v==='number'&&Number.isFinite(v)&&v>=0&&(fraction||Number.isSafeInteger(v))&&(k!=='possessionPct'||v<=100)?[[k,v]]:[]}));
 const sides=ids.map(read);
 return sides.some(x=>Object.keys(x).length)?sides:null;
}
function footballTeamStatsModel(model){
 return FOOTBALL_TEAM_STATS.map(([key,label])=>{
  const pairs=model.rows.filter(r=>r.teamStats&&r.teamStats.every(s=>Number.isFinite(s[key])));
  const n=pairs.length;
  return {key,label,n,total:model.rows.length,own:n?pairs.reduce((v,r)=>v+r.teamStats[0][key],0)/n:null,opponent:n?pairs.reduce((v,r)=>v+r.teamStats[1][key],0)/n:null};
 });
}
function footballTeamStatsTrend(model,key){
 if(!FOOTBALL_TEAM_STATS.some(([k])=>k===key))return [];
 return model.rows.slice().reverse().map(r=>({date:r.date,opponent:r.opponent,own:Number.isFinite(r.teamStats?.[0]?.[key])?r.teamStats[0][key]:null,against:Number.isFinite(r.teamStats?.[1]?.[key])?r.teamStats[1][key]:null}));
}
function footballTeamStatsTrendHtml(model,key,esc){
 const rows=footballTeamStatsTrend(model,key),label=FOOTBALL_TEAM_STATS.find(([k])=>k===key)?.[1];
 if(!rows.some(r=>r.own!==null||r.against!==null))return '<p>ยังไม่มีข้อมูลสำหรับกราฟนี้</p>';
 const w=Math.max(340,rows.length*68+54),left=42,top=28,h=132,max=key==='possessionPct'?100:Math.max(1,...rows.flatMap(r=>[r.own??0,r.against??0])),step=(w-left-12)/rows.length,y=v=>top+h-h*v/max,x=i=>left+(i+.5)*step;
 const fmt=v=>Number.isInteger(v)?String(v):v.toFixed(2);
 let svg='<svg role="img" aria-label="'+esc(label)+' รายแมตช์" viewBox="0 0 '+w+' 205" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of [...new Set([0,max/2,max])])svg+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".18"/><text x="36" y="'+(y(tick)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+fmt(tick)+'</text>';
 rows.forEach((r,i)=>{svg+='<text x="'+x(i)+'" y="194" font-size="10" text-anchor="middle" fill="currentColor">'+esc(String(r.date??'').slice(5))+'</text>'});
 for(const [k,color,offset] of [['own','#1767c5',-8],['against','#c53030',14]]){
  let prev=null;rows.forEach((r,i)=>{const v=r[k];if(v===null){prev=null;return}const px=x(i),py=y(v);
  if(prev)svg+='<line x1="'+prev[0]+'" y1="'+prev[1]+'" x2="'+px+'" y2="'+py+'" stroke="'+color+'" stroke-width="2"/>';
  svg+='<circle cx="'+px+'" cy="'+py+'" r="4" fill="'+color+'"><title>'+esc(r.date+' · '+r.opponent+' · '+(k==='own'?'ทีม':'คู่แข่ง')+' '+fmt(v))+'</title></circle><text x="'+px+'" y="'+(py+offset)+'" text-anchor="middle" font-size="10" fill="'+color+'">'+fmt(v)+'</text>';prev=[px,py]});
 }
 return '<p>น้ำเงิน = ทีม · แดง = คู่แข่ง · ข้อมูลที่ขาดจะแสดงเป็นช่องว่าง · เรียงเก่าไปใหม่</p><div class="scroll" style="overflow-x:auto">'+svg+'</svg></div>';
}
function footballTeamStatsHtml(model,esc){
 const metrics=footballTeamStatsModel(model);if(!model.rows.length)return '';
 const head='<h4>สถิติทีมรายแมตช์จากต้นทาง</h4><p>ค่าเฉลี่ยจากแมตช์ที่มีข้อมูลทั้งสองทีมของแต่ละตัวชี้วัด · ไม่แทนช่องว่างด้วย 0</p>';
 const fmt=v=>v===null?'—':v.toFixed(2);
 return head+metrics.map(m=>{const max=Math.max(1,m.own??0,m.opponent??0);return '<h5>'+esc(m.label)+'</h5><p>ข้อมูล '+m.n+' / '+m.total+' นัด · ทีม '+fmt(m.own)+' / คู่แข่ง '+fmt(m.opponent)+'</p>'+(m.n?[[m.own,'#1767c5'],[m.opponent,'#c53030']].map(([v,color])=>'<div style="height:12px;background:rgba(128,128,128,.15);margin-bottom:3px"><div style="height:12px;background:'+color+';width:'+(100*v/max).toFixed(2)+'%"></div></div>').join(''):'')}).join('')+'<h4>แนวโน้มสถิติรายแมตช์</h4>'+FOOTBALL_TEAM_STATS.map(([k,label])=>'<details><summary>'+esc(label)+'</summary>'+footballTeamStatsTrendHtml(model,k,esc)+'</details>').join('');
}
function footballTeamStatsComparisonHtml(left,right,aName,bName,esc){
 const a=footballTeamStatsModel(left),b=footballTeamStatsModel(right),fmt=v=>v===null?'—':v.toFixed(2);
 return '<h4>เปรียบเทียบสถิติทีมจากต้นทาง</h4><p>ฐานข้อมูลแยกตามทีมและตัวชี้วัด</p><div class="scroll"><table><thead><tr><th>สถิติ</th><th>'+esc(aName)+'</th><th>ข้อมูล A</th><th>'+esc(bName)+'</th><th>ข้อมูล B</th></tr></thead><tbody>'+a.map((m,i)=>'<tr><td>'+esc(m.label)+'</td><td>'+fmt(m.own)+'</td><td>'+m.n+' / '+m.total+'</td><td>'+fmt(b[i].own)+'</td><td>'+b[i].n+' / '+b[i].total+'</td></tr>').join('')+'</tbody></table></div>';
}
// Historical ranks are observed before kickoff, not today's league table.
function footballPreKickoffRanks(r,key){
 const p=r.preKickoffRanks;
 if(!footballConfirmedResult(r)||r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(r.id)||!p||p.basis!=='observed_pre_kickoff'||p.matchId!==r.id||p.start!==r.start||!footballKnownTeamKey(key)||r.aKey===r.bKey||![r.aKey,r.bKey].includes(key)||!Array.isArray(p.teamIds)||p.teamIds.length!==2||p.teamIds[0]!==String(r.aId)||p.teamIds[1]!==String(r.bId)||p.teamIds[0]===p.teamIds[1]||!p.teamIds.every(x=>/^[1-9]\d*$/.test(x))||!Array.isArray(p.ranks)||p.ranks.length!==2||!p.ranks.every(n=>Number.isSafeInteger(n)&&n>0)||p.ranks[0]===p.ranks[1]||!/^ESPN\|soccer\/[^|]+\|\d{4}$/.test(p.tableKey)||!(r.tableKeys||[]).includes(p.tableKey)||!p.scope||!p.season||!p.source)return null;
 const t=Date.parse(p.checkedAt),start=Date.parse(r.start);
 if(![p.checkedAt,r.start].every(v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(v))||!Number.isFinite(t)||!Number.isFinite(start)||t>=start||start-t>7*86400000)return null;
 const i=r.aKey===key?0:1;
 return {own:p.ranks[i],opponent:p.ranks[1-i],checkedAt:p.checkedAt,tableKey:p.tableKey,scope:p.scope,season:p.season,source:p.source,ageHours:(start-t)/3600000};
}
function footballRankFormModel(model){
 const rows=model.rows.slice().reverse(),valid=rows.filter(r=>r.ranks);
 const scopes=[...new Set(valid.map(r=>JSON.stringify([r.ranks.tableKey,r.ranks.scope,r.ranks.season])))];
 const groups=[['1–3',1,3],['4–6',4,6],['7–10',7,10],['11–15',11,15],['16+',16,Infinity]].map(([label,min,max])=>{
 const g=valid.filter(r=>r.ranks.opponent>=min&&r.ranks.opponent<=max),n=g.length,w=g.filter(r=>r.result==='W').length,d=g.filter(r=>r.result==='D').length;
 return {label,n,w,d,l:n-w-d};
 });
 const relative=[['higher','คู่แข่งอันดับดีกว่า'],['lower','คู่แข่งอันดับต่ำกว่า']].map(([key,label])=>{const g=valid.filter(r=>key==='higher'?r.ranks.opponent<r.ranks.own:r.ranks.opponent>r.ranks.own),n=g.length,w=g.filter(r=>r.result==='W').length,d=g.filter(r=>r.result==='D').length;return {label,n,w,d,l:n-w-d}});
 return {rows,valid:valid.length,total:rows.length,comparable:scopes.length===1,groups,relative};
}
function footballRankFormHtml(model,esc){
 const m=footballRankFormModel(model);if(!m.total)return '';
 const head='<h4>อันดับลีกที่สังเกตได้ก่อนแข่งขัน</h4><p>มีหลักฐาน '+m.valid+' / '+m.total+' นัด · ตารางที่เก็บก่อนเริ่มไม่เกิน 7 วัน · ไม่ใช่อันดับที่ยืนยันตรงวินาทีเริ่มแข่ง</p>';
 if(!m.valid)return head+'<p>ยังไม่มีตารางย้อนหลังที่เข้าเงื่อนไข ไม่ใช้อันดับปัจจุบันแทน</p>';
 if(!m.comparable)return head+'<p>มีหลายลีก/ฤดูกาล/กลุ่ม จึงไม่รวมกราฟอันดับหรือเปรียบเทียบกลุ่มอันดับข้ามขอบเขต</p>';
 const w=Math.max(340,m.rows.length*68+56),left=38,top=24,h=140,max=Math.max(2,...m.rows.flatMap(r=>r.ranks?[r.ranks.own,r.ranks.opponent]:[])),x=i=>left+(i+.5)*(w-left-14)/m.rows.length,y=v=>top+(v-1)*h/(max-1);
 let svg='<svg role="img" aria-label="อันดับทีมและคู่แข่งก่อนแข่งขัน" viewBox="0 0 '+w+' 205" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of [...new Set([1,Math.ceil(max/2),max])])svg+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".2"/><text x="32" y="'+(y(tick)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+tick+'</text>';
 m.rows.forEach((r,i)=>{svg+='<text x="'+x(i)+'" y="193" font-size="10" text-anchor="middle" fill="currentColor">'+esc(String(r.date??'').slice(5))+'</text>'});
 for(const [key,color,offset] of [['own','#1767c5',-8],['opponent','#c53030',14]]){
 let prev=null;m.rows.forEach((r,i)=>{if(!r.ranks){prev=null;return}const v=r.ranks[key],px=x(i),py=y(v);if(prev)svg+='<line x1="'+prev[0]+'" y1="'+prev[1]+'" x2="'+px+'" y2="'+py+'" stroke="'+color+'" stroke-width="2"/>';
 svg+='<circle cx="'+px+'" cy="'+py+'" r="4" fill="'+color+'"><title>'+esc(r.date+' · '+r.opponent+' · อันดับ '+v+' · ตรวจ '+r.ranks.checkedAt)+'</title></circle><text x="'+px+'" y="'+(py+offset)+'" font-size="10" text-anchor="middle" fill="'+color+'">'+v+'</text>';prev=[px,py]});
 }
 return head+'<p>อันดับ 1 อยู่ด้านบน · น้ำเงิน ทีม · แดง คู่แข่ง</p><div class="scroll" style="overflow-x:auto">'+svg+'</svg></div><h5>ผลงานตามกลุ่มอันดับคู่แข่ง</h5>'+m.groups.map(g=>'<p>'+esc(g.label)+' · '+g.n+' นัด · W/D/L '+g.w+'/'+g.d+'/'+g.l+' · Win '+(g.n?(100*g.w/g.n).toFixed(2)+'%':'—')+'</p>'+(g.n?'<div style="display:flex;height:12px">'+[['w','#1767c5'],['d','#888'],['l','#c53030']].map(([k,c])=>'<div style="background:'+c+';width:'+(100*g[k]/g.n).toFixed(2)+'%"></div>').join('')+'</div>':'')).join('')+'<h5>ผลงานเทียบอันดับทีมกับคู่แข่ง</h5>'+m.relative.map(g=>'<p>'+esc(g.label)+' · '+g.n+' นัด · W/D/L '+g.w+'/'+g.d+'/'+g.l+' · Win '+(g.n?(100*g.w/g.n).toFixed(2)+'%':'—')+'</p>').join('');
}
function footballTeamForm(matches,key,limit=10,side='all'){
 const requested=limit==='all'?null:[5,10,15,20,25].includes(limit)?limit:10;
 const position=r=>r.aKey===key&&r.bKey!==key?1:r.bKey===key&&r.aKey!==key?2:0;
 const candidates=footballKnownTeamKey(key)?matches.filter(r=>position(r)&&(side==='a'?position(r)===1:side==='b'?position(r)===2:side==='all'||(['home','away','neutral','unknown'].includes(side)&&footballVerifiedVenue(r,key)===side))):[];
 const eligible=candidates.filter(r=>footballConfirmedResult(r)&&footballKnownTeamKey(r.aKey)&&footballKnownTeamKey(r.bKey)&&typeof r.start==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(r.start)&&Number.isFinite(Date.parse(r.start)));
 const sorted=selectFootballMatches(eligible).rows,selected=requested===null?sorted:sorted.slice(0,requested);
 const rows=selected.map(r=>{const pos=position(r),score=footballValidScore(r)?(pos===1?r.score.map(Number):r.score.map(Number).reverse()):null;return {date:r.date,id:r.id,opponent:pos===1?r.b:r.a,side:pos===1?'A':'B',venue:footballVerifiedVenue(r,key),goalEvents:footballGoalEvents(r,key),halves:footballVerifiedHalves(r,key),teamStats:footballVerifiedTeamStats(r,key),ranks:footballPreKickoffRanks(r,key),result:r.winner==='draw'?'D':r.winner===pos?'W':'L',score}});
 const w=rows.filter(r=>r.result==='W').length,d=rows.filter(r=>r.result==='D').length,l=rows.filter(r=>r.result==='L').length,scored=rows.filter(r=>r.score);
 return {requested,available:eligible.length,excluded:candidates.length-eligible.length,rows,w,d,l,scored:scored.length,gf:scored.reduce((n,r)=>n+r.score[0],0),ga:scored.reduce((n,r)=>n+r.score[1],0)};
}
// Keep score gaps in chronological order; never replace missing goals with zero.
function footballFormGoalMetrics(model){
 const scored=model.rows.filter(r=>r.score);
 const n=scored.length;
 return {scored:n,missing:model.rows.length-n,avgFor:n?scored.reduce((v,r)=>v+r.score[0],0)/n:null,avgAgainst:n?scored.reduce((v,r)=>v+r.score[1],0)/n:null,cleanSheets:n?scored.filter(r=>r.score[1]===0).length:null,failedToScore:n?scored.filter(r=>r.score[0]===0).length:null,goalDifference:n?scored.reduce((v,r)=>v+r.score[0]-r.score[1],0):null,points: model.rows.slice().reverse().map(r=>({date:r.date,opponent:r.opponent,score:r.score,result:r.result}))};
}
// Historical score observations only; not predicted probabilities.
function footballScoreDistribution(model){
 const rows=model.rows.filter(r=>Array.isArray(r.score)&&r.score.length===2&&r.score.every(v=>Number.isSafeInteger(v)&&v>=0));
 const n=rows.length,counts=new Map(),totals=[0,0,0,0,0,0];let btts=0,clean=0,blank=0;
 for(const r of rows){const [a,b]=r.score,k=a+':'+b;counts.set(k,(counts.get(k)||0)+1);totals[Math.min(a+b,5)]++;if(a>0&&b>0)btts++;if(b===0)clean++;if(a===0)blank++}
 const scores=[...counts].map(([score,count])=>({score,count})).sort((a,b)=>b.count-a.count||a.score.localeCompare(b.score,undefined,{numeric:true}));
 return {n,total:model.rows.length,scores,totals,btts,clean,blank};
}
function footballScoreDistributionHtml(model,esc){
 const m=footballScoreDistribution(model);
 if(!m.total)return '';
 const head='<h4>การกระจายสกอร์และจำนวนประตูย้อนหลัง</h4><p>สกอร์ที่ยืนยัน '+m.n+' / '+m.total+' นัด · เป็นความถี่ในอดีต ไม่ใช่ความน่าจะเป็นของแมตช์ถัดไป</p>';
 if(!m.n)return head+'<p>ยังไม่มีสกอร์ที่ยืนยันได้</p>';
 const bar=(label,count,color)=>'<p>'+esc(label)+' · '+count+' / '+m.n+' ('+(100*count/m.n).toFixed(2)+'%)</p><div style="height:12px;background:rgba(128,128,128,.15)"><div style="height:12px;background:'+color+';width:'+(100*count/m.n).toFixed(2)+'%"></div></div>';
 return head+'<h5>จำนวนประตูรวมต่อแมตช์</h5>'+m.totals.map((v,i)=>bar(i===5?'5+ ประตู':i+' ประตู',v,'#64748b')).join('')+'<h5>ลักษณะการทำประตู</h5>'+bar('ทั้งสองทีมยิงประตู (BTTS)',m.btts,'#1767c5')+bar('ไม่เสียประตู (Clean sheet)',m.clean,'#319795')+bar('ยิงไม่ได้',m.blank,'#c53030')+'<h5>สกอร์ที่พบจริง (ทีมที่เลือก : คู่แข่ง)</h5>'+m.scores.map(r=>bar(r.score,r.count,'#1767c5')).join('');
}
function footballScoreComparisonHtml(left,right,aName,bName,esc){
 const a=footballScoreDistribution(left),b=footballScoreDistribution(right);
 const metrics=[['ทั้งสองทีมยิงประตู','btts'],['ไม่เสียประตู','clean'],['ยิงไม่ได้','blank']];
 const render=(m,k,name,color)=>{const v=m.n?100*m[k]/m.n:null;return '<p>'+esc(name)+' · '+m[k]+' / '+m.n+' · '+(v===null?'—':v.toFixed(2)+'%')+'</p>'+(v===null?'':'<div style="height:12px;background:rgba(128,128,128,.15)"><div style="height:12px;background:'+color+';width:'+v.toFixed(2)+'%"></div></div>')};
 return '<h4>เปรียบเทียบลักษณะการทำประตู A/B</h4><p>คำนวณเฉพาะสกอร์ที่ยืนยันของแต่ละทีม แยกตัวหาร</p>'+metrics.map(([label,k])=>'<h5>'+esc(label)+'</h5>'+render(a,k,aName,'#1767c5')+render(b,k,bName,'#ad6518')).join('');
}
function footballFormGoalChart(model,esc){
 const m=footballFormGoalMetrics(model);
 if(!m.scored)return '<p>ยังไม่มีสกอร์ที่ใช้วาดกราฟได้</p>';
 const left=38,top=26,h=160,w=Math.max(320,m.points.length*58+left+18),step=(w-left-18)/Math.max(1,m.points.length),max=Math.max(1,...m.points.flatMap(p=>p.score||[])),ticks=[...new Set([0,Math.round(max/2),max])];
 const y=v=>top+h-h*v/max;
 let svg='<svg role="img" aria-label="ประตูได้และประตูเสีย เรียงเก่าไปใหม่" viewBox="0 0 '+w+' 218" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of ticks)svg+='<line x1="'+left+'" x2="'+(w-12)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".18"/><text x="32" y="'+(y(tick)+4)+'" font-size="11" text-anchor="end" fill="currentColor">'+tick+'</text>';
 for(let i=0;i<m.points.length;i++){
  const p=m.points[i],x=left+(i+.5)*step;
  svg+='<text x="'+x+'" y="205" font-size="10" text-anchor="middle" fill="currentColor">'+esc(String(p.date??'').slice(5))+'</text>';
  if(!p.score){svg+='<text x="'+x+'" y="'+(top+h/2)+'" text-anchor="middle" fill="currentColor">—</text>';continue}
  for(let j=0;j<2;j++){
   const v=p.score[j],bx=x+(j?2:-17),by=y(v),color=j?'#c53030':'#1767c5';
   svg+='<rect x="'+bx+'" y="'+by+'" width="15" height="'+(h*v/max)+'" fill="'+color+'"><title>'+esc(p.date+' · '+p.opponent+' · '+(j?'เสีย ':'ได้ ')+v)+'</title></rect><text x="'+(bx+7.5)+'" y="'+(by-5)+'" font-size="10" text-anchor="middle" fill="currentColor">'+v+'</text>';
  }
 }
 return '<h4>กราฟประตูได้ / เสีย (เก่า → ใหม่)</h4><p><span style="color:#1767c5">■ ประตูได้</span> · <span style="color:#c53030">■ ประตูเสีย</span> · — สกอร์ไม่ยืนยัน</p><div class="scroll" style="overflow-x:auto">'+svg+'</svg></div><p>ประตูได้เฉลี่ย '+m.avgFor.toFixed(2)+' · เสียเฉลี่ย '+m.avgAgainst.toFixed(2)+' · ผลต่าง '+m.goalDifference+' · ไม่เสียประตู '+m.cleanSheets+' · ยิงไม่ได้ '+m.failedToScore+' · คำนวณจาก '+m.scored+' นัด (ไม่มีสกอร์ '+m.missing+' นัด)</p>';
}
function footballVenueMetrics(model){
 const n=model.rows.length;
 return ['home','away','neutral','unknown'].map(key=>{const rows=model.rows.filter(r=>(r.venue||'unknown')===key),w=rows.filter(r=>r.result==='W').length,d=rows.filter(r=>r.result==='D').length,l=rows.filter(r=>r.result==='L').length;return {key,n:rows.length,w,d,l,share:n?100*rows.length/n:null,winRate:rows.length?100*w/rows.length:null}});
}
function footballVenueHtml(model,esc){
 if(!model.rows.length)return '';
 const labels={home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ยังไม่ยืนยันสถานะสนาม'};
 const metrics=footballVenueMetrics(model);
 return '<h4>สถานะสนามและความครอบคลุมหลักฐาน</h4><p>ไม่ถือว่าลำดับ A/B คือเหย้า/เยือนโดยอัตโนมัติ · ข้อมูลเฉพาะชุดผลที่เลือก</p>'+metrics.map(m=>'<p>'+esc(labels[m.key])+' · '+m.n+' นัด ('+m.share.toFixed(2)+'%) · W/D/L '+m.w+'/'+m.d+'/'+m.l+' · Win '+(m.winRate===null?'—':m.winRate.toFixed(2)+'%')+'</p><div style="height:12px;background:rgba(128,128,128,.15)"><div style="height:12px;background:'+({home:'#1767c5',away:'#ad6518',neutral:'#64748b',unknown:'#777'}[m.key])+';width:'+m.share.toFixed(2)+'%"></div></div>').join('');
}
function footballFormResultChart(model,esc){
 const n=model.rows.length;if(!n)return '';
 const counts=[['ชนะ',model.w,'#1767c5'],['เสมอ',model.d,'#777'],['แพ้',model.l,'#c53030']];
 const rate=v=>(100*v/n).toFixed(2);
 return '<h4>กราฟสัดส่วนผลการแข่งขัน W / D / L</h4><div role="group" aria-label="สัดส่วนผลการแข่งขัน">'+counts.map(([label,v,color])=>'<p>'+esc(label)+' · '+v+' / '+n+' ('+rate(v)+'%)</p><div style="height:14px;background:rgba(128,128,128,.15)"><div style="height:14px;background:'+color+';width:'+rate(v)+'%"></div></div>').join('')+'</div><p>คะแนนเฉลี่ยสมมติแบบ 3/1/0 ต่อแมตช์: '+((3*model.w+model.d)/n).toFixed(2)+' · ไม่ใช่คะแนนตารางลีกทางการ</p>';
}
// Cumulative sample metrics, never official league standings.
function footballFormCumulative(model){
 let points=0,gf=0,ga=0,scored=0;
 return model.rows.slice().reverse().map(r=>{
  points+=r.result==='W'?3:r.result==='D'?1:0;
  if(r.score){gf+=r.score[0];ga+=r.score[1];scored++}
  return {date:r.date,opponent:r.opponent,result:r.result,points,gf,ga,scored,hasScore:!!r.score};
 });
}
function footballFormCumulativeHtml(model,esc){
 const rows=footballFormCumulative(model);if(!rows.length)return '';
 const w=Math.max(340,rows.length*64+60),h=180,left=40,step=(w-left-20)/rows.length;
 const plot=(title,series,max)=>{const y=v=>20+h-v*h/Math.max(1,max),x=i=>left+(i+.5)*step;
 let svg='<svg role="img" aria-label="'+esc(title)+'" viewBox="0 0 '+w+' 235" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of [...new Set([0,Math.round(max/2),max])])svg+='<line x1="'+left+'" x2="'+(w-10)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".2"/><text x="34" y="'+(y(tick)+4)+'" text-anchor="end" font-size="11" fill="currentColor">'+tick+'</text>';
 rows.forEach((r,i)=>{svg+='<text x="'+x(i)+'" y="220" text-anchor="middle" font-size="10" fill="currentColor">'+esc(String(r.date??'').slice(5))+'</text>'});
 series.forEach(([key,label,color],j)=>{
 let prev=null;rows.forEach((r,i)=>{
 if(key!=='points'&&!r.hasScore){prev=null;return}
 const px=x(i),py=y(r[key]);
 if(prev)svg+='<line x1="'+prev[0]+'" y1="'+prev[1]+'" x2="'+px+'" y2="'+py+'" stroke="'+color+'" stroke-width="2"/>';
 svg+='<circle cx="'+px+'" cy="'+py+'" r="4" fill="'+color+'"><title>'+esc(r.date+' · '+r.opponent+' · '+label+' '+r[key])+'</title></circle><text x="'+px+'" y="'+(py+(j?15:-8))+'" text-anchor="middle" font-size="11" fill="'+color+'">'+r[key]+'</text>';prev=[px,py];
 });});
 return '<h4>'+esc(title)+'</h4><p>'+series.map(([,label,color])=>'<span style="color:'+color+'">● '+esc(label)+'</span>').join(' · ')+'</p><div class="scroll" style="overflow-x:auto">'+svg+'</svg></div>';
 };
 const last=rows.at(-1);
 return plot('กราฟคะแนนสะสมในชุดแมตช์ที่เลือก',[['points','คะแนนแบบ 3/1/0','#1767c5']],Math.max(1,last.points))+'<p>คะแนนสะสมจำลอง ไม่ใช่คะแนนลีกทางการ</p>'+(last.scored?plot('กราฟประตูได้ / เสียสะสม',[['gf','ประตูได้','#1767c5'],['ga','ประตูเสีย','#c53030']],Math.max(1,last.gf,last.ga))+'<p>นับเฉพาะ '+last.scored+' / '+rows.length+' นัดที่มีสกอร์ยืนยัน · เว้นจุดเมื่อไม่ทราบสกอร์</p>':'<p>ไม่มีสกอร์ยืนยันสำหรับกราฟสะสม</p>');
}
// Compare exact team keys within the selected league/season, never infer home/away.
function footballTeamComparison(matches,a,b,limit=10,options={}){
 if(!footballKnownTeamKey(a)||!footballKnownTeamKey(b)||a===b)return null;
 const filtered=selectFootballMatches(matches,{from:options.from||'',to:options.to||''});
 if(filtered.invalidRange)return {invalidRange:true};
 const rows=filtered.rows,left=footballTeamForm(rows,a,limit,options.venue||'all'),right=footballTeamForm(rows,b,limit,options.venue||'all');
 const direct=rows.filter(r=>(r.aKey===a&&r.bKey===b)||(r.aKey===b&&r.bKey===a));
 const h2hLimit=options.h2hLimit==='all'?'all':[5,10,15,20,25].includes(options.h2hLimit)?options.h2hLimit:limit;
 const h2h=footballTeamForm(direct,a,h2hLimit,options.h2hVenue||'all'),h2hPreview=h2hLimit==='all'?footballTeamForm(direct,a,25,options.h2hVenue||'all'):h2h;
 return {left,right,h2h,h2hPreview,h2hLimit};
}
function footballTeamH2HCsv(model){
 const safe=v=>{const t=String(v??'');return '"'+(/^[\s]*[=+@-]|^[\t\r\n]/.test(t)?"'"+t:t).replace(/"/g,'""')+'"'};
 const rows=[['Date','Match ID','Opponent','Archive side','Verified venue (team A)','Result (team A)','Goals for','Goals against','1H for','1H against','2H for','2H against','Observed team rank','Observed opponent rank','Rank observed at','Rank table','Rank scope','Rank season','Rank source','Rank age hours',...FOOTBALL_TEAM_STATS.flatMap(([key])=>[key+' team A',key+' opponent'])],...(model?.h2h?.rows||[]).map(r=>[r.date,r.id,r.opponent,r.side,r.venue||'unknown',r.result,r.score?.[0],r.score?.[1],r.halves?.[0]?.[0],r.halves?.[0]?.[1],r.halves?.[1]?.[0],r.halves?.[1]?.[1],r.ranks?.own,r.ranks?.opponent,r.ranks?.checkedAt,r.ranks?.tableKey,r.ranks?.scope,r.ranks?.season,r.ranks?.source,r.ranks?.ageHours?.toFixed(2),...FOOTBALL_TEAM_STATS.flatMap(([key])=>[r.teamStats?.[0]?.[key],r.teamStats?.[1]?.[key]])])];
 return '\uFEFF'+rows.map(r=>r.map(safe).join(',')).join('\r\n');
}
function footballTeamComparisonHtml(model,aName,bName,esc){
 if(!model)return '<p>เลือกสองทีมที่มีรหัสยืนยันและไม่ซ้ำกัน</p>';
 if(model.invalidRange)return '<p>ช่วงวันที่ไม่ถูกต้อง</p>';
 const {left,right,h2h}=model;
 const rate=(v,n)=>n?100*v/n:null;
 const fmt=v=>v===null?'—':v.toFixed(2)+'%';
 const metrics=[['ชนะ','w'],['เสมอ','d'],['แพ้','l']];
 const bars=metrics.map(([label,key])=>'<h5>'+esc(label)+'</h5>'+[[left,aName,'#1767c5'],[right,bName,'#ad6518']].map(([m,name,color])=>{const n=m.rows.length,v=rate(m[key],n);return '<p>'+esc(name)+' · '+m[key]+' / '+n+' · '+fmt(v)+'</p>'+(v===null?'':'<div style="height:12px;background:rgba(128,128,128,.15)"><div style="height:12px;background:'+color+';width:'+v.toFixed(2)+'%"></div></div>')}).join('')).join('');
 const average=(m,key)=>m.scored?(m[key]/m.scored).toFixed(2):'—';
 return '<p>ทีม A: '+esc(aName)+' · ทีม B: '+esc(bName)+' · ผลยืนยันในชุดที่เลือก '+left.rows.length+' / '+right.rows.length+' นัด · ตัวหารแยกตามทีม</p>'+bars+'<p>ประตูได้เฉลี่ย A / B: '+average(left,'gf')+' / '+average(right,'gf')+' · ประตูเสียเฉลี่ย A / B: '+average(left,'ga')+' / '+average(right,'ga')+' · มีสกอร์ '+left.scored+' / '+right.scored+' นัด</p>' +footballScoreComparisonHtml(left,right,aName,bName,esc)+footballTeamStatsComparisonHtml(left,right,aName,bName,esc)+'<h4>H2H · มุมมองทีม A</h4>'+(model.h2hLimit==='all'?'<p>ผลยืนยันทั้งหมดในขอบเขต '+h2h.rows.length+' นัด · ชนะ '+h2h.w+' · เสมอ '+h2h.d+' · แพ้ '+h2h.l+' · มีสกอร์ '+h2h.scored+' นัด</p>'+footballFormResultChart(h2h,esc)+footballScoreDistributionHtml(h2h,esc)+'<p>กราฟรายนัดและตารางด้านล่างแสดงล่าสุดไม่เกิน 25 นัด · CSV ส่งออกทุกนัดตามตัวเลือก</p>':'')+footballTeamFormHtml(model.h2hPreview||h2h,esc);
}
function footballTeamFormHtml(model,esc){
 if(!model)return '<p>เลือกทีมที่มีรหัสยืนยันเพื่อดูฟอร์ม</p>';
 const n=model.rows.length;
 const count='ข้อมูล '+n+' / '+model.requested+' นัด · ผลยืนยันที่เข้าเงื่อนไขในคลัง '+model.available+' · รายการไม่เข้าเกณฑ์ '+model.excluded;
 return '<p>'+esc(count)+'</p>'+(n?'<p>ชนะ '+model.w+' · เสมอ '+model.d+' · แพ้ '+model.l+' · ชนะ '+(100*model.w/n).toFixed(2)+'%</p><p>ประตูได้ '+model.gf+' · ประตูเสีย '+model.ga+' (เฉพาะ '+model.scored+' นัดที่มีสกอร์ใช้ได้)</p>'+footballFormResultChart(model,esc)+footballVenueHtml(model,esc)+footballGoalTimingHtml(model,esc)+footballHalfHtml(model,esc)+footballFormGoalChart(model,esc)+footballScoreDistributionHtml(model,esc)+footballRankFormHtml(model,esc)+footballTeamStatsHtml(model,esc)+footballFormCumulativeHtml(model,esc)+'<div class="scroll"><table><thead><tr><th>วันที่</th><th>คู่แข่ง</th><th>ด้าน</th><th>สถานะสนาม</th><th>อันดับทีม</th><th>อันดับคู่แข่ง</th><th>เวลาตรวจอันดับ</th><th>ผล</th><th>1H</th><th>2H</th><th>สกอร์ทีมที่เลือก</th><th>รายละเอียด</th></tr></thead><tbody>'+model.rows.map(r=>'<tr><td>'+esc(r.date)+'</td><td>'+esc(r.opponent)+'</td><td>'+esc(r.side)+'</td><td>'+esc(({home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ยังไม่ยืนยัน'})[r.venue]||'ยังไม่ยืนยัน')+'</td><td>'+esc(r.ranks?.own??'—')+'</td><td>'+esc(r.ranks?.opponent??'—')+'</td><td>'+esc(r.ranks?.checkedAt??'—')+'</td><td style="font-weight:bold;color:'+({W:'#1767c5',D:'#777',L:'#c53030'}[r.result])+'">'+esc(r.result)+'</td><td>'+esc(r.halves?r.halves[0].join(' – '):'—')+'</td><td>'+esc(r.halves?r.halves[1].join(' – '):'—')+'</td><td>'+esc(r.score?r.score.join(' – '):'ยังไม่ยืนยัน')+'</td><td><a href="sports-match.html?'+new URLSearchParams({sport:'football',date:r.date,id:r.id})+'">รายละเอียด</a></td></tr>').join('')+'</tbody></table></div>':'<p>ไม่มีผลการแข่งขันที่ยืนยันได้ตามเงื่อนไข</p>')+(n<model.requested?'<p>ข้อมูลยังไม่ครบจำนวนที่เลือก ไม่เติมผลการแข่งขันสมมติ</p>':'');
}
// A roster is a current cache snapshot, not a historical squad. Match the exact
// ESPN teamKey and feed/teamId, never a name or a bare cross-provider ID.
function footballClubOptions(entry,model){
 const teams=new Map(model?.teams||[]);
 const tables=model?.snapshot?[model.snapshot]:(entry?.tableSnapshots||[]);
 for(const table of tables)for(const row of table.rows||[])if(footballKnownTeamKey(row.teamKey)&&row.name&&!teams.has(row.teamKey))teams.set(row.teamKey,row.name);
 return [...teams].sort((a,b)=>a[1].localeCompare(b[1])||a[0].localeCompare(b[0]));
}

// Resolve a standings-to-club link by source identity, never by a display name or list index.
function footballClubLinkTarget(directory,search){
 const p=new URLSearchParams(search),names=['club','tableKey','season','checkedAt','view'];
 if(!p.has('club')&&!p.has('tableKey')&&!p.has('season'))return null;
 if(names.some(n=>p.getAll(n).length>1))return {error:'พารามิเตอร์ลิงก์ซ้ำ'};
 const key=p.get('club'),tableKey=p.get('tableKey'),season=p.get('season'),stamp=p.get('checkedAt'),view=p.get('view')||'overall';
 if(!/^ESPN\|football\|[^|]*\|\|[1-9]\d*$/.test(key||'')||!/^ESPN\|soccer\/[a-z0-9._-]+\|\d{4}$/.test(tableKey||'')||tableKey.startsWith('ESPN|soccer/all|')||!season||!['overall','home','away'].includes(view))return {error:'ลิงก์ทีม / ฤดูกาลไม่ถูกต้อง'};
 const candidates=[];
 for(const [leagueIndex,e] of directory.entries())for(const [snapshotIndex,t] of (e.tableSnapshots||[]).entries()){
  if(t.provider!=='ESPN'||t.key!==tableKey||!Array.isArray(t.rows)||!t.rows.length||!t.rows.every(r=>String(r.season??'')===season))continue;
  const rows=t.rows.filter(r=>r.teamKey===key);
  if(rows.length!==1||String(rows[0].teamId??'')!==key.split('|').at(-1))continue;
  candidates.push({leagueIndex,snapshotIndex,key,view,checkedAt:String(t.checkedAt??''),name:rows[0].name});
 }
 const exact=stamp?candidates.filter(c=>c.checkedAt===stamp):[];
 const chosen=exact.length===1?exact[0]:exact.length===0&&candidates.length===1?candidates[0]:null;
 if(!chosen)return {error:candidates.length?'พบชุดข้อมูลซ้ำ ไม่สามารถเลือกสโมสรได้อย่างปลอดภัย':'ไม่พบทีมในชุดตารางลีกและฤดูกาลที่ระบุ'};
 return {...chosen,refreshed:!!stamp&&chosen.checkedAt!==stamp};
}

function footballClubProfile(entry,model,key,rosters){
 const options=footballClubOptions(entry,model),team=options.find(x=>x[0]===key);
 if(!team)return null;
 const memberships=[],verified=new Map();
 for(const table of entry?.tableSnapshots||[]){
  const feed=/^ESPN\|(soccer\/[^|]+)\|\d{4}$/.exec(String(table.key))?.[1];
  for(const row of table.rows||[]){
   if(row.teamKey!==key)continue;
   memberships.push({league:table.leagueName,season:row.season,scope:row.scope,provider:table.provider,checkedAt:table.checkedAt,rank:row.views?.overall?.rank??row.rank,points:row.views?.overall?.points??row.points});
   const tid=String(row.teamId??'');
   if(!feed||table.provider!=='ESPN'||!/^\d+$/.test(tid)||tid==='0'||!/^ESPN\|football\|[^|]*\|\|\d+$/.test(key)||key.split('|').at(-1)!==tid)continue;
   const cacheKey=feed+'|'+tid,record=rosters?.teams?.[cacheKey];
   if((entry?.tableSnapshots||[]).some(t=>String(t.key).startsWith('ESPN|'+feed+'|')&&(t.rows||[]).some(x=>String(x.teamId)===tid&&x.teamKey&&x.teamKey!==key)))continue;
   if(record&&record.feed===feed&&String(record.teamId)===tid&&Array.isArray(record.players)&&record.players.length)verified.set(cacheKey,record);
  }
 }
 const snapshots=[...verified.values()].sort((a,b)=>String(b.checkedAt??'').localeCompare(String(a.checkedAt??''))||a.feed.localeCompare(b.feed));
 return {name:team[1],key,memberships,roster:snapshots[0]||null,rosterCount:snapshots.length,unavailable:!!rosters?.unavailable};
}
// Player identity is scoped to the selected verified roster. Do not infer
// appearances, goals, transfers, or historical membership from a squad listing.
function footballPlayerProfile(club,id){
 const roster=club?.roster;
 if(!roster||typeof id!=='string'||!/^\d+$/.test(id)||/^0+$/.test(id))return null;
 const candidates=roster.players.filter(p=>String(p.id??'')===id&&typeof p.displayName==='string'&&p.displayName.trim());
 if(candidates.length!==1)return null;
 const p=candidates[0];
 return {id,name:p.displayName,club:club.name,clubKey:club.key,feed:roster.feed,checkedAt:roster.checkedAt,jersey:p.jersey,position:p.position,dateOfBirth:p.dateOfBirth,nationality:p.nationality,height:p.displayHeight,weight:p.displayWeight};
}
// Index only roster snapshots whose exact feed/team ID is supported by a
// unique standings team key across the entire published table collection.
function footballPlayerDirectory(tables,rosters){
 const identities=new Map();
 for(const table of tables||[]){
  const feed=/^ESPN\|(soccer\/[^|]+)\|\d{4}$/.exec(String(table.key))?.[1];
  if(!feed||table.provider!=='ESPN')continue;
  for(const row of table.rows||[]){
   const id=String(row.teamId??''),key=row.teamKey;
   if(!/^\d+$/.test(id)||/^0+$/.test(id)||!/^ESPN\|football\|[^|]*\|\|\d+$/.test(String(key))||key.split('|').at(-1)!==id)continue;
   const cacheKey=feed+'|'+id;
   if(!identities.has(cacheKey))identities.set(cacheKey,new Map());
   identities.get(cacheKey).set(key,row.name);
  }
 }
 const result=[];
 for(const [cacheKey,record] of Object.entries(rosters?.teams||{})){
  const keys=identities.get(cacheKey);
  if(!keys||keys.size!==1||!record||cacheKey!==record.feed+'|'+String(record.teamId)||!Array.isArray(record.players))continue;
  const [[key,name]]=keys;
  const club={key,name:record.name||name,roster:record};
  const counts=new Map();
  for(const p of record.players){const id=String(p.id??'');counts.set(id,(counts.get(id)||0)+1)}
  for(const p of record.players){
   const id=String(p.id??'');
   if(counts.get(id)!==1)continue;
   const profile=footballPlayerProfile(club,id);
   if(profile)result.push(profile);
  }
 }
 return result.sort((a,b)=>a.name.localeCompare(b.name)||a.club.localeCompare(b.club)||a.feed.localeCompare(b.feed)||a.id.localeCompare(b.id));
}
function footballPlayerSearch(directory,query='',feed='',position=''){
 const q=String(query).trim().toLocaleLowerCase();
 return directory.filter(p=>(!feed||p.feed===feed)&&(!position||p.position===position)&&(!q||[p.name,p.id,p.club,p.nationality].some(v=>String(v??'').toLocaleLowerCase().includes(q))));
}
function footballRosterCoverageHtml(rosters,esc){
 const c=rosters?.coverage;
 if(!c||![c.eligibleTeams,c.verifiedTeams,c.missingTeams,c.excludedAmbiguous,c.attempted,c.succeeded,c.failed].every(x=>Number.isInteger(x)&&x>=0)||c.verifiedTeams+c.missingTeams!==c.eligibleTeams||c.succeeded+c.failed!==c.attempted)return '<p>ยังไม่มีรายงานความครอบคลุมรายชื่อผู้เล่นจากรอบดึงข้อมูลใหม่</p>';
 const rate=c.eligibleTeams?(100*c.verifiedTeams/c.eligibleTeams).toFixed(2)+'%':'—';
 return '<p>รายชื่อผู้เล่น: '+c.verifiedTeams+' / '+c.eligibleTeams+' รายการทีม-ลีกที่มีหลักฐานในทะเบียน ESPN ('+rate+') · ยังขาด '+c.missingTeams+' · รหัสกำกวม '+c.excludedAmbiguous+'</p><p>รอบล่าสุด: สำเร็จ '+c.succeeded+' / '+c.attempted+' · ล้มเหลว '+c.failed+' · '+esc(c.lastAttemptAt)+' · ไม่ใช่ความครอบคลุมสโมสรทั่วโลกหรือหลักฐานว่าสแนปช็อตเดิมยังสด</p>';
}
function footballPlayerDirectoryHtml(rows,esc,page=0){
 const size=50,pages=Math.max(1,Math.ceil(rows.length/size)),index=Math.min(pages-1,Math.max(0,Number.isInteger(page)?page:0));
 return '<p>พบ '+rows.length+' รายการในชุดรายชื่อที่ยืนยันได้ · หน้า '+(index+1)+' / '+pages+'</p>'+(rows.length?'<div class="scroll"><table><thead><tr><th>นักฟุตบอล</th><th>สโมสร</th><th>ลีกต้นทาง</th><th>ตำแหน่ง</th><th>สัญชาติ</th><th>เวลาตรวจข้อมูล</th></tr></thead><tbody>'+rows.slice(index*size,(index+1)*size).map((p,i)=>'<tr><td><button type="button" data-directory-index="'+(index*size+i)+'">'+esc(p.name)+'</button></td>'+[p.club,p.feed,p.position,p.nationality,p.checkedAt].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p>ไม่พบรายการตามเงื่อนไข</p>');
}
// Player history is deliberately scoped to the selected verified club and ESPN feed.
// A roster observation is not proof of minutes played or a substitute appearance.
const FOOTBALL_PLAYER_METRICS=[['minutesPlayed','นาที'],['goals','ประตู'],['assists','แอสซิสต์'],['yellowCards','ใบเหลือง'],['redCards','ใบแดง']];
function footballExplicitPlayerStats(p){
 const src=p?.matchStats;
 if(!src||typeof src!=='object'||Array.isArray(src))return {};
 const out={};
 for(const [key] of FOOTBALL_PLAYER_METRICS){const v=src[key];if(Number.isSafeInteger(v)&&v>=0)out[key]=v}
 if(typeof src.played==='boolean')out.played=src.played;
 if(out.played===false&&['minutesPlayed','goals','assists'].some(k=>out[k]>0)){delete out.played;for(const k of ['minutesPlayed','goals','assists'])delete out[k]}
 return out;
}
function footballPlayerPerformance(rows){
 const metrics=Object.fromEntries(FOOTBALL_PLAYER_METRICS.map(([k])=>{const available=rows.filter(r=>Number.isSafeInteger(r.stats?.[k])&&r.stats[k]>=0);return [k,{known:available.length,total:available.length?available.reduce((n,r)=>n+r.stats[k],0):null}]}));
 const played=rows.filter(r=>typeof r.stats?.played==='boolean');
 return {matches:rows.length,appearances:{known:played.length,total:played.length?played.filter(r=>r.stats.played).length:null},metrics};
}
function footballPlayerSeasonChart(rows,esc){
 const seasons=[...new Set(rows.map(r=>r.season))].sort().map(season=>({season,...footballPlayerPerformance(rows.filter(r=>r.season===season))}));
 const metrics=[['goals','ประตู','#1767c5'],['assists','แอสซิสต์','#238662']];
 if(!seasons.some(s=>metrics.some(([k])=>s.metrics[k].known)))return '<p>ยังไม่มีข้อมูลประตูหรือแอสซิสต์สำหรับสร้างกราฟ</p>';
 const max=Math.max(1,...seasons.flatMap(s=>metrics.map(([k])=>s.metrics[k].total??0))),w=Math.max(320,seasons.length*110+50),h=140,top=30,left=36,step=(w-left-14)/seasons.length,y=v=>top+h-h*v/max;
 let svg='<svg role="img" aria-label="ประตูและแอสซิสต์ตามฤดูกาลที่มีหลักฐาน" viewBox="0 0 '+w+' 230" style="width:100%;min-width:'+w+'px;height:auto">';
 for(const tick of [...new Set([0,Math.round(max/2),max])])svg+='<line x1="'+left+'" x2="'+(w-10)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".18"/><text x="30" y="'+(y(tick)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+tick+'</text>';
 seasons.forEach((s,i)=>{
  const center=left+(i+.5)*step;
  svg+='<text x="'+center+'" y="192" text-anchor="middle" font-size="11" fill="currentColor">'+esc(s.season)+'</text>';
  metrics.forEach(([key,label,color],j)=>{
   const v=s.metrics[key],x=center+(j?4:-28);
   if(!v.known){svg+='<text x="'+(x+12)+'" y="160" font-size="12" text-anchor="middle" fill="currentColor">—</text>';return}
   const by=y(v.total),bh=h*v.total/max;
   svg+='<rect x="'+x+'" y="'+by+'" width="24" height="'+bh+'" fill="'+color+'"><title>'+esc(s.season+' · '+label+' '+v.total+' · มีข้อมูล '+v.known+'/'+s.matches+' นัด')+'</title></rect><text x="'+(x+12)+'" y="'+(by-5)+'" font-size="11" text-anchor="middle" fill="currentColor">'+v.total+'</text><text x="'+(x+12)+'" y="209" font-size="10" text-anchor="middle" fill="currentColor">'+v.known+'/'+s.matches+'</text>';
  });
 });
 return '<h4>กราฟประตูและแอสซิสต์รายฤดูกาล</h4><p><span style="color:#1767c5">■ ประตู</span> · <span style="color:#238662">■ แอสซิสต์</span> · — ไม่มีข้อมูล · ตัวเลขใต้ฤดูกาลคือจำนวนนัดที่มีข้อมูล / นัดที่พบชื่อ</p><div class="scroll" style="overflow-x:auto">'+svg+'</svg></div><p>ยอดจากแมตช์ที่มีข้อมูลเท่านั้น ไม่ใช่ยอดเต็มฤดูกาล</p>';
}
function footballPlayerPerformanceHtml(rows,esc){
 const seasonKeys=[...new Set(rows.map(r=>r.season))].sort().reverse();
 const sections=[['ทั้งหมดในคลัง',rows],...seasonKeys.map(k=>[k,rows.filter(r=>r.season===k)])];
 const cell=m=>m.known?esc(m.total)+' <small>('+m.known+' นัด)</small>':'—';
 return '<h4>สถิติรายบุคคลตามหลักฐานต้นทาง</h4><p>ตัวเลขเป็นยอดเฉพาะแมตช์ที่มีค่าตัวชี้วัด · วงเล็บคือจำนวนนัดที่มีข้อมูล · — คือยังไม่มีข้อมูล ไม่ใช่ 0 · จำนวนลงสนามใช้เฉพาะ played ที่ระบุโดยตรง</p><div class="scroll"><table><thead><tr>'+['ฤดูกาล','มีชื่อในคลัง','ลงสนาม',...FOOTBALL_PLAYER_METRICS.map(x=>x[1])].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+sections.map(([label,rs])=>{const a=footballPlayerPerformance(rs);return '<tr><td>'+esc(label)+'</td><td>'+a.matches+'</td><td>'+cell(a.appearances)+'</td>'+FOOTBALL_PLAYER_METRICS.map(([k])=>'<td>'+cell(a.metrics[k])+'</td>').join('')+'</tr>'}).join('')+'</tbody></table></div>';
}
function footballPlayerMatchHistory(profile,matches){
 const empty={rows:[],seasons:[],starts:0,bench:0,unknown:0,eligibleMatches:0,lineupMatches:0};
 if(!profile||!/^ESPN\|football\|[^|]*\|\|[1-9]\d*$/.test(String(profile.clubKey))||!/^soccer\/[a-zA-Z0-9._-]+$/.test(String(profile.feed))||!/^[1-9]\d*$/.test(String(profile.id)))return empty;
 const teamId=profile.clubKey.split('|').at(-1),rows=[],seen=new Set(),eligible=new Set(),lineups=new Set();
 for(const r of matches||[]){
  if(!footballConfirmedResult(r)||r.provider!=='ESPN'||!/^espn-football-[1-9]\d*$/.test(String(r.id)))continue;
  const side=r.aKey===profile.clubKey&&r.bKey!==profile.clubKey?0:r.bKey===profile.clubKey&&r.aKey!==profile.clubKey?1:-1;
  if(side<0||String(side===0?r.aId:r.bId)!==teamId)continue;
  const seasonKeys=[...new Set((r.tableKeys||[]).filter(k=>typeof k==='string'&&k.startsWith('ESPN|'+profile.feed+'|')&&/^\d{4}$/.test(k.split('|').at(-1))&&k.split('|').length===3))];
  if(seasonKeys.length!==1)continue;
  eligible.add(r.id);
  const m=r.matchMetadata;
  if(!m||m.provider!=='ESPN'||'espn-football-'+m.eventId!==r.id||m.start!==r.start||m.homeAwayVerified!==true||!Array.isArray(m.teamIds)||m.teamIds.length!==2||m.teamIds[0]!==String(r.aId)||m.teamIds[1]!==String(r.bId)||m.teamIds[0]===m.teamIds[1])continue;
  const groups=Array.isArray(m.lineups)?m.lineups.filter(g=>g?.teamId===teamId&&Array.isArray(g.players)):[],group=groups.length===1?groups[0]:null;
  if(!group||!group.players.length)continue;
  const valid=group.players.filter(p=>p&&/^[1-9]\d*$/.test(String(p.id))&&typeof p.name==='string'&&p.name.trim());
  if(valid.length!==group.players.length||new Set(valid.map(p=>String(p.id))).size!==valid.length)continue;
  if(m.lineups.some(g=>g?.teamId!==teamId&&m.teamIds.includes(g?.teamId)&&Array.isArray(g.players)&&g.players.some(p=>valid.some(v=>String(v.id)===String(p?.id)))))continue;
  lineups.add(r.id);
  const player=valid.find(p=>String(p.id)===profile.id);
  if(!player||seen.has(r.id))continue;
  seen.add(r.id);
  rows.push({id:r.id,date:r.date,start:r.start,season:seasonKeys[0].split('|').at(-1),opponent:side===0?r.b:r.a,role:player.starter===true?'starter':player.starter===false?'bench':'unknown',stats:footballExplicitPlayerStats(player)});
 }
 rows.sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)||a.id.localeCompare(b.id));
 const seasons=[...new Set(rows.map(r=>r.season))].sort().reverse().map(season=>{const rs=rows.filter(r=>r.season===season);return {season,listed:rs.length,starts:rs.filter(r=>r.role==='starter').length,bench:rs.filter(r=>r.role==='bench').length,unknown:rs.filter(r=>r.role==='unknown').length}});
 return {rows,seasons,starts:rows.filter(r=>r.role==='starter').length,bench:rows.filter(r=>r.role==='bench').length,unknown:rows.filter(r=>r.role==='unknown').length,eligibleMatches:eligible.size,lineupMatches:lineups.size};
}
function footballPlayerHistoryFilter(rows,filters={}){
 const season=filters.season||'',role=filters.role||'',q=String(filters.query??'').trim().toLocaleLowerCase();
 return rows.filter(r=>(!season||r.season===season)&&(!role||r.role===role)&&(!q||[r.opponent,r.date,r.id].some(v=>String(v??'').toLocaleLowerCase().includes(q))));
}
function footballPlayerHistoryPage(rows,page=0){
 const size=25,pages=Math.max(1,Math.ceil(rows.length/size)),index=Number.isInteger(page)?Math.min(pages-1,Math.max(0,page)):0;
 return {index,pages,rows:rows.slice(index*size,(index+1)*size)};
}
function footballPlayerMatchTable(rows,esc,page=0){
 const p=footballPlayerHistoryPage(rows,page),role={starter:'ตัวจริงตามต้นทาง',bench:'สำรอง (ไม่ยืนยันลงสนาม)',unknown:'ไม่ระบุ'};
 const val=v=>Number.isSafeInteger(v)&&v>=0?esc(v):'—';
 return '<p>พบ '+rows.length+' นัดตามตัวกรอง · หน้า '+(p.index+1)+' / '+p.pages+'</p>'+(p.rows.length?'<div class="scroll"><table><thead><tr>'+['วัน','ฤดูกาล','คู่แข่ง','สถานะ','ลงสนาม','นาที','ประตู','แอสซิสต์','ใบเหลือง','ใบแดง','แมตช์'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+p.rows.map(r=>'<tr>'+[esc(r.date),esc(r.season),esc(r.opponent),esc(role[r.role]),typeof r.stats?.played==='boolean'?(r.stats.played?'ใช่':'ไม่ใช่'):'—',...FOOTBALL_PLAYER_METRICS.map(([k])=>val(r.stats?.[k])),'<a href="sports-match.html?'+new URLSearchParams({sport:'football',date:r.date,id:r.id})+'">รายละเอียด</a>'].map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p>ไม่พบประวัติตามเงื่อนไข</p>');
}
// Group only valid archived calendar dates and never infer missing observations.
function footballPlayerCalendarModel(rows,scope='month'){
 const mode=['day','week','month','year'].includes(scope)?scope:'month',groups=new Map();let undated=0;
 for(const r of rows){
  const d=r.date,n=typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)?Date.parse(d+'T00:00:00Z'):NaN;
  if(!Number.isFinite(n)||new Date(n).toISOString().slice(0,10)!==d){undated++;continue}
  let key=mode==='day'?d:mode==='year'?d.slice(0,4):d.slice(0,7);
  if(mode==='week'){
   const thursday=new Date(n);thursday.setUTCDate(thursday.getUTCDate()+4-(thursday.getUTCDay()||7));
   const year=thursday.getUTCFullYear(),jan=new Date(0);jan.setUTCFullYear(year,0,1);jan.setUTCHours(0,0,0,0);
   key=String(year).padStart(4,'0')+'-W'+String(Math.ceil(((thursday-jan)/86400000+1)/7)).padStart(2,'0');
  }
  if(!groups.has(key))groups.set(key,[]);groups.get(key).push(r);
 }
 return {scope:mode,total:rows.length,undated,periods:[...groups].sort(([a],[b])=>a.localeCompare(b)).map(([key,rs])=>({key,...footballPlayerPerformance(rs),per90:footballPlayerPer90(rs)}))};
}
function footballPlayerMonthlyModel(rows){
 const m=footballPlayerCalendarModel(rows,'month');
 return {total:m.total,undated:m.undated,months:m.periods.map(({key,per90,...r})=>({month:key,...r}))};
}
// Use the same calendar groups and metric-specific paired denominators.
function footballPlayerCalendarPer90Html(model,esc){
 const labels={day:'วัน',week:'สัปดาห์',month:'เดือน',year:'ปี'},scope=labels[model.scope]||'เดือน',rows=model.periods||[],rs=rows.slice(-24);
 const head='<h5>ประสิทธิภาพต่อ 90 นาที ราย'+scope+'</h5>';
 if(!rows.length)return head+'<p>ไม่มีข้อมูลช่วงเวลา</p>';
 const metrics=FOOTBALL_PLAYER_METRICS.filter(([k])=>k!=='minutesPlayed');
 const graphs=metrics.map(([k,label],idx)=>{
  const get=r=>r.per90.metrics[k],known=rs.filter(r=>get(r).rate!==null),heading='<details><summary>'+esc(label+' / 90 นาที')+'</summary>';
  if(!known.length)return heading+'<p>ไม่มีคู่ข้อมูลนาทีและเหตุการณ์ที่ใช้คำนวณได้ในช่วงแสดง</p></details>';
  const max=Math.max(1,...known.map(r=>get(r).rate)),w=Math.max(320,rs.length*100+55),left=45,top=32,h=110,step=(w-left-12)/rs.length,y=v=>top+h-h*v/max,color=['#1767c5','#238662','#b98219','#c53030'][idx];
  let svg='<svg role="img" aria-label="'+esc(label+' / 90 นาที ราย'+scope)+'" viewBox="0 0 '+w+' 205" style="width:100%;min-width:'+w+'px;height:auto">';
  for(const t of [0,max/2,max])svg+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(t)+'" y2="'+y(t)+'" stroke="currentColor" opacity=".15"/><text x="39" y="'+(y(t)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+t.toFixed(2)+'</text>';
  rs.forEach((r,i)=>{
   const x=left+(i+.5)*step,v=get(r);
   if(v.rate===null)svg+='<text x="'+x+'" y="132" text-anchor="middle" fill="currentColor">—</text>';
   else svg+='<rect x="'+(x-16)+'" y="'+y(v.rate)+'" width="32" height="'+(h*v.rate/max)+'" fill="'+color+'"><title>'+esc(r.key+' · '+label+' '+v.events+' · '+v.minutes+' นาที · '+v.known+'/'+r.matches+' นัด')+'</title></rect><text x="'+x+'" y="'+(y(v.rate)-6)+'" font-size="11" text-anchor="middle" fill="currentColor">'+v.rate.toFixed(2)+'</text>';
   svg+='<text x="'+x+'" y="164" text-anchor="middle" font-size="10" fill="currentColor">'+esc(r.key)+'</text><text x="'+x+'" y="180" text-anchor="middle" font-size="10" fill="currentColor">'+v.known+'/'+r.matches+'</text><text x="'+x+'" y="195" text-anchor="middle" font-size="10" fill="currentColor">'+v.minutes+' นาที</text>';
  });
  return heading+'<div style="overflow-x:auto">'+svg+'</svg></div></details>';
 }).join('');
 const table='<details><summary>ตารางต่อ 90 นาทีทุกช่วง</summary><div class="scroll"><table><thead><tr>'+['ช่วง','มีชื่อ',...metrics.map(x=>x[1]+' / 90 นาที')].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr><td>'+esc(r.key)+'</td><td>'+r.matches+'</td>'+metrics.map(([k])=>{const v=r.per90.metrics[k];return '<td>'+(v.rate===null?'—':v.rate.toFixed(2))+' <small>('+v.known+'/'+r.matches+' นัด · '+v.minutes+' นาที · '+v.events+' เหตุการณ์)</small></td>'}).join('')+'</tr>').join('')+'</tbody></table></div></details>';
 return head+'<p>คำนวณจากผลรวมเหตุการณ์ × 90 / นาทีที่มีคู่ข้อมูลของแต่ละสถิติ · กราฟล่าสุด '+rs.length+' ช่วงที่มีแมตช์ · — ไม่มีข้อมูล ไม่ใช่ 0 · จำนวนตัวอย่างน้อยอาจผันผวน</p>'+graphs+table;
}
function footballPlayerCalendarHtml(rows,esc,scope='month'){
 const m=footballPlayerCalendarModel(rows,scope),labelScope=({day:'วัน',week:'สัปดาห์',month:'เดือน',year:'ปี'})[m.scope],head='<h4>Monitoring สถิตินักฟุตบอลราย'+labelScope+' · ตามตัวกรอง</h4>';
 if(!m.periods.length)return head+'<p>ไม่มีข้อมูลวันที่ที่ใช้สร้างกราฟ · วันที่ไม่ถูกต้อง '+m.undated+' นัด</p>';
 const rs=m.periods.slice(-24),metrics=[['appearances','ลงสนาม','#1767c5'],...FOOTBALL_PLAYER_METRICS.map(([k,label],i)=>[k,label,['#9467bd','#1767c5','#238662','#b98219','#c53030'][i]])];
 const get=(r,k)=>k==='appearances'?r.appearances:r.metrics[k];
 const charts=metrics.map(([k,label,color])=>{
  const heading='<details'+(k==='goals'&&m.scope==='month'?' open':'')+'><summary>'+esc(label)+'</summary>';
  if(!rs.some(r=>get(r,k).known))return heading+'<p>ไม่มีค่าที่ระบุจากต้นทางในช่วงที่แสดง</p></details>';
  const w=Math.max(320,rs.length*(m.scope==='day'?100:82)+50),left=38,top=30,h=110,step=(w-left-12)/rs.length,max=Math.max(1,...rs.map(r=>get(r,k).total??0)),y=v=>top+h-h*v/max;
  let svg='<svg role="img" aria-label="'+esc(label+' ราย'+labelScope)+'" viewBox="0 0 '+w+' 192" style="width:100%;min-width:'+w+'px;height:auto">';
  for(const tick of [...new Set([0,Math.round(max/2),max])])svg+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".15"/><text x="32" y="'+(y(tick)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+tick+'</text>';
  rs.forEach((r,i)=>{
   const x=left+(i+.5)*step,v=get(r,k);
   if(!v.known)svg+='<text x="'+x+'" y="132" text-anchor="middle" fill="currentColor">—</text>';
   else svg+='<rect x="'+(x-15)+'" y="'+y(v.total)+'" width="30" height="'+(h*v.total/max)+'" fill="'+color+'"><title>'+esc(r.key+' · '+label+' '+v.total+' · '+v.known+'/'+r.matches+' นัด')+'</title></rect><text x="'+x+'" y="'+(y(v.total)-5)+'" font-size="11" text-anchor="middle" fill="currentColor">'+v.total+'</text>';
   svg+='<text x="'+x+'" y="163" text-anchor="middle" font-size="10" fill="currentColor">'+esc(r.key)+'</text><text x="'+x+'" y="179" text-anchor="middle" font-size="10" fill="currentColor">'+v.known+'/'+r.matches+'</text>';
  });
  return heading+'<div style="overflow-x:auto">'+svg+'</svg></div></details>';
 }).join('');
 const table='<details><summary>ตารางทุกช่วง '+m.periods.length+' '+labelScope+'</summary><div class="scroll"><table><thead><tr>'+[labelScope,'มีชื่อ',...metrics.map(x=>x[1])].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+m.periods.map(r=>'<tr><td>'+esc(r.key)+'</td><td>'+r.matches+'</td>'+metrics.map(([k])=>{const v=get(r,k);return '<td>'+(v.known?v.total:'—')+' ('+v.known+'/'+r.matches+')</td>'}).join('')+'</tr>').join('')+'</tbody></table></div></details>';
 return head+'<p>ตามตัวกรองประวัติทั้งหมดก่อนแบ่งหน้า · '+m.total+' นัดที่พบชื่อ · กราฟล่าสุด '+rs.length+' '+labelScope+'ที่พบข้อมูล · วันที่ไม่ถูกต้อง '+m.undated+' นัด · ใต้กราฟคือจำนวนที่มีค่าจริง / นัดที่พบชื่อ · ไม่เติมช่วงว่างหรือค่าที่หายเป็น 0 · ลงสนามจาก played ที่ระบุเท่านั้น</p>'+charts+table+footballPlayerCalendarPer90Html(m,esc);
}
function footballPlayerMonthlyHtml(rows,esc){return footballPlayerCalendarHtml(rows,esc,'month')}
function footballPlayerAllCalendarHtml(rows,esc){
 return footballPlayerMonthlyHtml(rows,esc)+['day','week','year'].map(scope=>'<details><summary>'+({day:'สถิติรายวัน',week:'สถิติรายสัปดาห์ ISO',year:'สถิติรายปีปฏิทิน'})[scope]+'</summary>'+footballPlayerCalendarHtml(rows,esc,scope)+'</details>').join('');
}
// Use a metric-specific paired sample: no imputed minutes or events.
function footballPlayerPer90(rows){
 const metrics={};
 for(const [key] of FOOTBALL_PLAYER_METRICS.filter(([k])=>k!=='minutesPlayed')){
  let known=0,minutes=0,events=0;
  for(const r of rows){
   const s=r.stats||{},m=s.minutesPlayed,v=s[key];
   if(s.played===false||!Number.isSafeInteger(m)||m<=0||!Number.isSafeInteger(v)||v<0)continue;
   known++;minutes+=m;events+=v;
  }
  metrics[key]={known,minutes,events,rate:minutes>0?90*events/minutes:null};
 }
 return {matches:rows.length,metrics};
}
function footballPlayerRecentRows(rows){
 return rows.filter(r=>typeof r.start==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(r.start)&&Number.isFinite(Date.parse(r.start))).slice().sort((a,b)=>Date.parse(b.start)-Date.parse(a.start)||String(a.id??'').localeCompare(String(b.id??'')));
}
function footballPlayerRecentHtml(rows,esc){
 const ordered=footballPlayerRecentRows(rows),recent=ordered.slice(0,25).reverse(),head='<h4>ผลงานรายนัดและสถิติต่อ 90 นาที · ตามตัวกรอง</h4>';
 if(!rows.length)return head+'<p>ไม่พบแมตช์ตามตัวกรอง</p>';
 const scopes=[['ทั้งหมด',rows],...[5,10,15,20,25].map(n=>[n+' นัดล่าสุด',ordered.slice(0,n)])],metrics=FOOTBALL_PLAYER_METRICS.filter(([k])=>k!=='minutesPlayed');
 const table='<div class="scroll"><table><thead><tr>'+['ช่วง','มีชื่อ',...metrics.map(x=>x[1]+' / 90 นาที')].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+scopes.map(([label,rs])=>{
  const m=footballPlayerPer90(rs);
  return '<tr><td>'+esc(label)+'</td><td>'+rs.length+'</td>'+metrics.map(([k])=>{const v=m.metrics[k];return '<td>'+(v.rate===null?'—':v.rate.toFixed(2))+' <small>('+v.known+'/'+rs.length+' นัด · '+v.minutes+' นาที)</small></td>'}).join('')+'</tr>';
 }).join('')+'</tbody></table></div>';
 const rateGraphs=metrics.map(([k,label])=>{
  const series=scopes.map(([name,rs])=>({name,...footballPlayerPer90(rs).metrics[k]})),max=Math.max(1,...series.map(v=>v.rate??0));
  return '<details><summary>'+esc(label)+' / 90 นาที</summary>'+series.map(v=>'<div style="margin:8px 0"><div>'+esc(v.name)+' · '+(v.rate===null?'—':v.rate.toFixed(2))+' · '+v.known+' นัด / '+v.minutes+' นาที</div>'+(v.rate===null?'':'<svg role="img" aria-label="'+esc(label+' / 90 นาที '+v.name)+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="width:100%;height:10px"><rect width="300" height="10" fill="currentColor" opacity=".1"/><rect width="'+300*v.rate/max+'" height="10" fill="#1767c5"/></svg>')+'</div>').join('')+'</details>';
 }).join('');
 const charts=FOOTBALL_PLAYER_METRICS.map(([k,label],idx)=>{
  const val=r=>Number.isSafeInteger(r.stats?.[k])&&r.stats[k]>=0?r.stats[k]:null;
  const heading='<details'+(k==='minutesPlayed'?' open':'')+'><summary>'+esc(label)+' รายแมตช์</summary>';
  if(!recent.some(r=>val(r)!==null))return heading+'<p>ไม่มีข้อมูลที่ใช้สร้างกราฟ</p></details>';
  const w=Math.max(320,recent.length*78+44),left=37,top=28,h=110,step=(w-left-10)/recent.length,max=Math.max(1,...recent.map(r=>val(r)??0)),y=v=>top+h-h*v/max,color=['#9467bd','#1767c5','#238662','#b98219','#c53030'][idx];
  let svg='<svg role="img" aria-label="'+esc(label+' รายแมตช์')+'" viewBox="0 0 '+w+' 185" style="width:100%;min-width:'+w+'px;height:auto">';
  for(const t of [...new Set([0,Math.round(max/2),max])])svg+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(t)+'" y2="'+y(t)+'" stroke="currentColor" opacity=".15"/><text x="32" y="'+(y(t)+4)+'" font-size="10" text-anchor="end" fill="currentColor">'+t+'</text>';
  recent.forEach((r,i)=>{const x=left+(i+.5)*step,v=val(r);if(v===null)svg+='<text x="'+x+'" y="130" text-anchor="middle" fill="currentColor">—</text>';else svg+='<rect x="'+(x-14)+'" y="'+y(v)+'" width="28" height="'+(h*v/max)+'" fill="'+color+'"><title>'+esc(r.date+' · '+r.opponent+' · '+label+' '+v)+'</title></rect><text x="'+x+'" y="'+(y(v)-5)+'" text-anchor="middle" font-size="11" fill="currentColor">'+v+'</text>';svg+='<text x="'+x+'" y="156" text-anchor="middle" font-size="10" fill="currentColor">'+esc(r.date??'—')+'</text><text x="'+x+'" y="171" text-anchor="middle" font-size="9" fill="currentColor">'+esc(String(r.opponent??'').slice(0,11))+'</text>'});
  return heading+'<div style="overflow-x:auto">'+svg+'</svg></div></details>';
 }).join('');
 return head+'<p>อัตราต่อ 90 นาที = 90 × ผลรวมเหตุการณ์ / ผลรวมนาที เฉพาะแมตช์ที่มีทั้งสองค่าและนาทีมากกว่า 0 ไม่ใช้แมตช์ที่ระบุว่าไม่ได้ลงสนาม · ตัวหารแยกแต่ละสถิติ · ไม่ใช่ค่าเฉลี่ยอัตรารายนัด · ตัวอย่างน้อยอาจผันผวน</p>'+rateGraphs+table+'<p>กราฟรายนัดล่าสุด '+recent.length+' นัด · ไม่รวม '+(rows.length-ordered.length)+' นัดที่ไม่มีเวลาเริ่มแบบระบุเขตเวลาในช่วงย้อนหลัง · — ไม่มีข้อมูล ไม่ใช่ 0</p>'+charts;
}
// Compare explicitly selected roster contexts; never combine clubs by player name.
function footballPlayerComparison(a,b,matches,filters={}){
 const from=filters.from||'',to=filters.to||'';
 const valid=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)&&Number.isFinite(Date.parse(d+'T00:00:00Z'))&&new Date(Date.parse(d+'T00:00:00Z')).toISOString().slice(0,10)===d;
 if((from&&!valid(from))||(to&&!valid(to))||(from&&to&&from>to))return {error:'ช่วงวันที่ไม่ถูกต้อง'};
 if(!a||!b)return {error:'เลือกนักฟุตบอล A และ B'};
 if(String(a.id)===String(b.id))return {error:'เลือกนักฟุตบอลคนละรหัส ESPN'};
 const side=p=>{
  const h=footballPlayerMatchHistory(p,matches);
  const rows=h.rows.filter(r=>valid(r.date)&&(!from||r.date>=from)&&(!to||r.date<=to));
  return {profile:p,rows,performance:footballPlayerPerformance(rows),per90:footballPlayerPer90(rows),undated:h.rows.filter(r=>!valid(r.date)).length};
 };
 return {a:side(a),b:side(b),from,to};
}
function footballPlayerComparisonHtml(m,esc){
 if(m.error)return '<p>'+esc(m.error)+'</p>';
 const sides=[m.a,m.b],metrics=[['appearances','ลงสนาม'],...FOOTBALL_PLAYER_METRICS],rateMetrics=FOOTBALL_PLAYER_METRICS.filter(([k])=>k!=='minutesPlayed');
 const val=(s,k,rate)=>rate?s.per90.metrics[k]:k==='appearances'?s.performance.appearances:s.performance.metrics[k];
 const group=(keys,rate)=>keys.map(([k,label])=>{
  const vs=sides.map(s=>val(s,k,rate)),values=vs.map(v=>rate?v.rate:v.total),max=Math.max(1,...values.filter(v=>v!==null)),name=label+(rate?' / 90 นาที':'');
  return '<section style="margin:12px 0"><h5>'+esc(name)+'</h5>'+sides.map((s,i)=>{
   const v=vs[i],value=values[i],n=s.rows.length,label=(i?'B':'A')+' · '+s.profile.name;
   return '<div style="margin:8px 0"><div>'+esc(label)+' · '+(value===null?'—':rate?value.toFixed(2):value)+' <small>('+v.known+'/'+n+' นัด'+(rate?' · '+v.minutes+' นาที':'')+')</small></div>'+(value===null?'':'<svg role="img" aria-label="'+esc(name+' '+label)+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="width:100%;height:10px"><rect width="300" height="10" fill="currentColor" opacity=".12"/><rect width="'+300*value/max+'" height="10" fill="'+(i?'#c53030':'#1767c5')+'"/></svg>')+'</div>';
  }).join('')+'</section>';
 }).join('');
 const cells=(s,k,rate)=>{const v=val(s,k,rate),x=rate?v.rate:v.total;return (x===null?'—':rate?x.toFixed(2):x)+' ('+v.known+'/'+s.rows.length+' นัด'+(rate?' · '+v.minutes+' นาที':'')+')'};
 const table='<div class="scroll"><table><thead><tr><th>สถิติ</th><th>A · '+esc(m.a.profile.name)+'</th><th>B · '+esc(m.b.profile.name)+'</th></tr></thead><tbody>'+[...metrics.map(([k,l])=>[k,l,false]),...rateMetrics.map(([k,l])=>[k,l+' / 90 นาที',true])].map(([k,l,rate])=>'<tr><td>'+esc(l)+'</td>'+sides.map(s=>'<td>'+cells(s,k,rate)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 return '<p>ช่วงวันที่ '+esc(m.from||'ไม่จำกัดต้นช่วง')+' ถึง '+esc(m.to||'ไม่จำกัดปลายช่วง')+' · เฉพาะสโมสรและลีกที่เลือก · ไม่ใช่ยอดเต็มอาชีพหรือเต็มฤดูกาล</p>'+sides.map((s,i)=>'<p>'+ (i?'B':'A')+' · '+esc(s.profile.name)+' · '+esc(s.profile.club)+' · '+esc(s.profile.feed)+' · พบชื่อ '+s.rows.length+' นัด · ไม่รวมวันที่ผิด '+s.undated+' นัด</p>').join('')+'<p>น้ำเงิน = A · แดง = B · — ไม่มีข้อมูล ไม่ใช่ 0 · ตัวหารต่อ 90 นาทีแยกตามตัวชี้วัด · จำนวนแมตช์และคุณภาพลีกอาจต่างกัน ไม่ใช่การจัดอันดับความสามารถ</p>'+group(metrics,false)+group(rateMetrics,true)+table;
}
function footballMountPlayerComparison(root,directory,matches,esc){
 if(!root?.querySelector)return;
 const get=k=>root.querySelector('[data-player-compare-'+k+']'),qa=get('qa'),qb=get('qb'),a=get('a'),b=get('b'),from=get('from'),to=get('to'),go=get('go'),out=get('out');
 if(!qa||!qb||!a||!b||!from||!to||!go||!out)return;
 function options(q,select){
  const text=String(q.value||'').trim().toLocaleLowerCase(),prior=select.value;
  const found=[];let total=0;
  if(text)directory.forEach((p,i)=>{if([p.name,p.id,p.club,p.feed].some(v=>String(v??'').toLocaleLowerCase().includes(text))){total++;if(found.length<100)found.push(i)}});
  select.innerHTML='<option value="">'+(text?'พบ '+total+' รายการ · เลือกจาก 100 รายการแรก':'พิมพ์ชื่อหรือรหัสเพื่อค้นหา')+'</option>'+found.map(i=>{const p=directory[i];return '<option value="'+i+'">'+esc(p.name+' · '+p.club+' · '+p.feed+' · '+p.id)+'</option>'}).join('');
  select.value=found.some(i=>String(i)===prior)?prior:'';
 }
 function invalidate(){out.innerHTML='<p>เลือกนักฟุตบอล A และ B แล้วกดเปรียบเทียบ</p>'}
 qa.oninput=()=>{options(qa,a);invalidate()};qb.oninput=()=>{options(qb,b);invalidate()};
 a.onchange=b.onchange=from.onchange=to.onchange=invalidate;
 const selected=el=>/^\d+$/.test(el.value)?directory[Number(el.value)]:null;
 go.onclick=()=>{out.innerHTML=footballPlayerComparisonHtml(footballPlayerComparison(selected(a),selected(b),matches,{from:from.value,to:to.value}),esc)};
 options(qa,a);options(qb,b);invalidate();
}
function footballMountPlayerHistory(root,history,esc){
 if(!history?.rows.length||!root?.querySelector)return;
 const q=root.querySelector('[data-player-history-query]'),season=root.querySelector('[data-player-history-season]'),role=root.querySelector('[data-player-history-role]'),prev=root.querySelector('[data-player-history-prev]'),next=root.querySelector('[data-player-history-next]'),body=root.querySelector('[data-player-history-results]');
 if(!q||!season||!role||!prev||!next||!body)return;
 let page=0;
 function draw(reset=false){
  if(reset)page=0;
  const rows=footballPlayerHistoryFilter(history.rows,{query:q.value,season:season.value,role:role.value}),p=footballPlayerHistoryPage(rows,page);
  page=p.index;prev.disabled=page===0;next.disabled=page+1>=p.pages;body.innerHTML=footballPlayerAllCalendarHtml(rows,esc)+footballPlayerRecentHtml(rows,esc)+footballPlayerMatchTable(rows,esc,page);
 }
 q.oninput=season.onchange=role.onchange=()=>draw(true);prev.onclick=()=>{page--;draw()};next.onclick=()=>{page++;draw()};draw();
}
function footballPlayerHistoryHtml(history,esc){
 const head='<h4>ประวัติรายชื่อผู้เล่นรายแมตช์และฤดูกาล</h4>';
 if(!history)return head+'<p>ยังไม่มีข้อมูลรายบุคคลที่ยืนยันได้</p>';
 const note='<p>เฉพาะสโมสรและลีกต้นทางที่เลือก · แมตช์จบที่มีคีย์ฤดูกาล '+history.eligibleMatches+' นัด · พบรายชื่อทีมที่ตรวจสอบได้ '+history.lineupMatches+' นัด · ไม่ใช่สถิติการลงสนามทั้งหมด</p>';
 if(!history.rows.length)return head+note+'<p>ยังไม่มีข้อมูลรายบุคคลที่ยืนยันได้ในขอบเขตนี้</p>';
 const table=(headers,rows)=>'<div class="scroll"><table><thead><tr>'+headers.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 return head+note+'<p>มีชื่อ '+history.rows.length+' นัด · ตัวจริงตามต้นทาง '+history.starts+' · สำรอง '+history.bench+' · ไม่ระบุ '+history.unknown+'</p>'+table(['ปีคีย์ฤดูกาล ESPN','มีชื่อ','ตัวจริง','สำรอง','ไม่ระบุ'],history.seasons.map(r=>[r.season,r.listed,r.starts,r.bench,r.unknown].map(esc)))+'<div class="filters"><label>ค้นหาคู่แข่ง / วันที่ / Match ID<input type="search" data-player-history-query></label><label>ฤดูกาล<select data-player-history-season><option value="">ทั้งหมด</option>'+history.seasons.map(r=>'<option value="'+esc(r.season)+'">'+esc(r.season)+'</option>').join('')+'</select></label><label>สถานะ<select data-player-history-role><option value="">ทั้งหมด</option><option value="starter">ตัวจริง</option><option value="bench">สำรอง</option><option value="unknown">ไม่ระบุ</option></select></label><button type="button" data-player-history-prev disabled>ก่อนหน้า</button><button type="button" data-player-history-next'+(history.rows.length<=25?' disabled':'')+'>ถัดไป</button></div><div data-player-history-results>'+footballPlayerAllCalendarHtml(history.rows,esc)+footballPlayerRecentHtml(history.rows,esc)+footballPlayerMatchTable(history.rows,esc)+'</div><p>25 นัดต่อหน้า · ไม่สรุปจำนวนลงสนามจากสถานะสำรอง · ตัวกรองใช้กับรายการแมตช์ กราฟรายวัน สัปดาห์ เดือน ปี รายแมตช์ และต่อ 90 นาที ไม่เปลี่ยนยอดรวมและกราฟฤดูกาล</p>';
}
// Same provider player ID and explicit gender namespace only. These are
// observations of squad membership, not a transfer transaction or contract.
function footballPlayerAffiliations(profile,directory,matches){
 const parts=String(profile?.clubKey??'').split('|');
 if(parts.length!==5||parts[0]!=='ESPN'||parts[1]!=='football'||!parts[2]||!/^[1-9]\d*$/.test(String(profile?.id)))return [];
 const prefix='ESPN|football|'+parts[2]+'||',seen=new Set(),out=[];
 for(const p of [profile,...(directory||[])]){
  if(p?.id!==profile.id||!String(p.clubKey).startsWith(prefix)||!/^[1-9]\d*$/.test(String(p.clubKey).slice(prefix.length))||!/^soccer\/[a-zA-Z0-9._-]+$/.test(String(p.feed)))continue;
  const key=JSON.stringify([p.clubKey,p.feed]);
  if(seen.has(key))continue;
  seen.add(key);
  const h=footballPlayerMatchHistory(p,matches);
  const dates=h.rows.map(r=>r.date).filter(d=>/^\d{4}-\d{2}-\d{2}$/.test(String(d))).sort();
  out.push({club:p.club,clubKey:p.clubKey,feed:p.feed,checkedAt:p.checkedAt,listed:h.rows.length,first:dates[0]||null,last:dates.at(-1)||null});
 }
 return out.sort((a,b)=>String(b.last||'').localeCompare(String(a.last||''))||String(b.checkedAt||'').localeCompare(String(a.checkedAt||''))||String(a.club).localeCompare(String(b.club)));
}
function footballPlayerAffiliationsHtml(rows,esc){
 return '<h4>สังกัดที่พบจากหลักฐานรายชื่อ</h4><p>ค้นหาจากรหัสนักฟุตบอล ESPN และกลุ่มเพศเดียวกัน เฉพาะชุดรายชื่อที่ยังเก็บไว้ · ไม่ใช่ประวัติการย้ายทีม วันที่เซ็นสัญญา หรือมูลค่าซื้อขาย</p>'+(rows.length?'<div class="scroll"><table><thead><tr>'+['สโมสร','ลีกต้นทาง','ตรวจรายชื่อ','แมตช์ที่พบชื่อ','พบครั้งแรกในคลัง','พบล่าสุดในคลัง'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+[r.club,r.feed,r.checkedAt,r.listed,r.first,r.last].map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p>ยังไม่มีหลักฐานสังกัดเพิ่มเติมที่ยืนยันได้</p>');
}
function footballMetadataCoverage(matches){
 const rows=(matches||[]).filter(r=>footballConfirmedResult(r)),counts={completed:rows.length,espn:0,metadata:0,venue:0,events:0,lineup:0,bothLineups:0,playerStats:0};
 for(const r of rows){
  if(r.provider!=='ESPN')continue;
  counts.espn++;
  const m=r.matchMetadata;
  if(!m||m.provider!=='ESPN'||r.id!=='espn-football-'+m.eventId||m.start!==r.start||m.homeAwayVerified!==true||!Array.isArray(m.teamIds)||m.teamIds.length!==2||m.teamIds[0]!==String(r.aId)||m.teamIds[1]!==String(r.bId)||m.teamIds[0]===m.teamIds[1])continue;
  counts.metadata++;
  if(typeof m.venue?.name==='string'&&m.venue.name.trim())counts.venue++;
  if(Array.isArray(m.events)&&m.events.some(e=>e&&m.teamIds.includes(e.teamId)&&typeof e.clock==='string'&&e.clock.trim()&&typeof e.type==='string'&&e.type.trim()))counts.events++;
  const groups=m.teamIds.map(id=>{const gs=Array.isArray(m.lineups)?m.lineups.filter(g=>g?.teamId===id&&Array.isArray(g.players)):[];if(gs.length!==1||!gs[0].players.length)return null;const ps=gs[0].players;return ps.every(p=>p&&/^[1-9]\d*$/.test(String(p.id))&&typeof p.name==='string'&&p.name.trim())&&new Set(ps.map(p=>String(p.id))).size===ps.length?ps:null});
  if(groups[0]&&groups[1]&&groups[0].some(p=>groups[1].some(q=>String(q.id)===String(p.id))))continue;
  if(groups.some(Boolean))counts.lineup++;
  if(groups.every(Boolean))counts.bothLineups++;
  if(groups.some(ps=>ps?.some(p=>Object.keys(footballExplicitPlayerStats(p)).length)))counts.playerStats++;
 }
 return counts;
}
function footballMetadataCoverageHtml(c,esc){
 const rate=n=>c.espn?(100*n/c.espn).toFixed(2)+'%':'—';
 return '<h3>ความครอบคลุมข้อมูลรายละเอียดฟุตบอลในคลัง</h3><p>ผลจบยืนยันทุกแหล่ง '+c.completed+' นัด · ESPN '+c.espn+' นัด · เปอร์เซ็นต์ด้านล่างใช้ ESPN เป็นฐาน ไม่ใช่ความครอบคลุมฟุตบอลทั่วโลก</p><div class="scroll"><table><thead><tr><th>ข้อมูล</th><th>พบ (นัด)</th><th>% ของ ESPN</th></tr></thead><tbody>'+[['Metadata',c.metadata],['สนาม',c.venue],['เหตุการณ์',c.events],['รายชื่ออย่างน้อยหนึ่งทีม',c.lineup],['รายชื่อทั้งสองทีม',c.bothLineups],['สถิติผู้เล่นอย่างน้อยหนึ่งค่า',c.playerStats]].map(([label,n])=>'<tr><td>'+esc(label)+'</td><td>'+n+'</td><td>'+rate(n)+'</td></tr>').join('')+'</tbody></table></div>';
}
function footballMarketRecord(p,market){
 const gender=/^ESPN\|football\|(men|women)\|\|[1-9]\d*$/.exec(String(p?.clubKey))?.[1];
 if(!gender||!/^[1-9]\d*$/.test(String(p?.id))||market?.schema!==1)return null;
 return market.players?.['ESPN|football|'+gender+'||'+p.id]||null;
}
const FOOTBALL_TRANSFER_HEADERS=['วันที่ย้าย','Player ID','ชื่อผู้เล่น','เพศ','สโมสรต้นทาง','สโมสรปลายทาง','ประเภท','ค่าตัว','สกุลเงิน','ข้อความต้นทาง','Provider','แหล่งข้อมูล','เวลาตรวจ'];
function footballTransferRows(market,directory){
 if(market?.schema!==1)return [];
 const names=new Map();
 for(const p of directory||[]){
  const gender=/^ESPN\|football\|(men|women)\|\|[1-9]\d*$/.exec(String(p.clubKey))?.[1];
  if(!gender||!/^[1-9]\d*$/.test(String(p.id))||typeof p.name!=='string'||!p.name.trim())continue;
  const k='ESPN|football|'+gender+'||'+p.id;
  if(!names.has(k))names.set(k,new Set());
  names.get(k).add(p.name.trim());
 }
 const rows=[],seen=new Set();
 for(const [key,record] of Object.entries(market.players||{})){
  const match=/^ESPN\|football\|(men|women)\|\|([1-9]\d*)$/.exec(key);
  if(!match||!Array.isArray(record?.transfers))continue;
  for(const tr of record.transfers){
   if(!tr||!/^\d{4}-\d{2}-\d{2}$/.test(String(tr.date))||!tr.from?.name||!tr.to?.name||typeof tr.provider!=='string'||!tr.provider.trim()||typeof tr.checkedAt!=='string'||!tr.source)continue;
   const fee=tr.fee||{},kind=['fee','free','loan','unknown'].includes(fee.kind)?fee.kind:'unknown',amount=kind==='free'&&fee.amount===0?0:kind==='fee'&&Number.isSafeInteger(fee.amount)&&fee.amount>0?fee.amount:null,currency=amount!==null&&/^[A-Z]{3}$/.test(String(fee.currency))?fee.currency:null;
   const signature=JSON.stringify([key,tr.date,tr.from.id,tr.to.id,tr.from.name,tr.to.name,kind,amount,currency,fee.raw,tr.provider,tr.source]);
   if(seen.has(signature))continue;seen.add(signature);
   const ns=names.get(key);
   rows.push({key,id:match[2],gender:match[1],name:ns?.size===1?[...ns][0]:null,date:tr.date,from:tr.from.name,to:tr.to.name,kind,amount,currency,raw:fee.raw??null,provider:tr.provider,source:tr.source,checkedAt:tr.checkedAt});
  }
 }
 return rows.sort((a,b)=>b.date.localeCompare(a.date)||a.key.localeCompare(b.key));
}
function footballTransferFilter(rows,f={}){
 const q=String(f.query??'').trim().toLocaleLowerCase(),club=String(f.club??'').trim().toLocaleLowerCase(),from=f.from||'',to=f.to||'',currency=f.currency||'',min=f.min==null||f.min===''?null:Number(f.min),max=f.max==null||f.max===''?null:Number(f.max);
 if((from&&to&&from>to)||(min!==null&&(!Number.isFinite(min)||min<0))||(max!==null&&(!Number.isFinite(max)||max<0))||(min!==null&&max!==null&&min>max)||((min!==null||max!==null)&&!/^[A-Z]{3}$/.test(currency)))return {rows:[],invalid:true};
 return {invalid:false,rows:rows.filter(r=>(!from||r.date>=from)&&(!to||r.date<=to)&&(!f.gender||r.gender===f.gender)&&(!f.kind||r.kind===f.kind)&&(!currency||r.currency===currency)&&(!q||[r.name,r.id].some(x=>String(x??'').toLocaleLowerCase().includes(q)))&&(!club||[r.from,r.to].some(x=>String(x??'').toLocaleLowerCase().includes(club)))&&(min===null||r.amount!==null&&r.amount>=min)&&(max===null||r.amount!==null&&r.amount<=max))};
}
function footballTransferCells(r){return [r.date,r.id,r.name,r.gender,r.from,r.to,r.kind,r.amount,r.currency,r.raw,r.provider,r.source,r.checkedAt]}
function footballTransferExportRows(rows){return [FOOTBALL_TRANSFER_HEADERS,...rows.map(footballTransferCells)]}
function footballTransferCSV(rows){return '\uFEFF'+footballTransferExportRows(rows).map(row=>row.map(v=>'"'+String(v??'').replace(/^[\s]*[=+@-]/,"'$&").replace(/"/g,'""')+'"').join(',')).join('\r\n')}
function footballTransferTable(rows,esc,page=0){
 const size=50,pages=Math.max(1,Math.ceil(rows.length/size)),index=Math.max(0,Math.min(pages-1,Number.isInteger(page)?page:0));
 return {index,pages,html:'<p>พบ '+rows.length+' รายการหลักฐาน · หน้า '+(index+1)+' / '+pages+'</p>'+(rows.length?'<div class="scroll"><table><thead><tr>'+FOOTBALL_TRANSFER_HEADERS.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.slice(index*size,(index+1)*size).map(r=>'<tr>'+footballTransferCells(r).map(v=>'<td>'+esc(v??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p>ไม่พบข้อมูลซื้อขายที่ยืนยันได้ตามเงื่อนไข</p>')};
}
function footballMarketDay(v){
 if(typeof v!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(v))return false;
 const n=Date.parse(v+'T00:00:00Z');return Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===v;
}
function footballMarketSeries(values){
 const groups=new Map();
 for(const v of values||[]){
  if(!v||!footballMarketDay(v.date)||!Number.isSafeInteger(v.amount)||v.amount<0||!/^[A-Z]{3}$/.test(String(v.currency)))continue;
  if(!groups.has(v.currency))groups.set(v.currency,new Map());
  const days=groups.get(v.currency);
  if(!days.has(v.date))days.set(v.date,new Set());
  days.get(v.date).add(v.amount);
 }
 return [...groups.entries()].sort(([a],[b])=>a.localeCompare(b)).map(([currency,days])=>{
  const points=[...days.entries()].sort(([a],[b])=>a.localeCompare(b)).map(([date,amounts])=>({date,amount:amounts.size===1?[...amounts][0]:null}));
  // Compare the last two dated observations, not the last two non-conflicting
  // observations: a conflicting latest point must not be silently skipped.
  const last=points.at(-1),prior=points.at(-2),change=last?.amount!=null&&prior?.amount!=null?last.amount-prior.amount:null;
  return {currency,points,latest:last,change,percent:change!==null&&prior.amount>0?100*change/prior.amount:null,conflicts:points.filter(p=>p.amount===null).length};
 });
}
function footballMarketChart(values,esc){
 const series=footballMarketSeries(values);
 if(!series.length)return '<p>ยังไม่มีข้อมูลสำหรับกราฟมูลค่าตลาด</p>';
 return '<h4>กราฟมูลค่าตลาดย้อนหลัง แยกสกุลเงิน</h4><p>ใช้วันที่ประเมินจริง ไม่แปลงอัตราแลกเปลี่ยน · วันที่มีมูลค่าขัดแย้งกันจะเว้นช่องกราฟ · เปรียบเทียบสองวันที่ล่าสุดในสกุลเงินเดียวกัน</p>'+series.map(g=>{
  const ps=g.points,valid=ps.filter(p=>p.amount!==null),max=Math.max(1,...valid.map(p=>p.amount)),w=Math.max(360,ps.length*76+60),left=42,h=150,top=34,first=Date.parse(ps[0].date),last=Date.parse(ps.at(-1).date),x=p=>first===last?w/2:left+12+(w-left-30)*(Date.parse(p.date)-first)/(last-first),y=v=>top+h-h*v/max,short=v=>v>=1e9?(v/1e9).toFixed(2)+'B':v>=1e6?(v/1e6).toFixed(2)+'M':v>=1e3?(v/1e3).toFixed(2)+'K':String(v);
  let svg='<svg role="img" aria-label="มูลค่าตลาด '+esc(g.currency)+'" viewBox="0 0 '+w+' 235" style="width:100%;min-width:'+w+'px;height:auto">';
  for(const tick of [...new Set([0,Math.round(max/2),max])])svg+='<line x1="'+left+'" x2="'+(w-8)+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="currentColor" opacity=".18"/><text x="36" y="'+(y(tick)+4)+'" text-anchor="end" font-size="10" fill="currentColor">'+short(tick)+'</text>';
  let prior=null;
  for(const p of ps){
   const px=x(p);
   if(p.amount===null){svg+='<text x="'+px+'" y="'+(top+h/2)+'" text-anchor="middle" fill="currentColor">×</text>';prior=null}
   else{
    const py=y(p.amount);
    if(prior)svg+='<line x1="'+x(prior)+'" y1="'+y(prior.amount)+'" x2="'+px+'" y2="'+py+'" stroke="#1767c5" stroke-width="2"/>';
    svg+='<circle cx="'+px+'" cy="'+py+'" r="4" fill="#1767c5"><title>'+esc(p.date+' · '+p.amount.toLocaleString('en-US')+' '+g.currency)+'</title></circle><text x="'+px+'" y="'+(py-9)+'" font-size="10" text-anchor="middle" fill="currentColor">'+short(p.amount)+'</text>';prior=p;
   }
   svg+='<text x="'+px+'" y="215" font-size="10" text-anchor="middle" fill="currentColor">'+esc(p.date)+'</text>';
  }
  const change=g.change===null?'ยังเปรียบเทียบไม่ได้':(g.change>0?'+':'')+g.change.toLocaleString('en-US')+' '+g.currency+(g.percent===null?' (ฐานเดิมเป็น 0)': ' ('+(g.percent>0?'+':'')+g.percent.toFixed(2)+'%)');
  return '<h5>'+esc(g.currency)+'</h5><p>ล่าสุด '+esc(g.latest.date)+' · '+(g.latest.amount===null?'ข้อมูลขัดแย้ง':esc(g.latest.amount.toLocaleString('en-US')+' '+g.currency))+' · เปลี่ยนแปลง '+esc(change)+' · ขัดแย้ง '+g.conflicts+' วัน</p><div class="scroll" style="overflow-x:auto">'+svg+'</svg></div>';
 }).join('');
}
function footballMarketFreshness(record,now=Date.now()){
 const check=(value,days)=>{
  const n=typeof value==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(value)?Date.parse(value):NaN;
  if(!Number.isFinite(n)||!Number.isFinite(now)||n>now)return {status:'unknown',ageDays:null};
  const ageDays=Math.floor((now-n)/86400000);
  return {status:now-n>days*86400000?'stale':'recent',ageDays};
 };
 const latest=rows=>{const times=(Array.isArray(rows)?rows:[]).map(r=>r?.checkedAt).filter(v=>typeof v==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(v)&&Number.isFinite(Date.parse(v))&&Date.parse(v)<=now).sort((a,b)=>Date.parse(b)-Date.parse(a));return times[0]};
 return {club:check(record?.currentClub?.checkedAt,7),transfers:check(latest(record?.transfers),7),values:check(latest(record?.marketValues),30)};
}
function footballMarketFreshnessHtml(record,esc,now=Date.now()){
 const f=footballMarketFreshness(record,now),labels={recent:'ตรวจในช่วงเกณฑ์',stale:'เกินเกณฑ์ ควรตรวจใหม่',unknown:'ยังไม่ทราบเวลาตรวจ'};
 return '<h4>สถานะการตรวจสอบข้อมูล</h4><p>เกณฑ์แจ้งเตือนที่กำหนด: สโมสรและการซื้อขาย 7 วัน · มูลค่าตลาด 30 วัน · ไม่ใช่การรับรองความครบถ้วนหรือการอัปเดตอัตโนมัติ</p><ul>'+[['สโมสรปัจจุบัน',f.club],['รายการซื้อขาย',f.transfers],['มูลค่าตลาด',f.values]].map(([label,x])=>'<li>'+esc(label)+' · '+esc(labels[x.status])+(x.ageDays===null?'':' · '+x.ageDays+' วันนับจากตรวจ')+'</li>').join('')+'</ul>';
}
function footballPlayerMarketHtml(record,esc){
 const date=footballMarketDay;
 const provenance=r=>esc((r.provider||'ไม่ระบุ')+' · '+(r.checkedAt||'—')+' · '+(r.source||'—'));
 const money=(v,c)=>Number.isSafeInteger(v)&&v>=0?esc(v.toLocaleString('en-US')+' '+(c||'ไม่ระบุสกุลเงิน')):'—';
 const rows=Array.isArray(record?.transfers)?record.transfers.filter(r=>r&&date(r.date)&&r.from?.name&&r.to?.name):[];
 const vals=Array.isArray(record?.marketValues)?record.marketValues.filter(v=>v&&date(v.date)&&Number.isSafeInteger(v.amount)&&v.amount>=0&&typeof v.currency==='string').sort((a,b)=>b.date.localeCompare(a.date)):[];
 const current=record?.currentClub,series=footballMarketSeries(vals);
 const table=(head,body)=>'<div class="scroll"><table><thead><tr>'+head.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+body.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 return '<h4>สโมสรปัจจุบัน (ข้อมูลจากแหล่งที่ระบุโดยตรง)</h4>'+(current?.name&&date(current.asOf)?'<p>'+esc(current.name)+' · ณ '+esc(current.asOf)+' · '+provenance(current)+'</p>':'<p>ยังไม่มีข้อมูลสโมสรปัจจุบันที่ยืนยันโดยตรง ไม่อนุมานจากรายชื่อหรือการย้ายครั้งล่าสุด</p>')+'<h4>มูลค่าตลาดนักฟุตบอล (Market Value)</h4>'+(vals.length?'<p>ข้อมูลประเมินล่าสุดแยกสกุลเงิน: '+series.map(g=>esc(g.currency+' · '+g.latest.date+' · ')+(g.latest.amount===null?'ข้อมูลขัดแย้ง':money(g.latest.amount,g.currency))).join(' | ')+'</p>'+table(['วันที่ประเมิน','มูลค่า','หลักฐาน'],vals.map(v=>[esc(v.date),money(v.amount,v.currency),provenance(v)])):'<p>ยังไม่มีมูลค่าตลาดที่ตรวจสอบได้</p>') +footballMarketChart(vals,esc)+footballMarketFreshnessHtml(record,esc)+'<h4>ประวัติซื้อขาย / ย้ายทีม</h4><p>วันที่ย้ายที่แหล่งระบุเป็นวันที่รายการเดียวกันของทีมขายและทีมซื้อ ไม่ใช่วันที่เซ็นสัญญาหรือชำระเงิน · ค่าซื้อขายต่างจากมูลค่าตลาด</p>'+(rows.length?table(['วันที่ย้าย','ทีมขาย / ต้นทาง','ทีมซื้อ / ปลายทาง','ประเภท / ค่าตัวจากต้นทาง','จำนวนเงิน','หลักฐาน'],rows.map(r=>[esc(r.date),esc(r.from.name),esc(r.to.name),esc(r.fee?.raw||'ไม่ระบุ'),r.fee?.kind==='free'?'0 (ย้ายฟรี)':money(r.fee?.amount,r.fee?.currency),provenance(r)])):'<p>ยังไม่มีรายการซื้อขายที่ผูกกับรหัสนักฟุตบอลนี้ได้</p>');
}
function footballPlayerProfileHtml(p,esc,history=null,affiliations=[],marketRecord=null){
 if(!p)return '<p>คลิกชื่อนักฟุตบอลในรายชื่อผู้เล่นที่ยืนยันได้</p>';
 const fields=[['Player ID',p.id],['สโมสรในชุดข้อมูลรายชื่อ',p.club],['หมายเลขเสื้อ',p.jersey],['ตำแหน่ง',p.position],['วันเกิด',p.dateOfBirth],['สัญชาติ',p.nationality],['ส่วนสูง',p.height],['น้ำหนัก',p.weight],['ลีกต้นทาง',p.feed],['เวลาตรวจข้อมูล',p.checkedAt]];
 return '<h4>'+esc(p.name)+'</h4><dl>'+fields.map(([k,v])=>'<dt>'+esc(k)+'</dt><dd>'+esc(v==null||v===''?'ไม่มีข้อมูล':v)+'</dd>').join('')+'</dl><p>ข้อมูลจากชุดรายชื่อผู้เล่น ไม่ยืนยันการลงสนามหรือสังกัดย้อนหลัง</p>'+footballPlayerHistoryHtml(history,esc)+footballPlayerPerformanceHtml(history?.rows||[],esc)+footballPlayerSeasonChart(history?.rows||[],esc)+footballPlayerAffiliationsHtml(affiliations,esc)+footballPlayerMarketHtml(marketRecord,esc);
}
// Explicit native league-season keys; do not infer a season from a date.
function footballClubSeasonHistory(matches,key,now=Date.now()){
 if(!/^ESPN\|football\|[^|]*\|\|[1-9]\d*$/.test(key||''))return [];
 const tid=key.split('|').at(-1),ids=new Map(),pairs=new Map(),aliases=new Map(),out=new Map();
 const stamp=r=>typeof r.start==='string'&&/(?:Z|[+-]\d\d:\d\d)$/.test(r.start)?Date.parse(r.start):NaN;
 const pairKey=r=>Number.isFinite(stamp(r))&&footballKnownTeamKey(r.aKey)&&footballKnownTeamKey(r.bKey)&&r.aKey!==r.bKey?JSON.stringify([stamp(r),...[r.aKey,r.bKey].sort()]):null;
 const aliasIds=r=>new Set([r.id,...(Array.isArray(r.aliasIds)?r.aliasIds.filter(x=>typeof x==='string'&&x.trim()):[])]);
 for(const r of matches){if(!r||typeof r.id!=='string')continue;ids.set(r.id,(ids.get(r.id)||0)+1);const p=pairKey(r);if(p)pairs.set(p,(pairs.get(p)||0)+1);for(const a of aliasIds(r))aliases.set(a,(aliases.get(a)||0)+1)}
 for(const r of matches){
  if(!r||ids.get(r.id)!==1||!footballConfirmedResult(r)||!footballValidScore(r)||r.provider!=='ESPN'||r.supplemental||r.kickoffConfirmed===false||r.gender&&!['men','women','mixed'].includes(r.gender)||!/^espn-football-[1-9]\d*$/.test(r.id))continue;
  const p=pairKey(r),t=stamp(r);if(!p||pairs.get(p)!==1||!Number.isFinite(t)||t>=now||[...aliasIds(r)].some(a=>aliases.get(a)!==1))continue;
  if(!/^\d{4}-\d{2}-\d{2}$/.test(r.date)||new Date(t+7*3600000).toISOString().slice(0,10)!==r.date)continue;
  const side=r.aKey===key?0:r.bKey===key?1:-1;if(side<0||String(side?r.bId:r.aId)!==tid||!['aId','bId'].every(k=>/^[1-9]\d*$/.test(String(r[k])))||String(r.aId)===String(r.bId))continue;
  const keys=[...new Set(Array.isArray(r.tableKeys)?r.tableKeys:[])];if(keys.length!==1||typeof keys[0]!=='string')continue;
  const m=/^ESPN\|(soccer\/[a-z0-9._-]+)\|(\d{4})$/.exec(keys[0]);if(!m||m[1]==='soccer/all'||![Number(r.date.slice(0,4)),Number(r.date.slice(0,4))-1].includes(Number(m[2])))continue;
  const [a,b]=r.score.map(Number),expected=a===b?'draw':a>b?1:2;if(r.winner!==expected)continue;
  const group=JSON.stringify([m[1],m[2],r.gender||'unknown']);if(!out.has(group))out.set(group,{feed:m[1],season:m[2],gender:r.gender||'unknown',overall:{played:0,w:0,d:0,l:0,gf:0,ga:0},home:{played:0,w:0,d:0,l:0,gf:0,ga:0},away:{played:0,w:0,d:0,l:0,gf:0,ga:0},neutral:{played:0,w:0,d:0,l:0,gf:0,ga:0},unknown:{played:0,w:0,d:0,l:0,gf:0,ga:0}});
  const row=out.get(group),gf=side?b:a,ga=side?a:b,result=gf>ga?'w':gf<ga?'l':'d';
  for(const v of ['overall',footballVerifiedVenue(r,key)]){const x=row[v];x.played++;x[result]++;x.gf+=gf;x.ga+=ga}
 }
 return [...out.values()].sort((a,b)=>b.season.localeCompare(a.season)||a.feed.localeCompare(b.feed)||a.gender.localeCompare(b.gender));
}
function footballClubSeasonHistoryHtml(rows,esc){
 if(!rows.length)return '<h4>สถิติย้อนหลังแยกฤดูกาล</h4><p>ยังไม่พบผลที่ผูกกับรหัสทีมและฤดูกาลต้นทางได้</p>';
 return '<h4>สถิติย้อนหลังแยกฤดูกาล</h4><p>ทุกลีกที่พบในคลังจาก ESPN · ไม่ใช่ตารางคะแนนทางการหรือข้อมูลครบฤดูกาล · เหย้า/เยือนเฉพาะสนามที่ยืนยัน · ไม่รวมผลขัดแย้ง</p><div class="scroll"><table><thead><tr>'+['ลีกต้นทาง','ฤดูกาล','ประเภท','สนาม','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','ผลต่าง'].map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.flatMap(r=>['overall','home','away','neutral','unknown'].map(v=>{const x=r[v];return '<tr>'+[r.feed,r.season,r.gender,({overall:'ทั้งหมด',home:'เหย้า',away:'เยือน',neutral:'สนามกลาง',unknown:'ไม่ยืนยัน'})[v],x.played,x.w,x.d,x.l,x.gf,x.ga,x.gf-x.ga].map(y=>'<td>'+esc(y)+'</td>').join('')+'</tr>'})).join('')+'</tbody></table></div>';
}
function footballClubProfileHtml(profile,esc){
 if(!profile)return '<p>เลือกทีมเพื่อดูข้อมูลสโมสร</p>';
 const table=(head,rows)=>'<div class="scroll"><table><thead><tr>'+head.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 const r=profile.roster;
 return '<h4>'+esc(profile.name)+'</h4><p>รหัสทีม: '+esc(profile.key)+'</p><h4>ตารางคะแนนที่พบในลีกนี้ (ทุกชุดที่เก็บไว้)</h4>'+(profile.memberships.length?table(['ลีก','ฤดูกาล','กลุ่ม','อันดับ','คะแนน','แหล่งข้อมูล','เวลาตรวจ'],profile.memberships.map(m=>[m.league,m.season,m.scope,m.rank,m.points,m.provider,m.checkedAt])):'<p>ยังไม่พบตารางคะแนนที่ผูกกับรหัสทีมนี้</p>')+'<h4>รายชื่อผู้เล่นจากต้นทาง</h4>'+(r?'<p>ชุดข้อมูลรายชื่อผู้เล่นล่าสุดที่จับคู่รหัสทีมได้ · '+esc(r.feed)+' · ตรวจ '+esc(r.checkedAt)+' · ไม่ใช่รายชื่อย้อนหลังของฤดูกาลที่เลือก</p>'+table(['Player ID','ชื่อ','เบอร์','ตำแหน่ง','เกิด','สัญชาติ','ส่วนสูง','น้ำหนัก'],r.players.map(p=>[p.id,p.displayName,p.jersey,p.position,p.dateOfBirth,p.nationality,p.displayHeight,p.displayWeight]))+'<p>เลือกนักฟุตบอล: '+r.players.filter(p=>footballPlayerProfile(profile,String(p.id??''))).map(p=>'<button type="button" data-player-id="'+esc(String(p.id))+'">'+esc(p.displayName)+'</button>').join(' ')+'</p>':('<p>'+(profile.unavailable?'โหลดคลังรายชื่อผู้เล่นไม่สำเร็จ':'ยังไม่มีรายชื่อผู้เล่นที่จับคู่รหัสและลีกได้โดยตรง')+'</p>'));
}
function footballLeagueOverview(entry,snapshotIndex=-1,view='overall'){
 const snapshots=entry?.tableSnapshots||[],snapshot=Number.isInteger(snapshotIndex)?snapshots[snapshotIndex]:null;
 const rows=entry?.matchRows||[];
 const bound=!!snapshot&&/^ESPN\|soccer\/[^|]+\|\d{4}$/.test(String(snapshot.key))&&new Set((snapshot.rows||[]).map(r=>r.season).filter(Boolean)).size===1&&(snapshot.rows||[]).every(r=>r.season);
 const selected=snapshot?(bound?rows.filter(r=>(r.tableKeys||[]).includes(snapshot.key)):[]):rows;
 const confirmed=selected.filter(footballConfirmedResult);
 const scored=confirmed.filter(footballValidScore);
 const teams=new Map();for(const r of selected){for(const [key,name] of [[r.aKey,r.a],[r.bKey,r.b]]){if(footballKnownTeamKey(key)&&name)teams.set(key,name)}}
 const dates=selected.map(r=>r.date).filter(d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)).sort();
 const matches=selectFootballMatches(selected).rows;
 const standings=(snapshot?.rows||[]).map(r=>({name:r.name,scope:r.scope,season:r.season,values:r.views?.[view]??(view==='overall'?r:null)}));
 return {snapshot,bound:!!bound,matches,standings,teams:[...teams].sort((a,b)=>a[1].localeCompare(b[1])),from:dates[0]||null,to:dates.at(-1)||null,total:selected.length,confirmed:confirmed.length,scored:scored.length,goals:scored.reduce((n,r)=>n+Number(r.score[0])+Number(r.score[1]),0),draws:confirmed.filter(r=>r.winner==='draw').length,scheduled:selected.filter(r=>r.status==='scheduled').length,unconfirmed:selected.filter(r=>r.status==='unconfirmed'||r.status==='completed'&&!footballConfirmedResult(r)).length};
}
function footballLeagueOverviewHtml(entry,model,esc,page=0,size=100){
 if(!entry)return '<p>เลือกลีกจากทะเบียนด้านบน</p>';
 const keys=['rank','played','wins','draws','losses','for','against','difference','points'];
 const table=(head,rows)=>'<div class="scroll"><table><thead><tr>'+head.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 const title=esc(entry.country)+' · '+esc(entry.name);
 const note=model.snapshot?(model.bound?'เฉพาะแมตช์ที่มีหลักฐานผูกกับคีย์ฤดูกาลต้นทาง':'ตารางต้นทางไม่มีคีย์ฤดูกาลแบบถาวร จึงไม่จับคู่แมตช์ย้อนหลังโดยการคาดเดา'):'รวมรายการที่จัดกลุ่มในคลังทุกช่วงเวลา ไม่ใช่ยอดเต็มฤดูกาล';
 const score=r=>footballConfirmedResult(r)&&footballValidScore(r)?r.score.join(' – '):'ยังไม่ยืนยัน';
 const p=footballLeaguePage(model.matches,page,size);
 const dateRange=model.from?esc(model.from)+' ถึง '+esc(model.to):'ยังไม่มีข้อมูล';
 return '<h3>'+title+'</h3><p>'+esc(note)+'</p><p>ช่วงวันที่ในคลัง: '+dateRange+' · แมตช์ '+model.total+' · ผลยืนยัน '+model.confirmed+' · ยังไม่ยืนยัน '+model.unconfirmed+' · โปรแกรม '+model.scheduled+'</p><p>ประตูเฉลี่ย: '+(model.scored?(model.goals/model.scored).toFixed(2):'—')+' (เฉพาะ '+model.scored+' แมตช์ที่มีสกอร์ยืนยัน) · เสมอ '+model.draws+' / '+model.confirmed+'</p><h4>ตารางคะแนนตามต้นทาง</h4>'+(model.snapshot?'<p>'+esc(model.snapshot.provider)+' · ตรวจ '+esc(model.snapshot.checkedAt)+'</p>'+table(['ทีม','กลุ่ม','ฤดูกาล','อันดับ','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','ผลต่าง','คะแนน'],model.standings.map(r=>[esc(r.name),esc(r.scope),esc(r.season),...keys.map(k=>esc(r.values?.[k]??'—'))])):'<p>เลือกชุดตารางคะแนนตามฤดูกาลและแหล่งข้อมูลด้านบน</p>')+'<h4>ทีมที่มีรหัสยืนยันในคลัง ('+model.teams.length+')</h4><p>'+model.teams.map(x=>esc(x[1])).join(' · ')+'</p><h4>แมตช์ในคลัง ('+model.matches.length+' รายการ)</h4><p>หน้า '+(p.index+1)+' / '+p.pages+' · แสดง '+(p.rows.length?p.index*p.limit+1:0)+'–'+(p.index*p.limit+p.rows.length)+' จาก '+model.matches.length+'</p>'+table(['วัน','ทีม A','ทีม B','สถานะ','สกอร์','รายละเอียด'],p.rows.map(r=>[esc(r.date),esc(r.a),esc(r.b),esc(r.status),esc(score(r)),'<a href="sports-match.html?'+new URLSearchParams({sport:'football',date:r.date,id:r.id})+'">รายละเอียด</a>']));
}
if(typeof module!=='undefined'&&module.exports)module.exports={footballClubLinkTarget,selectFootballMatches,footballLeagueDirectory,footballLeagueCoverage,footballLeagueCoverageHtml,footballDirectoryHtml,footballLeagueOverview,footballLeagueOverviewHtml,footballLeaguePage,footballValidScore,footballVerifiedVenue,footballVenueMetrics,footballVenueHtml,footballGoalBucket,footballGoalEvents,footballGoalTiming,footballGoalTimingHtml,footballVerifiedHalves,footballHalfMetrics,footballHalfGoalChart,footballHalfHtml,footballVerifiedTeamStats,footballTeamStatsModel,footballTeamStatsTrend,footballTeamStatsTrendHtml,footballTeamStatsHtml,footballTeamStatsComparisonHtml,footballPreKickoffRanks,footballRankFormModel,footballRankFormHtml,footballTeamForm,footballTeamFormHtml,footballClubOptions,footballClubProfile,footballClubProfileHtml,footballClubSeasonHistory,footballClubSeasonHistoryHtml,footballPlayerProfile,footballPlayerProfileHtml,footballPlayerDirectory,footballPlayerSearch,footballPlayerDirectoryHtml,footballRosterCoverageHtml,footballFormGoalMetrics,footballScoreDistribution,footballScoreDistributionHtml,footballScoreComparisonHtml,footballFormGoalChart,footballFormResultChart,footballFormCumulative,footballFormCumulativeHtml,footballTeamComparison,footballTeamComparisonHtml,footballTeamH2HCsv,footballPlayerMatchHistory,footballPlayerHistoryHtml,footballExplicitPlayerStats,footballPlayerPerformance,footballPlayerPerformanceHtml,footballPlayerSeasonChart,footballPlayerHistoryFilter,footballPlayerHistoryPage,footballPlayerMatchTable,footballPlayerMonthlyModel,footballPlayerMonthlyHtml,footballPlayerCalendarModel,footballPlayerCalendarHtml,footballPlayerAllCalendarHtml,footballPlayerCalendarPer90Html,footballPlayerPer90,footballPlayerRecentRows,footballPlayerRecentHtml,footballPlayerComparison,footballPlayerComparisonHtml,footballMountPlayerComparison,footballMountPlayerHistory,footballPlayerAffiliations,footballPlayerAffiliationsHtml,footballMetadataCoverage,footballMetadataCoverageHtml,footballMarketRecord,footballPlayerMarketHtml,footballTransferRows,footballTransferFilter,footballTransferExportRows,footballTransferCSV,footballTransferTable,footballMarketSeries,footballMarketChart,footballMarketFreshness,footballMarketFreshnessHtml};
// The existing Site updates JavaScript independently of its native HTML.
if (typeof document !== 'undefined' && document.body?.id!=='football-v13' && !document.getElementById('football-coverage-center')) {
 const coverageScript = document.createElement('script');
 coverageScript.src = '/api/data/football-coverage-center.js';
 document.head.append(coverageScript);
}
if(typeof document!=='undefined'&&document.body?.id!=='football-v13')(async()=>{'use strict';const $=id=>document.getElementById(id),E=s=>String(s??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),opts=(xs,all=true)=>(all?'<option value="">ทั้งหมด</option>':'')+xs.map(x=>'<option>'+E(x)+'</option>').join(''),grid=(h,rows)=>'<table><thead><tr>'+h.map(x=>'<th>'+E(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table>';try{const [hist,tables,rosters,market]=await Promise.all([RallybookHubCore.get('sports-detail/football/history.json.gz').catch(()=>({matches:[],unavailable:true})),RallybookHubCore.get('sports-detail/football/tables.json.gz').catch(()=>({tables:[],unavailable:true})),RallybookHubCore.get('football-rosters.json.gz').catch(()=>({teams:{},unavailable:true})),RallybookHubCore.get('football-player-market.json').catch(()=>null)]);let shown=[],page=0;const all=Array.isArray(hist.matches)?hist.matches:[],header=['วัน','เวลาไทย','ประเทศ','ลีก','A','B','สถานะ','สกอร์','แหล่งข้อมูล','เวลาตรวจ'],vals=r=>[r.date,r.time,r.country,r.competition,r.a,r.b,r.status,footballConfirmedResult(r)&&footballValidScore(r)?r.score.join(' – '):'ยังไม่ยืนยัน',r.source,r.checkedAt];$('coverage').textContent=(hist.unavailable?'คลังแมตช์โหลดไม่สำเร็จ · ':'')+all.length.toLocaleString()+' แมตช์ · '+new Set(all.map(r=>r.competition)).size+' ชื่อรายการในคลัง · '+tables.tables.length+' ตารางลีก/ฤดูกาล · ขอบเขตเฉพาะแหล่งที่เชื่อมต่อ ไม่ใช่ทุกลีกทั่วโลก';$('country').innerHTML=opts([...new Set(all.map(r=>r.country).filter(Boolean))].sort());$('year').innerHTML=opts([...new Set(all.map(r=>r.date).filter(d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)).map(d=>d.slice(0,4)))].sort().reverse());$('teams').innerHTML=[...new Set(all.flatMap(r=>[r.a,r.b]).filter(t=>typeof t==='string'&&t.trim()))].sort().map(t=>'<option value="'+E(t)+'">').join('');const extra=document.createElement('div');extra.className='filters';extra.innerHTML='<label>ตั้งแต่วันที่<input type="date" id="football-from"></label><label>ถึงวันที่<input type="date" id="football-to"></label><label>เพศ / ประเภทที่ต้นทางระบุ<select id="football-gender"></select></label><label>ตำแหน่งทีมที่ค้นหา<select id="football-side"><option value="">A หรือ B</option><option value="a">เฉพาะ A</option><option value="b">เฉพาะ B</option></select></label><label>เรียงเวลา<select id="football-order"><option value="desc">ล่าสุดก่อน</option><option value="asc">เก่าก่อน</option></select></label><button type="button" id="football-reset">ล้างตัวกรอง</button>';document.querySelector('.filters').after(extra);const directory=footballLeagueDirectory(all,tables.tables);const directoryPanel=document.createElement('section');directoryPanel.id='football-league-directory';directoryPanel.innerHTML=footballDirectoryHtml(directory,E);extra.after?extra.after(directoryPanel):document.querySelector('.filters').after(directoryPanel);const leaguePanel=document.getElementById('football-league-center')||document.createElement('section');leaguePanel.id='football-league-center';leaguePanel.innerHTML='<h2>League Center</h2><div class="filters"><label>ลีก<select id="league-center-choice"></select></label><label>ชุดตาราง / ฤดูกาล<select id="league-center-season"></select></label><label>ตาราง<select id="league-center-view"><option value="overall">Overall</option><option value="home">Home</option><option value="away">Away</option></select></label><label>แมตช์ต่อหน้า<select id="league-center-size"><option value="25">25</option><option value="50">50</option><option value="100" selected>100</option></select></label><button type="button" id="league-center-prev">ก่อนหน้า</button><button type="button" id="league-center-next">ถัดไป</button></div><div id="league-center-body"></div><h3>ฟอร์มทีมย้อนหลังในลีกที่เลือก</h3><p>ตามขอบเขตลีกและชุดฤดูกาลด้านบน · A/B เป็นลำดับทีมในคลัง ไม่ใช่เหย้า/เยือนที่ยืนยันแล้ว</p><div class="filters"><label>ทีม<select id="league-form-team"></select></label><label>จำนวนนัด<select id="league-form-limit"><option>5</option><option selected>10</option><option>15</option><option>20</option><option>25</option></select></label><label>ด้านทีม<select id="league-form-side"><option value="all">ทั้งหมด</option><option value="a">A</option><option value="b">B</option><option value="home">เหย้า (ยืนยัน)</option><option value="away">เยือน (ยืนยัน)</option><option value="neutral">สนามกลาง (ยืนยัน)</option><option value="unknown">ยังไม่ยืนยันสนาม</option></select></label></div><div id="league-form-body"></div><h3>Team A vs Team B · เปรียบเทียบทีมในลีกที่เลือก</h3><p>ใช้ทีมที่มีรหัสยืนยันและจำนวนนัดจากตัวเลือกฟอร์มด้านบน · รวมทั้งสองด้าน ไม่ใช่เหย้า/เยือน</p><div class="filters"><label>ทีม B<select id="league-compare-team"></select></label><label>ขอบเขต<select id="league-compare-scope"><option value="league">ลีก / ฤดูกาลที่เลือก</option><option value="archive">ทุกลีกในคลัง (รหัสทีมตรงกัน)</option></select></label><label>ตั้งแต่วันที่<input type="date" id="league-compare-from"></label><label>ถึงวันที่<input type="date" id="league-compare-to"></label><label>H2H<select id="league-compare-limit"><option value="">ตามฟอร์มทีม</option><option>5</option><option>10</option><option>15</option><option>20</option><option>25</option><option value="all">ทั้งหมดในคลัง</option></select></label><label>สนามของแต่ละทีม<select id="league-compare-venue"><option value="all">ทั้งหมด</option><option value="home">เหย้า</option><option value="away">เยือน</option><option value="neutral">สนามกลาง</option><option value="unknown">ไม่ยืนยัน</option></select></label><label>สนาม H2H (มุมมอง A)<select id="league-h2h-venue"><option value="all">ทั้งหมด</option><option value="home">เหย้า</option><option value="away">เยือน</option><option value="neutral">สนามกลาง</option><option value="unknown">ไม่ยืนยัน</option></select></label><button type="button" id="league-compare-export" disabled>CSV H2H</button></div><div id="league-compare-body" aria-live="polite"></div><h3 id="football-club-profile">Club Profile · ข้อมูลสโมสร</h3><p id="football-club-link-status" role="status"></p><div id="league-club-body"></div><h3>Player Profile · ข้อมูลนักฟุตบอล</h3><div id="league-player-body" aria-live="polite"></div><h3>Player Directory · ค้นหานักฟุตบอลข้ามลีก</h3><p>ค้นหาจากชุดรายชื่อที่ยืนยันได้เท่านั้น · รายการผู้เล่นอาจมีมากกว่าหนึ่งชุดรายชื่อ ไม่ใช่จำนวนบุคคลทั่วโลก</p><div class="filters"><label>ชื่อ / รหัส / สโมสร / สัญชาติ<input id="player-directory-query" type="search"></label><label>ลีกต้นทาง<select id="player-directory-feed"></select></label><label>ตำแหน่ง<select id="player-directory-position"></select></label><button type="button" id="player-directory-prev">ก่อนหน้า</button><button type="button" id="player-directory-next">ถัดไป</button></div><div id="player-directory-body"></div><div id="player-directory-profile" aria-live="polite"></div><h3>Player A vs Player B · เปรียบเทียบนักฟุตบอล</h3><div id="player-compare"><div class="filters"><label>ค้นหา A<input type="search" data-player-compare-qa></label><label>เลือก A<select data-player-compare-a></select></label><label>ค้นหา B<input type="search" data-player-compare-qb></label><label>เลือก B<select data-player-compare-b></select></label><label>ตั้งแต่วันที่<input type="date" data-player-compare-from></label><label>ถึงวันที่<input type="date" data-player-compare-to></label><button type="button" data-player-compare-go>เปรียบเทียบ</button></div><div data-player-compare-out aria-live="polite"></div></div><h3>Transfer Market · ตลาดซื้อขายนักฟุตบอล</h3><p>ประเทศและลีกของการย้ายต้องมีหลักฐานจากรายการซื้อขายโดยตรง จึงยังไม่ใช้ลีกปัจจุบันแทน · กรองช่วงค่าตัวต้องเลือกสกุลเงินเดียวกัน · ข้อมูลอาจไม่ครบทุกลีก</p><div class="filters"><label>นักฟุตบอล / ID<input type="search" id="transfer-query"></label><label>สโมสรต้นทางหรือปลายทาง<input type="search" id="transfer-club"></label><label>จากวันที่<input type="date" id="transfer-from"></label><label>ถึงวันที่<input type="date" id="transfer-to"></label><label>เพศ<select id="transfer-gender"><option value="">ทั้งหมด</option><option value="men">ชาย</option><option value="women">หญิง</option></select></label><label>ประเภท<select id="transfer-kind"><option value="">ทั้งหมด</option><option value="fee">มีค่าตัว</option><option value="free">ย้ายฟรี</option><option value="loan">ยืมตัว</option><option value="unknown">ไม่ระบุ</option></select></label><label>สกุลเงิน<select id="transfer-currency"></select></label><label>ค่าตัวต่ำสุด<input type="number" min="0" id="transfer-min"></label><label>ค่าตัวสูงสุด<input type="number" min="0" id="transfer-max"></label><button type="button" id="transfer-reset">ล้างตัวกรอง</button><button type="button" id="transfer-prev">ก่อนหน้า</button><button type="button" id="transfer-next">ถัดไป</button><button type="button" id="transfer-csv">Export CSV</button><button type="button" id="transfer-xlsx">Export Excel</button></div><div id="transfer-body" aria-live="polite"></div>';directoryPanel.after?directoryPanel.after(leaguePanel):document.querySelector('.filters').after(leaguePanel);if(typeof location!=='undefined'&&location.hash==='#football-league-center'&&typeof leaguePanel.scrollIntoView==='function')leaguePanel.scrollIntoView();const lc=$('league-center-choice'),ls=$('league-center-season'),lv=$('league-center-view');lc.innerHTML='<option value="">เลือกลีกรายการ</option>'+directory.map((r,i)=>'<option value="'+i+'">'+E(r.country+' · '+r.name+' · '+FOOTBALL_CATEGORY_LABELS[r.category])+'</option>').join('');function chosen(){return lc.value===''?null:directory[Number(lc.value)]}let leaguePage=0,formModel=null,clubProfile=null,playerId='',playerScope='';const ft=$('league-form-team'),fl=$('league-form-limit'),fs=$('league-form-side'),fc=$('league-compare-team');let comparisonModel=null;function renderComparison(){const teams=footballClubOptions(chosen(),formModel),a=teams.find(x=>x[0]===ft.value),b=teams.find(x=>x[0]===fc.value),scope=$('league-compare-scope').value,limit=$('league-compare-limit').value;comparisonModel=a&&b&&formModel?footballTeamComparison(scope==='archive'?all:formModel.matches,a[0],b[0],Number(fl.value),{from:$('league-compare-from').value,to:$('league-compare-to').value,h2hLimit:limit==='all'?'all':Number(limit),venue:$('league-compare-venue').value,h2hVenue:$('league-h2h-venue').value}):null;$('league-compare-body').innerHTML=footballTeamComparisonHtml(comparisonModel,a?.[1],b?.[1],E);$('league-compare-export').disabled=!comparisonModel?.h2h?.rows.length}fc.onchange=renderComparison;for(const id of ['league-compare-scope','league-compare-from','league-compare-to','league-compare-limit','league-compare-venue','league-h2h-venue'])$(id).onchange=renderComparison;$('league-compare-export').onclick=()=>{if(comparisonModel?.h2h?.rows.length)download(footballTeamH2HCsv(comparisonModel),'text/csv;charset=utf-8','csv','rallybook-football-h2h')};function renderForm(){const key=ft.value;$('league-form-body').innerHTML=footballTeamFormHtml(key&&formModel?footballTeamForm(formModel.matches,key,Number(fl.value),fs.value||'all'):null,E);renderComparison();clubProfile=key&&formModel?footballClubProfile(chosen(),formModel,key,rosters):null;const scope=clubProfile?.roster?JSON.stringify([clubProfile.key,clubProfile.roster.feed,clubProfile.roster.teamId,clubProfile.roster.checkedAt]):'';if(scope!==playerScope)playerId='';playerScope=scope;$('league-club-body').innerHTML=footballClubProfileHtml(clubProfile,E)+(clubProfile?footballClubSeasonHistoryHtml(footballClubSeasonHistory(all,clubProfile.key),E):'');renderPlayer()}function showPlayer(root,p){const history=p?footballPlayerMatchHistory(p,all):null;root.innerHTML=footballPlayerProfileHtml(p,E,history,p?footballPlayerAffiliations(p,footballPlayerDirectory(tables.tables,rosters),all):[],footballMarketRecord(p,market));footballMountPlayerHistory(root,history,E)}function renderPlayer(){showPlayer($('league-player-body'),footballPlayerProfile(clubProfile,playerId))}$('league-club-body').onclick=e=>{const button=e.target?.closest?.('[data-player-id]');if(!button)return;const id=button.dataset.playerId;if(!footballPlayerProfile(clubProfile,id))return;playerId=id;renderPlayer();$('league-player-body').scrollIntoView?.({block:'start'})};ft.onchange=fl.onchange=fs.onchange=renderForm;function renderLeague(){const entry=chosen(),model=footballLeagueOverview(entry,ls.value===''?-1:Number(ls.value),lv.value||'overall'),p=footballLeaguePage(model.matches,leaguePage,Number($('league-center-size').value));leaguePage=p.index;$('league-center-prev').disabled=!p.index;$('league-center-next').disabled=p.index+1>=p.pages;$('league-center-body').innerHTML=footballLeagueOverviewHtml(entry,model,E,p.index,p.limit);const prior=ft.value;formModel=model;const clubTeams=footballClubOptions(entry,model);ft.innerHTML='<option value="">เลือกทีม</option>'+clubTeams.map(([key,name])=>'<option value="'+E(key)+'">'+E(name+' · '+key)+'</option>').join('');ft.value=clubTeams.some(([key])=>key===prior)?prior:'';const priorB=fc.value;fc.innerHTML=ft.innerHTML;fc.value=clubTeams.some(([key])=>key===priorB)?priorB:'';renderForm()}function changeLeague(){const entry=chosen();ls.innerHTML='<option value="">รวมแมตช์ในคลัง</option>'+(entry?.tableSnapshots||[]).map((t,i)=>'<option value="'+i+'">'+E([...new Set((t.rows||[]).map(r=>r.season).filter(Boolean))].join(' / ')+' · '+(t.provider||'')+' · '+(t.checkedAt||''))+'</option>').join('');ls.value='';ft.value='';leaguePage=0;renderLeague()}lc.onchange=changeLeague;ls.onchange=$('league-center-size').onchange=()=>{leaguePage=0;renderLeague()};lv.onchange=renderLeague;$('league-center-prev').onclick=()=>{leaguePage--;renderLeague()};$('league-center-next').onclick=()=>{leaguePage++;renderLeague()};directoryPanel.onclick=e=>{const b=e.target?.closest?.('[data-league-index]');if(!b)return;lc.value=b.dataset.leagueIndex;changeLeague();leaguePanel.scrollIntoView?.({block:'start'})};changeLeague();const deep=footballClubLinkTarget(directory,typeof location==='undefined'?'':location.search);if(deep){const note=$('football-club-link-status');if(deep.error){note.textContent=deep.error+' · กรุณาเลือกลีกและทีมด้วยตนเอง';}else{lc.value=String(deep.leagueIndex);changeLeague();ls.value=String(deep.snapshotIndex);lv.value=deep.view;renderLeague();if([...ft.options].some(o=>o.value===deep.key)){ft.value=deep.key;renderForm();note.textContent='เปิดสโมสรจากตารางคะแนน: '+deep.name+(deep.refreshed?' · ใช้ชุดข้อมูลล่าสุดของฤดูกาลเดิม':'');}else note.textContent='ไม่พบรหัสทีมในตัวเลือกสโมสร';}if(typeof location!=='undefined'&&location.hash==='#football-club-profile')$('football-club-profile').scrollIntoView?.({block:'start'});}const metadataCoverage=footballMetadataCoverage(all),playerDirectory=footballPlayerDirectory(tables.tables,rosters),pq=$('player-directory-query'),pf=$('player-directory-feed'),pp=$('player-directory-position');let dp=0,found=[];pf.innerHTML=opts([...new Set(playerDirectory.map(p=>p.feed).filter(Boolean))].sort());pp.innerHTML=opts([...new Set(playerDirectory.map(p=>p.position).filter(Boolean))].sort());function drawDirectory(reset=false){if(reset){dp=0;$('player-directory-profile').innerHTML=footballPlayerProfileHtml(null,E)}found=footballPlayerSearch(playerDirectory,pq.value,pf.value,pp.value);dp=Math.min(Math.max(0,dp),Math.max(0,Math.ceil(found.length/50)-1));$('player-directory-prev').disabled=dp===0;$('player-directory-next').disabled=(dp+1)*50>=found.length;$('player-directory-body').innerHTML=(rosters.unavailable||tables.unavailable?'<p>ข้อมูลต้นทางบางส่วนโหลดไม่สำเร็จ</p>':'')+footballMetadataCoverageHtml(metadataCoverage,E)+footballRosterCoverageHtml(rosters,E)+footballPlayerDirectoryHtml(found,E,dp)}pq.oninput=pf.onchange=pp.onchange=()=>drawDirectory(true);$('player-directory-prev').onclick=()=>{dp--;drawDirectory()};$('player-directory-next').onclick=()=>{dp++;drawDirectory()};$('player-directory-body').onclick=e=>{const b=e.target?.closest?.('[data-directory-index]');if(!b)return;const p=found[Number(b.dataset.directoryIndex)];if(p){showPlayer($('player-directory-profile'),p);$('player-directory-profile').scrollIntoView?.({block:'start'})}};drawDirectory(true);footballMountPlayerComparison($('player-compare'),playerDirectory,all,E);const transfers=footballTransferRows(market,playerDirectory),transferFields=['query','club','from','to','gender','kind','currency','min','max'];let tp=0,filteredTransfers=[];$('transfer-currency').innerHTML=opts([...new Set(transfers.map(r=>r.currency).filter(Boolean))].sort());function drawTransfers(reset=false){if(reset)tp=0;const filtered=footballTransferFilter(transfers,Object.fromEntries(transferFields.map(k=>[k,$('transfer-'+k).value]))),p=footballTransferTable(filtered.rows,E,tp);tp=p.index;filteredTransfers=filtered.rows;$('transfer-prev').disabled=tp===0;$('transfer-next').disabled=tp+1>=p.pages;$('transfer-csv').disabled=$('transfer-xlsx').disabled=!filteredTransfers.length;$('transfer-body').innerHTML=(!market?'<p>ยังโหลดฐานข้อมูลซื้อขายไม่ได้</p>':!transfers.length?'<p>ยังไม่มีรายการซื้อขายที่นำเข้าจริง</p>':'')+(filtered.invalid?'<p>ช่วงวันที่หรือช่วงค่าตัวไม่ถูกต้อง หรือยังไม่ได้เลือกสกุลเงิน</p>':p.html)}for(const k of transferFields){$('transfer-'+k).oninput=$('transfer-'+k).onchange=()=>drawTransfers(true)}$('transfer-reset').onclick=()=>{for(const k of transferFields)$('transfer-'+k).value='';drawTransfers(true)};$('transfer-prev').onclick=()=>{tp--;drawTransfers()};$('transfer-next').onclick=()=>{tp++;drawTransfers()};$('transfer-csv').onclick=()=>{if(filteredTransfers.length)download(footballTransferCSV(filteredTransfers),'text/csv;charset=utf-8','csv','rallybook-transfers')};$('transfer-xlsx').onclick=()=>{if(filteredTransfers.length)download(RallybookExcel.workbook([{name:'Transfers',rows:footballTransferExportRows(filteredTransfers)}]),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','xlsx','rallybook-transfers')};drawTransfers();$('football-gender').innerHTML=opts([...new Set(all.map(r=>r.gender).filter(Boolean))].sort())+'<option value="unknown">ไม่ระบุ</option>';function leagues(){$('league').innerHTML=opts([...new Set(all.filter(r=>!$('country').value||r.country===$('country').value).map(r=>r.competition))].sort())}function draw(){const result=selectFootballMatches(all,{country:$('country').value,league:$('league').value,year:$('year').value,state:$('state').value,team:$('team').value,from:$('football-from').value,to:$('football-to').value,gender:$('football-gender').value,side:$('football-side').value,order:$('football-order').value});shown=result.rows;const done=shown.filter(r=>r.status==='completed'&&!(Array.isArray(r.sourceConflicts)?r.sourceConflicts.length:r.sourceConflicts)&&[1,2,'draw'].includes(r.winner));$('summary').textContent=result.invalidRange?'ช่วงวันที่ไม่ถูกต้อง':shown.length+' แมตช์ตามตัวกรอง · ผลจบที่ยืนยันได้ '+done.length+' · โปรแกรมที่ยังไม่จบ '+shown.filter(r=>r.status!=='completed').length+' · ผลจบที่ยังไม่ยืนยัน '+(shown.filter(r=>r.status==='completed').length-done.length)+' · จำนวนนี้เป็นคลังที่เก็บได้ ไม่ใช่ยอดฤดูกาลทางการ';const slice=shown.slice(page*100,(page+1)*100);$('results').innerHTML=grid([...header,'รายละเอียด'],slice.map(r=>[...vals(r).map(E),'<a href="sports-match.html?'+new URLSearchParams({sport:'football',date:r.date,id:r.id})+'">แมตช์ / H2H / ราคา</a>']));$('page').textContent=(page+1)+' / '+Math.max(1,Math.ceil(shown.length/100));$('prev').disabled=!page;$('next').disabled=(page+1)*100>=shown.length}function reset(){page=0;draw()}$('country').onchange=()=>{leagues();reset()};for(const id of ['league','year','state','team','football-from','football-to','football-gender','football-side','football-order'])$(id).oninput=reset;$('football-reset').onclick=()=>{for(const id of ['country','year','state','team','football-from','football-to','football-gender','football-side'])$(id).value='';$('football-order').value='desc';leagues();reset()};$('prev').onclick=()=>{page--;draw()};$('next').onclick=()=>{page++;draw()};$('table').innerHTML=tables.tables.map((t,i)=>'<option value="'+i+'">'+E(t.leagueName+' · '+(t.rows[0]?.season||'')+' · '+t.provider)+'</option>').join('');function standing(){const t=tables.tables[Number($('table').value)];if(!t){$('standing').textContent=tables.unavailable?'โหลดตารางคะแนนไม่สำเร็จ':'ยังไม่มีตารางคะแนนที่ยืนยันได้';return}const keys=['rank','played','wins','draws','losses','for','against','difference','points'];$('standing').innerHTML='<p><a href="'+E(t.source)+'" target="_blank" rel="noopener">'+E(t.provider)+'</a> · ตรวจ '+E(t.checkedAt)+'</p>'+grid(['ทีม','กลุ่ม','อันดับ','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','ผลต่าง','คะแนน'],t.rows.map(r=>[E(r.name),E(r.scope),...keys.map(k=>E(r.views?.overall?.[k]??r[k]))]))}$('table').onchange=standing;const teams=Object.values(rosters.teams);$('roster').innerHTML=teams.length?teams.map((t,i)=>'<option value="'+i+'">'+E(t.name)+'</option>').join(''):'<option>ยังไม่มีรายชื่อที่ยืนยันได้</option>';function squad(){const t=teams[Number($('roster').value)];if(!t){$('squad').textContent=rosters.unavailable?'โหลดรายชื่อผู้เล่นไม่สำเร็จ':'รอตรวจแหล่งรายชื่อผู้เล่นตามคิวรายชั่วโมง';return}$('squad').innerHTML='<p><a href="'+E(t.source)+'">ESPN</a> · ตรวจ '+E(t.checkedAt)+'</p>'+grid(['ผู้เล่น','หมายเลข','ตำแหน่ง','เกิด','สัญชาติ','ส่วนสูง','น้ำหนัก'],t.players.map(p=>['displayName','jersey','position','dateOfBirth','nationality','displayHeight','displayWeight'].map(k=>E(p[k]))))}$('roster').onchange=squad;function download(body,type,ext,name='rallybook-football'){const u=URL.createObjectURL(new Blob([body],{type})),a=document.createElement('a');a.href=u;a.download=name+'.'+ext;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}const exportSheets=()=>[{name:'League Directory',rows:[['ประเทศ','ประเภท','Division','ลีก','แมตช์ในคลัง','ชุดตารางคะแนน','ฤดูกาลที่พบ','แหล่งข้อมูล','สถานะ'],...directory.map(r=>[r.country,FOOTBALL_CATEGORY_LABELS[r.category],r.tier,r.name,r.matches,r.tables,r.seasons.join('; '),r.providers.join('; '),r.matches||r.tables?'มีข้อมูลในคลัง':'เป้าหมาย / ยังไม่พบ'])]},{name:'Matches',rows:[header,...all.map(vals)]},{name:'Standings',rows:[['ลีก','ทีม','Team ID','ฤดูกาล','กลุ่ม','มุมมอง','อันดับ','แข่ง','ชนะ','เสมอ','แพ้','ได้','เสีย','ผลต่าง','คะแนน','Provider','URL','เวลาตรวจ'],...tables.tables.flatMap(t=>t.rows.flatMap(r=>Object.entries(r.views||{overall:r}).map(([view,v])=>[t.leagueName,r.name,r.teamId,r.season,r.scope,view,...['rank','played','wins','draws','losses','for','against','difference','points'].map(k=>v[k]??null),t.provider,t.source,t.checkedAt])))]},{name:'Players',rows:[['ทีม','Team ID','ลีกต้นทาง','Player ID','ชื่อ','หมายเลข','ตำแหน่ง','วันเกิด','สัญชาติ','สูง','น้ำหนัก','URL','เวลาตรวจ'],...teams.flatMap(t=>t.players.map(p=>[t.name,t.teamId,t.feed,p.id,p.displayName,p.jersey,p.position,p.dateOfBirth,p.nationality,p.displayHeight,p.displayWeight,t.source,t.checkedAt]))]},{name:'Transfers',rows:footballTransferExportRows(transfers)},{name:'Coverage',rows:[['หัวข้อ','รายละเอียด'],['ขอบเขต','ข้อมูลทั้งหมดที่มีในคลัง ไม่ใช่ทุกลีกทั่วโลก'],['คลังแมตช์',hist.unavailable?'โหลดไม่สำเร็จ':'โหลดสำเร็จ'],['ตารางคะแนน',tables.unavailable?'โหลดไม่สำเร็จ':'โหลดสำเร็จ'],['รายชื่อผู้เล่น',rosters.unavailable?'โหลดไม่สำเร็จ':'โหลดสำเร็จ'],['ตลาดซื้อขาย',market?transfers.length+' รายการหลักฐาน':'โหลดไม่สำเร็จ'],['ราคา','ส่งออกแยกทุกตลาดและประวัติจากหน้าราคา'],['สร้างไฟล์',new Date().toISOString()]]}];$('all-xlsx').onclick=()=>download(RallybookExcel.workbook(exportSheets()),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','xlsx');$('all-csv').onclick=()=>{const sheets=exportSheets(),width=Math.max(...sheets.map(s=>s.rows[0].length)),rows=[['ประเภทข้อมูล',...Array.from({length:width},(_,i)=>'ช่อง '+(i+1))],...sheets.flatMap(s=>s.rows.map(r=>[s.name,...r,...Array(width-r.length).fill('')]))];download('\uFEFF'+rows.map(r=>r.map(v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"').join(',')).join('\r\n'),'text/csv;charset=utf-8','csv')};$('csv').onclick=()=>download('\uFEFF'+[header,...shown.map(vals)].map(r=>r.map(v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"').join(',')).join('\r\n'),'text/csv;charset=utf-8','csv');$('xlsx').onclick=()=>download(RallybookExcel.workbook([{name:'Football',rows:[header,...shown.map(vals)]}]),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','xlsx');leagues();draw();standing();squad()}catch(e){$('coverage').textContent='โหลดข้อมูลไม่สำเร็จ · '+e.message}})();
