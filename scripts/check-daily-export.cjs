const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const context={window:{},document:{addEventListener(){}},TextEncoder,Uint8Array,DataView,Date,Intl,Set};
vm.createContext(context);
vm.runInContext(fs.readFileSync('dist/excel-export.js','utf8'),context);
const E=context.window.RallybookExcel;
const cell=(txt,dataset={},links=[])=>({innerText:txt,dataset,colSpan:1,classList:{contains:()=>false},querySelector:s=>s==='a[href]'?links[0]||null:null,querySelectorAll:s=>s==='a[href]'?links:[]});
function table(cls,headers,rows){
 const head={cells:headers.map(h=>cell(h))},body=rows.map(cells=>({cells,closest:()=>null}));
 return {rows:[head,...body],dataset:{},classList:{contains:k=>k===cls},closest:()=>null};
}
const combined='วัน / เวลาไทย', a=cell('2026-11-27\n09:15',{exportDate:'2026-11-27',exportTime:'09:15'},[{href:'https://example.com/match'}]),b=cell('2026-11-27\nรอประกาศเวลา',{exportDate:'2026-11-27',exportTime:''}),midnight=cell('2026-11-28\n00:00',{exportDate:'2026-11-28',exportTime:'00:00'});
const list=x=>JSON.parse(JSON.stringify(x));
for(const cls of ['daily-table','sports-table']){
 const t=table(cls,[combined,'ทีม A','ราคา A','ราคา B'],[[a,cell('Alpha'),cell('1.8'),cell('2.1')],[b,cell('Beta'),cell('2.0'),cell('1.7')],[midnight,cell('Gamma'),cell('3'),cell('1.4')]]);
 const s=E.fromTable(t,0),r=s.rows;
 assert.deepEqual(list(r[0].slice(0,5)),['วันที่','เวลาไทย','ทีม A','ราคา A','ราคา B']);
 assert.equal(r[1][0].value,46353);
 assert.equal(r[1][0].style,8);
 assert.equal(r[1][1].value,555/1440);
 assert.equal(r[1][1].style,9);
 assert.equal(r[1][2].value,'Alpha');assert.equal(r[1][3].value,1.8);assert.equal(r[1][4].value,2.1);
 assert.equal(r[1][5],'https://example.com/match');
 assert.equal(r[2][1].value,'');assert.equal(r[3][1].value,0);assert.equal(r[3][0].value,r[1][0].value+1);
 assert(r.every(row=>row.length===r[0].length));
 const zip=Buffer.from(E.workbook([s])),xml=zip.toString('utf8');
 assert(xml.includes('formatCode="yyyy-mm-dd"')&&xml.includes('formatCode="hh:mm"')&&xml.includes('cellXfs count="10"'));
 assert(xml.includes('<c r="A2" s="8"><v>46353</v></c>')&&xml.includes('<c r="B3" s="9"/>')&&xml.includes('<c r="B4" s="9"><v>0</v></c>'));
}
assert.deepEqual(list(E.dailyParts(cell('2026-11-27\n23:05'))),['2026-11-27','23:05']);
assert.deepEqual(list(E.dailyParts(cell('2026-11-31\n25:00',{exportDate:'2026-11-31',exportTime:'25:00'}))),['','']);
assert.deepEqual(list(E.dailyParts(cell('2026-11-27\nรอประกาศเวลา'))),['2026-11-27','']);
const first=table('sports-table',[combined,'ทีม A','ราคา A','ราคา B'],[[a,cell('=unsafe'),cell('2.0'),cell('3.0')]]);
const second=table('sports-table',[combined,'ทีม A','ราคา A','ราคา X','ราคา B'],[[b,cell('Beta'),cell('2.1'),cell('3.1'),cell('4.1')]]);
assert.deepEqual(E.dailyCSV([first,second]).slice(1).split('\r\n'),[
 '"วันที่","เวลาไทย","ทีม A","ราคา A","ราคา X","ราคา B"',
 '"2026-11-27","09:15","\'=unsafe","2.0","","3.0"',
 '"2026-11-27","","Beta","2.1","3.1","4.1"']);
