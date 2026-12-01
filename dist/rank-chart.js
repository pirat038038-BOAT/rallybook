function rankChart(players, records, dates, escapeHTML) {
 const months=['ม.ค.','ก.พ.','มี.ค.','เม.ย.','พ.ค.','มิ.ย.','ก.ค.','ส.ค.','ก.ย.','ต.ค.','พ.ย.','ธ.ค.'];
 const series=records.map(record=>months.map((_,i)=>dates[i]&&record.monthly[i]>0?Number(record.monthly[i]):null));
 const values=series.flat().filter(v=>v!==null);
 if(!values.length)return '<p class="hint">ยังไม่มีอันดับรายเดือนสำหรับวาดกราฟ</p>';
 const low=Math.max(1,Math.min(...values)-1),high=Math.max(...values)+1;
 const x=i=>64+80*i,y=v=>80+160*(v-low)/(high-low);
 const colors=['#16644f','#a0471e'];
 const ticks=[...new Set([low,Math.round((low+high)/2),high])];
 const grid=ticks.map(v=>'<path d="M50 '+y(v)+'H964" stroke="#d7dfcf"/><text x="44" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>').join('');
 const labels=months.map((m,i)=>'<text x="'+x(i)+'" y="274" text-anchor="middle">'+m+'</text>').join('');
 const annotations=[],segments=[];
 const lines=series.map((row,k)=>{
  let path='';
  const points=row.map((v,i)=>{
   if(v===null)return '';
   path+=(i&&row[i-1]!==null?'L':'M')+x(i)+' '+y(v)+' ';
   annotations.push({x:x(i),y:y(v),value:v,color:colors[k],lane:k});
   if(i&&row[i-1]!==null)segments.push([x(i-1),y(row[i-1]),x(i),y(v)]);
   return '<circle cx="'+x(i)+'" cy="'+y(v)+'" r="4" fill="'+colors[k]+'"><title>'+escapeHTML(players[k].name)+' · '+months[i]+' · #'+v+'</title></circle>';
  }).join('');
  return '<path d="'+path+'" fill="none" stroke="'+colors[k]+'" stroke-width="2.5" '+(k?'stroke-dasharray="6 3"':'')+'/>'+points;
 }).join('');
 return '<figure class="rank-chart"><figcaption><b>กราฟอันดับรายเดือน</b> · อันดับที่ดีกว่าอยู่ด้านบน</figcaption><p>'+players.map((p,k)=>'<strong style="color:'+colors[k]+'">'+(k?'┄ ':'━ ')+escapeHTML(p.name)+'</strong>').join('　')+'</p><div class="scroll"><svg style="min-width:984px" viewBox="0 0 984 292" role="img" aria-label="กราฟอันดับรายเดือน ดูตัวเลขในตารางด้านล่าง">'+grid+labels+lines+rankPointLabels(annotations,segments,984)+'</svg></div></figure>';
}

