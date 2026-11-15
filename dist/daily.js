(()=>{
const $=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const TODAY=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()),statusNames={scheduled:'รอแข่งขัน',live:'กำลังแข่งขัน ณ เวลาที่เก็บข้อมูล',completed:'จบการแข่งขัน',retired:'ถอนตัวระหว่างแข่ง',walkover:'ถอนตัวก่อนแข่ง / W/O',cancelled:'ยกเลิกการแข่งขัน',unconfirmed:'รอตรวจสอบข้อมูล',postponed:'เลื่อนการแข่งขัน'};
const surfaceNames={HARD:'ฮาร์ดคอร์ต',CLAY:'คอร์ตดิน',GRASS:'คอร์ตหญ้า',CARPET:'คอร์ตพรม',MIXED:'หลายพื้นสนาม (ตามแมตช์)'};
const countries=new Intl.DisplayNames(['th'],{type:'region'}),english=new Intl.DisplayNames(['en'],{type:'region'}),countryMap=new Map();
for(let a=65;a<=90;a++)for(let b=65;b<=90;b++){const code=String.fromCharCode(a,b);countryMap.set(english.of(code).toLowerCase(),code)}
for(const [name,code] of Object.entries({'turkey':'TR','czech republic':'CZ','great britain':'GB','korea':'KR','russian federation':'RU','chinese taipei':'TW','ivory coast':'CI'}))countryMap.set(name,code);
const ioc={"ABW":"AW","AFG":"AF","AGO":"AO","AIA":"AI","ALA":"AX","ALB":"AL","AND":"AD","ARE":"AE","ARG":"AR","ARM":"AM","ASM":"AS","ATA":"AQ","ATF":"TF","ATG":"AG","AUS":"AU","AUT":"AT","AZE":"AZ","BDI":"BI","BEL":"BE","BEN":"BJ","BES":"BQ","BFA":"BF","BGD":"BD","BGR":"BG","BHR":"BH","BHS":"BS","BIH":"BA","BLM":"BL","BLR":"BY","BLZ":"BZ","BMU":"BM","BOL":"BO","BRA":"BR","BRB":"BB","BRN":"BN","BTN":"BT","BVT":"BV","BWA":"BW","CAF":"CF","CAN":"CA","CCK":"CC","CHE":"CH","CHL":"CL","CHN":"CN","CIV":"CI","CMR":"CM","COD":"CD","COG":"CG","COK":"CK","COL":"CO","COM":"KM","CPV":"CV","CRI":"CR","CUB":"CU","CUW":"CW","CXR":"CX","CYM":"KY","CYP":"CY","CZE":"CZ","DEU":"DE","DJI":"DJ","DMA":"DM","DNK":"DK","DOM":"DO","DZA":"DZ","ECU":"EC","EGY":"EG","ERI":"ER","ESH":"EH","ESP":"ES","EST":"EE","ETH":"ET","FIN":"FI","FJI":"FJ","FLK":"FK","FRA":"FR","FRO":"FO","FSM":"FM","GAB":"GA","GBR":"GB","GEO":"GE","GGY":"GG","GHA":"GH","GIB":"GI","GIN":"GN","GLP":"GP","GMB":"GM","GNB":"GW","GNQ":"GQ","GRC":"GR","GRD":"GD","GRL":"GL","GTM":"GT","GUF":"GF","GUM":"GU","GUY":"GY","HKG":"HK","HMD":"HM","HND":"HN","HRV":"HR","HTI":"HT","HUN":"HU","IDN":"ID","IMN":"IM","IND":"IN","IOT":"IO","IRL":"IE","IRN":"IR","IRQ":"IQ","ISL":"IS","ISR":"IL","ITA":"IT","JAM":"JM","JEY":"JE","JOR":"JO","JPN":"JP","KAZ":"KZ","KEN":"KE","KGZ":"KG","KHM":"KH","KIR":"KI","KNA":"KN","KOR":"KR","KWT":"KW","LAO":"LA","LBN":"LB","LBR":"LR","LBY":"LY","LCA":"LC","LIE":"LI","LKA":"LK","LSO":"LS","LTU":"LT","LUX":"LU","LVA":"LV","MAC":"MO","MAF":"MF","MAR":"MA","MCO":"MC","MDA":"MD","MDG":"MG","MDV":"MV","MEX":"MX","MHL":"MH","MKD":"MK","MLI":"ML","MLT":"MT","MMR":"MM","MNE":"ME","MNG":"MN","MNP":"MP","MOZ":"MZ","MRT":"MR","MSR":"MS","MTQ":"MQ","MUS":"MU","MWI":"MW","MYS":"MY","MYT":"YT","NAM":"NA","NCL":"NC","NER":"NE","NFK":"NF","NGA":"NG","NIC":"NI","NIU":"NU","NLD":"NL","NOR":"NO","NPL":"NP","NRU":"NR","NZL":"NZ","OMN":"OM","PAK":"PK","PAN":"PA","PCN":"PN","PER":"PE","PHL":"PH","PLW":"PW","PNG":"PG","POL":"PL","PRI":"PR","PRK":"KP","PRT":"PT","PRY":"PY","PSE":"PS","PYF":"PF","QAT":"QA","REU":"RE","ROU":"RO","RUS":"RU","RWA":"RW","SAU":"SA","SDN":"SD","SEN":"SN","SGP":"SG","SGS":"GS","SHN":"SH","SJM":"SJ","SLB":"SB","SLE":"SL","SLV":"SV","SMR":"SM","SOM":"SO","SPM":"PM","SRB":"RS","SSD":"SS","STP":"ST","SUR":"SR","SVK":"SK","SVN":"SI","SWE":"SE","SWZ":"SZ","SXM":"SX","SYC":"SC","SYR":"SY","TCA":"TC","TCD":"TD","TGO":"TG","THA":"TH","TJK":"TJ","TKL":"TK","TKM":"TM","TLS":"TL","TON":"TO","TTO":"TT","TUN":"TN","TUR":"TR","TUV":"TV","TWN":"TW","TZA":"TZ","UGA":"UG","UKR":"UA","UMI":"UM","URY":"UY","USA":"US","UZB":"UZ","VAT":"VA","VCT":"VC","VEN":"VE","VGB":"VG","VIR":"VI","VNM":"VN","VUT":"VU","WLF":"WF","WSM":"WS","YEM":"YE","ZAF":"ZA","ZMB":"ZM","ZWE":"ZW","GER":"DE","SUI":"CH","NED":"NL","CRO":"HR","DEN":"DK","GRE":"GR","LAT":"LV","MON":"MC","POR":"PT","RSA":"ZA","SLO":"SI","TPE":"TW","BUL":"BG","CHI":"CL","INA":"ID","PAR":"PY","PHI":"PH","ZIM":"ZW"};
function country(value){if(!value)return 'ไม่ระบุประเทศ';const code=ioc[value]||(/^[A-Z]{2}$/.test(value)?value:countryMap.get(String(value).toLowerCase()));return code?countries.of(code):value}
let registry,index,upcoming,calendar,ready;
const get=path=>fetch(path.startsWith('daily/dates/')?path+'.gz':path,{cache:'no-store'}).then(async r=>{
 if(!r.ok)throw Error('HTTP '+r.status);
 if(!path.startsWith('daily/dates/'))return r.json();
 const bytes=await r.arrayBuffer(),header=new Uint8Array(bytes,0,Math.min(2,bytes.byteLength));
 if(header[0]===31&&header[1]===139)return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
 return JSON.parse(new TextDecoder().decode(bytes));
});
function ensure(){if(!ready)ready=Promise.all(['upcoming-registry','index','upcoming','tournaments'].map(x=>get('daily/'+x+'.json'))).then(([r,i,u,c])=>{registry=r;index=i;upcoming=u;calendar=c;return true}).catch(e=>{ready=null;throw e});return ready}
function linkPlayer(p,date){p=p||{};if(p.members?.length)return p.members.map(m=>linkPlayer({...m,gender:m.gender||p.gender},date)).join('<br>')+'<small><a href="'+esc(p.url)+'" target="_blank" rel="noopener">โปรไฟล์ทีม ↗</a></small>';const name=String(p.name||'').trim()||'รอตรวจสอบชื่อผู้เล่น';const year=Number(String(date).slice(0,4)),gender=p.gender==='men'?'men':'women',known=[2025,2026].includes(year)&&p.id&&RallybookPlayerLinks.resolve(gender,year,p.id,p.name,p.url);const local=!known&&/^https:\/\/www\.tennisexplorer\.com\/player\/[^/]+\/?$/.test(p.url||'');const href=known?'?'+new URLSearchParams({tour:p.gender==='men'?'men':'women',section:'history',...(p.gender==='men'?{myear:year,mmode:'single',ma:known.id}:{year,mode:'single',a:known.id})}):local?'player.html?'+new URLSearchParams({source:p.url,year,...(['men','women'].includes(p.gender)?{tour:p.gender}:{})}):p.url;return '<a href="'+esc(href)+'"'+(known||local?'':' target="_blank" rel="noopener"')+'><strong class="daily-player-name">'+esc(name)+'</strong></a><small>'+esc(country(p.country))+'</small>'}
function age(p,date,fallback){if(p.members?.length)return p.members.map(m=>'<span class="team-member">'+esc(m.name)+'<br>'+age(m,date)+'</span>').join('<br>');if(p.birthDate){const [y,m,d]=p.birthDate.split('-').map(Number),[yy,mm,dd]=date.split('-').map(Number);return (yy-y-(mm<m||mm===m&&dd<d?1:0))+' ปี<small>ณ วันแข่งขัน</small>'}if(fallback!=null)return esc(fallback)+' ปี<small>อายุอ้างอิงในบันทึก</small>';if(date>=TODAY&&p.snapshotAge!=null)return esc(p.snapshotAge)+' ปี<small>ณ '+esc(p.ageDate)+'</small>';return 'ไม่ระบุ'}
function rank(p,date,value){if(p.members?.length)return p.members.map(m=>'<span class="team-member">'+esc(m.name)+'<br>'+(m.matchRank!=null?(m.matchRank>0?'#'+esc(m.matchRank)+' คู่':'ไม่มีอันดับคู่ในประกาศ')+'<small>ประกาศ '+esc(m.matchRankDate)+'</small>':m.doublesRank?'#'+esc(m.doublesRank)+' คู่<small>ล่าสุด ณ '+esc(m.doublesRankDate)+'</small>':'ยังไม่พบอันดับคู่ ณ วันแข่ง')+'</span>').join('<br>');if(value===0)return 'ไม่มีอันดับในประกาศ<small>ช่วงแข่งขัน</small>';if(value>0)return '#'+esc(value)+'<small>อันดับช่วงแข่งขัน</small>';if(date>=TODAY&&p.rank>0)return '#'+esc(p.rank)+'<small>ข้อมูล ณ '+esc(p.rankDate)+'</small>';return 'ไม่ระบุ'}
function money(e){
 const known=mensTournamentPrizes[(e.url||'').split('?')[0]];
 if(known)return '<a href="'+esc(known[2])+'" target="_blank" rel="noopener">'+esc(compactPrize(known[0],known[1]))+'</a><small>'+esc(known[3])+'</small>';
 return e.prize>0&&e.currency?(e.metadataSource?'<a href="'+esc(e.metadataSource)+'" target="_blank" rel="noopener">'+esc(compactPrize(e.prize,e.currency))+'</a>':esc(compactPrize(e.prize,e.currency))):'ยังไม่พบยอดยืนยัน';
}
// Use an explicit tier first. For 2026 women's events only, these USD amounts
// each map to one tier in the site's historical records. Mark those as estimates.
function itfTier(event){
 const explicit=/(?:^|[^a-z0-9])([WM])[ _-]?(\d{2,3})(?![a-z0-9])/i;
 const match=explicit.exec(event.level||'')||explicit.exec(event.title||'');
 if(match)return {level:'ITF '+match[1].toUpperCase()+match[2]};
 const tiers={15000:'W15',40000:'W50',60000:'W75',100000:'W100'};
 if(/^ITF/i.test(event.level)&&event.gender==='women'&&event.currency==='USD'&&/\/2026\//.test(event.url)&&tiers[event.prize])
  return {level:'ITF '+tiers[event.prize],estimated:true};
 return {level:'ITF'};
}
function dailyLevel(event){
 if(/\bUTR\b/i.test(event.title)||/\/utr-/i.test(event.url))return 'UTR Series';
 if(/^ITF/i.test(event.level)||/\bITF\b/i.test(event.title))return itfTier(event).level;
 if(event.level==='Challenger'&&event.gender==='men')return 'ATP Challenger';
 return event.level||'ไม่ระบุระดับ';
}
function levelMatches(level,category){
 if(!category)return true;
 const women125=/^WTA (?:125|Challenger)/i.test(level);
 const challenger=women125||/^ATP Challenger/.test(level);
 if(category==='Challenger')return challenger;
 if(category==='WTA Challenger')return women125;
 if(category==='ATP Challenger')return level.startsWith('ATP Challenger');
 if(category==='ATP'||category==='WTA')return level.startsWith(category)&&!challenger;
 if(category==='ITF')return level.startsWith('ITF');
 return level===category;
}
function levelLabel(level){if(/^ITF [WM]\d+$/.test(level))return level.replace(' ','_');if(level==='ITF')return 'ITF · ยังไม่ระบุระดับย่อย';return level==='WTA 125'?'WTA 125 (WTA Challenger)':level}
function searchKey(value){return String(value).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'')}
function isChallenger(event){return /challenger/i.test((event.level||'')+' '+(event.title||''))||/^WTA\s*125\b/i.test(event.level||'')}
function verifiedStatus(status,date,time,checkedAt){if(!time&&date<TODAY&&['scheduled','live','unconfirmed'].includes(status))return 'unconfirmed';const start=Date.parse(date+'T'+(time||'23:59')+':00+07:00');const stale=checkedAt&&Date.now()-Date.parse(checkedAt)>90*60000&&Date.now()-start>90*60000;return ['scheduled','live','unconfirmed'].includes(status)&&(Date.now()-start>6*3600000||stale)?'unconfirmed':status}
function unpack(tuple,date,sourceRegistry=registry){const [id,time,eventKey,a,b,rawStatus,winner,score,prices,round,discipline,basis,sourceDate,ranks,ages,matchGender,verification]=tuple;const event=sourceRegistry.events[eventKey]||{};const status=verifiedStatus(rawStatus,date,time,verification?.checkedAt);return {id,date,time,event:{...event,level:dailyLevel(event),estimatedTier:itfTier(event).estimated,gender:matchGender||event.gender},a:{...(sourceRegistry.players[a]||{}),url:sourceRegistry.players[a]?.url||'https://www.tennisexplorer.com/'+a+'/'},b:{...(sourceRegistry.players[b]||{}),url:sourceRegistry.players[b]?.url||'https://www.tennisexplorer.com/'+b+'/'},status,winner:status==='unconfirmed'||status==='cancelled'||status==='postponed'?null:winner,score:score||'',prices:prices||[null,null],round:round==='QUAL'?'รอบคัดเลือก':round==='JUNIOR'?'เยาวชน':round,discipline,basis,sourceDate,ranks:ranks||[],ages:ages||[],verification}}
function partialOdds(prices,winner,url){return prices.map((n,i)=>typeof n==='number'&&n>1?'<td class="odds'+(winner?(winner===i+1?' odds-won':' odds-lost'):'')+'"><strong>'+new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:3}).format(n)+'</strong><a href="'+url+'" target="_blank" rel="noopener">ราคาตามต้นทาง ↗</a></td>':'<td class="odds missing">ยังไม่มีราคายืนยัน</td>').join('')}