const unrelated=table('history-table',[combined,'ข้อมูล'],[[a,cell('keep')]]);
assert.equal(E.fromTable(unrelated,0).rows[0][0],combined);
// A collapsed history grid can have empty innerText but still contributes blank CSV rows.
const detail=table('history-table',['',''],[[cell(''),cell('')],[cell(''),cell('')]]);
detail.parentElement={closest:selector=>selector.includes('table.sports-table')?first:null};
assert.equal(E.dailyCSV([first,detail,second]),E.dailyCSV([first,second]));
assert.equal(E.dailyCSV([detail]).split('\r\n').length,3);
for(const file of ['dist/daily.js','dist/sports-daily.js']) {
 const src=fs.readFileSync(file,'utf8');
 new vm.Script(src);
 assert(src.includes('data-export-date=')&&src.includes('data-export-time='));
}
assert(fs.readFileSync('dist/sports-daily.js','utf8').includes('RallybookExcel.dailyCSV('));
console.log('PASS: daily Excel/CSV Bangkok dates and times split, native formats, midnight, unknown time, alignment, grouping, links and CSV injection protection.');


const intl=cell('International Friendly\nInternational',{exportCompetition:'International Friendly',exportCountry:'International',exportRound:''});
const club=cell('League, "Cup"\nไทย · Final',{exportCompetition:'League, "Cup"',exportCountry:'ไทย',exportRound:'Final'});
const kind=cell('ชาย · ทีม',{exportGender:'ชาย',exportDiscipline:'ทีม'});
for(const sport of ['football','basketball','volleyball','badminton']){
 const t=table('sports-table',[combined,'ลีก / ทัวร์นาเมนต์','ประเภท','ทีม A','ราคา A'],[[midnight,intl,kind,cell('Alpha'),cell('1.85')],[a,club,kind,cell('Beta'),cell('2.10')]]);
 const r=E.fromTable(t,0).rows;
 assert.deepEqual(list(r[0]),['วันที่','เวลาไทย','ลีก / ทัวร์นาเมนต์','ประเทศ','รอบการแข่งขัน','เพศ','ประเภทการแข่งขัน','ทีม A','ราคา A','วัน / เวลาไทย · ลิงก์อ้างอิง']);
 assert.deepEqual(list(r[1].slice(2,7)),['International Friendly','International','','ชาย','ทีม']);
 assert.equal(r[1][7].value,'Alpha');assert.equal(r[1][8].value,1.85);
 const csv=E.dailyCSV([t]);assert(csv.includes('"2026-11-28","00:00","International Friendly","International","","ชาย","ทีม","Alpha","1.85"'));assert(csv.includes('"League, ""Cup""","ไทย","Final"'));assert(!csv.includes('International Friendly\nInternational'));
}
const tour=cell('Open\nไทย · WTA 125',{exportCompetition:'Open',exportCountry:'ไทย',exportLevel:'WTA 125'});
const type=cell('หญิง · เดี่ยว\nFinal',{exportGender:'หญิง',exportDiscipline:'เดี่ยว',exportRound:'Final'});
const tennis=table('daily-table',[combined,'รายการ / ประเทศ / ระดับ','ประเภท / รอบ','ผู้เล่น / ทีม A','ราคา A'],[[a,tour,type,cell('Alpha'),cell('1.90')],[b,cell('Unknown',{exportCompetition:'Unknown',exportCountry:'',exportLevel:''}),cell('',{exportGender:'',exportDiscipline:'',exportRound:''}),cell('Beta'),cell('2.00')]]);
const tr=E.fromTable(tennis,0).rows;
assert.deepEqual(list(tr[0].slice(0,10)),['วันที่','เวลาไทย','ทัวร์นาเมนต์','ประเทศ','ระดับทัวร์นาเมนต์','เพศ','ประเภทการแข่งขัน','รอบการแข่งขัน','ผู้เล่น / ทีม A','ราคา A']);
assert.deepEqual(list(tr[1].slice(2,8)),['Open','ไทย','WTA 125','หญิง','เดี่ยว','Final']);
assert.deepEqual(list(tr[2].slice(2,8)),['Unknown','','','','','']);
assert(E.dailyCSV([tennis]).includes('"2026-11-27","09:15","Open","ไทย","WTA 125","หญิง","เดี่ยว","Final","Alpha","1.90"'));
assert(E.dailyCSV([tennis]).includes('"2026-11-27","","Unknown","","","","","","Beta","2.00"'));
for(const file of ['dist/daily.js','dist/sports-daily.js']){
 const src=fs.readFileSync(file,'utf8');assert(src.includes('data-export-competition=')&&src.includes('data-export-country=')&&src.includes('data-export-round='));
}
// Mount and click the new tennis CSV button on a minimal browser DOM.
let onReady,button,anchor,clicked=false,blob;
const dailyControl={dataset:{excelTarget:'#daily-results',excelName:'daily'},textContent:'Export Excel · การแข่งขันตามตัวกรอง',insertAdjacentElement:(position,el)=>{assert.equal(position,'afterend');button=el}};
const doc={
 readyState:'loading',
 addEventListener:(name,fn)=>{if(name==='DOMContentLoaded')onReady=fn},
 querySelectorAll:()=>[dailyControl],querySelector:()=>({querySelectorAll:()=>[tennis]}),
 getElementById:id=>({'daily-csv-export':button,'daily-results':{querySelectorAll:()=>[tennis]},'daily-date':{value:'2026-11-27'},'excel-status':{append(){}}})[id],
 createElement:tag=>tag==='button'?{addEventListener:(name,fn)=>{assert.equal(name,'click');button.click=fn}}:(anchor={click:()=>{clicked=true}}),
};
const mounted={window:{},document:doc,getComputedStyle:()=>({display:'table'}),TextEncoder,Uint8Array,DataView,Date,Intl,Set,URL:{createObjectURL:b=>{blob=b;return 'blob:test'},revokeObjectURL(){}},Blob:class{constructor(parts,options){this.parts=parts;this.options=options}}};
vm.createContext(mounted);vm.runInContext(fs.readFileSync('dist/excel-export.js','utf8'),mounted);onReady();assert.equal(button.id,'daily-csv-export');const saved=button;onReady();assert.equal(button,saved);button.click();
assert(clicked);assert.equal(anchor.download,'Rallybook-daily-2026-11-27.csv');assert.equal(blob.options.type,'text/csv;charset=utf-8');assert(blob.parts[0].includes('"ทัวร์นาเมนต์","ประเทศ","ระดับทัวร์นาเมนต์"'));
console.log('PASS: independent league, country, level, gender, discipline, round fields; tennis CSV button and download; unchanged source labels and column order.');