function compactPrize(amount,currency){
 const mark={USD:'$',GBP:'£',EUR:'€',AUD:'A$'}[currency]||currency+' ';
 return mark+new Intl.NumberFormat('en-US',{notation:'compact',maximumFractionDigits:2}).format(amount);
}
function outcomeChart(rows,options={}){
 const limits=[10,50,100,250,500,1000,Infinity];
 const counts=limits.map(()=>[0,0]);let unknown=0,unconfirmed=0;
 for(const r of rows){
  const outcome=rankMatchOutcome(r[7]);
  if(!Number.isFinite(r[6])||r[6]<1){unknown++;continue}
  if(outcome.label==='ยังไม่ยืนยันผล'){unconfirmed++;continue}
  counts[limits.findIndex(limit=>r[6]<=limit)][outcome.label==='ชนะ'?0:1]++;
 }
 const lines=counts.map(([w,l],i)=>{
  const n=w+l,rate=n?Math.round(w/n*100):0,label=i===6?'1001+':(i?limits[i-1]+1:1)+'–'+limits[i];
  const button=(value,result='')=>options.playerId?'<button type="button" class="drill-link" data-drill-player="'+options.playerId+'" data-drill-rank="'+i+'"'+(result?' data-drill-result="'+result+'"':'')+(!n||result==='win'&&!w||result==='loss'&&!l?' disabled':'')+'>'+value+'</button>':value;
  return '<tr><th>'+button(label)+'</th><td><div class="outcome-bar" style="background:'+(n?'#C62828':'#eee')+'">'+(n?'<i style="width:'+rate+'%;background:#0057C2"></i>':'')+'</div></td><td style="color:#0057C2">'+button(w,'win')+'</td><td style="color:#C62828">'+button(l,'loss')+'</td><td>'+button(n?rate+'%':'—')+'</td></tr>';
 }).join('');
 const missing=options.playerId&&unknown?'<button type="button" class="drill-link" data-drill-player="'+options.playerId+'" data-drill-rank="unknown">'+unknown+' แมตช์</button>':unknown+' แมตช์';
 return '<figure class="rank-chart"><figcaption><b>ผลชนะ–แพ้ตามอันดับคู่แข่งตอนแข่ง</b></figcaption><p><b style="color:#0057C2">สีน้ำเงิน = ชนะ</b> · <b style="color:#C62828">สีแดง = แพ้</b> · ไม่มีอันดับคู่แข่ง '+missing+' · ยังไม่ยืนยันผล (มีอันดับ) '+unconfirmed+' แมตช์</p><p class="hint">สัดส่วนคำนวณเฉพาะผลที่ยืนยันแล้ว · คลิกช่วงอันดับหรือจำนวนชนะ/แพ้เพื่อดูแมตช์ในกลุ่มนั้น</p><table><thead><tr><th>อันดับคู่แข่ง</th><th>สัดส่วนผล</th><th>ชนะ</th><th>แพ้</th><th>% ชนะ</th></tr></thead><tbody>'+lines+'</tbody></table></figure>';
}

// Outcome color is independent of the player's series color. Only explicit
// native boolean/0/1 results are eligible for win/loss styling.
function rankMatchOutcome(value){
 if(value===true||value===1)return {label:'ชนะ',color:'#0057C2',shape:'circle'};
 if(value===false||value===0)return {label:'แพ้',color:'#C62828',shape:'rect'};
 return {label:'ยังไม่ยืนยันผล',color:'#667085',shape:'circle'};
}

function matchRankLine(rows,name,esc){
 const ordered=rows.slice().reverse().sort((a,b)=>(a[16]||a[0]).localeCompare(b[16]||b[0]));
 const ranks=ordered.map(r=>r[6]).filter(v=>Number.isFinite(v)&&v>0);
 if(!ranks.length)return '<p>ไม่มีอันดับคู่แข่งสำหรับกราฟเส้นในแมตช์ที่เลือก</p>';
 const high=Math.max(2,...ranks),width=Math.max(740,Math.max(1,ordered.length-1)*64+108);
 const x=i=>ordered.length===1?width/2:64+i*(width-108)/(ordered.length-1);
 const y=v=>80+160*(v-1)/(high-1);
 const grid=[...new Set([1,Math.round((1+high)/2),high])].map(v=>'<path d="M50 '+y(v)+'H'+(width-20)+'" stroke="#d7dfcf"/><text x="44" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>').join('');
 let path='',connected=false,points='',labels='';const annotations=[],segments=[];let previous;
 const step=Math.max(1,Math.ceil(ordered.length/7));
 ordered.forEach((r,i)=>{
  const date=r[16]||r[0],rank=r[6];
  if(i%step===0||i===ordered.length-1&&i%step>step/2)labels+='<text x="'+x(i)+'" y="274" text-anchor="middle">'+esc(date.slice(5).split('-').reverse().join('/'))+'</text>';
  if(!Number.isFinite(rank)||rank<=0){connected=false;previous=null;return}
  if(connected)segments.push([previous.x,previous.y,x(i),y(rank)]);
  const outcome=rankMatchOutcome(r[7]);
  annotations.push({x:x(i),y:y(rank),value:rank,color:outcome.color,lane:0});
  previous={x:x(i),y:y(rank)};
  path+=(connected?'L':'M')+x(i)+' '+y(rank)+' ';connected=true;
  const tip='<title>'+esc(date+' · '+r[5]+' · #'+rank+' · '+outcome.label+' '+(r[8]||''))+'</title>';
  points+=outcome.shape==='circle'?'<circle cx="'+x(i)+'" cy="'+y(rank)+'" r="4.5" stroke="#fff" stroke-width="1" fill="'+outcome.color+'">'+tip+'</circle>':'<rect x="'+(x(i)-4)+'" y="'+(y(rank)-4)+'" width="8" height="8" stroke="#fff" stroke-width="1" fill="'+outcome.color+'">'+tip+'</rect>';
 });
 return '<figure class="rank-chart"><figcaption><b>อันดับคู่แข่งและผลรายแมตช์ · '+esc(name)+'</b></figcaption><p>อันดับที่ดีกว่าอยู่ด้านบน · เรียงตามวันที่จากซ้ายไปขวา · <b style="color:#0057C2">● ชนะ</b>　<b style="color:#C62828">■ แพ้</b>　<b style="color:#667085">● ยังไม่ยืนยันผล</b></p><div class="scroll"><svg style="min-width:'+width+'px" viewBox="0 0 '+width+' 292" role="img" aria-label="อันดับคู่แข่งและผลรายแมตช์ รายละเอียดในตารางด้านล่าง">'+grid+labels+'<path d="'+path+'" fill="none" stroke="#557567" stroke-width="2"/>'+points+rankPointLabels(annotations,segments,width)+'</svg></div></figure>';
}


