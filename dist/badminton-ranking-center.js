(()=>{'use strict';
const TOP_RANK=200,PAGE_SIZE=100,DAY=86400000;
const categories={MS:'ชายเดี่ยว',WS:'หญิงเดี่ยว',MD:'ชายคู่',WD:'หญิงคู่',XD:'คู่ผสม'};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fold=s=>String(s??'').normalize('NFKC').toLowerCase().trim();
const rankInRange=(row,limit=TOP_RANK)=>Number.isSafeInteger(row?.rank)&&row.rank>=1&&row.rank<=limit;
function selectRows(rows,{query='',country='',top=TOP_RANK,sort='rank',direction=null}={}){
 const q=fold(query),limit=Number.isSafeInteger(top)&&top>0?Math.min(top,TOP_RANK):TOP_RANK;
 return rows.filter(r=>rankInRange(r,limit)&&(!q||fold([r.name,r.bwfId,r.country].join(' ')).includes(q))&&(!country||r.country===country)).sort((a,b)=>{
  const dir=direction==='desc'?-1:direction==='asc'?1:['rank','name','country'].includes(sort)?1:-1;
  const av=rankValue(a,sort),bv=rankValue(b,sort);
  const nulls=(av==null||av===''?1:0)-(bv==null||bv===''?1:0);
  return nulls||dir*(typeof av==='string'&&typeof bv==='string'?av.localeCompare(bv,'th'):(av??0)-(bv??0))||a.rank-b.rank||String(a.bwfId).localeCompare(String(b.bwfId));
 });
}
function rising(rows,field='monthChange',limit=10){return rows.filter(r=>Number.isFinite(r[field])&&r[field]>0).sort((a,b)=>b[field]-a[field]||a.rank-b.rank).slice(0,limit)}

function falling(rows,field='monthChange',limit=10){return rows.filter(r=>Number.isFinite(r[field])&&r[field]<0).sort((a,b)=>a[field]-b[field]||a.rank-b.rank).slice(0,limit)}
function countryStats(rows){
 const groups=new Map();for(const r of rows){const country=r.country||'ไม่ระบุ';if(!groups.has(country))groups.set(country,{country,count:0,top10:0,top100:0,points:0});const g=groups.get(country);g.count++;g.top10+=Number(r.rank<=10);g.top100+=Number(r.rank<=100);g.points+=r.points}
 return [...groups.values()].sort((a,b)=>b.count-a.count||a.country.localeCompare(b.country));
}
function countryHtml(rows){
 const groups=countryStats(rows),max=Math.max(1,...groups.map(g=>g.count));
 return '<h4>สรุปตามประเทศ · เฉพาะรายการที่กรอง</h4><table class="detail-table"><thead><tr><th>ประเทศ</th><th>จำนวน</th><th>Top 10</th><th>Top 100</th><th>คะแนนเฉลี่ย</th></tr></thead><tbody>'+groups.map(g=>'<tr><td>'+esc(g.country)+'</td><td>'+g.count+'</td><td>'+g.top10+'</td><td>'+g.top100+'</td><td>'+(g.points/g.count).toFixed(2)+'</td></tr>').join('')+'</tbody></table>'+groups.slice(0,15).map(g=>'<p>'+esc(g.country)+' · '+g.count+'<svg role="img" aria-label="'+esc(g.country+' '+g.count)+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="display:block;width:100%;height:10px"><rect width="300" height="10" fill="currentColor" opacity=".1"/><rect width="'+300*g.count/max+'" height="10" fill="#1767c5"/></svg></p>').join('');
}
function historyRows(doc,id,cutoff,limit=52){
 if(!doc||!Array.isArray(doc.dates)||!Object.hasOwn(doc.participants||{},id))return [];
 const values=new Map(doc.participants[id].filter(r=>Array.isArray(r)&&Number.isSafeInteger(r[1])&&r[1]>0&&Number.isSafeInteger(r[2])&&r[2]>=0).map(r=>[r[0],r]));
 return [...new Set(doc.dates)].filter(d=>/^\d{4}-\d{2}-\d{2}$/.test(d)&&d<=cutoff).sort().slice(-limit).map(date=>({date,rank:values.get(date)?.[1]??null,points:values.get(date)?.[2]??null}));
}
function historyChart(rows,field,title){
 const observed=rows.filter(r=>r[field]!==null);if(!observed.length)return '<h4>'+esc(title)+'</h4><p>ยังไม่มีข้อมูลที่ยืนยันได้ในช่วงนี้</p>';
 const w=Math.max(360,rows.length*68+55),max=Math.max(field==='rank'?2:1,...observed.map(r=>r[field])),y=v=>field==='rank'?25+115*(v-1)/(max-1):25+115*(1-v/max),x=i=>35+(i+.5)*(w-45)/rows.length;
 let svg='<svg role="img" aria-label="'+esc(title)+'" viewBox="0 0 '+w+' 180" style="width:100%;min-width:'+w+'px">',prev=null;
 rows.forEach((r,i)=>{const v=r[field],px=x(i);svg+='<text x="'+px+'" y="162" font-size="10" text-anchor="middle" fill="currentColor">'+esc(r.date.slice(5))+'</text>';if(v===null){prev=null;return}const py=y(v);if(prev)svg+='<line x1="'+prev.x+'" y1="'+prev.y+'" x2="'+px+'" y2="'+py+'" stroke="#1767c5"/>';svg+='<circle cx="'+px+'" cy="'+py+'" r="3" fill="#1767c5"/><text x="'+px+'" y="'+(py-6)+'" font-size="10" text-anchor="middle" fill="currentColor">'+v+'</text>';prev={x:px,y:py}});
 return '<h4>'+esc(title)+'</h4><p>'+observed.length+' / '+rows.length+' ประกาศ · '+(field==='rank'?'อันดับ 1 อยู่ด้านบน · ':'')+'เว้นช่วงที่ไม่พบข้อมูล</p><div style="overflow-x:auto">'+svg+'</svg></div>';
}

function safeSource(s){try{const u=new URL(s);return u.protocol==='https:'?u.href:null}catch{return null}}
const statKeys=['matches','wins','losses','winPct','opponentRankAvg','pricedMatches'];
const rankColumns=[['discipline','ชุดอันดับ BWF'],['rank','อันดับโลก'],['weekChange','เปลี่ยนจากสัปดาห์ก่อน'],['name','ชื่อนักกีฬา / คู่'],['country','ประเทศ'],['birthDate','วันเกิด'],['heightCm','ส่วนสูง (ซม.)'],['weightKg','น้ำหนัก (กก.)'],['handedness','มือถนัด'],['age','อายุ'],['points','คะแนน'],['matches','แข่งในคลัง'],['wins','ชนะ'],['losses','แพ้'],['winPct','ชนะ (%)'],['opponentRankAvg','อันดับคู่แข่งเฉลี่ย'],['pricedMatches','แมตช์ที่มีราคา'],['weekPoints','Δ คะแนนล่าสุด'],['monthChange','Δ อันดับเดือน'],['monthPoints','Δ คะแนนเดือน'],['source','แหล่งข้อมูล']];
function rankValue(row,key){return statKeys.includes(key)?row.archiveStats?.[key]:row[key]}
function memberIds(d,id){
 if(!Object.hasOwn(categories,d)||typeof id!=='string'||!/^[1-9][0-9]*(?:\+[1-9][0-9]*)?$/.test(id))return [];
 const ids=id.split('+');
 return ids.length===(d.endsWith('D')?2:1)&&new Set(ids).size===ids.length?ids.sort((a,b)=>a.length-b.length||a.localeCompare(b)):[];
}
function profileLinks(d,id){
 return memberIds(d,id).map(v=>'<br><small><a target="_blank" rel="noopener noreferrer" href="https://bwfbadminton.com/player/'+v+'">โปรไฟล์ BWF '+v+' ↗</a></small>').join('');
}
function sheets(doc,rows){
 return [{name:'BWF Ranking',rows:[['Discipline','Publication date','BWF ID','Name','Country','Rank','Points','Weekly reference date','Weekly rank change','Weekly points change','Monthly date','Monthly rank change','Monthly points change','Source','Archive matches','Wins','Losses','Win %','Mean opponent rank','Opponent rank sample','Verified priced matches'],...rows.map(r=>[doc.discipline,doc.date,r.bwfId,r.name,r.country,r.rank,r.points,(Object.hasOwn(doc,'weeklyDate')?doc.weeklyDate:doc.previousDate),r.weekChange,r.weekPoints,doc.monthlyDate,r.monthChange,r.monthPoints,r.source,...statKeys.slice(0,5).map(k=>rankValue(r,k)??null),r.archiveStats?.opponentRankSamples??null,rankValue(r,'pricedMatches')??null])]}];
}
function table(rows,doc={},sort='rank',direction='asc'){
 const num=v=>Number.isFinite(v)?v.toLocaleString('en-US',{maximumFractionDigits:1}):'—';
 const change=v=>Number.isFinite(v)?(v>0?'↑ +':v<0?'↓ ':'↔ ')+v:'—';
 const changeCell=v=>'<td style="color:'+(v<0?'#c53030':v>0?'#1767c5':'inherit')+'">'+esc(change(v))+'</td>';
 const sortable=new Set(['rank','name','country','points','weekChange','weekPoints','monthChange','monthPoints',...statKeys]);
 return '<table class="detail-table" style="min-width:1660px;width:100%;border-collapse:collapse"><thead><tr>'+rankColumns.map(([k,label])=>'<th scope="col"'+(k===sort?' aria-sort="'+(direction==='desc'?'descending':'ascending')+'" style="background:#dfead5"':'')+'>'+(sortable.has(k)?'<button type="button" data-rank-sort="'+k+'" style="background:none;border:0;color:inherit;font:inherit;text-align:left;padding:0">'+esc(label)+' '+(k===sort?(direction==='desc'?'↓':'↑'):'↕')+'</button>':esc(label))+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>{
 const url=safeSource(r.source),stats=r.archiveStats||{};
 const missing='<td>ยังไม่ยืนยัน</td>';
 return '<tr><td>'+esc(doc.discipline||'—')+'</td><td><strong>#'+esc(r.rank)+'</strong><br><small>ประกาศ '+esc(doc.date||'—')+'</small></td>'+changeCell(r.weekChange)+'<td style="background:#f4f8ec;min-width:220px"><button type="button" data-rank-participant="'+esc(r.bwfId)+'" style="display:flex;gap:10px;align-items:center;text-align:left;background:none;border:0;color:inherit;padding:4px"><span aria-hidden="true" style="display:grid;place-items:center;width:48px;height:58px;border-radius:6px;background:#e3ecdf;flex-shrink:0">🏸</span><span><strong style="text-decoration:underline">'+esc(r.name||r.bwfId)+'</strong><br><small>BWF '+esc(r.bwfId)+'</small></span></button>'+profileLinks(doc.discipline,r.bwfId)+'</td><td>'+esc(r.country||'—')+'</td>'+missing.repeat(5)+'<td>'+esc(num(r.points))+'</td>'+statKeys.map(k=>'<td>'+esc(num(stats[k]))+(k==='winPct'&&Number.isFinite(stats[k])?'%':'')+(k==='opponentRankAvg'&&Number.isFinite(stats[k])?' ('+esc(num(stats.opponentRankSamples))+')':'')+'</td>').join('')+changeCell(r.weekPoints)+changeCell(r.monthChange)+changeCell(r.monthPoints)+'<td>'+(url?'<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">ต้นทาง ↗</a>':'—')+'</td></tr>'
 }).join('')+'</tbody></table>'
}
function movementChart(rows,field,title){if(!rows.length)return '<h4>'+esc(title)+'</h4><p>ยังไม่มีตัวอย่างที่เปลี่ยนแปลงและเทียบได้</p>';const max=Math.max(1,...rows.map(r=>Math.abs(r[field])));return '<h4>'+esc(title)+'</h4>'+rows.map(r=>'<div style="margin:6px 0"><span>'+esc(r.name||r.bwfId)+' · #'+r.rank+'</span> <strong>'+(r[field]>0?'+':'')+r[field]+'</strong><svg role="img" aria-label="'+esc((r.name||r.bwfId)+' เปลี่ยน '+r[field]+' อันดับ')+'" viewBox="0 0 300 10" preserveAspectRatio="none" style="width:100%;height:10px;display:block"><rect width="300" height="10" fill="currentColor" opacity=".1"/><rect width="'+300*Math.abs(r[field])/max+'" height="10" fill="'+(r[field]<0?'#c53030':'#1767c5')+'"/></svg></div>').join('')}
// Schema-only planning catalog based on the public Badminton v2 reference.
 // This does not contain a provider response or initiate a request.
const srRankingFields=[
 ['ranking.name','ชื่อชุดอันดับ'],['ranking.type_id','Ranking Type ID'],['ranking.gender','เพศ / กลุ่ม'],['ranking.year','ปีอันดับ'],['ranking.week','สัปดาห์อันดับ'],
 ['competitor_ranking.rank','อันดับโลก'],['competitor_ranking.points','คะแนนสะสม'],
 ...['id','name','abbreviation','country','country_code','date_of_birth'].map((k,i)=>['competitor.'+k,['Sportradar Competitor ID','ชื่อผู้เล่น / คู่','ชื่อย่อ','ประเทศ','รหัสประเทศ','วันเกิด'][i]]),
 ...['id','name','abbreviation','country','country_code','date_of_birth'].map((k,i)=>['competitor.players.player.'+k,['Member ID','ชื่อสมาชิก','ชื่อย่อสมาชิก','ประเทศสมาชิก','รหัสประเทศสมาชิก','วันเกิดสมาชิก'][i]])
];
const srCatalog=[
 {id:'ranking',name:'World Ranking',feeds:['rankings'],fields:srRankingFields,notes:'19 ช่องตามเอกสาร · สมาชิกประเภทคู่เป็นรายการซ้อน ไม่ใช้ ID ของคู่แทน ID บุคคล · ปีและสัปดาห์ไม่ใช่วันที่ประกาศจริง'},
 {id:'profile',name:'Player / Pair Profile',feeds:['competitor-profile','season-competitors','competitor-merge-mappings'],fields:[...srRankingFields.slice(7),['category.id','Category ID'],['category.name','กลุ่มการแข่งขัน'],['category.country_code','รหัสประเทศกลุ่ม'],['sport.id','Sport ID'],['sport.name','ชื่อกีฬา'],['merged_id / retained_id','การเปลี่ยนรหัสผู้เล่น']],notes:'แยกโปรไฟล์บุคคลและคู่ · BWF ID ต้องมีหลักฐานเชื่อมโยงต่างหาก'},
 {id:'daily',name:'Daily Matches / Live',feeds:['daily-summaries','live-summaries','sport-event-summary','season-summaries'],fields:[['sport_event.id','Match ID'],['start_time','เวลาเริ่ม'],['start_time_confirmed','ยืนยันเวลา'],['resume_time','เวลาเริ่มใหม่'],['replaced_by','แมตช์ทดแทน'],['competition.id / name / gender / type / parent_id','รายการและประเภท'],['season.id / name / year','ฤดูกาล'],['stage / round / groups','รอบและกลุ่ม'],['competitors[]','ผู้เล่น A/B และสมาชิกคู่'],['competitor.qualifier / virtual','ฝั่งและสถานะ TBD'],['coverage.live','ความครอบคลุมสด'],['status / match_status','สถานะ'],['home_score / away_score','ผลรวม'],['winner_id / winning_reason','ผู้ชนะและเหตุผล'],['scout_abandoned','ยุติการรายงาน'],['period_scores.number / type / home_score / away_score','เกม 1–3 ตามข้อมูลจริง'],['venue','สนาม']],notes:'ใช้ Match ID ไม่จับคู่ด้วยชื่ออย่างเดียว · ไม่ใช่ราคาจากเจ้ามือ'},
 {id:'history',name:'Match History / H2H',feeds:['competitor-summaries','competitor-vs-competitor'],fields:[['competitor_id / competitor2_id','รหัสผู้เล่นที่ใช้ค้น'],['sport_event.id / start_time','แมตช์และเวลา'],['competition / season / stage / round','รายการและรอบ'],['competitors[]','คู่แข่งขัน'],['sport_event_status / period_scores','ผลรวมและผลแต่ละเกม'],['winner_id / winning_reason','ผลชนะและเหตุผล']],notes:'Competitor Summaries ระบุ 30 แมตช์ล่าสุดที่จบแล้วและรายการล่วงหน้า ไม่ใช่ประวัติทั้งหมด'},
 {id:'tournament',name:'Tournament / Calendar',feeds:['competitions','competition-info','competition-seasons','seasons','season-info','season-competitors'],fields:[['competition.id / parent_id / name','รหัสรายการ ชื่อ และรายการหลัก'],['competition.gender / type','เพศและประเภท'],['category.id / name / country_code','กลุ่มและประเทศ'],['season.id / competition_id / name / year','ฤดูกาล'],['season.start_date / end_date / disabled','ช่วงวันและสถานะ'],['stage.start_date / end_date / order / phase / type / year','รอบแข่งขัน'],['venue.id / name / city_id / city_name','สนามและเมือง'],['venue.country_code / country_name / timezone / map_coordinates','ที่ตั้ง'],['venue.capacity / reduced_capacity / reduced_capacity_max / changed','ความจุและการเปลี่ยนสนาม']],notes:'ฤดูกาลสูงสุด 3 ฤดูกาลต่อรายการตามเอกสาร · ไม่ยืนยันเงินรางวัลหรือระดับ BWF'},
 {id:'bracket',name:'Draw / Season Standings',feeds:['season-links','season-standings'],fields:[['season / stage / round / group','ฤดูกาล รอบ กลุ่ม'],['cup round links / event IDs','เส้นทางสายแข่งขัน'],['standing.competitor','นักกีฬา / คู่'],['rank / change / played / win / loss / draw','อันดับกลุ่มและผล'],['goals_for / goals_against / goals_diff','คะแนนได้เสียและผลต่าง'],['points / current_outcome','คะแนนกลุ่มและผลผ่านรอบ'],['tie_break_rule / type / round','กฎตัดสินและประเภทตาราง']],notes:'อันดับกลุ่มไม่ใช่อันดับโลก BWF · ใช้เมื่อรายการมีตารางกลุ่ม'},
 {id:'timeline',name:'Match Timeline / Data Updates',feeds:['sport-event-timeline','live-timelines','live-timelines-delta','sport-events-created','sport-events-updated','sport-events-removed'],fields:[['sport_event.id / start_time','แมตช์และเวลา'],['timeline events','เหตุการณ์ระหว่างแข่งตาม Coverage'],['timeline event home_score / away_score','คะแนนตามเหตุการณ์'],['created_at / updated_at','เวลาสร้าง / แก้ไข'],['removed event ID','แมตช์ที่ถูกลบ']],notes:'ใช้ตามระดับ Coverage · Push Events ต้องตรวจสิทธิ์ผลิตภัณฑ์แยก'},
 {id:'probability',name:'Probability reference',feeds:['season-probabilities'],fields:[['market.name','ชนิดข้อมูลความน่าจะเป็น'],['outcome.name','ผลลัพธ์'],['outcome.probability','ความน่าจะเป็น (%)']],notes:'เป็นข้อมูลอ้างอิงตามเอกสาร ไม่ใช่ราคา bookmaker · ไม่เปิดใช้กับระบบเดิมพัน'},
 {id:'derived',name:'Calculated / Additional Fields',feeds:[],fields:[['age','อายุจากวันเกิดที่ยืนยันได้'],['weekly / monthly rank movement','คำนวณจากประกาศที่มีสิทธิ์เก็บ'],['matches / W / L / win%','คำนวณจากผลที่ยืนยันในช่วงที่เลือก'],['game win rate / point differential','คำนวณจากผลรายเกมที่ครบ'],['opponent rank at match date','ต้องมีประวัติอันดับก่อนแข่งและตัวตนที่ยืนยัน'],['BWF member ID / photo / height / weight / handedness','ต้องใช้แหล่งอื่นที่ได้รับอนุญาต'],['prize money / BWF level / bookmaker odds','ไม่ยืนยันในชุด API นี้']],notes:'ไม่ใช่ฟิลด์ตรงจาก Rankings API · ไม่มีข้อมูลให้แสดงเป็นค่าว่าง ไม่ใช้ศูนย์แทน'}
];
function sportradarCatalogHtml(id='ranking'){
 const g=srCatalog.find(v=>v.id===id)||srCatalog[0];
 const refs=g.feeds.map(f=>'<a href="https://developer.sportradar.com/badminton/reference/badminton-'+esc(f)+'" target="_blank" rel="noopener noreferrer">'+esc(f)+' ↗</a>').join(' · ');
 return '<p><strong>'+esc(g.name)+'</strong> · '+g.fields.length+' รายการฟิลด์ / กลุ่มฟิลด์ตามแผน</p><p>'+esc(g.notes)+'</p>'+(refs?'<p>'+refs+'</p>':'')+'<div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>ลำดับ</th><th>API field / group</th><th>Column / รายละเอียด</th><th>สถานะ</th></tr></thead><tbody>'+g.fields.map(([path,label],i)=>'<tr><td>'+(i+1)+'</td><td><code>'+esc(path)+'</code></td><td>'+esc(label)+'</td><td>'+esc(g.id==='derived'?'คำนวณ / ต้องมีหลักฐานเพิ่ม':'ตามเอกสาร · ยังไม่ยืนยันข้อมูลจริง')+'</td></tr>').join('')+'</tbody></table></div>';
}
function sportradarCatalogPanel(){
 return '<details id="sportradar-field-catalog"><summary>Sportradar Badminton · Data Field Catalog / แผนคอลัมน์และหน้าเพจ</summary><p>Schema จากเอกสารสาธารณะเท่านั้น · ไม่มีข้อมูล Trial จริงในเว็บไซต์ · การมี endpoint ไม่รับประกันสิทธิ์หรือความครบถ้วนของบัญชีนี้</p><p>Free Trial ใช้ประเมินภายในเท่านั้น ยังไม่เปิดเก็บหรือแสดงข้อมูลบน Rallybook · <a href="https://developer.sportradar.com/badminton/reference/badminton-overview" target="_blank" rel="noopener noreferrer">API Overview ↗</a> · <a href="https://developer.sportradar.com/badminton/reference/badminton-statistics-summary" target="_blank" rel="noopener noreferrer">Statistics Summary ↗</a></p><label>กลุ่มข้อมูล / หน้าเพจ<select data-k="sr-catalog">'+srCatalog.map(g=>'<option value="'+g.id+'">'+esc(g.name)+'</option>').join('')+'</select></label><div data-k="sr-catalog-result">'+sportradarCatalogHtml()+'</div></details>';
}

function columnCompleteness(rows){
 const text=v=>typeof v==='string'&&v.trim()!=='';
 const integer=v=>Number.isSafeInteger(v)&&v>=0;
 const positive=v=>integer(v)&&v>0;
 const finite=v=>Number.isFinite(v)&&v>=0;
 const numberChange=v=>Number.isSafeInteger(v);
 const definitions=[
  ['BWF ID',r=>text(r.bwfId)],
  ['ชื่อนักกีฬา / คู่',r=>text(r.name)],
  ['ประเทศ',r=>text(r.country)],
  ['อันดับโลก',r=>positive(r.rank)],
  ['คะแนนสะสม',r=>integer(r.points)],
  ['แหล่งข้อมูล',r=>!!safeSource(r.source)],
  ['Δ อันดับสัปดาห์',r=>numberChange(r.weekChange)],
  ['Δ คะแนนสัปดาห์',r=>numberChange(r.weekPoints)],
  ['Δ อันดับเดือน',r=>numberChange(r.monthChange)],
  ['Δ คะแนนเดือน',r=>numberChange(r.monthPoints)],
  ['แมตช์ในคลัง',r=>integer(r.archiveStats?.matches)],
  ['ชนะ',r=>integer(r.archiveStats?.wins)],
  ['แพ้',r=>integer(r.archiveStats?.losses)],
  ['ชนะ (%)',r=>finite(r.archiveStats?.winPct)&&r.archiveStats.winPct<=100],
  ['อันดับคู่แข่งเฉลี่ย',r=>finite(r.archiveStats?.opponentRankAvg)&&r.archiveStats.opponentRankAvg>=1&&positive(r.archiveStats?.opponentRankSamples)],
  ['แมตช์ที่มีราคา',r=>integer(r.archiveStats?.pricedMatches)]
 ];
 const total=rows.length;
 return definitions.map(([label,test])=>{
  const present=rows.filter(test).length;
  return {label,present,missing:total-present,total,pct:total?100*present/total:null};
 }).concat(['รูปนักกีฬา','วันเกิด','ส่วนสูง','น้ำหนัก','มือถนัด','อายุ'].map(label=>({label,present:null,missing:null,total:null,pct:null,unsupported:true})));
}
function completenessHtml(rows,doc){
 if(!doc)return '<p>ยังไม่มีชุดอันดับที่โหลดได้ · ไม่สามารถคำนวณ % ความครบถ้วน</p><p>ไม่มีข้อมูล Sportradar Production ในระบบ</p>';
 const metrics=columnCompleteness(rows),fmt=v=>v===null?'—':String(v);
 return '<p>ประกาศ '+esc(doc.date)+' · '+esc(doc.discipline)+' · ตัวหาร '+rows.length+' รายการที่ผ่านตัวกรอง ไม่ใช่จำนวนอันดับทั่วโลกหรือ Coverage ของ API</p>'+
 (!rows.length?'<p>ไม่พบรายการในขอบเขตนี้ · % ไม่สามารถคำนวณได้</p>':'')+
 '<div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>Column</th><th>มีข้อมูล</th><th>ขาดข้อมูล</th><th>จำนวนที่ตรวจ</th><th>% ความครบถ้วน</th></tr></thead><tbody>'+metrics.map(m=>'<tr><td>'+esc(m.label)+'</td><td>'+fmt(m.present)+'</td><td>'+fmt(m.missing)+'</td><td>'+fmt(m.total)+'</td><td>'+(m.unsupported?'ยังไม่รองรับการยืนยัน':m.pct===null?'—':m.pct.toFixed(2)+'%')+(m.pct===null?'':'<progress max="100" value="'+m.pct+'" style="display:block;width:100%" aria-label="'+esc(m.label)+'"></progress>')+'</td></tr>').join('')+'</tbody></table></div><p>นับค่าศูนย์จริงเป็นข้อมูลที่มี · ค่าว่างไม่ใช่ศูนย์ · ช่องที่ยังไม่รองรับจะไม่ถูกนับเป็น 0% · ข้อมูลที่มีอยู่ไม่ยืนยันความถูกต้องของทุกแถวหรือรับประกันว่าผู้ให้บริการรายอื่นเติมได้</p><p><a href="badminton-api-budget.html">API Budget Control ↗</a> · ใช้ตรวจสอบขอบเขตข้อมูลขาดก่อนพิจารณาแพ็กเกจในอนาคต</p>';
}
const rankingCsvHeader='publishedDate,discipline,bwfId,participantKey,rank,points,source,name,country';
function importGuideHtml(){
 const fields=[
 ['publishedDate','วันที่ประกาศจริง YYYY-MM-DD ไม่ใช่วันที่ดาวน์โหลด'],
 ['discipline','MS / WS / MD / WD / XD'],
 ['bwfId','เดี่ยว: รหัส BWF จริง · คู่: รหัสสมาชิกจริงสองคนคั่นด้วย +'],
 ['participantKey','เว้นว่างได้จนกว่าจะมีหลักฐานเชื่อมตัวตนกับคลังแมตช์'],
 ['rank','อันดับจำนวนเต็มตั้งแต่ 1'],
 ['points','คะแนนจำนวนเต็มตั้งแต่ 0'],
 ['source','HTTPS ของแหล่ง BWF ที่อนุญาต ไม่มี key หรือ query string'],
 ['name','ชื่อจากต้นทาง (ไม่บังคับ)'],
 ['country','ประเทศจากต้นทาง (ไม่บังคับ)']
 ];
 const template='data:text/csv;charset=utf-8,'+encodeURIComponent('\uFEFF'+rankingCsvHeader+'\r\n');
 return '<details><summary>เริ่มนำเข้า Ranking ครั้งแรก · CSV Template &amp; Preflight</summary><p>ใช้เฉพาะไฟล์ที่ได้รับสิทธิ์เก็บและเผยแพร่จริงจากเจ้าของข้อมูล ไม่ส่ง API Key หรือไฟล์ที่ไม่มีสิทธิ์เผยแพร่เข้า repository สาธารณะ</p><p><a download="bwf-ranking-template.csv" href="'+esc(template)+'">ดาวน์โหลด CSV Template (เฉพาะหัวคอลัมน์)</a> · ไม่มีข้อมูลตัวอย่างที่อาจถูกเข้าใจว่าเป็นอันดับจริง</p><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>CSV Column</th><th>ข้อมูลที่ต้องเตรียม</th></tr></thead><tbody>'+fields.map(([k,v])=>'<tr><td><code>'+esc(k)+'</code></td><td>'+esc(v)+'</td></tr>').join('')+'</tbody></table></div><h4>ขั้นตอนบนเครื่องส่วนตัว</h4><ol><li>ขอสิทธิ์และไฟล์จาก BWF ตรวจวันที่ประกาศและรหัสจริงให้ครบทั้ง 5 ประเภทในวันเดียวกัน</li><li>เปิด terminal ที่โฟลเดอร์ Rallybook หลังอัปเดต main แล้วตรวจไฟล์โดยไม่เขียนฐานข้อมูล</li><li><code>python scripts/badminton-ranking.py official.csv --weekly-inbox --authorized --preflight</code></li><li>ตรวจผล <code>validated_not_imported</code>, <code>weeklyFiveCategories</code> และจำนวนรายประเภทก่อนทำต่อ</li><li>เมื่อยืนยันสิทธิ์เผยแพร่แล้ว จึงเตรียม JSON ในโฟลเดอร์นอก repo เพื่อทบทวนก่อนนำเข้า inbox จริง</li><li><code>python scripts/badminton-ranking.py official.csv --weekly-inbox --authorized --inbox-folder ../approved-ranking-export</code></li></ol><p>คำสั่งเป็นแนวทางให้ผู้ดูแลรันเอง ไม่ใช่การอัปโหลดจากหน้าเว็บ · เปลี่ยนชื่อไฟล์ตามจริง · Preflight ตรวจโครงสร้างและข้อมูลขัดแย้งเท่านั้น ไม่ยืนยันความถูกต้องของอันดับหรือสิทธิ์ทางกฎหมาย</p><p>เมื่อได้รับอนุญาตให้เผยแพร่และทบทวนแล้ว จึงนำไฟล์ JSON เข้า <code>data/badminton-ranking-inbox/</code> ตามกระบวนการเดิม ไม่เปิด API เสียเงินอัตโนมัติ</p></details>';
}
function officialSourcesHtml(){
 return '<section aria-label="แหล่งข้อมูลทางการ BWF"><h4>แหล่งข้อมูลหลัก BWF</h4><p><a href="https://bwfbadminton.com/" target="_blank" rel="noopener noreferrer">BWF Official Website ↗</a> · <a href="https://bwfbadminton.com/rankings/" target="_blank" rel="noopener noreferrer">BWF World Ranking ↗</a> · <a href="https://bwf.tournamentsoftware.com/" target="_blank" rel="noopener noreferrer">BWF Tournament Software ↗</a> · <a href="https://extranet-api.bwf.sport/" target="_blank" rel="noopener noreferrer">BWF Data API ↗</a></p><p>ลิงก์อ้างอิงต้นทาง ไม่ใช่สถานะเชื่อมต่อ API · อันดับใหม่เข้าระบบเมื่อมีไฟล์ประกาศที่ได้รับอนุญาต · ไม่สร้างอันดับจากชื่อหรือข่าว</p>'+importGuideHtml()+'</section><section aria-label="แหล่งอันดับเสริม"><h4>Badminton Statistics — Unified Rankings (ไม่ใช่อันดับ BWF ทางการ)</h4><p><a href="https://www.badmintonstatistics.net/Rankings" target="_blank" rel="noopener noreferrer">ดูอันดับและคะแนนสะสมจาก Badminton Statistics ↗</a> · ใช้ตรวจสอบข้อมูลเสริม แยกจากอันดับโลก BWF และ Ranking Predictor · ยังไม่เชื่อมข้อมูลเข้าอันดับผู้เล่น A/B อัตโนมัติ</p></section>';
}
function incrementalHealth(h,now=Date.now()){
 const n=v=>Number.isSafeInteger(v)&&v>=0;
 if(h?.mode!=='incremental_inbox')return {state:'unavailable'};
 const ts=typeof h.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(h.checkedAt)?Date.parse(h.checkedAt):NaN;
 const fresh=Number.isFinite(ts)&&ts<=now&&now-ts<=3600000;
 const rejected=Array.isArray(h.rejected)?h.rejected.length:null;
 const fields=['files','acceptedFiles','checkedFiles','unchangedFiles','pendingNewFiles','deferredRecheckFiles','newObservations','storedObservations'];
 if(!fields.every(k=>n(h[k]))||!n(rejected)||h.checkedFiles>h.files||h.unchangedFiles>h.checkedFiles||h.acceptedFiles+rejected+h.pendingNewFiles!==h.files||h.deferredRecheckFiles!==Math.max(0,h.files-h.checkedFiles-h.pendingNewFiles)||h.newObservations>h.storedObservations)return {state:'invalid'};
 const counts=Object.fromEntries(fields.map(k=>[k,h[k]]));
 const state=!fresh?'stale':h.status==='failed'?'failed':h.pendingNewFiles||rejected?'attention':!h.files?'waiting_source':h.newObservations?'new_data':h.deferredRecheckFiles?'rotating':'up_to_date';
 return {state,...counts,rejected,fresh,receiptReset:h.receiptReset===true,backupRestored:h.backupRestored===true,backupStatus:h.backupStatus,backupGeneration:h.backupGeneration,integrityStatus:h.integrityStatus,recoveredObservations:n(h.recoveredObservations)?h.recoveredObservations:null};
}
function incrementalHealthHtml(h,now){
 const r=incrementalHealth(h,now);
 if(r.state==='unavailable')return '<p>Incremental Update · ยังไม่มีรายงานรุ่นใหม่ (ไม่ใช่การยืนยันว่าระบบไม่ทำงาน)</p>';
 if(r.state==='invalid')return '<p role="status">Incremental Update · รายงานไม่ครบหรือยอดรวมไม่ตรงกัน · ต้องตรวจสอบ</p>';
 const labels={stale:'รายงานเก่า / เวลาไม่ถูกต้อง',failed:'ตรวจสอบไม่สำเร็จ',attention:'มีไฟล์รอตรวจหรือไฟล์ไม่ผ่าน',waiting_source:'รอไฟล์ต้นทางที่ได้รับอนุญาต',new_data:'มีอันดับใหม่ในรอบล่าสุด',rotating:'ทยอยตรวจไฟล์เดิมตามคิว',up_to_date:'ตรวจไฟล์ในคิวครบ ไม่มีอันดับใหม่'};
 const items=[['ไฟล์ใน Inbox',r.files],['ตรวจรอบนี้',r.checkedFiles],['เนื้อหาเดิม ข้ามนำเข้าซ้ำ',r.unchangedFiles],['ไฟล์ผ่าน (สถานะล่าสุดที่ทราบ)',r.acceptedFiles],['ไม่ผ่าน (สถานะล่าสุดที่ทราบ)',r.rejected],['ไฟล์ใหม่รอตรวจ',r.pendingNewFiles],['ไฟล์เดิมรอตรวจรอบถัดไป',r.deferredRecheckFiles],['อันดับใหม่รอบนี้',r.newObservations],['อันดับสะสม',r.storedObservations]];
 return '<details open><summary>Automatic Incremental Update · '+esc(labels[r.state]||r.state)+'</summary><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>Indicator</th><th>จำนวน</th></tr></thead><tbody>'+items.map(([k,v])=>'<tr><td>'+esc(k)+'</td><td>'+v+'</td></tr>').join('')+'</tbody></table></div><p>ไฟล์ใหม่มาก่อน และหมุนเวียนตรวจไฟล์เดิม/ไฟล์ไม่ผ่านในรอบถัดไป · ไฟล์ที่ผ่านเป็นผลตรวจล่าสุดที่บันทึกไว้ ไม่ใช่ยืนยันว่าตรวจซ้ำทั้งหมดในรอบนี้</p><p>หากยังรอแหล่งข้อมูล ต้องมีไฟล์ BWF ที่ได้รับอนุญาตก่อน · ไม่ใช่การเชื่อมต่อ API โดยตรง · ไม่ต้องสั่งกู้คืนรายวันเมื่อไฟล์ใหม่เข้าระบบแล้ว</p>'+(r.integrityStatus==='restored_history'?'<p role="status">กู้คืนประวัติอันดับที่ขาดหาย · จำนวนรายการ '+(r.recoveredObservations??'—')+'</p>':r.integrityStatus==='consistent'?'<p>Data Integrity · สอดคล้องกับ Backup ที่ตรวจสอบแล้ว (ไม่ใช่ความครบถ้วนของ BWF ทั้งหมด)</p>':r.integrityStatus==='no_verified_backup'?'<p>Data Integrity · ยังไม่มี Backup ที่ยืนยันเพื่อเปรียบเทียบ</p>':'')+(r.backupRestored?'<p role="status">กู้คืนคลังอันดับจาก Backup ที่ตรวจสอบแล้วในรอบล่าสุด'+(r.backupGeneration==='previous'?' (สำเนารุ่นก่อนหน้า)':r.backupGeneration==='latest'?' (สำเนาล่าสุด)':'')+' · อันดับอาจเก่ากว่าข้อมูลก่อนเสียหาย</p>':'')+(['verified','updated','failed','empty_archive'].includes(r.backupStatus)?'<p>Ranking Backup · '+esc({verified:'ตรวจสอบสำเนาแล้ว',updated:'บันทึกสำเนาใหม่',failed:'สร้างสำเนาไม่สำเร็จ',empty_archive:'ยังไม่มีอันดับสำหรับสำรอง'}[r.backupStatus])+'</p>':'')+(r.receiptReset?'<p role="status">ซ่อมคิวตรวจสอบอัตโนมัติในรอบล่าสุด · เก็บประวัติอันดับเดิมไว้</p>':'')+(r.rejected?'<p>ไฟล์ไม่ผ่านจะถูกตรวจใหม่ตามคิว หากขัดแย้งต้องแก้ข้อมูลต้นทางโดยไม่เขียนทับอันดับที่ยืนยันแล้ว</p>':'')+'</details>';
}
// Historical aggregate observation from the completed live job, not a current health claim.
const freeSourceEvidence=Object.freeze({"schema":1,"scope":"public_example_connection_only","checkedAt":"2026-12-08T01:54:02.974462+00:00","requestedIds":2,"requestsAttempted":2,"lookup":"response_valid","profile":"response_valid","candidateCount":2,"profileFieldCount":8,"profileFieldTotal":8,"runId":47966295934,"jobId":147140981702});
function freeSourceEvidenceHtml(e,now=Date.now()){
 const n=v=>Number.isSafeInteger(v)&&v>=0;
 const at=typeof e?.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(e.checkedAt)?Date.parse(e.checkedAt):NaN;
 if(e?.schema!==1||e.scope!=='public_example_connection_only'||!Number.isFinite(at)||at>now||e.lookup!=='response_valid'||e.profile!=='response_valid'||e.requestsAttempted!==2||!n(e.requestedIds)||!e.requestedIds||!n(e.candidateCount)||!e.candidateCount||e.candidateCount>e.requestedIds||e.profileFieldTotal!==8||!n(e.profileFieldCount)||e.profileFieldCount>8||!n(e.runId)||!e.runId||!n(e.jobId)||!e.jobId)return '<p>ยังไม่มีหลักฐานทดสอบ Wikidata ที่ตรวจสอบได้</p>';
 const local=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'medium'}).format(new Date(at));
 return '<details open><summary>Wikidata · ผลทดสอบการเชื่อมต่อจริงครั้งล่าสุดที่บันทึก</summary><p>ทดสอบ '+esc(local)+' (เวลาไทย) · ค้นหา ID และอ่าน Profile สำเร็จ</p><p>รหัสตัวอย่างที่พบ '+e.candidateCount+' / '+e.requestedIds+' · ฟิลด์ใน Profile ตัวอย่างหนึ่งราย '+e.profileFieldCount+' / '+e.profileFieldTotal+' · เรียก '+e.requestsAttempted+' ครั้ง</p><p><a href="https://github.com/pirat038038-BOAT/rallybook/actions/runs/'+e.runId+'/job/'+e.jobId+'" target="_blank" rel="noopener noreferrer">หลักฐาน GitHub Actions</a></p><p>เป็นผลทดสอบในอดีตจากตัวอย่างเท่านั้น ไม่ใช่สถานะ API ปัจจุบัน ไม่ใช่ความครบถ้วนของนักกีฬาทั้งหมดหรืออันดับ BWF และยังไม่ยืนยันการเปิด Scheduler</p></details>';
}
const unifiedSourceEvidence=Object.freeze({schema:1,scope:'historical_unified_view_only',checkedAt:'2026-12-08T15:14:51.885856+00:00',earliestVisibleDate:'1990-01-01',latestVisibleDate:'2025-05-05',selectedViewDate:'2025-05-05',dateOptions:1801,accepted:25,rejected:0,categoryCounts:Object.freeze({MS:25,WS:0,MD:0,WD:0,XD:0}),requestsAttempted:1,officialBwf:false,publicationEnabled:false,publishedDate:null,runId:48091151412});
function unifiedSourceEvidenceHtml(e,now=Date.now()){
 const integer=v=>Number.isSafeInteger(v)&&v>=0;
 const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(Date.parse(v)).toISOString().slice(0,10)===v;
 const at=typeof e?.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(e.checkedAt)?Date.parse(e.checkedAt):NaN;
 const keys=['MS','WS','MD','WD','XD'];
 if(e?.schema!==1||e.scope!=='historical_unified_view_only'||!Number.isFinite(at)||at>now||!day(e.earliestVisibleDate)||!day(e.latestVisibleDate)||!day(e.selectedViewDate)||e.earliestVisibleDate>e.selectedViewDate||e.selectedViewDate>e.latestVisibleDate||!integer(e.dateOptions)||!e.dateOptions||!integer(e.accepted)||!e.accepted||!integer(e.rejected)||e.requestsAttempted!==1||e.officialBwf!==false||e.publicationEnabled!==false||e.publishedDate!==null||!integer(e.runId)||!e.runId||!keys.every(k=>integer(e.categoryCounts?.[k]))||keys.reduce((n,k)=>n+e.categoryCounts[k],0)!==e.accepted)return '<p>ยังไม่มีหลักฐานช่วงวันที่ Unified Rankings ที่ตรวจสอบได้</p>';
 const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(at));
 if(e.latestVisibleDate>today)return '<p>ยังไม่มีหลักฐานช่วงวันที่ Unified Rankings ที่ตรวจสอบได้</p>';
 const age=(Date.parse(today)-Date.parse(e.latestVisibleDate))/86400000;
 const local=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'medium'}).format(new Date(at));
 return '<details open><summary>Badminton Statistics · ผลตรวจชุดอันดับย้อนหลัง</summary><p>ตรวจจริง '+esc(local)+' (เวลาไทย) · วันที่เลือก '+esc(e.selectedViewDate)+' · ช่วงตัวเลือกวันที่ '+esc(e.earliestVisibleDate)+' ถึง '+esc(e.latestVisibleDate)+' · '+e.dateOptions+' ตัวเลือก</p><p><strong>วันที่ล่าสุดในตัวเลือกเก่า '+age+' วัน ณ วันตรวจ</strong> · ไม่ใช่อันดับโลกปัจจุบันหรือวันที่ประกาศ BWF ที่ยืนยันแล้ว</p><p>อ่านสำเร็จ '+e.accepted+' รายการ · ไม่ผ่าน '+e.rejected+' · '+keys.map(k=>k+' '+e.categoryCounts[k]).join(' · ')+' · '+e.requestsAttempted+' Request</p><p>จำนวน 0 ในประเภทอื่นหมายถึงยังไม่ตรวจประเภทนั้น ไม่ใช่ไม่มีนักกีฬา · ไม่ใช่ Coverage ทั้งหมด · ยังไม่จัดเก็บหรือเผยแพร่แถวอันดับจากการทดสอบ · ไม่ใช้เติม BWF Ranking A/B</p><p><a href="https://github.com/pirat038038-BOAT/rallybook/actions/runs/'+e.runId+'" target="_blank" rel="noopener noreferrer">หลักฐาน GitHub Actions</a></p></details>';
}
const datedReferenceEvidence=Object.freeze({schema:1,scope:'third_party_reference_only',checkedAt:'2026-12-08T15:29:15.245683+00:00',displayedDate:'2026-12-08',accepted:100,rejected:0,requestsAttempted:1,officialBwfVerified:false,participantBindingVerified:false,publicationEnabled:false,runId:48094114868,categories:Object.freeze({MS:Object.freeze({accepted:100,keys:98,missingLinks:2}),WS:Object.freeze({accepted:0,keys:0,missingLinks:0}),MD:Object.freeze({accepted:0,keys:0,missingLinks:0}),WD:Object.freeze({accepted:0,keys:0,missingLinks:0}),XD:Object.freeze({accepted:0,keys:0,missingLinks:0})})});
function datedReferenceEvidenceHtml(e,now=Date.now()){
 const n=v=>Number.isSafeInteger(v)&&v>=0;
 const at=typeof e?.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(e.checkedAt)?Date.parse(e.checkedAt):NaN;
 const keys=['MS','WS','MD','WD','XD'];
 const fail='<p>ยังไม่มีหลักฐานทดสอบ BadmintonPeople ที่ตรวจสอบได้</p>';
 if(e?.schema!==1||e.scope!=='third_party_reference_only'||!Number.isFinite(at)||at>now||e.officialBwfVerified!==false||e.participantBindingVerified!==false||e.publicationEnabled!==false||e.requestsAttempted!==1||!n(e.runId)||!e.runId||!n(e.accepted)||!e.accepted||!n(e.rejected)||e.rejected!==0||!keys.every(k=>{const c=e.categories?.[k];return c&&n(c.accepted)&&c.accepted<=100&&n(c.keys)&&n(c.missingLinks)&&c.keys+c.missingLinks===c.accepted;})||keys.reduce((sum,k)=>sum+e.categories[k].accepted,0)!==e.accepted)return fail;
 if(typeof e.displayedDate!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(e.displayedDate)||!Number.isFinite(Date.parse(e.displayedDate))||new Date(Date.parse(e.displayedDate)).toISOString().slice(0,10)!==e.displayedDate)return fail;
 const day=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(t));
 if(e.displayedDate>day(at))return fail;
 const age=(Date.parse(day(now))-Date.parse(e.displayedDate))/86400000;
 const totalKeys=keys.reduce((sum,k)=>sum+e.categories[k].keys,0);
 return '<details open><summary>BadmintonPeople · ผลทดสอบอันดับอ้างอิง Top 100</summary><p><a href="https://www.badmintonpeople.com/world-rankings/" target="_blank" rel="noopener noreferrer">เว็บไซต์อ้างอิง ↗</a> · ตรวจเมื่อ '+esc(new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'medium'}).format(new Date(at)))+' (เวลาไทย) · วันที่แสดงในต้นทาง '+esc(e.displayedDate)+' · อายุชุดวันที่ ณ วันนี้ '+age+' วัน'+(age>7?' · ข้อมูลเก่าเกิน 7 วัน':'')+'</p><p><strong>'+e.accepted+' / 500 ตำแหน่งเป้าหมาย · '+(100*e.accepted/500).toFixed(2)+'%</strong> · รหัสอ้างอิงโปรไฟล์ '+totalKeys+' / '+e.accepted+' ('+(100*totalKeys/e.accepted).toFixed(2)+'%)</p><table class="detail-table"><thead><tr><th>ประเภท</th><th>อันดับที่อ่านได้ / 100</th><th>รหัสอ้างอิง</th><th>ไม่มีลิงก์โปรไฟล์</th></tr></thead><tbody>'+keys.map(k=>{const c=e.categories[k];return '<tr><td>'+k+'</td><td>'+c.accepted+' / 100</td><td>'+c.keys+'</td><td>'+c.missingLinks+'</td></tr>';}).join('')+'</tbody></table><p>ผลทดสอบในอดีตเท่านั้น · ตารางว่างไม่ได้แปลว่าไม่มีนักกีฬา · ไม่ใช่ Coverage ทั่วโลก · รหัสอ้างอิงไม่ใช่ BWF Player ID · ไม่ได้บันทึกแถวอันดับจริงหรือเชื่อมผู้เล่น A/B</p><p><a href="https://github.com/pirat038038-BOAT/rallybook/actions/runs/'+e.runId+'" target="_blank" rel="noopener noreferrer">หลักฐาน GitHub Actions</a></p></details>';
}
const badmintokEvidence=Object.freeze({schema:1,scope:'third_party_reference_only',checkedAt:'2026-12-08T15:51:36.607501+00:00',displayedDate:'2026-12-01',officialBwfVerified:false,participantBindingVerified:false,publicationEnabled:false,runId:48098704399,categories:Object.freeze({MS:Object.freeze([50,50,50]),WS:Object.freeze([50,50,50]),MD:Object.freeze([50,50,0]),WD:Object.freeze([50,49,0]),XD:Object.freeze([50,50,0])})});
function badmintokEvidenceHtml(e,now=Date.now()){
 const fail='<p>ยังไม่มีหลักฐานทดสอบ Badmintok ที่ตรวจสอบได้</p>',keys=['MS','WS','MD','WD','XD'];
 const n=v=>Number.isSafeInteger(v)&&v>=0;
 const at=typeof e?.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/.test(e.checkedAt)?Date.parse(e.checkedAt):NaN;
 if(e?.schema!==1||e.scope!=='third_party_reference_only'||!Number.isFinite(at)||at>now||e.officialBwfVerified!==false||e.participantBindingVerified!==false||e.publicationEnabled!==false||!n(e.runId)||!e.runId||!keys.every(k=>{const c=e.categories?.[k];return Array.isArray(c)&&c.length===3&&c.every(n)&&c[0]<=50&&c[1]<=c[0]&&c[2]<=c[1]&&(['MS','WS'].includes(k)||c[2]===0)}))return fail;
 if(typeof e.displayedDate!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(e.displayedDate)||!Number.isFinite(Date.parse(e.displayedDate))||new Date(Date.parse(e.displayedDate)).toISOString().slice(0,10)!==e.displayedDate)return fail;
 const day=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date(t));
 if(e.displayedDate>day(at))return fail;
 const age=(Date.parse(day(now))-Date.parse(e.displayedDate))/86400000;
 const total=keys.reduce((s,k)=>s+e.categories[k][0],0),links=keys.reduce((s,k)=>s+e.categories[k][1],0),singles=e.categories.MS[2]+e.categories.WS[2];
 if(!total)return fail;
 return '<details open><summary>Badmintok · หลักฐานอันดับ Top 50 ทั้ง 5 ประเภท</summary><p>วันที่ชุดอันดับ '+esc(e.displayedDate)+' · ตรวจเมื่อ '+esc(new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'medium'}).format(new Date(at)))+' (เวลาไทย) · อายุชุดข้อมูล '+age+' วัน'+(age>7?' · ข้อมูลเก่าเกิน 7 วัน':'')+'</p><p><strong>'+total+' / 250 · '+(100*total/250).toFixed(2)+'%</strong> · ลิงก์สมาชิก '+links+' / '+total+' · รหัสอ้างอิงเดี่ยวไม่ซ้ำ '+singles+' / 100</p><table class="detail-table"><thead><tr><th>ประเภท</th><th>อันดับ / 50</th><th>ลิงก์สมาชิก</th><th>รหัสอ้างอิงเดี่ยว</th></tr></thead><tbody>'+keys.map(k=>{const c=e.categories[k];return '<tr><td>'+k+'</td><td>'+c[0]+' / 50</td><td>'+c[1]+'</td><td>'+(['MS','WS'].includes(k)?c[2]:'—')+'</td></tr>'}).join('')+'</tbody></table><p>หลักฐานทดสอบย้อนหลัง ไม่ใช่อันดับ BWF ทางการหรือข้อมูลอัปเดตสด · ลิงก์สมาชิกประเภทคู่ไม่ใช่รหัสคู่ · ไม่ใช้เติมอันดับ A/B และไม่นำข้อมูลคนละวันที่มารวมกัน</p><p><a href="https://badmintok.my/rankings" target="_blank" rel="noopener noreferrer">แหล่งข้อมูล</a> · <a href="https://github.com/pirat038038-BOAT/rallybook/actions/runs/'+e.runId+'" target="_blank" rel="noopener noreferrer">หลักฐาน GitHub Actions</a></p></details>';
}
function rankingHealthHtml(h,index,now=Date.now()){
 if(!h||!h.categories)return officialSourcesHtml()+unifiedSourceEvidenceHtml(unifiedSourceEvidence,now)+datedReferenceEvidenceHtml(datedReferenceEvidence,now)+badmintokEvidenceHtml(badmintokEvidence,now)+freeSourceEvidenceHtml(freeSourceEvidence,now)+'<p>ยังไม่มีรายงานแหล่งข้อมูลอันดับ BWF</p>';
 const t=typeof h.checkedAt==='string'&&/(?:Z|[+-]\d{2}:\d{2})$/i.test(h.checkedAt)?Date.parse(h.checkedAt):NaN;
 const fresh=Number.isFinite(t)&&t<=now&&now-t<=3600000;
 const count=v=>Number.isSafeInteger(v)&&v>=0?String(v):'—';
 const labels={not_configured:'ยังไม่มีไฟล์อันดับที่ได้รับอนุญาต',failed:'ตรวจแหล่งข้อมูลไม่สำเร็จ',ok:'ตรวจแหล่งข้อมูลสำเร็จ',partial:'ข้อมูลบางส่วน'};
 const statusLabels={missing:'ยังไม่มีอันดับ',stale:'อันดับเก่า',ok:'มีข้อมูล',observed:'มีข้อมูล',fresh:'มีข้อมูล'};
 const rows=Object.entries(categories).map(([d,name])=>{const c=h.categories[d]||{},i=index?.categories?.[d];const mismatch=!!i&&(i.latest||null)!==(c.latest||null);return '<tr><td>'+esc(d+' · '+name)+'</td><td>'+esc(c.latest||'—')+'</td><td>'+count(c.ageDays)+'</td><td>'+count(c.participants)+'</td><td>'+count(c.boundParticipants)+'</td><td>'+esc(mismatch?'ดัชนีและรายงานไม่ตรงกัน':statusLabels[c.status]||'ยังไม่ยืนยัน')+'</td></tr>'}).join('');
 return officialSourcesHtml()+unifiedSourceEvidenceHtml(unifiedSourceEvidence,now)+datedReferenceEvidenceHtml(datedReferenceEvidence,now)+badmintokEvidenceHtml(badmintokEvidence,now)+freeSourceEvidenceHtml(freeSourceEvidence,now)+'<p>แหล่งข้อมูล BWF · '+esc(labels[h.status]||'ยังไม่ยืนยันสถานะ')+' · ตรวจเมื่อ '+esc(h.checkedAt||'—')+(fresh?'':' · รายงานเกิน 1 ชม. หรือเวลาไม่ถูกต้อง')+'</p><p>ไฟล์ที่ตรวจ '+count(h.files)+' · ผ่าน '+count(h.acceptedFiles)+' · จำนวนอันดับที่บันทึก '+count(h.storedObservations)+'</p>'+(h.status==='failed'&&h.storedObservations===null?'<p role="status">อ่านหรือยืนยันคลังอันดับไม่สำเร็จ · แสดงข้อมูลอันดับเดิมที่เคยเผยแพร่ (ถ้ามี) ไม่ใช่ข้อมูลอัปเดตรอบล่าสุด</p>':'')+(h.integrityStatus==='conflict'?'<p role="status">ข้อมูลอันดับขัดแย้งกับ Backup · หยุดเขียนทับและรอตรวจสอบหลักฐาน</p>':h.integrityStatus==='write_failed'?'<p role="status">ไม่สามารถบันทึกประวัติอันดับที่กู้คืนได้</p>':'')+incrementalHealthHtml(h,now)+'<table class="detail-table"><thead><tr><th>ประเภท</th><th>ประกาศล่าสุด</th><th>อายุ ณ วันรายงาน</th><th>นักกีฬา / คู่</th><th>เชื่อมตัวตนแล้ว</th><th>สถานะ</th></tr></thead><tbody>'+rows+'</tbody></table><p>ต้องมีไฟล์ BWF ที่ได้รับอนุญาตและหลักฐานตัวตนก่อนนำอันดับไปใช้กับแมตช์ · ไม่ใช่อันดับจากการค้นหาชื่อ</p>';
}
function weeklyStatus(index,today){
 const validDate=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(Date.parse(v)).toISOString().slice(0,10)===v;
 const now=validDate(today)?Date.parse(today):NaN;
 return Object.entries(categories).map(([discipline,name])=>{
  const c=index?.categories?.[discipline],latest=validDate(c?.latest)?c.latest:null;
  const age=latest&&Number.isFinite(now)?(now-Date.parse(latest))/86400000:null;
  const snapshot=c?.dates?.find?.(v=>v.date===latest),count=snapshot?.count;
  const topPositions=snapshot?.top200;
  const status=age===null?'missing':age<0?'invalid':age<=7?'current':'overdue';
  return {discipline,name,latest,ageDays:age>=0?age:null,count:Number.isSafeInteger(count)&&count>=0?count:null,
   topPositions:Number.isSafeInteger(topPositions)&&topPositions>=0&&topPositions<=TOP_RANK&&topPositions<=count?topPositions:null,status};
 });
}
function weeklyHtml(index,today,active){
 const rows=weeklyStatus(index,today),ready=rows.filter(r=>r.status==='current').length;
 const labels={missing:'ยังไม่มีข้อมูล',invalid:'วันที่ไม่ถูกต้อง',current:'มีประกาศในรอบ 7 วัน',overdue:'รอประกาศใหม่ / เกิน 7 วัน'};
 return '<p><strong>Weekly Ranking Update · '+ready+'/5 ประเภทมีประกาศในรอบ 7 วัน</strong></p><p>ตรวจชุดอันดับที่ได้รับอนุญาตในรอบอัปเดตอัตโนมัติ</p><div style="display:flex;flex-wrap:wrap;gap:8px">'+rows.map(r=>'<button type="button" data-ranking-category="'+r.discipline+'" aria-pressed="'+(r.discipline===active)+'" style="text-align:left;min-width:140px;padding:10px"><strong>'+esc(r.discipline+' · '+r.name)+'</strong><br><small>'+esc(r.latest||'—')+' · '+(r.topPositions===null?'—':r.topPositions)+' / '+TOP_RANK+' อันดับ</small><br><small>'+esc(labels[r.status])+'</small></button>').join('')+'</div>';
}
function historyCoverage(index,today,weeks=26){
 const valid=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(Date.parse(v)).toISOString().slice(0,10)===v;
 if(![12,26,52,104].includes(weeks)||!valid(today))throw Error('Invalid history window');
 if(index?.schema!==1||!index.categories)return null;
 const day=86400000,end=Date.parse(today),currentMonday=end-((new Date(end).getUTCDay()+6)%7)*day;
 const keys=Object.keys(categories),maps={};
 for(const k of keys){
  const entries=index.categories[k]?.dates;
  if(!Array.isArray(entries))return null;
  const map=new Map();
  for(const x of entries){
   if(!valid(x?.date)||!Number.isSafeInteger(x.count)||x.count<=0||Date.parse(x.date)>end||map.has(x.date))return null;
   map.set(x.date,x.count);
  }
  maps[k]=map;
 }
 // Only completed calendar weeks (Monday-Sunday); an unfinished
 // current week is not scored. No expected publication date inferred.
 const periods=[];
 for(let i=weeks;i>=1;i--){
  const start=currentMonday-i*7*day,finish=start+6*day;
  const iso=v=>new Date(v).toISOString().slice(0,10);
  const cells={};
  for(const k of keys){
   const dates=[...maps[k]].filter(([d])=>Date.parse(d)>=start&&Date.parse(d)<=finish).sort((a,b)=>a[0].localeCompare(b[0]));
   cells[k]={publications:dates.length,observations:dates.reduce((n,x)=>n+x[1],0),dates:dates.map(x=>x[0])};
  }
  const observed=keys.filter(k=>cells[k].publications>0).length;
  const sameDate=observed===5&&cells[keys[0]].dates.some(d=>keys.every(k=>cells[k].dates.includes(d)));
  periods.push({start:iso(start),end:iso(finish),cells,observed,sameDate});
 }
 const summary=keys.map(k=>{
  const present=periods.filter(p=>p.cells[k].publications>0).length;
  return {discipline:k,present,missing:weeks-present,pct:100*present/weeks,observations:periods.reduce((n,p)=>n+p.cells[k].observations,0)};
 });
 return {weeks,periods,summary,allFiveWeeks:periods.filter(p=>p.observed===5).length,sameDateWeeks:periods.filter(p=>p.sameDate).length};
}
function historyCoverageHtml(index,today,weeks){
 const h=historyCoverage(index,today,weeks);
 if(!h)return '<p>ยังไม่มีดัชนีประวัติที่ตรวจสอบได้ · ไม่สามารถคำนวณ Coverage</p>';
 const count=h.summary.reduce((n,r)=>n+r.present,0);
 return '<p><strong>'+count+' / '+(h.weeks*5)+' ประเภท-สัปดาห์ที่มีข้อมูลในคลัง · '+(100*count/(h.weeks*5)).toFixed(2)+'%</strong></p><p>ครบทั้ง 5 ประเภทในสัปดาห์เดียวกัน '+h.allFiveWeeks+' / '+h.weeks+' · มีวันประกาศตรงกันทั้ง 5 ประเภท '+h.sameDateWeeks+' / '+h.weeks+'</p><p>นับเฉพาะสัปดาห์ปฏิทินที่จบแล้ว (จันทร์–อาทิตย์ เวลาไทย) · ไม่ใช่จำนวนประกาศที่ BWF ต้องออกจริงหรือ Coverage API · 0 คือไม่มีรายการในดัชนีที่โหลด ไม่ใช่ไม่มีประกาศจากต้นทาง</p><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>ประเภท</th><th>สัปดาห์มีข้อมูล</th><th>สัปดาห์ไม่พบในคลัง</th><th>จำนวนอันดับสะสม</th><th>%</th></tr></thead><tbody>'+h.summary.map(r=>'<tr><td>'+esc(r.discipline+' · '+categories[r.discipline])+'</td><td>'+r.present+'</td><td>'+r.missing+'</td><td>'+r.observations+'</td><td>'+r.pct.toFixed(2)+'%</td></tr>').join('')+'</tbody></table></div><h4>รายละเอียดตามสัปดาห์ · ใหม่ไปเก่า</h4><div style="overflow-x:auto"><table class="detail-table"><thead><tr><th>ช่วงวันที่</th>'+Object.keys(categories).map(k=>'<th>'+k+'</th>').join('')+'<th>วันประกาศตรงกัน 5 ประเภท</th></tr></thead><tbody>'+[...h.periods].reverse().map(p=>'<tr><td>'+p.start+' – '+p.end+'</td>'+Object.keys(categories).map(k=>{const c=p.cells[k];return '<td>'+ (c.publications?c.observations+' รายการ / '+c.publications+' วัน<br><small>'+c.dates.join(', ')+'</small>':'—')+'</td>'}).join('')+'<td>'+(p.sameDate?'มี':'ไม่พบ')+'</td></tr>').join('')+'</tbody></table></div><p>ใช้รายการสัปดาห์ที่ไม่พบในคลังเพื่อวางแผนขอไฟล์ย้อนหลังที่ได้รับอนุญาตเท่านั้น ไม่สร้างวันที่หรืออันดับทดแทน</p>';
}
function rankingWeek(value){
 if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value))return null;
 const date=new Date(value+'T00:00:00Z');
 if(!Number.isFinite(date.getTime())||date.toISOString().slice(0,10)!==value)return null;
 return new Date(date.getTime()-((date.getUTCDay()+6)%7)*DAY).toISOString().slice(0,10);
}
function rankingWeeks(index,today){
 const datesByWeek=new Map();
 for(const category of Object.keys(categories)){
  const entries=index?.categories?.[category]?.dates;
  if(!Array.isArray(entries))continue;
  for(const entry of entries){
   const week=rankingWeek(entry?.date);
   if(!week||entry.date>today||!Number.isSafeInteger(entry.count)||entry.count<1)continue;
   if(!datesByWeek.has(week))datesByWeek.set(week,{});
   const dates=datesByWeek.get(week)[category]??=new Set();
   dates.add(entry.date);
  }
 }
 return [...datesByWeek].sort(([a],[b])=>b.localeCompare(a)).map(([start,dates])=>({
  start,end:new Date(Date.parse(start)+6*DAY).toISOString().slice(0,10),
  dates:Object.fromEntries(Object.entries(dates).map(([category,values])=>[category,[...values].sort().reverse()]))
 }));
}
// Compare exact dated publications, not display names or inferred prior ranks.
function comparisonDates(index,discipline,selected,today){
 if(!rankingWeek(selected)||selected>today)return [];
 return rankingWeeks(index,today).flatMap(w=>(w.dates[discipline]||[]).filter(d=>d<selected).map(date=>({date,week:w.start,end:w.end})));
}
function compareSnapshots(current,prior,limit=TOP_RANK){
 if(current?.schema!==1||prior?.schema!==1||!Object.hasOwn(categories,current.discipline)||current.discipline!==prior.discipline||!rankingWeek(current.date)||!rankingWeek(prior.date)||prior.date>=current.date)throw Error('ชุดอันดับเปรียบเทียบไม่ตรงประเภทหรือวันที่');
 function keyed(doc){
  if(!Array.isArray(doc.rows))throw Error('ไม่มีรายการอันดับ');
  const m=new Map();
  for(const r of doc.rows){
   const id=memberIds(doc.discipline,r?.bwfId).join('+');
   if(!id||!rankInRange(r,Number.MAX_SAFE_INTEGER)||!Number.isSafeInteger(r.points)||r.points<0||m.has(id))throw Error('ข้อมูลอันดับหรือรหัสซ้ำไม่ถูกต้อง');
   m.set(id,r);
  }
  return m;
 }
 const a=keyed(current),b=keyed(prior),rows=[];
 // A missing player in a partial list is unknown. Only infer absence
 // from the observed Top 200 when every position is represented.
 const covered=m=>new Set([...m.values()].filter(r=>rankInRange(r)).map(r=>r.rank)).size===TOP_RANK;
 const currentCovered=covered(a),priorCovered=covered(b);
 for(const id of new Set([...a.keys(),...b.keys()])){
  const now=a.get(id),old=b.get(id);
  if(!rankInRange(now,limit)&&!rankInRange(old,limit))continue;
  const change=now&&old?old.rank-now.rank:null;
  const state=change===null?(now?'current_only':'prior_only'):change>0?'up':change<0?'down':'same';
  const inside=now?rankInRange(now):currentCovered?false:null;
  const wasInside=old?rankInRange(old):priorCovered?false:null;
  const top200=inside===null||wasInside===null?'unknown':inside?(wasInside?'retained':'entered'):(wasInside?'dropped':'outside');
  rows.push({id,name:now?.name||old?.name||id,country:now?.country||old?.country||'',rank:now?.rank??null,priorRank:old?.rank??null,points:now?.points??null,priorPoints:old?.points??null,change,pointsChange:now&&old?now.points-old.points:null,state,top200});
 }
 rows.sort((x,y)=>(x.rank??Infinity)-(y.rank??Infinity)||(x.priorRank??Infinity)-(y.priorRank??Infinity)||x.id.localeCompare(y.id));
 return {discipline:current.discipline,date:current.date,referenceDate:prior.date,rows};
}
const comparisonStates={up:'ดีขึ้น',down:'ลดลง',same:'เท่าเดิม',current_only:'พบเฉพาะประกาศที่เลือก',prior_only:'พบเฉพาะประกาศฐาน'};
const top200States={entered:'เข้าใหม่ใน 200 อันดับแรก',dropped:'หลุด 200 อันดับแรก',retained:'อยู่ใน 200 ทั้งสองครั้ง',outside:'นอก 200 ทั้งสองครั้ง',unknown:'ข้อมูลไม่พอยืนยัน'};
function comparisonRows(doc,filter='',query='',country='',limit=TOP_RANK){
 const q=fold(query);
 return doc.rows.filter(r=>(rankInRange({rank:r.rank},limit)||rankInRange({rank:r.priorRank},limit))&&(!filter||r.state===filter||r.top200===filter)&&(!country||r.country===country)&&(!q||fold([r.name,r.id,r.country].join(' ')).includes(q)));
}
function comparisonSheet(doc,rows=doc.rows){
 return {name:'Selected week comparison',rows:[['Discipline','Selected publication','Reference publication','BWF ID','Name','Country','Selected rank','Reference rank','Rank improvement','Selected points','Reference points','Points change','Observation state','Top 200 movement'],...rows.map(r=>[doc.discipline,doc.date,doc.referenceDate,r.id,r.name,r.country,r.rank,r.priorRank,r.change,r.points,r.priorPoints,r.pointsChange,r.state,r.top200])]};
}
function comparisonHtml(doc,rows,page=0,limit=TOP_RANK){
 const counts=Object.fromEntries(Object.keys(comparisonStates).map(k=>[k,rows.filter(r=>r.state===k).length]));
 const changes=['entered','dropped','unknown'].map(k=>top200States[k]+' '+rows.filter(r=>r.top200===k).length).join(' · ');
 const paged=rankingPage(rows,page);
 const number=v=>v===null?'—':String(v),delta=v=>v===null?'—':v>0?'↑ +'+v:v<0?'↓ '+v:'↔ 0';
 const changeCell=v=>'<td style="color:'+(v>0?'#1767c5':v<0?'#c53030':'inherit')+'">'+esc(delta(v))+'</td>';
 return '<p><strong>'+esc(doc.date)+' เทียบกับ '+esc(doc.referenceDate)+'</strong> · '+rows.length+' รายการ · '+Object.entries(counts).map(([k,n])=>esc(comparisonStates[k])+' '+n).join(' · ')+'</p><p>'+esc(changes)+'</p><p><small>'+(limit===TOP_RANK?'แสดงผู้ที่อยู่ใน 200 อันดับแรกของอย่างน้อยหนึ่งประกาศ':'แสดงทุกอันดับที่บันทึกไว้')+' · เมื่อขาดอันดับอีกฝั่ง จะนับการเข้าใหม่และหลุดเฉพาะเมื่อมีข้อมูลครบอันดับ 1–200 ของฝั่งนั้น · พบด้านเดียวไม่ได้ยืนยันว่าเข้าอันดับใหม่หรือหลุดอันดับโลก</small></p><div style="overflow:auto;max-height:480px" tabindex="0" role="region" aria-label="ตารางเปรียบเทียบอันดับ"><table class="detail-table"><thead><tr><th>ชื่อ / BWF ID</th><th>ประเทศ</th><th>อันดับฐาน</th><th>อันดับที่เลือก</th><th>Δ อันดับ</th><th>คะแนนฐาน</th><th>คะแนนที่เลือก</th><th>Δ คะแนน</th><th>สถานะ</th><th>200 อันดับแรก</th></tr></thead><tbody>'+paged.rows.map(r=>'<tr><td>'+esc(r.name)+'<br><small>'+esc(r.id)+'</small>'+profileLinks(doc.discipline,r.id)+'</td><td>'+esc(r.country||'—')+'</td><td>'+number(r.priorRank)+'</td><td>'+number(r.rank)+'</td>'+changeCell(r.change)+'<td>'+number(r.priorPoints)+'</td><td>'+number(r.points)+'</td>'+changeCell(r.pointsChange)+'<td>'+esc(comparisonStates[r.state])+'</td><td>'+esc(top200States[r.top200])+'</td></tr>').join('')+'</tbody></table></div>';
}
function rankingPage(rows,page){
 const pages=Math.max(1,Math.ceil(rows.length/PAGE_SIZE));
 const index=Math.min(Math.max(page,0),pages-1);
 return {index,pages,rows:rows.slice(index*PAGE_SIZE,(index+1)*PAGE_SIZE)};
}
function rankingSourceView(locationUrl){
 const url=new URL(locationUrl);
 const source=url.searchParams.get('source');
 const privateLibrary=source==='private';
 const official=source!=='badmintok'&&!privateLibrary;
 const bwf=new URL(url),badmintok=new URL(url),local=new URL(url);
 bwf.searchParams.set('source','bwf');
 badmintok.searchParams.set('source','badmintok');
 badmintok.searchParams.delete('category');
 badmintok.searchParams.delete('week');
 local.searchParams.set('source','private');
 local.searchParams.delete('category');
 local.searchParams.delete('week');
 const path=u=>esc(u.pathname+u.search);
 const link=(u,label,active)=>'<a href="'+path(u)+'"'+(active?' aria-current="page"':'')+'>'+label+'</a>';
 const top50='https://badmintok.my/rankings';
 return {
  official,privateLibrary,
  html:'<nav class="sport-tabs" aria-label="แหล่งอันดับแบดมินตัน">'+
   link(badmintok,'Badmintok · อันดับ 1–50',source==='badmintok')+
   link(bwf,'อันดับ BWF · 1–'+TOP_RANK,official)+
   link(local,'คลังส่วนตัว · โปรไฟล์นักกีฬา',privateLibrary)+'</nav>'+
   (source!=='badmintok'?'':'<p>อันดับอ้างอิง 5 ประเภทจาก Badmintok · <a href="'+top50+'" target="_blank" rel="noopener noreferrer">เปิดต้นทาง ↗</a></p>'+
    '<iframe title="อันดับแบดมินตัน 1–50 จาก Badmintok" src="'+top50+'" loading="lazy" referrerpolicy="no-referrer" '+
    'sandbox="allow-scripts allow-same-origin" style="display:block;width:100%;height:clamp(620px,82vh,960px);border:1px solid #dfe7de;border-radius:8px"></iframe>')
 };
}
function mount(anchor,get,options={}){
 if(!anchor||typeof document==='undefined'||document.getElementById('badminton-ranking-center')||document.getElementById('badminton-ranking-sources'))return;
 if(options.standalone){
  const view=rankingSourceView(location.href),sources=document.createElement('section');
  sources.id='badminton-ranking-sources';
  sources.className='box';
  sources.innerHTML=view.html;
  anchor.insertAdjacentElement('afterend',sources);
  if(view.privateLibrary){
   const library=document.createElement('div'),script=document.createElement('script');
   library.textContent='กำลังเปิดคลังส่วนตัว…';
   sources.insertAdjacentElement('afterend',library);
   script.src='/api/data/badmintok-private-library.js';
   script.onerror=()=>{library.textContent='เปิดคลังส่วนตัวไม่สำเร็จ กรุณาโหลดหน้าใหม่'};
   script.onload=()=>{library.replaceChildren();window.RallybookBadmintokPrivate.mount(library)};
   document.head.append(script);
  }
  if(!view.official)return;
  anchor=sources;
 }
 const host=document.createElement('details');host.className='box';host.id='badminton-ranking-center';host.open=options.standalone===true;
 host.innerHTML='<summary>🏸 อันดับโลก BWF 1–'+TOP_RANK+' · 5 ประเภท</summary><div data-k="weekly"></div><div class="sports-filters"><label>ประเภท<select data-k="category">'+Object.entries(categories).map(([k,v])=>'<option value="'+k+'">'+k+' · '+v+'</option>').join('')+'</select></label><label>สัปดาห์ (เวลาไทย)<select data-k="week"></select></label><label>วันที่ประกาศ<select data-k="date"></select></label><label>ค้นหา<input data-k="query" type="search" placeholder="ชื่อ / ID / ประเทศ"></label><label>ประเทศ<select data-k="country"></select></label><label>อันดับสูงสุด<select data-k="top">'+[10,25,50,100,TOP_RANK].map(n=>'<option'+(n===TOP_RANK?' selected':'')+'>'+n+'</option>').join('')+'</select></label><label>เรียง<select data-k="sort"><option value="rank">อันดับ</option><option value="points">คะแนน</option><option value="weekChange">อันดับเพิ่มล่าสุด</option><option value="monthChange">อันดับเพิ่มเดือน</option><option value="weekPoints">คะแนนเพิ่มล่าสุด</option><option value="monthPoints">คะแนนเพิ่มเดือน</option><option value="name">ชื่อ</option><option value="country">ประเทศ</option><option value="matches">แข่งในคลัง</option><option value="wins">ชนะ</option><option value="losses">แพ้</option><option value="winPct">ชนะ (%)</option><option value="opponentRankAvg">อันดับคู่แข่งเฉลี่ย</option><option value="pricedMatches">แมตช์ที่มีราคา</option></select></label></div><div class="sports-toolbar" aria-label="เลือกสัปดาห์"><button type="button" data-k="week-older">← สัปดาห์ก่อน</button><button type="button" data-k="week-newer">สัปดาห์ถัดไป →</button></div><p role="status" data-k="status">เปิดเพื่อโหลดอันดับที่นำเข้าและตรวจสอบแล้ว</p><p data-k="count" aria-live="polite"></p><p><small>↑ อันดับดีขึ้น · ↓ อันดับลดลง · ↔ 0 คงเดิม · — ยังเทียบไม่ได้</small></p><button type="button" data-k="csv">Export CSV</button> <button type="button" data-k="xlsx">Export Excel</button> <button type="button" data-k="retry">โหลดใหม่</button><div class="sports-toolbar" aria-label="แบ่งหน้าตาราง"><button type="button" data-k="page-prev">← หน้าก่อน</button><span data-k="page-count" aria-live="polite"></span><button type="button" data-k="page-next">หน้าถัดไป →</button></div><div style="overflow-x:auto" role="region" aria-label="ตารางอันดับแบดมินตัน" tabindex="0" data-k="table"></div><p><small>สถิติในคลังนับผลที่ยืนยันตั้งแต่ต้นปีถึงก่อนวันประกาศ</small></p><details><summary>Data Completeness · ความครบถ้วนรายคอลัมน์</summary><div data-k="completeness"></div></details><details open><summary>เปรียบเทียบอันดับระหว่างสองสัปดาห์ที่เลือก</summary><div class="sports-filters"><label>ประกาศฐาน (สัปดาห์ย้อนหลัง)<select data-k="compare-date"></select></label><label>ขอบเขตอันดับ<select data-k="compare-scope"><option value="200">1–200</option><option value="all">ทุกอันดับที่บันทึก</option></select></label><label>การเคลื่อนไหว<select data-k="compare-filter"><option value="">ทั้งหมด</option><option value="entered">เข้าใหม่ใน 200 อันดับแรก</option><option value="dropped">หลุด 200 อันดับแรก</option><option value="unknown">ข้อมูลไม่พอยืนยัน</option><option value="up">อันดับดีขึ้น</option><option value="down">อันดับลดลง</option><option value="same">เท่าเดิม</option><option value="current_only">พบเฉพาะสัปดาห์ที่เลือก</option><option value="prior_only">พบเฉพาะสัปดาห์ฐาน</option></select></label></div><p data-k="compare-status" role="status"></p><div data-k="compare-table"></div><div class="sports-toolbar"><button type="button" data-k="compare-prev">← หน้าก่อน</button><span data-k="compare-page"></span><button type="button" data-k="compare-next">หน้าถัดไป →</button></div></details><details><summary>การเปลี่ยนอันดับและสรุปตามประเทศ</summary><div data-k="charts"></div></details><details data-k="history-panel"><summary>ประวัติอันดับและคะแนนรายนักกีฬา / คู่</summary><label>เลือกจากผลค้นหา<select data-k="participant"></select></label><label>จำนวนประกาศ<select data-k="history-limit"><option>12</option><option>26</option><option selected>52</option><option>104</option></select></label><p data-k="history-status" role="status"></p><div data-k="history-chart"></div></details><details><summary>สถานะแหล่งข้อมูล BWF ทั้ง 5 ประเภท</summary><div data-k="source-health"></div></details><details><summary>ข้อมูลย้อนหลังรายสัปดาห์</summary><label>ช่วงสัปดาห์ที่จบแล้ว<select data-k="coverage-weeks"><option>12</option><option selected>26</option><option>52</option><option>104</option></select></label><div data-k="history-coverage"></div></details>'+sportradarCatalogPanel();
 anchor.insertAdjacentElement('afterend',host);const q=k=>host.querySelector('[data-k="'+k+'"]');
 q('sr-catalog').onchange=()=>{q('sr-catalog-result').innerHTML=sportradarCatalogHtml(q('sr-catalog').value)};
 const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
 if(Object.hasOwn(categories,options.category))q('category').value=options.category;
 function coverage(){q('history-coverage').innerHTML=historyCoverageHtml(index,today(),Number(q('coverage-weeks').value))}
 function weekly(){coverage();q('weekly').innerHTML=weeklyHtml(index,today(),q('category').value);q('weekly').querySelectorAll('[data-ranking-category]').forEach(b=>b.onclick=()=>{q('category').value=b.dataset.rankingCategory;categoryChanged()})}
 let index=null,doc=null,shown=[],loaded=false,indexEpoch=0,epoch=0,historyEpoch=0,direction=null,page=0,weeks=[];
 let fullSnapshot=null,comparison=null,comparisonEpoch=0,comparePage=0;
 const compareLimit=()=>q('compare-scope').value==='all'?Number.MAX_SAFE_INTEGER:TOP_RANK;
 const filteredComparison=()=>comparison?comparisonRows(comparison,q('compare-filter').value,q('query').value,q('country').value,compareLimit()):[];
 function drawComparison(){
  const rows=filteredComparison(),paged=rankingPage(rows,comparePage);comparePage=paged.index;
  q('compare-page').textContent=rows.length?'หน้า '+(comparePage+1)+' / '+paged.pages:'';
  q('compare-prev').disabled=comparePage===0;q('compare-next').disabled=comparePage===paged.pages-1;
  q('compare-table').innerHTML=comparison?comparisonHtml(comparison,rows,comparePage,compareLimit()):'';
  q('csv').disabled=q('xlsx').disabled=!shown.length&&!rows.length;
 }
 function compareOptions(){
  const select=q('compare-date'),previous=select.value;
  const choices=fullSnapshot?comparisonDates(index,fullSnapshot.discipline,fullSnapshot.date,today()):[];
  select.innerHTML=choices.length?'<option value="">เลือกประกาศฐาน</option>'+choices.map(v=>'<option value="'+esc(v.date)+'">'+esc(v.week+' ถึง '+v.end+' · '+v.date)+'</option>').join(''):'<option value="">ไม่มีประกาศย้อนหลังที่ยืนยัน</option>';
  select.disabled=!choices.length;
  if(choices.some(v=>v.date===previous))select.value=previous;
  else if(choices.some(v=>v.date===fullSnapshot?.weeklyDate))select.value=fullSnapshot.weeklyDate;
  else if(choices.length)select.value=choices[0].date;
  loadComparison();
 }
 async function loadComparison(){
  const n=++comparisonEpoch,active=fullSnapshot,day=q('compare-date').value;
  comparison=null;comparePage=0;drawComparison();
  if(!active||!day){q('compare-status').textContent='ต้องมีอย่างน้อยสองประกาศจริงในประเภทเดียวกัน';return}
  q('compare-status').textContent='กำลังโหลดประกาศฐาน…';
  try{
   const prior=await get('badminton-ranking/'+active.discipline+'/'+day+'.json.gz');
   if(n!==comparisonEpoch||active!==fullSnapshot)return;
   if(prior?.date!==day)throw Error('วันที่ประกาศฐานไม่ตรง');
   comparison=compareSnapshots(active,prior,Number.MAX_SAFE_INTEGER);
   q('compare-status').textContent='เปรียบเทียบด้วยรหัส BWF เดียวกันในประเภทเดียวกัน · Export CSV/Excel รวมตารางเปรียบเทียบ';
   drawComparison();
  }catch(e){if(n===comparisonEpoch)q('compare-status').textContent='เทียบอันดับไม่สำเร็จ · '+e.message}
 }
 const historyCache=new Map();
 async function drawHistory(){const n=++historyEpoch,d=doc?.discipline,day=doc?.date,id=q('participant').value;q('history-chart').innerHTML='';q('history-status').textContent='';if(!q('history-panel').open||!d||!id)return;try{q('history-status').textContent='กำลังโหลดประวัติ…';let h=historyCache.get(d);if(!h){h=await get('badminton-ranking/'+d+'/history.json.gz');if(h.schema!==1||h.discipline!==d||!h.participants||!Array.isArray(h.dates))throw Error('ข้อมูลประวัติไม่ตรงประเภท');historyCache.set(d,h)}if(n!==historyEpoch)return;const rows=historyRows(h,id,day,Number(q('history-limit').value));q('history-status').textContent='แสดงเฉพาะประกาศถึง '+day+' · ไม่ใช่ประวัติอาชีพทั้งหมด';q('history-chart').innerHTML=historyChart(rows,'rank','อันดับย้อนหลัง')+historyChart(rows,'points','คะแนนสะสมย้อนหลัง')}catch(e){if(n===historyEpoch)q('history-status').textContent='โหลดประวัติไม่สำเร็จ · '+e.message}}
 function participantOptions(){const old=q('participant').value;q('participant').innerHTML=shown.map(r=>'<option value="'+esc(r.bwfId)+'">#'+esc(r.rank)+' · '+esc(r.name||r.bwfId)+'</option>').join('');if(shown.some(r=>String(r.bwfId)===old))q('participant').value=old;drawHistory()}
 function drawPage(){
  const p=rankingPage(shown,page),key=q('sort').value;
  page=p.index;
  q('page-prev').disabled=page===0;
  q('page-next').disabled=page===p.pages-1;
  q('page-count').textContent=shown.length?'หน้า '+(page+1)+' / '+p.pages:'';
  q('table').innerHTML=table(p.rows,doc||{discipline:q('category').value},key,direction||(['rank','name','country'].includes(key)?'asc':'desc'))+
   (shown.length?'':'<p>ไม่พบข้อมูลอันดับที่ยืนยันตามตัวกรอง</p>');
  q('table').querySelectorAll('[data-rank-sort]').forEach(b=>b.onclick=()=>{
   const k=b.dataset.rankSort,defaultDir=['rank','name','country'].includes(k)?'asc':'desc';
   direction=q('sort').value===k?((direction||defaultDir)==='asc'?'desc':'asc'):defaultDir;
   q('sort').value=k;draw();
  });
  q('table').querySelectorAll('[data-rank-participant]').forEach(b=>b.onclick=()=>{
   q('participant').value=b.dataset.rankParticipant;
   q('history-panel').open=true;drawHistory();
   q('history-panel').scrollIntoView?.({block:'start',behavior:'smooth'});
  });
 }
 function draw(){
  page=0;
  shown=doc?selectRows(doc.rows,{query:q('query').value,country:q('country').value,top:Number(q('top').value),sort:q('sort').value,direction}):[];
  const covered=doc?new Set(doc.rows.map(r=>r.rank)).size:0;
  q('count').textContent=doc?'พบ '+shown.length+' รายการหลังกรอง · มีข้อมูล '+covered+' / '+TOP_RANK+' ตำแหน่ง · '+(doc.weeklyDate?'เทียบกับประกาศ '+doc.weeklyDate:'ยังไม่มีข้อมูลเทียบสัปดาห์ก่อน'):'';
  drawPage();
  q('charts').innerHTML=doc?movementChart(rising(shown,'weekChange'),'weekChange','อันดับเพิ่มมากที่สุดจากสัปดาห์ก่อน')+
   movementChart(rising(shown),'monthChange','Rising Stars · อันดับเพิ่มมากที่สุดในช่วงเดือน')+
   movementChart(falling(shown,'weekChange'),'weekChange','อันดับลดมากที่สุดจากสัปดาห์ก่อน')+
   movementChart(falling(shown),'monthChange','อันดับลดมากที่สุดในช่วงเดือน')+countryHtml(shown):'';
  q('completeness').innerHTML=completenessHtml(shown,doc);
  q('csv').disabled=q('xlsx').disabled=!shown.length;
  participantOptions();drawComparison();
 }
 async function snapshot(){
  const n=++epoch,d=q('category').value,day=q('date').value;
  doc=null;fullSnapshot=null;compareOptions();draw();
  if(!day){
   q('status').textContent=q('week').value?'สัปดาห์ที่เลือกยังไม่มีอันดับที่ยืนยันสำหรับ'+categories[d]:'รอชุดอันดับรายสัปดาห์ที่ได้รับอนุญาตสำหรับ'+categories[d];
   return;
  }
  q('status').textContent='กำลังโหลดอันดับ…';
  try{
   const v=await get('badminton-ranking/'+d+'/'+day+'.json.gz');
   if(n!==epoch)return;
   if(v.schema!==1||v.discipline!==d||v.date!==day||!Array.isArray(v.rows))throw Error('ข้อมูลไม่ตรงกับประกาศ');
   const rows=v.rows.filter(row=>rankInRange(row));
   fullSnapshot=v;doc={...v,rows};compareOptions();
   const country=q('country').value;
   q('country').innerHTML='<option value="">ทั้งหมด</option>'+[...new Set(rows.map(r=>r.country).filter(Boolean))].sort().map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join('');
   if([...q('country').options].some(o=>o.value===country))q('country').value=country;
   q('status').textContent='ประกาศ '+day+' · '+rows.length+' รายการในช่วงอันดับ 1–'+TOP_RANK+((Date.parse(today())-Date.parse(day))/DAY>14?' · ข้อมูลเก่ากว่า 14 วัน':'');
   draw();
  }catch(e){if(n===epoch)q('status').textContent='โหลดอันดับไม่สำเร็จ · '+e.message}
 }
 function dates(){
  const week=weeks.find(v=>v.start===q('week').value),category=q('category').value;
  const choices=week?.dates[category]||[];
  q('date').innerHTML=choices.map(day=>'<option value="'+day+'">'+day+'</option>').join('');
  q('date').disabled=choices.length<2;
  q('week').disabled=!weeks.length;
  const i=weeks.indexOf(week);
  q('week-older').disabled=i<0||i===weeks.length-1;
  q('week-newer').disabled=i<=0;
  if(options.standalone&&index){
   const url=new URL(location.href);
   url.searchParams.set('category',category);
   if(week)url.searchParams.set('week',week.start);
   else url.searchParams.delete('week');
   history.replaceState(null,'',url);
  }
  snapshot();
 }
 function categoryChanged(){weekly();q('country').value='';if(index)dates()}
 function weekOptions(){
  const selected=q('week').value||(options.standalone?new URL(location.href).searchParams.get('week'):null);
  weeks=rankingWeeks(index,today());
  q('week').innerHTML=weeks.length?weeks.map(w=>'<option value="'+w.start+'">'+w.start+' ถึง '+w.end+'</option>').join(''):'<option value="">ยังไม่มีสัปดาห์ที่เผยแพร่</option>';
  if(weeks.some(w=>w.start===selected))q('week').value=selected;
  dates();
 }
 function moveWeek(delta){
  const w=weeks[weeks.findIndex(w=>w.start===q('week').value)+delta];
  if(w){q('week').value=w.start;dates()}
 }
 async function load(){historyCache.clear();index=null;coverage();++epoch;const n=++indexEpoch;q('status').textContent='กำลังตรวจชุดข้อมูลอันดับ';doc=null;fullSnapshot=null;compareOptions();draw();try{const v=await get('badminton-ranking/index.json');if(n!==indexEpoch)return;if(v.schema!==1||!v.categories)throw Error('ไม่รู้จักรูปแบบดัชนี');index=v;loaded=true;weekly();weekOptions();q('source-health').innerHTML='<p>กำลังตรวจรายงานแหล่งข้อมูล…</p>';try{const health=await get('badminton-ranking/source-health.json');if(index===v)q('source-health').innerHTML=rankingHealthHtml(health,v)}catch{if(index===v)q('source-health').innerHTML=rankingHealthHtml(null,v)}}catch(e){if(n===indexEpoch)q('status').textContent='ยังไม่มีดัชนีอันดับที่เผยแพร่ หรือโหลดไม่สำเร็จ · '+e.message}}
 q('coverage-weeks').onchange=coverage;q('compare-date').onchange=loadComparison;q('compare-filter').onchange=q('compare-scope').onchange=()=>{comparePage=0;drawComparison()};q('compare-prev').onclick=()=>{comparePage--;drawComparison()};q('compare-next').onclick=()=>{comparePage++;drawComparison()};
 q('history-panel').addEventListener('toggle',drawHistory);q('participant').onchange=q('history-limit').onchange=drawHistory;
 host.addEventListener('toggle',()=>{if(host.open&&!loaded&&!options.standalone)load()});q('category').onchange=categoryChanged;q('week').onchange=dates;q('date').onchange=snapshot;q('week-older').onclick=()=>moveWeek(1);q('week-newer').onclick=()=>moveWeek(-1);q('page-prev').onclick=()=>{page--;drawPage()};q('page-next').onclick=()=>{page++;drawPage()};q('retry').onclick=load;for(const k of ['query','country','top','sort'])q(k).addEventListener(k==='query'?'input':'change',()=>{if(k==='sort')direction=null;draw()});
 for(const f of ['csv','xlsx'])q(f).onclick=()=>{try{if(!doc||(!shown.length&&!filteredComparison().length))return;const X=window.RallybookExcel,parts=sheets(doc,shown).concat(comparison?[comparisonSheet(comparison,filteredComparison())]:[]),bytes=f==='xlsx'?X.workbook(parts):X.sheetsCSV(parts);const url=URL.createObjectURL(new Blob([bytes],{type:f==='xlsx'?'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='bwf-'+doc.discipline+'-'+doc.date+'.'+f;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){q('status').textContent='Export ไม่สำเร็จ · '+e.message}};draw();weekly();weekOptions();if(options.standalone)load()
}
const api={selectRows,rising,falling,countryStats,historyRows,historyChart,sheets,table,movementChart,rankingHealthHtml,weeklyStatus,weeklyHtml,sportradarCatalogHtml,sportradarCatalogPanel,columnCompleteness,completenessHtml,importGuideHtml,historyCoverage,historyCoverageHtml,incrementalHealth,incrementalHealthHtml,freeSourceEvidenceHtml,unifiedSourceEvidenceHtml,datedReferenceEvidenceHtml,badmintokEvidenceHtml,rankingWeeks,rankingPage,rankingSourceView,comparisonDates,compareSnapshots,comparisonRows,comparisonSheet,comparisonHtml,mount};if(typeof module!=='undefined'&&module.exports)module.exports=api;else window.RallybookBadmintonRanking=api;
})();