const general=E.sheetsCSV([{name:'History',rows:[['Date','Price','Name','Reference'],[{value:46353,style:8},1.9,'  =unsafe','https://example.org/']]},{name:'Ranking',rows:[['Date','Rank','Name','Name'],[{value:0,style:9},42,'A','B']]}]);
assert(general.startsWith('\uFEFF'));
assert(general.includes('"ตารางข้อมูล","Date","Price","Name","Reference","Rank","Name (2)"'));
assert(general.includes('"History","2026-11-27","1.9","\'  =unsafe","https://example.org/","",""'));
assert(general.includes('"Ranking","00:00","","A","","42","B"'));
assert.throws(()=>E.sheetsCSV([]));
const nodes=[];
const mk=(target,label)=>({dataset:{excelTarget:target},textContent:label,insertAdjacentElement:(where,b)=>nodes.push(b)});
const controls=[mk('#women-content','Export Excel · หญิง'),mk('#men-content','Export Excel · ชาย'),mk('#calendar-results','Export Excel · รายการ'),mk('#daily-results','Export Excel · รายวัน'),mk('#sports-results','Export Excel'),mk('#history','Export Excel')];
const mock={querySelectorAll:()=>controls,getElementById:id=>['sports-csv','csv'].includes(id)?{}:null,createElement:()=>({addEventListener(){}}),addEventListener(){}};
const c2={...context,window:{},document:mock};
vm.createContext(c2);vm.runInContext(fs.readFileSync('dist/excel-export.js','utf8'),c2);c2.window.RallybookExcel.mountCSV();c2.window.RallybookExcel.mountCSV();
assert.equal(nodes.length,4);assert(nodes.every(b=>b.textContent.startsWith('Export CSV')));
console.log('PASS: CSV for shared Excel controls, multi-table column alignment, duplicate header preservation, dates, source links and no duplicate buttons');