// Place rank values beside points, with reserved top lanes for crowded regions.
function rankPointLabels(points,segments,width){
 const boxes=[];
 const intersects=(box,line)=>{
  let low=0,high=1;
  for(const [start,end,min,max] of [[line[0],line[2],box.left,box.right],[line[1],line[3],box.top,box.bottom]]){
   const delta=end-start;
   if(delta===0){if(start<min||start>max)return false;continue}
   const a=(min-start)/delta,b=(max-start)/delta;
   low=Math.max(low,Math.min(a,b));high=Math.min(high,Math.max(a,b));
   if(low>high)return false;
  }
  return true;
 };
 return points.map(p=>{
  const size=String(p.value).length*8+12;
  const candidates=[[0,-19],[0,21],[0,-37],[0,39],[-32,-19],[32,-19],[-32,21],[32,21]];
  const boxAt=(dx,dy)=>({left:p.x+dx-size/2,right:p.x+dx+size/2,top:p.y+dy-10,bottom:p.y+dy+8});
  let box=candidates.map(([dx,dy])=>boxAt(dx,dy)).find(b=>
   b.left>=50&&b.right<=width-12&&b.top>=49&&b.bottom<=260&&
   !boxes.some(a=>b.left<a.right+4&&b.right>a.left-4&&b.top<a.bottom+4&&b.bottom>a.top-4)&&
   !points.some(a=>a.x>=b.left-7&&a.x<=b.right+7&&a.y>=b.top-7&&a.y<=b.bottom+7)&&
   !segments.some(line=>intersects(b,line)));
  let leader='';
  if(!box){
   const centerY=15+p.lane*22;
   box=boxAt(0,centerY-p.y);
   leader='<path d="M'+p.x+' '+(box.bottom+2)+'L'+p.x+' '+(p.y-7)+'" stroke="'+p.color+'" stroke-opacity=".3" stroke-dasharray="2 4" fill="none"/>';
  }
  boxes.push(box);
  return leader+'<rect x="'+box.left+'" y="'+box.top+'" width="'+size+'" height="18" rx="3" fill="white"/><text x="'+((box.left+box.right)/2)+'" y="'+(box.top+13)+'" text-anchor="middle" style="font:600 12px sans-serif;fill:'+p.color+'">'+p.value+'</text>';
 }).join('');
}