function table(rows,preferred){if(!rows.length)return '<p class="empty-state">ยังไม่พบแมตช์ตามตัวเลือกในชุดข้อมูลที่ดึงได้</p>';
return '<div class="scroll daily-scroll" tabindex="0"><table class="daily-table"><thead><tr><th>วันที่ / เวลาไทย</th><th>ทัวร์นาเมนต์ / ประเทศ / ระดับ</th><th>เงินรางวัลรวม</th><th>พื้นสนาม / รอบ</th><th>ผู้เล่น A / ประเทศ</th><th>อายุ A</th><th>อันดับ A</th><th>ผู้เล่น B / ประเทศ</th><th>อายุ B</th><th>อันดับ B</th><th>ราคา A</th><th>ราคา B</th><th>สถานะ / ผล</th><th>สกอร์ A–B</th><th>แหล่งข้อมูล</th></tr></thead><tbody>'+rows.map(r=>{
const e=r.event,source='https://www.tennisexplorer.com/match-detail/?id='+r.id.replace('te-','');let a=r.a,b=r.b,prices=r.prices,ranks=r.ranks,ages=r.ages,score=r.score,winner=r.winner;
if(preferred&&(b.id===preferred||b.members?.some(m=>m.id===preferred))){[a,b]=[b,a];prices=[prices[1],prices[0]];ranks=[ranks[1],ranks[0]];ages=[ages[1],ages[0]];winner=winner?3-winner:null;score=score.split(' ').map(x=>x.replace(/^(\d+)-(\d+)(.*)$/,'$2-$1$3')).join(' ')}
const odds=prices?.every(x=>x>1)?{player:prices[0],opponent:prices[1],date:r.sourceDate,source:'tennisexplorer',kind:'source_display',url:source}:null;
return '<tr><td>'+esc(r.date)+'<br><b>'+esc(r.time||'ยังไม่ประกาศเวลา')+'</b>'+(r.basis!=='Thailand'?'<small>วันที่ต้นทาง · ไม่ทราบเวลา</small>':'<small>เวลาไทย UTC+7</small>')+'</td><td class="tour"><a href="'+esc(e.url)+'" target="_blank" rel="noopener"><strong>'+esc(e.title)+'</strong></a><small>'+esc(country(e.country||e.hostName))+' · '+esc(levelLabel(e.level))+(e.estimatedTier?' · ประเมินจากเงินรางวัล':'')+'</small><small>'+(r.event.gender==='mixed'?'ประเภทคู่ผสม':r.discipline==='doubles'?'ประเภทคู่':'ประเภทเดี่ยว')+'</small></td><td>'+money(e)+'</td><td>'+esc(surfaceNames[e.surface]||e.surface||'ไม่ระบุ')+(e.venue==='I'?' · ในร่ม':'')+'<small>'+esc(r.round||'ยังไม่ระบุรอบ')+'</small></td><td class="oppname">'+linkPlayer(a,r.date)+'</td><td>'+age(a,r.date,ages[0])+'</td><td>'+rank(a,r.date,ranks[0])+'</td><td class="oppname">'+linkPlayer(b,r.date)+'</td><td>'+age(b,r.date,ages[1])+'</td><td>'+rank(b,r.date,ranks[1])+'</td>'+(odds?RallybookOdds.cells(odds,{winner,date:r.date,future:r.status==='scheduled'}):partialOdds(prices,winner,source))+'<td><span class="status status-'+esc(r.status)+'">'+esc(statusNames[r.status]||r.status)+'</span>'+(winner?'<small class="'+(preferred?(winner===1?'win':'loss'):'')+'">'+((winner===1?'A ชนะ · ':'B ชนะ · ')+esc(winner===1?a.name:b.name))+'</small>':(r.status==='cancelled'?'<small>ไม่มีผลผู้ชนะ</small>':['unconfirmed','retired','walkover','postponed'].includes(r.status)?'<small>รอตรวจสอบข้อมูลผู้ชนะ</small>':'<small>ยังไม่ประกาศผลผู้ชนะ</small>'))+'</td><td>'+esc(score||'—')+'</td><td><a href="match.html?'+new URLSearchParams({day:r.date,match:r.id})+'">ราคา 5 ตลาด / Bookmaker ↗</a><br><a href="hub.html?'+new URLSearchParams({view:'match',day:r.date,match:r.id})+'">วิเคราะห์ก่อนแข่ง ↗</a><br><a href="'+source+'" target="_blank" rel="noopener">รายละเอียด ↗</a><small>ข้อมูล ณ '+esc(r.verification?.checkedAt||r.updatedAt||r.asOf||registry.asOf)+'</small>'+(r.verification?.primarySource?'<a href="'+esc(r.verification.primarySource)+'" target="_blank" rel="noopener">หลักฐานยืนยันผล ↗</a>':'')+'</td></tr>'
}).join('')+'</tbody></table></div>'}
async function playerPanels(pair,gender,year,filters={}){if(Number(year)!==Number(TODAY.slice(0,4)))return '<p class="hint">เลือกฤดูกาลปัจจุบันเพื่อดูคู่แข่งขันและรายชื่อสมัครล่วงหน้า</p>';await ensure();const entries=await RallybookEntries.load();return pair.map(p=>{
let rows=(upcoming[gender]?.[p.id]||[]).map(([date,r])=>unpack(r,date)).filter(r=>r.date>=TODAY);if(filters.status)rows=rows.filter(r=>r.status===filters.status);if(filters.court)rows=rows.filter(r=>r.event.surface===filters.court);if(filters.level)rows=rows.filter(r=>levelMatches(r.event.level,filters.level));
return '<section class="box future-log"><h3>'+esc(p.name)+'</h3>'+RallybookEntries.panel(entries,p,gender,filters.status==='scheduled'?'':filters.status||'')+'<h4>แมตช์ล่วงหน้า / กำลังแข่งขัน · '+rows.length+' แมตช์</h4>'+table(rows,p.id)+'</section>'}).join('')}
async function historyFixtures(p,gender,year,filters={}){
 await ensure();
 const rows=(upcoming[gender]?.[p.id]||[]).map(([date,r])=>unpack(r,date)).filter(r=>r.date.startsWith(String(year))&&r.date>=TODAY&&['scheduled','live','unconfirmed','postponed'].includes(r.status)&&(!filters.court||r.event.surface===filters.court)&&(!filters.level||levelMatches(r.event.level,filters.level)));
 const unique=[...new Map(rows.map(r=>[r.id,r])).values()].sort((a,b)=>(a.date+'T'+(a.time||'99:99')).localeCompare(b.date+'T'+(b.time||'99:99')));
 return {count:unique.length,html:unique.map(r=>{
  const side=(r.b.id===p.id||r.b.members?.some(m=>m.id===p.id))?1:0,own=side?r.b:r.a,opp=side?r.a:r.b,e=r.event,prices=side?[r.prices[1],r.prices[0]]:r.prices,source='https://www.tennisexplorer.com/match-detail/?id='+r.id.replace('te-','');
  const odds=prices.every(x=>x>1)?{player:prices[0],opponent:prices[1],source:'tennisexplorer',kind:'source_display',url:source}:null;
  return '<tr class="history-fixture" data-history-player="'+p.id+'" data-fixture-id="'+esc(r.id)+'"><td>'+esc(r.date)+'<br><b>'+esc(r.time||'รอประกาศเวลา')+'</b></td><td class="tour"><a href="'+esc(e.url)+'" target="_blank" rel="noopener">'+esc(e.title)+'</a><small>'+esc(country(e.country||e.hostName))+' · '+esc(e.level)+'</small></td><td>'+money(e)+'</td><td>'+esc(surfaceNames[e.surface]||'รอยืนยันพื้นสนาม')+'<small>'+esc(r.round||'รอประกาศรอบ')+'</small></td><td>'+rank(own,r.date,r.ranks[side])+'</td><td>'+linkPlayer(opp,r.date)+'</td><td>'+age(opp,r.date,r.ages[1-side])+'</td><td>'+rank(opp,r.date,r.ranks[1-side])+'</td>'+RallybookOdds.cells(odds,{future:true,date:r.date})+'<td><span class="status status-'+esc(r.status)+'">'+esc(statusNames[r.status])+'</span></td><td>รอผลการแข่งขัน<small><a href="'+source+'" target="_blank" rel="noopener">คู่แข่งขันที่ประกาศ ↗</a></small></td></tr>';
 }).join('')};
}