const native={name:"กราฟ A's",rows:[['เวลาไทย','Book A'],[{value:46353.3333,style:10},{value:1.8,style:3}],[{value:46353.375,style:10},''],[{value:46353.4167,style:10},{value:2.1,style:3}]],chart:{title:'ราคาทดสอบ',yTitle:'ราคา',series:[{name:'Book A',xCol:0,yCol:1,count:3}]}};
const chartZip=Buffer.from(E.workbook([native])).toString('utf8');
for(const needle of ['xl/charts/chart1.xml','xl/drawings/drawing1.xml','xl/worksheets/_rels/sheet1.xml.rels','<drawing r:id="rId1"/>','<c:scatterStyle val="lineMarker"/>','<c:showVal val="1"/>','<c:ptCount val="3"/>','<c:dispBlanksAs val="gap"/>','formatCode="yyyy-mm-dd hh:mm:ss"','cellXfs count="11"','&apos;กราฟ A&apos;&apos;s&apos;!$A$2:$A$4'])assert(chartZip.includes(needle),needle);
assert(chartZip.includes('<c:pt idx="0"><c:v>1.8</c:v></c:pt>')&&chartZip.includes('<c:pt idx="2"><c:v>2.1</c:v></c:pt>'));
assert(!Buffer.from(E.workbook([{name:'normal',rows:[['A'],[1]]}])).toString('utf8').includes('xl/charts/'));
console.log('PASS: native Excel chart XML, data cache, relationships, and legacy chart-free exports.');

// Tournament table rows have an accessible checkbox and a separate title button.
const selection=[{closest:selector=>selector==='[data-tournament-row]'?{querySelector:()=>cell('ITF W35')}:null,getAttribute:()=>null},
 {closest:()=>null,getAttribute:()=> 'WTA 125'}, {closest:()=>null,getAttribute:()=>null}];
const exportSection={querySelectorAll:selector=>selector.includes('#event-list')?(assert(selector.includes(':not([data-tournament-master])')),selection):[]};
const exportRoot={querySelector:()=>null,querySelectorAll:()=>[tennis],closest:()=>exportSection};
context.document.querySelector=()=>exportRoot;
context.getComputedStyle=()=>({display:'table'});
context.location={href:'https://example.test/?section=daily'};
const selectedSheet=E.collect('#daily-results')[0];
assert.equal(selectedSheet.rows.find(r=>r[0]==='ทัวร์นาเมนต์ที่เลือก')[1],'ITF W35\nWTA 125');

{
 const header='เงินรางวัลรวม / พื้นสนามแข่งขัน';
 const prize='$2M\nในร่ม · ยังไม่ยืนยันพื้นสนาม';
 const refs=[{href:'https://example.test/prize'},{href:'https://example.test/court'}];
 const t=table('daily-table',[header,'ผู้เล่น / ทีม A','ราคา A'],[[cell(prize,{},refs),cell('Alpha'),cell('1.85')],[cell('ยังไม่พบยอดยืนยัน\nยังไม่ยืนยันพื้นสนาม'),cell('Beta'),cell('2.00')]]);
 const sheet=E.fromTable(t,0),r=sheet.rows;
 assert.deepEqual(list(r[0]),[header,'ผู้เล่น / ทีม A','ราคา A',header+' · ลิงก์อ้างอิง']);
 assert.equal(r[1][0].value,prize);assert.equal(r[1][1].value,'Alpha');assert.equal(r[1][2].value,1.85);
 assert.equal(r[1][3],refs.map(v=>v.href).join('\n'));
 assert.equal(r[2][0].value,'ยังไม่พบยอดยืนยัน\nยังไม่ยืนยันพื้นสนาม');
 const csv=E.dailyCSV([t]);
 assert(csv.includes('"'+header+'","ผู้เล่น / ทีม A","ราคา A"'));
 assert(csv.includes('"'+prize+'","Alpha","1.85"'));
 assert(!r[0].includes('เงินรางวัลรวม')&&!r[0].includes('พื้นสนามแข่งขัน'));
 console.log('PASS: Tennis combined prize/court single-column Excel/CSV data, unknown values, both source links, player and price alignment');
}
{
 const status='รอยืนยันผล',stamp='2026-12-10T14:34:00+07:00';
 const record=cell(status+'\nตรวจเมื่อ '+stamp,{exportStatus:status,exportChecked:stamp,exportOutcome:''});
 const tableBM=table('sports-table',['สถานะ / ผล','สกอร์'],[[record,cell('—')]]);
 tableBM.dataset.exportSport='badminton';
 assert.equal(E.dailyCSV([tableBM]).slice(1),'"สถานะ / ผล","ผลการแข่งขัน","เวลาตรวจต้นทาง","สกอร์"\r\n"รอยืนยันผล","","'+stamp+'","—"');
 console.log('PASS: Badminton CSV preserves pending status and original source timestamp separately');
}
