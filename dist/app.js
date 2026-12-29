const $=id=>document.getElementById(id);
const escapeHTML=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fold=value=>String(value).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
const ids=['a','b'];
const selected=[players.find(p=>p.name.includes('Paolini'))||players[0],players.find(p=>p.name.includes('Bejlek'))||players[1]];
const cache=new Map();
let year=2026;
let mode='compare';
const rosterIds=new Set(players.map(p=>p.id));
function opponentLink(id,name){
 const inside=rosterIds.has(id);
 const slug=fold(name).replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
 const href=inside?'?'+new URLSearchParams({year,mode:'single',a:id}):'https://www.wtatennis.com/players/'+id+'/'+slug;
 return '<a href="'+escapeHTML(href)+'"'+(inside?'':' target="_blank" rel="noopener"')+'>'+escapeHTML(name)+(inside?'':' ↗')+'</a>'+(inside?'<small><a href="'+escapeHTML(RallybookPlayerLinks.stats('women',year,id))+'">สถิติรายเซต ↗</a></small>':'');
}
function syncUrl(){
 const url=new URL(location.href);
 for(const [key,value] of Object.entries({year,mode,a:selected[0].id,b:mode==='compare'?selected[1].id:'',court:$('court').value,level:$('level').value})){
  if(value)url.searchParams.set(key,value);else url.searchParams.delete(key);
 }
 history.replaceState(null,'',url);
}
function showMode(){
 const single=mode==='single';
 const second=$('b').closest('.pick');
 second.hidden=single;
 second.parentElement.classList.toggle('single-pick',single);
 $('label-a').textContent=single?'ผู้เล่น':'ผู้เล่น A';
 document.getElementById('women-content').querySelectorAll('[name="viewmode"]').forEach(r=>r.checked=r.value===mode);
 if(!single && selected[0].id===selected[1].id)selected[1]=currentRoster().find(p=>p.id!==selected[0].id);
}
const currentRoster=()=>year===2025?players25:players;
const currentEvents=()=>year===2025?events25:events;
const rankText=p=>p.rank?'#'+p.rank:p.rankStatus==='outside_snapshot'?'ไม่พบในกลุ่ม 1–1800 ล่าสุด':p.rankStatus==='not_collected'?'ไม่พบอันดับในชุดข้อมูล':'ไม่มีอันดับ';
let epoch=0;
const regions=Object.fromEntries('AND:AD ARG:AR ARM:AM AUS:AU AUT:AT BDI:BI BEL:BE BIH:BA BLR:BY BOL:BO BRA:BR BUL:BG CAN:CA CHE:CH CHI:CL CHN:CN CMR:CM COL:CO CRO:HR CYP:CY CZE:CZ DEN:DK ECU:EC EGY:EG ESP:ES EST:EE FIJ:FJ FIN:FI FRA:FR GBR:GB GEO:GE GER:DE GRE:GR HKG:HK HUN:HU INA:ID IND:IN IRN:IR ISR:IL ITA:IT JPN:JP KAZ:KZ KEN:KE KOR:KR KOS:XK LAT:LV LIE:LI LTU:LT LUX:LU MAR:MA MAS:MY MEX:MX MKD:MK MLT:MT MNE:ME NCD:NC NED:NL NOR:NO NZL:NZ PAR:PY PER:PE PHI:PH POL:PL POR:PT ROU:RO RSA:ZA RUS:RU SGP:SG SLO:SI SRB:RS SUI:CH SVK:SK SWE:SE THA:TH TPE:TW TUN:TN TUR:TR UKR:UA USA:US UZB:UZ VEN:VE'.split(' ').map(pair=>pair.split(':')));
Object.assign(regions,{"AFG":"AF","\u00a0":"EH","ALA":"AX","ALB":"AL","ALG":"DZ","DZA":"DZ","ASA":"AS","ASM":"AS","AND":"AD","ANG":"AO","AGO":"AO","AIA":"AI","ATA":"AQ","ANT":"AG","ATG":"AG","ARG":"AR","ARM":"AM","ARU":"AW","ABW":"AW","AUS":"AU","AUT":"AT","AZE":"AZ","BAH":"BS","BHS":"BS","BRN":"BN","BHR":"BH","BAN":"BD","BGD":"BD","BAR":"BB","BRB":"BB","BLR":"BY","BEL":"BE","BIZ":"BZ","BLZ":"BZ","BEN":"BJ","BER":"BM","BMU":"BM","BHU":"BT","BTN":"BT","BOL":"BO","AHO":"BQ","BES":"BQ","BIH":"BA","BOT":"BW","BWA":"BW","BVT":"BV","BRA":"BR","IOT":"IO","IVB":"VG","VGB":"VG","BRU":"BN","BUL":"BG","BGR":"BG","BUR":"BF","BFA":"BF","BDI":"BI","CPV":"CV","CAM":"KH","KHM":"KH","CMR":"CM","CAN":"CA","CAY":"KY","CYM":"KY","CAF":"CF","CHA":"TD","TCD":"TD","CHI":"CL","CHL":"CL","CHN":"CN","HKG":"HK","MAC":"MO","CXR":"CX","CCK":"CC","COL":"CO","COM":"KM","CGO":"CG","COG":"CG","COK":"CK","CRC":"CR","CRI":"CR","CRO":"HR","HRV":"HR","CUB":"CU","CUW":"CW","CYP":"CY","CZE":"CZ","PRK":"KP","COD":"CD","DEN":"DK","DNK":"DK","DJI":"DJ","DMA":"DM","DOM":"DO","ECU":"EC","EGY":"EG","ESA":"SV","SLV":"SV","GEQ":"GQ","GNQ":"GQ","ERI":"ER","EST":"EE","SWZ":"SZ","ETH":"ET","FLK":"FK","FAR":"FO","FRO":"FO","FIJ":"FJ","FJI":"FJ","FIN":"FI","FRA":"FR","FGU":"GF","GUF":"GF","FPO":"PF","PYF":"PF","ATF":"TF","GAB":"GA","GAM":"GM","GMB":"GM","GEO":"GE","GER":"DE","DEU":"DE","GHA":"GH","GIB":"GI","GRE":"GR","GRC":"GR","GRL":"GL","GRN":"GD","GRD":"GD","GUD":"GP","GLP":"GP","GUM":"GU","GUA":"GT","GTM":"GT","GGY":"GG","GUI":"GN","GIN":"GN","GBS":"GW","GNB":"GW","GUY":"GY","HAI":"HT","HTI":"HT","HMD":"HM","VAT":"VA","HON":"HN","HND":"HN","HUN":"HU","ISL":"IS","IND":"IN","INA":"ID","IDN":"ID","IRI":"IR","IRN":"IR","IRQ":"IQ","IRL":"IE","IMN":"IM","ISR":"IL","ITA":"IT","CIV":"CI","JAM":"JM","JPN":"JP","JEY":"JE","JOR":"JO","KAZ":"KZ","KEN":"KE","KIR":"KI","KUW":"KW","KWT":"KW","KGZ":"KG","LAO":"LA","LAT":"LV","LVA":"LV","LIB":"LB","LBN":"LB","LES":"LS","LSO":"LS","LBR":"LR","LBA":"LY","LBY":"LY","LIE":"LI","LTU":"LT","LUX":"LU","MAD":"MG","MDG":"MG","MAW":"MW","MWI":"MW","MAS":"MY","MYS":"MY","MDV":"MV","MLI":"ML","MLT":"MT","MSH":"MH","MHL":"MH","MRT":"MR","MTQ":"MQ","MTN":"MR","MRI":"MU","MUS":"MU","MAY":"YT","MYT":"YT","MEX":"MX","FSM":"FM","MON":"MC","MCO":"MC","MGL":"MN","MNG":"MN","MGO":"ME","MNE":"ME","MNT":"MS","MSR":"MS","MAR":"MA","MOZ":"MZ","MYA":"MM","MMR":"MM","NAM":"NA","NRU":"NR","NEP":"NP","NPL":"NP","NED":"NL","NLD":"NL","NCD":"NC","NCL":"NC","NZL":"NZ","NCA":"NI","NIC":"NI","NIG":"NE","NER":"NE","NGR":"NG","NGA":"NG","NIU":"NU","NFI":"NF","NFK":"NF","NMA":"MP","MNP":"MP","MKD":"MK","NOR":"NO","OMA":"OM","OMN":"OM","PAK":"PK","PLW":"PW","PAN":"PA","PNG":"PG","PAR":"PY","PRY":"PY","PER":"PE","PHI":"PH","PHL":"PH","PCN":"PN","POL":"PL","POR":"PT","PRT":"PT","PUR":"PR","PRI":"PR","QAT":"QA","KOR":"KR","MDA":"MD","REU":"RE","ROU":"RO","RUS":"RU","RWA":"RW","BLM":"BL","HEL":"SH","SHN":"SH","SKN":"KN","KNA":"KN","LCA":"LC","MAF":"MF","SPM":"PM","VIN":"VC","VCT":"VC","SAM":"WS","WSM":"WS","SMR":"SM","STP":"ST","KSA":"SA","SAU":"SA","SEN":"SN","SRB":"RS","SEY":"SC","SYC":"SC","SLE":"SL","SIN":"SG","SGP":"SG","SXM":"SX","SVK":"SK","SLO":"SI","SVN":"SI","SOL":"SB","SLB":"SB","SOM":"SO","RSA":"ZA","ZAF":"ZA","SGS":"GS","SSD":"SS","ESP":"ES","SRI":"LK","LKA":"LK","PLE":"PS","PSE":"PS","SUD":"SD","SDN":"SD","SUR":"SR","SJM":"SJ","SWE":"SE","SUI":"CH","CHE":"CH","SYR":"SY","TPE":"TW","TWN":"TW","TJK":"TJ","THA":"TH","TLS":"TL","TOG":"TG","TGO":"TG","TKL":"TK","TGA":"TO","TON":"TO","TTO":"TT","TUN":"TN","TUR":"TR","TKM":"TM","TKS":"TC","TCA":"TC","TUV":"TV","UGA":"UG","UKR":"UA","UAE":"AE","ARE":"AE","GBR":"GB","TAN":"TZ","TZA":"TZ","UMI":"UM","USA":"US","ISV":"VI","VIR":"VI","URU":"UY","URY":"UY","UZB":"UZ","VAN":"VU","VUT":"VU","VEN":"VE","VIE":"VN","VNM":"VN","WAF":"WF","WLF":"WF","ESH":"EH","YEM":"YE","ZAM":"ZM","ZMB":"ZM","ZIM":"ZW","ZWE":"ZW"},{TPE:"TW",KOS:"XK",NCD:"NC"});
const thai=new Intl.DisplayNames(['th'],{type:'region',fallback:'none'});
const english=new Intl.DisplayNames(['en'],{type:'region',fallback:'none'});
const thaiCountry=code=>code==='TW'?'จีนไทเป':thai.of(code)||code;
const countryName=code=>regions[code]?thaiCountry(regions[code]):code||'ไม่ระบุประเทศ';
const hosts=new Map();
for(let a=65;a<=90;a++)for(let b=65;b<=90;b++){
 const iso=String.fromCharCode(a,b),name=english.of(iso);
 if(name)hosts.set(fold(name),thaiCountry(iso));
}
for(const [name,iso] of Object.entries({'USA':'US','U.S.A.':'US','UNITED STATES OF AMERICA':'US','GREAT BRITAIN':'GB','CZECH REPUBLIC':'CZ','TURKEY':'TR','KOREA':'KR','CHINESE TAIPEI':'TW','PEOPLES REPUBLIC OF CHINA':'CN','HONG KONG':'HK'}))hosts.set(fold(name),thaiCountry(iso));
function showPlayerResults(select,players,active,selectedId,label){
 let list=select.nextElementSibling;
 if(!list||!list.classList.contains('player-results')){
  list=document.createElement('div');list.className='player-results';select.after(list);
  list.onclick=event=>{
   const button=event.target.closest('button[data-id]');
   if(button){select.value=button.dataset.id;select.dispatchEvent(new Event('change'))}
  };
 }
 select.hidden=active&&players.length>0;
 list.hidden=!select.hidden;
 if(list.hidden){list.replaceChildren();return}
 list.innerHTML=players.map(p=>'<button type="button" data-id="'+escapeHTML(p.id)+'" aria-pressed="'+(p.id===selectedId)+'">'+escapeHTML(label(p))+'</button>').join('');
}
function choices(i){
 const id=ids[i],select=$(id),query=fold($('q'+id).value);
 const region=$('country-'+id).value, min=$('min-'+id),max=$('max-'+id);
 const invalid=!min.validity.valid||!max.validity.valid||(min.value!==''&&max.value!==''&&min.valueAsNumber>max.valueAsNumber);
 const found=invalid?[]:currentRoster().filter(p=>{
  const code=regions[p.country];
  return (!region||region===code) && (!(min.value||max.value)||p.age!=null) && (!min.value||p.age>=min.valueAsNumber) && (!max.value||p.age<=max.valueAsNumber) &&
    (query.replace(/^#/,'')===String(p.rank)||fold([p.name,p.country,countryName(p.country),code?english.of(code):''].join(' ')).includes(query));
 });
 $('found-'+id).textContent=invalid?'ตรวจช่วงอายุอีกครั้ง':found.length+' คนที่เลือกได้';
 showPlayerResults(select,found,Boolean(region||min.value||max.value||query),selected[i].id,p=>p.name+' · '+rankText(p)+' · '+countryName(p.country)+' · '+(p.age==null?'ไม่ระบุอายุ':p.age+' ปี'));
 select.replaceChildren();
 if(!found.length){select.add(new Option('ไม่พบผู้เล่น',''));select.disabled=true;return;}
 select.disabled=false;
 if(!found.some(p=>p.id===selected[i].id))select.add(new Option('เลือกจากผลค้นหา ('+found.length+')',''));
 const fragment=document.createDocumentFragment();
 for(const p of found)fragment.append(new Option(rankText(p)+' · '+p.name+' · '+p.country+' · '+(p.age==null?'ไม่ระบุอายุ':p.age+' ปี'),p.id));
 select.append(fragment);select.value=String(selected[i].id);
 if(select.selectedIndex<0)select.selectedIndex=0;
}
function load(p){
 const key=year+'/'+p.bucket;
 if(!cache.has(key))cache.set(key,fetch((year===2025?'2025/':'')+'matches/'+p.bucket+'.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('data');return r.json()}).catch(e=>{cache.delete(key);throw e}));
 return cache.get(key).then(bucket=>bucket[p.id]);
}
const thaiRound={F:'ชิงชนะเลิศ',S:'รองชนะเลิศ',Q:'ก่อนรองฯ',QF:'ก่อนรองฯ',SF:'รองชนะเลิศ'};
const surface={CLAY:'คอร์ตดิน',GRASS:'คอร์ตหญ้า',HARD:'ฮาร์ดคอร์ต (พื้นแข็ง)',CARPET:'คอร์ตพรม'};
const monthNames=['มกราคม','กุมภาพันธ์','มีนาคม','เมษายน','พฤษภาคม','มิถุนายน','กรกฎาคม','สิงหาคม','กันยายน','ตุลาคม','พฤศจิกายน','ธันวาคม'];
const includeSurface=(row,kind)=>!kind||(kind==='OTHER'?!surface[row[3]]:row[3]===kind);
function surfacePanel(pair,data){
 const kinds=['CLAY','GRASS','HARD','CARPET'];
 if(data.some(d=>d.rows.some(r=>!surface[r[3]])))kinds.push('OTHER');
 const rows=kinds.map(kind=>{
  const cells=data.map(d=>{
   const subset=d.rows.filter(row=>includeSurface(row,kind)),[n,w,l,pct]=form({rows:subset});
   return '<td>'+n+' แมตช์<br><b>'+w+'–'+l+'</b> · '+pct+'</td>';
  });
  return '<tr><th>'+escapeHTML(surface[kind]||'อื่น ๆ / ไม่ระบุ')+'</th>'+cells.join('')+'</tr>';
 }).join('');
 return '<table class="breakdown"><caption>จำนวนแมตช์ · ชนะ–แพ้ · อัตราชนะ</caption><thead><tr><th>พื้นสนาม</th>'+pair.map(p=>'<th>'+escapeHTML(p.name)+'</th>').join('')+'</tr></thead><tbody>'+rows+'</tbody></table>';
}
const levelOrder=['Grand Slam','WTA Finals','WTA 1000','WTA 500','WTA 250','WTA 125','ITF W100','ITF W75','ITF W50','ITF W35','ITF W25','ITF W15'];
function sortLevels(a,b){const i=levelOrder.indexOf(a),j=levelOrder.indexOf(b);return (i<0?100:i)-(j<0?100:j)||a.localeCompare(b);}
function levelPanel(pair,data){
 const events=currentEvents(),levels=[...new Set(data.flatMap(d=>d.rows.map(r=>events[r[13]].level)))].sort(sortLevels);
 const result=levels.map(level=>'<tr><th>'+escapeHTML(level)+'</th>'+data.map((d,i)=>{
  const rows=d.rows.filter(r=>events[r[13]].level===level),[n,w,l,pct]=form({rows});
  return '<td><button type="button" class="drill-link" data-drill-player="'+pair[i].id+'" data-drill-level="'+escapeHTML(level)+'" aria-label="ดูแมตช์ '+escapeHTML(level)+' ของ '+escapeHTML(pair[i].name)+'"'+(!n?' disabled':'')+'>'+n+' แมตช์ · '+w+'–'+l+' · '+pct+'</button></td>';
 }).join('')+'</tr>').join('');
 return '<table class="breakdown"><caption>จำนวนแมตช์ · ชนะ–แพ้ · อัตราชนะ ในแต่ละระดับของฤดูกาลที่เลือก · คลิกจำนวนแมตช์ของผู้เล่นเพื่อดูรายละเอียด</caption><thead><tr><th>ระดับ</th>'+pair.map(p=>'<th>'+escapeHTML(p.name)+'</th>').join('')+'</tr></thead><tbody>'+result+'</tbody></table>';
}
function monthlyPanel(pair,data){
 const rows=monthNames.map((m,i)=>{
  const day=(year===2025?dates25:monthlyDates)[i],label=day?day.split('-').reverse().join('/'):i===10?'ยังไม่มีประกาศ':'ยังไม่ถึงเดือนนี้';
  const ranks=data.map(d=>{
   const v=d.monthly[i];let value=!day?'—':v>0?'#'+v:v===0?'ไม่มีอันดับ':'ไม่พบข้อมูล';
   const prev=i&&d.monthly[i-1];
   if(v>0&&prev>0&&v!==prev)value+=' <small>'+(v<prev?'↑':'↓')+Math.abs(prev-v)+'</small>';
   return '<td>'+value+'</td>';
  });
  return '<tr><th>'+m+'</th><td>'+label+'</td>'+ranks.join('')+'</tr>';
 }).join('');
 return window.RallybookRankHistory.placeholder(pair,{gender:'women',year})+'<details><summary>ตารางรายเดือนแบบเดิม</summary>'+rankChart(pair,data,year===2025?dates25:monthlyDates,escapeHTML)+'<table class="ranktable"><thead><tr><th>เดือน</th><th>วันที่ประกาศ</th>'+pair.map(p=>'<th>'+escapeHTML(p.name)+'</th>').join('')+'</tr></thead><tbody>'+rows+'</tbody></table><p class="hint">↑ อันดับดีขึ้น · ↓ อันดับลดลง เทียบกับเดือนก่อนหน้า</p></details>';
}
function form(d){
 const n=d.rows.length,w=d.rows.filter(m=>m[7]).length;
 return [n,w,n-w,n?(100*w/n).toFixed(1)+'%':'—'];
}
function rankedOpponents(rows){
 const ranks=rows.map(m=>m[6]).filter(Number.isFinite);
 return ranks.length?(ranks.reduce((a,b)=>a+b,0)/ranks.length).toFixed(1)+' ('+ranks.length+')':'—';
}
function playerRankCell(record,day,dates,monthly,liveNovember){
 let rank,label;
 if(record){
  rank=record[0];label=record[1]?'ประกาศ '+record[1]:'บันทึกของรายการ';
 }else{
  const i=dates.reduce((last,date,i)=>date&&date<=day&&Math.floor((Date.parse(day)-Date.parse(date))/86400000)<=((new Date(day).getUTCDay()+6)%7)&&!(liveNovember&&i===10)?i:last,-1);
  if(i>=0){
   rank=monthly?.[i];
   label='ประกาศ '+dates[i];
  }
 }
 return '<td class="opprank"><strong>'+(rank>0?'#'+Number(rank):rank===0?'ไม่มีอันดับ':'ไม่พบข้อมูล')+'</strong><small>'+escapeHTML(label||'')+'</small></td>';
}
function log(p,d,drillRows){
 const subset=d.rows.filter(row=>includeSurface(row,$('court').value)&&(!$('level').value||currentEvents()[row[13]]?.level===$('level').value));
 const visible=drillRows||subset;
 const rows=(drillRows?'':d.upcomingHTML||'')+visible.map(([date,index,event,surf,round,opponent,rank,win,score,end,opponentId,unranked,source,eventKey,venue,opponentAge,matchDate,rankDate,opponentCountry,recordSource,odds,ownRank])=>{
  const t=currentEvents()[eventKey]||{};const opponentBio=RallybookDaily.opponentBio('women',year,opponentId,matchDate||date,opponentAge,opponentCountry);
  const host=(regions[t.host]?thaiCountry(regions[t.host]):null)||hosts.get(fold(t.host||''))||(t.host||'').split(',').reverse().map(part=>hosts.get(fold(part))).find(Boolean)||t.host||'ไม่ระบุ';
  const purse=t.prize>0&&t.currency?(t.prefix||'')+compactPrize(t.prize,t.currency):'ไม่ระบุ';
  const money=t.url?'<a href="'+escapeHTML(t.url)+'" target="_blank" rel="noopener">'+escapeHTML(purse)+'</a>':escapeHTML(purse);
  const shownRank=rank?'#'+rank+(source==='weekly'?'*':''):source==='weekly_unranked'?'ไม่มีอันดับ*':source==='unranked'?'ไม่มีอันดับ':source==='no_record'?'ไม่พบอันดับ WTA':'ไม่ระบุ';
  const shortDate=iso=>iso.split('-').reverse().join('/');
  const ageBasis=matchDate?'วันแข่ง '+shortDate(matchDate):'วันเริ่มรายการ '+shortDate(date);
  const rankBasis=rankDate?'ประกาศ '+shortDate(rankDate):source==='event'||source==='unranked'?'บันทึกของรายการ':source==='no_record'?'ประวัติ WTA':'';
  return '<tr data-history-player="'+p.id+'" data-history-match="'+escapeHTML(eventKey+':'+index)+'"><td><a class="history-match-stats-link" href="'+escapeHTML(RallybookPlayerLinks.stats('women',year,p.id,eventKey+':'+index))+'" title="ดูสถิติของแมตช์นี้">'+escapeHTML(date)+'</a>'+'</td><td class="tour"><strong>'+escapeHTML(t.title||event)+'</strong><br>'+escapeHTML(host)+'<br><small>'+escapeHTML(t.level||'ไม่ระบุระดับ')+'</small></td><td class="money">'+money+(t.scope?'<br><small class="prize-scope">'+escapeHTML(t.scope)+'</small>':'')+'</td><td>'+escapeHTML(surface[surf]||surf||'ไม่ระบุ')+(venue==='I'?' · ในร่ม':venue==='O'?' · กลางแจ้ง':'')+'<br>'+escapeHTML(thaiRound[round]||round)+'</td>'+playerRankCell(ownRank,matchDate||date,year===2025?dates25:monthlyDates,d.monthly,false)+'<td class="oppname"><strong>'+opponentLink(opponentId,opponent)+'</strong><small>'+escapeHTML(countryName(opponentBio.country))+'</small></td><td class="oppage"><b>'+(opponentBio.age==null?'ไม่ระบุ':escapeHTML(opponentBio.age)+' ปี')+'</b><small>'+ageBasis+'</small></td>'+'<td class="opprank"><strong>'+escapeHTML(shownRank)+'</strong><small>'+rankBasis+'</small></td>'+RallybookOdds.cells(odds,{winner:win?1:2,date:matchDate||date,round,level:t.level})+'<td class="'+(win?'win':'loss')+'" style="color:'+(win?'#0057C2':'#C62828')+'">'+(win?'ชนะ':'แพ้')+'</td><td>'+escapeHTML(score)+(end==='R'?' (ถอนตัว)':'')+'</td></tr>';
 }).join('');
 const tableHTML=(rows?'<div class="scroll" tabindex="0"><table><thead><tr><th>เริ่มรายการ</th><th>ทัวร์นาเมนต์ / ประเทศ / ระดับ</th><th>เงินรางวัลรวม</th><th>พื้นสนาม / รอบ</th><th>อันดับ WTA ของ '+escapeHTML(p.name)+' ตอนแข่ง</th><th>ชื่อ / ประเทศคู่แข่ง</th><th>อายุคู่แข่ง</th><th>อันดับ WTA ของคู่แข่ง</th><th>ราคาผู้เล่นชนะ</th><th>ราคาคู่แข่งชนะ</th><th>ผล</th><th>สกอร์</th></tr></thead><tbody>'+rows+'</tbody></table></div>':!d.rows.length&&p.profileUrl?'<p>ยังไม่มีผลย้อนหลังในคลังนี้ · <a href="'+escapeHTML(p.profileUrl)+'" target="_blank" rel="noopener">เปิดโปรไฟล์ต้นทาง ↗</a></p>':'ไม่พบแมตช์ตามตัวกรองที่เลือก');
 if(drillRows)return tableHTML;
 return '<section class="log" id="log-'+p.id+'"><h3><a href="'+escapeHTML(RallybookPlayerLinks.stats('women',year,p.id))+'">'+escapeHTML(p.name)+'</a></h3><p><a href="'+escapeHTML(RallybookPlayerLinks.stats('women',year,p.id))+'">สถิติรายเซตของผู้เล่น ↗</a></p><p>'+visible.length+' แมตช์ที่จบแล้ว · เตรียมลงแข่ง '+(d.upcomingCount||0)+' แมตช์ · จาก '+d.rows.length+' แมตช์ในฤดูกาล · มีราคาจับคู่ได้ '+visible.filter(r=>RallybookOdds.available(r[20])).length+' แมตช์ · ยืนยันอันดับคู่แข่ง WTA '+visible.filter(m=>Number.isFinite(m[6])).length+' แมตช์'+' · <a href="https://www.wtatennis.com/players/'+p.id+'/'+encodeURIComponent(fold(p.name).replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,''))+'/matches">ดูโปรไฟล์ WTA ↗</a></p>'+(window.RallybookCareerMatches?window.RallybookCareerMatches.placeholder(p.explorerUrl||(currentRoster().find(x=>x.id===p.id)?.explorerUrl)||p.profileUrl,year,p.name,{surface:$('court').value,level:$('level').value}):'')+'<details class="legacy-history"'+(new URLSearchParams(location.search).get('match')?' open':'')+'><summary>ตารางอ้างอิงเดิม / กราฟสถิติเดี่ยว</summary>'+matchRankLine(visible,p.name,escapeHTML)+outcomeChart(visible,{playerId:p.id})+tableHTML+'</details>'+(window.RallybookCareer?window.RallybookCareer.placeholder(p.explorerUrl||p.profileUrl||(currentRoster().find(x=>x.id===p.id)?.explorerUrl),year,p.name):'')+'</section>';
}
async function render(){
 const seq=++epoch, pair=mode==='single'?selected.slice(0,1):[...selected];
 syncUrl();
 const summaryStats=document.createElement('div');
 summaryStats.className='profile-season-stats';
 summaryStats.textContent='กำลังโหลดผลการแข่งขัน…';
 $('summary').replaceChildren(...RallybookProfile.rows(pair,'women',year,countryName),summaryStats);
 $('logs').replaceChildren();$('monthly').replaceChildren();$('surfaces').replaceChildren();$('level-summary').replaceChildren();
 try{
  const data=await Promise.all(pair.map(load));if(seq!==epoch)return;
  await Promise.all(data.map(async(d,i)=>{try{const fixtures=await RallybookDaily.historyFixtures(pair[i],'women',year,{court:$('court').value,level:$('level').value});if(seq===epoch){d.upcomingHTML=fixtures.html;d.upcomingCount=fixtures.count}}catch{d.upcomingHTML='<tr><td colspan="12">โหลดคู่แข่งขันที่เตรียมลงแข่งไม่สำเร็จ โปรดลองใหม่</td></tr>';d.upcomingCount=0}}));if(seq!==epoch)return;
  try{const upcomingHTML=await RallybookDaily.playerPanels(pair,'women',year);if(seq!==epoch)return;document.getElementById('women-future').innerHTML=upcomingHTML;for(const p of pair)RallybookEntries.bind(document.getElementById('entry-women-'+p.id),p,'women');}catch{document.getElementById('women-future').textContent='โหลดแมตช์ล่วงหน้าไม่สำเร็จ';}

  const metrics=[
   ['อันดับ WTA',rankText],['คะแนน WTA',p=>p.points?.toLocaleString()??(p.rankStatus==='not_ranked'?'ไม่มีคะแนนในประกาศ':'ยังไม่ยืนยันคะแนน')],
   ...['แข่งในฐาน (แมตช์)','ชนะในฐาน','แพ้ในฐาน','อัตราชนะในฐาน'].map((label,i)=>[label,(_,d)=>form(d)[i]]),
   ['อันดับคู่แข่งเฉลี่ย (จำนวนแมตช์)',(_,d)=>rankedOpponents(d.rows)],
   ['แมตช์ที่มีราคาย้อนหลัง',(_,d)=>d.rows.filter(r=>RallybookOdds.available(r[20])).length+' / '+d.rows.length]
  ];
  summaryStats.innerHTML=metrics.map(([label,value])=>{
   const values=pair.map((p,i)=>'<strong>'+escapeHTML(value(p,data[i]))+'</strong>');
   return mode==='single'?'<div class="row solo"><span>'+label+'</span>'+values[0]+'</div>':'<div class="row">'+values[0]+'<span>'+label+'</span>'+values[1]+'</div>';
  }).join('');
  $('surfaces').innerHTML=surfacePanel(pair,data);
  $('level-summary').innerHTML=levelPanel(pair,data);
  $('monthly').innerHTML=monthlyPanel(pair,data);
  $('logs').innerHTML=compareMatchRankLines(pair,data.map(d=>({rows:d.rows.filter(row=>includeSurface(row,$('court').value)&&(!$('level').value||(currentEvents()[row[13]]?.level||'ไม่ระบุระดับ')===$('level').value))})),escapeHTML)+'<nav aria-label="ข้ามไปยังตารางแมตช์">'+pair.map(p=>'<a href="#log-'+p.id+'">'+escapeHTML(p.name)+' ↓</a>').join('')+'</nav>'+pair.map((p,i)=>log(p,data[i])).join('');
  window.RallybookCareer?.mount($('logs'));
  const historyReady=window.RallybookCareerMatches?.mount($('logs'));
  window.RallybookTennisHistory?.mount($('logs'),{gender:'women',year,pair,data,historyReady,events:currentEvents(),surface:$('court').value,level:$('level').value});
  RallybookPlayerLinks.focusHistory(document.getElementById('women-content'),'women');
  RallybookDrill.mount(document.getElementById('women-content'),pair,data,{table:(p,d,rows)=>log(p,d,rows),levelOf:r=>currentEvents()[r[13]]?.level||'ไม่ระบุระดับ',baseRows:d=>d.rows.filter(row=>includeSurface(row,$('court').value)&&(!$('level').value||(currentEvents()[row[13]]?.level||'ไม่ระบุระดับ')===$('level').value))});
 }catch{if(seq===epoch){summaryStats.textContent='โหลดข้อมูลไม่สำเร็จ ';const retry=document.createElement('button');retry.textContent='ลองอีกครั้ง';retry.onclick=render;summaryStats.append(retry)}}
}
ids.forEach((id,i)=>{
 $('country-'+id).onchange=()=>choices(i);
 for(const key of ['q'+id,'min-'+id,'max-'+id])$(key).oninput=()=>choices(i);
 $(id).onchange=()=>{const p=currentRoster().find(p=>p.id===Number($(id).value));if(!p)return;if(mode==='compare'&&p.id===selected[1-i].id)selected[1-i]=selected[i];selected[i]=p;$('q'+id).value='';ids.forEach((_,j)=>choices(j));render()};
 choices(i);
});
function changeSeason(initial=false){
 year=Number($('season').value);
 const roster=currentRoster();
 for(let i=0;i<2;i++)selected[i]=roster.find(p=>p.id===selected[i]?.id)||roster[i]||roster[0];
 document.getElementById('women-content').querySelectorAll('.year').forEach(el=>el.textContent=year);
 const rosterMeta=window.RallybookRosterMeta?.women;
 $('roster-note').textContent=year===2025?'ฐานประวัติฤดูกาล 2025 · ผู้เล่น '+roster.length.toLocaleString()+' คน · อันดับตามชุดข้อมูลปลายปี 2025':rosterMeta?'ฐานผู้เล่น '+roster.length.toLocaleString()+' คน รวมประวัติเดิม · ตรวจกลุ่มอันดับ 1–1,800 อัตโนมัติ · มีอันดับที่ประกาศ '+rosterMeta.rankedPlayers.toLocaleString()+' คน'+(rosterMeta.rankedPlayers<1800?' (ต้นทางยังประกาศไม่ถึง 1,800 คน)':' รวมอันดับเสมอ')+' · ประกาศ '+rosterMeta.rankDate+' · ตรวจล่าสุด '+rosterMeta.checkedOn:'ฐานผู้เล่น '+roster.length.toLocaleString()+' คน';
 $('age-date').textContent=year===2025?'31 ธ.ค. 2025':rosterMeta?.checkedOn||'1 พ.ย. 2026';
 $('level').replaceChildren(new Option('ทุกระดับรายการ',''));
 for(const level of [...new Set(Object.values(currentEvents()).map(e=>e.level))].sort(sortLevels))$('level').add(new Option(level,level));
 for(const [i,id] of ids.entries()){
  const box=$('country-'+id),prev=box.value;
  box.replaceChildren(new Option('ทุกประเทศ',''));
  for(const code of [...new Set(roster.map(p=>regions[p.country]).filter(Boolean))].sort((a,b)=>thaiCountry(a).localeCompare(thaiCountry(b),'th')))box.add(new Option(thaiCountry(code),code));
  if([...box.options].some(o=>o.value===prev))box.value=prev;
  choices(i);
 }
 showMode();
 if(initial===true){
  const query=new URLSearchParams(location.search);
  for(const id of ['court','level']){
   const value=query.get(id);
   if(value && [...$(id).options].some(o=>o.value===value))$(id).value=value;
  }
 }
 render();
}
$('court').onchange=render;$('level').onchange=render;$('season').onchange=()=>changeSeason();
document.getElementById('women-content').querySelectorAll('[name="viewmode"]').forEach(r=>r.onchange=()=>{
 mode=r.value;showMode();ids.forEach((_,i)=>choices(i));render();
});
const query=new URLSearchParams(location.search);
$('season').value=query.get('year')==='2025'?'2025':'2026';
mode=query.get('mode')==='single'?'single':'compare';
for(const [i,id] of ids.entries()){
 const p=players.find(p=>p.id===Number(query.get(id)));
 if(p)selected[i]=p;
}
if(mode==='compare' && selected[0].id===selected[1].id)selected[1]=players.find(p=>p.id!==selected[0].id);
changeSeason(true);
