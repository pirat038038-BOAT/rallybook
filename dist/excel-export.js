/* Small, dependency-free Open XML workbook writer. Text is always inlineStr;
   data from the site can never become an Excel formula. ZIP entries use STORE. */
(()=>{'use strict';
const enc=new TextEncoder(),xml=s=>String(s??'').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g,'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
const crcTable=Array.from({length:256},(_,n)=>{for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n>>>0});
function crc(bytes){let c=0xffffffff;for(const b of bytes)c=crcTable[(c^b)&255]^(c>>>8);return(c^0xffffffff)>>>0}
function zip(files){const chunks=[],central=[];let offset=0,size=0;const u16=(v,o,n)=>v.setUint16(o,n,true),u32=(v,o,n)=>v.setUint32(o,n,true);
for(const [path,body] of files){const name=enc.encode(path),data=enc.encode(body),sum=crc(data),head=new Uint8Array(30+name.length),v=new DataView(head.buffer);u32(v,0,0x04034b50);u16(v,4,20);u16(v,6,0x800);u16(v,12,33);u32(v,14,sum);u32(v,18,data.length);u32(v,22,data.length);u16(v,26,name.length);head.set(name,30);chunks.push(head,data);
const cd=new Uint8Array(46+name.length),d=new DataView(cd.buffer);u32(d,0,0x02014b50);u16(d,4,20);u16(d,6,20);u16(d,8,0x800);u16(d,14,33);u32(d,16,sum);u32(d,20,data.length);u32(d,24,data.length);u16(d,28,name.length);u32(d,42,offset);cd.set(name,46);central.push(cd);offset+=head.length+data.length;size+=cd.length}
const end=new Uint8Array(22),v=new DataView(end.buffer);u32(v,0,0x06054b50);u16(v,8,files.length);u16(v,10,files.length);u32(v,12,size);u32(v,16,offset);chunks.push(...central,end);const out=new Uint8Array(offset+size+22);let at=0;for(const c of chunks){out.set(c,at);at+=c.length}return out}
function col(i){let s='';for(i++;i;i=Math.floor((i-1)/26))s=String.fromCharCode(65+(i-1)%26)+s;return s}
const styles=`<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="2"><numFmt numFmtId="164" formatCode="yyyy-mm-dd"/><numFmt numFmtId="165" formatCode="hh:mm"/></numFmts><fonts count="2"><font><sz val="11"/><name val="Tahoma"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Tahoma"/></font></fonts><fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF174E40"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFE0F2FE"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFEE2E2"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="10">${[[0,0,0],[0,1,2],[0,0,0],[2,0,0],[2,0,3],[2,0,4],[0,0,3],[0,0,4],[164,0,0],[165,0,0]].map(([num,font,fill])=>`<xf numFmtId="${num}" fontId="${font}" fillId="${fill}" borderId="0" xfId="0" applyAlignment="1" applyNumberFormat="1" applyFill="1"><alignment vertical="top" wrapText="1"${num?' horizontal="center"':''}/></xf>`).join('')}</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>`;
// Optional native Excel XY chart. Normal data-only exports remain unchanged.
const chartNS='http://schemas.openxmlformats.org/drawingml/2006/chart',drawingNS='http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing',drawingML='http://schemas.openxmlformats.org/drawingml/2006/main',relNS='http://schemas.openxmlformats.org/officeDocument/2006/relationships',pkgNS='http://schemas.openxmlformats.org/package/2006/relationships';
const chartTitle=value=>'<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>'+xml(value)+'</a:t></a:r></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>';
// Ranking combo: worksheet-linked categories, signed bars and inverted rank axis.
function rankCombinationXML(sheet){
 const rows=sheet.rows,count=rows.length-1,quote="'"+sheet.name.replace(/'/g,"''")+"'",value=v=>v&&typeof v==='object'?v.value:v;
 const ref=(column,numeric)=>{
  const c=col(column),f=quote+'!$'+c+'$2:$'+c+'$'+(count+1),type=numeric?'num':'str';
  const points=rows.slice(1).map((r,i)=>{const v=value(r[column]);return (numeric?typeof v==='number'&&Number.isFinite(v):v!=null&&v!=='')?'<c:pt idx="'+i+'"><c:v>'+xml(v)+'</c:v></c:pt>':''}).join('');
  return '<c:'+type+'Ref><c:f>'+xml(f)+'</c:f><c:'+type+'Cache>'+(numeric?'<c:formatCode>0</c:formatCode>':'')+'<c:ptCount val="'+count+'"/>'+points+'</c:'+type+'Cache></c:'+type+'Ref>';
 };
 const fill=color=>'<a:solidFill><a:srgbClr val="'+color+'"/></a:solidFill>';
 const tx=(i,column)=>'<c:idx val="'+i+'"/><c:order val="'+i+'"/><c:tx><c:strRef><c:f>'+xml(quote+'!$'+col(column)+'$1')+'</c:f><c:strCache><c:ptCount val="1"/><c:pt idx="0"><c:v>'+xml(value(rows[0][column]))+'</c:v></c:pt></c:strCache></c:strRef></c:tx>';
 const data=column=>'<c:cat>'+ref(0,false)+'</c:cat><c:val>'+ref(column,true)+'</c:val>';
 const labels=pos=>'<c:dLbls><c:numFmt formatCode="0" sourceLinked="0"/><c:dLblPos val="'+pos+'"/><c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/></c:dLbls>';
 const bar=(i,column,color)=>'<c:ser>'+tx(i,column)+'<c:spPr>'+fill(color)+'<a:ln><a:noFill/></a:ln></c:spPr><c:invertIfNegative val="0"/>'+data(column)+'</c:ser>';
 const bars='<c:barChart><c:barDir val="col"/><c:grouping val="stacked"/><c:varyColors val="0"/>'+bar(0,1,'1767C5')+bar(1,2,'C53030')+bar(2,3,'8B9199')+labels('ctr')+'<c:gapWidth val="100"/><c:overlap val="100"/><c:axId val="201"/><c:axId val="202"/></c:barChart>';
 const line='<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/><c:ser>'+tx(3,4)+'<c:spPr><a:ln w="28575">'+fill('16644F')+'</a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="5"/><c:spPr>'+fill('16644F')+'</c:spPr></c:marker>'+data(4)+'<c:smooth val="0"/></c:ser>'+labels('t')+'<c:axId val="203"/><c:axId val="204"/></c:lineChart>';
 const cat=(id,cross,hidden)=>'<c:catAx><c:axId val="'+id+'"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="'+(hidden?1:0)+'"/><c:axPos val="b"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="'+(hidden?'none':'low')+'"/><c:crossAx val="'+cross+'"/><c:crosses val="min"/><c:auto val="1"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/></c:catAx>';
 const val=(id,cross,rank)=>'<c:valAx><c:axId val="'+id+'"/><c:scaling><c:orientation val="'+(rank?'maxMin':'minMax')+'"/>'+(rank?'<c:min val="1"/>':'')+'</c:scaling><c:delete val="0"/><c:axPos val="'+(rank?'r':'l')+'"/>'+chartTitle(rank?'อันดับจริง':'ความต่างอันดับ')+'<c:numFmt formatCode="0" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="'+cross+'"/><c:crosses val="'+(rank?'max':'autoZero')+'"/><c:crossBetween val="between"/></c:valAx>';
 return '<?xml version="1.0" encoding="UTF-8"?><c:chartSpace xmlns:c="'+chartNS+'" xmlns:a="'+drawingML+'" xmlns:r="'+relNS+'"><c:chart>'+chartTitle(sheet.chart.title)+'<c:plotArea><c:layout/>'+bars+line+cat(201,202,false)+val(202,201,false)+cat(203,204,true)+val(204,203,true)+'</c:plotArea><c:legend><c:legendPos val="b"/><c:overlay val="0"/></c:legend><c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart></c:chartSpace>';
}

function chartParts(sheet,i){
 const n=i+1,chart=sheet.chart,quote="'"+sheet.name.replace(/'/g,"''")+"'",rows=sheet.rows;
 const cellValue=v=>v&&typeof v==='object'?v.value:v;
 const numRef=(column,count)=>{
  const c=col(column),f=quote+'!$'+c+'$2:$'+c+'$'+(count+1);
  let pts='';for(let j=0;j<count;j++){const v=cellValue(rows[j+1]?.[column]);if(typeof v==='number'&&Number.isFinite(v))pts+='<c:pt idx="'+j+'"><c:v>'+v+'</c:v></c:pt>'}
  return '<c:numRef><c:f>'+xml(f)+'</c:f><c:numCache><c:formatCode>General</c:formatCode><c:ptCount val="'+count+'"/>'+pts+'</c:numCache></c:numRef>';
 };
 const series=(chart.series||[]).map((s,k)=>'<c:ser><c:idx val="'+k+'"/><c:order val="'+k+'"/><c:tx><c:v>'+xml(s.name)+'</c:v></c:tx><c:marker><c:symbol val="circle"/><c:size val="5"/></c:marker><c:xVal>'+numRef(s.xCol,s.count)+'</c:xVal><c:yVal>'+numRef(s.yCol,s.count)+'</c:yVal><c:smooth val="0"/></c:ser>').join('');
 const axis=(id,cross,pos,title,format)=>'<c:valAx><c:axId val="'+id+'"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="'+pos+'"/>'+chartTitle(title)+'<c:numFmt formatCode="'+xml(format)+'" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="'+cross+'"/><c:crosses val="min"/><c:crossBetween val="midCat"/></c:valAx>';
 const chartXML=chart.kind==='rankingCombo'?rankCombinationXML(sheet):'<?xml version="1.0" encoding="UTF-8"?><c:chartSpace xmlns:c="'+chartNS+'" xmlns:a="'+drawingML+'" xmlns:r="'+relNS+'"><c:chart>'+chartTitle(chart.title)+'<c:plotArea><c:layout/><c:scatterChart><c:scatterStyle val="lineMarker"/><c:varyColors val="0"/>'+series+'<c:dLbls><c:numFmt formatCode="0.00" sourceLinked="0"/><c:dLblPos val="t"/><c:showLegendKey val="0"/><c:showVal val="1"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="0"/><c:showBubbleSize val="0"/></c:dLbls><c:axId val="101"/><c:axId val="102"/></c:scatterChart>'+axis(101,102,'b','เวลาไทย UTC+7','dd/mm hh:mm')+axis(102,101,'l',chart.yTitle||'ราคา','0.00')+'</c:plotArea><c:legend><c:legendPos val="b"/><c:overlay val="0"/></c:legend><c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart></c:chartSpace>';
 const start=chart.kind==='rankingCombo'?6:chart.series.length*2+1;
 const anchor=(tag,c,r)=>'<xdr:'+tag+'><xdr:col>'+c+'</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>'+r+'</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:'+tag+'>';
 const drawing='<?xml version="1.0" encoding="UTF-8"?><xdr:wsDr xmlns:xdr="'+drawingNS+'" xmlns:a="'+drawingML+'" xmlns:r="'+relNS+'"><xdr:twoCellAnchor>'+anchor('from',start,1)+anchor('to',start+9,10)+'<xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="1" name="Editable chart"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm><a:graphic><a:graphicData uri="'+chartNS+'"><c:chart xmlns:c="'+chartNS+'" r:id="rId1"/></a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor></xdr:wsDr>';
 const rel=(type,target)=>'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="'+pkgNS+'"><Relationship Id="rId1" Type="'+relNS+'/'+type+'" Target="'+target+'"/></Relationships>';
 return [['xl/charts/chart'+n+'.xml',chartXML],['xl/drawings/drawing'+n+'.xml',drawing],['xl/drawings/_rels/drawing'+n+'.xml.rels',rel('chart','../charts/chart'+n+'.xml')],['xl/worksheets/_rels/sheet'+n+'.xml.rels',rel('drawing','../drawings/drawing'+n+'.xml')]];
}
function workbook(input){const names=new Set(),sheets=input.map((s,i)=>{let base=String(s.name||'Sheet '+(i+1)).replace(/[\\/*?:\[\]]/g,' ').replace(/^'+|'+$/g,'').slice(0,31)||'Sheet';let name=base,n=1;while(names.has(name.toLowerCase())){const tail=' '+(++n);name=base.slice(0,31-tail.length)+tail}names.add(name.toLowerCase());return {...s,name}}),ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const hasCharts=sheets.some(s=>s.chart),chartStyles=hasCharts?styles.replace('numFmts count="2"','numFmts count="3"').replace('</numFmts>','<numFmt numFmtId="166" formatCode="yyyy-mm-dd hh:mm:ss"/></numFmts>').replace('cellXfs count="10"','cellXfs count="11"').replace('</cellXfs>','<xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'):styles;
const files=[['[Content_Types].xml',`<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${sheets.map((_,i)=>`<Override PartName="/xl/worksheets/sheet${i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')}${sheets.map((s,i)=>s.chart?'<Override PartName="/xl/charts/chart'+(i+1)+'.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/><Override PartName="/xl/drawings/drawing'+(i+1)+'.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>':'').join('')}</Types>`],['_rels/.rels','<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'],['xl/workbook.xml',`<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="${ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>${sheets.map((s,i)=>`<sheet name="${xml(s.name)}" sheetId="${i+1}" r:id="rId${i+1}"/>`).join('')}</sheets></workbook>`],['xl/_rels/workbook.xml.rels',`<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${sheets.map((_,i)=>`<Relationship Id="rId${i+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i+1}.xml"/>`).join('')}<Relationship Id="styles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`],['xl/styles.xml',chartStyles]];
for(const [i,s] of sheets.entries()){const rows=s.rows,width=rows.reduce((max,row)=>Math.max(max,row.length),1),last=col(width-1)+Math.max(1,rows.length);const data=rows.map((r,y)=>`<row r="${y+1}"${y===0?' ht="42" customHeight="1"':''}>${r.map((raw,x)=>{const c=raw&&typeof raw==='object'?raw:{value:raw},v=c.value,style=y===0?1:(c.style||0),ref=col(x)+(y+1);if(v==null||v==='')return `<c r="${ref}" s="${style}"/>`;return typeof v==='number'&&Number.isFinite(v)?`<c r="${ref}" s="${style}"><v>${v}</v></c>`:`<c r="${ref}" s="${style}" t="inlineStr"><is><t xml:space="preserve">${xml(String(v).slice(0,32767))}</t></is></c>`}).join('')}</row>`).join('');
files.push([`xl/worksheets/sheet${i+1}.xml`,`<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="${ns}" xmlns:r="${relNS}"><dimension ref="A1:${last}"/><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="60"/><cols>${Array.from({length:width},(_,x)=>`<col min="${x+1}" max="${x+1}" width="${Math.max(14,Math.min(40,Math.max(...rows.slice(0,100).map(r=>String(r[x]?.value??r[x]??'').split('\n')[0].length))+3))}" customWidth="1"/>`).join('')}</cols><sheetData>${data}</sheetData>${rows.length>1&&s.filter!==false?`<autoFilter ref="A1:${last}"/>`:''}${s.chart?'<drawing r:id="rId1"/>':''}</worksheet>`]);if(s.chart)files.push(...chartParts(s,i))}
return zip(files)}
function text(el){return (el.innerText??el.textContent??'').replace(/\u00a0/g,' ').replace(/\r/g,'').trim()}
function visible(el){return !el.closest('[hidden]')&&getComputedStyle(el).display!=='none'}
function sheetName(table,i){if(table.dataset.excelSheet)return table.dataset.excelSheet;const section=table.closest('.log,.future-log');if(section){const name=section.querySelector('h3')?.textContent||'ผู้เล่น';if(section.classList.contains('log'))return name+' ประวัติ';let h=table.parentElement.previousElementSibling;while(h&&!/^H[234]$/.test(h.tagName))h=h.previousElementSibling;return name+' '+(h?.textContent||'ประวัติ')}
const id=table.closest('[id]')?.id||'';if(id.includes('monthly'))return 'อันดับรายเดือน';if(id.includes('surface'))return 'ผลงานตามพื้นสนาม';if(id.includes('level-summary'))return 'ผลงานตามระดับ';if(id.includes('summary'))return 'สรุปฤดูกาล';if(table.classList.contains('daily-table'))return 'แมตช์รายวัน';if(table.classList.contains('calendar-table'))return 'ทัวร์นาเมนต์ล่วงหน้า';return 'ตาราง '+(i+1)}
// Only daily-match exports split the displayed combined date/time column.
// Do not reinterpret timestamps in any other column (price evidence, rankings, etc.).
function dailyDateColumn(table,headers){
 return (table.classList.contains('daily-table')||table.classList.contains('sports-table'))?headers.indexOf('วัน / เวลาไทย'):-1;
}
function dailyParts(cell){
 if(!cell)return ['',''];
 const raw=text(cell),fallback=/^(\d{4}-\d{2}-\d{2})(?:\s+((?:[01]\d|2[0-3]):[0-5]\d)(?![\d:]))?/.exec(raw);
 const date=cell.dataset?.exportDate??fallback?.[1]??'',time=cell.dataset?.exportTime??fallback?.[2]??'';
 const stamp=Date.parse(date+'T00:00:00Z');
 return [/^\d{4}-\d{2}-\d{2}$/.test(date)&&Number.isFinite(stamp)&&new Date(stamp).toISOString().slice(0,10)===date?date:'',
  /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(time)?time:''];
}
function dailyExcelCells(cell){
 const [date,time]=dailyParts(cell);
 const serial=date?Date.parse(date+'T00:00:00Z')/86400000+25569:null;
 const [h,m]=time.split(':').map(Number);
 return [{value:serial!=null&&serial>=61?serial:date,style:8},{value:time?(h*60+m)/1440:'',style:9}];
}
function dailySchema(table,headers){
 const isTennis=table.classList.contains('daily-table'),isSports=table.classList.contains('sports-table');
 if(!isTennis&&!isSports)return headers.map((h,i)=>({i,headers:[h]}));
 const date= dailyDateColumn(table,headers);
 return headers.map((h,i)=>{
  if(i===date)return {i,headers:['วันที่','เวลาไทย'],date:true};
  if(isTennis&&h==='รายการ / ประเทศ / ระดับ')return {i,headers:['ทัวร์นาเมนต์','ประเทศ','ระดับทัวร์นาเมนต์'],keys:['exportCompetition','exportCountry','exportLevel']};
  if(isSports&&h==='ลีก / ทัวร์นาเมนต์'){
   const entry={i,headers:['ลีก / ทัวร์นาเมนต์','ประเทศ','รอบการแข่งขัน'],keys:['exportCompetition','exportCountry','exportRound']};
   if(table.dataset?.exportSport==='volleyball'){
    entry.headers.push('ฤดูกาล','สนาม');entry.keys.push('exportSeason','exportVenue');
   }
   return entry;
  }
  if(isTennis&&h==='ประเภท / รอบ')return {i,headers:['เพศ','ประเภทการแข่งขัน','รอบการแข่งขัน'],keys:['exportGender','exportDiscipline','exportRound']};
  if(isSports&&table.dataset?.exportSport==='badminton'&&h==='สถานะ / ผล')
   return {i,headers:[h,'ผลการแข่งขัน','เวลาตรวจต้นทาง'],keys:['exportStatus','exportOutcome','exportChecked']};
  if(isSports&&h==='ประเภท')return {i,headers:['เพศ','ประเภทการแข่งขัน'],keys:['exportGender','exportDiscipline']};
  return {i,headers:[h]};
 });
}
function fieldParts(spec,cell){
 if(!cell)return spec.keys.map(()=>'');
 // Metadata is taken from the same original match record as the displayed cell.
 // Do not infer countries or rounds from words in a competition name.
 if(spec.keys.some(k=>cell.dataset?.[k]!==undefined))return spec.keys.map(k=>cell.dataset?.[k]??'');
 // Compatibility with a page rendered by an older cached script.
 if(spec.keys[0]==='exportCompetition'){
  const label=cell.querySelector('a'),detail=cell.querySelector('small');
  const parts=detail?text(detail).split(' · '):[];
  const values=[label?text(label):text(cell),parts[0]||'',parts.slice(1).join(' · ')];
  return spec.keys.map((_,i)=>values[i]||'');
 }
 const detail=cell.querySelector('small'),full=text(cell);
 const main=detail?full.slice(0,Math.max(0,full.lastIndexOf(text(detail)))).trim():full;
 const parts=main.split(' · ');
 return [parts[0]||'',parts[1]||'',...(spec.keys.length===3?[detail?text(detail):'']:[])];
}
function expandDaily(schema,cells,values,excel){
 return schema.flatMap(spec=>spec.date?(excel?dailyExcelCells(cells[spec.i]):dailyParts(cells[spec.i])):spec.keys?fieldParts(spec,cells[spec.i]):[values[spec.i]]);
}
// Expanded match details may contain their own tables. Keep each fixture once.
function dailyTables(tables){
 const selected=new Set(tables);
 return [...selected].filter(table=>{
  const owner=table.parentElement?.closest?.('table.sports-table,table.daily-table');
  return !owner||!selected.has(owner);
 });
}
function dailyCSV(tables){
 const groups=[];
 for(const table of dailyTables(tables)){
  const trs=[...table.rows],head=trs.shift();if(!head)continue;
  const headers=[...head.cells].map(text),schema=dailySchema(table,headers);
  groups.push({headers:schema.flatMap(s=>s.headers),rows:trs.filter(r=>!r.closest('thead')).map(r=>{
   const cells=[...r.cells].flatMap(c=>Array.from({length:Math.max(1,c.colSpan||1)},()=>c));
   return expandDaily(schema,cells,headers.map((_,i)=>cells[i]?text(cells[i]):''),false);
  })});
 }
 // In grouped basketball views, some leagues have draw odds and some do not.
 // Align by header name instead of position so no other columns shift.
 const headers=[...new Set(groups.slice().sort((a,b)=>b.headers.length-a.headers.length).flatMap(g=>g.headers))];
 if(!headers.length)return '\uFEFF';
 const rows=[headers,...groups.flatMap(g=>g.rows.map(r=>headers.map(h=>r[g.headers.indexOf(h)]??'')))];
 const quote=v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"';
 return '\uFEFF'+rows.map(r=>r.map(quote).join(',')).join('\r\n');
}
function fromTable(table,i){if(table.classList.contains('set-ledger')&&window.RallybookSetLedger)return window.RallybookSetLedger.exportTable(table)||null;const trs=[...table.rows],head=trs.shift();if(!head)return null;const headers=[...head.cells].map(text),body=trs.filter(r=>!r.closest('thead')).map(r=>[...r.cells].flatMap(c=>Array.from({length:Math.max(1,c.colSpan||1)},()=>c)));if(!body.length)return null;
const schema=dailySchema(table,headers),exportHeaders=schema.flatMap(s=>s.headers);
const extra=[];headers.forEach((h,x)=>{if((body.some(r=>r[x]?.classList.contains('odds'))||/อันดับ|อายุ/.test(h)))extra.push({x,kind:'detail',title:h+' · รายละเอียด'});if(body.some(r=>r[x]?.querySelector('a[href]')))extra.push({x,kind:'links',title:h+' · ลิงก์อ้างอิง'})});
const rows=[exportHeaders.concat(extra.map(e=>e.title)),...body.map(cells=>{const values=headers.map((_,x)=>{const c=cells[x];if(!c)return '';const odds=c.classList.contains('odds'),v=odds?text(c.querySelector('strong')||c):text(c),rank=/อันดับ/.test(headers[x])&&/^#(\d+)/.exec(v),age=/อายุ/.test(headers[x])&&/^(\d+)\s*ปี/.exec(v),n=rank?Number(rank[1]):age?Number(age[1]):/^-?\d+(?:\.\d+)?$/.test(v)?Number(v):v;return {value:n,style:odds?(c.classList.contains('odds-won')?4:c.classList.contains('odds-lost')?5:3):c.classList.contains('win')?6:c.classList.contains('loss')?7:0}});return expandDaily(schema,cells,values,true).concat(extra.map(e=>{const c=cells[e.x];if(!c)return '';if(e.kind==='links')return [...new Set([...c.querySelectorAll('a[href]')].map(a=>a.href))].join('\n');const primary=c.querySelector('strong');return primary?text(c).replace(text(primary),'').trim():text(c)}))})];return {name:sheetName(table,i),rows}}
function collect(target){const root=document.querySelector(target);if(!root)throw Error('ไม่พบตารางข้อมูล');const summary=root.querySelector('#summary,#men-summary');if(summary&&text(summary).includes('กำลังโหลด'))throw Error('กำลังโหลดข้อมูล กรุณารอสักครู่');const tables=dailyTables([...root.querySelectorAll('table')].filter(visible)),sheets=tables.map(fromTable).filter(Boolean);if(!sheets.length)throw Error('ไม่มีข้อมูลตามตัวกรองที่เลือกให้ส่งออก');const section=root.closest('section[id]')||root,meta=[['รายการ','ข้อมูล'],['ส่งออกเมื่อ (เวลาไทย)',new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'medium'}).format(new Date())],['หน้าอ้างอิง',location.href],['ขอบเขต','เฉพาะตารางที่แสดง ตามผู้เล่น ตัวกรอง และลำดับที่เลือก ไม่รวมรูปกราฟ'],['หมายเหตุ','ช่องที่ยังไม่พบข้อมูลยืนยันคงข้อความเดิม ราคาเป็นตัวเลขเมื่อมีข้อมูล; สกอร์และอันดับเก็บคำอธิบายตามหน้าจอ']];for(const e of section.querySelectorAll('select,input:not([type="checkbox"]):not([type="button"])'))if(visible(e)&&e.value&&(e.type!=='radio'||e.checked)){const label=section.querySelector(`label[for="${e.id}"]`)||e.closest('label');meta.push([label?text(label).split('\n')[0]:e.getAttribute('aria-label')||e.id,e.tagName==='SELECT'?e.selectedOptions[0]?.textContent||e.value:e.value])}const selected=[...section.querySelectorAll('#event-list input:checked:not([data-tournament-master])')].map(e=>{
 const title=e.closest('[data-tournament-row]')?.querySelector('[data-view-tournament]')||e.closest('label');
 return title?text(title):e.getAttribute('aria-label')||'';
}).filter(Boolean);if(selected.length)meta.push(['ทัวร์นาเมนต์ที่เลือก',selected.join('\n')]);return [{name:'ข้อมูลการส่งออก',rows:meta,filter:false},...sheets]}
let activeUrl;
async function download(button){const status=document.getElementById('excel-status');button.disabled=true;try{status.textContent='กำลังสร้างไฟล์ Excel…';await new Promise(resolve=>setTimeout(resolve,0));const sheets=collect(button.dataset.excelTarget),bytes=workbook(sheets),blob=new Blob([bytes],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}),url=URL.createObjectURL(blob),a=document.createElement('a'),day=(button.dataset.excelName==='daily'?document.getElementById('daily-date')?.value:null)||new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());a.href=url;a.download='Rallybook-'+(button.dataset.excelName||'export')+'-'+day+'.xlsx';if(activeUrl)URL.revokeObjectURL(activeUrl);activeUrl=url;status.textContent='ไฟล์ Excel พร้อมแล้ว · '+(sheets.length-1)+' ชีตข้อมูล · ';a.textContent='ดาวน์โหลดไฟล์ Excel';status.append(a);a.click();}catch(e){status.textContent=e.message||'สร้างไฟล์ไม่สำเร็จ กรุณาลองอีกครั้ง'}finally{button.disabled=false}}
// CSV uses the same selected visible tables, metadata and links as Excel.
// Multiple tables get a table-name column and an aligned union of columns.
// Keep date/time as readable ISO strings, not Excel serial numbers.
function csvValue(raw){
 const c=raw&&typeof raw==='object'?raw:{value:raw},v=c.value;
 if(typeof v==='number'&&c.style===8)return new Date((v-25569)*86400000).toISOString().slice(0,10);
 if(typeof v==='number'&&c.style===9){const min=Math.round(v*1440);return String(Math.floor(min/60)).padStart(2,'0')+':'+String(min%60).padStart(2,'0')}
 return v??'';
}
function sheetsCSV(sheets){
 const groups=sheets.filter(s=>s?.rows?.length>1).map(s=>{
  const counts=new Map(),headers=s.rows[0].map(v=>{const h=String(csvValue(v)),n=(counts.get(h)||0)+1;counts.set(h,n);return {key:JSON.stringify([h,n]),label:n===1?h:h+' ('+n+')'}});
  return {name:s.name,headers,rows:s.rows.slice(1)};
 });
 if(!groups.length)throw Error('ไม่มีข้อมูลตามตัวกรองที่เลือกให้ส่งออก');
 const columns=new Map();for(const g of groups)for(const h of g.headers)if(!columns.has(h.key))columns.set(h.key,h.label);
 const keys=[...columns.keys()],multi=groups.length>1;
 const rows=[(multi?['ตารางข้อมูล']:[]).concat([...columns.values()])];
 for(const g of groups){const lookup=new Map(g.headers.map((h,i)=>[h.key,i]));for(const r of g.rows)rows.push((multi?[g.name]:[]).concat(keys.map(k=>csvValue(r[lookup.get(k)]))))}
 const quote=v=>'"'+String(v??'').replace(/^[\s\u0000-\u001f]*[=+@-]/,"'$&").replace(/"/g,'""')+'"';
 return '\uFEFF'+rows.map(r=>r.map(quote).join(',')).join('\r\n');
}
function mountCSV(){
 const buttons=[...document.querySelectorAll('[data-excel-target]')];
 for(const existing of buttons){
  const target=existing.dataset.excelTarget;
  // Existing page-specific CSV actions already provide specialized exports.
  if(target==='#sports-results'&&document.getElementById('sports-csv')||target==='#history'&&document.getElementById('csv'))continue;
  if(existing.dataset.csvMounted==='yes')continue;
  if(target==='#daily-results'&&document.getElementById('daily-csv-export'))continue;
  existing.dataset.csvMounted='yes';
  const button=document.createElement('button');button.type='button';
  button.textContent='Export CSV · '+(existing.textContent.split('·')[1]?.trim()||'ตามตัวกรอง');
  if(target==='#daily-results')button.id='daily-csv-export';
  existing.insertAdjacentElement('afterend',button);
  button.addEventListener('click',()=>{
   const status=document.getElementById('excel-status');
   try{
    const root=document.querySelector(target);
    if(!root)throw Error('ไม่พบตารางข้อมูล');
    let bytes;
    if(target==='#daily-results'){
     const tables=[...root.querySelectorAll('table.daily-table')].filter(visible);
     if(!tables.some(t=>t.rows.length>1))throw Error('ไม่มีข้อมูลตามตัวกรองที่เลือกให้ส่งออก');
     bytes=dailyCSV(tables);
    }else bytes=sheetsCSV(collect(target).slice(1));
    const url=URL.createObjectURL(new Blob([bytes],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');
    const day=(target==='#daily-results'?document.getElementById('daily-date')?.value:null)||new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
    a.href=url;a.download='Rallybook-'+(existing.dataset.excelName||'export')+'-'+day+'.csv';
    if(activeUrl)URL.revokeObjectURL(activeUrl);activeUrl=url;a.textContent='ดาวน์โหลดไฟล์ CSV';
    if(status){status.textContent='ไฟล์ CSV พร้อมแล้ว · ';status.append(a)}a.click();
   }catch(e){if(status)status.textContent=e.message||'สร้างไฟล์ CSV ไม่สำเร็จ';else alert(e.message)}
  });
 }
}
document.addEventListener('DOMContentLoaded',mountCSV);
if(document.readyState==='interactive'||document.readyState==='complete')mountCSV();
document.addEventListener('click',e=>{const button=e.target.closest('[data-excel-target]');if(button)download(button)});
window.RallybookExcel=Object.freeze({workbook,collect,fromTable,dailyCSV,dailyParts,dailyExcelCells,sheetsCSV,csvValue,mountCSV});
})();
