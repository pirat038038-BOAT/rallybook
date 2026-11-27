(()=>{
const $=id=>document.getElementById(id),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const TODAY=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date()),statusNames={scheduled:'รอแข่งขัน',live:'กำลังแข่งขัน ณ เวลาที่เก็บข้อมูล',completed:'จบการแข่งขัน',retired:'ถอนตัวระหว่างแข่ง',walkover:'ถอนตัวก่อนแข่ง / W/O',cancelled:'ยกเลิกการแข่งขัน',unconfirmed:'รอตรวจสอบข้อมูล',postponed:'เลื่อนการแข่งขัน'};
const surfaceNames={HARD:'ฮาร์ดคอร์ต',CLAY:'คอร์ตดิน',GRASS:'คอร์ตหญ้า',CARPET:'คอร์ตพรม',MIXED:'หลายพื้นสนาม (ตามแมตช์)'};
const countries=new Intl.DisplayNames(['th'],{type:'region'}),english=new Intl.DisplayNames(['en'],{type:'region'}),countryMap=new Map();
for(let a=65;a<=90;a++)for(let b=65;b<=90;b++){const code=String.fromCharCode(a,b);countryMap.set(english.of(code).toLowerCase(),code)}
for(const [name,code] of Object.entries({'turkey':'TR','czech republic':'CZ','great britain':'GB','korea':'KR','russian federation':'RU','chinese taipei':'TW','ivory coast':'CI'}))countryMap.set(name,code);
const ioc={"ABW":"AW","AFG":"AF","AGO":"AO","AIA":"AI","ALA":"AX","ALB":"AL","AND":"AD","ARE":"AE","ARG":"AR","ARM":"AM","ASM":"AS","ATA":"AQ","ATF":"TF","ATG":"AG","AUS":"AU","AUT":"AT","AZE":"AZ","BDI":"BI","BEL":"BE","BEN":"BJ","BES":"BQ","BFA":"BF","BGD":"BD","BGR":"BG","BHR":"BH","BHS":"BS","BIH":"BA","BLM":"BL","BLR":"BY","BLZ":"BZ","BMU":"BM","BOL":"BO","BRA":"BR","BRB":"BB","BRN":"BN","BTN":"BT","BVT":"BV","BWA":"BW","CAF":"CF","CAN":"CA","CCK":"CC","CHE":"CH","CHL":"CL","CHN":"CN","CIV":"CI","CMR":"CM","COD":"CD","COG":"CG","COK":"CK","COL":"CO","COM":"KM","CPV":"CV","CRI":"CR","CUB":"CU","CUW":"CW","CXR":"CX","CYM":"KY","CYP":"CY","CZE":"CZ","DEU":"DE","DJI":"DJ","DMA":"DM","DNK":"DK","DOM":"DO","DZA":"DZ","ECU":"EC","EGY":"EG","ERI":"ER","ESH":"EH","ESP":"ES","EST":"EE","ETH":"ET","FIN":"FI","FJI":"FJ","FLK":"FK","FRA":"FR","FRO":"FO","FSM":"FM","GAB":"GA","GBR":"GB","GEO":"GE","GGY":"GG","GHA":"GH","GIB":"GI","GIN":"GN","GLP":"GP","GMB":"GM","GNB":"GW","GNQ":"GQ","GRC":"GR","GRD":"GD","GRL":"GL","GTM":"GT","GUF":"GF","GUM":"GU","GUY":"GY","HKG":"HK","HMD":"HM","HND":"HN","HRV":"HR","HTI":"HT","HUN":"HU","IDN":"ID","IMN":"IM","IND":"IN","IOT":"IO","IRL":"IE","IRN":"IR","IRQ":"IQ","ISL":"IS","ISR":"IL","ITA":"IT","JAM":"JM","JEY":"JE","JOR":"JO","JPN":"JP","KAZ":"KZ","KEN":"KE","KGZ":"KG","KHM":"KH","KIR":"KI","KNA":"KN","KOR":"KR","KWT":"KW","LAO":"LA","LBN":"LB","LBR":"LR","LBY":"LY","LCA":"LC","LIE":"LI","LKA":"LK","LSO":"LS","LTU":"LT","LUX":"LU","LVA":"LV","MAC":"MO","MAF":"MF","MAR":"MA","MCO":"MC","MDA":"MD","MDG":"MG","MDV":"MV","MEX":"MX","MHL":"MH","MKD":"MK","MLI":"ML","MLT":"MT","MMR":"MM","MNE":"ME","MNG":"MN","MNP":"MP","MOZ":"MZ","MRT":"MR","MSR":"MS","MTQ":"MQ","MUS":"MU","MWI":"MW","MYS":"MY","MYT":"YT","NAM":"NA","NCL":"NC","NER":"NE","NFK":"NF","NGA":"NG","NIC":"NI","NIU":"NU","NLD":"NL","NOR":"NO","NPL":"NP","NRU":"NR","NZL":"NZ","OMN":"OM","PAK":"PK","PAN":"PA","PCN":"PN","PER":"PE","PHL":"PH","PLW":"PW","PNG":"PG","POL":"PL","PRI":"PR","PRK":"KP","PRT":"PT","PRY":"PY","PSE":"PS","PYF":"PF","QAT":"QA","REU":"RE","ROU":"RO","RUS":"RU","RWA":"RW","SAU":"SA","SDN":"SD","SEN":"SN","SGP":"SG","SGS":"GS","SHN":"SH","SJM":"SJ","SLB":"SB","SLE":"SL","SLV":"SV","SMR":"SM","SOM":"SO","SPM":"PM","SRB":"RS","SSD":"SS","STP":"ST","SUR":"SR","SVK":"SK","SVN":"SI","SWE":"SE","SWZ":"SZ","SXM":"SX","SYC":"SC","SYR":"SY","TCA":"TC","TCD":"TD","TGO":"TG","THA":"TH","TJK":"TJ","TKL":"TK","TKM":"TM","TLS":"TL","TON":"TO","TTO":"TT","TUN":"TN","TUR":"TR","TUV":"TV","TWN":"TW","TZA":"TZ","UGA":"UG","UKR":"UA","UMI":"UM","URY":"UY","USA":"US","UZB":"UZ","VAT":"VA","VCT":"VC","VEN":"VE","VGB":"VG","VIR":"VI","VNM":"VN","VUT":"VU","WLF":"WF","WSM":"WS","YEM":"YE","ZAF":"ZA","ZMB":"ZM","ZWE":"ZW","GER":"DE","SUI":"CH","NED":"NL","CRO":"HR","DEN":"DK","GRE":"GR","LAT":"LV","MON":"MC","POR":"PT","RSA":"ZA","SLO":"SI","TPE":"TW","BUL":"BG","CHI":"CL","INA":"ID","PAR":"PY","PHI":"PH","ZIM":"ZW"};
function country(value){if(!value)return 'ไม่ระบุประเทศ';const code=ioc[value]||(/^[A-Z]{2}$/.test(value)?value:countryMap.get(String(value).toLowerCase()));return code?countries.of(code):value}
let registry,index,upcoming,calendar,ready,careerHighByURL={},editionSurfaces={};
const get=path=>fetch(path.startsWith('daily/dates/')?path+'.gz':path,{cache:'no-store'}).then(async r=>{
 if(!r.ok)throw Error('HTTP '+r.status);
 if(!path.startsWith('daily/dates/'))return r.json();
 const bytes=await r.arrayBuffer(),header=new Uint8Array(bytes,0,Math.min(2,bytes.byteLength));
 if(header[0]===31&&header[1]===139)return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
 return JSON.parse(new TextDecoder().decode(bytes));
});
function ensure(){if(!ready)ready=Promise.all([...['upcoming-registry','index','upcoming','tournaments'].map(x=>get('daily/'+x+'.json')),get('career-high.json').catch(()=>({players:{}})),get('daily/edition-surfaces.json').catch(()=>({}))]).then(([r,i,u,c,h,surfaces])=>{editionSurfaces=surfaces;careerHighByURL=Object.fromEntries(Object.values(h.players||{}).filter(p=>p.explorerUrl).map(p=>[p.explorerUrl,p]));registry=r;index=i;upcoming=u;calendar=c;return true}).catch(e=>{ready=null;throw e});return ready}
function linkPlayer(p,date){p=p||{};if(p.members?.length)return p.members.map(m=>linkPlayer({...m,gender:m.gender||p.gender},date)).join('<br>')+'<small><a href="'+esc(p.url)+'" target="_blank" rel="noopener">โปรไฟล์ทีม ↗</a></small>';const name=String(p.name||'').trim()||'รอตรวจสอบชื่อผู้เล่น';const year=Number(String(date).slice(0,4)),gender=p.gender==='men'?'men':'women',known=[2025,2026].includes(year)&&p.id&&RallybookPlayerLinks.resolve(gender,year,p.id,p.name,p.url);const local=!known&&/^https:\/\/www\.tennisexplorer\.com\/player\/[^/]+\/?$/.test(p.url||'');const href=known?'?'+new URLSearchParams({tour:p.gender==='men'?'men':'women',section:'history',...(p.gender==='men'?{myear:year,mmode:'single',ma:known.id}:{year,mode:'single',a:known.id})}):local?'player.html?'+new URLSearchParams({source:p.url,year,...(['men','women'].includes(p.gender)?{tour:p.gender}:{})}):p.url;return '<a href="'+esc(href)+'"'+(known||local?'':' target="_blank" rel="noopener"')+'><strong class="daily-player-name">'+esc(name)+'</strong></a><small>'+esc(country(p.country))+'</small>'}
function highestRank(p,discipline){if(p.members?.length)return p.members.map(m=>'<span class="team-member">'+esc(m.name)+'<br>'+highestRank(m,'doubles')+'</span>').join('<br>');const record=careerHighByURL[p.url],r=record?.records?.[discipline||'singles'];if(!r)return 'ยังไม่มีข้อมูลยืนยัน';return '<a href="'+esc(record.source)+'" target="_blank" rel="noopener">#'+r.rank+'</a><small>'+(r.date?new Intl.DateTimeFormat('th-TH-u-ca-gregory',{dateStyle:'medium',timeZone:'UTC'}).format(new Date(r.date+'T00:00:00Z')):'วันที่ยังไม่ยืนยัน')+'</small><small>สูงสุดตลอดอาชีพ · '+(discipline==='doubles'?'คู่':'เดี่ยว')+'</small>'}
function memberCountries(p){return p.members?.length?p.members.map(m=>'<span class="team-member">'+esc(m.name)+'<br>'+esc(country(m.country))+'</span>').join('<br>'):esc(country(p.country))}
function surfaceLink(p,date){if(p.members?.length)return p.members.map(m=>surfaceLink(m,date)).join('<br>');if(!/^https:\/\/www\.tennisexplorer\.com\/player\/[^/]+\/?$/.test(p.url||''))return '';return '<small><a href="surface-stats.html?'+esc(new URLSearchParams({source:p.url,year:String(date).slice(0,4)}).toString())+'">'+esc(p.name)+' · สถิติคอร์ต / ระดับ / ประวัติ</a></small>'}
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
 // Legacy URLs can be under ATP/WTA even for independent tours.
 const title=String(event.title||''),level=String(event.level||''),url=String(event.url||'');
 const evidence=title+' '+level+' '+url;
 if(/\bUTR\b/i.test(title+' '+level)||/\/utr-/i.test(url))return 'UTR Series';
 if(/\bwheelchair\b/i.test(evidence))return 'Wheelchair';
 if(/\bjunior(?:s)?\b|\b(?:J30|J60|J100|J200|J300|J500)\b/i.test(evidence))return 'Junior';
 if(/\bNCAA\b|\bcollege tennis\b|\buniversity tennis\b/i.test(evidence))return 'College';
 if(/\bexhibition\b/i.test(evidence))return 'Exhibition';
 if(/\b(?:Davis Cup|Billie Jean King Cup|Fed Cup|United Cup|Laver Cup|ATP Cup|Hopman Cup)\b/i.test(title.replace(/-/g,' ')))return 'Team competition';
 if(/\b(?:Olympics|Olympic Games)\b/i.test(title))return 'Olympics';
 if(/^Grand Slam$/i.test(level)||/^(?:Australian Open|French Open|Roland Garros|Wimbledon|US Open)(?:\s|$)/i.test(title))return 'Grand Slam';
 if(/^ITF/i.test(level)||/\bITF\b/i.test(title))return itfTier(event).level;
 if((level==='Challenger'||/\bchallenger\b/i.test(title))&&event.gender==='men')return /^ATP Challenger/i.test(level)?level:'ATP Challenger';
 if(/^WTA\s*125\b/i.test(title)||/^WTA\s*125\b/i.test(level))return 'WTA 125';
 return level||'ไม่ระบุระดับ';
}
function levelMatches(level,category){
 if(!category)return true;
 if(category==='UTR Series')return level==='UTR Series';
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
function unpack(tuple,date,sourceRegistry=registry){const [id,time,eventKey,a,b,rawStatus,winner,score,prices,round,discipline,basis,sourceDate,ranks,ages,matchGender,verification]=tuple;const archived=sourceRegistry.events[eventKey]||{};
const edition=(archived.url||'').split('?')[0].replace(/\/?$/, '/');
const linked=editionSurfaces[edition];
const surface=(archived.venue==='I' && archived.surface==='HARD' ? null : archived.surface) || linked?.surface;
const event={...archived,surface,surfaceSource:surface===linked?.surface ? linked?.source : archived.metadataSource || archived.url};const status=verifiedStatus(rawStatus,date,time,verification?.checkedAt);return {id,date,time,event:{...event,level:dailyLevel(event),estimatedTier:itfTier(event).estimated,gender:matchGender||event.gender},a:{...(sourceRegistry.players[a]||{}),url:sourceRegistry.players[a]?.url||'https://www.tennisexplorer.com/'+a+'/'},b:{...(sourceRegistry.players[b]||{}),url:sourceRegistry.players[b]?.url||'https://www.tennisexplorer.com/'+b+'/'},status,winner:status==='unconfirmed'||status==='cancelled'||status==='postponed'?null:winner,score:score||'',prices:prices||[null,null],round:round==='QUAL'?'รอบคัดเลือก':round==='JUNIOR'?'เยาวชน':round,discipline,basis,sourceDate,ranks:ranks||[],ages:ages||[],verification}}
function partialOdds(prices,winner,url){return prices.map((n,i)=>typeof n==='number'&&n>1?'<td class="odds'+(winner?(winner===i+1?' odds-won':' odds-lost'):'')+'"><strong>'+new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:3}).format(n)+'</strong><a href="'+url+'" target="_blank" rel="noopener">ราคาตามต้นทาง ↗</a></td>':'<td class="odds missing">ยังไม่มีราคายืนยัน</td>').join('')}