function compareMatchRankLines(players,records,esc){
 if(players.length!==2)return '<p class="hint">เลือก “เปรียบเทียบสองคน” เพื่อดูกราฟสองเส้นบนแกนเดียวกัน</p>';
 const series=records.map(d=>d.rows.slice().sort((a,b)=>(a[16]||a[0]).localeCompare(b[16]||b[0])));
 const dates=[...new Set(series.flat().map(r=>r[16]||r[0]))].sort();
 const ranks=series.flat().map(r=>r[6]).filter(v=>Number.isFinite(v)&&v>0);
 if(!ranks.length)return '<p class="hint">ไม่มีอันดับคู่แข่งที่ยืนยันสำหรับกราฟเปรียบเทียบตามตัวกรองนี้</p>';
 const high=Math.max(2,...ranks),width=Math.max(760,dates.length*24+100),colors=['#16644f','#a0471e'];
 const x=date=>64+(dates.length===1?(width-100)/2:(Date.parse(date)-Date.parse(dates[0]))*(width-100)/(Date.parse(dates[dates.length-1])-Date.parse(dates[0]))),y=rank=>50+180*(rank-1)/(high-1);
 const grid=[...new Set([1,Math.round((1+high)/2),high])].map(v=>'<path d="M50 '+y(v)+'H'+(width-20)+'" stroke="#d7dfcf"/><text x="44" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>').join('');
 const labels=dates.filter((_,i)=>i%Math.max(1,Math.ceil(dates.length/8))===0).map(d=>'<text x="'+x(d)+'" y="270" text-anchor="middle">'+esc(d.slice(5).split('-').reverse().join('/'))+'</text>').join('');
 const annotations=[],segments=[];
 const markerLayers=[];
 const lines=series.map((rows,k)=>{let path='',connected=false,previous=null;const points=rows.map(r=>{const rank=r[6],date=r[16]||r[0];if(!Number.isFinite(rank)||rank<=0){connected=false;previous=null;return ''}const point={x:x(date),y:y(rank)};if(connected)segments.push([previous.x,previous.y,point.x,point.y]);annotations.push({...point,value:rank,color:colors[k],lane:k});previous=point;path+=(connected?'L':'M')+x(date)+' '+y(rank)+' ';connected=true;const outcome=rankMatchOutcome(r[7]);const title='<title>'+esc(players[k].name+' · '+date+' · '+r[5]+' · #'+rank+' · '+outcome.label+' '+(r[8]||''))+'</title>';return outcome.shape==='circle'?'<circle cx="'+x(date)+'" cy="'+y(rank)+'" r="4" stroke="#fff" stroke-width="1" fill="'+outcome.color+'">'+title+'</circle>':'<rect x="'+(x(date)-4)+'" y="'+(y(rank)-4)+'" width="8" height="8" stroke="#fff" stroke-width="1" fill="'+outcome.color+'">'+title+'</rect>'}).join('');markerLayers.push(points);return '<path class="comparison-series" d="'+path+'" fill="none" stroke="'+colors[k]+'" stroke-width="2.5" '+(k?'stroke-dasharray="7 4"':'')+'/>'}).join('');
 return '<figure class="rank-chart comparison-chart"><figcaption><b>เปรียบเทียบอันดับคู่แข่งและผลรายแมตช์</b></figcaption><p>'+players.map((p,k)=>'<strong style="color:'+colors[k]+'">'+(k?'┄ ':'━ ')+esc(p.name)+'</strong>').join('　')+'</p><p>แกน X: วันแข่ง · แกน Y: อันดับคู่แข่ง ณ วันแข่ง (อันดับดีอยู่ด้านบน) · <b style="color:#0057C2">● ชนะ</b> / <b style="color:#C62828">■ แพ้</b> / <b style="color:#667085">● ยังไม่ยืนยันผล</b> · ชี้จุดเพื่อดูรายละเอียด · เว้นเส้นเมื่อไม่ทราบอันดับ</p><div class="scroll" tabindex="0"><svg style="min-width:'+width+'px" viewBox="0 0 '+width+' 292" role="img" aria-label="กราฟสองเส้นเปรียบเทียบอันดับคู่แข่งของ '+esc(players.map(p=>p.name).join(' และ '))+' รายละเอียดแต่ละแมตช์อยู่ในตารางด้านล่าง">'+grid+labels+lines+rankPointLabels(annotations,segments,width)+'<g class="comparison-result-markers">'+markerLayers.join('')+'</g>'+'</svg></div></figure>';
}