function opponentBio(gender,year,id,date,storedAge,storedCountry){
 const p=RallybookPlayerLinks.resolve(gender,year,id),born=p?.birthDate||window.rallyBirthdays?.[gender]?.[id];let age=storedAge??null;
 if(age==null&&born&&date){const [y,m,d]=born.split('-').map(Number),[yy,mm,dd]=date.split('-').map(Number),value=yy-y-(mm<m||mm===m&&dd<d?1:0);if(Number.isFinite(value)&&value>=0)age=value}
 return {age,country:storedCountry||p?.country||null,countryBasis:storedCountry?'match':'profile'};
}
window.RallybookDaily={playerPanels,historyFixtures,opponentBio,freshnessLabel};
let renderSeq=0,lastRows=[],initialized=false;
const cachedDays=new Map();
function value(id){return $(id)?.value||''}
function filterRows(rows){const query=searchKey(value('daily-search'));return rows.filter(r=>
(!value('daily-gender')||r.event.gender===value('daily-gender'))&&levelMatches(r.event.level,value('daily-level'))&&(!value('daily-discipline')||r.discipline===value('daily-discipline'))&&(!value('daily-status')||r.status===value('daily-status'))&&(!value('daily-surface')||r.event.surface===value('daily-surface'))&&(!selectedEvents||selectedEvents.has(r.event.url))&&(!query||searchKey([r.a.name,r.b.name,r.event.title,levelLabel(r.event.level),country(r.event.country)].join(' ')).includes(query)))}
const initialEvents=new URLSearchParams(location.search).getAll('daily_event');
let selectedEvents=initialEvents.length?new Set(initialEvents.filter(Boolean)):null;
let eventDate=value('daily-date')||new URLSearchParams(location.search).get('day')||TODAY;
function levelPosition(level){
 if(level==='Grand Slam')return 50000;
 if(/^(ATP|WTA)/.test(level))return (level.includes('Challenger')||level==='WTA 125'?20000:30000)+(level.includes('Finals')?2000:Number(level.match(/\d+/)?.[0]||0));
 if(level.startsWith('ITF'))return 10000+Number(level.match(/\d+/)?.[0]||0);
 return 0;
}
function eventOptions(){
 const select=$('daily-level'),known=new Set([...select.options].map(o=>o.value));
 for(const {event} of lastRows){
  if(/^ITF [WM]\d+$/.test(event.level)&&!known.has(event.level)){
   const group=select.querySelector('optgroup[label="ITF '+(event.level.includes(' W')?'หญิง':'ชาย')+'"]');
   const next=[...group.children].find(o=>levelPosition(o.value)<levelPosition(event.level));group.insertBefore(new Option(levelLabel(event.level),event.level),next||null);known.add(event.level);
  }
 }
 const ranked=lastRows.slice().sort((a,b)=>levelPosition(b.event.level)-levelPosition(a.event.level)||a.event.title.localeCompare(b.event.title));
 const events=new Map(ranked.map(r=>[r.event.url,r.event.title+' · '+levelLabel(r.event.level)]));
 if(selectedEvents)selectedEvents=new Set([...selectedEvents].filter(url=>events.has(url)));
 $('event-list').innerHTML=[...events].map(([url,title])=>'<label><input type="checkbox" value="'+esc(url)+'" '+(!selectedEvents||selectedEvents.has(url)?'checked':'')+'> '+esc(title)+'</label>').join('');
 $('event-summary').textContent=events.size?'· เลือก '+(selectedEvents?selectedEvents.size:events.size)+' จาก '+events.size+' รายการ':'· ไม่มีรายการ';
}
function sync(){const url=new URL(location.href);url.searchParams.set('day',value('daily-date'));for(const key of ['gender','level','discipline','status','surface','sort']){const v=value('daily-'+key);if(v)url.searchParams.set('daily_'+key,v);else url.searchParams.delete('daily_'+key)}url.searchParams.delete('daily_event');if(selectedEvents){for(const id of selectedEvents)url.searchParams.append('daily_event',id);if(!selectedEvents.size)url.searchParams.set('daily_event','')}history.replaceState(null,'',url)}
async function renderDaily(){const seq=++renderSeq;if(eventDate!==value('daily-date')){selectedEvents=null;eventDate=value('daily-date')}lastRows=[];$('event-list').replaceChildren();$('event-summary').textContent='';sync();$('daily-results').textContent='กำลังโหลดการแข่งขัน…';try{await ensure();if(seq!==renderSeq)return;const date=value('daily-date');if(!index.dates[date]){lastRows=[];eventOptions();$('daily-counts').textContent='ยังไม่มีข้อมูลวันที่นี้ในชุดที่ดึงได้';$('daily-results').innerHTML='<p class="empty-state">ยังไม่มีข้อมูลวันที่ '+esc(date)+' ในชุดที่เข้าถึงได้ ไม่ได้หมายความว่าวันนี้ไม่มีการแข่งขัน หากเป็นวันล่วงหน้า อาจยังไม่ประกาศคู่แข่งขัน</p>';return}if(!cachedDays.has(date))cachedDays.set(date,get('daily/dates/'+date+'.json').catch(e=>{cachedDays.delete(date);throw e}));const data=await cachedDays.get(date);if(seq!==renderSeq)return;lastRows=data.matches.map(r=>({...unpack(r,date,data),asOf:data.asOf,updatedAt:data.updatedAt}));eventOptions();drawDaily()}catch{if(seq===renderSeq){$('daily-results').innerHTML='<p>โหลดข้อมูลไม่สำเร็จ</p><button id="daily-retry">ลองอีกครั้ง</button>';$('daily-retry').onclick=renderDaily}}}
function sortDaily(rows,order){
 const name=(a,b)=>a.event.title.localeCompare(b.event.title,'th',{numeric:true})||a.event.url.localeCompare(b.event.url);
 const time=(a,b)=>(a.time||'99:99').localeCompare(b.time||'99:99');
 return rows.slice().sort((a,b)=>{
  const result=order==='time'?time(a,b)||name(a,b):order==='tournament'?name(a,b)||time(a,b):levelPosition(b.event.level)-levelPosition(a.event.level)||name(a,b)||time(a,b);
  return result||String(a.id).localeCompare(String(b.id));
 });
}
function drawDaily(){const shown=sortDaily(filterRows(lastRows),value('daily-sort'));$('daily-counts').innerHTML='<strong>'+shown.length.toLocaleString()+' แมตช์</strong> · '+new Set(shown.map(r=>r.event.url)).size+' ทัวร์นาเมนต์ · มีราคาสองฝั่ง '+shown.filter(r=>r.prices?.every(x=>x>1)).length+' แมตช์ · จาก '+lastRows.length+' แมตช์ในวันที่เลือก';$('daily-results').innerHTML=table(shown);sync()}
function calendarMissing(e){return ['startDate','endDate','surface','venue','prize','currency','gender'].filter(k=>!e[k]).concat(e.hostName||e.country?[]:['hostName']).concat(e.locationBasis==='historical_location'?['countryVerification']:[])}
function renderCalendar(){
 const g=value('calendar-gender'),level=value('calendar-level'),q=searchKey(value('calendar-search')),start=value('calendar-from')||TODAY;
 const week=new Date(start+'T12:00:00Z');week.setUTCDate(week.getUTCDate()-((week.getUTCDay()+6)%7));const monday=week.toISOString().slice(0,10);
 const rows=calendar.events.filter(e=>(e.endDate||e.startDate||e.date)>=monday&&(!g||e.gender===g)&&(!level||levelMatches(e.level||'',level))&&(!q||searchKey(e.title+' '+country(e.country||e.hostName)).includes(q)));
 const missing=rows.filter(e=>calendarMissing(e).length).length;
 $('calendar-counts').textContent=rows.length+' รายการ · ยังมีรายละเอียดรอยืนยัน '+missing+' รายการ · ตรวจล่าสุด '+(calendar.verifiedAt?new Date(calendar.verifiedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):calendar.asOf);
 const fields={countryVerification:'ประเทศของรายการนี้',startDate:'วันเริ่มจริง',endDate:'วันจบ',hostName:'ประเทศ',surface:'พื้นสนาม',venue:'ในร่ม/กลางแจ้ง',prize:'เงินรางวัล',currency:'สกุลเงิน',gender:'ชาย/หญิง'};
 $('calendar-results').innerHTML=rows.length?'<div class="scroll"><table class="calendar-table"><thead><tr><th>เริ่มบันทึกข้อมูล</th><th>วันเริ่มแข่ง–วันจบ</th><th>ทัวร์นาเมนต์ / ประเทศ</th><th>ชาย / หญิง / ระดับ</th><th>คอร์ต / พื้นสนาม</th><th>เงินรางวัลรวม</th><th>การตรวจสอบ / แหล่งข้อมูล</th></tr></thead><tbody>'+rows.map(e=>{
 const missing=calendarMissing(e).map(k=>fields[k]||k);
 return '<tr><td>'+esc(e.firstRecordedAt?new Date(e.firstRecordedAt).toLocaleDateString('th-TH',{timeZone:'Asia/Bangkok'}):'ยังไม่มีวันที่บันทึก')+'<small>วันที่เริ่มบันทึกในเว็บไซต์</small></td><td>'+(e.startDate?esc(e.startDate):'สัปดาห์เริ่ม '+esc(e.date)+'<small>รอวันเริ่มที่ยืนยัน</small>')+'<br>ถึง '+esc(e.endDate||'ยังไม่ยืนยันวันจบ')+(e.endDateBasis==='published_final'?'<small>ยืนยันจากวันนัดชิงที่แข่งแล้ว</small>':'')+'</td><td><a href="'+esc(e.url)+'" target="_blank" rel="noopener"><strong>'+esc(e.title)+'</strong></a><small>'+esc(country(e.country||e.hostName))+'</small>'+(e.locationBasis==='historical_location'?'<small>อ้างอิงสถานที่จากคลัง · รอยืนยันรายการนี้</small>':'')+'</td><td>'+esc(e.gender==='men'?'ชาย':e.gender==='women'?'หญิง':'รอยืนยัน')+'<small>'+esc(e.level||'ยังไม่ระบุระดับ')+'</small></td><td>'+esc(surfaceNames[e.surface]||'ยังตรวจสอบพื้นสนามไม่ได้')+'<small>'+esc(e.venue==='I'?'ในร่ม':e.venue==='O'?'กลางแจ้ง':'รอยืนยันในร่ม/กลางแจ้ง')+'</small></td><td>'+money(e)+'</td><td>'+(missing.length?'รอยืนยัน: '+esc(missing.join(', ')):'รายละเอียดครบตามแหล่งอ้างอิง')+'<small><a href="'+esc(e.metadataSource||e.calendarSource||e.url)+'" target="_blank" rel="noopener">ตรวจสอบต้นทาง ↗</a></small></td></tr>';
 }).join('')+'</tbody></table></div>':'<p class="empty-state">ยังไม่พบรายการตามตัวเลือกในชุดข้อมูล</p>';
}
function freshnessLabel(i,now=Date.now()){const stamp=i.lastSuccessAt||i.updatedAt,age=now-Date.parse(stamp||''),today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now)),stale=!Number.isFinite(age)||age>7200000||(i.verifiedThrough||i.asOf||'')<today;return 'ข้อมูลที่ดึงได้ '+Object.keys(i.dates||{}).length+' วัน · ตรวจข้อมูลต้นทางสำเร็จล่าสุด '+(stamp?new Date(stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ยังไม่ยืนยัน')+' น. เวลาไทย · ครอบคลุมวันที่ '+(i.verifiedThrough||i.asOf||'ยังไม่ยืนยัน')+(stale?' · ⚠ ข้อมูลเกินรอบอัปเดตหรือยังไม่ครอบคลุมวันนี้ กรุณาดูสถานะอัปเดต':' · ตรวจผลตามหลักฐานต้นทาง')}
async function init(){if(initialized)return;initialized=true;try{await ensure();$('daily-date').value=new URLSearchParams(location.search).get('day')||TODAY;$('calendar-from').value=TODAY;$('daily-range').textContent=freshnessLabel(index);const query=new URLSearchParams(location.search);for(const k of ['gender','level','discipline','status','surface','sort']){const v=query.get('daily_'+k);if(v&&[...$('daily-'+k).options].some(o=>o.value===v))$('daily-'+k).value=v}const dates=Object.keys(index.dates);$('daily-date').min=dates[0];$('daily-date').onchange=renderDaily;for(const key of ['gender','level','discipline','status','surface','sort'])$('daily-'+key).onchange=drawDaily;$('daily-search').oninput=drawDaily;
 $('event-list').onchange=()=>{const boxes=[...$('event-list').querySelectorAll('input')],checked=boxes.filter(b=>b.checked);selectedEvents=checked.length===boxes.length?null:new Set(checked.map(b=>b.value));$('event-summary').textContent='· เลือก '+checked.length+' จาก '+boxes.length+' รายการ';drawDaily()};
 $('events-all').onclick=()=>{selectedEvents=null;eventOptions();drawDaily()};
 $('events-none').onclick=()=>{selectedEvents=new Set();eventOptions();drawDaily()};for(const key of ['gender','level','from'])$('calendar-'+key).onchange=renderCalendar;$('calendar-search').oninput=renderCalendar;for(const [id,offset] of [['daily-prev',-1],['daily-next',1]])$(id).onclick=()=>{const d=new Date(value('daily-date')+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+offset);$('daily-date').value=d.toISOString().slice(0,10);renderDaily()};$('daily-today').onclick=()=>{$('daily-date').value=TODAY;renderDaily()};renderDaily();renderCalendar()}catch{initialized=false;$('daily-results').textContent='โหลดข้อมูลรายวันไม่สำเร็จ โปรดโหลดหน้าใหม่'}}
let refreshingDaily=false;async function refreshDailyAssets(){if(document.hidden||value('section-select')!=='daily'||refreshingDaily)return;refreshingDaily=true;try{ready=null;await ensure();cachedDays.clear();await renderDaily();$('daily-range').textContent=freshnessLabel(index)}catch{$('daily-range').textContent='ตรวจอัปเดตไม่สำเร็จ · กำลังแสดงข้อมูลล่าสุดที่โหลดไว้ ระบบจะลองใหม่อัตโนมัติ'}finally{refreshingDaily=false}}setInterval(refreshDailyAssets,120000);window.addEventListener('focus',refreshDailyAssets);
window.addEventListener('rallybook:view',()=>{if(value('section-select')!=='history')init()});if(value('section-select')!=='history')init();
})();