function supplementalTennisRow(m,date){
 const source='https://moviodds.com/odds?sport=tennis';
 const rawStart=Date.parse(m.start),status=m.status==='scheduled'&&rawStart>Date.now()?'scheduled':'unconfirmed';
 return {id:m.id,date,time:m.time,event:{title:m.competition,url:source+'#'+encodeURIComponent(m.competition),level:dailyLevel({title:m.competition,level:'ยังไม่ยืนยันระดับ'}),gender:'',country:''},
  a:{name:m.a},b:{name:m.b},prices:m.prices||[null,null],ranks:[],ages:[],discipline:'',round:'',score:'',winner:null,status,supplemental:true,source,
  verification:{checkedAt:m.checkedAt},priceInfo:m.priceInfo};
}
function supplementalTennisCells(r){
 const e=r.event,url='odds-history.html?'+new URLSearchParams({sport:'tennis',date:r.date,id:r.id}),unknown='ยังไม่ยืนยัน';
 const cell=x=>'<td>'+x+'</td>';
 const head='<td data-export-date="'+esc(r.date)+'" data-export-time="'+esc(r.time||'')+'">'+esc(r.date)+'<br>'+esc(r.time||'')+'</td><td data-export-competition="'+esc(e.title)+'" data-export-country="" data-export-level="'+esc(e.level==='ยังไม่ยืนยันระดับ'?'':levelLabel(e.level))+'">'+esc(e.title)+'<small>'+esc(levelLabel(e.level))+' · MoviOdds · แมตช์เสริม</small></td><td data-export-gender="" data-export-discipline="" data-export-round="">'+unknown+'</td>';
 const body=[unknown,esc(r.a.name),unknown,unknown,esc(r.b.name),unknown].map(cell).join('');
 const prices=partialOdds(r.prices,null,r.source);
 const end=[esc(statusNames[r.status]||r.status),'—','รอวิเคราะห์ · ยังไม่เชื่อมฐานหลัก','<a href="'+esc(url)+'">ประวัติราคา / Export</a><small>MoviOdds · ยังไม่เชื่อมฐานหลัก</small><small>ยืนยันรายการ '+esc(r.verification.checkedAt||unknown)+'</small>'+(r.priceInfo?.checkedAt?'<small>ยืนยันราคา '+esc(r.priceInfo.checkedAt)+'</small>':'')].map(cell).join('');
 return '<tr>'+head+body+prices+end+'</tr>';
}
function table(rows,preferred){if(!rows.length)return '<p class="empty-state">ยังไม่พบแมตช์ตามตัวเลือกในชุดข้อมูลที่ดึงได้</p>';
return '<div class="scroll daily-scroll" tabindex="0"><table class="daily-table daily-compact-table" style="width:100%;min-width:1600px"><thead><tr>'+["วัน / เวลาไทย", "รายการ / ประเทศ / ระดับ", "ประเภท / รอบ", "เงินรางวัลรวม", "ผู้เล่น / ทีม A", "อันดับ A", "พื้นสนามแข่งขัน", "ผู้เล่น / ทีม B", "อันดับ B", "ราคา A", "ราคา B", "สถานะ / ผล", "สกอร์รายเซต (A–B)", "AI วิเคราะห์", "รายละเอียด / ที่มา"].map(x=>'<th scope="col">'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>{
if(r.supplemental)return supplementalTennisCells(r);
const e=r.event,source='https://www.tennisexplorer.com/match-detail/?id='+r.id.replace('te-','');let a=r.a,b=r.b,prices=r.prices,ranks=r.ranks,ages=r.ages,score=r.score,winner=r.winner;
if(preferred&&(b.id===preferred||b.members?.some(m=>m.id===preferred))){[a,b]=[b,a];prices=[prices[1],prices[0]];ranks=[ranks[1],ranks[0]];ages=[ages[1],ages[0]];winner=winner?3-winner:null;score=score.split(' ').map(x=>x.replace(/^(\d+)-(\d+)(.*)$/,'$2-$1$3')).join(' ')}
const odds=prices?.every(x=>x>1)?{player:prices[0],opponent:prices[1],date:r.sourceDate,source:'tennisexplorer',kind:'source_display',url:source}:null;
const cell=x=>'<td>'+x+'</td>';
const analysis='hub.html?'+new URLSearchParams({view:'match',day:r.date,match:r.id});
const profile=(p,playerAge)=>linkPlayer(p,r.date)+surfaceLink(p,r.date)+'<small>'+age(p,r.date,playerAge)+'</small>';
const ranksCell=(p,atMatch)=>rank(p,r.date,atMatch)+'<small>สูงสุด '+highestRank(p,r.discipline)+'</small>';
const court=surfaceNames[e.surface]?(esc(e.surface==='HARD'?'ฮาร์ดคอร์ต (พื้นแข็ง)':e.surface==='MIXED'?'รายการใช้หลายพื้นสนาม · ยังไม่ยืนยันคอร์ตของแมตช์':surfaceNames[e.surface])+(e.venue==='I'?' · ในร่ม':'')+(e.surfaceSource?'<small><a href="'+esc(e.surfaceSource)+'" target="_blank" rel="noopener">ข้อมูลสนาม</a></small>':'')):esc(e.venue==='I'?'ในร่ม · ยังไม่ยืนยันพื้นสนาม':'ยังไม่ยืนยันพื้นสนาม');
const category=({mixed:'ผสม',men:'ชาย',women:'หญิง'}[e.gender]||'ยังไม่ยืนยันเพศ')+' · '+(r.discipline==='doubles'?'คู่':'เดี่ยว');
const values=[esc(r.date)+'<br>'+esc(r.time||'รอประกาศเวลา'),'<a href="'+esc(e.url)+'" target="_blank" rel="noopener">'+esc(e.title)+'</a><small>'+esc(country(e.country||e.hostName))+' · '+esc(levelLabel(e.level))+'</small>',esc(category)+'<small>'+esc(r.round||'รอยืนยันรอบ')+'</small>',money(e),profile(a,ages[0]),ranksCell(a,ranks[0]),court,profile(b,ages[1]),ranksCell(b,ranks[1])];
const quoteCells=odds?RallybookOdds.cells(odds,{winner,date:r.date,future:r.status==='scheduled'}):partialOdds(prices,winner,source);
const ending=['<span class="status status-'+esc(r.status)+'">'+esc(statusNames[r.status]||r.status)+'</span>'+(winner?'<small>'+ (winner===1?'A ชนะ':'B ชนะ')+'</small>':''),esc(score||'—'),window.RallybookHubCore?.pendingAnalysis?.() || 'รอวิเคราะห์','<a href="odds-history.html?'+new URLSearchParams({sport:'tennis',date:r.date,id:r.id})+'">ประวัติราคา / Export</a><br><a href="match.html?'+new URLSearchParams({day:r.date,match:r.id})+'">ราคา / Bookmaker</a><br><a href="'+esc(analysis)+'">ข้อมูลสถิติแมตช์</a><br><a href="'+source+'" target="_blank" rel="noopener">ต้นทาง</a><small>'+esc(r.verification?.checkedAt||r.updatedAt||registry.asOf)+'</small>'];
return '<tr><td data-export-date="'+esc(r.date)+'" data-export-time="'+esc(r.time||'')+'">'+values[0]+'</td><td data-export-competition="'+esc(e.title||'')+'" data-export-country="'+esc(e.country||e.hostName?country(e.country||e.hostName):'')+'" data-export-level="'+esc(levelLabel(e.level)||'')+'">'+values[1]+'</td><td data-export-gender="'+esc(({mixed:'ผสม',men:'ชาย',women:'หญิง'})[e.gender]||'')+'" data-export-discipline="'+esc(r.discipline==='doubles'?'คู่':r.discipline==='singles'?'เดี่ยว':'')+'" data-export-round="'+esc(r.round||'')+'">'+values[2]+'</td>'+values.slice(3).map(cell).join('')+quoteCells+ending.map(cell).join('')+'</tr>';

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
(!value('daily-gender')||r.event.gender===value('daily-gender'))&&levelMatches(r.event.level,value('daily-level'))&&(!value('daily-discipline')||r.discipline===value('daily-discipline'))&&(!value('daily-status')||(value('daily-status')==='other'?!['scheduled','live','completed'].includes(r.status):r.status===value('daily-status')))&&(!value('daily-surface')||r.event.surface===value('daily-surface'))&&(!selectedEvents||selectedEvents.has(r.event.url))&&(!query||searchKey([r.a.name,r.b.name,r.event.title,levelLabel(r.event.level),country(r.event.country)].join(' ')).includes(query)))}
const initialEvents=new URLSearchParams(location.search).getAll('daily_event');
let selectedEvents=initialEvents.length?new Set(initialEvents.filter(Boolean)):null;
let eventDate=value('daily-date')||new URLSearchParams(location.search).get('day')||TODAY;
function levelPosition(level){
 if(level==='Grand Slam')return 50000;
 if(/^(ATP|WTA)/.test(level))return (level.includes('Challenger')||level==='WTA 125'?20000:30000)+(level.includes('Finals')?2000:Number(level.match(/\d+/)?.[0]||0));
 if(level.startsWith('ITF'))return 10000+Number(level.match(/\d+/)?.[0]||0);
 if(level==='UTR Series')return 9000;
 return 0;
}
function addLevelOptions(select,levels){
 if(!select)return;
 const known=new Set([...select.options].map(o=>o.value));
 for(const level of levels){if(!level||known.has(level))continue;
 const o=new Option(levelLabel(level),level);const group=/^ITF [WM]\d+$/.test(level)?select.querySelector('optgroup[label="ITF '+(level.includes(' W')?'หญิง':'ชาย')+'"]'):null;
 if(group){const next=[...group.children].find(x=>levelPosition(x.value)<levelPosition(level));group.insertBefore(o,next||null)}else select.append(o);known.add(level);
 }
}
function tournamentGroups(rows){
 const groups=new Map();
 for(const r of rows){const e=r.event,key=e.url;let g=groups.get(key);
  if(!g){g={key,title:e.title||'ยังไม่ระบุรายการ',level:e.level||'ไม่ระบุระดับ',country:e.country||e.hostName||'',gender:e.gender||'',matches:0,scheduled:0,live:0,completed:0};groups.set(key,g)}
  g.matches++;if(r.status==='completed')g.completed++;else if(r.status==='scheduled'||r.status==='live')g[r.status]++;
 }
 return [...groups.values()].sort((a,b)=>levelPosition(b.level)-levelPosition(a.level)||a.title.localeCompare(b.title,'th',{numeric:true})||String(a.key).localeCompare(String(b.key)));
}
function tournamentSearch(groups,query='',onlySelected=false,selected=null,order='name',options={}){
 const terms=String(query||'').normalize('NFKC').toLowerCase().trim().split(/\s+/).filter(Boolean);
 const visible=groups.filter(g=>(!options.country||g.country===options.country)&&(!options.level||g.level===options.level)&&(!options.status||(options.status==='other'?g.matches-g.scheduled-g.live-g.completed>0:g[options.status]>0))&&(!onlySelected||!selected||selected.has(g.key))&&terms.every(t=>[g.title,g.country,country(g.country),g.level||'',g.gender||'',({men:'ชาย',women:'หญิง',mixed:'ผสม'})[g.gender]||''].join(' ').normalize('NFKC').toLowerCase().includes(t)));
 if(order==='count')visible.sort((a,b)=>b.matches-a.matches||a.title.localeCompare(b.title));
 if(order==='countAsc')visible.sort((a,b)=>a.matches-b.matches||a.title.localeCompare(b.title));
 if(order==='name')visible.sort((a,b)=>a.title.localeCompare(b.title,'th',{numeric:true})||String(a.country||'').localeCompare(String(b.country||'')));
 return visible;
}
function tournamentTotals(groups){return groups.reduce((t,g)=>({matches:t.matches+g.matches,scheduled:t.scheduled+g.scheduled,live:t.live+g.live,completed:t.completed+g.completed}),{matches:0,scheduled:0,live:0,completed:0})}
function tournamentSelection(groups,selected,visible,mode){
 const next=new Set(selected===null?groups.map(g=>g.key):selected);
 for(const g of visible){if(mode==='add')next.add(g.key);else next.delete(g.key)}
 return next;
}
function tournamentListHTML(groups,selected,allGroups=groups){
 if(!groups.length)return '<p>ไม่พบรายการตามตัวกรองรายการ · รายการที่เลือกไว้นอกผลค้นหายังคงอยู่</p>';
 const totals=tournamentTotals(groups),all=tournamentTotals(allGroups),chosen=tournamentTotals(allGroups.filter(g=>selected===null||selected.has(g.key)));
 const allChecked=groups.every(g=>selected===null||selected.has(g.key));
 const totalRow=(label,t)=>'<tr><th colspan="3">'+label+'</th><th>'+t.matches+'</th><th>'+t.scheduled+'</th><th>'+t.live+'</th><th>'+t.completed+'</th><th>'+Math.max(0,t.matches-t.scheduled-t.live-t.completed)+'</th><th></th></tr>';
 const countCell=(g,i,k)=>{const count=k==='other'?g.matches-g.scheduled-g.live-g.completed:g[k];return count>0?'<button type="button" data-tournament-status="'+k+'" data-tournament-index="'+i+'" title="ดูแมตช์ตามสถานะ">'+count+'</button>':'0'};
 return '<div style="overflow:auto;max-height:420px"><table style="width:100%;min-width:720px;border-collapse:collapse;text-align:left"><thead style="position:sticky;top:0;background:#f2f5f3;color:#17251d;z-index:1"><tr><th><label><input type="checkbox" data-tournament-header aria-label="เลือกทุกรายการในผลค้นหา"'+(allChecked?' checked':'')+'> เลือก</label></th><th>ลีก / ทัวร์นาเมนต์</th><th>ประเทศ</th><th>Match ทั้งหมด</th><th>รอแข่ง</th><th>กำลังแข่ง</th><th>จบแล้ว</th><th>อื่น ๆ</th><th>เปิดรายการ</th></tr></thead><tbody>'+groups.map((g,i)=>'<tr style="border-bottom:1px solid #ddd"><td><input type="checkbox" data-tournament-check="'+i+'" aria-label="เลือก '+esc(g.title)+'"'+((!selected||selected.has(g.key))?' checked':'')+'></td><td><button type="button" data-view-tournament="'+i+'" style="text-align:left;background:transparent;color:inherit;border:0;padding:3px;text-decoration:underline">'+esc(g.title)+'</button>'+'<small style="display:block">'+esc(levelLabel(g.level))+(g.gender?' · '+esc({men:'ชาย',women:'หญิง',mixed:'ผสม'}[g.gender]||g.gender):'')+'</small>'+'</td><td>'+esc(country(g.country)||'ยังไม่ยืนยัน')+'</td><td><strong>'+g.matches+' แมตช์</strong></td><td>'+countCell(g,i,'scheduled')+'</td><td>'+countCell(g,i,'live')+'</td><td>'+countCell(g,i,'completed')+'</td><td>'+countCell(g,i,'other')+'</td><td><button type="button" data-open-tournament="'+i+'">ดูแมตช์</button></td></tr>').join('')+'</tbody><tfoot>'+totalRow('รวมทั้งหมด',all)+totalRow('รวมผลค้นหารายการ',totals)+totalRow('เฉพาะที่เลือก',chosen)+'</tfoot></table></div>';
}
function tournamentToolbarHTML(){
 return '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:end;margin:8px 0"><label style="flex:1;min-width:180px">ค้นหาเฉพาะรายการ<input type="search" data-tournament-search placeholder="ชื่อรายการ / ประเทศ / ระดับ" style="width:100%;box-sizing:border-box"></label><label>เรียงรายการ<select data-tournament-order><option value="name">ชื่อ A–Z</option><option value="count">จำนวนแมตช์มากไปน้อย</option><option value="countAsc">จำนวนแมตช์น้อยไปมาก</option><option value="original">ลำดับเดิม</option></select></label><label>ประเทศ<select data-tournament-country><option value="">ทุกประเทศ</option></select></label><label>ระดับ<select data-tournament-level><option value="">ทุกระดับ</option></select></label><label>มีแมตช์สถานะ<select data-tournament-status-filter><option value="">ทุกสถานะ</option><option value="scheduled">รอแข่ง</option><option value="live">กำลังแข่ง</option><option value="completed">จบแล้ว</option><option value="other">อื่น ๆ</option></select></label><label><input type="checkbox" data-tournament-only> เฉพาะที่เลือก</label><button type="button" data-tournament-clear>ล้างค้นหา</button></div><div style="display:flex;flex-wrap:wrap;gap:6px;margin:8px 0"><button type="button" data-tournament-add>เลือกผลค้นหาทั้งหมด</button><button type="button" data-tournament-remove>ยกเลิกเฉพาะผลค้นหา</button><button type="button" data-tournament-show>ดูแมตช์ที่เลือก</button></div><p data-tournament-count role="status"></p><div data-tournament-table></div><p class="hint">ค้นหาเฉพาะในรายชื่อ ไม่เปลี่ยนแมตช์ที่เลือก · จำนวนรวมมาจากชุดข้อมูลวันที่เลือก · อื่น ๆ รวมสถานะที่ไม่ใช่รอแข่ง กำลังแข่ง หรือจบแล้ว</p>';
}
const tournamentPickerState={query:'',only:false,order:'original',country:'',level:'',status:''};
function eventOptions(){
 addLevelOptions($('daily-level'),lastRows.map(r=>r.event.level));
 const groups=tournamentGroups(lastRows),keys=new Set(groups.map(g=>g.key));
 if(selectedEvents)selectedEvents=new Set([...selectedEvents].filter(url=>keys.has(url)));
 const host=$('event-list');host.innerHTML=tournamentToolbarHTML();
 const details=host.closest('details');if(details&&!details.dataset.dailyListReady){details.open=true;details.dataset.dailyListReady='yes'}
 host.style.display='block';host.style.maxHeight='none';host.style.overflowY='visible';
 const find=attr=>host.querySelector('[data-tournament-'+attr+']');
 const search=find('search'),only=find('only'),order=find('order');
 search.value=tournamentPickerState.query;only.checked=tournamentPickerState.only;order.value=tournamentPickerState.order;
 const countrySelect=find('country'),levelSelect=find('level'),statusSelect=find('status-filter');
 const optionsFor=(el,values,label)=>{if(!el)return;for(const v of [...new Set(values.filter(Boolean))].sort((a,b)=>label(a).localeCompare(label(b),'th',{numeric:true})))el.add(new Option(label(v),v))};
 optionsFor(countrySelect,groups.map(g=>g.country),v=>country(v)||v);
 optionsFor(levelSelect,groups.map(g=>g.level),v=>v);
 countrySelect.value=tournamentPickerState.country;if(levelSelect)levelSelect.value=tournamentPickerState.level;statusSelect.value=tournamentPickerState.status;
 const directoryOptions=()=>({country:countrySelect.value,level:levelSelect?.value||'',status:statusSelect.value});

 const refresh=()=>{const visible=tournamentSearch(groups,search.value,only.checked,selectedEvents,order.value,directoryOptions());
  const chosen=groups.filter(g=>!selectedEvents||selectedEvents.has(g.key));
  find('count').textContent='พบ '+visible.length+' / '+groups.length+' รายการ · เลือก '+chosen.length+' รายการ / '+tournamentTotals(chosen).matches+' แมตช์';
  $('event-summary').textContent='· '+groups.length+' รายการ · '+lastRows.length+' แมตช์ · เลือก '+chosen.length;
  const table=find('table');table.innerHTML=tournamentListHTML(visible,selectedEvents,groups);
  const header=table.querySelector('[data-tournament-header]');
  if(header){header.indeterminate=visible.some(g=>!selectedEvents||selectedEvents.has(g.key))&&!header.checked;header.onchange=()=>{selectedEvents=tournamentSelection(groups,selectedEvents,visible,header.checked?'add':'remove');if(selectedEvents.size===groups.length)selectedEvents=null;refresh();drawDaily()}}
  table.querySelectorAll('[data-tournament-check]').forEach(input=>input.onchange=()=>{const g=visible[Number(input.dataset.tournamentCheck)];if(!g)return;selectedEvents=tournamentSelection(groups,selectedEvents,[g],input.checked?'add':'remove');if(selectedEvents.size===groups.length)selectedEvents=null;refresh();drawDaily()});
  table.querySelectorAll('[data-view-tournament],[data-open-tournament]').forEach(b=>b.onclick=()=>{
   const g=visible[Number(b.dataset.viewTournament??b.dataset.openTournament)];if(!g)return;
   for(const id of ['gender','level','discipline','status','surface','search']){const el=$('daily-'+id);if(el)el.value=''}
   selectedEvents=new Set([g.key]);refresh();drawDaily();$('daily-counts').scrollIntoView?.({block:'start',behavior:'smooth'});
  });
  table.querySelectorAll('[data-tournament-status]').forEach(b=>b.onclick=()=>{
   const g=visible[Number(b.dataset.tournamentIndex)],status=b.dataset.tournamentStatus;if(!g||!['scheduled','live','completed','other'].includes(status))return;
   for(const id of ['gender','level','discipline','surface','search'])$('daily-'+id).value='';$('daily-status').value=status;selectedEvents=new Set([g.key]);refresh();drawDaily();$('daily-counts').scrollIntoView?.({block:'start',behavior:'smooth'});
  });
  find('add').onclick=()=>{selectedEvents=tournamentSelection(groups,selectedEvents,visible,'add');if(selectedEvents.size===groups.length)selectedEvents=null;refresh();drawDaily()};
  find('remove').onclick=()=>{selectedEvents=tournamentSelection(groups,selectedEvents,visible,'remove');refresh();drawDaily()};
 };
 search.oninput=()=>{tournamentPickerState.query=search.value;refresh()};only.onchange=()=>{tournamentPickerState.only=only.checked;refresh()};order.onchange=()=>{tournamentPickerState.order=order.value;refresh()};
 countrySelect.onchange=()=>{tournamentPickerState.country=countrySelect.value;refresh()};if(levelSelect)levelSelect.onchange=()=>{tournamentPickerState.level=levelSelect.value;refresh()};statusSelect.onchange=()=>{tournamentPickerState.status=statusSelect.value;refresh()};
 find('clear').onclick=()=>{search.value='';only.checked=false;countrySelect.value='';if(levelSelect)levelSelect.value='';statusSelect.value='';Object.assign(tournamentPickerState,{query:'',only:false,country:'',level:'',status:''});refresh();search.focus()};
 find('show').onclick=()=>{for(const id of ['gender','level','discipline','status','surface','search']){const el=$('daily-'+id);if(el)el.value=''}drawDaily();$('daily-counts').scrollIntoView?.({block:'start',behavior:'smooth'})};
 refresh();
}
function sync(){const overview=$('daily-overview-link');if(overview)overview.href='daily-overview.html?'+new URLSearchParams({date:value('daily-date')});const url=new URL(location.href);url.searchParams.set('day',value('daily-date'));for(const key of ['gender','level','discipline','status','surface','sort']){const v=value('daily-'+key);if(v)url.searchParams.set('daily_'+key,v);else url.searchParams.delete('daily_'+key)}const search=value('daily-search');if(search)url.searchParams.set('daily_q',search);else url.searchParams.delete('daily_q');url.searchParams.delete('daily_event');if(selectedEvents){for(const id of selectedEvents)url.searchParams.append('daily_event',id);if(!selectedEvents.size)url.searchParams.set('daily_event','')}history.replaceState(null,'',url)}
let dailyMonth='';
function drawDateCalendar(){
 const host=$('daily-date-calendar');if(!host)return;
 const selected=value('daily-date')||TODAY;dailyMonth=dailyMonth||selected.slice(0,7);
 const [y,m]=dailyMonth.split('-').map(Number),first=new Date(Date.UTC(y,m-1,1)),days=new Date(Date.UTC(y,m,0)).getUTCDate();
 let cells='';for(let i=0;i<(first.getUTCDay()+6)%7;i++)cells+='<td></td>';
 for(let d=1;d<=days;d++){const date=dailyMonth+'-'+String(d).padStart(2,'0'),available=Object.prototype.hasOwnProperty.call(index.dates,date);cells+='<td><button type="button" data-date="'+date+'" aria-label="เลือกวันที่ '+date+'" '+(date===selected?'aria-current="date"':'')+'><b>'+d+'</b><small>'+(available?'มีข้อมูล':'ยังไม่มีข้อมูล')+'</small></button></td>'}
 const parts=cells.match(/<td[\s\S]*?<\/td>/g)||[];while(parts.length%7)parts.push('<td></td>');
 host.innerHTML='<div class="date-calendar-nav"><button type="button" data-month="-1" aria-label="เดือนก่อน">เดือนก่อน</button><strong>'+new Date(Date.UTC(y,m-1,15)).toLocaleDateString('th-TH',{month:'long',year:'numeric',timeZone:'Asia/Bangkok'})+'</strong><button type="button" data-month="1" aria-label="เดือนถัดไป">เดือนถัดไป</button></div><table class="date-calendar"><caption>เลือกวันเพื่อดูรายการแข่งขัน · มีข้อมูลหมายถึงมี snapshot ที่เก็บไว้</caption><thead><tr>'+['จ.','อ.','พ.','พฤ.','ศ.','ส.','อา.'].map(x=>'<th scope="col">'+x+'</th>').join('')+'</tr></thead><tbody>'+Array.from({length:parts.length/7},(_,i)=>'<tr>'+parts.slice(i*7,i*7+7).join('')+'</tr>').join('')+'</tbody></table>';
 host.querySelectorAll('[data-date]').forEach(b=>b.onclick=()=>{$('daily-date').value=b.dataset.date;renderDaily()});
 host.querySelectorAll('[data-month]').forEach(b=>b.onclick=()=>{dailyMonth=new Date(Date.UTC(y,m-1+Number(b.dataset.month),15)).toISOString().slice(0,7);drawDateCalendar()});
}
let lastLoadedDailyDate=null;
async function renderDaily(){dailyMonth=(value('daily-date')||TODAY).slice(0,7);if(index)drawDateCalendar();const seq=++renderSeq;if(eventDate!==value('daily-date')){selectedEvents=null;eventDate=value('daily-date')}const sameDate=lastLoadedDailyDate===value('daily-date');if(!sameDate){lastRows=[];lastLoadedDailyDate=null;$('daily-level-summary')?.remove();$('event-list').replaceChildren();$('event-summary').textContent='';$('daily-results').textContent='กำลังโหลดการแข่งขัน…'}sync();try{await ensure();if(seq!==renderSeq)return;const date=value('daily-date');const overlay=await window.RallybookHubCore?.get('moviodds-daily/tennis/'+date+'.json.gz').catch(()=>null);if(seq!==renderSeq)return;const extra=overlay?.sport==='tennis'&&overlay.date===date&&Array.isArray(overlay.matches)?overlay.matches.filter(m=>m.supplemental===true&&m.provider==='MoviOdds'&&m.date===date&&typeof m.id==='string'&&m.id.startsWith('mo-tennis-')).map(m=>supplementalTennisRow(m,date)):[];if(!index.dates[date]&&!extra.length){if(sameDate){$('daily-range').textContent='ไม่พบชุดข้อมูลรอบใหม่ · แสดงข้อมูลเดิมของ '+date;return}lastRows=[];eventOptions();$('daily-counts').textContent='ยังไม่มีข้อมูลวันที่นี้ในชุดที่ดึงได้';$('daily-results').innerHTML='<p class="empty-state">ยังไม่มีข้อมูลวันที่ '+esc(date)+' ในชุดที่เข้าถึงได้ ไม่ได้หมายความว่าวันนี้ไม่มีการแข่งขัน หากเป็นวันล่วงหน้า อาจยังไม่ประกาศคู่แข่งขัน</p>';return}if(index.dates[date]&&!cachedDays.has(date))cachedDays.set(date,get('daily/dates/'+date+'.json').catch(e=>{cachedDays.delete(date);throw e}));const data=index.dates[date]?await cachedDays.get(date):{matches:[]};if(seq!==renderSeq)return;lastRows=[...data.matches.map(r=>({...unpack(r,date,data),asOf:data.asOf,updatedAt:data.updatedAt})),...extra];lastLoadedDailyDate=date;eventOptions();drawDaily()}catch{if(seq===renderSeq){if(sameDate){$('daily-range').textContent='ตรวจข้อมูลรอบใหม่ไม่สำเร็จ · แสดงข้อมูลเดิมของ '+value('daily-date');return}$('daily-results').innerHTML='<p>โหลดข้อมูลไม่สำเร็จ</p><button id="daily-retry">ลองอีกครั้ง</button>';$('daily-retry').onclick=renderDaily}}}
function sortDaily(rows,order){
 const name=(a,b)=>a.event.title.localeCompare(b.event.title,'th',{numeric:true})||a.event.url.localeCompare(b.event.url);
 const time=(a,b)=>(a.time||'99:99').localeCompare(b.time||'99:99');
 return rows.slice().sort((a,b)=>{
  const result=order==='time'?time(a,b)||name(a,b):order==='tournament'?name(a,b)||time(a,b):levelPosition(b.event.level)-levelPosition(a.event.level)||name(a,b)||time(a,b);
  return result||String(a.id).localeCompare(String(b.id));
 });
}
function dailyLevelSummary(rows){
 const groups=new Map();
 for(const r of rows){const level=r.event.level||'ไม่ระบุระดับ';const g=groups.get(level)||{matches:0,priced:0};g.matches++;if(r.prices?.length===2&&r.prices.every(v=>typeof v==='number'&&v>1))g.priced++;groups.set(level,g)}
 return [...groups].sort((a,b)=>levelPosition(b[0])-levelPosition(a[0])||a[0].localeCompare(b[0]));
}
function renderLevelSummary(){
 const anchor=$('daily-counts');if(!anchor)return;
 let panel=$('daily-level-summary');
 if(!panel){panel=document.createElement('details');panel.id='daily-level-summary';panel.open=true;anchor.insertAdjacentElement('afterend',panel)}
 const groups=dailyLevelSummary(lastRows);
 panel.innerHTML='<summary>จำนวนแมตช์และราคา A/B แยกตามระดับ · วันที่เลือก</summary><p>เฉพาะข้อมูลที่โหลดได้ ไม่ใช่จำนวนการแข่งขันทั่วโลก · ราคา A/B ครบไม่ได้หมายถึงราคาสด</p>'+ (groups.length?'<div class="scroll"><table><thead><tr><th>ระดับ</th><th>แมตช์</th><th>ราคา A/B ครบ</th><th>ยังขาดราคา</th><th>Coverage</th></tr></thead><tbody>'+groups.map(([level,g])=>'<tr><td><button type="button" data-level="'+esc(level)+'">'+esc(levelLabel(level))+'</button></td><td>'+g.matches+'</td><td>'+g.priced+'</td><td>'+(g.matches-g.priced)+'</td><td>'+(100*g.priced/g.matches).toFixed(2)+'%</td></tr>').join('')+'</tbody></table></div>':'<p>ยังไม่มีแมตช์ในชุดข้อมูลวันที่เลือก</p>');
 panel.querySelectorAll('[data-level]').forEach(b=>b.onclick=()=>{const select=$('daily-level');addLevelOptions(select,[b.dataset.level]);select.value=b.dataset.level;drawDaily()});
}
function drawDaily(){renderLevelSummary();const shown=sortDaily(filterRows(lastRows),value('daily-sort'));$('daily-counts').innerHTML='<strong>'+shown.length.toLocaleString()+' แมตช์</strong> · '+new Set(shown.map(r=>r.event.url)).size+' ทัวร์นาเมนต์ · มีราคาสองฝั่ง '+shown.filter(r=>r.prices?.every(x=>x>1)).length+' แมตช์ · จาก '+lastRows.length+' แมตช์ในวันที่เลือก'+(lastRows.some(r=>r.supplemental)?' · MoviOdds เสริม '+lastRows.filter(r=>r.supplemental).length+' แมตช์':'');$('daily-results').innerHTML=table(shown);sync()}
function calendarMissing(e){return ['startDate','endDate','surface','venue','prize','currency','gender'].filter(k=>!e[k]).concat(e.hostName||e.country?[]:['hostName']).concat(e.locationBasis==='historical_location'?['countryVerification']:[])}
function renderCalendar(){
 const g=value('calendar-gender'),level=value('calendar-level'),q=searchKey(value('calendar-search')),start=value('calendar-from')||TODAY;
 const week=new Date(start+'T12:00:00Z');week.setUTCDate(week.getUTCDate()-((week.getUTCDay()+6)%7));const monday=week.toISOString().slice(0,10);
 const rows=calendar.events.map(e=>({...e,level:dailyLevel(e)})).filter(e=>(e.endDate||e.startDate||e.date)>=monday&&(!g||e.gender===g)&&(!level||levelMatches(e.level||'',level))&&(!q||searchKey(e.title+' '+country(e.country||e.hostName)).includes(q)));
 const missing=rows.filter(e=>calendarMissing(e).length).length;
 $('calendar-counts').textContent=rows.length+' รายการ · ยังมีรายละเอียดรอยืนยัน '+missing+' รายการ · ตรวจล่าสุด '+(calendar.verifiedAt?new Date(calendar.verifiedAt).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):calendar.asOf);
 const fields={countryVerification:'ประเทศของรายการนี้',startDate:'วันเริ่มจริง',endDate:'วันจบ',hostName:'ประเทศ',surface:'พื้นสนาม',venue:'ในร่ม/กลางแจ้ง',prize:'เงินรางวัล',currency:'สกุลเงิน',gender:'ชาย/หญิง'};
 $('calendar-results').innerHTML=rows.length?'<div class="scroll"><table class="calendar-table"><thead><tr><th>เริ่มบันทึกข้อมูล</th><th>วันเริ่มแข่ง–วันจบ</th><th>ทัวร์นาเมนต์ / ประเทศ</th><th>ชาย / หญิง / ระดับ</th><th>คอร์ต / พื้นสนาม</th><th>เงินรางวัลรวม</th><th>การตรวจสอบ / แหล่งข้อมูล</th></tr></thead><tbody>'+rows.map(e=>{
 const missing=calendarMissing(e).map(k=>fields[k]||k);
 return '<tr><td>'+esc(e.firstRecordedAt?new Date(e.firstRecordedAt).toLocaleDateString('th-TH',{timeZone:'Asia/Bangkok'}):'ยังไม่มีวันที่บันทึก')+'<small>วันที่เริ่มบันทึกในเว็บไซต์</small></td><td>'+(e.startDate?esc(e.startDate):'สัปดาห์เริ่ม '+esc(e.date)+'<small>รอวันเริ่มที่ยืนยัน</small>')+'<br>ถึง '+esc(e.endDate||'ยังไม่ยืนยันวันจบ')+(e.endDateBasis==='published_final'?'<small>ยืนยันจากวันนัดชิงที่แข่งแล้ว</small>':'')+'</td><td><a href="'+esc(e.url)+'" target="_blank" rel="noopener"><strong>'+esc(e.title)+'</strong></a><small>'+esc(country(e.country||e.hostName))+'</small>'+(e.locationBasis==='historical_location'?'<small>อ้างอิงสถานที่จากคลัง · รอยืนยันรายการนี้</small>':'')+'</td><td>'+esc(e.gender==='men'?'ชาย':e.gender==='women'?'หญิง':'รอยืนยัน')+'<small>'+esc(levelLabel(e.level)||'ยังไม่ระบุระดับ')+'</small></td><td>'+esc(surfaceNames[e.surface]||'ยังตรวจสอบพื้นสนามไม่ได้')+'<small>'+esc(e.venue==='I'?'ในร่ม':e.venue==='O'?'กลางแจ้ง':'รอยืนยันในร่ม/กลางแจ้ง')+'</small></td><td>'+money(e)+'</td><td>'+(missing.length?'รอยืนยัน: '+esc(missing.join(', ')):'รายละเอียดครบตามแหล่งอ้างอิง')+'<small><a href="'+esc(e.metadataSource||e.calendarSource||e.url)+'" target="_blank" rel="noopener">ตรวจสอบต้นทาง ↗</a></small></td></tr>';
 }).join('')+'</tbody></table></div>':'<p class="empty-state">ยังไม่พบรายการตามตัวเลือกในชุดข้อมูล</p>';
}
function freshnessLabel(i,now=Date.now()){const stamp=i.lastSuccessAt||i.updatedAt,age=now-Date.parse(stamp||''),today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(now)),stale=!Number.isFinite(age)||age>7200000||(i.verifiedThrough||i.asOf||'')<today;return 'ข้อมูลที่ดึงได้ '+Object.keys(i.dates||{}).length+' วัน · ตรวจข้อมูลต้นทางสำเร็จล่าสุด '+(stamp?new Date(stamp).toLocaleString('th-TH',{timeZone:'Asia/Bangkok'}):'ยังไม่ยืนยัน')+' น. เวลาไทย · ครอบคลุมวันที่ '+(i.verifiedThrough||i.asOf||'ยังไม่ยืนยัน')+(stale?' · ⚠ ข้อมูลเกินรอบอัปเดตหรือยังไม่ครอบคลุมวันนี้ กรุณาดูสถานะอัปเดต':' · ตรวจผลตามหลักฐานต้นทาง')}
async function init(){if(initialized)return;initialized=true;try{await ensure();const broad=['UTR Series','Grand Slam','ATP Challenger','WTA Challenger','ITF','Junior','College','Team competition','Olympics','Exhibition','Wheelchair'];const tiers=['ATP 250','ATP 500','ATP 1000','ATP Finals','WTA 250','WTA 500','WTA 1000','WTA Finals','WTA 125'];const knownLevels=Object.values(registry.events||{}).map(dailyLevel);addLevelOptions($('daily-level'),[...broad,...tiers,...knownLevels]);addLevelOptions($('calendar-level'),[...broad,...tiers,...calendar.events.map(dailyLevel)]);$('daily-date').value=new URLSearchParams(location.search).get('day')||TODAY;$('calendar-from').value=TODAY;$('daily-range').textContent=freshnessLabel(index);const query=new URLSearchParams(location.search);$('daily-status').add(new Option('สถานะอื่น ๆ (ถอนตัว / เลื่อน / ยกเลิก)','other'));$('daily-search').value=query.get('daily_q')||'';for(const k of ['gender','level','discipline','status','surface','sort']){const v=query.get('daily_'+k);if(v&&[...$('daily-'+k).options].some(o=>o.value===v))$('daily-'+k).value=v}const dates=Object.keys(index.dates);$('daily-date').min=dates[0];$('daily-date').onchange=renderDaily;for(const key of ['gender','level','discipline','status','surface','sort'])$('daily-'+key).onchange=drawDaily;$('daily-search').oninput=drawDaily;
 $('events-all').onclick=()=>{selectedEvents=null;eventOptions();drawDaily()};
 $('events-none').onclick=()=>{selectedEvents=new Set();eventOptions();drawDaily()};for(const key of ['gender','level','from'])$('calendar-'+key).onchange=renderCalendar;$('calendar-search').oninput=renderCalendar;for(const [id,offset] of [['daily-prev',-1],['daily-next',1]])$(id).onclick=()=>{const d=new Date(value('daily-date')+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+offset);$('daily-date').value=d.toISOString().slice(0,10);renderDaily()};$('daily-today').onclick=()=>{$('daily-date').value=TODAY;renderDaily()};renderDaily();renderCalendar()}catch{initialized=false;$('daily-results').textContent='โหลดข้อมูลรายวันไม่สำเร็จ โปรดโหลดหน้าใหม่'}}
let refreshingDaily=false;async function refreshDailyAssets(){if(document.hidden||value('section-select')!=='daily'||refreshingDaily)return;refreshingDaily=true;try{ready=null;await ensure();cachedDays.clear();$('daily-range').textContent=freshnessLabel(index);await renderDaily()}catch{$('daily-range').textContent='ตรวจอัปเดตไม่สำเร็จ · กำลังแสดงข้อมูลล่าสุดที่โหลดไว้ ระบบจะลองใหม่อัตโนมัติ'}finally{refreshingDaily=false}}setInterval(refreshDailyAssets,120000);window.addEventListener('focus',refreshDailyAssets);
window.addEventListener('rallybook:view',()=>{if(value('section-select')!=='history')init()});if(value('section-select')!=='history')init();
})();
