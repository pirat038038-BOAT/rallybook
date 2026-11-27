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
function workbook(input){const names=new Set(),sheets=input.map((s,i)=>{let base=String(s.name||'Sheet '+(i+1)).replace(/[\\/*?:\[\]]/g,' ').replace(/^'+|'+$/g,'').slice(0,31)||'Sheet';let name=base,n=1;while(names.has(name.toLowerCase())){const tail=' '+(++n);name=base.slice(0,31-tail.length)+tail}names.add(name.toLowerCase());return {...s,name}}),ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const files=[['[Content_Types].xml',`<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>${sheets.map((_,i)=>`<Override PartName="/xl/worksheets/sheet${i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join('')}</Types>`],['_rels/.rels','<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'],['xl/workbook.xml',`<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="${ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>${sheets.map((s,i)=>`<sheet name="${xml(s.name)}" sheetId="${i+1}" r:id="rId${i+1}"/>`).join('')}</sheets></workbook>`],['xl/_rels/workbook.xml.rels',`<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${sheets.map((_,i)=>`<Relationship Id="rId${i+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet${i+1}.xml"/>`).join('')}<Relationship Id="styles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>`],['xl/styles.xml',styles]];
for(const [i,s] of sheets.entries()){const rows=s.rows,width=Math.max(1,...rows.map(r=>r.length)),last=col(width-1)+Math.max(1,rows.length);const data=rows.map((r,y)=>`<row r="${y+1}"${y===0?' ht="42" customHeight="1"':''}>${r.map((raw,x)=>{const c=raw&&typeof raw==='object'?raw:{value:raw},v=c.value,style=y===0?1:(c.style||0),ref=col(x)+(y+1);if(v==null||v==='')return `<c r="${ref}" s="${style}"/>`;return typeof v==='number'&&Number.isFinite(v)?`<c r="${ref}" s="${style}"><v>${v}</v></c>`:`<c r="${ref}" s="${style}" t="inlineStr"><is><t xml:space="preserve">${xml(String(v).slice(0,32767))}</t></is></c>`}).join('')}</row>`).join('');
files.push([`xl/worksheets/sheet${i+1}.xml`,`<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="${ns}"><dimension ref="A1:${last}"/><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight="60"/><cols>${Array.from({length:width},(_,x)=>`<col min="${x+1}" max="${x+1}" width="${Math.max(14,Math.min(40,Math.max(...rows.slice(0,100).map(r=>String(r[x]?.value??r[x]??'').split('\n')[0].length))+3))}" customWidth="1"/>`).join('')}</cols><sheetData>${data}</sheetData>${rows.length>1&&s.filter!==false?`<autoFilter ref="A1:${last}"/>`:''}</worksheet>`])}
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
  if(isSports&&h==='ลีก / ทัวร์นาเมนต์')return {i,headers:['ลีก / ทัวร์นาเมนต์','ประเทศ','รอบการแข่งขัน'],keys:['exportCompetition','exportCountry','exportRound']};
  if(isTennis&&h==='ประเภท / รอบ')return {i,headers:['เพศ','ประเภทการแข่งขัน','รอบการแข่งขัน'],keys:['exportGender','exportDiscipline','exportRound']};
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
  return [label?text(label):text(cell),parts[0]||'',parts.slice(1).join(' · ')];
 }
 const detail=cell.querySelector('small'),full=text(cell);
 const main=detail?full.slice(0,Math.max(0,full.lastIndexOf(text(detail)))).trim():full;
 const parts=main.split(' · ');
 return [parts[0]||'',parts[1]||'',...(spec.keys.length===3?[detail?text(detail):'']:[])];
}
function expandDaily(schema,cells,values,excel){
 return schema.flatMap(spec=>spec.date?(excel?dailyExcelCells(cells[spec.i]):dailyParts(cells[spec.i])):spec.keys?fieldParts(spec,cells[spec.i]):[values[spec.i]]);
}
function dailyCSV(tables){
 const groups=[];
 for(const table of tables){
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
function collect(target){const root=document.querySelector(target);if(!root)throw Error('ไม่พบตารางข้อมูล');const summary=root.querySelector('#summary,#men-summary');if(summary&&text(summary).includes('กำลังโหลด'))throw Error('กำลังโหลดข้อมูล กรุณารอสักครู่');const tables=[...root.querySelectorAll('table')].filter(visible),sheets=tables.map(fromTable).filter(Boolean);if(!sheets.length)throw Error('ไม่มีข้อมูลตามตัวกรองที่เลือกให้ส่งออก');const section=root.closest('section[id]')||root,meta=[['รายการ','ข้อมูล'],['ส่งออกเมื่อ (เวลาไทย)',new Intl.DateTimeFormat('th-TH',{timeZone:'Asia/Bangkok',dateStyle:'medium',timeStyle:'medium'}).format(new Date())],['หน้าอ้างอิง',location.href],['ขอบเขต','เฉพาะตารางที่แสดง ตามผู้เล่น ตัวกรอง และลำดับที่เลือก ไม่รวมรูปกราฟ'],['หมายเหตุ','ช่องที่ยังไม่พบข้อมูลยืนยันคงข้อความเดิม ราคาเป็นตัวเลขเมื่อมีข้อมูล; สกอร์และอันดับเก็บคำอธิบายตามหน้าจอ']];for(const e of section.querySelectorAll('select,input:not([type="checkbox"]):not([type="button"])'))if(visible(e)&&e.value&&(e.type!=='radio'||e.checked)){const label=section.querySelector(`label[for="${e.id}"]`)||e.closest('label');meta.push([label?text(label).split('\n')[0]:e.getAttribute('aria-label')||e.id,e.tagName==='SELECT'?e.selectedOptions[0]?.textContent||e.value:e.value])}const selected=[...section.querySelectorAll('#event-list input:checked')].map(e=>text(e.closest('label')));if(selected.length)meta.push(['ทัวร์นาเมนต์ที่เลือก',selected.join('\n')]);return [{name:'ข้อมูลการส่งออก',rows:meta,filter:false},...sheets]}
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
