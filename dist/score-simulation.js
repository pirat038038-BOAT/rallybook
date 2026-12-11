"use strict";
const $=id=>document.getElementById(id), names=["START","CONFIG","BETS","SCENARIOS","ENGINE","RESULTS","RULES","TEST_CASES"];
const markets={"1X2":["1","X","2"],DC:["1X","X2","12"],AH:["A","B"],OU:["Over","Under"]};
const configKeys=["Sport","Competition rule","Score metric","Phases to include","Period label","Starting bankroll","Scenario count","Settlement scope"];
const defaultConfig=["Football","Standard / edit as needed","Points",2,"FT",6000,30,"Regular time only"];
const rulesDefault=[
["Football","2 halves","Points","FT, HT, H1, H2, minute","1X2 / DC / AH / OU","FT = 90 นาที + ทดเจ็บ; Extra time แยกตลาด"],
["Basketball","4 quarters (+OT)","Points","FT, Q1–Q4, HT, minute","1X2 / AH / OU","OT ขึ้นกับตลาด"],
["Tennis","3 or 5 sets","Units won / Points","MATCH, SET1–5, GAME, POINT","Winner / AH / OU","Match winner นับเซต; game handicap ต้องเก็บจำนวนเกม"],
["Volleyball","3 or 5 sets","Units won / Points","MATCH, SET1–5, POINT","Winner / AH / OU","ต้องตรวจสกอร์ถึงแต้มขั้นต่ำและชนะห่าง 2 แต้ม"],
["Badminton","3 games","Units won / Points","MATCH, GAME1–3, POINT","Winner / AH / OU","ตรวจคะแนนแต่ละเกมและแต้มสูงสุด"],
["Table Tennis","5 or 7 games","Units won / Points","MATCH, GAME, POINT","Winner / AH / OU","best-of-7 เกินข้อจำกัด 5 ช่วง"],
["Ice Hockey","3 periods","Points","FT, P1–P3, OT","1X2 / AH / OU","3 periods regulation และ OT แยก"],
["Baseball","9+ innings","Points","FT, INNING, 1st 5","1X2 / AH / OU","ยังไม่รองรับ 9 innings"],
["American Football","4 quarters (+OT)","Points","FT, Q1–Q4, HT","1X2 / AH / OU","เลือกรวม/ไม่รวม OT ตามตลาด"],
["Others","custom","Points / Units won","CUSTOM","1X2 / DC / AH / OU","ต้องเพิ่มกฎเฉพาะกีฬา"] ];
const testDefault=[["1X2","1",0,2,1,1.9,1000,900],["1X2","X",0,1,1,3.2,1000,2200],["DC","1X",0,1,1,1.36,1000,360],["DC","X2",0,2,1,1.64,1000,-1000],["AH","A",-.25,1,1,1.95,1000,-500],["AH","A",-.75,1,0,1.95,1000,475],["AH","B",.75,1,0,1.82,800,-400],["OU","Over",2.5,2,1,1.85,1000,850],["OU","Under",2.25,1,1,1.95,900,427.5],["OU","Under",2.25,2,1,1.95,900,-900],["AH","A",0,1,1,1.9,1000,0],["OU","Over",2,1,1,1.9,1000,0]];
const defaultBets=[["1X2","1",0,1.9,1000,"ทีม A ชนะ"],["1X2","X",0,3.2,500,"เสมอ"],["DC","1X",0,1.36,1000,"A หรือเสมอ"],["DC","X2",0,1.64,700,"B หรือเสมอ"],["AH","A",-.25,1.95,1000,"A -0.25"],["AH","B",.75,1.82,800,"B +0.75"],["OU","Over",2.5,1.85,1000,"สูง 2.5"],["OU","Under",2.25,1.95,900,"ต่ำ 2.25"]];
const scoreDefaults=[[0,0,0,0],[0,0,1,0],[0,0,0,1],[0,0,1,1],[1,0,1,0],[0,1,0,1],[1,0,1,1],[0,1,1,1],[1,1,1,1],[1,0,2,0],[0,1,0,2],[1,0,2,1],[0,1,1,2],[1,1,2,1],[1,1,1,2],[1,1,2,2],[2,0,2,0],[0,2,0,2],[2,0,2,1],[0,2,1,2],[2,1,2,1],[1,2,1,2],[2,1,2,2],[1,2,2,2],[2,2,2,2],[2,0,3,0],[0,2,0,3],[2,0,3,1],[0,2,1,3],[2,2,3,3]];
function defaults(){return {config:[...defaultConfig],bets:defaultBets.map((b,i)=>["B"+String(i+1).padStart(2,"0"),...b.slice(0,5),"FT","Yes",b[5],""]),scenarios:scoreDefaults.map((s,i)=>[i+1,...s,0,0,0,0,0,0]),rules:rulesDefault.map(r=>[...r]),tests:testDefault.map(r=>[...r])};}
function validBet(b){return Object.hasOwn(markets,b[1])&&markets[b[1]].includes(String(b[2]))&&Number.isFinite(b[3])&&Math.abs(b[3]*4-Math.round(b[3]*4))<1e-8&&(b[1]!=="OU"||b[3]>=0)&&Number.isFinite(b[4])&&b[4]>1&&Number.isFinite(b[5])&&b[5]>0;}
function settle(m,p,l,a,b,o,s){let c=m==="AH"?(p==="A"?a-b:b-a)+l:m==="OU"?(p==="Over"?a+b-l:l-a-b):m==="1X2"?((p==="1"&&a>b)||(p==="X"&&a===b)||(p==="2"&&a<b)?1:-1):((p==="1X"&&a>=b)||(p==="X2"&&a<=b)||(p==="12"&&a!==b)?1:-1);const split=(m==="AH"||m==="OU")&&Math.abs(Math.round(l*4))%2===1;const c1=split?c-.25:c,c2=split?c+.25:null;const f=(v,stake)=>v>0?stake*(o-1):v<0?-stake:0;const p1=f(c1,split?s/2:s),p2=split?f(c2,s/2):0,net=p1+p2;return {c1,c2,p1,p2,net,outcome:split&&Math.sign(c1)!==Math.sign(c2)?net>0?"HALF WIN":net<0?"HALF LOSS":"PUSH":net>0?"WIN":net<0?"LOSS":"PUSH"};}
function metrics(row,c){let a=0,b=0,u=0,v=0;for(let i=0;i<c[3];i++){const x=row[1+i*2],y=row[2+i*2];a+=x;b+=y;u+=Number(x>y);v+=Number(y>x);}return {a,b,u,v,x:c[2]==="Units won"?u:a,y:c[2]==="Units won"?v:b};}
function checkData(d){const c=d.config;if(!rulesDefault.some(r=>r[0]===c[0])&&c[0]!=="Other"||!["Points","Units won"].includes(c[2])||!Number.isInteger(c[3])||c[3]<1||c[3]>5||c[6]!==30||!c[4]||!Number.isFinite(c[5])||c[5]<0)throw Error("CONFIG ไม่ตรงรูปแบบ (1–5 ช่วง, 30 scenarios, metric, bankroll)");if(d.bets.length!==8||new Set(d.bets.map(b=>b[0])).size!==8||d.bets.some(b=>!b[0]||!["Yes","No"].includes(b[7])||!b[6]||(b[7]==="Yes"&&!validBet(b))))throw Error("BETS ต้องมี 8 Bill ID ไม่ซ้ำ พร้อม Market/Pick/Line/Odds/Stake/Period/Enabled ที่ถูกต้อง");if(d.scenarios.length!==30||new Set(d.scenarios.map(r=>r[0])).size!==30||d.scenarios.some(r=>!Number.isInteger(r[0])||r[0]<1||r[0]>30||r.length!==11||r.slice(1).some(x=>!Number.isSafeInteger(x)||x<0)))throw Error("SCENARIOS ต้องมี No. 1–30 ไม่ซ้ำและคะแนนจำนวนเต็มไม่ติดลบครบ 10 ช่อง");if(!d.rules.length||!d.tests.length||d.tests.some(t=>!validBet(["",t[0],t[1],t[2],t[5],t[6]])||t.slice(2).some(x=>!Number.isFinite(x))||t[3]<0||t[4]<0))throw Error("RULES / TEST_CASES ไม่ครบหรือข้อมูลไม่ถูกต้อง");}
let state=defaults(),pending=null,last=[],raw=null;
function el(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text??"");if(cls)e.className=cls;return e;}
function table(target,headers,rows){const root=typeof target==="string"?$(target):target;root.replaceChildren();const t=el("table"),head=el("thead"),tr=el("tr");headers.forEach(h=>tr.append(el("th",h)));head.append(tr);t.append(head);const body=el("tbody");rows.forEach(row=>{const tr=el("tr");row.forEach(v=>{const td=el("td");if(v instanceof Node)td.append(v);else if(v&&typeof v==="object"){td.textContent=v.text;td.className=v.cls||"";}else td.textContent=String(v??"");tr.append(td);});body.append(tr);});t.append(body);root.append(t);}
const fmt=n=>Number.isFinite(n)?n.toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2}):"—";
function money(n){return {text:fmt(n),cls:n===null?"skip":n>0?"pos":n<0?"neg":"zero"};}
function field(value,type,options,change){const input=options?el("select"):el("input");if(options){options.forEach(o=>{const e=el("option",o);e.value=o;input.append(e);});if(!options.includes(String(value)))input.append(el("option",value));}else{input.type=type; if(type==="number")input.step="any";}input.value=value;input.addEventListener("change",()=>{change(type==="number"&&!options?(input.value.trim()===""?NaN:Number(input.value)):input.value);calculate();});return input;}
function render(){const cg=$("configGrid");cg.replaceChildren();const opts={0:[...rulesDefault.map(r=>r[0]),"Other"],2:["Points","Units won"],3:["1","2","3","4","5"]};configKeys.forEach((k,i)=>{let label=el("label",k);if(i===6)label.append(el("b",30));else label.append(field(state.config[i],[3,5].includes(i)?"number":"text",opts[i],v=>{state.config[i]=i===3?Number(v):v;}));cg.append(label);});const betHeaders=["Bill ID","Market","Pick","Line","Odds","Stake","Period","Enabled","Description","Notes","P/L min","P/L max"];table("betGrid",betHeaders,state.bets.map((b,i)=>[...b.map((v,j)=>field(v,[3,4,5].includes(j)?"number":"text",j===1?Object.keys(markets):j===2?markets[b[1]]:j===7?["Yes","No"]:null,x=>{b[j]=x;if(j===1){b[2]=markets[x][0];render();}})),Object.assign(el("span","—"),{id:"min"+i}),Object.assign(el("span","—"),{id:"max"+i})]));table("scenarioGrid",["No.","P1 A","P1 B","P2 A","P2 B","P3 A","P3 B","P4 A","P4 B","P5 A","P5 B","Points A","Points B","Units A","Units B","Metric A","Metric B","Total"],state.scenarios.map((r,i)=>[r[0],...r.slice(1).map((v,j)=>field(v,"number",null,x=>r[j+1]=x)),...Array.from({length:7},(_,j)=>Object.assign(el("span","—"),{id:"m"+i+"-"+j}))]));table("ruleGrid",["Sport","Phases","Metric","Common periods","Example markets","Important settlement notes"],state.rules);calculate();}
function calculate(){let error="";try{checkData(state);}catch(e){error=e.message;}const c=state.config,eng=[],res=[],values=state.bets.map(()=>[]);let skipped=0;const active=state.bets.filter(b=>b[7]==="Yes"&&b[6]===c[4]),stake=active.reduce((s,b)=>s+b[5],0);$("warning").textContent=error||("รายการที่นับ: "+active.length+"/8 | เงินจำลองรวม "+fmt(stake)+(stake>c[5]?" | สูงกว่าทุนเริ่มต้น":"")+" | ทุกสกอร์เป็นสมมติฐาน ไม่ใช่ความน่าจะเป็น");$("export").disabled=!!error;if(!error){state.scenarios.forEach((r,i)=>{const m=metrics(r,c);[m.a,m.b,m.u,m.v,m.x,m.y,m.x+m.y].forEach((x,j)=>$("m"+i+"-"+j).textContent=x);let out=state.bets.map((b,j)=>{let z=null;if(b[7]==="Yes"&&b[6]===c[4])z=settle(b[1],b[2],b[3],m.x,m.y,b[4],b[5]);if(z)values[j].push(z.net);else skipped++;eng.push([r[0],b[0],b[1],b[2],b[3],b[4],b[5],m.x,m.y,m.x-m.y,z?.c1,z?.c2,z?money(z.p1):"",z?money(z.p2):"",money(z?.net??null),z?.outcome??"SKIP"]);return z?.net??null;});res.push({id:r[0],score:m.x+":"+m.y,out,net:out.some(n=>n!==null)?out.reduce((s,n)=>s+(n??0),0):null});});}else{state.scenarios.forEach((r,i)=>{for(let j=0;j<7;j++)$("m"+i+"-"+j).textContent="—";});}values.forEach((v,i)=>{ $("min"+i).textContent=fmt(v.length?Math.min(...v):null);$("max"+i).textContent=fmt(v.length?Math.max(...v):null);});last=res;const n=res.map(r=>r.net).filter(Number.isFinite),max=n.length?Math.max(...n):null,min=n.length?Math.min(...n):null;const kpi=$("kpis");kpi.replaceChildren();[["Best scenario",fmt(max)],["Worst scenario",fmt(min)],["Positive outcomes",n.filter(x=>x>0).length],["Negative outcomes",n.filter(x=>x<0).length],["Break even",n.filter(x=>x===0).length],["Skipped calculations",skipped]].forEach(([k,v])=>{let e=el("div",k,"card");e.append(el("b",v));kpi.append(e);});table("resultGrid",["No.","Score",...state.bets.map(b=>b[0]),"Net P/L","Status","Bankroll after"],res.map(r=>[r.id,r.score,...r.out.map(money),money(r.net),r.net===null?"SKIP":r.net>0?"PROFIT":r.net<0?"LOSS":"BREAK EVEN",r.net===null?"—":fmt(c[5]+r.net)]));table("engineGrid",["Scenario","Bill","Market","Pick","Line","Odds","Stake","Metric A","Metric B","Diff","Component 1","Component 2","P/L 1","P/L 2","Net P/L","Outcome"],eng);const chart=$("chart");chart.replaceChildren();let scale=Math.max(1,...n.map(Math.abs));res.forEach(r=>{const col=el("div",undefined,"barcol"),up=el("div",undefined,"upper"),down=el("div",undefined,"lower"),bar=el("div",undefined,"bar "+(r.net>0?"pos":r.net<0?"neg":"zero"));bar.style.height=(r.net===0?2:100*Math.abs(r.net??0)/scale)+"%";bar.title=r.score+" / "+fmt(r.net);if(r.net!==null)(r.net>=0?up:down).append(bar);col.append(up,down,el("span",r.id));chart.append(col);});table("testGrid",["Market","Pick","Line","Score A","Score B","Odds","Stake","Expected P/L","Actual P/L","Result"],state.tests.map(t=>{let z=settle(...t.slice(0,7));return [...t,fmt(z.net),Math.abs(z.net-t[7])<1e-7?"PASS":"FAIL"];}));}
const textDecoder=new TextDecoder("utf-8",{fatal:true});
function xml(bytes){const d=new DOMParser().parseFromString(textDecoder.decode(bytes),"application/xml");if(d.querySelector("parsererror")||d.doctype)throw Error("XML ไม่ถูกต้อง");return d;}
function tags(d,n){return Array.from(d.getElementsByTagNameNS("*",n));}
async function unzip(file){if(file.size>12*1024*1024)throw Error("ไฟล์เกิน 12 MB");const u=new Uint8Array(await file.arrayBuffer()),v=new DataView(u.buffer);const U16=i=>v.getUint16(i,true),U32=i=>v.getUint32(i,true);let end=u.length-22;while(end>=Math.max(0,u.length-65557)&&U32(end)!==0x06054b50)end--;if(end<0||U32(end)!==0x06054b50)throw Error("ไม่ใช่ XLSX ZIP");const count=U16(end+10);let ptr=U32(end+16),total=0;const entries=new Map();if(count>1000||U16(end+4)!==0||U16(end+6)!==0)throw Error("ZIP ไม่รองรับ");for(let i=0;i<count;i++){if(U32(ptr)!==0x02014b50)throw Error("ZIP directory เสียหาย");const flags=U16(ptr+8),method=U16(ptr+10),compressed=U32(ptr+20),size=U32(ptr+24),nl=U16(ptr+28),xl=U16(ptr+30),cl=U16(ptr+32),offset=U32(ptr+42),name=textDecoder.decode(u.slice(ptr+46,ptr+46+nl));ptr+=46+nl+xl+cl;if(entries.has(name)||flags&1||size>15*1024*1024||(total+=size)>40*1024*1024)throw Error("ZIP เกินขีดจำกัดหรือเข้ารหัส");entries.set(name,{method,compressed,size,offset});}return async name=>{const e=entries.get(name);if(!e)throw Error("ไม่พบ "+name);if(U32(e.offset)!==0x04034b50)throw Error("ZIP entry ไม่ถูกต้อง");const start=e.offset+30+U16(e.offset+26)+U16(e.offset+28);if(start+e.compressed>u.length)throw Error("ZIP เสียหาย");let out=u.slice(start,start+e.compressed);if(e.method===8){const stream=new Blob([out]).stream().pipeThrough(new DecompressionStream("deflate-raw"));const reader=stream.getReader(),chunks=[];let len=0;while(true){const {done,value}=await reader.read();if(done)break;len+=value.length;if(len>e.size){await reader.cancel();throw Error("ZIP size mismatch");}chunks.push(value);}out=new Uint8Array(len);let at=0;for(const b of chunks){out.set(b,at);at+=b.length;}}else if(e.method!==0)throw Error("ZIP compression ไม่รองรับ");if(out.length!==e.size)throw Error("ZIP size mismatch");return out;};}
async function readWorkbook(file){const get=await unzip(file),book=xml(await get("xl/workbook.xml")),rels=xml(await get("xl/_rels/workbook.xml.rels"));let shared=[];const relMap=new Map(tags(rels,"Relationship").filter(r=>r.getAttribute("TargetMode")!=="External").map(r=>[r.getAttribute("Id"),r.getAttribute("Target")]));const resolve=t=>{if(!t||t.includes("..")||t.includes(":"))throw Error("Invalid XLSX relationship");return t.startsWith("/")?t.slice(1):"xl/"+t;};const sr=tags(rels,"Relationship").find(r=>(r.getAttribute("Type")||"").endsWith("/sharedStrings"));if(sr)shared=tags(xml(await get(resolve(sr.getAttribute("Target")))),"si").map(s=>tags(s,"t").map(t=>t.textContent).join(""));const sheets={};for(const s of tags(book,"sheet")){const name=s.getAttribute("name");if(!names.includes(name))continue;if(sheets[name])throw Error("Sheet ซ้ำ");const id=s.getAttributeNS("http://schemas.openxmlformats.org/officeDocument/2006/relationships","id")||s.getAttribute("r:id");const d=xml(await get(resolve(relMap.get(id))));let cells={};for(const cell of tags(d,"c")){const addr=cell.getAttribute("r"),type=cell.getAttribute("t"),v=tags(cell,"v")[0]?.textContent,f=tags(cell,"f")[0]?.textContent;if(!/^[A-Z]{1,3}[1-9][0-9]{0,5}$/.test(addr)||Object.keys(cells).length>15000)throw Error("เซลล์เกินขอบเขต");let value=type==="inlineStr"?tags(cell,"t").map(x=>x.textContent).join(""):type==="s"?shared[Number(v)]:type==="str"||type==="e"?v:v===undefined?"":Number(v);if(f!==undefined||value!==""&&value!==undefined)cells[addr]={value,formula:f};}sheets[name]=cells;}if(names.some(n=>!sheets[n]))throw Error("ต้องมีครบ 8 Sheet: "+names.join(", "));return sheets;}
function mapWorkbook(s){function val(sheet,addr,required=true){const x=s[sheet][addr];if(x?.formula!==undefined)throw Error("ช่องนำเข้าต้องเป็นค่าที่กรอก ไม่ใช่สูตร: "+sheet+"!"+addr);if(required&&(x?.value===undefined||x.value===""))throw Error("ข้อมูลขาด: "+sheet+"!"+addr);return x?.value??"";}const cols=(sheet,row,letters)=>letters.map(l=>val(sheet,l+row));const num=(v)=>{if(v===""||!Number.isFinite(Number(v)))throw Error("ค่าตัวเลขไม่ถูกต้อง");return Number(v);};const expectedHeaders={BETS:["Bill ID","Market","Pick","Line","Odds","Stake","Period","Enabled","Description","P/L min","P/L max","Notes"],SCENARIOS:["No.","Scenario","P1 A","P1 B","P2 A","P2 B","P3 A","P3 B","P4 A","P4 B","P5 A","P5 B","Points A","Points B","Units A","Units B","Metric A","Metric B","Total"],ENGINE:["Scenario","Bill","Market","Pick","Line","Odds","Stake","Metric A","Metric B","Diff","Component 1","Component 2","P/L 1","P/L 2","Net P/L","Outcome"],RESULTS:["No.","Score"],RULES:["Sport","Phases","Metric","Common periods","Example markets","Important settlement notes"],TEST_CASES:["Market","Pick","Line","Score A","Score B","Odds","Stake","Expected P/L"]};for(const [sheet,headers] of Object.entries(expectedHeaders)){const row=["SCENARIOS","RESULTS"].includes(sheet)?4:3;headers.forEach((h,i)=>{if(val(sheet,String.fromCharCode(65+i)+row)!==h)throw Error(sheet+" header mismatch: "+h);});}if(val("RESULTS","K4")!=="Net P/L"||val("RESULTS","L4")!=="Status")throw Error("RESULTS header mismatch");const c=configKeys.map((k,i)=>{if(val("CONFIG","A"+(i+3))!==k)throw Error("CONFIG header mismatch: "+k);return val("CONFIG","B"+(i+3));});[3,5,6].forEach(i=>c[i]=num(c[i]));const bets=Array.from({length:8},(_,i)=>{let r=i+4,b=cols("BETS",r,["A","B","C","D","E","F","G","H"]);b[2]=String(b[2]);[3,4,5].forEach(j=>b[j]=num(b[j]));return [...b,val("BETS","I"+r,false),val("BETS","L"+r,false)];});const scenarios=Array.from({length:30},(_,i)=>cols("SCENARIOS",i+5,["A","C","D","E","F","G","H","I","J","K","L"]).map(num));const rules=Array.from({length:10},(_,i)=>cols("RULES",i+4,["A","B","C","D","E","F"]));const tests=Array.from({length:12},(_,i)=>{const t=cols("TEST_CASES",i+4,["A","B","C","D","E","F","G","H"]);return [t[0],String(t[1]),...t.slice(2).map(num)];});bets.forEach((b,i)=>{if(val("RESULTS",String.fromCharCode(67+i)+"4")!==b[0])throw Error("RESULTS Bill ID mismatch: "+b[0]);});const data={config:c,bets,scenarios,rules,tests};checkData(data);return data;}
// Cached workbook values are evidence only; never executed or used as input.
function reconcileWorkbook(s,d){
 const groups={SCENARIOS:{match:0,different:0,missing:0},ENGINE:{match:0,different:0,missing:0},RESULTS:{match:0,different:0,missing:0},BETS:{match:0,different:0,missing:0}};
 const issues=[];
 function compare(sheet,addr,expected){
  const actual=s[sheet]?.[addr]?.value,g=groups[sheet];
  const missing=actual===undefined||actual==="";
  const ok=typeof expected==="number"?typeof actual==="number"&&Math.abs(actual-expected)<=Math.max(1e-7,Math.abs(expected)*1e-12):String(actual)===String(expected);
  if(expected===null&&missing){g.match++;return;}
  if(missing){g.missing++;issues.push([sheet,addr,"ไม่มีค่า cache",expected??"SKIP"]);}else if(ok){g.match++;}else{g.different++;issues.push([sheet,addr,actual,expected??"SKIP"]);}
 }
 const perBill=d.bets.map(()=>[]),totals=[];
 d.scenarios.forEach((row,i)=>{
  const m=metrics(row,d.config),rr=i+5;
  compare("SCENARIOS","B"+rr,m.x+":"+m.y);
  [m.a,m.b,m.u,m.v,m.x,m.y,m.x+m.y].forEach((v,j)=>compare("SCENARIOS",String.fromCharCode(77+j)+rr,v));
  let net=0,count=0;
  d.bets.forEach((b,j)=>{
   const enabled=b[7]==="Yes"&&b[6]===d.config[4];
   const value=enabled?settle(b[1],b[2],b[3],m.x,m.y,b[4],b[5]).net:null;
   compare("ENGINE","O"+(4+i*8+j),value);
   compare("RESULTS",String.fromCharCode(67+j)+rr,value);
   if(value!==null){net+=value;count++;perBill[j].push(value);}
  });
  if(count)totals.push(net);
  compare("RESULTS","A"+rr,row[0]);compare("RESULTS","B"+rr,m.x+":"+m.y);
  compare("RESULTS","K"+rr,count?net:null);
  compare("RESULTS","L"+rr,count?(net>1e-7?"PROFIT":net< -1e-7?"LOSS":"BREAK EVEN"):"SKIP");
 });
 perBill.forEach((v,i)=>{compare("BETS","J"+(i+4),v.length?Math.min(...v):null);compare("BETS","K"+(i+4),v.length?Math.max(...v):null);});
 compare("RESULTS","B38",totals.length?Math.max(...totals):null);
 compare("RESULTS","B39",totals.length?Math.min(...totals):null);
 compare("RESULTS","B40",totals.filter(n=>n>1e-7).length);
 compare("RESULTS","B41",totals.filter(n=>n< -1e-7).length);
 const tests=d.tests.map((t,i)=>({row:i+4,pass:Math.abs(settle(...t.slice(0,7)).net-t[7])<1e-7}));
 return {groups,issues,tests};
}
function showAudit(report){
 const root=$("auditBox");root.replaceChildren();
 root.append(el("h3","Import reconciliation · Excel cached values vs Web calculation"));
 const sum=Object.values(report.groups).reduce((a,g)=>[a[0]+g.match,a[1]+g.different,a[2]+g.missing],[0,0,0]);
 root.append(el("p","ตรงกัน "+sum[0]+" | ต่างกัน "+sum[1]+" | cache ขาด "+sum[2]+" | Reference tests "+report.tests.filter(t=>t.pass).length+"/"+report.tests.length));
 const box=el("div",undefined,"scroll");root.append(box);
 table(box,["Sheet","ตรงกัน","ต่างกัน","ไม่มี cache"],Object.entries(report.groups).map(([n,g])=>[n,g.match,g.different,g.missing]));
 if(report.issues.length){const detail=el("details");detail.open=true;const grid=el("div",undefined,"scroll");detail.append(el("summary","รายละเอียดความแตกต่าง (ไม่ใช้ค่า cache แทนผลคำนวณ)"),grid);root.append(detail);table(grid,["Sheet","Cell","Excel cache","Web calculated"],report.issues);}
 root.append(el("p","Web รวมเฉพาะช่วงที่ CONFIG กำหนดสำหรับทั้ง A และ B; Excel ต้นแบบมีสูตร Points ที่รวมครบ 5 ช่วง และสูตร Units B ใช้ <= ในบางเงื่อนไข จึงอาจต่างกันเมื่อแก้ช่วงหรือคะแนน. เก็บสูตรเดิมใน Preview และไม่แก้ไขไฟล์ต้นฉบับ."));
}
function showPreview(s){const root=$("previewBox");root.replaceChildren();names.forEach(name=>{const cells=s[name],d=el("details"),summary=el("summary",name+" · "+Object.keys(cells).length+" เซลล์ (กดดูทั้งหมด)"),wrap=el("div",undefined,"scroll");d.append(summary,wrap);table(wrap,["Cell","Original value / cached value","Formula (ไม่รัน)"],Object.entries(cells).map(([k,v])=>[k,v.value,v.formula===undefined?"":"="+v.formula]));root.append(d);});}

function snapshotSheets(d){
 checkData(d);if(d.tests.some(t=>Math.abs(settle(...t.slice(0,7)).net-t[7])>1e-7))throw Error("Reference tests ไม่ผ่าน");
 const s=Object.fromEntries(names.map(n=>[n,{}]));
 const put=(n,row,arr)=>arr.forEach((value,i)=>{if(value!==null&&value!==undefined&&value!=="")s[n][String.fromCharCode(65+i)+row]={value};});
 names.forEach(n=>put(n,1,[n+" • RALLYBOOK WEB SNAPSHOT"]));
 put("START",1,["MULTI-SPORT | SCORE SIMULATOR • WEB SNAPSHOT"]);
 put("START",2,["Values only; reimport to recalculate."]);
 [["เป้าหมาย","จำลอง 30 สถานการณ์ x 8 บิลพร้อมกัน"],["1 • CONFIG","เลือกกีฬา หน่วยคะแนน และจำนวนช่วงที่ใช้งาน"],["2 • BETS","ป้อนประเภทเดิมพัน, Side, Line, Odds, Stake และช่วงตัดสิน"],["3 • SCENARIOS","แก้คะแนน 1–5 ช่วง/เซตของสกอร์จำลอง 30 แบบ"],["4 • RESULTS","ดู P/L ตามทุกบิล × ทุก Scenario"],["5 • ENGINE","ตารางคำนวณแยก 2 ครึ่งราคา สำหรับ 0.25 / 0.75"],["6 • RULES","ข้อจำกัดและ mapping กติกาแต่ละกีฬา"],["หมายเหตุ","ต้นแบบตัวเลข ไม่เชื่อมต่อราคาจริง/ผลจริง"],["สีน้ำเงิน","กำไร (P/L > 0)"],["สีแดง","ขาดทุน (P/L < 0)"],["สีเหลือง","คืนทุน (P/L = 0)"]].forEach((a,i)=>put("START",i+3,a));
 configKeys.forEach((k,i)=>put("CONFIG",i+3,[k,d.config[i]]));
 [["Metric","Points = รวมแต้มเฉพาะช่วงที่เลือก / Units won = จำนวนช่วงที่ชนะ"],["Phases","Football 2 halves; Basketball 4 quarters; Tennis 3/5 sets"],["In-play","คะแนนปลายช่วงเป้าหมาย ไม่ใช่สกอร์ ณ เวลาวางเดิมพัน"],["Odds","ใช้ Decimal Odds เท่านั้น"],["AH","Asian handicap จากผลต่างหน่วยคะแนนตาม Metric"],["OU","ใช้คะแนนรวมของหน่วย Metric ที่กำหนด"]].forEach((a,i)=>put("CONFIG",12+i,a));
 const headers={BETS:["Bill ID","Market","Pick","Line","Odds","Stake","Period","Enabled","Description","P/L min","P/L max","Notes"],SCENARIOS:["No.","Scenario","P1 A","P1 B","P2 A","P2 B","P3 A","P3 B","P4 A","P4 B","P5 A","P5 B","Points A","Points B","Units A","Units B","Metric A","Metric B","Total"],ENGINE:["Scenario","Bill","Market","Pick","Line","Odds","Stake","Metric A","Metric B","Diff","Component 1","Component 2","P/L 1","P/L 2","Net P/L","Outcome"],RULES:["Sport","Phases","Metric","Common periods","Example markets","Important settlement notes"],TEST_CASES:["Market","Pick","Line","Score A","Score B","Odds","Stake","Expected P/L"]};
 for(const [n,h] of Object.entries(headers))put(n,n==="SCENARIOS"?4:3,h);
 put("RESULTS",4,["No.","Score",...d.bets.map(b=>b[0]),"Net P/L","Status"]);
 const perBill=d.bets.map(()=>[]),totals=[];
 d.scenarios.forEach((row,i)=>{
  const m=metrics(row,d.config),score=m.x+":"+m.y;
  put("SCENARIOS",i+5,[row[0],score,...row.slice(1),m.a,m.b,m.u,m.v,m.x,m.y,m.x+m.y]);
  const values=d.bets.map((b,j)=>{
   const z=b[7]==="Yes"&&b[6]===d.config[4]?settle(b[1],b[2],b[3],m.x,m.y,b[4],b[5]):null;
   put("ENGINE",4+i*8+j,[row[0],...b.slice(0,6),m.x,m.y,m.x-m.y,z?.c1,z?.c2,z?.p1,z?.p2,z?.net,z?.outcome??"SKIP"]);
   if(z)perBill[j].push(z.net);return z?.net??null;
  });
  const net=values.some(v=>v!==null)?values.reduce((a,v)=>a+(v??0),0):null;
  if(net!==null)totals.push(net);
  put("RESULTS",i+5,[row[0],score,...values,net,net===null?"SKIP":net>1e-7?"PROFIT":net< -1e-7?"LOSS":"BREAK EVEN"]);
 });
 d.bets.forEach((b,i)=>{const v=perBill[i];put("BETS",i+4,[...b.slice(0,9),v.length?Math.min(...v):null,v.length?Math.max(...v):null,b[9]]);});
 put("RESULTS",37,["METRIC","VALUE"]);
 [["Best scenario",totals.length?Math.max(...totals):null],["Worst scenario",totals.length?Math.min(...totals):null],["Positive outcomes",totals.filter(n=>n>1e-7).length],["Negative outcomes",totals.filter(n=>n< -1e-7).length]].forEach((a,i)=>put("RESULTS",38+i,a));
 d.rules.forEach((a,i)=>put("RULES",4+i,a));d.tests.forEach((a,i)=>put("TEST_CASES",4+i,a));
 put("RULES",16,["สถานะ: PROTOTYPE • หนึ่ง Score Metric และหนึ่ง Period ต่อครั้ง"]);
 put("RULES",17,["ยังไม่รองรับ: หลาย period, score ณ เวลาวางเดิมพัน, OT/retirement/void, ช่วง >5, handicap เกมเทนนิสอัตโนมัติ"]);
 put("RULES",18,["30 สมมติฐาน ไม่ใช่ความน่าจะเป็น; ไม่ตรวจสกอร์ตามกติกาทุกกีฬา"]);
 put("TEST_CASES",17,["Reference cases are not exhaustive tests of Excel formulas."]);
 return s;
}
function encodeSnapshotCsv(s){
 const quote=v=>'"'+String(v).replaceAll('"','""')+'"';
 const rows=[["sheet","cell","value_json"]];
 for(const n of names)for(const [addr,{value}] of Object.entries(s[n]))rows.push([n,addr,JSON.stringify(value)]);
 return "\ufeff"+rows.map(r=>r.map(quote).join(",")).join("\r\n");
}
function decodeSnapshotCsv(text){
 if(text.length>12*1024*1024)throw Error("CSV เกิน 12 MB");
 text=text.replace(/^\ufeff/,"");const rows=[];let row=[],field="",quoted=false,closed=false;
 function push(){row.push(field);field="";closed=false;}
 function finish(){push();rows.push(row);row=[];if(rows.length>15000)throw Error("CSV เกินจำนวนแถว");}
 for(let i=0;i<text.length;i++){const c=text[i];if(quoted){if(c==='"'){if(text[i+1]==='"'){field+='"';i++;}else{quoted=false;closed=true;}}else field+=c;continue;}if(c==='"'&&!field&&!closed){quoted=true;continue;}if(c===","){push();continue;}if(c==="\r"||c==="\n"){if(c==="\r"&&text[i+1]==="\n")i++;finish();continue;}if(closed||c==='"')throw Error("CSV quoting ไม่ถูกต้อง");field+=c;}
 if(quoted)throw Error("CSV quote ไม่ครบ");if(field||row.length||closed)finish();
 if(JSON.stringify(rows.shift())!==JSON.stringify(["sheet","cell","value_json"]))throw Error("ใช้ CSV รูปแบบ snapshot ของ Rallybook เท่านั้น");
 const s=Object.fromEntries(names.map(n=>[n,{}]));
 for(const r of rows){if(r.length!==3||!names.includes(r[0])||!/^[A-S][1-9][0-9]{0,2}$/.test(r[1])||Object.hasOwn(s[r[0]],r[1]))throw Error("CSV sheet/cell ไม่ถูกต้องหรือซ้ำ");const value=JSON.parse(r[2]);if(typeof value!=="string"&&!(typeof value==="number"&&Number.isFinite(value)))throw Error("CSV value ไม่ถูกต้อง");s[r[0]][r[1]]={value};}
 if(names.some(n=>!Object.keys(s[n]).length))throw Error("CSV ต้องมีครบ 8 sheets");return s;
}
function downloadSnapshot(){try{const s=snapshotSheets(state),blob=new Blob([encodeSnapshotCsv(s)],{type:"text/csv;charset=utf-8"}),url=URL.createObjectURL(blob),a=el("a");a.href=url;a.download="rallybook-score-simulation-snapshot.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$("snapshotStatus").textContent="ส่งออกครบ 8 Sheets (snapshot values only)";}catch(e){$("snapshotStatus").textContent="ส่งออกไม่ได้: "+e.message;}}


function snapshotXlsx(s){
 const enc=new TextEncoder(),ns="http://schemas.openxmlformats.org/spreadsheetml/2006/main",rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships",pkg="http://schemas.openxmlformats.org/package/2006/relationships";
 const esc=x=>String(x).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g,"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
 const entries=[];
 entries.push(["[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'+names.map((n,i)=>'<Override PartName="/xl/worksheets/sheet'+(i+1)+'.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>').join("")+'</Types>']);
 entries.push(["_rels/.rels",'<Relationships xmlns="'+pkg+'"><Relationship Id="rId1" Type="'+rel+'/officeDocument" Target="xl/workbook.xml"/></Relationships>']);
 entries.push(["xl/workbook.xml",'<workbook xmlns="'+ns+'" xmlns:r="'+rel+'"><sheets>'+names.map((n,i)=>'<sheet name="'+n+'" sheetId="'+(i+1)+'" r:id="rId'+(i+1)+'"/>').join("")+'</sheets></workbook>']);
 entries.push(["xl/_rels/workbook.xml.rels",'<Relationships xmlns="'+pkg+'">'+names.map((n,i)=>'<Relationship Id="rId'+(i+1)+'" Type="'+rel+'/worksheet" Target="worksheets/sheet'+(i+1)+'.xml"/>').join("")+'</Relationships>']);
 names.forEach((n,i)=>{const rows=new Map();for(const [addr,{value}] of Object.entries(s[n])){const row=Number(addr.slice(1));if(!rows.has(row))rows.set(row,[]);rows.get(row).push([addr,value]);}
 const cells=Array.from(rows).sort((a,b)=>a[0]-b[0]).map(([row,items])=>'<row r="'+row+'">'+items.sort((a,b)=>a[0].localeCompare(b[0])).map(([a,v])=>typeof v==="number"?'<c r="'+a+'"><v>'+v+'</v></c>':'<c r="'+a+'" t="inlineStr"><is><t xml:space="preserve">'+esc(v)+'</t></is></c>').join("")+'</row>').join("");
 entries.push(["xl/worksheets/sheet"+(i+1)+".xml",'<worksheet xmlns="'+ns+'"><sheetData>'+cells+'</sheetData></worksheet>']);});
 const crc=bytes=>{let c=0xffffffff;for(const b of bytes){c^=b;for(let j=0;j<8;j++)c=(c>>>1)^((c&1)?0xedb88320:0);}return (c^0xffffffff)>>>0;};
 const local=[],central=[];let offset=0,centralSize=0;
 for(const [name,str] of entries){const n=enc.encode(name),data=enc.encode('<?xml version="1.0" encoding="UTF-8"?>'+str),sum=crc(data),h=new Uint8Array(30+n.length),v=new DataView(h.buffer);v.setUint32(0,0x04034b50,true);v.setUint16(4,20,true);v.setUint32(14,sum,true);v.setUint32(18,data.length,true);v.setUint32(22,data.length,true);v.setUint16(26,n.length,true);h.set(n,30);local.push(h,data);const ch=new Uint8Array(46+n.length),cv=new DataView(ch.buffer);cv.setUint32(0,0x02014b50,true);cv.setUint16(4,20,true);cv.setUint16(6,20,true);cv.setUint32(16,sum,true);cv.setUint32(20,data.length,true);cv.setUint32(24,data.length,true);cv.setUint16(28,n.length,true);cv.setUint32(42,offset,true);ch.set(n,46);central.push(ch);centralSize+=ch.length;offset+=h.length+data.length;}
 const end=new Uint8Array(22),ev=new DataView(end.buffer);ev.setUint32(0,0x06054b50,true);ev.setUint16(8,entries.length,true);ev.setUint16(10,entries.length,true);ev.setUint32(12,centralSize,true);ev.setUint32(16,offset,true);
 return new Blob([...local,...central,end],{type:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"});
}
function downloadExcelSnapshot(){try{const blob=snapshotXlsx(snapshotSheets(state)),url=URL.createObjectURL(blob),a=el("a");a.href=url;a.download="rallybook-score-simulation-snapshot.xlsx";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$("snapshotStatus").textContent="ส่งออก Excel 8 Sheets แบบค่าคำนวณแล้ว (ไม่ใช่สูตร Excel)";}catch(e){$("snapshotStatus").textContent="ส่งออกไม่ได้: "+e.message;}}


const libraryKey="rallybook.score-simulation.library.v1", libraryLimit=50;
function librarySummary(data){
 checkData(data);
 const active=data.bets.filter(b=>b[7]==="Yes"&&b[6]===data.config[4]);
 const totals=data.scenarios.map(row=>{const m=metrics(row,data.config);return {id:row[0],score:m.x+":"+m.y,net:active.length?active.reduce((n,b)=>n+settle(b[1],b[2],b[3],m.x,m.y,b[4],b[5]).net,0):null};});
 const valid=totals.map(t=>t.net).filter(Number.isFinite);
 return {active:active.length,best:valid.length?Math.max(...valid):null,worst:valid.length?Math.min(...valid):null,positive:valid.filter(n=>n>1e-7).length,negative:valid.filter(n=>n< -1e-7).length,zero:valid.filter(n=>Math.abs(n)<=1e-7).length,totals};
}
function validateLibrary(value){
 if(!value||value.version!==1||!Array.isArray(value.items)||value.items.length>libraryLimit)throw Error("รูปแบบคลังไม่ถูกต้อง");
 const ids=new Set();
 for(const item of value.items){
  if(!item||typeof item.id!=="string"||!item.id||ids.has(item.id)||typeof item.name!=="string"||!item.name.trim()||item.name.length>120||typeof item.note!=="string"||item.note.length>1000||!Number.isFinite(Date.parse(item.created))||!Number.isFinite(Date.parse(item.updated)))throw Error("ข้อมูลชุดจำลองในคลังไม่ถูกต้อง");
  ids.add(item.id);snapshotSheets(item.data);
 }
 return value;
}
function loadLibrary(storage){
 const saved=storage.getItem(libraryKey);
 return saved===null?{version:1,items:[]}:validateLibrary(JSON.parse(saved));
}
function saveLibrary(storage,lib){validateLibrary(lib);const json=JSON.stringify(lib);if(json.length>2000000)throw Error("คลังเกินขนาด 2 MB");storage.setItem(libraryKey,json);}
function libraryCompare(a,b){
 const x=librarySummary(a),y=librarySummary(b);
 const compatible=JSON.stringify(a.config.slice(0,5))===JSON.stringify(b.config.slice(0,5))&&a.config[7]===b.config[7];
 const bm=new Map(y.totals.map(t=>[t.id,t]));
 const scoreRows=x.totals.map(t=>{const u=bm.get(t.id),ar=a.scenarios.find(r=>r[0]===t.id),br=b.scenarios.find(r=>r[0]===t.id);
  const same=compatible&&u&&ar&&br&&JSON.stringify(ar.slice(1,1+2*a.config[3]))===JSON.stringify(br.slice(1,1+2*b.config[3]));
  return [t.id,t.score,u?.score??"—",t.net,u?.net??null,same&&Number.isFinite(t.net)&&Number.isFinite(u.net)?u.net-t.net:null,same?"เทียบได้":"ต่างเงื่อนไข / สกอร์"];
 });
 return {compatible,a:x,b:y,rows:scoreRows};
}
let librarySelected=null,libraryBaseline=null;
const cloneData=d=>JSON.parse(JSON.stringify(d));
function libraryNotice(msg){$("libraryStatus").textContent=msg;}
function readLocalLibrary(){return loadLibrary(window.localStorage);}
function refreshLibrary(){
 try{
 const lib=readLocalLibrary(),search=$("librarySearch").value.trim().toLowerCase();
 const items=lib.items.filter(i=>[i.name,i.note,i.data.config[0]].join(" ").toLowerCase().includes(search)).sort((a,b)=>b.updated.localeCompare(a.updated));
 const actions=(item)=>{const box=el("div");for(const [label,fn] of [["เปิด",()=>openLibraryItem(item.id)],["คัดลอก",()=>duplicateLibraryItem(item.id)],["ลบ",()=>deleteLibraryItem(item.id)]]){const btn=el("button",label);btn.type="button";btn.addEventListener("click",fn);box.append(btn);}return box;};
 table("libraryGrid",["ชื่อชุด","กีฬา","Period","แก้ไขล่าสุด","ผลต่ำสุด","ผลสูงสุด","คำสั่ง"],items.map(i=>{const s=librarySummary(i.data);return [i.name+(i.id===librarySelected?" • เปิดอยู่":""),i.data.config[0],i.data.config[4],new Date(i.updated).toLocaleString("th-TH",{timeZone:"Asia/Bangkok"}),money(s.worst),money(s.best),actions(i)];}));
 for(const id of ["compareA","compareB"]){const sel=$(id),prev=sel.value;sel.replaceChildren();const blank=el("option","เลือกชุดจำลอง");blank.value="";sel.append(blank);lib.items.forEach(i=>{const o=el("option",i.name);o.value=i.id;sel.append(o);});if(lib.items.some(i=>i.id===prev))sel.value=prev;}
 $("libraryCount").textContent=items.length+" / "+lib.items.length+" ชุด • สูงสุด "+libraryLimit+" ชุดบนเบราว์เซอร์นี้";
 $("libraryUpdate").disabled=!lib.items.some(i=>i.id===librarySelected);
 }catch(e){libraryNotice("เปิดคลังไม่ได้: "+e.message);}
}
function saveCurrentLibrary(update){
 try{
 const lib=readLocalLibrary(),name=$("libraryName").value.trim(),note=$("libraryNote").value.trim();
 if(!name||name.length>120||note.length>1000)throw Error("กรอกชื่อชุด (1–120 ตัวอักษร) และหมายเหตุไม่เกิน 1,000 ตัวอักษร");
 snapshotSheets(state);
 const old=update?lib.items.find(i=>i.id===librarySelected):null;
 if(update&&!old)throw Error("เลือกเปิดชุดเดิมก่อนแก้ไข");
 if(old&&old.updated!==libraryBaseline)throw Error("ชุดนี้ถูกแก้ไขจากอีกหน้าต่าง กรุณาเปิดใหม่ก่อนบันทึก");
 if(old&&!window.confirm("บันทึกทับชุดที่เปิดอยู่?"))return;
 const now=new Date().toISOString(),item={id:old?.id??crypto.randomUUID(),name,note,created:old?.created??now,updated:now,data:cloneData(state)};
 const next={version:1,items:old?lib.items.map(i=>i.id===old.id?item:i):[...lib.items,item]};
 saveLibrary(window.localStorage,next);librarySelected=item.id;libraryBaseline=item.updated;refreshLibrary();refreshActualSources();buildMultiInputs();libraryNotice("บันทึกชุด: "+name);
 }catch(e){libraryNotice("บันทึกไม่ได้: "+e.message);}
}
function openLibraryItem(id){try{const item=readLocalLibrary().items.find(i=>i.id===id);if(!item)throw Error("ไม่พบชุด");if(!window.confirm("เปิดชุดนี้แทนข้อมูลที่กำลังแก้ไข? ข้อมูลที่ยังไม่บันทึกจะหาย"))return;
 importGeneration++;pending=null;raw=null;$("apply").disabled=true;$("file").value="";$("previewBox").replaceChildren();$("auditBox").replaceChildren();$("status").textContent="เปิดข้อมูลจากคลัง";
 state=cloneData(item.data);librarySelected=id;libraryBaseline=item.updated;$("libraryName").value=item.name;$("libraryNote").value=item.note;render();refreshLibrary();libraryNotice("เปิดชุด: "+item.name);
 }catch(e){libraryNotice("เปิดไม่ได้: "+e.message);}}
function duplicateLibraryItem(id){try{const lib=readLocalLibrary(),old=lib.items.find(i=>i.id===id);if(!old)throw Error("ไม่พบชุด");const now=new Date().toISOString(),copy={...old,id:crypto.randomUUID(),name:old.name.slice(0,110)+" (copy)",created:now,updated:now,data:cloneData(old.data)};saveLibrary(window.localStorage,{version:1,items:[...lib.items,copy]});refreshLibrary();refreshActualSources();buildMultiInputs();libraryNotice("คัดลอกแล้ว: "+copy.name);}catch(e){libraryNotice("คัดลอกไม่ได้: "+e.message);}}
function deleteLibraryItem(id){try{const lib=readLocalLibrary(),item=lib.items.find(i=>i.id===id);if(!item)throw Error("ไม่พบชุด");if(!window.confirm("ลบชุด "+item.name+" จากคลังบนเครื่องนี้?"))return;saveLibrary(window.localStorage,{version:1,items:lib.items.filter(i=>i.id!==id)});if(librarySelected===id){librarySelected=null;libraryBaseline=null;}refreshLibrary();refreshActualSources();buildMultiInputs();$("compareGrid").replaceChildren();$("compareMetrics").replaceChildren();libraryNotice("ลบชุดแล้ว");}catch(e){libraryNotice("ลบไม่ได้: "+e.message);}}
function compareLibraryItems(){try{const items=readLocalLibrary().items,a=items.find(i=>i.id===$("compareA").value),b=items.find(i=>i.id===$("compareB").value);if(!a||!b||a.id===b.id)throw Error("เลือก 2 ชุดที่แตกต่างกัน");const c=libraryCompare(a.data,b.data);
 table("compareMetrics",["ตัวชี้วัด",a.name,b.name],[["กีฬา / หน่วย / Period",a.data.config[0]+" / "+a.data.config[2]+" / "+a.data.config[4],b.data.config[0]+" / "+b.data.config[2]+" / "+b.data.config[4]],["รายการที่ใช้คำนวณ",c.a.active,c.b.active],["ต่ำสุด",money(c.a.worst),money(c.b.worst)],["สูงสุด",money(c.a.best),money(c.b.best)],["บวก / ลบ / ศูนย์",[c.a.positive,c.a.negative,c.a.zero].join(" / "),[c.b.positive,c.b.negative,c.b.zero].join(" / ")]]);
 table("compareGrid",["Scenario","สกอร์ A","สกอร์ B","ชุด A","ชุด B","ส่วนต่าง B−A","เงื่อนไข"],c.rows.map(r=>[...r.slice(0,3),money(r[3]),money(r[4]),money(r[5]),r[6]]));
 $("compareStatus").textContent=c.compatible?"แสดงส่วนต่างเฉพาะสกอร์และช่วงที่ตรงกัน • ไม่ใช่ความน่าจะเป็น":"CONFIG ต่างกัน: แสดงผลแยกชุด ไม่คำนวณส่วนต่าง";
 }catch(e){$("compareMetrics").replaceChildren();$("compareGrid").replaceChildren();$("compareStatus").textContent=e.message;}}
function clearLibrarySelection(){librarySelected=null;libraryBaseline=null;$("libraryName").value="";$("libraryNote").value="";refreshLibrary();}
function initLibrary(){
 $("libraryNew").addEventListener("click",()=>saveCurrentLibrary(false));$("libraryUpdate").addEventListener("click",()=>saveCurrentLibrary(true));$("librarySearch").addEventListener("input",refreshLibrary);$("libraryCompare").addEventListener("click",compareLibraryItems);
 window.addEventListener("storage",e=>{if(e.key===libraryKey){refreshLibrary();$("compareGrid").replaceChildren();$("compareMetrics").replaceChildren();$("compareStatus").textContent="คลังเปลี่ยนแปลง กรุณาเปรียบเทียบใหม่";}});refreshLibrary();
}


/* Score Real: manually reported score, frozen simulation, never a bookmaker settlement. */
const actualKey="rallybook.score-simulation.actual.v1",actualLimit=50;
function actualAnalysis(data,scores,confirmed){
 checkData(data);
 if(!confirmed)throw Error("ยืนยันว่าผลสิ้นสุดใน Period และ Scope ที่กำหนด");
 if(!Array.isArray(scores)||scores.length!==data.config[3]*2||scores.some(n=>!Number.isSafeInteger(n)||n<0||n>1000000))throw Error("กรอกคะแนน A/B ทุกช่วงที่เลือก เป็นจำนวนเต็มไม่ติดลบ");
 const row=[0,...scores];while(row.length<11)row.push(0);
 const m=metrics(row,data.config),score=m.x+":"+m.y;
 const bills=data.bets.map(b=>{
 const active=b[7]==="Yes"&&b[6]===data.config[4];
 const z=active?settle(b[1],b[2],b[3],m.x,m.y,b[4],b[5]):null;
 if(z&&!Number.isFinite(z.net))throw Error("ผลคำนวณเกินขอบเขต");
 return {id:b[0],market:b[1],pick:b[2],line:b[3],odds:b[4],stake:b[5],outcome:z?.outcome??"SKIP",net:z?.net??null};
 });
 const included=bills.filter(b=>b.net!==null),net=included.length?included.reduce((n,b)=>n+b.net,0):null;
 if(net!==null&&!Number.isFinite(net))throw Error("ผลรวมเกินขอบเขต");
 const summary=librarySummary(data),byId=new Map(summary.totals.map(t=>[t.id,t]));
 const comparisons=data.scenarios.map(r=>{
 const t=byId.get(r[0]),exact=r.slice(1,1+scores.length).every((v,i)=>v===scores[i]),sameMetric=t.score===score;
 return {id:r[0],score:t.score,net:t.net,exact,sameMetric,delta:net!==null&&t.net!==null?net-t.net:null};
 });
 return {score,points:[m.a,m.b],units:[m.u,m.v],bills,net,bankroll:net===null?null:data.config[5]+net,summary,comparisons,exact:comparisons.filter(t=>t.exact).map(t=>t.id),sameMetric:comparisons.filter(t=>t.sameMetric).map(t=>t.id),range:net===null||summary.best===null?"SKIP":net<summary.worst-1e-7?"BELOW":net>summary.best+1e-7?"ABOVE":"WITHIN"};
}
function actualRecordValid(item){
 if(!item||typeof item.id!=="string"||!item.id||typeof item.sourceId!=="string"||!item.sourceId||typeof item.sourceName!=="string"||!item.sourceName||item.sourceName.length>120||!Number.isFinite(Date.parse(item.sourceUpdated))||!Number.isFinite(Date.parse(item.created)))throw Error("ข้อมูลอ้างอิงชุดจำลองไม่ถูกต้อง");
 for(const [k,max] of [["matchId",120],["teamA",120],["teamB",120],["evidence",500]])if(typeof item[k]!=="string"||!item[k].trim()||item[k].length>max)throw Error("กรอก "+k+" ให้ครบ");
 if(!/^\d{4}-\d{2}-\d{2}$/.test(item.date)||!Number.isFinite(Date.parse(item.date))||new Date(item.date).toISOString().slice(0,10)!==item.date)throw Error("วันที่แข่งขันไม่ถูกต้อง");
 snapshotSheets(item.data);
 if(item.fixture!==undefined)fixtureBindingValid(item.fixture,item);
 return actualAnalysis(item.data,item.scores,item.confirmed===true);
}
function validateActualLog(log){
 if(!log||log.version!==1||!Array.isArray(log.items)||log.items.length>actualLimit)throw Error("คลังผลจริงไม่ถูกต้องหรือเกิน 50 รายการ");
 const ids=new Set();for(const item of log.items){actualRecordValid(item);if(ids.has(item.id))throw Error("Actual ID ซ้ำ");ids.add(item.id);}
 return log;
}
function loadActualLog(storage){const v=storage.getItem(actualKey);return v===null?{version:1,items:[]}:validateActualLog(JSON.parse(v));}
function saveActualLog(storage,log){validateActualLog(log);const v=JSON.stringify(log);if(v.length>2000000)throw Error("คลังผลจริงเกิน 2 MB");storage.setItem(actualKey,v);}
let actualSource=null,actualDraft=null,actualDisplayed=null;
function actualNotice(msg){$("actualStatus").textContent=msg;}
function invalidateActual(){actualDraft=null;actualDisplayed=null;$("actualSave").disabled=true;$("actualExport").disabled=true;$("actualMetrics").replaceChildren();$("actualBills").replaceChildren();$("actualCompare").replaceChildren();$("actualChart").replaceChildren();}
function refreshActualSources(){
 const sel=$("actualSource"),prev=sel.value;sel.replaceChildren();const blank=el("option","เลือกชุดที่บันทึกไว้ใน LIBRARY");blank.value="";sel.append(blank);
 try{readLocalLibrary().items.forEach(i=>{const o=el("option",i.name+" · "+i.data.config[0]+" / "+i.data.config[4]);o.value=i.id;sel.append(o);});if(Array.from(sel.options).some(o=>o.value===prev))sel.value=prev;}catch(e){actualNotice("อ่านคลังชุดจำลองไม่ได้: "+e.message);}
}
function actualSelectSource(){
 invalidateActual();actualSource=null;$("actualPhaseGrid").replaceChildren();$("actualScope").textContent="";$("actualConfirm").checked=false;
 try{const i=readLocalLibrary().items.find(i=>i.id===$("actualSource").value);if(!i)return;actualSource=cloneData(i);const c=i.data.config;
 $("actualScope").textContent=[i.name,c[0],c[2],c[4],c[7],c[3]+" ช่วง","snapshot "+i.updated].join(" · ");
 for(let p=0;p<c[3];p++)for(const side of ["A","B"]){const lab=el("label","ช่วง "+(p+1)+" · "+side),input=el("input");input.type="number";input.min="0";input.max="1000000";input.step="1";input.required=true;input.id="actualScore"+(p*2+(side==="B"?1:0));input.addEventListener("input",invalidateActual);lab.append(input);$("actualPhaseGrid").append(lab);}
 }catch(e){actualNotice(e.message);}
}
function actualInputRecord(){
 if(!actualSource)throw Error("เลือกชุดจาก LIBRARY ก่อน");
 const scores=Array.from({length:actualSource.data.config[3]*2},(_,i)=>{const v=$("actualScore"+i).value.trim();return v===""?NaN:Number(v);});
 const value=id=>$(id).value.trim();
 return {id:"preview",sourceId:actualSource.id,sourceName:actualSource.name,sourceUpdated:actualSource.updated,created:new Date().toISOString(),matchId:value("actualMatchId"),teamA:value("actualTeamA"),teamB:value("actualTeamB"),date:value("actualDate"),evidence:value("actualEvidence"),confirmed:$("actualConfirm").checked,scores,data:cloneData(actualSource.data),...(fixtureBinding?{fixture:cloneData(fixtureBinding)}:{})};
}

function actualChartSeries(review){
 if(!review||!Array.isArray(review.comparisons))throw Error("ไม่มีข้อมูลเปรียบเทียบ");
 const rows=review.comparisons.map(t=>({id:t.id,simulation:Number.isFinite(t.net)?t.net:null,actual:Number.isFinite(review.net)?review.net:null,exact:t.exact===true}));
 const values=rows.flatMap(r=>[r.simulation,r.actual]).filter(Number.isFinite);
 return {rows,scale:Math.max(1,...values.map(Math.abs))};
}
function renderActualChart(review){
 const host=$("actualChart");host.replaceChildren();
 const series=actualChartSeries(review);
 if(!series.rows.some(r=>r.simulation!==null||r.actual!==null)){host.append(el("p","ไม่มีผลคำนวณที่ใช้ได้"));return;}
 for(const r of series.rows){
  const col=el("div",undefined,"actual-chart-column"),plot=el("div",undefined,"actual-chart-plot");
  for(const [key,label] of [["simulation","จำลอง"],["actual","ผลย้อนหลัง"]]){
   const lane=el("div",undefined,"actual-chart-lane"),value=r[key];
   if(value!==null){
    const bar=el("div",undefined,"actual-chart-bar "+(key==="actual"?"observed":"simulated")+" "+(value>0?"pos":value<0?"neg":"zero"));
    const height=value===0?1.5:Math.min(48,48*Math.abs(value)/series.scale);
    bar.style.height=height+"%";bar.style.bottom=value>=0?"50%":(50-height)+"%";
    bar.title="Scenario "+r.id+" · "+label+" · "+fmt(value);
    lane.append(bar);
   }
   plot.append(lane);
  }
  col.append(plot,el("span",r.id+(r.exact?"*":"")));col.title="Scenario "+r.id+" | จำลอง "+fmt(r.simulation)+" | ผลย้อนหลัง "+fmt(r.actual);host.append(col);
 }
}

function showActual(item){
 const a=actualRecordValid(item);actualDisplayed=cloneData(item);
 table("actualMetrics",["ตัวชี้วัด","ผล"],[["Match ID (กรอกเอง)",item.matchId],["คู่แข่งขัน",item.teamA+" – "+item.teamB],["ชุดอ้างอิง",item.sourceName+" / "+item.sourceUpdated],["Match Database",item.fixture?item.fixture.provider+" / "+item.fixture.competition+" / "+(item.fixture.checkedAt||"ไม่ระบุเวลาตรวจ"):"กรอกเอง"],["Metric score",a.score],["Points A:B",a.points.join(":")],["Units A:B",a.units.join(":")],["ผลคำนวณย้อนหลัง",money(a.net)],["ทุนจำลองหลังผล",money(a.bankroll)],["ช่วงผลจำลองต่ำสุด–สูงสุด",fmt(a.summary.worst)+" ถึง "+fmt(a.summary.best)],["ตำแหน่งเทียบช่วง",a.range],["สกอร์รายช่วงตรงกัน",a.exact.join(", ")||"ไม่มี"],["Metric ตรงกัน",a.sameMetric.join(", ")||"ไม่มี"]]);
 table("actualBills",["Bill","Market","Pick","Line","Odds","Stake","ผลตามแบบจำลอง","P/L"],a.bills.map(b=>[b.id,b.market,b.pick,b.line,b.odds,b.stake,b.outcome,money(b.net)]));
 table("actualCompare",["Scenario","สกอร์จำลอง","สกอร์จริงที่กรอก","P/L จำลอง","P/L ย้อนหลัง","จริง − จำลอง","รายช่วงตรงกัน"],a.comparisons.map(t=>[t.id,t.score,a.score,money(t.net),money(a.net),money(t.delta),t.exact?"ตรง":t.sameMetric?"เฉพาะ Metric":"ไม่ตรง"]));
 renderActualChart(a);$("actualExport").disabled=false;return a;
}
function previewActual(){invalidateActual();try{const item=actualInputRecord();showActual(item);actualDraft=cloneData(item);$("actualSave").disabled=false;actualNotice("ตรวจผลแล้ว: ข้อมูลกรอกเอง ไม่ใช่ผลจาก API และไม่ใช่ยอดชำระเงินจริง");}catch(e){actualNotice(e.message);}}
function saveActual(){try{if(!actualDraft)throw Error("กดคำนวณก่อน");const log=loadActualLog(window.localStorage),item={...cloneData(actualDraft),id:crypto.randomUUID(),created:new Date().toISOString()};saveActualLog(window.localStorage,{version:1,items:[...log.items,item]});actualDraft=null;$("actualSave").disabled=true;showActual(item);refreshActualHistory();actualNotice("บันทึกผลย้อนหลังแล้ว พร้อม snapshot อ้างอิงที่ไม่เปลี่ยนตาม LIBRARY");}catch(e){actualNotice("บันทึกไม่ได้: "+e.message);}}
function refreshActualHistory(){try{
 const items=loadActualLog(window.localStorage).items.slice().sort((a,b)=>b.created.localeCompare(a.created));
 table("actualHistory",["วันที่","Match ID","คู่แข่งขัน","ชุดจำลอง","สกอร์","P/L","คำสั่ง"],items.map(item=>{const a=actualRecordValid(item),box=el("div"),open=el("button","ดู"),del=el("button","ลบ");open.addEventListener("click",()=>{invalidateActual();try{showActual(item);actualNotice("ดูบันทึกย้อนหลัง "+item.matchId);}catch(e){actualNotice(e.message);}});del.addEventListener("click",()=>{try{if(!window.confirm("ลบบันทึก "+item.matchId+"?"))return;const log=loadActualLog(window.localStorage);saveActualLog(window.localStorage,{version:1,items:log.items.filter(i=>i.id!==item.id)});invalidateActual();refreshActualHistory();actualNotice("ลบแล้ว");}catch(e){actualNotice(e.message);}});box.append(open,del);return [item.date,item.matchId,item.teamA+" – "+item.teamB,item.sourceName,a.score,money(a.net),box];}));
 $("actualCount").textContent=items.length+" / "+actualLimit+" บันทึก";
 }catch(e){actualNotice("อ่านคลังผลจริงไม่ได้: "+e.message);}}
function exportActual(){try{if(!actualDisplayed)throw Error("ไม่มีผลให้ส่งออก");const item=actualDisplayed,a=actualRecordValid(item),rows=[["Match ID","Date","Team A","Team B","Source snapshot","Reported score","Bill","Market","Pick","Line","Odds","Stake","Outcome","Model P/L"],...a.bills.map(b=>[item.matchId,item.date,item.teamA,item.teamB,item.sourceUpdated,a.score,b.id,b.market,b.pick,b.line,b.odds,b.stake,b.outcome,b.net])];const quote=v=>typeof v==="number"?String(v):'"'+String(v??"").replace(/^[\s]*[=+@-]/,m=>"'"+m).replaceAll('"','""')+'"';const url=URL.createObjectURL(new Blob(["\ufeff"+rows.map(r=>r.map(quote).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"})),link=el("a");link.href=url;link.download="rallybook-score-real-review.csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){actualNotice(e.message);}}
function initActual(){
 $("actualSource").addEventListener("change",actualSelectSource);
 $("actualRefresh").addEventListener("click",()=>{refreshActualSources();actualSelectSource();});
 for(const id of ["actualMatchId","actualTeamA","actualTeamB","actualDate","actualEvidence","actualConfirm"])$(id).addEventListener("input",invalidateActual);
 $("actualPreview").addEventListener("click",previewActual);$("actualSave").addEventListener("click",saveActual);$("actualExport").addEventListener("click",exportActual);
 window.addEventListener("storage",e=>{if(e.key===actualKey){invalidateActual();refreshActualHistory();}});
 refreshActualSources();refreshActualHistory();
}


/* Read-only Match Database bridge. No provider calls; no inferred scores or automatic settlement. */
const fixtureSports={football:"Football",tennis:"Tennis",basketball:"Basketball",volleyball:"Volleyball",badminton:"Badminton"};
function fixtureDateValid(v){return typeof v==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;}
function fixturePath(sport,date){if(!Object.hasOwn(fixtureSports,sport)||!fixtureDateValid(date))throw Error("กีฬา/วันที่ไม่ถูกต้อง");return sport==="tennis"?"daily/dates/"+date+".json.gz":"sports-daily/"+sport+"/"+date+".json.gz";}
function fixtureIndexPath(sport){if(!Object.hasOwn(fixtureSports,sport))throw Error("กีฬาไม่ถูกต้อง");return sport==="tennis"?"daily/index.json":"sports-daily/index.json";}
function fixtureDayInfo(index,sport,date){return sport==="tennis"?index?.dates?.[date]:index?.sports?.[sport]?.dates?.[date];}
const fixtureText=(v,max=120)=>typeof v==="string"?v.trim().slice(0,max):"";
function normalizeFixtures(doc,sport,date){
 fixturePath(sport,date);if(!doc||!Array.isArray(doc.matches))throw Error("รูปแบบฐานข้อมูลไม่ตรงตามที่รองรับ");
 if(doc.date!==undefined&&doc.date!==date||doc.sport!==undefined&&doc.sport!==sport)throw Error("ข้อมูลผิดกีฬา/วันที่");
 const rows=[],bad=new Set(),seen=new Map();let rejected=0;
 for(const item of doc.matches){
  let raw;
  if(sport==="tennis"){
   if(!Array.isArray(item)||item.length<8){rejected++;continue;}
   const [id,time,eventKey,a,b,status,winner,score,,,discipline,,,,,,verification]=item;
   raw={id,time,a:doc.players?.[a]?.name,b:doc.players?.[b]?.name,competition:doc.events?.[eventKey]?.title,status,score,discipline,checkedAt:verification?.checkedAt??doc.updatedAt??null,provider:doc.provider??"TennisExplorer daily archive"};
  }else{
   if(!item||typeof item!=="object"||Array.isArray(item)||item.date!==date){rejected++;continue;}
   raw={...item,checkedAt:item.checkedAt??doc.checkedAt??doc.updatedAt??null};
  }
  const id=typeof raw.id==="string"?raw.id.trim():"",a=fixtureText(raw.a),b=fixtureText(raw.b);
  if(!id||id.length>80||!/^[A-Za-z0-9_.:-]+$/.test(id)||!a||!b){rejected++;continue;}
  const score=Array.isArray(raw.score)&&raw.score.length===2&&raw.score.every(n=>typeof n==="number"&&Number.isFinite(n)&&n>=0)?raw.score.join(":"):typeof raw.score==="string"?raw.score.slice(0,100):"";
  const matchId=sport+":"+date+":"+id;
  const row={sport,date,id,matchId,a,b,competition:fixtureText(raw.competition,200)||"ไม่ระบุ",time:typeof raw.time==="string"&&/^\d{2}:\d{2}$/.test(raw.time)?raw.time:"",status:fixtureText(raw.status,40)||"unconfirmed",score,discipline:fixtureText(raw.discipline,40),provider:fixtureText(raw.provider,100)||"Rallybook daily archive",checkedAt:typeof raw.checkedAt==="string"&&Number.isFinite(Date.parse(raw.checkedAt))?raw.checkedAt:null,conflict:Array.isArray(raw.sourceConflicts)&&raw.sourceConflicts.length>0};
  if(seen.has(id)){bad.add(id);rejected++;continue;}seen.set(id,row);rows.push(row);
 }
 return {rows:rows.filter(r=>!bad.has(r.id)).sort((a,b)=>(a.time||"99:99").localeCompare(b.time||"99:99")||a.competition.localeCompare(b.competition)||a.a.localeCompare(b.a)),rejected:rejected+bad.size};
}
function fixtureBindingValid(binding,item){
 if(!binding||!Object.hasOwn(fixtureSports,binding.sport)||!fixtureDateValid(binding.date)||typeof binding.id!=="string"||!/^[A-Za-z0-9_.:-]{1,80}$/.test(binding.id)||binding.matchId!==binding.sport+":"+binding.date+":"+binding.id||binding.matchId!==item.matchId||binding.date!==item.date||binding.a!==item.teamA||binding.b!==item.teamB||fixtureSports[binding.sport]!==item.data.config[0]||binding.status!=="completed"||binding.conflict!==false)throw Error("Match Database identity ไม่ตรงกับข้อมูลที่บันทึก");
 if(typeof binding.provider!=="string"||!binding.provider||typeof binding.competition!=="string"||binding.checkedAt!==null&&!Number.isFinite(Date.parse(binding.checkedAt)))throw Error("Match Database provenance ไม่ถูกต้อง");
 return true;
}
let fixtureRows=[],fixtureEpoch=0,fixtureBinding=null;
function fixtureNotice(msg){$("fixtureStatus").textContent=msg;}
function clearFixtureBinding(){fixtureBinding=null;$("fixtureBinding").textContent="กรอกเอง / ยังไม่ผูก Match Database";}
function renderFixtureRows(){
 const q=$("fixtureQuery").value.trim().toLowerCase(),status=$("fixtureState").value;
 const filtered=fixtureRows.filter(r=>(!status||r.status===status)&&(!q||[r.id,r.a,r.b,r.competition].join(" ").toLowerCase().includes(q)));
 const visible=filtered.slice(0,500);
 table("fixtureGrid",["เวลาไทย","รายการ / ลีก","ฝ่าย A","ฝ่าย B","สถานะในคลัง","สกอร์ในคลัง","แหล่งข้อมูล","เลือก"],visible.map(r=>{
 const btn=el("button","ใช้ข้อมูลคู่แข่งขัน");btn.disabled=r.status!=="completed"||r.conflict;btn.title=btn.disabled?"ใช้ได้เฉพาะ completed ที่ไม่มี conflict flag ในคลัง":"กรอกเฉพาะตัวตนของคู่แข่งขัน ไม่เติมคะแนนอัตโนมัติ";btn.addEventListener("click",()=>chooseFixture(r));
 return [r.time||"—",r.competition,r.a,r.b,r.status+(r.conflict?" / conflict":""),r.score||"—",r.provider+" / "+(r.checkedAt||"ไม่ระบุเวลาตรวจ"),btn];}));
 $("fixtureCount").textContent=visible.length+" / "+filtered.length+" รายการที่ตรงตัวกรอง · รวม "+fixtureRows.length+" รายการในชุดที่โหลด";
}
async function loadFixtures(){
 const token=++fixtureEpoch,sport=$("fixtureSport").value,date=$("fixtureDate").value;
 fixtureRows=[];renderFixtureRows();fixtureNotice("กำลังอ่านคลังภายในเครื่อง…");
 try{
 const path=fixturePath(sport,date),index=await window.ScoreLocalFixtures.get(fixtureIndexPath(sport));if(token!==fixtureEpoch)return;
 const info=fixtureDayInfo(index,sport,date);if(!info){fixtureNotice("ไม่พบวันที่นี้ในดัชนี ไม่ได้หมายความว่าไม่มีการแข่งขัน");return;}
 const doc=await window.ScoreLocalFixtures.get(path);if(token!==fixtureEpoch)return;
 const result=normalizeFixtures(doc,sport,date);fixtureRows=result.rows;renderFixtureRows();
 fixtureNotice("อ่านข้อมูล "+fixtureRows.length+" รายการ · ตัดข้อมูลผิดรูป/ID ซ้ำ "+result.rejected+" · ดัชนี "+(info.checkedAt||index.updatedAt||index.asOf||"ไม่ระบุเวลา")+" · "+(info.connectionStatus||"ไม่ระบุความครบถ้วน")+" · สถานะเป็นข้อมูลในคลัง ไม่ใช่สถานะสด");
 }catch(e){if(token===fixtureEpoch)fixtureNotice("โหลดคลังไม่ได้: "+e.message);}
}
function chooseFixture(row){
 try{
 if(!actualSource)throw Error("เลือกชุดจำลองอ้างอิงใน SCORE REAL ก่อน");
 if(fixtureSports[row.sport]!==actualSource.data.config[0])throw Error("กีฬาของชุดจำลองไม่ตรงกับแมตช์ที่เลือก");
 if(row.status!=="completed"||row.conflict)throw Error("ผลยังไม่สิ้นสุดหรือข้อมูลขัดแย้ง");
 if(!window.confirm("แทนข้อมูลคู่แข่งขันเดิมด้วยรายการนี้? คะแนนรายช่วงที่กรอกไว้จะถูกล้าง"))return;
 invalidateActual();clearFixtureBinding();
 $("actualMatchId").value=row.matchId;$("actualDate").value=row.date;$("actualTeamA").value=row.a;$("actualTeamB").value=row.b;
 $("actualEvidence").value="Local archive: "+row.provider+" | "+row.competition+" | "+(row.checkedAt||"ไม่ระบุเวลาตรวจ");
 for(let i=0;i<actualSource.data.config[3]*2;i++)$("actualScore"+i).value="";
 $("actualConfirm").checked=false;fixtureBinding=cloneData(row);
 $("fixtureBinding").textContent="ผูก ID: "+row.matchId+" · "+row.competition+" · "+row.provider+" (เฉพาะตัวตนแมตช์)";
 actualNotice("เลือกแมตช์แล้ว กรุณาตรวจแหล่งข้อมูลและกรอกคะแนนรายช่วงที่ตรงกับ CONFIG เอง");
 }catch(e){fixtureNotice(e.message);}
}
function initFixtureBridge(){
 $("fixtureDate").value=new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Bangkok",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
 $("fixtureLoad").addEventListener("click",loadFixtures);
 for(const id of ["fixtureSport","fixtureDate"])$(id).addEventListener("change",()=>{fixtureEpoch++;fixtureRows=[];renderFixtureRows();fixtureNotice("เลือกกีฬา/วันที่แล้ว กดโหลดข้อมูล");});
 for(const id of ["fixtureQuery","fixtureState"])$(id).addEventListener("input",renderFixtureRows);
 for(const id of ["actualMatchId","actualTeamA","actualTeamB","actualDate"])$(id).addEventListener("input",clearFixtureBinding);
 $("actualSource").addEventListener("change",clearFixtureBinding);$("actualRefresh").addEventListener("click",clearFixtureBinding);
 renderFixtureRows();clearFixtureBinding();
}


/* Multi-match review: align scenario IDs by explicit user choice, not probabilities or accumulator settlement. */
function multiMatchAnalysis(entries){
 if(!Array.isArray(entries)||entries.length<1||entries.length>10)throw Error("เลือก 1–10 Match");
 const keys=new Set(),sources=new Set(),packs=entries.map((e,i)=>{
  if(!e||typeof e.matchKey!=="string"||!e.matchKey.trim()||e.matchKey.trim().length>120||typeof e.sourceId!=="string"||!e.sourceId||typeof e.name!=="string")throw Error("กรอก Match ID และเลือกชุดจำลองทุกแถว");
  const key=e.matchKey.trim().toLowerCase();if(keys.has(key))throw Error("Match ID ซ้ำ");keys.add(key);
  if(sources.has(e.sourceId))throw Error("ชุดจำลองซ้ำ กรุณาคัดลอกเป็นชุดแยกก่อน");sources.add(e.sourceId);
  snapshotSheets(e.data);const s=librarySummary(e.data);
  if(!s.active||s.totals.length!==30||s.totals.some(t=>!Number.isFinite(t.net)))throw Error("ชุดที่ "+(i+1)+" ไม่มีผลคำนวณที่ใช้ได้");
  return {matchKey:e.matchKey.trim(),name:e.name,sport:e.data.config[0],period:e.data.config[4],metric:e.data.config[2],active:s.active,byId:new Map(s.totals.map(t=>[t.id,t])),best:s.best,worst:s.worst};
 });
 const rows=Array.from({length:30},(_,i)=>{
  const id=i+1,parts=packs.map(p=>p.byId.get(id));if(parts.some(p=>!p))throw Error("Scenario ID ไม่ครบ");
  const net=parts.reduce((n,p)=>n+p.net,0);if(!Number.isFinite(net))throw Error("ผลรวมเกินขอบเขต");
  return {id,parts:parts.map(p=>({score:p.score,net:p.net})),net};
 });
 const nets=rows.map(r=>r.net);
 return {packs:packs.map(({byId,...p})=>p),rows,best:Math.max(...nets),worst:Math.min(...nets),positive:nets.filter(n=>n>1e-7).length,negative:nets.filter(n=>n< -1e-7).length,zero:nets.filter(n=>Math.abs(n)<=1e-7).length};
}
let multiResult=null;
function clearMultiResult(){
 multiResult=null;$("multiExport").disabled=true;$("multiBackup").disabled=true;$("multiMetrics").replaceChildren();$("multiMatchSummary").replaceChildren();$("multiGrid").replaceChildren();$("multiChart").replaceChildren();
}
function buildMultiInputs(){
 clearMultiResult();const count=Number($("multiCount").value),host=$("multiInputs"),old=Array.from(host.querySelectorAll(".multi-row")).map(row=>({key:row.querySelector("input").value,source:row.querySelector("select").value}));host.replaceChildren();
 try{
 const entries=readLocalLibrary().items;
 for(let i=0;i<count;i++){
  const row=el("div",undefined,"multi-row fields"),label=el("label","Match "+(i+1)+" · ID (กำหนดเอง)"),input=el("input"),label2=el("label","ชุดจำลองจาก LIBRARY"),sel=el("select");
  input.maxLength=120;input.value=old[i]?.key||"";input.placeholder="ID / รหัสคู่แข่งขัน";
  const blank=el("option","เลือกชุดจำลอง");blank.value="";sel.append(blank);
  entries.forEach(e=>{const opt=el("option",e.name+" · "+e.data.config[0]+" / "+e.data.config[4]);opt.value=e.id;sel.append(opt);});
  if(entries.some(e=>e.id===old[i]?.source))sel.value=old[i].source;
  input.addEventListener("input",clearMultiResult);sel.addEventListener("change",clearMultiResult);label.append(input);label2.append(sel);row.append(label,label2);host.append(row);
 }
 $("multiStatus").textContent="เลือกชุดที่บันทึกไว้ "+entries.length+" ชุด • หนึ่งชุดต่อหนึ่ง Match";
 }catch(e){$("multiStatus").textContent="อ่านคลังไม่ได้: "+e.message;}
}
function renderMulti(){
 clearMultiResult();
 try{
 if(!$("multiConfirm").checked)throw Error("ยืนยันการจับคู่ Scenario ID และหน่วยเงินเดียวกันก่อน");
 const unit=$("multiUnit").value.trim();if(!unit||unit.length>30)throw Error("ระบุหน่วยเงินเดียวกันทุกชุด");
 const lib=readLocalLibrary().items;
 const entries=Array.from($("multiInputs").querySelectorAll(".multi-row")).map(row=>{const id=row.querySelector("select").value,item=lib.find(i=>i.id===id);if(!item)throw Error("เลือกชุดจาก LIBRARY ให้ครบ");return {matchKey:row.querySelector("input").value,sourceId:item.id,name:item.name,data:item.data,updated:item.updated};});
 displayMultiResult(entries,unit);
 }catch(e){$("multiStatus").textContent=e.message;}
}
function displayMultiResult(entries,unit){
 const result=multiMatchAnalysis(entries);
 table("multiMetrics",["ตัวชี้วัด (ผลจำลอง)","ค่า"],[["จำนวน Match",result.packs.length],["จำนวน Scenario ที่จับคู่",30],["หน่วย",unit],["ผลสุทธิสูงสุดในชุดตัวอย่าง",money(result.best)],["ผลสุทธิต่ำสุดในชุดตัวอย่าง",money(result.worst)],["บวก / ลบ / ศูนย์",[result.positive,result.negative,result.zero].join(" / ")]]);
 table("multiMatchSummary",["Match ID","ชุดจำลอง","กีฬา / Period","Metric","บิลที่ใช้","ต่ำสุดรายชุด","สูงสุดรายชุด"],result.packs.map(p=>[p.matchKey,p.name,p.sport+" / "+p.period,p.metric,p.active,money(p.worst),money(p.best)]));
 table("multiGrid",["Scenario ID",...result.packs.flatMap(p=>[p.matchKey+" Score",p.matchKey+" P/L"]),"รวม P/L"],result.rows.map(r=>[r.id,...r.parts.flatMap(p=>[p.score,money(p.net)]),money(r.net)]));
 const chart=$("multiChart"),max=Math.max(1,...result.rows.map(r=>Math.abs(r.net)));
 result.rows.forEach(r=>{const col=el("div",undefined,"barcol"),up=el("div",undefined,"upper"),down=el("div",undefined,"lower"),bar=el("div",undefined,"bar "+(r.net>0?"pos":r.net<0?"neg":"zero"));bar.style.height=(r.net===0?2:100*Math.abs(r.net)/max)+"%";bar.title="Scenario "+r.id+" / "+fmt(r.net)+" "+unit;(r.net>=0?up:down).append(bar);col.append(up,down,el("span",r.id));chart.append(col);});
 multiResult={unit,result,entries:cloneData(entries),updated:entries.map(e=>e.updated)};$("multiExport").disabled=false;$("multiBackup").disabled=false;$("multiStatus").textContent="คำนวณเฉพาะ 30 แถวที่จับคู่ตาม ID ไม่ใช่การรวมทุกความเป็นไปได้ ไม่ใช่ความน่าจะเป็นหรือการคำนวณบิลสะสม";
}

/* Portable multi-match archive. A snapshot contains all inputs, never executable content. */
function multiArchive(entries,unit,name,created){
 if(typeof unit!=="string"||!unit.trim()||unit.length>30||typeof name!=="string"||!name.trim()||name.length>120||typeof created!=="string"||!Number.isFinite(Date.parse(created)))throw Error("ข้อมูลหัวชุด Multi-Match ไม่ถูกต้อง");
 if(!Array.isArray(entries)||entries.some(e=>!e||typeof e.name!=="string"||!e.name.trim()||e.name.length>120||typeof e.updated!=="string"||!Number.isFinite(Date.parse(e.updated))))throw Error("ข้อมูลอ้างอิง snapshot ไม่ครบ");
 multiMatchAnalysis(entries);
 return {format:"rallybook.multi-match",version:1,name:name.trim(),unit:unit.trim(),created,entries:cloneData(entries)};
}
function parseMultiArchive(text){
 if(typeof text!=="string"||text.length>2000000)throw Error("ไฟล์ Multi-Match เกิน 2 MB หรือรูปแบบไม่ถูกต้อง");
 const p=JSON.parse(text);if(!p||p.format!=="rallybook.multi-match"||p.version!==1)throw Error("ไฟล์ไม่ใช่ Multi-Match Snapshot v1");
 return multiArchive(p.entries,p.unit,p.name,p.created);
}
function downloadMultiArchive(){
 try{if(!multiResult)throw Error("คำนวณหรือเปิด snapshot ก่อน");const archive=multiArchive(multiResult.entries,multiResult.unit,$("multiName").value,new Date().toISOString());
 const json=JSON.stringify(archive);if(json.length>2000000)throw Error("snapshot เกิน 2 MB");
 const url=URL.createObjectURL(new Blob([json],{type:"application/json"})),link=el("a");link.href=url;link.download="rallybook-multi-match.snapshot.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 $("multiStatus").textContent="สำรองชุด "+archive.name+" พร้อมข้อมูลอ้างอิงครบทุก Match แล้ว";
 }catch(e){$("multiStatus").textContent=e.message;}
}
let multiImportEpoch=0;
async function restoreMultiArchive(){
 const token=++multiImportEpoch;
 try{
 const f=$("multiFile").files[0];if(!f||!f.name.toLowerCase().endsWith(".json")||f.size>2000000)throw Error("เลือกไฟล์ JSON Snapshot ขนาดไม่เกิน 2 MB");
 const archive=parseMultiArchive(await f.text());if(token!==multiImportEpoch)return;
 if(!window.confirm("เปิดผลจาก snapshot ที่บันทึกไว้? ไม่เปลี่ยน LIBRARY ปัจจุบัน"))return;
 clearMultiResult();$("multiName").value=archive.name;
 displayMultiResult(archive.entries,archive.unit);
 $("multiStatus").textContent="เปิด snapshot "+archive.name+" · "+archive.created+" · ใช้ข้อมูลที่เก็บไว้ในไฟล์ ไม่อ่านชุดล่าสุดจาก LIBRARY; แก้ตัวเลือกแล้วกดคำนวณเพื่อสร้างชุดใหม่";
 }catch(e){if(token===multiImportEpoch)$("multiStatus").textContent=e.message;}
}

function exportMulti(){
 try{if(!multiResult)throw Error("คำนวณก่อนส่งออก");const {unit,result,updated}=multiResult,headers=["Scenario ID","Unit",...result.packs.flatMap(p=>[p.matchKey+" Score",p.matchKey+" Model P/L"]),"Total Model P/L"];
 const rows=[headers,...result.rows.map(r=>[r.id,unit,...r.parts.flatMap(p=>[p.score,p.net]),r.net]),[],["Match ID","Source","Source updated","Sport","Period","Metric"],...result.packs.map((p,i)=>[p.matchKey,p.name,updated[i],p.sport,p.period,p.metric])];
 const q=v=>typeof v==="number"?String(v):'"'+String(v??"").replace(/^[\s]*[=+@-]/,m=>"'"+m).replaceAll('"','""')+'"';
 const url=URL.createObjectURL(new Blob(["\ufeff"+rows.map(r=>r.map(q).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"})),link=el("a");link.href=url;link.download="rallybook-multi-match-review.csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }catch(e){$("multiStatus").textContent=e.message;}
}
function initMulti(){
 $("multiCount").addEventListener("change",buildMultiInputs);$("multiRefresh").addEventListener("click",buildMultiInputs);
 $("multiUnit").addEventListener("input",clearMultiResult);$("multiConfirm").addEventListener("change",clearMultiResult);$("multiCalculate").addEventListener("click",renderMulti);$("multiExport").addEventListener("click",exportMulti);$("multiBackup").addEventListener("click",downloadMultiArchive);$("multiRestore").addEventListener("click",restoreMultiArchive);$("multiFile").addEventListener("change",()=>multiImportEpoch++);
 window.addEventListener("storage",e=>{if(e.key===libraryKey){buildMultiInputs();$("multiStatus").textContent="LIBRARY เปลี่ยนแปลง กรุณาตรวจสอบชุดที่เลือกใหม่";}});
 buildMultiInputs();
}


/* Local encrypted archive for saved library and Score Real. This is not authentication. */
const privateBackupFormat="rallybook.score-private",privateBackupIterations=600000,privateBackupMax=7*1024*1024;
function privatePayload(storage){
 const p={version:1,created:new Date().toISOString(),library:loadLibrary(storage),actual:loadActualLog(storage),accounts:loadAccounts(storage),periodLibrary:readPeriodLibrary(storage),periodReviews:loadMpReviewHistory(storage)};
 return validatePrivatePayload(p);
}
function validatePrivatePayload(p){
 if(!p||p.version!==1||typeof p.created!=="string"||!Number.isFinite(Date.parse(p.created)))throw Error("รูปแบบข้อมูลสำรองไม่ถูกต้อง");
 validateLibrary(p.library);validateActualLog(p.actual);if(p.accounts!==undefined)validateAccounts(p.accounts);if(p.periodLibrary!==undefined)validatePeriodLibrary(p.periodLibrary);if(p.periodReviews!==undefined)validateMpReviewHistory(p.periodReviews);
 if(JSON.stringify(p.library).length>2000000||JSON.stringify(p.actual).length>2000000)throw Error("ข้อมูลสำรองเกินขนาดคลัง");
 return p;
}
function bytesToBase64(bytes){let s="";for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.subarray(i,i+16384));return btoa(s);}
function base64ToBytes(s,max){if(typeof s!=="string"||s.length>max*4/3+4||s.length%4!==0||!/^[A-Za-z0-9+/]*={0,2}$/.test(s))throw Error("ข้อมูลเข้ารหัสไม่ถูกต้อง");const v=atob(s);if(v.length>max)throw Error("ข้อมูลเกินขนาด");return Uint8Array.from(v,c=>c.charCodeAt(0));}
function privatePassword(password){if(typeof password!=="string"||password.length<12||password.length>256)throw Error("ใช้รหัสผ่าน 12–256 ตัวอักษร");if(!globalThis.crypto?.subtle)throw Error("ต้องเปิดผ่าน HTTPS หรือ localhost ที่รองรับ Web Crypto");}
async function privateKey(password,salt){privatePassword(password);const raw=await crypto.subtle.importKey("raw",new TextEncoder().encode(password),"PBKDF2",false,["deriveKey"]);return crypto.subtle.deriveKey({name:"PBKDF2",salt,iterations:privateBackupIterations,hash:"SHA-256"},raw,{name:"AES-GCM",length:256},false,["encrypt","decrypt"]);}
async function encryptPrivateBackup(payload,password){
 validatePrivatePayload(payload);privatePassword(password);const salt=crypto.getRandomValues(new Uint8Array(16)),iv=crypto.getRandomValues(new Uint8Array(12)),key=await privateKey(password,salt);
 const bytes=new TextEncoder().encode(JSON.stringify(payload));
 if(bytes.length>privateBackupMax)throw Error("ข้อมูลเกิน 7 MB");
 const ciphertext=await crypto.subtle.encrypt({name:"AES-GCM",iv,additionalData:new TextEncoder().encode(privateBackupFormat+":1"),tagLength:128},key,bytes);
 return JSON.stringify({format:privateBackupFormat,version:1,kdf:"PBKDF2-SHA256",iterations:privateBackupIterations,cipher:"AES-256-GCM",salt:bytesToBase64(salt),iv:bytesToBase64(iv),data:bytesToBase64(new Uint8Array(ciphertext))});
}
async function decryptPrivateBackup(json,password){
 privatePassword(password);if(typeof json!=="string"||json.length>10*1024*1024)throw Error("ไฟล์สำรองเกิน 10 MB");
 const e=JSON.parse(json);if(!e||e.format!==privateBackupFormat||e.version!==1||e.kdf!=="PBKDF2-SHA256"||e.iterations!==privateBackupIterations||e.cipher!=="AES-256-GCM")throw Error("ไฟล์หรือเวอร์ชันไม่รองรับ");
 const salt=base64ToBytes(e.salt,16),iv=base64ToBytes(e.iv,12),data=base64ToBytes(e.data,privateBackupMax+16);
 if(salt.length!==16||iv.length!==12||data.length<16)throw Error("โครงสร้างไฟล์เข้ารหัสไม่ถูกต้อง");
 const key=await privateKey(password,salt);let plain;
 try{plain=await crypto.subtle.decrypt({name:"AES-GCM",iv,additionalData:new TextEncoder().encode(privateBackupFormat+":1"),tagLength:128},key,data);}catch{throw Error("รหัสผ่านไม่ถูกต้องหรือไฟล์ถูกเปลี่ยนแปลง");}
 return validatePrivatePayload(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(plain)));
}
function privateStores(){return [[libraryKey,"library"],[actualKey,"actual"],[accountKey,"accounts"],[periodLibraryKey,"periodLibrary"],[mpReviewHistoryKey,"periodReviews"]];}
function restorePrivatePayload(storage,p,expected){
 validatePrivatePayload(p);
 const stores=privateStores(),selected=stores.map(([key,field],i)=>({key,field,i})).filter(x=>p[x.field]!==undefined);
 const before=selected.map(x=>storage.getItem(x.key));
 if(expected&&before.some((v,i)=>v!==(expected[selected[i].i]??null)))throw Error("คลังเปลี่ยนหลัง Preview กรุณาตรวจไฟล์ใหม่");
 const values=selected.map(x=>JSON.stringify(p[x.field]));let written=0;
 try{for(let i=0;i<selected.length;i++){storage.setItem(selected[i].key,values[i]);written++;}}catch(e){
  try{for(let i=written-1;i>=0;i--){if(before[i]===null)storage.removeItem(selected[i].key);else storage.setItem(selected[i].key,before[i]);}}catch{throw Error("คืนค่าคลังเดิมไม่สำเร็จ กรุณาหยุดแก้ไขและตรวจสำเนาสำรอง");}
  throw Error("นำเข้าไม่ได้ (พื้นที่จัดเก็บหรือสิทธิ์เบราว์เซอร์) — ย้อนคืนรายการที่เขียนแล้ว");
 }
}
let privatePending=null,privateEpoch=0;
function privateStatus(msg){$("privateStatus").textContent=msg;}
function clearPrivatePreview(){privateEpoch++;privatePending=null;$("privateApply").disabled=true;$("privatePreviewGrid").replaceChildren();}
async function exportPrivate(){
 const pass=$("privatePass").value,confirm=$("privatePassConfirm").value;
 try{
 if(pass!==confirm)throw Error("รหัสผ่านยืนยันไม่ตรงกัน");privatePassword(pass);
 $("privateExport").disabled=true;privateStatus("กำลังเข้ารหัสข้อมูลบนเครื่อง");
 const json=await encryptPrivateBackup(privatePayload(window.localStorage),pass);
 const url=URL.createObjectURL(new Blob([json],{type:"application/json"})),a=el("a");a.href=url;a.download="rallybook-private-backup.encrypted.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 privateStatus("ส่งออกไฟล์เข้ารหัสแล้ว กรุณาเก็บรหัสผ่านแยกจากไฟล์");
 }catch(e){privateStatus(e.message);}finally{$("privateExport").disabled=false;$("privatePass").value="";$("privatePassConfirm").value="";}
}
async function previewPrivate(){
 clearPrivatePreview();const token=privateEpoch;
 try{
 const f=$("privateFile").files[0],pass=$("privateRestorePass").value;
 if(!f||f.size>10*1024*1024)throw Error("เลือกไฟล์สำรองเข้ารหัสไม่เกิน 10 MB");
 privateStatus("กำลังตรวจรหัสผ่านและข้อมูล");
 const payload=await decryptPrivateBackup(await f.text(),pass);if(token!==privateEpoch)return;
 const storage=window.localStorage,before=privateStores().map(([key])=>storage.getItem(key));
 const existing=privatePayload(storage);
 privatePending={payload,before};
 table("privatePreviewGrid",["คลัง","ปัจจุบัน","จากไฟล์"],[["Simulation Library",existing.library.items.length,payload.library.items.length],["Score Real",existing.actual.items.length,payload.actual.items.length],["คู่บัญชี",existing.accounts.pairs.length,payload.accounts===undefined?"คงคลังเดิม (ไฟล์รุ่นเก่า)":payload.accounts.pairs.length],["Formula Template V4",existing.periodLibrary.items.length,payload.periodLibrary===undefined?"คงคลังเดิม (ไฟล์รุ่นเก่า)":payload.periodLibrary.items.length],["Score Real History V4",existing.periodReviews.items.length,payload.periodReviews===undefined?"คงคลังเดิม (ไฟล์รุ่นเก่า)":payload.periodReviews.items.length],["เวลาสร้างไฟล์","—",payload.created]]);
 $("privateApply").disabled=false;privateStatus("ตรวจไฟล์ผ่าน • ยังไม่ได้แก้ข้อมูลบนเครื่อง");
 }catch(e){if(token===privateEpoch)privateStatus(e.message);}finally{$("privateRestorePass").value="";}
}
function refreshRestoredScoreStores(){
 clearPrivatePreview();clearLibrarySelection();refreshActualSources();$("actualSource").value="";actualSelectSource();clearFixtureBinding();refreshActualHistory();buildMultiInputs();refreshAccounts();clearMpTemplate();refreshMpLibrary();refreshMpReviewSources();$("mpReviewSource").value="";mpReviewSelect();refreshMpReviewHistory();
 $("compareGrid").replaceChildren();$("compareMetrics").replaceChildren();$("compareStatus").textContent="ข้อมูลคลังถูกแทนที่";
}
function applyPrivate(){
 try{
 if(!privatePending)throw Error("ตรวจไฟล์ก่อน");
 if(!window.confirm("แทนที่คลังที่ระบุในไฟล์สำรองทั้งรุ่นเดิมและ V4 ในเบราว์เซอร์นี้? ควรสำรองข้อมูลเดิมก่อน"))return;
 restorePrivatePayload(window.localStorage,privatePending.payload,privatePending.before);
 refreshRestoredScoreStores();
 privateStatus("เรียกคืนคลังที่บันทึกแล้ว • ไม่เปลี่ยนชุดจำลองที่กำลังแก้ไข");
 }catch(e){clearPrivatePreview();privateStatus(e.message);}
}
function initPrivateBackup(){
 $("privateExport").addEventListener("click",exportPrivate);$("privatePreview").addEventListener("click",previewPrivate);$("privateApply").addEventListener("click",applyPrivate);$("privateFile").addEventListener("change",clearPrivatePreview);$("privateRestorePass").addEventListener("input",clearPrivatePreview);
 window.addEventListener("storage",e=>{if(e.key===null||privateStores().some(([key])=>key===e.key)){clearPrivatePreview();privateStatus("คลังเปลี่ยนแปลง กรุณาตรวจไฟล์ใหม่");}});
}


/* Paired account ledger: model values and manually reported real cash are independent. */

/* Keep V4 review inputs frozen in the same ledger; never down-convert to eight legacy bills. */
function accountScoreSport(r){return r.format==="period-review-v1"?r.review.template.config.sport:r.data.config[0];}
function accountScoreReview(r){
 if(r.format!=="period-review-v1")return actualRecordValid(r);
 const {record,review}=validateMpReviewRecord(r.review),f=record.template.fixture;
 if(!f||r.matchId!==record.matchId||r.date!==f.date||r.teamA!==f.a||r.teamB!==f.b||JSON.stringify(r.fixture)!==JSON.stringify(f)||JSON.stringify(r.scores)!==JSON.stringify(record.scores))throw Error("ข้อมูล Match ของบัญชี V4 ไม่ตรงกับหลักฐานที่บันทึก");
 if(review.actual.net===null)throw Error("ยังมีรายการที่สรุปผลไม่ได้");
 return {net:review.actual.net,score:review.actual.total,bills:record.template.bills.map((b,i)=>({...b,...review.actual.values[i]}))};
}
function accountV4Record(item){
 const {record,review}=validateMpReviewRecord(item),f=record.template.fixture;
 if(!f)throw Error("รุ่นนี้รองรับเฉพาะประวัติ V4 ที่ผูก Match Database เพื่อยืนยันวันและคู่แข่งขัน");
 if(review.actual.net===null)throw Error("ยังมีรายการที่สรุปผลไม่ได้");
 return {format:"period-review-v1",date:f.date,matchId:record.matchId,teamA:f.a,teamB:f.b,fixture:f,scores:record.scores,review:record};
}
function linkAccountV4(){try{
 if(!$("accountV4Confirm").checked)throw Error("ยืนยันหน่วย THB ก่อน");
 const book=loadAccounts(window.localStorage),pair=currentPair(book),item=loadMpReviewHistory(window.localStorage).items.find(x=>x.id===$("accountV4Source").value);
 if(!item)throw Error("เลือกประวัติ Score Real V4");
 const record=accountV4Record(item),next=addScoreEntry(pair,record,crypto.randomUUID(),"Score Real V4");
 if(!window.confirm("บันทึกผลตามแบบจำลอง V4 "+fmt((next.entries.at(-1).sim)/100)+" THB ในคู่บัญชีที่เลือก? ไม่เปลี่ยนยอดเงินจริง"))return;
 updatePair(book,next);$("accountV4Confirm").checked=false;accountStatus("บันทึกผล V4 แล้ว · ยอดจริงรอตรวจ");
 }catch(e){accountStatus(e.message);}}


/* Optional itemized actual evidence; only one aggregate posting changes the reported balance. */
function accountBillActuals(entry,items){
 const bills=accountScoreReview(entry.record).bills.filter(b=>b.net!==null);
 if(!Array.isArray(items)||!bills.length||items.length!==bills.length)throw Error("กรอกยอดสุทธิจริงให้ครบทุก Bill ที่คำนวณได้");
 const expected=new Set(bills.map(b=>b.id)),seen=new Set();
 const rows=items.map(x=>{
  if(!x||!expected.has(x.billId)||seen.has(x.billId)||!validCents(x.amount)||typeof x.reference!=="string"||!x.reference.trim()||x.reference.length>500)throw Error("Bill ID ยอดจริง หรือหลักฐานไม่ถูกต้อง");
  seen.add(x.billId);return {billId:x.billId,amount:x.amount,reference:x.reference.trim()};
 });
 const total=rows.reduce((n,x)=>n+x.amount,0);if(!validCents(total))throw Error("ยอดรวมเกินขอบเขต");
 return {rows,total};
}
function confirmRealBills(pair,id,items,date,reference){
 const e=pair.entries.find(x=>x.id===id&&x.kind==="score");
 if(!e||e.real!==null)throw Error("ไม่พบรายการรอยืนยัน");
 const a=accountBillActuals(e,items),next=confirmRealEntry(pair,id,a.total,date,reference);
 return {...next,entries:next.entries.map(x=>x.id===id?{...x,realBills:a.rows}:x)};
}
function accountBillComparison(entry){
 const model=accountScoreReview(entry.record),actual=new Map((entry.realBills||[]).map(x=>[x.billId,x]));
 return model.bills.map(b=>{
 const item=actual.get(b.id),net=b.net===null?null:Math.round(b.net*100);
 return {id:b.id,market:b.market,pick:b.pick,scope:b.scope||"—",unit:b.unit||"DEFAULT",model:net,real:item?.amount??null,delta:net===null||!item?null:item.amount-net,reference:item?.reference||""};
 });
}
let billActualSelection="";
function clearBillActualForm(){
 billActualSelection="";billChartRows=[];for(const id of ["accountBillChart","accountBillChartPage","accountBillDeltaGrid"])$(id).replaceChildren();$("accountBillChartStatus").textContent="";$("accountBillActualGrid").replaceChildren();$("accountBillActualConfirm").checked=false;$("accountBillActualApply").disabled=true;
}
function refreshBillActualForm(){
 clearBillActualForm();
 try{
 const p=currentPair(loadAccounts(window.localStorage)),e=p.entries.find(x=>x.id===$("accountBillActualEntry").value&&x.kind==="score");
 if(!e)return;
 billActualSelection=p.id+":"+e.id;
 const rows=accountBillComparison(e),pending=e.real===null;billChartRows=rows;refreshBillChart(true);
 table("accountBillActualGrid",["Bill ID","Market","ช่วง","หน่วย","Pick","จำลอง THB","ยอดจริงสุทธิ THB","หลักฐานรายบิล"],rows.map((b,i)=>{
 if(!pending||b.model===null)return [b.id,b.market,b.scope,b.unit,b.pick,b.model===null?"—":money(b.model/100),b.real===null?"—":money(b.real/100),b.reference||"—"];
 const amount=el("input"),ref=el("input");amount.id="actualBillAmount"+i;amount.inputMode="decimal";ref.id="actualBillRef"+i;ref.maxLength=500;
 for(const input of [amount,ref])input.addEventListener("input",()=>{$("accountBillActualConfirm").checked=false;});
 return [b.id,b.market,b.scope,b.unit,b.pick,money(b.model/100),amount,ref];
 }));
 $("accountBillActualApply").disabled=!pending;
 $("accountBillActualStatus").textContent=pending?"กรอกผลสุทธิและหลักฐานทุกบิลที่คำนวณได้ ไม่ใช่เงินรับรวมทุน":e.realBills?"ยืนยันรายบิลแล้ว — แสดงเฉพาะข้อมูลที่บันทึก":"ยืนยันรวมระดับ Match แล้ว ไม่สามารถจัดสรรยอดรายบิลย้อนหลังโดยอัตโนมัติ";
 }catch(e){$("accountBillActualStatus").textContent=e.message;}
}
function recordRealBillsUI(){
 try{
 if(!$("accountBillActualConfirm").checked)throw Error("ยืนยันยอดสุทธิจริงครบทุกบิลก่อน");
 const book=loadAccounts(window.localStorage),p=currentPair(book),id=$("accountBillActualEntry").value,e=p.entries.find(x=>x.id===id&&x.kind==="score");
 if(!e||billActualSelection!==p.id+":"+id)throw Error("เลือก Match ใหม่");
 const items=accountBillComparison(e).flatMap((b,i)=>b.model===null?[]:[{billId:b.id,amount:accountCents($("actualBillAmount"+i).value),reference:$("actualBillRef"+i).value}]);
 const a=accountBillActuals(e,items),next=confirmRealBills(p,id,items,$("accountBillActualDate").value,$("accountBillActualReference").value);
 if(!window.confirm("ยืนยันยอดจริงสุทธิรวม "+fmt(a.total/100)+" THB จาก "+items.length+" บิล? บันทึกยอดรวมเพียงครั้งเดียว"))return;
 updatePair(book,next);$("accountBillActualStatus").textContent="บันทึกยอดจริงรวมและหลักฐานรายบิลแล้ว";
 }catch(e){$("accountBillActualStatus").textContent=e.message;}
}

const accountKey="rallybook.score-simulation.accounts.v1",accountLimit=20,accountEntryLimit=200;
function accountCents(v,positive=false){if(typeof v!=="string"||!/^-?\d{1,9}(?:\.\d{1,2})?$/.test(v.trim()))throw Error("กรอกจำนวนเงินไม่เกิน 9 หลักและทศนิยม 2 ตำแหน่ง");const n=Math.round(Number(v)*100);if(!Number.isSafeInteger(n)||(positive&&n<0))throw Error("จำนวนเงินไม่ถูกต้อง");return n;}
function validCents(v){return Number.isSafeInteger(v)&&Math.abs(v)<=1e12;}
function validateAccounts(book){
 if(!book||book.version!==1||!Array.isArray(book.pairs)||book.pairs.length>accountLimit)throw Error("คลังบัญชีไม่ถูกต้อง");
 const ids=new Set(),transfers=new Map();let count=0;
 for(const p of book.pairs){
  if(!p||typeof p.id!=="string"||!p.id||ids.has(p.id)||typeof p.name!=="string"||!p.name.trim()||p.name.length>120||typeof p.simName!=="string"||!p.simName.trim()||p.simName.length>120||typeof p.realName!=="string"||!p.realName.trim()||p.realName.length>120||p.currency!=="THB"||!fixtureDateValid(p.openDate)||!validCents(p.simOpening)||p.simOpening<0||!validCents(p.realOpening)||p.realOpening<0||!Array.isArray(p.entries))throw Error("ข้อมูลคู่บัญชีไม่ถูกต้อง");
  ids.add(p.id);count+=p.entries.length;const rowIds=new Set(),matches=new Set();
  for(const e of p.entries){
   if(!e||typeof e.id!=="string"||!e.id||rowIds.has(e.id)||!fixtureDateValid(e.date)||e.date<p.openDate||typeof e.note!=="string"||e.note.length>500)throw Error("ข้อมูลรายการบัญชีไม่ถูกต้อง");rowIds.add(e.id);
   if(e.kind==="score"){
    const a=accountScoreReview(e.record),key=e.record.matchId.trim().toLowerCase();
    if(matches.has(key)||e.date!==e.record.date||a.net===null||!validCents(e.sim)||e.sim!==Math.round(a.net*100)||!Array.isArray(e.record.scores))throw Error("Score Real ซ้ำหรือไม่ตรงผลคำนวณ");matches.add(key);
    if(e.real===null){if(e.realDate!==null||e.reference!=="")throw Error("ข้อมูลยอดจริงที่รอตรวจไม่ถูกต้อง");}
    else if(!validCents(e.real)||!fixtureDateValid(e.realDate)||e.realDate<e.date||typeof e.reference!=="string"||!e.reference.trim()||e.reference.length>500)throw Error("ยอดจริงต้องมีวันและหลักฐาน");
    if(e.realBills!==undefined){if(e.real===null||accountBillActuals(e,e.realBills).total!==e.real)throw Error("ยอดจริงรายบิลไม่ตรงยอดรวม");}
   }else if(e.kind==="cash"){
    if(!["sim","real"].includes(e.side)||!["deposit","withdrawal","adjustment","transfer-in","transfer-out"].includes(e.action)||!validCents(e.amount)||e.amount===0||["deposit","transfer-in"].includes(e.action)&&e.amount<0||["withdrawal","transfer-out"].includes(e.action)&&e.amount>0||!e.note.trim())throw Error("รายการเงินเข้า/ออกไม่ถูกต้อง");
    if(e.action.startsWith("transfer-")){
     if(typeof e.transferId!=="string"||!e.transferId||e.transferId.length>120||typeof e.counterparty!=="string"||e.counterparty===p.id||e.id!==e.transferId+(e.action==="transfer-out"?":out":":in"))throw Error("ข้อมูล Transfer ID ไม่ถูกต้อง");
     const legs=transfers.get(e.transferId)||[];legs.push({...e,pair:p.id,currency:p.currency});transfers.set(e.transferId,legs);
    }else if(e.transferId!==undefined||e.counterparty!==undefined)throw Error("รายการทั่วไปไม่ควรมี Transfer ID");
   }else throw Error("ประเภทรายการไม่รองรับ");
  }
 }
 for(const legs of transfers.values()){
 const out=legs.find(e=>e.action==="transfer-out"),inward=legs.find(e=>e.action==="transfer-in");
 if(legs.length!==2||!out||!inward||out.pair!==inward.counterparty||inward.pair!==out.counterparty||out.amount!==-inward.amount||out.date!==inward.date||out.side!==inward.side||out.currency!==inward.currency||out.note!==inward.note)throw Error("รายการโอนสองฝั่งไม่สมดุล");
 }
 if(count>accountEntryLimit||JSON.stringify(book).length>1000000)throw Error("คลังบัญชีเกิน 200 รายการหรือ 1 MB");
 return book;
}
function loadAccounts(storage){const s=storage.getItem(accountKey);return s===null?{version:1,pairs:[]}:validateAccounts(JSON.parse(s));}
function saveAccounts(storage,book){validateAccounts(book);storage.setItem(accountKey,JSON.stringify(book));}
function addScoreEntry(pair,record,id,note=""){
 const a=accountScoreReview(record);if(a.net===null)throw Error("ชุดนี้ไม่มีผลคำนวณ");
 if(record.date<pair.openDate)throw Error("วันแข่งขันก่อนวันเปิดบัญชี");
 if(pair.entries.some(e=>e.kind==="score"&&e.record.matchId.trim().toLowerCase()===record.matchId.trim().toLowerCase()))throw Error("Match ID นี้อยู่ในคู่บัญชีแล้ว");
 return {...pair,entries:[...pair.entries,{id,kind:"score",date:record.date,note,record:cloneData(record),sim:Math.round(a.net*100),real:null,realDate:null,reference:""}]};
}
function confirmRealEntry(pair,id,amount,date,reference){
 const e=pair.entries.find(e=>e.id===id&&e.kind==="score");if(!e||e.real!==null)throw Error("ไม่พบรายการรอกรอกยอดจริง");
 if(!validCents(amount)||!fixtureDateValid(date)||date<e.date||typeof reference!=="string"||!reference.trim()||reference.length>500)throw Error("กรอกยอดสุทธิจริง วันที่ และหลักฐานให้ครบ");
 return {...pair,entries:pair.entries.map(x=>x.id===id?{...x,real:amount,realDate:date,reference:reference.trim()}:x)};
}
function accountSummary(pair){
 let sim=pair.simOpening,real=pair.realOpening,simPL=0,realPL=0,matchedSim=0,pending=0,simCash=0,realCash=0;
 const events=[];
 for(const e of pair.entries){
  if(e.kind==="score"){
   simPL+=e.sim;events.push({date:e.date,id:e.id,side:"sim",amount:e.sim,kind:"Score model"});
   if(e.real===null)pending++;else{realPL+=e.real;matchedSim+=e.sim;events.push({date:e.realDate,id:e.id,side:"real",amount:e.real,kind:"Reported actual"});}
  }else{if(e.side==="sim")simCash+=e.amount;else realCash+=e.amount;events.push({date:e.date,id:e.id,side:e.side,amount:e.amount,kind:e.action});}
 }
 const timeline=events.sort((a,b)=>a.date.localeCompare(b.date)||a.id.localeCompare(b.id)||a.side.localeCompare(b.side)).map(e=>{if(e.side==="sim")sim+=e.amount;else real+=e.amount;return {...e,sim,real};});
 return {sim,real,simPL,realPL,matchedSim,delta:realPL-matchedSim,pending,matched:pair.entries.filter(e=>e.kind==="score"&&e.real!==null).length,simCash,realCash,timeline};
}

/* Account reporting uses posting dates for balances, match dates for comparisons. */
function accountPeriodKey(date,grain){
 if(grain==="day")return date;if(grain==="month")return date.slice(0,7);if(grain==="year")return date.slice(0,4);
 if(grain!=="week")throw Error("ช่วงสรุปไม่ถูกต้อง");
 const d=new Date(date+"T00:00:00Z"),day=d.getUTCDay()||7;d.setUTCDate(d.getUTCDate()-day+1);
 return d.toISOString().slice(0,10);
}
function accountReport(pair,{from="",to="",grain="month",sport="",query=""}={}){
 if(!["day","week","month","year"].includes(grain))throw Error("ช่วงสรุปไม่ถูกต้อง");
 const a=accountSummary(pair),last=a.timeline.at(-1)?.date||pair.openDate;
 from=from||pair.openDate;to=to||last;
 if(!fixtureDateValid(from)||!fixtureDateValid(to)||from>to||from<pair.openDate)throw Error("ช่วงวันที่ต้องถูกต้องและไม่ก่อนวันเปิดบัญชี");
 let sim=pair.simOpening,real=pair.realOpening;
 for(const e of a.timeline){if(e.date>=from)break;sim=e.sim;real=e.real;}
 const opening={sim,real},days=new Map(),periods=new Map();
 let simPL=0,realPL=0,simCash=0,realCash=0;
 for(const e of a.timeline){
  if(e.date<from||e.date>to)continue;
  sim=e.sim;real=e.real;
  const key=accountPeriodKey(e.date,grain),p=periods.get(key)||{key,simPL:0,realPL:0,simCash:0,realCash:0,sim,real,count:0};
  const isPL=e.kind==="Score model"||e.kind==="Reported actual";
  if(e.side==="sim"){if(isPL){p.simPL+=e.amount;simPL+=e.amount;}else{p.simCash+=e.amount;simCash+=e.amount;}}
  else{if(isPL){p.realPL+=e.amount;realPL+=e.amount;}else{p.realCash+=e.amount;realCash+=e.amount;}}
  p.sim=sim;p.real=real;p.count++;periods.set(key,p);days.set(e.date,{date:e.date,sim,real});
 }
 // Keep opening and closing points distinct even on the same calendar date.
 const points=[{date:from,label:"เปิดช่วง",...opening},...days.values(),{date:to,label:"ปิดช่วง",sim,real}];
 const q=String(query).trim().toLowerCase();
 const matches=pair.entries.filter(e=>e.kind==="score"&&e.date>=from&&e.date<=to&&(!sport||accountScoreSport(e.record)===sport)&&(!q||[e.record.matchId,e.record.teamA,e.record.teamB,e.record.fixture?.competition||""].join(" ").toLowerCase().includes(q))).map(e=>{
  const confirmed=e.real!==null&&e.realDate<=to;
  return {id:e.id,date:e.date,matchId:e.record.matchId,sport:accountScoreSport(e.record),competition:e.record.fixture?.competition||"ไม่ระบุ",teams:e.record.teamA+" – "+e.record.teamB,score:accountScoreReview(e.record).score,sim:e.sim,real:confirmed?e.real:null,delta:confirmed?e.real-e.sim:null,realDate:confirmed?e.realDate:null};
 });
 const matched=matches.filter(e=>e.real!==null);
 return {from,to,grain,opening,closing:{sim,real},simPL,realPL,simCash,realCash,points,periods:[...periods.values()],matches,cohort:{count:matches.length,pending:matches.length-matched.length,matched:matched.length,sim:matched.reduce((s,e)=>s+e.sim,0),real:matched.reduce((s,e)=>s+e.real,0),delta:matched.reduce((s,e)=>s+e.delta,0)}};
}
function renderAccountBalanceChart(report,hostId="accountBalanceChart"){
 const host=$(hostId);host.replaceChildren();
 const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg"),w=Math.max(900,140+report.points.length*165),h=320,L=105,R=65,T=52,B=47;
 svg.setAttribute("viewBox","0 0 "+w+" "+h);svg.setAttribute("width",String(w));svg.setAttribute("height",String(h));host.style.overflowX="auto";svg.style.maxWidth="none";svg.setAttribute("role","img");svg.setAttribute("aria-label","กราฟยอดปิดรายวันที่มีรายการ เปรียบเทียบสองบัญชี");
 const make=(tag,attrs,text)=>{const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(text!==undefined)e.textContent=String(text);svg.append(e);return e;};
 const pts=report.points,values=pts.flatMap(p=>[p.sim,p.real]),min=Math.min(...values),max=Math.max(...values),pad=Math.max(100,Math.ceil((max-min)*.1)),lo=min-pad,hi=max+pad;
 const x=i=>L+(w-L-R)*i/Math.max(1,pts.length-1),y=v=>T+(h-T-B)*(hi-v)/(hi-lo);
 for(let i=0;i<=4;i++){const v=lo+(hi-lo)*i/4,yy=y(v);make("line",{x1:L,x2:w-R,y1:yy,y2:yy,stroke:"#d6dfd4"});make("text",{x:L-8,y:yy+4,"text-anchor":"end","font-size":11,fill:"#193a32"},fmt(v/100));}
 for(const [key,color] of [["sim","#2563eb"],["real","#ea580c"]]){
  make("polyline",{points:pts.map((p,i)=>x(i)+","+y(p[key])).join(" "),fill:"none",stroke:color,"stroke-width":2.5});
  pts.forEach((p,i)=>{const dot=make("circle",{cx:x(i),cy:y(p[key]),r:3,fill:color});const title=document.createElementNS(ns,"title");title.textContent=p.date+" "+(p.label||"ปิดวัน")+" · "+fmt(p[key]/100)+" THB";dot.append(title);const other=key==="sim"?p.real:p.sim,close=Math.abs(y(p[key])-y(other))<18;make("text",{x:x(i),y:y(p[key])-(close&&key==="real"?28:10),"text-anchor":"middle","font-size":11,fill:color,"data-balance-indicator":key},fmt(p[key]/100));});
 }
 const step=Math.max(1,Math.ceil(pts.length/6));
 pts.forEach((p,i)=>{if(i===0||i===pts.length-1||i%step===0&&i<pts.length-2)make("text",{x:x(i),y:h-18,"text-anchor":i===0?"start":i===pts.length-1?"end":"middle","font-size":10,fill:"#193a32"},p.date);});
 host.append(svg);
}
function clearAccountReport(){for(const id of ["accountReportMetrics","accountBalanceChart","accountPeriodGrid","accountMatchGrid"])$(id).replaceChildren();}
function refreshAccountReport(){
 clearAccountReport();
 try{
 const p=currentPair(loadAccounts(window.localStorage)),report=accountReport(p,{from:$("accountFrom").value,to:$("accountTo").value,grain:$("accountGrain").value,sport:$("accountSport").value,query:$("accountMatchQuery").value}),m=n=>money(n/100),c=report.cohort;
 table("accountReportMetrics",["ช่วง "+report.from+" ถึง "+report.to,"จำลอง (THB)","จริงที่บันทึก (THB)"],[["ยอดเปิดช่วง",m(report.opening.sim),m(report.opening.real)],["ผลสุทธิตามวันที่บันทึก",m(report.simPL),m(report.realPL)],["เงินเข้า/ออกและปรับยอด",m(report.simCash),m(report.realCash)],["ยอดปิดช่วง",m(report.closing.sim),m(report.closing.real)],["Match ที่ยืนยันทั้งคู่ตามตัวกรอง: "+c.matched,m(c.sim),m(c.real)],["ส่วนต่างเฉพาะ Match ที่ยืนยัน","—",c.matched?m(c.delta):"—"],["Match รอยอดจริง ณ วันสิ้นสุด",c.pending,c.pending]]);
 renderAccountBalanceChart(report);
 table("accountPeriodGrid",["ช่วง (สัปดาห์เริ่มจันทร์)","P/L จำลอง","P/L จริง","เงินสุทธิจำลอง","เงินสุทธิจริง","ยอดปิดจำลอง","ยอดปิดจริง","รายการ"],report.periods.map(p=>[p.key,m(p.simPL),m(p.realPL),m(p.simCash),m(p.realCash),m(p.sim),m(p.real),p.count]));
 table("accountMatchGrid",["วันที่แข่งขัน","กีฬา","รายการ","Match ID","คู่แข่งขัน","สกอร์","ผลจำลอง","ยอดจริง ณ วันสิ้นสุด","ส่วนต่าง","วันที่ยอดจริง"],report.matches.map(e=>[e.date,e.sport,e.competition,e.matchId,e.teams,e.score,m(e.sim),e.real===null?"รอตรวจ":m(e.real),e.delta===null?"—":m(e.delta),e.realDate||"—"]));
 $("accountReportStatus").textContent="กราฟและสรุปช่วงเวลารวมทุกกีฬาในคู่บัญชี; ตัวกรองกีฬา/ชื่อใช้เฉพาะตาราง Match และส่วนต่างที่จับคู่แล้ว • แสดง "+c.count+" Match";
 }catch(e){$("accountReportStatus").textContent=e.message;}
}


/* Internal transfers are accounting records only, always within the same ledger type. */
function transferAccounts(book,{from,to,side,date,amount,note,id}){
 validateAccounts(book);
 if(typeof id!=="string"||!id||id.length>120||from===to||!["sim","real"].includes(side)||!fixtureDateValid(date)||!validCents(amount)||amount<=0||typeof note!=="string"||!note.trim()||note.length>500)throw Error("ข้อมูลการโอนไม่ถูกต้อง");
 const source=book.pairs.find(p=>p.id===from),target=book.pairs.find(p=>p.id===to);
 if(!source||!target||source.currency!==target.currency||date<source.openDate||date<target.openDate)throw Error("บัญชีต้นทาง/ปลายทางหรือวันที่ไม่ถูกต้อง");
 if(book.pairs.some(p=>p.entries.some(e=>e.transferId===id)))throw Error("Transfer ID ซ้ำ");
 const events=accountSummary(source).timeline.filter(e=>e.date<=date),available=events.at(-1)?.[side]??source[side+"Opening"];
 if(available<amount)throw Error("ยอดคงเหลือตามวันที่บันทึกไม่เพียงพอ");
 const next={version:1,pairs:book.pairs.map(p=>{
  if(p.id!==from&&p.id!==to)return p;
  const out=p.id===from;
  return {...p,entries:[...p.entries,{id:id+(out?":out":":in"),kind:"cash",side,date,action:out?"transfer-out":"transfer-in",amount:out?-amount:amount,note:note.trim(),transferId:id,counterparty:out?to:from}]};
 })};
 return validateAccounts(next);
}
function accountTransfers(book){
 validateAccounts(book);const names=new Map(book.pairs.map(p=>[p.id,p.name]));
 return book.pairs.flatMap(p=>p.entries.filter(e=>e.kind==="cash"&&e.action==="transfer-out").map(e=>({id:e.transferId,date:e.date,side:e.side,from:names.get(p.id),to:names.get(e.counterparty),amount:-e.amount,note:e.note}))).sort((a,b)=>b.date.localeCompare(a.date)||a.id.localeCompare(b.id));
}
function refreshTransferCenter(book){
 accountSelectOptions("transferFrom",book.pairs,p=>p.name);accountSelectOptions("transferTo",book.pairs,p=>p.name);
 table("transferGrid",["Transfer ID","วันที่","ประเภทบัญชี","ต้นทาง","ปลายทาง","จำนวน THB","หมายเหตุ"],accountTransfers(book).map(t=>[t.id,t.date,t.side==="sim"?"จำลอง":"จริงที่บันทึกเอง",t.from,t.to,money(t.amount/100),t.note]));
}
function recordTransfer(){try{
 const store=window.localStorage,book=loadAccounts(store),from=$("transferFrom").value,to=$("transferTo").value,side=$("transferSide").value,date=$("transferDate").value,amount=accountCents($("transferAmount").value,true),note=$("transferNote").value.trim();
 if(!$("transferConfirm").checked)throw Error("ยืนยันว่าเป็นการบันทึกบัญชีเท่านั้น");
 const next=transferAccounts(book,{from,to,side,date,amount,note,id:crypto.randomUUID()});
 if(!window.confirm("บันทึกการโอนภายในสองฝั่งจำนวน "+fmt(amount/100)+" THB? ไม่มีการส่งเงินจริง"))return;
 // A single storage write includes both sides; refuse if another tab changed the book.
 if(JSON.stringify(loadAccounts(store))!==JSON.stringify(book))throw Error("คลังเปลี่ยนแปลง กรุณาตรวจรายการใหม่");
 saveAccounts(store,next);$("transferAmount").value="";$("transferNote").value="";$("transferConfirm").checked=false;refreshAccounts();$("transferStatus").textContent="บันทึกการโอนสองฝั่งแล้ว";accountStatus("บันทึกการโอนสองฝั่งแล้ว");
 }catch(e){$("transferStatus").textContent=e.message;accountStatus(e.message);}}


/* Consolidated accounting view. Opening balances and external flows are kept separate from transfers. */
function portfolioReport(book,asOf){
 validateAccounts(book);
 if(!fixtureDateValid(asOf))throw Error("วันที่ตรวจสอบไม่ถูกต้อง");
 const totals={sim:0,real:0,simOpening:0,realOpening:0,simExternal:0,realExternal:0,simTransfer:0,realTransfer:0,simPL:0,realPL:0,matchedSim:0,matchedReal:0,pending:0,matched:0,simNegative:0,realNegative:0};
 const rows=[],events=[],sports=new Map();
 for(const p of book.pairs){
  if(p.openDate>asOf)continue;
  const row={id:p.id,name:p.name,simName:p.simName,realName:p.realName,sim:p.simOpening,real:p.realOpening,simOpening:p.simOpening,realOpening:p.realOpening,simExternal:0,realExternal:0,simTransfer:0,realTransfer:0,simPL:0,realPL:0,matchedSim:0,matchedReal:0,pending:0,matched:0,simNegative:0,realNegative:0};
  events.push({date:p.openDate,sim:p.simOpening,real:p.realOpening});
  for(const e of p.entries){
   if(e.date>asOf)continue;
   if(e.kind==="cash"){
    const key=e.side+(e.action.startsWith("transfer-")?"Transfer":"External");row[key]+=e.amount;row[e.side]+=e.amount;
    events.push({date:e.date,sim:e.side==="sim"?e.amount:0,real:e.side==="real"?e.amount:0});
   }else{
    const sport=accountScoreSport(e.record),g=sports.get(sport)||{sport,records:0,matched:0,pending:0,simPL:0,matchedSim:0,realPL:0};
    g.records++;g.simPL+=e.sim;row.simPL+=e.sim;row.sim+=e.sim;events.push({date:e.date,sim:e.sim,real:0});
    if(e.real===null||e.realDate>asOf){row.pending++;g.pending++;}
    else{row.matched++;g.matched++;row.matchedSim+=e.sim;g.matchedSim+=e.sim;row.matchedReal+=e.real;row.realPL+=e.real;g.realPL+=e.real;row.real+=e.real;events.push({date:e.realDate,sim:0,real:e.real});}
    sports.set(sport,g);
   }
  }
  row.simNegative=row.sim<0?1:0;row.realNegative=row.real<0?1:0;
  row.delta=row.matched?row.matchedReal-row.matchedSim:null;
  for(const key of Object.keys(totals))totals[key]+=row[key];
  rows.push(row);
 }
 const days=new Map();for(const e of events){const d=days.get(e.date)||{date:e.date,sim:0,real:0};d.sim+=e.sim;d.real+=e.real;days.set(e.date,d);}
 let sim=0,real=0;const points=[...days.values()].sort((a,b)=>a.date.localeCompare(b.date)).map(d=>{sim+=d.sim;real+=d.real;return {date:d.date,sim,real};});
 if(!points.length||points.at(-1).date!==asOf)points.push({date:asOf,sim,real,label:"วันตรวจสอบ"});
 const checks={sim:totals.sim-totals.simOpening-totals.simExternal-totals.simTransfer-totals.simPL,real:totals.real-totals.realOpening-totals.realExternal-totals.realTransfer-totals.realPL,simTransfer:totals.simTransfer,realTransfer:totals.realTransfer};
 return {asOf,totals,rows,points,sports:[...sports.values()].sort((a,b)=>a.sport.localeCompare(b.sport)),checks};
}
function reconcileAccount(pair,side,asOf,statement){
 if(!["sim","real"].includes(side)||!fixtureDateValid(asOf)||asOf<pair.openDate||!validCents(statement))throw Error("ข้อมูลกระทบยอดไม่ถูกต้อง");
 const summary=accountSummary(pair),events=summary.timeline.filter(e=>e.date<=asOf),balance=events.at(-1)?.[side]??pair[side+"Opening"];
 const difference=statement-balance;
 return {asOf,side,statement,balance,difference,matched:difference===0};
}
function refreshPortfolio(){
 for(const id of ["portfolioMetrics","portfolioGrid","portfolioSportGrid","portfolioChart","portfolioChecks"])$(id).replaceChildren();
 try{
 const book=loadAccounts(window.localStorage),p=portfolioReport(book,$("portfolioAsOf").value),t=p.totals,m=n=>money(n/100);
 table("portfolioMetrics",["ภาพรวม "+p.asOf,"จำลอง (THB)","จริงที่บันทึก (THB)"],[["จำนวนบัญชี",p.rows.length,p.rows.length],["ยอดเปิดรวม",m(t.simOpening),m(t.realOpening)],["เงินเข้า/ออก/ปรับยอดภายนอก",m(t.simExternal),m(t.realExternal)],["โอนภายในสุทธิ",m(t.simTransfer),m(t.realTransfer)],["ผลสุทธิตาม Score / ยอดจริง",m(t.simPL),m(t.realPL)],["ยอดรวม",m(t.sim),m(t.real)],["ผลเฉพาะรายการที่ยืนยัน",m(t.matchedSim),m(t.matchedReal)],["ส่วนต่างจริง − จำลองเฉพาะที่ยืนยัน","—",t.matched?m(t.matchedReal-t.matchedSim):"—"],["รายการรอยอดจริง",t.pending,t.pending],["บัญชียอดติดลบ",t.simNegative,t.realNegative]]);
 table("portfolioGrid",["คู่บัญชี","จำลอง","จริง","P/L จำลอง","P/L จริง","รายการยืนยัน","รอยอดจริง","ผลต่างเฉพาะรายการยืนยัน"],p.rows.map(r=>[r.name,m(r.sim),m(r.real),m(r.simPL),m(r.realPL),r.matched,r.pending,r.delta===null?"—":m(r.delta)]));
 table("portfolioSportGrid",["กีฬา","จำนวนรายการ","ยืนยัน","รอตรวจ","ผลจำลองทั้งหมด","จำลองเฉพาะที่ยืนยัน","ยอดจริง","ส่วนต่างเฉพาะที่ยืนยัน"],p.sports.map(r=>[r.sport,r.records,r.matched,r.pending,m(r.simPL),m(r.matchedSim),m(r.realPL),r.matched?m(r.realPL-r.matchedSim):"—"]));
 table("portfolioChecks",["ตรวจสมดุล (ต้องเป็นศูนย์)","จำลอง","จริง"],[["ยอดคงเหลือ − ยอดที่ประกอบจากรายการ",m(p.checks.sim),m(p.checks.real)],["ผลรวมการโอนภายใน",m(p.checks.simTransfer),m(p.checks.realTransfer)]]);
 renderAccountBalanceChart(p,"portfolioChart");
 $("portfolioStatus").textContent="รวม "+p.rows.length+" คู่บัญชี ณ วันที่เลือก • จำนวน Match นับเป็นรายการในแต่ละคู่บัญชี อาจมี Match เดียวกันหลายคู่บัญชี";
 }catch(e){$("portfolioStatus").textContent=e.message;}
}
function clearReconcile(){$("reconcileGrid").replaceChildren();$("reconcileStatus").textContent="ยังไม่ได้ตรวจยอด";}
function runReconcile(){
 clearReconcile();
 try{
 const pair=currentPair(loadAccounts(window.localStorage)),side=$("reconcileSide").value,asOf=$("reconcileDate").value,statement=accountCents($("reconcileStatement").value),r=reconcileAccount(pair,side,asOf,statement),m=n=>money(n/100);
 table("reconcileGrid",["รายการ","THB"],[["ยอดจากหลักฐานที่กรอก",m(r.statement)],["ยอดในบัญชี ณ "+r.asOf,m(r.balance)],["ส่วนต่างหลักฐาน − บัญชี",m(r.difference)]]);
 $("reconcileStatus").textContent=r.matched?"ยอดตรงกัน (ตามหลักฐานที่กรอกเอง)":"ยอดไม่ตรง • ตรวจรายการและหลักฐาน ไม่แก้ยอดอัตโนมัติ";
 }catch(e){$("reconcileStatus").textContent=e.message;}
}


/* Score audit: model bill results are not allocated to real bills without evidence. */

/* Reconciliation summaries use matched evidence only, never impute match totals to bills. */
function ledgerEvidenceSummary(a){
 const groups=new Map(),sports=new Map(),buckets=[{label:"0–2 วัน",min:0,max:2,count:0},{label:"3–7 วัน",min:3,max:7,count:0},{label:"8–30 วัน",min:8,max:30,count:0},{label:"31+ วัน",min:31,max:Infinity,count:0}];
 for(const r of a.pending){const b=buckets.find(b=>r.age>=b.min&&r.age<=b.max);if(b)b.count++;}
 for(const r of a.matches){
 const g=sports.get(r.sport)||{sport:r.sport,count:0,pending:0,aggregate:0,itemized:0,matchedModel:0,real:0};
 g.count++;if(r.state==="pending")g.pending++;else{g[r.evidenceMode]++;g.matchedModel+=r.model;g.real+=r.real;}sports.set(r.sport,g);
 }
 for(const r of a.rows){
 const g=groups.get(r.market)||{market:r.market,active:0,paired:0,missing:0,model:0,real:0};
 if(r.net!==null){g.active++;if(r.billReal===null)g.missing++;else{g.paired++;g.model+=r.net;g.real+=r.billReal;}}groups.set(r.market,g);
 }
 return {aging:buckets,sports:[...sports.values()].map(g=>({...g,delta:g.aggregate+g.itemized?g.real-g.matchedModel:null})),markets:[...groups.values()].map(g=>({...g,delta:g.paired?g.real-g.model:null})),itemized:a.matches.filter(r=>r.evidenceMode==="itemized").length,aggregate:a.matches.filter(r=>r.evidenceMode==="aggregate").length};
}

function scoreLedgerAudit(book,{asOf,pairId="",sport="",query="",status="",market=""}){
 validateAccounts(book);
 if(!fixtureDateValid(asOf)||!["","pending","confirmed"].includes(status))throw Error("ตัวกรองไม่ถูกต้อง");
 if(pairId&&!book.pairs.some(p=>p.id===pairId))throw Error("ไม่พบคู่บัญชี");
 const rows=[],pending=[],groups=new Map(),leagues=new Map(),matches=[],q=String(query).trim().toLowerCase();
 let allModel=0,visibleModel=0,rounding=0,confirmedReal=0,matchedModel=0;
 for(const p of book.pairs){
  if(p.openDate>asOf||pairId&&p.id!==pairId)continue;
  for(const e of p.entries){
   if(e.kind!=="score"||e.date>asOf)continue;
   const r=e.record,sp=accountScoreSport(r),league=r.fixture?.competition||"ไม่ระบุ",state=e.real===null||e.realDate>asOf?"pending":"confirmed";
   if(sport&&sport!==sp||status&&status!==state||q&&![r.matchId,r.teamA,r.teamB,league,p.name].join(" ").toLowerCase().includes(q))continue;
   const review=accountScoreReview(r),active=review.bills.filter(b=>b.net!==null),rounded=active.reduce((v,b)=>v+Math.round(b.net*100),0),residual=e.sim-rounded;
   allModel+=e.sim;rounding+=residual;
   const match={pair:p.name,pairId:p.id,entryId:e.id,date:e.date,matchId:r.matchId,sport:sp,league,teams:r.teamA+" – "+r.teamB,score:review.score,state,model:e.sim,real:state==="confirmed"?e.real:null,realDate:state==="confirmed"?e.realDate:null,residual,billCount:active.length,evidenceMode:state==="pending"?"pending":e.realBills?"itemized":"aggregate"};
   matches.push(match);
   if(state==="pending")pending.push({...match,age:Math.round((Date.parse(asOf)-Date.parse(e.date))/86400000)});
   else{confirmedReal+=e.real;matchedModel+=e.sim;}
   const lk=JSON.stringify([sp,league]),lg=leagues.get(lk)||{sport:sp,league,records:0,pending:0,matched:0,model:0,matchedModel:0,real:0};
   lg.records++;lg.model+=e.sim;if(state==="pending")lg.pending++;else{lg.matched++;lg.matchedModel+=e.sim;lg.real+=e.real;}leagues.set(lk,lg);
   const itemized=new Map((state==="confirmed"?e.realBills||[]:[]).map(x=>[x.billId,x]));
   for(const b of review.bills){
    if(market&&b.market!==market)continue;
    const net=b.net===null?null:Math.round(b.net*100);
    rows.push({...match,billId:b.id,market:b.market,pick:b.pick,line:b.line,odds:b.odds,stake:b.stake,outcome:b.outcome,net,billReal:itemized.get(b.id)?.amount??null});
    const g=groups.get(b.market)||{market:b.market,active:0,skipped:0,model:0};
    if(net===null)g.skipped++;else{g.active++;g.model+=net;visibleModel+=net;}groups.set(b.market,g);
   }
  }
 }
 return {asOf,rows,matches,pending:pending.sort((a,b)=>b.age-a.age||a.matchId.localeCompare(b.matchId)),markets:[...groups.values()],leagues:[...leagues.values()],allModel,visibleModel,rounding,confirmedReal,matchedModel,matched:matches.length-pending.length,check:market?null:allModel-visibleModel-rounding};
}
function clearScoreLedgerAudit(){for(const id of ["ledgerAuditMetrics","ledgerBillGrid","ledgerPendingGrid","ledgerMarketGrid","ledgerLeagueGrid","ledgerAgingGrid","ledgerEvidenceMarketGrid","ledgerEvidenceSportGrid"])$(id).replaceChildren();$("ledgerAuditExport").disabled=true;ledgerAuditResult=null;}
let ledgerAuditResult=null;
function refreshScoreLedgerAudit(){
 clearScoreLedgerAudit();
 try{
 const book=loadAccounts(window.localStorage);accountSelectOptions("ledgerAuditPair",book.pairs,p=>p.name);
 // Empty selection means all pairs, not a missing account.
 const a=scoreLedgerAudit(book,{asOf:$("ledgerAuditDate").value,pairId:$("ledgerAuditPair").value,sport:$("ledgerAuditSport").value,query:$("ledgerAuditQuery").value,status:$("ledgerAuditState").value,market:$("ledgerAuditMarket").value}),m=n=>money(n/100);
 const marketFiltered=$("ledgerAuditMarket").value!=="",ev=ledgerEvidenceSummary(a);
 table("ledgerAgingGrid",["อายุจากวันแข่งขัน","Match รอตรวจ"],ev.aging.map(b=>[b.label,b.count]));
 table("ledgerEvidenceSportGrid",["กีฬา","Match","รอตรวจ","ยืนยันรวม","ยืนยันรายบิล","จำลองเฉพาะที่ยืนยัน","จริงที่ยืนยัน","ส่วนต่าง"],ev.sports.map(g=>[g.sport,g.count,g.pending,g.aggregate,g.itemized,g.aggregate+g.itemized?m(g.matchedModel):"—",g.aggregate+g.itemized?m(g.real):"—",g.delta===null?"—":m(g.delta)]));
 table("ledgerEvidenceMarketGrid",["Market","บิลที่คำนวณได้","มีหลักฐานทั้งสองฝั่ง","ไม่มียอดจริงรายบิล","จำลองเฉพาะคู่ที่ตรงกัน","ยอดจริงรายบิล","ส่วนต่าง"],ev.markets.map(g=>[g.market,g.active,g.paired,g.missing,g.paired?m(g.model):"—",g.paired?m(g.real):"—",g.delta===null?"—":m(g.delta)]));
 table("ledgerAuditMetrics",["ตรวจสอบ ณ "+a.asOf,"ค่า"],[["รายการ Score Real",a.matches.length],["รายการรอยอดจริง",a.pending.length],["ผลจำลองรวมระดับ Match",m(a.allModel)],["ผลจำลองรวมรายบิลที่แสดง",m(a.visibleModel)],["ผลต่างจากการปัดเศษรายบิลทั้งหมด",m(a.rounding)],["ตรวจผลรวมรายบิล + เศษเทียบ Match",a.check===null?"ไม่เทียบเมื่อกรอง Market":m(a.check)],["ยอดจริงที่ยืนยันระดับ Match",a.matched?m(a.confirmedReal):"—"],["ผลต่างจริง − จำลองเฉพาะ Match ที่ยืนยัน",a.matched?m(a.confirmedReal-a.matchedModel):"—"]]);
 table("ledgerBillGrid",["คู่บัญชี","วันแข่ง","Match ID","กีฬา","รายการ","Score","Bill ID","Market","Pick","Line","ราคาเดิม","ทุนเดิม","ผลตามแบบจำลอง","P/L จำลอง","ยอดจริงรายบิล","ส่วนต่างรายบิล","สถานะยอดจริงระดับ Match"],a.rows.map(r=>[r.pair,r.date,r.matchId,r.sport,r.league,r.score,r.billId,r.market,r.pick,r.line,r.odds,r.stake,r.outcome,r.net===null?"—":m(r.net),r.billReal===null?"—":m(r.billReal),r.billReal===null||r.net===null?"—":m(r.billReal-r.net),r.state==="pending"?"รอยอดจริง":r.evidenceMode==="itemized"?"ยืนยันรายบิล":"ยืนยันระดับ Match"]));
 table("ledgerPendingGrid",["คู่บัญชี","วันแข่ง","Match ID","คู่แข่งขัน","Score","วันตั้งแต่วันแข่ง","ผลจำลอง (ไม่ใช่ยอดค้างรับจริง)"],a.pending.map(r=>[r.pair,r.date,r.matchId,r.teams,r.score,r.age,m(r.model)]));
 table("ledgerMarketGrid",["Market","บิลที่คำนวณ","บิลไม่ใช้","P/L จำลอง"],a.markets.map(g=>[g.market,g.active,g.skipped,m(g.model)]));
 table("ledgerLeagueGrid",["กีฬา","รายการ / ลีก","Match","รอตรวจ","ยืนยัน","จำลองรวม","จริงระดับ Match","ผลต่างเฉพาะที่ยืนยัน"],a.leagues.map(g=>[g.sport,g.league,g.records,g.pending,g.matched,m(g.model),g.matched?m(g.real):"—",g.matched?m(g.real-g.matchedModel):"—"]));
 ledgerAuditResult=a;$("ledgerAuditExport").disabled=false;$("ledgerAuditStatus").textContent="ผลจาก snapshot เดิม • "+a.rows.length+" บิล • "+a.pending.length+" Match รอยอดจริง"+(marketFiltered?" • ตัวกรอง Market ใช้เฉพาะตารางบิลและสรุป Market":"")+" • ไม่แบ่งยอดจริงระดับ Match ไปยังรายบิล";
 }catch(e){$("ledgerAuditStatus").textContent=e.message;}
}
function exportScoreLedgerAudit(){
 try{
 if(!ledgerAuditResult)throw Error("แสดงรายงานก่อน");
 const a=ledgerAuditResult,q=v=>typeof v==="number"?String(v):'"'+String(v??"").replace(/^[\s]*[=+@-]/,m=>"'"+m).replaceAll('"','""')+'"';
 const rows=[["As of","Pair","Match date","Match ID","Sport","League","Score","Bill ID","Market","Pick","Line","Recorded odds","Recorded stake","Model outcome","Model net THB","Reported bill net THB","Bill difference THB","Evidence mode","Match real status"],...a.rows.map(r=>[a.asOf,r.pair,r.date,r.matchId,r.sport,r.league,r.score,r.billId,r.market,r.pick,r.line,r.odds,r.stake,r.outcome,r.net===null?"":r.net/100,r.billReal===null?"":r.billReal/100,r.billReal===null||r.net===null?"":(r.billReal-r.net)/100,r.evidenceMode,r.state]),[],["Pair","Match ID","Match model net","Reported real net","Reported real date","Rounding residual"],...a.matches.map(r=>[r.pair,r.matchId,r.model/100,r.real===null?"PENDING":r.real/100,r.realDate,r.residual/100])];
 const url=URL.createObjectURL(new Blob(["\ufeff"+rows.map(r=>r.map(q).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"})),link=el("a");link.href=url;link.download="rallybook-score-ledger-audit.csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }catch(e){$("ledgerAuditStatus").textContent=e.message;}
}

function accountToday(){return new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Bangkok",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());}
function accountStatus(s){$("accountStatus").textContent=s;}
function currentPair(book){const p=book.pairs.find(p=>p.id===$("accountSelect").value);if(!p)throw Error("เลือกคู่บัญชีก่อน");return p;}
function updatePair(book,p){saveAccounts(window.localStorage,{version:1,pairs:book.pairs.map(x=>x.id===p.id?p:x)});refreshAccounts();}
function accountSelectOptions(id,items,label){const sel=$(id),old=sel.value;sel.replaceChildren();const blank=el("option","เลือก");blank.value="";sel.append(blank);for(const item of items){const o=el("option",label(item));o.value=item.id;sel.append(o);}if(items.some(x=>x.id===old))sel.value=old;}
function refreshAccounts(){
 try{
 const book=loadAccounts(window.localStorage);
 accountSelectOptions("accountSelect",book.pairs,p=>p.name+" · "+p.currency);refreshTransferCenter(book);refreshPortfolio();clearReconcile();refreshScoreLedgerAudit();
 accountSelectOptions("accountScore",loadActualLog(window.localStorage).items,r=>r.date+" · "+r.teamA+" – "+r.teamB+" · "+r.matchId);
 accountSelectOptions("accountV4Source",loadMpReviewHistory(window.localStorage).items.filter(r=>r.template.fixture),r=>r.matchId+" · "+r.template.name);
 const p=book.pairs.find(x=>x.id===$("accountSelect").value);
 for(const id of ["accountMetrics","accountEntries","accountTimeline"])$(id).replaceChildren();
 accountSelectOptions("accountPending",p?p.entries.filter(e=>e.kind==="score"&&e.real===null):[],e=>e.record.matchId+" · "+e.date);
 accountSelectOptions("accountBillActualEntry",p?p.entries.filter(e=>e.kind==="score"):[],e=>e.record.matchId+" · "+(e.real===null?"PENDING":e.realBills?"ITEMIZED":"MATCH TOTAL"));refreshBillActualForm();
 if(!p){clearAccountReport();$("accountReportStatus").textContent="เลือกคู่บัญชี";return;}
 const a=accountSummary(p),m=n=>money(n/100);
 table("accountMetrics",["รายการ","บัญชีจำลอง: "+p.simName,"บัญชีจริงที่บันทึกเอง: "+p.realName],[["ยอดเปิด",m(p.simOpening),m(p.realOpening)],["เงินเข้า/ออกและปรับยอดสุทธิ",m(a.simCash),m(a.realCash)],["ผลตาม Score / ยอดจริงที่ยืนยัน",m(a.simPL),m(a.realPL)],["ยอดคงเหลือที่บันทึก",m(a.sim),m(a.real)],["P/L เฉพาะ Match ที่ยืนยันทั้งคู่",m(a.matchedSim),m(a.realPL)],["ส่วนต่างจริง − จำลอง (เฉพาะ Match ที่ยืนยัน)", "—",a.matched?m(a.delta):"—"],["Match รอยอดจริง",a.pending,a.pending]]);
 table("accountEntries",["วันที่","ประเภท","Match ID / รายการ","สกอร์","จำลอง","ยอดจริง","จริง − จำลอง","วันที่ยอดจริง","หลักฐาน / หมายเหตุ"],p.entries.map(e=>e.kind==="score"?[e.date,e.record.format==="period-review-v1"?"Score Real V4":"Score Real",e.record.matchId,accountScoreReview(e.record).score,m(e.sim),e.real===null?"รอยอดจริง":m(e.real),e.real===null?"—":m(e.real-e.sim),e.realDate||"—",e.reference||e.note]:[e.date,e.action+(e.transferId?" / "+e.transferId:""),e.side==="sim"?p.simName:p.realName,"—",e.side==="sim"?m(e.amount):"—",e.side==="real"?m(e.amount):"—","—","—",e.note]));
 table("accountTimeline",["วันที่","เหตุการณ์","ฝั่ง","จำนวน","ยอดจำลอง","ยอดจริงที่บันทึก"],a.timeline.map(e=>[e.date,e.kind,e.side,m(e.amount),m(e.sim),m(e.real)]));
 refreshAccountReport();
 }catch(e){accountStatus(e.message);}
}
function createAccountPair(){try{
 const book=loadAccounts(window.localStorage),value=id=>$(id).value.trim(),p={id:crypto.randomUUID(),name:value("accountName"),simName:value("accountSimName"),realName:value("accountRealName"),currency:"THB",openDate:value("accountOpenDate"),simOpening:accountCents(value("accountSimOpening"),true),realOpening:accountCents(value("accountRealOpening"),true),entries:[]};
 saveAccounts(window.localStorage,{version:1,pairs:[...book.pairs,p]});refreshAccounts();$("accountSelect").value=p.id;refreshAccounts();accountStatus("สร้างคู่บัญชีแล้ว");
 }catch(e){accountStatus(e.message);}}
function linkAccountScore(){try{
 if(!$("accountUnitConfirm").checked)throw Error("ยืนยันว่าจำนวนเงินในชุดจำลองเป็น THB ก่อน");
 const book=loadAccounts(window.localStorage),p=currentPair(book),r=loadActualLog(window.localStorage).items.find(r=>r.id===$("accountScore").value);if(!r)throw Error("เลือก Score Real ที่บันทึกแล้ว");
 updatePair(book,addScoreEntry(p,r,crypto.randomUUID()));$("accountUnitConfirm").checked=false;accountStatus("บันทึกผลจำลองแล้ว • ยอดจริงยังรอตรวจ ไม่เปลี่ยนบัญชีจริง");
 }catch(e){accountStatus(e.message);}}
function recordAccountReal(){try{
 if(!$("accountRealConfirm").checked)throw Error("ยืนยันว่าเป็นยอดสุทธิจริงจากหลักฐาน ไม่ใช่เงินรับรวมทุน");
 const book=loadAccounts(window.localStorage),p=currentPair(book),id=$("accountPending").value,n=accountCents($("accountRealAmount").value),date=$("accountRealDate").value,ref=$("accountReference").value;
 if(!window.confirm("ยืนยันยอดสุทธิจริงที่กรอก "+fmt(n/100)+" THB?"))return;
 updatePair(book,confirmRealEntry(p,id,n,date,ref));$("accountRealConfirm").checked=false;$("accountRealAmount").value="";$("accountReference").value="";accountStatus("บันทึกยอดจริงที่ยืนยันเองแล้ว");
 }catch(e){accountStatus(e.message);}}
function recordAccountCash(){try{
 const book=loadAccounts(window.localStorage),p=currentPair(book),action=$("accountCashAction").value,side=$("accountCashSide").value,amount=accountCents($("accountCashAmount").value,action!=="adjustment"),note=$("accountCashNote").value.trim();
 if(!window.confirm("บันทึกรายการเงินเข้า/ออก/ปรับยอด เฉพาะบัญชีที่เลือก?"))return;
 updatePair(book,{...p,entries:[...p.entries,{id:crypto.randomUUID(),kind:"cash",date:$("accountCashDate").value,side,action,amount:action==="withdrawal"?-amount:amount,note}]});$("accountCashAmount").value="";$("accountCashNote").value="";accountStatus("บันทึกรายการเงินแล้ว");
 }catch(e){accountStatus(e.message);}}
function exportAccount(){try{const p=currentPair(loadAccounts(window.localStorage)),a=accountSummary(p),q=v=>typeof v==="number"?String(v):'"'+String(v??"").replace(/^[\s]*[=+@-]/,m=>"'"+m).replaceAll('"','""')+'"';
 const rows=[["Pair","Currency","Opening date","Model opening","Reported real opening"],[p.name,p.currency,p.openDate,p.simOpening/100,p.realOpening/100],[],["Date","Entry ID","Kind","Side","Amount","Model balance","Reported real balance"],...a.timeline.map(e=>[e.date,e.id,e.kind,e.side,e.amount/100,e.sim/100,e.real/100]),[],["Match ID","Score","Model net","Reported real net","Actual date","Reference"],...p.entries.filter(e=>e.kind==="score").map(e=>[e.record.matchId,accountScoreReview(e.record).score,e.sim/100,e.real===null?"PENDING":e.real/100,e.realDate,e.reference]),[],["Match ID","Bill ID","Market","Period","Unit","Model net","Reported actual net","Difference","Bill reference"],...p.entries.filter(e=>e.kind==="score").flatMap(e=>accountBillComparison(e).map(b=>[e.record.matchId,b.id,b.market,b.scope,b.unit,b.model===null?"":b.model/100,b.real===null?"":b.real/100,b.delta===null?"":b.delta/100,b.reference]))];
 const url=URL.createObjectURL(new Blob(["\ufeff"+rows.map(r=>r.map(q).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"})),link=el("a");link.href=url;link.download="rallybook-paired-accounts.csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }catch(e){accountStatus(e.message);}}
function initAccounts(){
 $("accountBillChartPage").addEventListener("change",()=>refreshBillChart());
 $("accountBillActualDate").value=accountToday();$("accountBillActualEntry").addEventListener("change",refreshBillActualForm);$("accountBillActualApply").addEventListener("click",recordRealBillsUI);for(const id of ["accountBillActualDate","accountBillActualReference"])$(id).addEventListener("input",()=>{$("accountBillActualConfirm").checked=false;});
 for(const id of ["accountOpenDate","accountRealDate","accountCashDate","transferDate","portfolioAsOf","reconcileDate","ledgerAuditDate"])$(id).value=accountToday();
 $("ledgerAuditApply").addEventListener("click",refreshScoreLedgerAudit);$("ledgerAuditExport").addEventListener("click",exportScoreLedgerAudit);for(const id of ["ledgerAuditDate","ledgerAuditPair","ledgerAuditSport","ledgerAuditQuery","ledgerAuditState","ledgerAuditMarket"])$(id).addEventListener("input",()=>{clearScoreLedgerAudit();$("ledgerAuditStatus").textContent="ตัวกรองเปลี่ยน กรุณาแสดงรายงานใหม่";});$("portfolioApply").addEventListener("click",refreshPortfolio);$("reconcileRun").addEventListener("click",runReconcile);for(const id of ["reconcileSide","reconcileDate","reconcileStatement"])$(id).addEventListener("input",clearReconcile);$("accountReportApply").addEventListener("click",refreshAccountReport);$("accountReportReset").addEventListener("click",()=>{for(const id of ["accountFrom","accountTo","accountSport","accountMatchQuery"])$(id).value="";$("accountGrain").value="month";refreshAccountReport();});$("transferRecord").addEventListener("click",recordTransfer);$("accountCreate").addEventListener("click",createAccountPair);$("accountSelect").addEventListener("change",()=>{$("accountUnitConfirm").checked=false;$("accountV4Confirm").checked=false;$("accountRealConfirm").checked=false;refreshAccounts();});$("accountRefresh").addEventListener("click",refreshAccounts);$("accountLink").addEventListener("click",linkAccountScore);$("accountV4Link").addEventListener("click",linkAccountV4);$("accountRecordReal").addEventListener("click",recordAccountReal);$("accountCashAdd").addEventListener("click",recordAccountCash);$("accountExport").addEventListener("click",exportAccount);
 window.addEventListener("storage",e=>{if(e.key===accountKey||e.key===actualKey||e.key===mpReviewHistoryKey)refreshAccounts();});refreshAccounts();
}


/* Extended hypothetical score generator, separate from the original 30-row workbook format. */
const advancedMarketPicks={"1X2":["1","X","2"],DC:["1X","X2","12"],AH:["A","B"],OU:["Over","Under"],ML:["A","B"],DNB:["A","B"],BTTS:["Yes","No"],TEAM_OU:["A Over","A Under","B Over","B Under"],CORRECT_SCORE:["Exact"],ODD_EVEN:["Odd","Even"],WIN_MARGIN:["A","B"],EH:["1","X","2"]};
function scoreInt(n){if(!Number.isSafeInteger(n)||n<0||n>1000000)throw Error("คะแนนต้องเป็นจำนวนเต็ม 0–1,000,000");return n;}
function scoreFormula(expr,base){
 if(typeof expr!=="string"||expr.length>80)throw Error("สูตรคะแนนไม่ถูกต้อง");
 const s=expr.trim().toUpperCase().replace(/^=/,"").replace(/\s+/g,"");
 // Intentionally restricted to literals or X/Y followed by integer +/- offsets. No eval.
 const m=/^([XY]|\d{1,7})((?:[+-]\d{1,7}){0,8})$/.exec(s);
 if(!m)throw Error("ใช้ตัวเลข หรือ X/Y กับ + และ - เช่น X+1, Y-1");
 const start=m[1]==="X"?scoreInt(base[0]):m[1]==="Y"?scoreInt(base[1]):Number(m[1]);
 const v=(m[2].match(/[+-]\d+/g)||[]).reduce((n,t)=>n+Number(t),start);
 return scoreInt(v);
}
function advancedGenerate({base,count=30,mode="grid",step=1,spanA=5,spanB=5}){
 if(!Array.isArray(base)||base.length!==2)throw Error("คะแนนฐานไม่ถูกต้อง");base.forEach(scoreInt);
 if(!Number.isInteger(count)||count<30||count>300||!Number.isInteger(step)||step<1||step>1000||!Number.isInteger(spanA)||spanA<0||spanA>299||!Number.isInteger(spanB)||spanB<0||spanB>299||!["grid","offset","a-only","b-only"].includes(mode))throw Error("กำหนด 30–300 สถานการณ์ และช่วงเพิ่มคะแนนที่ถูกต้อง");
 const out=[],seen=new Set();
 const push=(i,j)=>{if(out.length>=count)return;const a=base[0]+i*step,b=base[1]+j*step;if(a>1000000||b>1000000)return;const key=a+":"+b;if(seen.has(key))return;seen.add(key);out.push({id:out.length+1,fa:i?"X+"+i*step:"X",fb:j?"Y+"+j*step:"Y",a,b});};
 if(mode==="a-only"||mode==="b-only"){for(let i=0;i<count;i++)push(mode==="a-only"?i:0,mode==="b-only"?i:0);}
 else if(mode==="grid"){for(let i=0;i<=spanA;i++)for(let j=0;j<=spanB;j++)push(i,j);}
 else{for(let d=0;d<=spanA+spanB&&out.length<count;d++)for(let i=0;i<=Math.min(d,spanA);i++){const j=d-i;if(j<=spanB)push(i,j);}}
 if(out.length<count)throw Error("ช่วงที่ตั้งสร้างสกอร์ได้เพียง "+out.length+" รายการ กรุณาขยายช่วง");
 return out;
}
function advancedScoreRows(inputs,base){
 if(!Array.isArray(inputs)||inputs.length<30||inputs.length>300)throw Error("กำหนด 30–300 แถว");
 return inputs.map((r,i)=>({id:i+1,fa:r.fa,fb:r.fb,a:scoreFormula(r.fa,base),b:scoreFormula(r.fb,base)}));
}
function advancedBillValid(b){
 if(!b||typeof b.id!=="string"||!b.id.trim()||b.id.length>40||!Object.hasOwn(advancedMarketPicks,b.market)||!advancedMarketPicks[b.market].includes(b.pick)||!Number.isFinite(b.odds)||b.odds<=1||b.odds>10000||!Number.isFinite(b.stake)||b.stake<=0||b.stake>1000000)throw Error("ข้อมูลราคา/รายการไม่ถูกต้อง");
 if(["AH","OU","TEAM_OU"].includes(b.market)&&(!Number.isFinite(b.line)||Math.abs(b.line)>1000000||Math.abs(b.line*4-Math.round(b.line*4))>1e-8||b.market!=="AH"&&b.line<0))throw Error("Line ต้องเพิ่มทีละ 0.25; O/U ไม่ติดลบ");
 if(b.market==="EH"&&(!Number.isSafeInteger(b.line)||Math.abs(b.line)>1000000))throw Error("European Handicap ใช้ Line จำนวนเต็มของฝ่าย A");
 if(b.market==="CORRECT_SCORE"){scoreInt(b.targetA);scoreInt(b.targetB);}
 if(b.market==="WIN_MARGIN"&&(!Number.isSafeInteger(b.line)||b.line<1||b.line>1000000))throw Error("Win Margin ใช้ผลต่างอย่างน้อย N จำนวนเต็มบวก");
 return b;
}
function advancedSettle(b,a,c){
 advancedBillValid(b);scoreInt(a);scoreInt(c);
 const {market:m,pick:p,line:l,odds:o,stake:t}=b;
 if(["1X2","DC","AH","OU"].includes(m))return settle(m,p,["AH","OU"].includes(m)?l:0,a,c,o,t);
 if(m==="TEAM_OU")return settle("OU",p.endsWith("Over")?"Over":"Under",l,p.startsWith("A")?a:c,0,o,t);
 if(m==="DNB")return settle("AH",p,0,a,c,o,t);
 if(m==="EH"){const diff=a-c+l,win=p===(diff>0?"1":diff<0?"2":"X");return {net:win?t*(o-1):-t,outcome:win?"WIN":"LOSS"};}
 // Two-way ML is only supported with an explicit no-draw score: a draw is unresolved, not a loss.
 if(m==="ML"&&a===c)return {net:null,outcome:"UNRESOLVED DRAW"};
 let win=false;
 if(m==="ML")win=p==="A"?a>c:c>a;
 if(m==="BTTS")win=(a>0&&c>0)===(p==="Yes");
 if(m==="CORRECT_SCORE")win=a===b.targetA&&c===b.targetB;
 if(m==="ODD_EVEN")win=(a+c)%2===(p==="Odd"?1:0);
 if(m==="WIN_MARGIN")win=(p==="A"?a-c:c-a)>=l;
 return {net:win?t*(o-1):-t,outcome:win?"WIN":"LOSS"};
}
function advancedCalculate(rows,bills){
 if(!Array.isArray(rows)||rows.length<30||rows.length>300||!Array.isArray(bills)||!bills.length||bills.length>40||new Set(bills.map(b=>b.id)).size!==bills.length)throw Error("ต้องมี 30–300 สกอร์ และ 1–40 รายการ ID ไม่ซ้ำ");
 bills.forEach(advancedBillValid);
 return rows.map(r=>{const values=bills.map(b=>advancedSettle(b,r.a,r.b)),unresolved=values.some(v=>v.net===null);return {...r,values,net:unresolved?null:values.reduce((n,v)=>n+v.net,0)};});
}
let advRows=[],advBills=[],advResults=null;
function advNum(id){const v=$(id).value.trim();return v===""?NaN:Number(v);}
function advBase(){return [scoreInt(advNum("advBaseA")),scoreInt(advNum("advBaseB"))];}
function advStatus(s){$("advStatus").textContent=s;}
function advInput(value,change,type="text"){const e=el("input");e.type=type;e.value=value??"";if(type==="number")e.step="any";e.addEventListener("input",()=>{change(e.value);advRecalculate();});return e;}
function advSelect(options,value,change){const e=el("select");options.forEach(v=>{const o=el("option",v);o.value=v;e.append(o);});e.value=value;e.addEventListener("change",()=>change(e.value));return e;}
function advNumber(v){return v.trim()===""?NaN:Number(v);}
function advRenderScores(){
 table("advScoreGrid",["No.","สูตร / คะแนน A","สูตร / คะแนน B"],advRows.map((r,i)=>[i+1,advInput(r.fa,v=>r.fa=v),advInput(r.fb,v=>r.fb=v)]));
}
function advRenderBills(){
 table("advBillGrid",["ID","Market","Pick","Line / Margin","Exact A","Exact B","ราคา (decimal)","ทุนสมมติ","ลบ"],advBills.map((b,i)=>{
 const del=el("button","ลบ");del.disabled=advBills.length===1;del.addEventListener("click",()=>{advBills.splice(i,1);advRenderBills();advRecalculate();});
 return [advInput(b.id,v=>b.id=v),advSelect(Object.keys(advancedMarketPicks),b.market,v=>{b.market=v;b.pick=advancedMarketPicks[v][0];if(v==="WIN_MARGIN"&&(!Number.isInteger(b.line)||b.line<1))b.line=1;if(v==="EH"&&!Number.isInteger(b.line))b.line=0;advRenderBills();advRecalculate();}),advSelect(advancedMarketPicks[b.market],b.pick,v=>{b.pick=v;advRecalculate();}),...["line","targetA","targetB","odds","stake"].map(k=>{const e=advInput(b[k],v=>b[k]=advNumber(v),"number");e.disabled=k==="line"?!["AH","OU","TEAM_OU","WIN_MARGIN","EH"].includes(b.market):["targetA","targetB"].includes(k)&&b.market!=="CORRECT_SCORE";return e;}),del];
 }));
}
function advRecalculate(){
 advResults=null;$("advExport").disabled=true;for(const id of ["advMetrics","advResultGrid","advDetailGrid"])$(id).replaceChildren();
 try{
 const rows=advancedScoreRows(advRows,advBase()),result=advancedCalculate(rows,advBills),unique=new Set(rows.map(r=>r.a+":"+r.b)).size;
 const nets=result.filter(r=>r.net!==null),selected=Number($("advDetailScenario").value)||1;
 table("advMetrics",["รายการ","ค่า"],[["Scenario",rows.length],["สกอร์ไม่ซ้ำ",unique],["รายการราคา",advBills.length],["ผลคำนวณครบ",nets.length],["มีผลไม่สามารถสรุป",result.length-nets.length]]);
 table("advResultGrid",["No.","Score A:B",...advBills.map(b=>b.id),"Net P/L"],result.map(r=>[r.id,r.a+":"+r.b,...r.values.map(v=>v.net===null?v.outcome:money(v.net)),money(r.net)]));
 const detail=result.find(r=>r.id===selected)||result[0];$("advDetailScenario").max=rows.length;
 table("advDetailGrid",["Scenario","Score","ID","Market","Pick","Line","Odds","Stake","Outcome","P/L"],advBills.map((b,i)=>[detail.id,detail.a+":"+detail.b,b.id,b.market,b.pick,["AH","OU","TEAM_OU","WIN_MARGIN","EH"].includes(b.market)?b.line:b.market==="CORRECT_SCORE"?b.targetA+":"+b.targetB:"—",b.odds,b.stake,detail.values[i].outcome,money(detail.values[i].net)]));
 advResults=result;$("advExport").disabled=false;advStatus("คำนวณแล้ว "+rows.length+" สถานการณ์ × "+advBills.length+" รายการ • "+(unique<rows.length?"พบสกอร์ซ้ำ "+(rows.length-unique)+" แถว (คงไว้ตามที่ตั้ง) • ":"")+"คะแนนเป็นสมมติฐาน ไม่ได้ตรวจความเป็นไปได้ตามกติกากีฬา และไม่ใช่ความน่าจะเป็น");
 }catch(e){advStatus(e.message);}
}
function advGenerateUI(){
 try{
 const mode=$("advMode").value,count=advNum("advCount"),base=advBase();
 if(mode==="manual"){
  if(!Number.isInteger(count)||count<30||count>300)throw Error("เลือก 30–300 แถว");
  if(advRows.length>count&&!window.confirm("ลดจำนวนแถวและลบแถวท้าย?"))return;
  advRows=Array.from({length:count},(_,i)=>advRows[i]||{fa:"X",fb:"Y"});
 }else{
  const next=advancedGenerate({base,count,mode,step:advNum("advStep"),spanA:advNum("advSpanA"),spanB:advNum("advSpanB")});
  if(advRows.length&&!window.confirm("แทนสกอร์ที่แก้ไขในตารางด้วยชุด Auto ใหม่?"))return;
  advRows=next;
 }
 advRenderScores();advRecalculate();
 }catch(e){advStatus(e.message);}
}
function advExport(){
 if(!advResults)return;
 const q=v=>typeof v==="number"?String(v):'"'+String(v??"").replace(/^[\s]*[=+@-]/,m=>"'"+m).replaceAll('"','""')+'"';
 const rows=[["Scenario","Formula A","Formula B","Score A","Score B","ID","Market","Pick","Line","Target A","Target B","Odds","Stake","Outcome","Model net"],...advResults.flatMap(r=>advBills.map((b,i)=>[r.id,r.fa,r.fb,r.a,r.b,b.id,b.market,b.pick,b.line,b.targetA,b.targetB,b.odds,b.stake,r.values[i].outcome,r.values[i].net]))];
 const url=URL.createObjectURL(new Blob(["\ufeff"+rows.map(r=>r.map(q).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"})),link=el("a");link.href=url;link.download="rallybook-advanced-score-scenarios.csv";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function initAdvanced(){
 advRows=advancedGenerate({base:[0,0],count:30});advBills=defaultBets.map((b,i)=>({id:"B"+(i+1),market:b[0],pick:b[1],line:b[2],odds:b[3],stake:b[4],targetA:0,targetB:0}));
 $("advGenerate").addEventListener("click",advGenerateUI);
 $("advAddBill").addEventListener("click",()=>{if(advBills.length>=40){advStatus("สูงสุด 40 รายการ");return;}let i=1;while(advBills.some(b=>b.id==="B"+i))i++;advBills.push({id:"B"+i,market:"1X2",pick:"1",line:0,targetA:0,targetB:0,odds:2,stake:100});advRenderBills();advRecalculate();});
 for(const id of ["advBaseA","advBaseB","advDetailScenario"])$(id).addEventListener("input",advRecalculate);
 $("advExport").addEventListener("click",advExport);advRenderScores();advRenderBills();advRecalculate();
}


/* Independent multi-period hypothetical lab. Periods are increments, never cumulative scores. */
const periodProfiles={Football:{labels:["H1","H2"],metrics:["Points"]},Basketball:{labels:["Q1","Q2","Q3","Q4"],metrics:["Points"]},Tennis:{labels:["S1","S2","S3","S4","S5"],metrics:["Units won","Points"]},Volleyball:{labels:["S1","S2","S3","S4","S5"],metrics:["Units won","Points"]},Badminton:{labels:["G1","G2","G3"],metrics:["Units won","Points"]}};
function periodConfig(sport,count,metric){
 const p=periodProfiles[sport];if(!p||!Number.isInteger(count)||count<1||count>p.labels.length||!p.metrics.includes(metric))throw Error("กีฬา / จำนวนช่วง / หน่วยคะแนนไม่ถูกต้อง");
 return {sport,count,metric,labels:p.labels.slice(0,count)};
}
function periodScopes(c){return ["TOTAL",...c.labels,...(c.sport==="Basketball"&&c.count===4?["H1","H2"]:[]),...(c.sport==="Football"&&c.count===2?["HT/FT"]:[])];}
function periodScore(row,bases,c,scope){
 if(!Array.isArray(row)||row.length!==c.count*2||!Array.isArray(bases)||bases.length!==c.count*2)throw Error("คะแนนรายช่วงไม่ครบ");
 const scores=Array.from({length:c.count},(_,i)=>[scoreFormula(row[2*i],bases.slice(2*i,2*i+2)),scoreFormula(row[2*i+1],bases.slice(2*i,2*i+2))]);
 let chosen=scores;
 if(scope!=="TOTAL"){
  if(c.sport==="Basketball"&&["H1","H2"].includes(scope)&&c.count===4)chosen=scores.slice(scope==="H1"?0:2,scope==="H1"?2:4);
  else{const i=c.labels.indexOf(scope);if(i<0)throw Error("ช่วงการแข่งขันไม่ถูกต้อง");chosen=[scores[i]];}
 }
 // Individual sets/games always use their entered score; aggregate units count period winners.
 const units=c.metric==="Units won"&&scope==="TOTAL";
 return chosen.reduce(([a,b],[x,y])=>[a+(units?Number(x>y):x),b+(units?Number(y>x):y)],[0,0]);
}
function periodGenerate(c,bases,count,phase,step=1,mode="offset",spanA=9,spanB=9){
 if(!Number.isInteger(phase)||phase<0||phase>=c.count||!Array.isArray(bases)||bases.length!==c.count*2)throw Error("เลือกช่วงที่จะเปลี่ยนคะแนน");
 bases.forEach(scoreInt);
 return advancedGenerate({base:bases.slice(phase*2,phase*2+2),count,mode,step,spanA,spanB}).map(r=>Array.from({length:c.count*2},(_,i)=>i===phase*2?r.fa:i===phase*2+1?r.fb:i%2?"Y":"X"));
}
const periodHTFT=["1/1","1/X","1/2","X/1","X/X","X/2","2/1","2/X","2/2"];
const periodOutcome=(a,b)=>a>b?"1":a<b?"2":"X";

/* Frozen manual in-play observation. Completed phases cannot be changed. */
function liveSnapshot(c,input){
 c=periodConfig(c.sport,c.count,c.metric);
 if(!input||!Number.isInteger(input.phase)||input.phase<0||input.phase>=c.count||!Array.isArray(input.scores)||input.scores.length!==2*c.count||typeof input.clock!=="string"||!input.clock.trim()||input.clock.length>80||typeof input.observedAt!=="string"||!Number.isFinite(Date.parse(input.observedAt)))throw Error("กรอกช่วงแข่งขัน เวลา และคะแนนที่สังเกตให้ครบ");
 const scores=input.scores.map(scoreInt);
 if(scores.slice(2*(input.phase+1)).some(x=>x!==0))throw Error("ช่วงที่ยังไม่เริ่มต้องเป็น 0:0");
 return {sport:c.sport,count:c.count,metric:c.metric,phase:input.phase,scores,clock:input.clock.trim(),observedAt:new Date(input.observedAt).toISOString(),source:"manual"};
}
function liveScenarioCheck(c,base,rows,observation){
 const snap=liveSnapshot(c,observation);
 if(snap.scores.some((n,i)=>n!==base[i]))throw Error("คะแนนฐานต้องตรงกับ Snapshot ที่ยืนยัน");
 for(const row of rows){
  if(!Array.isArray(row)||row.length!==2*c.count)throw Error("คะแนนรายช่วงไม่ครบ");
  for(let j=0;j<row.length;j++){
   const v=scoreFormula(row[j],base.slice(2*Math.floor(j/2),2*Math.floor(j/2)+2)),phase=Math.floor(j/2);
   if(phase<snap.phase&&v!==base[j])throw Error("ห้ามเปลี่ยนคะแนนช่วงที่จบแล้ว");
   if(phase===snap.phase&&v<base[j])throw Error("คะแนนจำลองต่ำกว่าคะแนน ณ เวลาบันทึก");
  }
 }
 return snap;
}
function liveScopeIndexes(c,scope){
 if(scope==="TOTAL")return Array.from({length:c.count},(_,i)=>i);
 if(c.sport==="Basketball"&&c.count===4&&["H1","H2"].includes(scope))return scope==="H1"?[0,1]:[2,3];
 const i=c.labels.indexOf(scope);if(i<0)throw Error("ช่วงนี้ไม่รองรับการคำนวณส่วนที่เหลือ");return [i];
}
function liveAppliedScore(c,row,bases,bill,snap){
 const basis=bill.basis||"FULL";
 if(!["FULL","REMAINING"].includes(basis))throw Error("เลือกฐานคำนวณ FULL หรือ REMAINING");
 if(basis==="FULL")return periodScore(row,bases,c,bill.scope);
 if(!snap)throw Error("REMAINING ต้องมี Snapshot");
 if(c.metric==="Units won"&&bill.scope==="TOTAL")throw Error("ผลรวมจำนวนเซต/เกมที่เหลือยังไม่รองรับ");
 if(bill.market==="HTFT")throw Error("HT/FT ไม่รองรับ REMAINING");
 const indexes=liveScopeIndexes(c,bill.scope);
 if(indexes.every(i=>i<snap.phase))throw Error("ช่วงที่เลือกจบแล้ว ไม่สามารถจำลองส่วนที่เหลือ");
 return indexes.reduce(([a,b],i)=>[a+scoreFormula(row[i*2],bases.slice(i*2,i*2+2))-snap.scores[i*2],b+scoreFormula(row[i*2+1],bases.slice(i*2,i*2+2))-snap.scores[i*2+1]],[0,0]);
}
function modelReturn(net,stake){return net===null?null:stake+net;}
let mpObservation=null;
function mpSnapshotUI(){
 try{
 const phase=advNum("mpLivePhase"),clock=$("mpLiveClock").value,scores=mpBases.slice();
 const snap=liveSnapshot(mpConfig,{phase,scores,clock,observedAt:new Date().toISOString()});
 if(!window.confirm("ใช้คะแนนฐานรายช่วงที่กรอกเป็น Snapshot และสร้างชุดสมมติฐานใหม่?"))return;
 const rows=periodGenerate(mpConfig,snap.scores,30,phase);
 mpHistory=[snap];mpObservation=snap;mpBases=snap.scores.slice();mpRows=rows;$("mpCount").value=30;
 mpRender();$("mpPhase").value=String(phase);
 }catch(e){mpStatus(e.message);}
}
function mpClearSnapshot(){
 if(!mpObservation)return;
 if(!window.confirm("ยกเลิก Snapshot? ชุดคะแนนฐานจะคงเดิม และรายการ REMAINING จะกลับเป็น FULL"))return;
 mpObservation=null;mpHistory=[];mpBills.forEach(b=>{b.basis="FULL";b.entry=null;});mpRender();
}
function mpRenderObservation(){
 const select=$("mpLivePhase"),old=select.value;select.replaceChildren();
 mpConfig.labels.forEach((l,i)=>{const o=el("option",l);o.value=i;select.append(o);});
 if(mpObservation){select.value=String(mpObservation.phase);$("mpLiveClock").value=mpObservation.clock;}
 else if([...select.options].some(o=>o.value===old))select.value=old;
 select.disabled=!!mpObservation;$("mpLiveClock").disabled=!!mpObservation;$("mpLiveApply").disabled=!!mpObservation;$("mpLiveClear").disabled=!mpObservation;
 $("mpLiveStatus").textContent=mpObservation?"Snapshot manual · "+mpConfig.labels[mpObservation.phase]+" · "+mpObservation.clock+" · "+mpObservation.observedAt+" · "+mpConfig.labels.map((l,i)=>l+" "+mpObservation.scores.slice(2*i,2*i+2).join(":")).join(" / "):"ยังไม่มี Snapshot — กรอกคะแนนฐานแต่ละช่วงก่อน";
}


/* A later observation must preserve completed scores and never reduce an observed score. */
function advanceObservation(c,previous,input){
 const old=liveSnapshot(c,previous),next=liveSnapshot(c,input);
 if(next.phase<old.phase||Date.parse(next.observedAt)<=Date.parse(old.observedAt))throw Error("Snapshot ใหม่ต้องอยู่ในช่วงเดิมหรือถัดไป และมีเวลาบันทึกใหม่กว่า");
 for(let i=0;i<old.scores.length;i++){
  const phase=Math.floor(i/2);
  if(phase<old.phase&&next.scores[i]!==old.scores[i])throw Error("ห้ามแก้คะแนนช่วงที่จบแล้ว");
  if(phase===old.phase&&next.scores[i]<old.scores[i])throw Error("คะแนนใหม่ต่ำกว่าคะแนนที่บันทึกไว้");
 }
 return next;
}
function billObservation(c,bill,latest){
 if(!bill.entry)return latest;
 if(!latest)throw Error("รายการมี Snapshot แต่ชุดปัจจุบันไม่มี Snapshot");
 const entry=liveSnapshot(c,bill.entry);
 if(JSON.stringify(entry)===JSON.stringify(latest))return entry;
 advanceObservation(c,entry,latest);
 return entry;
}
let mpHistory=[],mpAdvanceScores=[];
function mpRenderAdvance(){
 const select=$("mpNextPhase"),old=select.value;select.replaceChildren();
 if(!mpObservation){$("mpAdvanceGrid").replaceChildren();$("mpHistoryGrid").replaceChildren();$("mpAdvance").disabled=true;select.disabled=true;$("mpNextClock").disabled=true;return;}
 mpConfig.labels.forEach((l,i)=>{if(i<mpObservation.phase)return;const o=el("option",l);o.value=i;select.append(o);});
 if([...select.options].some(o=>o.value===old))select.value=old;
 select.disabled=false;$("mpNextClock").disabled=false;$("mpAdvance").disabled=mpHistory.length>=20;
 mpAdvanceScores=mpObservation.scores.slice();
 table("mpAdvanceGrid",["ช่วง","คะแนน A ล่าสุด","คะแนน B ล่าสุด"],mpConfig.labels.map((l,i)=>[l,...[0,1].map(side=>{
  const e=el("input");e.type="number";e.min=0;e.step=1;e.value=mpAdvanceScores[2*i+side];e.disabled=i<mpObservation.phase;
  e.addEventListener("input",()=>mpAdvanceScores[2*i+side]=advNumber(e.value));return e;
 })]));
 table("mpHistoryGrid",["Snapshot","ช่วง","เวลาแข่งขัน","เวลาบันทึก UTC","คะแนนรายช่วง"],mpHistory.map((o,i)=>[i+1,mpConfig.labels[o.phase],o.clock,o.observedAt,mpConfig.labels.map((l,j)=>l+" "+o.scores.slice(j*2,j*2+2).join(":")).join(" / ")]));
}
function mpAdvanceUI(){
 try{
 if(!mpObservation||mpHistory.length>=20)throw Error("ต้องมี Snapshot และไม่เกิน 20 รายการ");
 const next=advanceObservation(mpConfig,mpObservation,{phase:advNum("mpNextPhase"),clock:$("mpNextClock").value,scores:mpAdvanceScores,observedAt:new Date().toISOString()});
 const rows=periodGenerate(mpConfig,next.scores,mpRows.length,next.phase,1,"offset",19,19);
 if(!window.confirm("เพิ่ม Snapshot และสร้างชุดคะแนนจากฐานใหม่? รายการเดิมยังอ้างอิง Snapshot เดิม"))return;
 mpBills.forEach(b=>{if(!b.entry)b.entry=cloneData(mpObservation);});
 mpHistory.push(next);mpObservation=next;mpBases=next.scores.slice();mpRows=rows;$("mpNextClock").value="";mpRender();$("mpPhase").value=String(next.phase);
 }catch(e){mpStatus(e.message);}
}
function mpEntrySelect(b){
 const opts=["CURRENT",...mpHistory.map((_,i)=>String(i+1))];
 const index=b.entry?mpHistory.findIndex(o=>JSON.stringify(o)===JSON.stringify(b.entry)):-1;
 const e=advSelect(opts,index<0?"CURRENT":String(index+1),v=>{b.entry=v==="CURRENT"?null:cloneData(mpHistory[Number(v)-1]);mpRecalculate();});
 e.disabled=!mpObservation;return e;
}


/* Explicit per-item aggregate unit; legacy templates continue to use their original metric. */
function periodItemUnits(c,b){
 const unit=b.unit||"DEFAULT";
 if(!["DEFAULT","RAW","COMPLETED_UNITS"].includes(unit))throw Error("หน่วยรายการไม่ถูกต้อง");
 if(unit!=="DEFAULT"&&(!["Tennis","Volleyball","Badminton"].includes(c.sport)||b.scope!=="TOTAL"||(b.basis||"FULL")!=="FULL"))throw Error("หน่วยแยกรายการใช้เฉพาะ TOTAL แบบ FULL ของกีฬาเซต/เกม");
 return unit;
}
function explicitPeriodScore(c,phases,unit,rules){
 const audit=periodRulesAudit(c,phases,rules);
 if(audit.status!=="COMPLETE")return {score:null,reason:"UNRESOLVED "+audit.status};
 if(unit==="COMPLETED_UNITS")return {score:audit.units.split(":").map(Number)};
 return {score:phases.reduce(([a,b],p)=>{const [x,y]=p.split(":").map(Number);return [a+x,b+y];},[0,0])};
}
function mpUnitSelect(b){
 const available=["Tennis","Volleyball","Badminton"].includes(mpConfig.sport)&&b.scope==="TOTAL"&&(b.basis||"FULL")==="FULL";
 const e=advSelect(available?["DEFAULT","RAW","COMPLETED_UNITS"]:["DEFAULT"],b.unit||"DEFAULT",v=>{b.unit=v;mpRecalculate();});
 e.disabled=!available;return e;
}

function periodCalculate(c,bases,rows,bills,observation=null,rules={}){
 c=periodConfig(c.sport,c.count,c.metric);
 if(!Array.isArray(rows)||rows.length<30||rows.length>300||!Array.isArray(bills)||bills.length<1||bills.length>40||new Set(bills.map(b=>b.id)).size!==bills.length)throw Error("ต้องมี 30–300 สกอร์และ 1–40 รายการ ID ไม่ซ้ำ");
 const snap=observation?liveScenarioCheck(c,bases,rows,observation):null;
 const entries=bills.map(b=>billObservation(c,b,snap)),units=bills.map(b=>periodItemUnits(c,b));rules=periodRuleOptions(rules);
 for(const b of bills){
  if(!["FULL","REMAINING"].includes(b.basis||"FULL"))throw Error("ฐานคำนวณไม่ถูกต้อง");
  if(b.basis==="REMAINING"&&(!snap||b.market==="HTFT"))throw Error("REMAINING ต้องมี Snapshot และไม่ใช่ HT/FT");
  if(!periodScopes(c).includes(b.scope))throw Error("ช่วงของรายการไม่ตรงกับกีฬา");
  if(b.market==="HTFT"){
   if(b.scope!=="HT/FT"||!periodHTFT.includes(b.pick))throw Error("HT/FT ใช้ฟุตบอล 2 ครึ่งเท่านั้น");
   advancedBillValid({...b,market:"1X2",pick:"1"});
  }else{if(b.scope==="HT/FT")throw Error("เลือก Market HTFT สำหรับช่วง HT/FT");advancedBillValid(b);}
 }
 return rows.map((row,i)=>{
  const total=periodScore(row,bases,c,"TOTAL"),phases=c.labels.map(label=>periodScore(row,bases,c,label).join(":"));
  const values=bills.map((b,index)=>{
   if(b.market==="HTFT"){
    const half=periodScore(row,bases,c,"H1"),actual=periodOutcome(...half)+"/"+periodOutcome(...total),win=actual===b.pick;
    return {score:half.join(":")+" / "+total.join(":"),net:win?b.stake*(b.odds-1):-b.stake,gross:win?b.stake*b.odds:0,outcome:win?"WIN":"LOSS"};
   }
   const applied=units[index]==="DEFAULT"?{score:liveAppliedScore(c,row,bases,b,entries[index])}:explicitPeriodScore(c,phases,units[index],rules);
   if(!applied.score)return {score:"—",net:null,gross:null,outcome:applied.reason};
   const score=applied.score,v=advancedSettle(b,...score);
   return {...v,score:score.join(":"),gross:modelReturn(v.net,b.stake)};
  });
  return {id:i+1,total:total.join(":"),phases,values,net:values.some(v=>v.net===null)?null:values.reduce((n,v)=>n+v.net,0)};
 });
}
let mpConfig=periodConfig("Football",2,"Points"),mpBases=[0,0,0,0],mpRows=[],mpBills=[],mpResults=null;
function mpStatus(t){$("mpStatus").textContent=t;}
function mpRender(){
 const c=mpConfig;
 table("mpBaseGrid",["ช่วง","X (A)","Y (B)"],c.labels.map((label,i)=>[label,...[0,1].map(side=>Object.assign(mpInput(mpBases[i*2+side],v=>mpBases[i*2+side]=advNumber(v),"number"),{disabled:!!mpObservation}))]));
 const phase=$("mpPhase");phase.replaceChildren();c.labels.forEach((label,i)=>{const o=el("option",label);o.value=i;phase.append(o);});
 mpShowBinding();mpRenderObservation();mpRenderAdvance();mpRenderRows();mpRenderBills();mpRecalculate();
}
function mpInput(value,change,type="text"){const e=el("input");e.type=type;e.value=value??"";if(type==="number")e.step="any";e.addEventListener("input",()=>{change(e.value);mpRecalculate();});return e;}
function mpRenderRows(){table("mpScoreGrid",["No.",...mpConfig.labels.flatMap(l=>[l+" A",l+" B"])],mpRows.map((r,i)=>[i+1,...r.map((v,j)=>Object.assign(mpInput(v,x=>r[j]=x),{disabled:!!mpObservation&&Math.floor(j/2)<mpObservation.phase}))]));}
function mpRenderBills(){
 const markets=[...Object.keys(advancedMarketPicks),...(periodScopes(mpConfig).includes("HT/FT")?["HTFT"]:[])];
 table("mpBillGrid",["ID","ช่วง","Market","Pick","Line","Exact A","Exact B","Odds","ทุนสมมติ","ฐานคำนวณ","หน่วยรายการ","Snapshot","ลบ"],mpBills.map((b,i)=>{
 const del=el("button","ลบ");del.disabled=mpBills.length===1;del.addEventListener("click",()=>{mpBills.splice(i,1);mpRenderBills();mpRecalculate();});
 return [mpInput(b.id,v=>b.id=v),advSelect(periodScopes(mpConfig),b.scope,v=>{b.scope=v;if(v!=="TOTAL")b.unit="DEFAULT";if(v==="HT/FT"){b.market="HTFT";b.pick=periodHTFT[0];}else if(b.market==="HTFT"){b.market="1X2";b.pick="1";}mpRenderBills();mpRecalculate();}),advSelect(markets,b.market,v=>{b.market=v;b.pick=v==="HTFT"?periodHTFT[0]:advancedMarketPicks[v][0];if(v==="HTFT"){b.scope="HT/FT";b.unit="DEFAULT";}else if(b.scope==="HT/FT")b.scope="TOTAL";if(v==="WIN_MARGIN"&&(!Number.isInteger(b.line)||b.line<1))b.line=1;if(v==="EH"&&!Number.isInteger(b.line))b.line=0;mpRenderBills();mpRecalculate();}),advSelect(b.market==="HTFT"?periodHTFT:advancedMarketPicks[b.market],b.pick,v=>{b.pick=v;mpRecalculate();}),...["line","targetA","targetB","odds","stake"].map(k=>{const e=mpInput(b[k],v=>b[k]=advNumber(v),"number");e.disabled=k==="line"?!["AH","OU","TEAM_OU","WIN_MARGIN","EH"].includes(b.market):["targetA","targetB"].includes(k)&&b.market!=="CORRECT_SCORE";return e;}),advSelect(mpObservation?["FULL","REMAINING"]:["FULL"],b.basis||"FULL",v=>{b.basis=v;if(v==="REMAINING")b.unit="DEFAULT";mpRenderBills();mpRecalculate();}),mpUnitSelect(b),mpEntrySelect(b),del];
 }));
}
function mpRecalculate(){
 mpResults=null;clearMpCharts();$("mpExport").disabled=true;for(const id of ["mpResultGrid","mpDetailGrid","mpRuleSummary","mpRuleGrid"])$(id).replaceChildren();$("mpFilterStatus").textContent="";
 try{
 const rows=periodCalculate(mpConfig,mpBases,mpRows,mpBills,mpObservation,mpRuleOptions());
 mpResults=rows;mpRuleReport();$("mpExport").disabled=false;mpStatus("คำนวณ "+rows.length+" สถานการณ์ × "+mpBills.length+" รายการ • "+mpConfig.sport+" • "+mpConfig.metric+" • ข้อมูลสมมติเท่านั้น");
 }catch(e){mpStatus(e.message);}
}
function mpDisplayResults(rows){
 $("mpDetail").max=mpResults.length;
 const detail=rows.find(r=>r.id===Number($("mpDetail").value))||rows[0];
 table("mpResultGrid",["No.",...mpConfig.labels,"TOTAL ("+mpConfig.metric+")","Rule audit",...mpBills.map(b=>b.id),"Net P/L"],rows.map(r=>[r.id,...r.phases,r.total,r.audit.status,...r.values.map(v=>v.net===null?v.outcome:money(v.net)),money(r.net)]));
 if(!detail){$("mpDetailGrid").replaceChildren();return;}
 $("mpDetail").value=detail.id;
 table("mpDetailGrid",["รายการ","ช่วง","Market","Pick","ฐานคำนวณ","หน่วยรายการ","เวลา Snapshot","คะแนนที่ใช้","ทุนสมมติ","ผล","P/L","เงินรับรวมทุน"],mpBills.map((b,i)=>[b.id,b.scope,b.market,b.pick,b.basis||"FULL",b.unit||"DEFAULT",(b.entry||mpObservation)?.clock||"—",detail.values[i].score,fmt(b.stake),detail.values[i].outcome,money(detail.values[i].net),money(detail.values[i].gross)]));
}
function mpNewBill(id){return {id,scope:"TOTAL",market:"1X2",pick:"1",line:0,targetA:0,targetB:0,odds:2,stake:100};}
function mpSetProfile(){
 try{
 const c=periodConfig($("mpSport").value,advNum("mpCountPeriods"),$("mpMetric").value);
 if(!window.confirm("เปลี่ยนกีฬา/ช่วงและแทนที่ชุด Multi-Period ปัจจุบัน?"))return;
 mpFixture=null;mpObservation=null;mpHistory=[];$("mpRuleFilter").value="ALL";mpConfig=c;mpResetFixtureSearch();mpBases=Array(c.count*2).fill(0);mpRows=periodGenerate(c,mpBases,30,c.count-1);mpBills=[mpNewBill("P1")];$("mpCount").value=30;mpRender();
 }catch(e){mpStatus(e.message);}
}
function mpGenerateUI(){
 try{
 const count=advNum("mpCount"),mode=$("mpMode").value;
 if(!Number.isInteger(count)||count<30||count>300)throw Error("เลือก 30–300 สถานการณ์");
 if(mode==="manual"){if(mpRows.length>count&&!window.confirm("ลบแถวท้าย?"))return;mpRows=Array.from({length:count},(_,i)=>mpRows[i]||Array.from({length:mpConfig.count*2},(_,j)=>j%2?"Y":"X"));}
 else{if(mpObservation&&advNum("mpPhase")<mpObservation.phase)throw Error("เลือกช่วงปัจจุบันหรือช่วงถัดไป");const rows=periodGenerate(mpConfig,mpBases,count,advNum("mpPhase"),advNum("mpStep"),mode,advNum("mpSpanA"),advNum("mpSpanB"));if(!window.confirm("แทนชุดคะแนนด้วย Auto ใหม่?"))return;mpRows=rows;}
 mpRenderRows();mpRecalculate();
 }catch(e){mpStatus(e.message);}
}
function mpExport(){
 if(!mpResults)return;const q=v=>typeof v==="number"?String(v):'"'+String(v??"").replace(/^[\s]*[=+@-]/,m=>"'"+m).replaceAll('"','""')+'"';
 const rows=[["Sport","Metric","Scenario",...mpConfig.labels,"Total","Bill ID","Period","Market","Pick","Line","Odds","Stake","Applied score","Outcome","Model net","Return incl. stake","Basis","Snapshot phase","Snapshot clock","Snapshot observed at","Snapshot scores","Rule audit","Tennis format","Badminton format","Item unit","Match ID","Match date","Team A","Team B","League","Archive provider","Archive checked at"],...periodReviewedRows(mpConfig,mpResults,mpRuleOptions()).all.flatMap(r=>mpBills.map((b,i)=>[mpConfig.sport,mpConfig.metric,r.id,...r.phases,r.total,b.id,b.scope,b.market,b.pick,b.line,b.odds,b.stake,r.values[i].score,r.values[i].outcome,r.values[i].net,r.values[i].gross,b.basis||"FULL",(b.entry||mpObservation)?mpConfig.labels[(b.entry||mpObservation).phase]:"",(b.entry||mpObservation)?.clock||"",(b.entry||mpObservation)?.observedAt||"",(b.entry||mpObservation)?.scores.join(":")||"",r.audit.status,mpRuleOptions().tennisFormat,mpRuleOptions().badmintonRule,b.unit||"DEFAULT",mpFixture?.matchId||"",mpFixture?.date||"",mpFixture?.a||"",mpFixture?.b||"",mpFixture?.competition||"",mpFixture?.provider||"",mpFixture?.checkedAt||""]))];
 const url=URL.createObjectURL(new Blob(["\ufeff"+rows.map(r=>r.map(q).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"})),a=el("a");a.href=url;a.download="rallybook-multi-period-score.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function initMultiPeriod(){
 for(const id of ["mpChartMarket","mpChartScope","mpChartUnit"])$(id).addEventListener("change",()=>refreshMpCharts(true));$("mpChartPage").addEventListener("change",()=>refreshMpCharts());
 mpRows=periodGenerate(mpConfig,mpBases,30,1);mpBills=[mpNewBill("P1"),{...mpNewBill("P2"),scope:"H1"},{...mpNewBill("P3"),scope:"HT/FT",market:"HTFT",pick:"X/1"}];
 for(const id of ["mpTennisFormat","mpBadmintonRule"])$(id).addEventListener("change",mpRecalculate);$("mpRuleFilter").addEventListener("change",mpRuleReport);$("mpTemplateSave").addEventListener("click",mpSaveTemplate);$("mpTemplateFile").addEventListener("change",clearMpTemplate);$("mpTemplatePreview").addEventListener("click",mpPreviewTemplate);$("mpTemplateApply").addEventListener("click",mpApplyTemplate);$("mpAdvance").addEventListener("click",mpAdvanceUI);$("mpLiveApply").addEventListener("click",mpSnapshotUI);$("mpLiveClear").addEventListener("click",mpClearSnapshot);$("mpProfileApply").addEventListener("click",mpSetProfile);$("mpSport").addEventListener("change",()=>{const p=periodProfiles[$("mpSport").value];$("mpCountPeriods").value=p.labels.length;$("mpMetric").value=p.metrics[0];});
 $("mpGenerate").addEventListener("click",mpGenerateUI);$("mpAddBill").addEventListener("click",()=>{if(mpBills.length>=40){mpStatus("สูงสุด 40 รายการ");return;}let i=1;while(mpBills.some(b=>b.id==="P"+i))i++;mpBills.push(mpNewBill("P"+i));mpRenderBills();mpRecalculate();});$("mpDetail").addEventListener("input",mpRecalculate);$("mpExport").addEventListener("click",mpExport);mpRender();
}


/* Portable formula templates: immutable copies of the multi-period working configuration. */
const mpTemplateFormat="rallybook.multi-period-template";
function validatePeriodTemplate(t){
 if(!t||t.format!==mpTemplateFormat||t.version!==1||typeof t.name!=="string"||!t.name.trim()||t.name.length>120||typeof t.created!=="string"||!Number.isFinite(Date.parse(t.created))||!t.config||!Array.isArray(t.history)||t.history.length>20||!Array.isArray(t.bases)||!Array.isArray(t.rows)||!Array.isArray(t.bills))throw Error("รูปแบบ Template ไม่ถูกต้อง");
 const c=periodConfig(t.config.sport,t.config.count,t.config.metric);
 if(t.bases.length!==2*c.count)throw Error("คะแนนฐานไม่ครบ");t.bases.forEach(scoreInt);
 let previous=null;
 const history=t.history.map(o=>{
  if(!o||o.sport!==c.sport||o.count!==c.count||o.metric!==c.metric)throw Error("Snapshot ไม่ตรงโปรไฟล์");
  const next=previous?advanceObservation(c,previous,o):liveSnapshot(c,o);previous=next;return next;
 });
 const latest=history.at(-1)||null;
 if(t.bills.some(b=>!b||b.entry&& !history.some(o=>JSON.stringify(o)===JSON.stringify(liveSnapshot(c,b.entry)))))throw Error("รายการอ้าง Snapshot ที่ไม่มีในประวัติ");
 periodCalculate(c,t.bases,t.rows,t.bills,latest,t.rules);
 // Copy only fields used by the engine; never import executable code or cached results.
 const bills=t.bills.map(b=>({id:b.id,scope:b.scope,market:b.market,pick:b.pick,line:Number.isFinite(b.line)?b.line:0,targetA:Number.isFinite(b.targetA)?b.targetA:0,targetB:Number.isFinite(b.targetB)?b.targetB:0,odds:b.odds,stake:b.stake,basis:b.basis||"FULL",unit:b.unit||"DEFAULT",entry:b.entry?liveSnapshot(c,b.entry):null}));
 return {format:mpTemplateFormat,version:1,name:t.name.trim(),created:new Date(t.created).toISOString(),config:c,bases:t.bases.slice(),rows:t.rows.map(r=>r.slice()),bills,history,rules:periodRuleOptions(t.rules),fixture:t.fixture?periodFixtureIdentity(c,t.fixture):null};
}
function makePeriodTemplate(name,c,bases,rows,bills,history,created=new Date().toISOString(),rules={},fixture=null){
 return validatePeriodTemplate({format:mpTemplateFormat,version:1,name,created,config:c,bases,rows,bills,history,rules,fixture});
}
function parsePeriodTemplate(value){
 if(typeof value!=="string"||value.length>2000000)throw Error("Template เกิน 2 MB");
 return validatePeriodTemplate(JSON.parse(value));
}
let mpTemplatePending=null,mpTemplateEpoch=0;
function mpTemplateStatus(t){$("mpTemplateStatus").textContent=t;}
function clearMpTemplate(){mpTemplateEpoch++;mpTemplatePending=null;$("mpTemplateApply").disabled=true;$("mpTemplatePreviewGrid").replaceChildren();}
function mpSaveTemplate(){
 try{
 const t=makePeriodTemplate($("mpTemplateName").value,mpConfig,mpBases,mpRows,mpBills,mpHistory,undefined,mpRuleOptions(),mpFixture);
 const url=URL.createObjectURL(new Blob([JSON.stringify(t)],{type:"application/json"})),a=el("a");a.href=url;a.download="rallybook-period-template.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 mpTemplateStatus("สร้างไฟล์ Template แล้ว • ข้อมูลสมมติและ Snapshot ทั้งชุด");
 }catch(e){mpTemplateStatus(e.message);}
}
async function mpPreviewTemplate(){
 clearMpTemplate();const epoch=mpTemplateEpoch;
 try{
 const f=$("mpTemplateFile").files[0];if(!f||!f.name.toLowerCase().endsWith(".json")||f.size>2000000)throw Error("เลือกไฟล์ JSON ไม่เกิน 2 MB");
 const t=parsePeriodTemplate(await f.text());if(epoch!==mpTemplateEpoch)return;
 mpTemplatePending=t;showPeriodTemplatePreview(t);
 }catch(e){if(epoch===mpTemplateEpoch)mpTemplateStatus("นำเข้าไม่ได้: "+e.message);}
}
function mpApplyTemplate(){
 try{
 if(!mpTemplatePending)throw Error("Preview ก่อน");
 if(!window.confirm("แทนชุด Multi-Period ปัจจุบันด้วย Template ที่ตรวจสอบแล้ว?"))return;
 const t=validatePeriodTemplate(mpTemplatePending);
 mpConfig=t.config;mpBases=t.bases;mpRows=t.rows;mpBills=t.bills;mpHistory=t.history;mpFixture=t.fixture;mpObservation=mpHistory.at(-1)||null;mpResetFixtureSearch();
 $("mpSport").value=mpConfig.sport;$("mpMetric").value=mpConfig.metric;$("mpCountPeriods").value=mpConfig.count;$("mpCount").value=mpRows.length;$("mpTemplateName").value=t.name;$("mpTennisFormat").value=String(t.rules.tennisFormat);$("mpBadmintonRule").value=t.rules.badmintonRule;$("mpRuleFilter").value="ALL";$("mpDetail").value=1;
 clearMpTemplate();mpRender();$("mpPhase").value=String(mpObservation?.phase??mpConfig.count-1);mpTemplateStatus("เปิด Template แล้ว • คำนวณใหม่ ไม่ใช้ผลที่บันทึกไว้");
 }catch(e){mpTemplateStatus(e.message);}
}


const periodLibraryKey="rallybook.multi-period-template.library.v1",periodLibraryLimit=25,periodLibraryBytes=1500000;
function validatePeriodLibrary(book){
 if(!book||book.version!==1||!Array.isArray(book.items)||book.items.length>periodLibraryLimit||JSON.stringify(book).length>periodLibraryBytes)throw Error("คลัง Template เกิน 25 ชุดหรือขนาด 1.5 ล้านอักขระ");
 const ids=new Set();
 return {version:1,items:book.items.map(item=>{
  if(!item||typeof item.id!=="string"||!item.id||item.id.length>120||ids.has(item.id))throw Error("Template ID ไม่ถูกต้องหรือซ้ำ");
  ids.add(item.id);return {id:item.id,template:validatePeriodTemplate(item.template)};
 })};
}
function readPeriodLibrary(storage){const raw=storage.getItem(periodLibraryKey);if(raw===null)return {version:1,items:[]};if(raw.length>periodLibraryBytes)throw Error("คลัง Template มีขนาดเกินกำหนด");return validatePeriodLibrary(JSON.parse(raw));}
function writePeriodLibrary(storage,book){const next=validatePeriodLibrary(book);storage.setItem(periodLibraryKey,JSON.stringify(next));return next;}
function appendPeriodLibrary(book,id,template){return validatePeriodLibrary({version:1,items:[{id,template},...book.items]});}
function removePeriodLibrary(book,id){if(!book.items.some(x=>x.id===id))throw Error("ไม่พบ Template");return validatePeriodLibrary({version:1,items:book.items.filter(x=>x.id!==id)});}
function periodLibrarySearch(book,sport="",query=""){
 const q=String(query).trim().toLowerCase();
 return book.items.filter(x=>(!sport||x.template.config.sport===sport)&&(!q||[x.template.name,x.template.config.sport,x.template.config.metric,x.id].join(" ").toLowerCase().includes(q)));
}
function mpLibraryStatus(t){$("mpLibraryStatus").textContent=t;}
function refreshMpLibrary(){
 try{
 const book=readPeriodLibrary(window.localStorage),items=periodLibrarySearch(book,$("mpLibrarySport").value,$("mpLibraryQuery").value);
 accountSelectOptions("mpLibrarySelect",items,x=>x.template.name+" · "+x.template.config.sport);
 table("mpLibraryGrid",["Template","กีฬา","หน่วย","Scenario","รายการ","Snapshot","สร้าง UTC"],items.map(({template:t})=>[t.name,t.config.sport,t.config.metric,t.rows.length,t.bills.length,t.history.length,t.created]));
 mpLibraryStatus("แสดง "+items.length+" / "+book.items.length+" ชุด (สูงสุด "+periodLibraryLimit+")");
 }catch(e){$("mpLibraryGrid").replaceChildren();$("mpLibrarySelect").replaceChildren();mpLibraryStatus(e.message);}
}
function mpLibrarySave(){
 try{
 const t=makePeriodTemplate($("mpTemplateName").value,mpConfig,mpBases,mpRows,mpBills,mpHistory,undefined,mpRuleOptions(),mpFixture),store=window.localStorage;
 const book=readPeriodLibrary(store),id=crypto.randomUUID();
 writePeriodLibrary(store,appendPeriodLibrary(book,id,t));$("mpLibrarySport").value="";$("mpLibraryQuery").value="";refreshMpLibrary();$("mpLibrarySelect").value=id;mpLibraryStatus("บันทึกเป็นชุดใหม่แล้ว • ไม่เขียนทับชุดเดิม");
 }catch(e){mpLibraryStatus(e.message);}
}
function mpLibraryPreview(){
 try{
 const item=readPeriodLibrary(window.localStorage).items.find(x=>x.id===$("mpLibrarySelect").value);
 if(!item)throw Error("เลือก Template");
 clearMpTemplate();mpTemplatePending=validatePeriodTemplate(item.template);
 showPeriodTemplatePreview(mpTemplatePending);mpLibraryStatus("Preview แล้ว • กดยืนยันเปิด Template ด้านบนเมื่อต้องการแทนชุดปัจจุบัน");
 }catch(e){mpLibraryStatus(e.message);}
}
function mpLibraryDelete(){
 try{
 const store=window.localStorage,raw=store.getItem(periodLibraryKey),book=readPeriodLibrary(store),id=$("mpLibrarySelect").value,item=book.items.find(x=>x.id===id);
 if(!item)throw Error("เลือก Template");
 if(!window.confirm("ลบ Template ที่บันทึกชื่อ "+item.template.name+"? ไม่ลบชุดที่กำลังแก้ไข"))return;
 if(store.getItem(periodLibraryKey)!==raw)throw Error("คลังเปลี่ยนแปลง กรุณาตรวจสอบใหม่");
 writePeriodLibrary(store,removePeriodLibrary(book,id));clearMpTemplate();refreshMpLibrary();mpLibraryStatus("ลบ Template แล้ว");
 }catch(e){mpLibraryStatus(e.message);}
}
function showPeriodTemplatePreview(t){
 table("mpTemplatePreviewGrid",["รายการ","ข้อมูล"],[["ชื่อ",t.name],["กีฬา",t.config.sport],["หน่วย",t.config.metric],["ช่วง",t.config.labels.join(", ")],["Scenario",t.rows.length],["รายการ",t.bills.length],["Snapshot",t.history.length],["สร้างเมื่อ UTC",t.created],["Tennis format",t.rules.tennisFormat],["Badminton format",t.rules.badmintonRule],["Match ID",t.fixture?.matchId||"—"],["คู่แข่งขัน",t.fixture?t.fixture.a+" – "+t.fixture.b:"—"]]);
 $("mpTemplateApply").disabled=false;mpTemplateStatus("ตรวจสอบผ่าน • ยังไม่แทนข้อมูลที่กำลังแก้ไข");
}
function initMpLibrary(){
 $("mpLibrarySave").addEventListener("click",mpLibrarySave);$("mpLibraryOpen").addEventListener("click",mpLibraryPreview);$("mpLibraryDelete").addEventListener("click",mpLibraryDelete);
 for(const id of ["mpLibrarySport","mpLibraryQuery"])$(id).addEventListener("input",refreshMpLibrary);
 window.addEventListener("storage",e=>{if(e.key===periodLibraryKey){clearMpTemplate();refreshMpLibrary();}});refreshMpLibrary();
}


/* Diagnostic rules only. Legacy arithmetic scenarios are never silently changed. */
function setScoreState(sport,a,b,index,badmintonRule="21"){
 scoreInt(a);scoreInt(b);const hi=Math.max(a,b),lo=Math.min(a,b),diff=hi-lo;
 if(sport==="Tennis"){
  if((hi===6&&lo<=4)||(hi===7&&(lo===5||lo===6)))return "COMPLETE";
  if(hi<=5||hi===6&&lo>=5)return "PARTIAL";
  return "INVALID";
 }
 const target=sport==="Volleyball"?(index===4?15:25):badmintonRule==="15"?15:21;
 const cap=sport==="Badminton"?(badmintonRule==="15"?21:30):Infinity;
 if(hi>cap)return "INVALID";
 if(hi===cap&&lo===cap-1)return "COMPLETE";
 if(hi===target&&lo<=target-2||hi>target&&diff===2)return "COMPLETE";
 if(hi<target||hi<cap&&diff<=1)return "PARTIAL";
 return "INVALID";
}
function periodRulesAudit(c,phases,{tennisFormat=3,badmintonRule="21"}={}){
 c=periodConfig(c.sport,c.count,c.metric);
 if(![3,5].includes(tennisFormat)||!["21","15"].includes(badmintonRule)||!Array.isArray(phases)||phases.length!==c.count)throw Error("โปรไฟล์ตรวจคะแนนไม่ถูกต้อง");
 const scores=phases.map(v=>{if(typeof v!=="string"||!/^\d+:\d+$/.test(v))throw Error("รูปแบบคะแนนไม่ถูกต้อง");return v.split(":").map(x=>scoreInt(Number(x)));});
 if(c.sport==="Football"||c.sport==="Basketball"){
  const full=c.count===(c.sport==="Football"?2:4),tot=scores.reduce(([a,b],[x,y])=>[a+x,b+y],[0,0]);
  if(!full)return {status:"PARTIAL",units:"—",issues:["จำนวนช่วงยังไม่ครบ"],states:scores.map(()=>"CHECKED")};
  if(c.sport==="Basketball"&&tot[0]===tot[1])return {status:"OVERTIME REQUIRED",units:"—",issues:["คะแนนเท่ากันหลัง Q4; ยังไม่ได้จำลอง OT"],states:scores.map(()=>"CHECKED")};
  return {status:"COMPLETE",units:"—",issues:[],states:scores.map(()=>"CHECKED")};
 }
 const max=c.sport==="Tennis"?tennisFormat:c.sport==="Volleyball"?5:3,needed=Math.floor(max/2)+1;
 let a=0,b=0,waiting=false,finished=false,invalid=false;
 const states=[],issues=[];
 for(let i=0;i<scores.length;i++){
  const [x,y]=scores[i],empty=x===0&&y===0,label=c.labels[i];
  if(finished||i>=max){
   states.push(empty?"NOT PLAYED":"INVALID");
   if(!empty){invalid=true;issues.push(label+" มีคะแนนหลังจบ Match หรือเกินจำนวนช่วง");}
   continue;
  }
  if(empty){waiting=true;states.push("NOT STARTED");continue;}
  if(waiting){invalid=true;states.push("INVALID");issues.push(label+" มีคะแนนก่อนช่วงก่อนหน้าจบ");continue;}
  const state=setScoreState(c.sport,x,y,i,badmintonRule);states.push(state);
  if(state==="INVALID"){invalid=true;waiting=true;issues.push(label+" "+x+":"+y+" ไม่อยู่ในรูปแบบคะแนนที่เลือก");continue;}
  if(state==="PARTIAL"){waiting=true;issues.push(label+" ยังไม่จบ");continue;}
  if(x>y)a++;else b++;
  finished=a===needed||b===needed;
 }
 if(!finished&&!invalid)issues.push("ยังไม่ครบจำนวนช่วงที่ต้องชนะ");
 return {status:invalid?"INVALID":finished?"COMPLETE":"PARTIAL",units:a+":"+b,issues,states};
}
function periodRuleOptions(opts={}){
 const tennisFormat=opts.tennisFormat??3,badmintonRule=opts.badmintonRule??"21";
 if(![3,5].includes(tennisFormat)||!["21","15"].includes(badmintonRule))throw Error("โปรไฟล์ตรวจคะแนนไม่ถูกต้อง");
 return {tennisFormat,badmintonRule};
}
function mpRuleOptions(){return periodRuleOptions({tennisFormat:Number($("mpTennisFormat").value),badmintonRule:$("mpBadmintonRule").value});}
function periodReviewedRows(c,results,opts,filter="ALL"){
 if(!["ALL","COMPLETE","PARTIAL","INVALID","OVERTIME REQUIRED"].includes(filter))throw Error("ตัวกรองไม่ถูกต้อง");
 const all=results.map(r=>({...r,audit:periodRulesAudit(c,r.phases,periodRuleOptions(opts))}));
 return {all,visible:all.filter(r=>filter==="ALL"||r.audit.status===filter)};
}
function mpRuleReport(){
 $("mpRuleSummary").replaceChildren();$("mpRuleGrid").replaceChildren();$("mpResultGrid").replaceChildren();$("mpDetailGrid").replaceChildren();
 if(!mpResults)return;
 try{
 const {all,visible}=periodReviewedRows(mpConfig,mpResults,mpRuleOptions(),$("mpRuleFilter").value),counts=new Map();
 for(const r of all)counts.set(r.audit.status,(counts.get(r.audit.status)||0)+1);
 table("mpRuleSummary",["สถานะตรวจสอบ","จำนวน Scenario"],["COMPLETE","PARTIAL","INVALID","OVERTIME REQUIRED"].map(k=>[k,counts.get(k)||0]));
 table("mpRuleGrid",["No.","ผลรวมเดิม","จำนวนเซต/เกมที่จบแล้ว","ผลตรวจ",...mpConfig.labels,"รายละเอียด"],visible.map(r=>[r.id,r.total,r.audit.units,{text:r.audit.status,cls:r.audit.status==="INVALID"?"neg":r.audit.status==="COMPLETE"?"pos":"zero"},...r.audit.states,r.audit.issues.join(" · ")||"—"]));
 mpDisplayResults(visible);mpChartVisible=visible;refreshMpCharts();$("mpFilterStatus").textContent="แสดง "+visible.length+" / "+all.length+" Scenario • ไม่ลบข้อมูล • Export CSV ยังส่งออกทุกแถวพร้อมสถานะตรวจ";
 }catch(e){$("mpRuleGrid").textContent=e.message;}
}


/* Scenario alternatives are not a time series or independent observations. Do not sum across scenarios. */
function periodChartData(rows,bills,{market="ALL",scope="ALL",unit="ALL"}={}){
 if(!Array.isArray(rows)||!Array.isArray(bills))throw Error("ข้อมูลกราฟไม่ถูกต้อง");
 const indexes=bills.map((b,i)=>({b,i})).filter(({b})=>(market==="ALL"||b.market===market)&&(scope==="ALL"||b.scope===scope)&&(unit==="ALL"||(b.unit||"DEFAULT")===unit));
 const points=rows.map(r=>{
  const values=indexes.map(({i})=>r.values[i]);
  if(values.some(v=>!v||v.net!==null&&!Number.isFinite(v.net)))throw Error("ผลคำนวณกราฟไม่ถูกต้อง");
  return {id:r.id,score:r.total,status:r.audit?.status||"",net:!values.length||values.some(v=>v.net===null)?null:values.reduce((n,v)=>n+v.net,0)};
 });
 const resolved=points.filter(p=>p.net!==null);
 return {points,count:indexes.length,stake:indexes.reduce((n,{b})=>n+b.stake,0),resolved:resolved.length,unresolved:points.length-resolved.length,positive:resolved.filter(p=>p.net>1e-8).length,negative:resolved.filter(p=>p.net< -1e-8).length,zero:resolved.filter(p=>Math.abs(p.net)<=1e-8).length,scale:Math.max(1,...resolved.map(p=>Math.abs(p.net)))};
}
function periodMarketBreakdown(row,bills){
 const groups=new Map();
 for(let i=0;i<bills.length;i++){
  const b=bills[i],v=row.values[i],key=JSON.stringify([b.market,b.scope,b.unit||"DEFAULT",b.basis||"FULL"]);
  const g=groups.get(key)||{market:b.market,scope:b.scope,unit:b.unit||"DEFAULT",basis:b.basis||"FULL",count:0,stake:0,net:0,unresolved:0};
  g.count++;g.stake+=b.stake;if(v.net===null)g.unresolved++;else g.net+=v.net;groups.set(key,g);
 }
 return [...groups.values()].map(g=>({...g,net:g.unresolved?null:g.net,gross:g.unresolved?null:g.stake+g.net}));
}
function mpChartOptions(id,values){
 const select=$(id),old=select.value;select.replaceChildren();for(const value of ["ALL",...new Set(values)]){const o=el("option",value==="ALL"?"ทั้งหมด":value);o.value=value;select.append(o);}select.value=[...select.options].some(o=>o.value===old)?old:"ALL";
}
function renderPeriodChart(series,page,pageSize=30){
 const host=$("mpNetChart");host.replaceChildren();
 const pts=series.points.slice((page-1)*pageSize,page*pageSize);
 if(!pts.length||!series.count){host.append(el("p","ไม่มี Scenario หรือรายการตามตัวกรอง"));return;}
 const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg"),L=112,R=30,T=30,B=72,h=310,w=Math.max(780,L+R+pts.length*106),zero=(h-B+T)/2,half=(h-B-T)/2-16;
 svg.setAttribute("viewBox","0 0 "+w+" "+h);svg.setAttribute("width",w);svg.setAttribute("height",h);svg.setAttribute("role","img");svg.setAttribute("aria-label","ผลสุทธิตามแต่ละสถานการณ์สมมติ ไม่ใช่ลำดับเวลา");
 const make=(tag,attrs,txt)=>{const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(txt!==undefined)e.textContent=txt;svg.append(e);return e;};
 const y=v=>zero-half*v/series.scale;
 for(const frac of [-1,-.5,0,.5,1]){const yy=y(frac*series.scale);make("line",{x1:L,x2:w-R,y1:yy,y2:yy,stroke:frac===0?"#506476":"#d6dfd4","stroke-width":frac===0?1.5:1});make("text",{x:L-8,y:yy+4,"text-anchor":"end","font-size":11,fill:"#193a32"},fmt(frac*series.scale));}
 pts.forEach((p,i)=>{
  const x=L+(w-L-R)*(i+.5)/pts.length,missing=p.net===null,v=missing?0:p.net,positive=v>1e-8,negative=v< -1e-8,col=missing?"#94a3b8":positive?"#2563eb":negative?"#dc2626":"#d6a800",yy=y(v);
  if(!missing){make("rect",{x:x-15,y:Math.min(zero,yy)-(Math.abs(v)<=1e-8?1:0),width:30,height:Math.max(2,Math.abs(yy-zero)),fill:col,"data-scenario":p.id});}
  const dot=make("circle",{cx:x,cy:yy,r:4,fill:missing?"white":col,stroke:col,"data-point":p.id,"data-state":missing?"unresolved":positive?"positive":negative?"negative":"zero"});
  const title=document.createElementNS(ns,"title");title.textContent="Scenario "+p.id+" · "+p.score+" · "+(missing?"UNRESOLVED":fmt(v));dot.append(title);
  make("text",{x,y:yy-10,"text-anchor":"middle","font-size":11,fill:"#172b2b","data-indicator":p.id},missing?"—":fmt(v));
  make("text",{x,y:h-B+22,"text-anchor":"middle","font-size":11,fill:"#193a32"},"#"+p.id);
  make("text",{x,y:h-B+39,"text-anchor":"middle","font-size":11,fill:"#193a32"},p.score);
 });
 host.append(svg);
}
let mpChartVisible=[];
function clearMpCharts(){mpChartVisible=[];for(const id of ["mpNetChart","mpChartMetrics","mpMarketBreakdown"])$(id).replaceChildren();$("mpChartPage").replaceChildren();$("mpChartStatus").textContent="";}
function refreshMpCharts(resetPage=false){
 try{
 const old=resetPage?1:Number($("mpChartPage").value)||1;
 for(const [id,key] of [["mpChartMarket","market"],["mpChartScope","scope"]])mpChartOptions(id,mpBills.map(b=>b[key]));
 mpChartOptions("mpChartUnit",mpBills.map(b=>b.unit||"DEFAULT"));
 const series=periodChartData(mpChartVisible,mpBills,{market:$("mpChartMarket").value,scope:$("mpChartScope").value,unit:$("mpChartUnit").value});
 const pageSize=30,pages=Math.max(1,Math.ceil(series.points.length/pageSize)),page=Math.min(old,pages),sel=$("mpChartPage");sel.replaceChildren();
 for(let i=1;i<=pages;i++){const o=el("option",i+" / "+pages);o.value=i;sel.append(o);}sel.value=String(page);
 table("mpChartMetrics",["ข้อมูลกราฟที่เลือก","ค่า"],[["รายการต่อ Scenario",series.count],["ทุนสมมติต่อ Scenario",fmt(series.stake)],["Scenario ที่แสดงตามตัวกรอง",series.points.length],["คำนวณครบ",series.resolved],["ยังสรุปไม่ได้",series.unresolved],["ผลบวก / ลบ / ศูนย์",series.positive+" / "+series.negative+" / "+series.zero]]);
 renderPeriodChart(series,page,pageSize);
 const detail=mpChartVisible.find(r=>r.id===Number($("mpDetail").value))||mpChartVisible[0];
 table("mpMarketBreakdown",["Market","ช่วง","หน่วย","ฐาน","จำนวนรายการ","ทุนสมมติ","ยังสรุปไม่ได้","P/L","เงินรับรวมทุน"],detail?periodMarketBreakdown(detail,mpBills).map(g=>[g.market,g.scope,g.unit,g.basis,g.count,fmt(g.stake),g.unresolved,money(g.net),money(g.gross)]):[]);
 $("mpChartStatus").textContent="กราฟ: "+series.points.length+" Scenario · หน้า "+page+"/"+pages+" · สเกลเดียวกันทุกหน้า · ตารางด้านล่างสรุปทุก Market ของ Scenario "+(detail?.id??"—")+" โดยไม่ใช้ตัวกรองกราฟ";
 }catch(e){$("mpChartStatus").textContent=e.message;}
}


/* Archive match identity only: archived score strings are not verified phase scores or live observations. */
function periodFixtureIdentity(c,row){
 if(!row||!Object.hasOwn(fixtureSports,row.sport)||fixtureSports[row.sport]!==c.sport||!fixtureDateValid(row.date)||typeof row.id!=="string"||!/^[A-Za-z0-9_.:-]{1,80}$/.test(row.id)||row.matchId!==row.sport+":"+row.date+":"+row.id||row.conflict!==false)throw Error("Match ID ไม่ตรงกีฬา/วันที่ หรือมีข้อมูลขัดแย้ง");
 if(!["scheduled","live","completed","unconfirmed","postponed","cancelled","canceled","unknown","not_started","in_progress","finished","retired","walkover","interrupted","suspended","delayed","abandoned"].includes(row.status)&&!fixtureText(row.status,40))throw Error("สถานะคลังไม่ถูกต้อง");
 if(!fixtureText(row.a)||!fixtureText(row.b)||!fixtureText(row.provider,100)||!fixtureText(row.competition,200)||row.checkedAt!==null&&!Number.isFinite(Date.parse(row.checkedAt)))throw Error("ข้อมูลคู่แข่งขันหรือแหล่งอ้างอิงไม่ครบ");
 return {sport:row.sport,date:row.date,id:row.id,matchId:row.matchId,a:fixtureText(row.a),b:fixtureText(row.b),competition:fixtureText(row.competition,200),provider:fixtureText(row.provider,100),status:fixtureText(row.status,40),time:typeof row.time==="string"&&/^\d{2}:\d{2}$/.test(row.time)?row.time:"",score:fixtureText(row.score,100),checkedAt:row.checkedAt,conflict:false};
}
let mpFixture=null,mpFixtureRows=[],mpFixtureEpoch=0;
function mpFixtureStatus(t){$("mpFixtureStatus").textContent=t;}
function mpShowBinding(){
 const b=mpFixture;
 $("mpFixtureBinding").textContent=b?b.matchId+" · "+b.a+" – "+b.b+" · "+b.competition+" · "+b.status+" · "+b.provider+" · "+(b.checkedAt||"ไม่ระบุเวลาตรวจ")+" · สกอร์ในคลัง: "+(b.score||"ไม่ระบุ"):"ยังไม่ผูก Match Database";
}
function mpRenderFixtureRows(){
 const q=$("mpFixtureQuery").value.trim().toLowerCase(),matches=mpFixtureRows.filter(r=>!q||[r.matchId,r.a,r.b,r.competition].join(" ").toLowerCase().includes(q)),visible=matches.slice(0,500);
 table("mpFixtureGrid",["เวลาไทย","รายการ","ฝ่าย A","ฝ่าย B","สถานะในคลัง","คะแนนในคลัง (ไม่ใช้เป็นฐาน)","แหล่งข้อมูล / เวลาตรวจ","เลือก"],visible.map(r=>{
 const btn=el("button","ผูก Match");btn.disabled=r.conflict||fixtureSports[r.sport]!==mpConfig.sport;btn.addEventListener("click",()=>mpChooseFixture(r));
 return [r.time||"—",r.competition,r.a,r.b,r.status+(r.conflict?" / conflict":""),r.score||"—",r.provider+" / "+(r.checkedAt||"ไม่ระบุ"),btn];
 }));
 $("mpFixtureCount").textContent="แสดง "+visible.length+" / "+matches.length+" · ในคลังที่โหลด "+mpFixtureRows.length;
}
function mpResetFixtureSearch(){
 mpFixtureEpoch++;mpFixtureRows=[];mpRenderFixtureRows();mpFixtureStatus("เลือกวันที่แล้วโหลดคลังของกีฬาที่ตั้งไว้");
}
async function mpLoadFixtures(){
 const token=++mpFixtureEpoch,sport=mpConfig.sport.toLowerCase(),date=$("mpFixtureDate").value;
 mpFixtureRows=[];mpRenderFixtureRows();mpFixtureStatus("กำลังอ่านคลังรายวัน");
 try{
 const path=fixturePath(sport,date),index=await window.ScoreLocalFixtures.get(fixtureIndexPath(sport));if(token!==mpFixtureEpoch)return;
 const day=fixtureDayInfo(index,sport,date);if(!day){mpFixtureStatus("ไม่พบวันที่ในดัชนี ไม่ได้หมายความว่าไม่มีการแข่งขัน");return;}
 const doc=await window.ScoreLocalFixtures.get(path);if(token!==mpFixtureEpoch)return;
 const result=normalizeFixtures(doc,sport,date);mpFixtureRows=result.rows;mpRenderFixtureRows();
 mpFixtureStatus("อ่านคลัง "+result.rows.length+" รายการ · ตัดข้อมูลผิดรูป/ซ้ำ "+result.rejected+" · "+(day.checkedAt||index.updatedAt||index.asOf||"ไม่ระบุเวลา")+" · ไม่ใช่ Live API");
 }catch(e){if(token===mpFixtureEpoch)mpFixtureStatus("โหลดไม่ได้: "+e.message);}
}
function mpChooseFixture(row){
 try{
 const b=periodFixtureIdentity(mpConfig,row);
 if(!window.confirm("ผูก Match นี้และเริ่มชุดใหม่? คะแนน สูตร Snapshot และรายการราคาเดิมจะถูกแทนที่ กรุณาสำรอง Template ก่อน"))return;
 mpFixture=b;mpObservation=null;mpHistory=[];mpBases=Array(mpConfig.count*2).fill(0);mpRows=periodGenerate(mpConfig,mpBases,30,mpConfig.count-1);mpBills=[mpNewBill("P1")];
 $("mpCount").value=30;$("mpRuleFilter").value="ALL";$("mpDetail").value=1;$("mpTemplateName").value=(b.a+" – "+b.b).slice(0,120);
 mpRender();mpFixtureStatus("ผูกเฉพาะตัวตนแมตช์แล้ว · กรอกคะแนนรายช่วงจากหลักฐานเอง");
 }catch(e){mpFixtureStatus(e.message);}
}
function mpUnbindFixture(){
 if(!mpFixture||!window.confirm("ยกเลิกการผูก Match? คะแนนและสูตรเดิมยังคงอยู่เป็นชุดสมมติที่ไม่ผูก Match"))return;
 mpFixture=null;mpShowBinding();
}
function initMpFixture(){
 $("mpFixtureDate").value=accountToday();$("mpFixtureLoad").addEventListener("click",mpLoadFixtures);$("mpFixtureDate").addEventListener("change",mpResetFixtureSearch);$("mpFixtureQuery").addEventListener("input",mpRenderFixtureRows);$("mpFixtureClear").addEventListener("click",mpUnbindFixture);mpResetFixtureSearch();mpShowBinding();
}


/* Retrospective review of an immutable template, never a real account posting. */
function reviewSettledRow(c,row,bills,audit){
 if(audit.status!=="COMPLETE")return {...row,values:row.values.map(v=>({...v,net:null,gross:null,outcome:"UNRESOLVED "+audit.status})),net:null,audit};
 const values=row.values.map((v,i)=>{
  const p=c.labels.indexOf(bills[i].scope);
  if(p>=0&&audit.states[p]==="NOT PLAYED")return {...v,score:"—",net:null,gross:null,outcome:"UNRESOLVED NOT PLAYED"};
  return v;
 });
 return {...row,values,net:values.some(v=>v.net===null)?null:values.reduce((n,v)=>n+v.net,0),audit};
}
function periodActualReview(template,scores,confirmed){
 const t=validatePeriodTemplate(template),c=t.config;
 if(confirmed!==true||!Array.isArray(scores)||scores.length!==c.count*2)throw Error("ยืนยันผลและกรอกคะแนนรายช่วงให้ครบ");
 scores.forEach(scoreInt);
 const phases=c.labels.map((_,i)=>scores.slice(i*2,i*2+2).join(":")),audit=periodRulesAudit(c,phases,t.rules);
 if(audit.status!=="COMPLETE")throw Error("ผลย้อนหลังต้องผ่าน COMPLETE: "+audit.status+" · "+audit.issues.join(" / "));
 const latest=t.history.at(-1)||null,actualRows=Array.from({length:30},()=>scores.map(String));
 const actual=reviewSettledRow(c,periodCalculate(c,t.bases,actualRows,t.bills,latest,t.rules)[0],t.bills,audit);
 const scenarios=periodCalculate(c,t.bases,t.rows,t.bills,latest,t.rules).map(r=>reviewSettledRow(c,r,t.bills,periodRulesAudit(c,r.phases,t.rules)));
 const comparisons=scenarios.map(r=>({id:r.id,score:r.total,phases:r.phases,status:r.audit.status,net:r.net,actual:actual.net,exact:r.phases.every((p,i)=>p===actual.phases[i]),delta:r.net===null||actual.net===null?null:actual.net-r.net}));
 const valid=comparisons.filter(r=>r.net!==null),min=valid.length?Math.min(...valid.map(r=>r.net)):null,max=valid.length?Math.max(...valid.map(r=>r.net)):null;
 return {template:t,actual,comparisons,min,max,exact:comparisons.filter(r=>r.exact).map(r=>r.id),range:actual.net===null||min===null?"UNRESOLVED":actual.net<min-1e-8?"BELOW":actual.net>max+1e-8?"ABOVE":"WITHIN"};
}
let mpReviewSource=null,mpReviewData=null;
function mpReviewStatus(t){$("mpReviewStatus").textContent=t;}
function clearMpReview(){
 mpReviewData=null;$("mpReviewExport").disabled=true;$("mpReviewSave").disabled=true;
 for(const id of ["mpReviewMetrics","mpReviewBills","mpReviewCompare","mpReviewChart","mpReviewChartPage"])$(id).replaceChildren();$("mpReviewChartStatus").textContent="";
}
function refreshMpReviewSources(){
 try{const items=readPeriodLibrary(window.localStorage).items;accountSelectOptions("mpReviewSource",items,x=>x.template.name+" · "+x.template.config.sport);}
 catch(e){$("mpReviewSource").replaceChildren();mpReviewStatus(e.message);}
}
function mpReviewSelect(){
 clearMpReview();mpReviewSource=null;$("mpReviewScoreGrid").replaceChildren();$("mpReviewConfirm").checked=false;$("mpReviewEvidence").value="";$("mpReviewMatch").value="";$("mpReviewRun").disabled=true;
 try{
 const item=readPeriodLibrary(window.localStorage).items.find(x=>x.id===$("mpReviewSource").value);
 if(!item)throw Error("เลือก Template ที่บันทึกในคลัง");
 const t=validatePeriodTemplate(item.template);mpReviewSource=t;
 $("mpReviewMatch").value=t.fixture?.matchId||"";$("mpReviewMatch").readOnly=!!t.fixture;
 table("mpReviewScoreGrid",["ช่วง","A","B"],t.config.labels.map((label,i)=>[label,...[0,1].map(j=>{
 const e=el("input");e.id="mpReviewScore"+(2*i+j);e.type="number";e.min=0;e.step=1;e.addEventListener("input",()=>{clearMpReview();$("mpReviewConfirm").checked=false;});return e;
 })]));
 $("mpReviewRun").disabled=false;mpReviewStatus("ใช้สำเนา Template: "+t.name+" · "+t.config.sport+" · "+t.created+" · "+(t.fixture?t.fixture.a+" – "+t.fixture.b:"กรอก Match ID เอง"));
 }catch(e){mpReviewStatus(e.message);}
}
function mpRunReview(){
 clearMpReview();
 try{
 if(!mpReviewSource)throw Error("เลือก Template");
 const matchId=$("mpReviewMatch").value.trim(),evidence=$("mpReviewEvidence").value.trim();
 if(!matchId||matchId.length>160||!evidence||evidence.length>500)throw Error("กรอก Match ID และหลักฐานผลย้อนหลัง");
 const scores=Array.from({length:mpReviewSource.config.count*2},(_,i)=>advNum("mpReviewScore"+i)),review=periodActualReview(mpReviewSource,scores,$("mpReviewConfirm").checked);
 mpReviewData={review,matchId,evidence,reviewedAt:new Date().toISOString(),scores};renderMpReview();
 }catch(e){mpReviewStatus(e.message);}
}
function renderMpReview(){
 const {review,matchId,evidence}=mpReviewData;
 table("mpReviewMetrics",["ข้อมูล","ผลย้อนหลังตามแบบจำลอง"],[["Match ID",matchId],["คะแนนรวม",review.actual.total],["ผลรายช่วง",review.actual.phases.join(" / ")],["ผลสุทธิตามแบบจำลอง",money(review.actual.net)],["ช่วงผลจำลองที่สรุปได้",review.min===null?"—":fmt(review.min)+" ถึง "+fmt(review.max)],["ตำแหน่งในช่วง",review.range],["Scenario คะแนนตรงทุกช่วง",review.exact.join(", ")||"ไม่มี"],["หลักฐานที่กรอก",evidence]]);
 table("mpReviewBills",["Bill","Market","ช่วง","หน่วย","ฐาน","คะแนนที่ใช้","ผลตามแบบจำลอง","P/L","เงินรับรวมทุน"],review.template.bills.map((b,i)=>[b.id,b.market,b.scope,b.unit||"DEFAULT",b.basis||"FULL",review.actual.values[i].score,review.actual.values[i].outcome,money(review.actual.values[i].net),money(review.actual.values[i].gross)]));
 table("mpReviewCompare",["Scenario","คะแนนจำลอง","สถานะ","คะแนนตรงทุกช่วง","P/L จำลอง","P/L ย้อนหลัง","ย้อนหลัง − จำลอง"],review.comparisons.map(r=>[r.id,r.phases.join(" / "),r.status,r.exact?"YES":"—",money(r.net),money(r.actual),money(r.delta)]));
 $("mpReviewChartFilter").value="ALL";refreshReviewChart(true);$("mpReviewExport").disabled=false;$("mpReviewSave").disabled=false;mpReviewStatus("ตรวจสอบย้อนหลังแล้ว · ไม่ใช่ยอดเงินจริง · ไม่มีการบันทึกบัญชี");
}
function mpExportReview(){
 if(!mpReviewData)return;const {review,matchId,evidence,reviewedAt}=mpReviewData;
 const q=v=>typeof v==="number"?String(v):'"'+String(v??"").replace(/^[\s]*[=+@-]/,m=>"'"+m).replaceAll('"','""')+'"';
 const rows=[["Match ID","Template","Template created","Reviewed at","Evidence","Scenario","Simulated phase scores","Actual phase scores","Rule status","Exact","Simulated net","Retrospective model net","Delta"],...review.comparisons.map(r=>[matchId,review.template.name,review.template.created,reviewedAt,evidence,r.id,r.phases.join(" / "),review.actual.phases.join(" / "),r.status,r.exact?"YES":"NO",r.net,r.actual,r.delta])];
 const url=URL.createObjectURL(new Blob(["\ufeff"+rows.map(r=>r.map(q).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"})),a=el("a");a.href=url;a.download="rallybook-score-real-review.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function initMpReview(){
 $("mpReviewChartFilter").addEventListener("change",()=>refreshReviewChart(true));$("mpReviewChartPage").addEventListener("change",()=>refreshReviewChart());
 $("mpReviewRefresh").addEventListener("click",refreshMpReviewSources);$("mpReviewSource").addEventListener("change",mpReviewSelect);$("mpReviewRun").addEventListener("click",mpRunReview);$("mpReviewExport").addEventListener("click",mpExportReview);
 for(const id of ["mpReviewMatch","mpReviewEvidence"])$(id).addEventListener("input",()=>{clearMpReview();$("mpReviewConfirm").checked=false;});
 $("mpReviewConfirm").addEventListener("change",clearMpReview);refreshMpReviewSources();
}


/* History contains inputs and frozen template, not trusted cached financial results. */
const mpReviewHistoryKey="rallybook.multi-period-review.history.v1",mpReviewHistoryLimit=50,mpReviewHistorySize=1800000;
function validateMpReviewRecord(record){
 if(!record||typeof record.id!=="string"||!record.id||record.id.length>120||typeof record.matchId!=="string"||!record.matchId.trim()||record.matchId.length>160||typeof record.evidence!=="string"||!record.evidence.trim()||record.evidence.length>500||typeof record.reviewedAt!=="string"||!Number.isFinite(Date.parse(record.reviewedAt))||record.confirmed!==true)throw Error("ข้อมูลประวัติผลย้อนหลังไม่ถูกต้อง");
 const t=validatePeriodTemplate(record.template);
 if(t.fixture&&t.fixture.matchId!==record.matchId)throw Error("Match ID ไม่ตรง Template");
 const review=periodActualReview(t,record.scores,true);
 return {record:{id:record.id,matchId:record.matchId.trim(),evidence:record.evidence.trim(),reviewedAt:new Date(record.reviewedAt).toISOString(),confirmed:true,template:t,scores:record.scores.slice()},review};
}
function validateMpReviewHistory(book){
 if(!book||book.version!==1||!Array.isArray(book.items)||book.items.length>mpReviewHistoryLimit||JSON.stringify(book).length>mpReviewHistorySize)throw Error("คลังผลย้อนหลังเกิน 50 ชุดหรือ 1.8 ล้านอักขระ");
 const ids=new Set();
 return {version:1,items:book.items.map(item=>{
 const {record}=validateMpReviewRecord(item);if(ids.has(record.id))throw Error("Review ID ซ้ำ");ids.add(record.id);return record;
 })};
}
function loadMpReviewHistory(storage){
 const raw=storage.getItem(mpReviewHistoryKey);if(raw===null)return {version:1,items:[]};if(raw.length>mpReviewHistorySize)throw Error("คลังผลย้อนหลังเกินขนาด");return validateMpReviewHistory(JSON.parse(raw));
}
function saveMpReviewHistory(storage,book){const next=validateMpReviewHistory(book);storage.setItem(mpReviewHistoryKey,JSON.stringify(next));return next;}
function addMpReviewHistory(book,record){
 const next=validateMpReviewRecord(record).record;
 if(book.items.some(x=>x.id===next.id||x.matchId===next.matchId&&JSON.stringify(x.template)===JSON.stringify(next.template)&&JSON.stringify(x.scores)===JSON.stringify(next.scores)))throw Error("ผลย้อนหลังชุดนี้มีอยู่แล้ว");
 return validateMpReviewHistory({version:1,items:[next,...book.items]});
}
function mpReviewHistoryStatus(msg){$("mpReviewHistoryStatus").textContent=msg;}
function refreshMpReviewHistory(){
 try{
 const book=loadMpReviewHistory(window.localStorage),q=$("mpReviewHistoryQuery").value.trim().toLowerCase(),sport=$("mpReviewHistorySport").value;
 const items=book.items.filter(x=>(!sport||x.template.config.sport===sport)&&(!q||[x.matchId,x.template.name,x.template.fixture?.a,x.template.fixture?.b].join(" ").toLowerCase().includes(q)));
 accountSelectOptions("mpReviewHistorySelect",items,x=>x.matchId+" · "+x.template.name);
 table("mpReviewHistoryGrid",["Match ID","Template","กีฬา","คะแนนรายช่วง","บันทึก UTC"],items.map(x=>[x.matchId,x.template.name,x.template.config.sport,x.template.config.labels.map((_,i)=>x.scores.slice(i*2,i*2+2).join(":")).join(" / "),x.reviewedAt]));
 mpReviewHistoryStatus("แสดง "+items.length+" / "+book.items.length+" รายการ");
 }catch(e){$("mpReviewHistoryGrid").replaceChildren();$("mpReviewHistorySelect").replaceChildren();mpReviewHistoryStatus(e.message);}
}
function mpSaveReviewHistory(){
 try{
 if(!mpReviewData)throw Error("ตรวจสอบผลย้อนหลังให้เรียบร้อยก่อน");
 const {review,matchId,evidence,reviewedAt,scores}=mpReviewData,store=window.localStorage,id=crypto.randomUUID();
 const next=addMpReviewHistory(loadMpReviewHistory(store),{id,matchId,evidence,reviewedAt,scores,confirmed:true,template:review.template});
 saveMpReviewHistory(store,next);$("mpReviewHistoryQuery").value="";$("mpReviewHistorySport").value="";refreshMpReviewHistory();refreshAccounts();$("mpReviewHistorySelect").value=id;mpReviewHistoryStatus("บันทึกสำเนาผลย้อนหลังแล้ว ไม่บันทึกยอดเงินจริง");
 }catch(e){mpReviewHistoryStatus(e.message);}
}
function mpOpenReviewHistory(){
 try{
 const item=loadMpReviewHistory(window.localStorage).items.find(x=>x.id===$("mpReviewHistorySelect").value);
 if(!item)throw Error("เลือกประวัติผลย้อนหลัง");
 if(!window.confirm("เปิดสำเนาผลย้อนหลังนี้ในรายงาน? ไม่แก้ไข Template หรือชุดจำลองปัจจุบัน"))return;
 const {record,review}=validateMpReviewRecord(item);
 clearMpReview();mpReviewSource=null;$("mpReviewSource").value="";$("mpReviewScoreGrid").replaceChildren();$("mpReviewMatch").value=record.matchId;$("mpReviewMatch").readOnly=true;$("mpReviewEvidence").value=record.evidence;$("mpReviewConfirm").checked=false;$("mpReviewRun").disabled=true;
 mpReviewData={review,matchId:record.matchId,evidence:record.evidence,reviewedAt:record.reviewedAt,scores:record.scores};
 renderMpReview();mpReviewHistoryStatus("เปิดประวัติแบบอ่านผลย้อนหลังและคำนวณใหม่แล้ว");
 }catch(e){mpReviewHistoryStatus(e.message);}
}
function mpDeleteReviewHistory(){
 try{
 const store=window.localStorage,raw=store.getItem(mpReviewHistoryKey),book=loadMpReviewHistory(store),id=$("mpReviewHistorySelect").value;
 if(!book.items.some(x=>x.id===id))throw Error("เลือกประวัติ");
 if(!window.confirm("ลบประวัติผลย้อนหลังที่เลือก?"))return;
 if(store.getItem(mpReviewHistoryKey)!==raw)throw Error("คลังเปลี่ยนแปลง กรุณารีเฟรช");
 saveMpReviewHistory(store,{version:1,items:book.items.filter(x=>x.id!==id)});refreshMpReviewHistory();refreshAccounts();
 }catch(e){mpReviewHistoryStatus(e.message);}
}
function initMpReviewHistory(){
 $("mpReviewSave").addEventListener("click",mpSaveReviewHistory);$("mpReviewHistoryOpen").addEventListener("click",mpOpenReviewHistory);$("mpReviewHistoryDelete").addEventListener("click",mpDeleteReviewHistory);
 for(const id of ["mpReviewHistoryQuery","mpReviewHistorySport"])$(id).addEventListener("input",refreshMpReviewHistory);
 window.addEventListener("storage",e=>{if(e.key===mpReviewHistoryKey)refreshMpReviewHistory();});refreshMpReviewHistory();
}


/* Two-series comparison is descriptive only. Nulls are not zero; alternatives are not cumulative. */
function comparisonChartData(rows){
 if(!Array.isArray(rows)||rows.length>300)throw Error("จำนวนข้อมูลกราฟไม่ถูกต้อง");
 const points=rows.map(r=>{
  if(!r||![r.model,r.reported].every(v=>v===null||Number.isFinite(v)))throw Error("ค่ากราฟไม่ถูกต้อง");
  return {id:String(r.id),label:String(r.label||""),model:r.model,reported:r.reported,exact:r.exact===true};
 });
 const values=points.flatMap(p=>[p.model,p.reported]).filter(v=>v!==null);
 return {points,scale:Math.max(1,...values.map(Math.abs)),paired:points.filter(p=>p.model!==null&&p.reported!==null).length};
}
function reviewComparisonSeries(review,filter="ALL"){
 if(!["ALL","COMPLETE","EXACT"].includes(filter))throw Error("ตัวกรองไม่ถูกต้อง");
 return comparisonChartData(review.comparisons.filter(r=>filter==="ALL"||filter==="COMPLETE"&&r.status==="COMPLETE"||filter==="EXACT"&&r.exact).map(r=>({id:r.id,label:r.score,model:r.net,reported:r.actual,exact:r.exact})));
}
function billComparisonSeries(rows){
 return comparisonChartData(rows.map(b=>({id:b.id,label:b.market,model:b.model===null?null:b.model/100,reported:b.real===null?null:b.real/100})));
}
function renderComparisonChart(hostId,series,page=1,pageSize=15,labels=["จำลอง","ย้อนหลัง"]){
 const host=$(hostId);host.replaceChildren();
 const pts=series.points.slice((page-1)*pageSize,page*pageSize);
 if(!pts.length){host.append(el("p","ไม่มีข้อมูลตรงตัวกรอง"));return;}
 const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg"),L=115,R=25,T=38,B=82,h=340,w=Math.max(780,L+R+pts.length*208),zero=(h-B+T)/2,half=(h-B-T)/2-20;
 svg.setAttribute("viewBox","0 0 "+w+" "+h);svg.setAttribute("width",w);svg.setAttribute("height",h);svg.setAttribute("role","img");svg.setAttribute("aria-label","เปรียบเทียบ "+labels.join(" กับ ")+" ต่อรายการ");
 const make=(tag,attrs,txt)=>{const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(txt!==undefined)e.textContent=txt;svg.append(e);return e;};
 const y=v=>zero-half*v/series.scale;
 for(const frac of [-1,-.5,0,.5,1]){const yy=y(frac*series.scale);make("line",{x1:L,x2:w-R,y1:yy,y2:yy,stroke:frac===0?"#506476":"#d6dfd4","stroke-width":frac===0?1.5:1});make("text",{x:L-8,y:yy+4,"text-anchor":"end","font-size":11,fill:"#193a32"},fmt(frac*series.scale));}
 pts.forEach((p,i)=>{
  const center=L+(w-L-R)*(i+.5)/pts.length;
  for(const [j,key] of ["model","reported"].entries()){
   const value=p[key],missing=value===null,v=missing?0:value,x=center+(j===0?-48:48),yy=y(v),col=missing?"#94a3b8":v>1e-8?"#2563eb":v< -1e-8?"#dc2626":"#d6a800";
   if(!missing)make("rect",{x:x-13,y:Math.min(zero,yy)-(Math.abs(v)<=1e-8?1:0),width:26,height:Math.max(2,Math.abs(yy-zero)),fill:j===0?col:"white",stroke:col,"stroke-width":2,"stroke-dasharray":j===1?"4 2":"none"});
   const dot=make("circle",{cx:x,cy:yy,r:4,fill:missing?"white":col,stroke:col,"data-compare-point":p.id,"data-series":key,"data-state":missing?"unresolved":v>1e-8?"positive":v< -1e-8?"negative":"zero"});
   const title=document.createElementNS(ns,"title");title.textContent=p.id+" · "+labels[j]+" · "+(missing?"ไม่ทราบ":fmt(v));dot.append(title);
   make("text",{x,y:yy-10,"text-anchor":"middle","font-size":11,fill:"#172b2b","data-compare-indicator":p.id},missing?"—":fmt(v));
   make("text",{x,y:h-B+21,"text-anchor":"middle","font-size":10,fill:"#193a32"},labels[j]);
  }
  make("text",{x:center,y:h-B+42,"text-anchor":"middle","font-size":11,fill:"#193a32"},p.id+(p.exact?" *":""));
  make("text",{x:center,y:h-B+59,"text-anchor":"middle","font-size":10,fill:"#193a32"},p.label);
 });
 host.append(svg);
}
function comparisonPager(id,count,pageSize,reset=false){
 const sel=$(id),old=reset?1:Number(sel.value)||1,pages=Math.max(1,Math.ceil(count/pageSize)),page=Math.min(old,pages);
 sel.replaceChildren();for(let i=1;i<=pages;i++){const o=el("option",i+" / "+pages);o.value=i;sel.append(o);}sel.value=String(page);return {page,pages};
}
function refreshReviewChart(reset=false){
 $("mpReviewChart").replaceChildren();$("mpReviewChartStatus").textContent="";
 if(!mpReviewData){$("mpReviewChartPage").replaceChildren();return;}
 const series=reviewComparisonSeries(mpReviewData.review,$("mpReviewChartFilter").value),{page,pages}=comparisonPager("mpReviewChartPage",series.points.length,15,reset);
 renderComparisonChart("mpReviewChart",series,page,15,["จำลอง","ย้อนหลัง"]);
 $("mpReviewChartStatus").textContent=series.points.length+" Scenario · เปรียบเทียบได้ "+series.paired+" · หน้า "+page+"/"+pages+" · * คะแนนตรงทุกช่วง · ผลย้อนหลังเป็นค่าตามแบบจำลอง ไม่ใช่ยอดเงินจริง";
}
let billChartRows=[];
function refreshBillChart(reset=false){
 const series=billComparisonSeries(billChartRows),{page,pages}=comparisonPager("accountBillChartPage",series.points.length,15,reset);
 renderComparisonChart("accountBillChart",series,page,15,["จำลอง","ยอดจริง"]);
 $("accountBillChartStatus").textContent=series.points.length+" Bill · มีข้อมูลทั้งสองฝั่ง "+series.paired+" · หน้า "+page+"/"+pages+" · หน่วย THB · ไม่จัดสรรยอดจริงระดับ Match เป็นรายบิล";
 table("accountBillDeltaGrid",["Bill","Market","จำลอง (THB)","จริง (THB)","จริง − จำลอง (THB)"],billChartRows.map(b=>[b.id,b.market,money(b.model===null?null:b.model/100),money(b.real===null?null:b.real/100),money(b.delta===null?null:b.delta/100)]));
}


/* IndexedDB staging archive. Existing live Local Storage is never removed or silently replaced.
   One transaction stores the complete validated snapshot and its manifest. */
const scoreDbName="rallybook-score-archive",scoreDbStore="snapshots",scoreDbSlot="manual-migration-v1";
function scoreDbCounts(payload){
 validatePrivatePayload(payload);
 return {library:payload.library.items.length,actual:payload.actual.items.length,pairs:payload.accounts?.pairs.length||0,entries:payload.accounts?.pairs.reduce((n,p)=>n+p.entries.length,0)||0,templates:payload.periodLibrary?.items.length||0,reviews:payload.periodReviews?.items.length||0};
}
function scoreDbCapture(storage){
 const before=privateStores().map(([key])=>storage.getItem(key)),payload=privatePayload(storage);
 if(privateStores().some(([key],i)=>storage.getItem(key)!==before[i]))throw Error("ข้อมูลเปลี่ยนระหว่างอ่าน กรุณาตรวจใหม่");
 return {before,payload,counts:scoreDbCounts(payload)};
}
async function scoreDbDigest(payload){
 if(!globalThis.crypto?.subtle)throw Error("ต้องใช้ HTTPS หรือ localhost สำหรับตรวจ checksum");
 const bytes=new TextEncoder().encode(JSON.stringify(payload));
 if(bytes.length>privateBackupMax)throw Error("ข้อมูลเกิน 7 MiB ของ snapshot รุ่นนี้");
 const hash=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
 return {bytes:bytes.length,sha256:[...hash].map(x=>x.toString(16).padStart(2,"0")).join("")};
}
async function scoreDbRecord(payload){
 const counts=scoreDbCounts(payload),digest=await scoreDbDigest(payload);
 return {id:scoreDbSlot,version:1,savedAt:new Date().toISOString(),payload,counts,...digest};
}
async function verifyScoreDbRecord(record){
 if(!record||record.id!==scoreDbSlot||record.version!==1||typeof record.savedAt!=="string"||!Number.isFinite(Date.parse(record.savedAt)))throw Error("ไม่พบ snapshot หรือ schema ไม่ถูกต้อง");
 const counts=scoreDbCounts(record.payload),digest=await scoreDbDigest(record.payload);
 if(record.bytes!==digest.bytes||record.sha256!==digest.sha256||Object.keys(counts).some(k=>counts[k]!==record.counts?.[k]))throw Error("Integrity check ไม่ผ่าน");
 return {counts,...digest,savedAt:record.savedAt};
}

/* Version 2: rebuildable read-only search projection, not the live account database. */
const scoreIndexStores=["accounts","transactions","matches","templates","history"],scoreIndexMeta="searchManifest";
const scoreIndexFields=["accountId","matchId","sport","date","market"];
function scoreIndexRows(payload){
 validatePrivatePayload(payload);
 const out=Object.fromEntries(scoreIndexStores.map(k=>[k,[]]));
 const row=(store,key,fields)=>out[store].push({key:JSON.stringify(key),accountId:"",matchId:"",sport:"",date:"",market:[],name:"",source:"",model:null,real:null,...fields});
 const markets=bs=>[...new Set(bs.map(b=>b.market).filter(Boolean))].sort();
 for(const p of payload.accounts?.pairs||[]){
  row("accounts",[p.id],{accountId:p.id,date:p.openDate,name:p.name,source:"account",model:p.simOpening,real:p.realOpening});
  for(const e of p.entries){
   const fields={accountId:p.id,date:e.date,name:p.name,source:e.kind==="cash"?e.action:"score",model:e.kind==="cash"?(e.side==="sim"?e.amount:null):e.sim,real:e.kind==="cash"?(e.side==="real"?e.amount:null):e.real};
   if(e.kind==="score"){const r=e.record;Object.assign(fields,{matchId:r.matchId,sport:accountScoreSport(r),market:markets(accountScoreReview(r).bills),name:r.teamA+" – "+r.teamB});
    row("matches",["account",p.id,e.id],{...fields,source:"account reference"});
   }
   row("transactions",[p.id,e.id],fields);
  }
 }
 for(const i of payload.library.items)row("templates",["legacy",i.id],{name:i.name,sport:i.data.config[0],date:i.created.slice(0,10),source:"legacy template"});
 for(const i of payload.periodLibrary?.items||[]){const t=i.template;row("templates",["v4",i.id],{name:t.name,sport:t.config.sport,date:t.created.slice(0,10),matchId:t.fixture?.matchId||"",market:markets(t.bills),source:"V4 template"});}
 for(const i of payload.actual.items){const a=actualRecordValid(i),f={matchId:i.matchId,sport:i.data.config[0],date:i.date,name:i.teamA+" – "+i.teamB,market:markets(a.bills),source:"legacy history"};row("history",["legacy",i.id],f);row("matches",["legacy",i.id],f);}
 for(const i of payload.periodReviews?.items||[]){const t=i.template,f={matchId:i.matchId,sport:t.config.sport,date:t.fixture?.date||"",name:t.fixture?t.fixture.a+" – "+t.fixture.b:t.name,market:markets(t.bills),source:"V4 history"};row("history",["v4",i.id],f);row("matches",["v4",i.id],f);}
 return out;
}
function scoreIndexFilter(input={}){
 const store=input.store||"transactions",page=Number(input.page||1),size=Number(input.size||20);
 if(!scoreIndexStores.includes(store)||!Number.isSafeInteger(page)||page<1||page>100000||![10,20,50,100].includes(size))throw Error("ตัวกรองฐานข้อมูลไม่ถูกต้อง");
 const f={store,page,size};for(const k of ["accountId","matchId","sport","market","from","to","query"]){f[k]=String(input[k]||"").trim();if(f[k].length>200)throw Error("ตัวกรองยาวเกินกำหนด");}
 if(f.from&&!fixtureDateValid(f.from)||f.to&&!fixtureDateValid(f.to)||f.from&&f.to&&f.from>f.to)throw Error("ช่วงวันที่ไม่ถูกต้อง");
 return f;
}
function scoreIndexMatches(r,f){
 return (!f.accountId||r.accountId===f.accountId)&&(!f.matchId||r.matchId===f.matchId)&&(!f.sport||r.sport===f.sport)&&(!f.market||r.market.includes(f.market))&&(!f.from||r.date&&r.date>=f.from)&&(!f.to||r.date&&r.date<=f.to)&&(!f.query||[r.name,r.accountId,r.matchId,r.source].join(" ").toLowerCase().includes(f.query.toLowerCase()));
}
function scoreIndexPlan(f){
 for(const k of ["accountId","matchId","sport","market"])if(f[k])return {index:k,value:f[k]};
 if(f.from||f.to)return {index:"date",from:f.from||"0000-01-01",to:f.to||"9999-12-31"};
 return {index:null};
}
function upgradeScoreDb(db,tx){
 if(!db.objectStoreNames.contains(scoreDbStore))db.createObjectStore(scoreDbStore,{keyPath:"id"});
 if(!db.objectStoreNames.contains(scoreIndexMeta))db.createObjectStore(scoreIndexMeta,{keyPath:"id"});
 for(const name of scoreIndexStores){
  const store=db.objectStoreNames.contains(name)?tx.objectStore(name):db.createObjectStore(name,{keyPath:"key"});
  for(const field of scoreIndexFields)if(!store.indexNames.contains(field))store.createIndex(field,field,{multiEntry:field==="market"});
 }
}
async function scoreDbMulti(mode,names,work){
 const db=await openScoreDb();
 try{return await new Promise((resolve,reject)=>{
  const tx=db.transaction(names,mode);let result,err;
  const fail=e=>{err=e;try{tx.abort();}catch{reject(e);}};
  tx.oncomplete=()=>resolve(result);tx.onabort=()=>reject(err||tx.error||Error("IndexedDB transaction ยกเลิก"));tx.onerror=()=>{err=err||tx.error;};
  try{work(tx,v=>{result=v;},fail);}catch(e){fail(e);}
 });}finally{db.close();}
}
async function replaceScoreDb(record){
 if(record)await verifyScoreDbRecord(record);
 return scoreDbMulti("readwrite",[scoreDbStore,scoreIndexMeta,...scoreIndexStores],tx=>{
  for(const k of [scoreIndexMeta,...scoreIndexStores])tx.objectStore(k).clear();
  const store=tx.objectStore(scoreDbStore);if(record)store.put(record);else store.delete(scoreDbSlot);
 });
}
async function buildScoreIndexes(){
 const record=await readScoreDb(),verified=await verifyScoreDbRecord(record),rows=scoreIndexRows(record.payload);
 const manifest={id:"current",sha256:verified.sha256,savedAt:verified.savedAt,counts:Object.fromEntries(scoreIndexStores.map(k=>[k,rows[k].length]))};
 return scoreDbMulti("readwrite",[scoreDbStore,scoreIndexMeta,...scoreIndexStores],(tx,done,fail)=>{
  const req=tx.objectStore(scoreDbStore).get(scoreDbSlot);
  req.onsuccess=()=>{try{
   const now=req.result;if(!now||now.sha256!==manifest.sha256||now.savedAt!==manifest.savedAt||JSON.stringify(now.payload)!==JSON.stringify(record.payload))throw Error("snapshot เปลี่ยนระหว่างสร้างดัชนี");
   for(const k of scoreIndexStores){const store=tx.objectStore(k);store.clear();for(const r of rows[k])store.put(r);}
   tx.objectStore(scoreIndexMeta).put(manifest);done(manifest);
  }catch(e){fail(e);}};
 });
}
async function queryScoreIndexes(input){
 const f=scoreIndexFilter(input),plan=scoreIndexPlan(f);
 return scoreDbMulti("readonly",[scoreDbStore,scoreIndexMeta,f.store],(tx,done,fail)=>{
  const meta=tx.objectStore(scoreIndexMeta).get("current"),snap=tx.objectStore(scoreDbStore).get(scoreDbSlot);
  snap.onsuccess=()=>{try{
   if(!meta.result||!snap.result||meta.result.sha256!==snap.result.sha256||meta.result.savedAt!==snap.result.savedAt)throw Error("ยังไม่มีดัชนีของ snapshot ปัจจุบัน กรุณาสร้างดัชนี");
   const store=tx.objectStore(f.store),source=plan.index?store.index(plan.index):store;
   const range=plan.value?IDBKeyRange.only(plan.value):plan.from?IDBKeyRange.bound(plan.from,plan.to):null;
   const req=source.openCursor(range);let total=0;const rows=[];
   req.onsuccess=()=>{try{const c=req.result;if(!c){done({rows,total,page:f.page,size:f.size,manifest:meta.result,index:plan.index||"primary key"});return;}
    if(scoreIndexMatches(c.value,f)){if(total>=(f.page-1)*f.size&&rows.length<f.size)rows.push(c.value);total++;}c.continue();
   }catch(e){fail(e);}};
  }catch(e){fail(e);}};
 });
}
let scoreIndexEpoch=0;
function clearScoreIndexView(){scoreIndexEpoch++;$("scoreIndexGrid").replaceChildren();$("scoreIndexStatus").textContent="กรุณาค้นหาดัชนีของ snapshot ปัจจุบัน";}
async function refreshScoreIndexView(reset=false){
 if(scoreDbBusy)return;const token=++scoreIndexEpoch;$("scoreIndexGrid").replaceChildren();
 try{
 if(reset)$("scoreIndexPage").value=1;
 const input={store:$("scoreIndexStore").value,page:$("scoreIndexPage").value,size:$("scoreIndexSize").value};
 for(const k of ["accountId","matchId","sport","market","from","to","query"])input[k]=$("scoreIndex"+k[0].toUpperCase()+k.slice(1)).value;
 const result=await queryScoreIndexes(input);if(token!==scoreIndexEpoch)return;
 const m=n=>n===null?"—":money(n/100);
 table("scoreIndexGrid",["ชื่อ / คู่แข่งขัน","Account ID","Match ID","กีฬา","วันที่","Market","ที่มา","จำลอง / ยอดเปิด","จริงที่บันทึก / ยอดเปิด"],result.rows.map(r=>[r.name,r.accountId||"—",r.matchId||"—",r.sport||"—",r.date||"—",r.market.join(", ")||"—",r.source,m(r.model),m(r.real)]));
 $("scoreIndexStatus").textContent="snapshot "+result.manifest.savedAt+" · "+result.total+" รายการ · หน้า "+result.page+"/"+Math.max(1,Math.ceil(result.total/result.size))+" · index: "+result.index+" · ไม่ใช่ข้อมูลสด";
 }catch(e){if(token===scoreIndexEpoch)$("scoreIndexStatus").textContent=e.message;}
}
async function buildScoreIndexUI(){
 if(scoreDbBusy)return;scoreDbBusy=true;scoreDbButtons();clearScoreIndexView();
 try{const m=await buildScoreIndexes();$("scoreIndexStatus").textContent="สร้างดัชนีแล้ว: "+Object.entries(m.counts).map(([k,n])=>k+" "+n).join(" · ");}
 catch(e){$("scoreIndexStatus").textContent=e.message;}finally{scoreDbBusy=false;scoreDbButtons();}
}
function initScoreIndex(){
 $("scoreIndexBuild").addEventListener("click",buildScoreIndexUI);$("scoreIndexSearch").addEventListener("click",()=>refreshScoreIndexView(true));
 $("scoreIndexPage").addEventListener("change",()=>refreshScoreIndexView());
 for(const k of ["Store","Size","AccountId","MatchId","Sport","Market","From","To","Query"])$("scoreIndex"+k).addEventListener("input",clearScoreIndexView);
}

function openScoreDb(){
 return new Promise((resolve,reject)=>{
  if(!globalThis.indexedDB){reject(Error("เบราว์เซอร์ไม่รองรับ IndexedDB"));return;}
  const req=indexedDB.open(scoreDbName,2);let blocked=false;
  req.onupgradeneeded=()=>upgradeScoreDb(req.result,req.transaction);
  req.onblocked=()=>{blocked=true;reject(Error("ฐานข้อมูลถูกเปิดค้าง กรุณาปิดแท็บอื่น"));};
  req.onerror=()=>reject(req.error||Error("เปิดฐานข้อมูลไม่ได้"));
  req.onsuccess=()=>{const db=req.result;if(blocked){db.close();return;}db.onversionchange=()=>db.close();resolve(db);};
 });
}
async function scoreDbAction(mode,action){
 const db=await openScoreDb();
 try{return await new Promise((resolve,reject)=>{
  const tx=db.transaction(scoreDbStore,mode),store=tx.objectStore(scoreDbStore),req=action(store);let result;
  req.onsuccess=()=>{result=req.result;};
  tx.oncomplete=()=>resolve(result);
  tx.onabort=()=>reject(tx.error||req.error||Error("IndexedDB transaction ยกเลิก"));
  tx.onerror=()=>reject(tx.error||req.error||Error("IndexedDB transaction ไม่สำเร็จ"));
 });}finally{db.close();}
}
async function readScoreDb(){return scoreDbAction("readonly",store=>store.get(scoreDbSlot));}
async function writeScoreDb(record){await replaceScoreDb(record);clearScoreIndexView();}
let scoreDbPreview=null,scoreDbBusy=false;
function scoreDbStatus(t){$("scoreDbStatus").textContent=t;}
function scoreDbButtons(){for(const id of ["scoreDbPreview","scoreDbCheck","scoreDbClear","scoreDbRestorePreview","scoreDbRestoreConfirm","scoreIndexBuild","scoreIndexSearch"])$(id).disabled=scoreDbBusy;$("scoreDbCopy").disabled=scoreDbBusy||!scoreDbPreview;$("scoreDbRestoreApply").disabled=scoreDbBusy||!scoreDbRestorePreview||!$("scoreDbRestoreConfirm").checked;}
function showScoreDbCounts(id,counts,meta){
 const labels={library:"Simulation Library",actual:"Score Real รุ่นเดิม",pairs:"คู่บัญชี",entries:"รายการบัญชี",templates:"Formula Template",reviews:"Score Real History V4"};
 table(id,["คลัง / รายการ","จำนวน"],[...Object.entries(labels).map(([k,label])=>[label,counts[k]]),...(meta?[["ขนาด UTF-8 (bytes)",meta.bytes],["SHA-256",meta.sha256],["บันทึก UTC",meta.savedAt||"—"]]:[])]);
}
async function previewScoreDb(){
 if(scoreDbBusy)return;scoreDbBusy=true;scoreDbPreview=null;scoreDbButtons();$("scoreDbSourceGrid").replaceChildren();
 try{const capture=scoreDbCapture(window.localStorage),digest=await scoreDbDigest(capture.payload);scoreDbPreview=capture;showScoreDbCounts("scoreDbSourceGrid",capture.counts,digest);scoreDbStatus("ตรวจข้อมูลต้นทางผ่าน · ยังไม่เขียน IndexedDB");}
 catch(e){scoreDbStatus(e.message);}finally{scoreDbBusy=false;scoreDbButtons();}
}
async function copyScoreDb(){
 if(scoreDbBusy||!scoreDbPreview)return;
 if(!window.confirm("คัดลอก snapshot ทั้ง 5 คลังไปยัง IndexedDB? จะแทนเฉพาะสำเนา IndexedDB เดิม ไม่ลบ Local Storage"))return;
 clearScoreDbRestore();scoreDbBusy=true;scoreDbButtons();
 try{
 const capture=scoreDbPreview;
 if(privateStores().some(([key],i)=>window.localStorage.getItem(key)!==capture.before[i]))throw Error("ต้นทางเปลี่ยนหลัง Preview กรุณาตรวจใหม่");
 const record=await scoreDbRecord(capture.payload);
 if(privateStores().some(([key],i)=>window.localStorage.getItem(key)!==capture.before[i]))throw Error("ต้นทางเปลี่ยนระหว่างเตรียมสำเนา กรุณาตรวจใหม่");
 await writeScoreDb(record);
 const saved=await verifyScoreDbRecord(await readScoreDb());
 if(saved.sha256!==record.sha256)throw Error("สำเนาเปลี่ยนระหว่างตรวจ กรุณาตรวจฐานข้อมูลใหม่");
 showScoreDbCounts("scoreDbStoredGrid",saved.counts,saved);scoreDbStatus("คัดลอกและอ่านกลับตรวจ checksum ผ่าน · Local Storage เดิมไม่ถูกลบ");
 }catch(e){scoreDbStatus(e.message);}finally{scoreDbPreview=null;scoreDbBusy=false;scoreDbButtons();}
}
async function checkScoreDb(){
 if(scoreDbBusy)return;scoreDbBusy=true;scoreDbButtons();$("scoreDbStoredGrid").replaceChildren();
 try{const record=await readScoreDb();if(!record){scoreDbStatus("ยังไม่มี snapshot ใน IndexedDB");return;}
 const saved=await verifyScoreDbRecord(record);showScoreDbCounts("scoreDbStoredGrid",saved.counts,saved);
 let same=false;try{const current=scoreDbCapture(window.localStorage);same=privateStores().every(([,field])=>JSON.stringify(current.payload[field])===JSON.stringify(record.payload[field]));}catch{}
 scoreDbStatus("Integrity check ผ่าน · "+(same?"ข้อมูลตรงกับ Local Storage ปัจจุบัน":"สำเนาอาจเก่ากว่า/ต่างจาก Local Storage ปัจจุบัน"));
 }catch(e){scoreDbStatus(e.message);}finally{scoreDbBusy=false;scoreDbButtons();}
}
async function clearScoreDb(){
 if(scoreDbBusy||!window.confirm("ลบเฉพาะ snapshot ใน IndexedDB? ไม่ลบข้อมูลที่ใช้งานอยู่ใน Local Storage"))return;
 clearScoreDbRestore();scoreDbBusy=true;scoreDbButtons();
 try{await replaceScoreDb(null);clearScoreIndexView();$("scoreDbStoredGrid").replaceChildren();scoreDbStatus("ลบเฉพาะสำเนา IndexedDB แล้ว");}
 catch(e){scoreDbStatus(e.message);}finally{scoreDbBusy=false;scoreDbButtons();}
}

/* Explicit recovery from the staged copy. Destination validation may fail before recovery:
   preserve raw strings for stale checks and rollback even if Local Storage contains invalid JSON. */
async function prepareScoreDbRestore(record,storage){
 const before=privateStores().map(([key])=>storage.getItem(key));
 const saved=await verifyScoreDbRecord(record);
 if(privateStores().some(([,field])=>record.payload[field]===undefined))throw Error("snapshot ต้องมีครบ 5 คลัง");
 if(privateStores().some(([key],i)=>storage.getItem(key)!==before[i]))throw Error("ข้อมูลปลายทางเปลี่ยนระหว่างตรวจ");
 let current=null;try{current=scoreDbCounts(privatePayload(storage));}catch{}
 return {sha256:saved.sha256,savedAt:saved.savedAt,before,counts:saved.counts,current};
}
async function restoreScoreDbRecord(record,storage,preview){
 if(!preview||!Array.isArray(preview.before)||preview.before.length!==privateStores().length)throw Error("ตรวจสำเนาก่อน");
 const saved=await verifyScoreDbRecord(record);
 if(saved.sha256!==preview.sha256||saved.savedAt!==preview.savedAt)throw Error("สำเนา IndexedDB เปลี่ยนหลัง Preview กรุณาตรวจใหม่");
 if(privateStores().some(([,field])=>record.payload[field]===undefined))throw Error("snapshot ต้องมีครบ 5 คลัง");
 restorePrivatePayload(storage,record.payload,preview.before);
 const actual=scoreDbCapture(storage);
 if(privateStores().some(([,field])=>JSON.stringify(actual.payload[field])!==JSON.stringify(record.payload[field])))throw Error("อ่านกลับไม่ตรงสำเนา กรุณาตรวจคลังและไฟล์สำรอง");
 return actual.counts;
}
let scoreDbRestorePreview=null;
function clearScoreDbRestore(){
 scoreDbRestorePreview=null;$("scoreDbRestoreGrid").replaceChildren();$("scoreDbRestoreConfirm").checked=false;scoreDbButtons();
}
async function previewScoreDbRestore(){
 if(scoreDbBusy)return;clearScoreDbRestore();scoreDbBusy=true;scoreDbButtons();
 try{
 const record=await readScoreDb(),p=await prepareScoreDbRestore(record,window.localStorage);
 const labels={library:"Simulation Library",actual:"Score Real รุ่นเดิม",pairs:"คู่บัญชี",entries:"รายการบัญชี",templates:"Formula Template",reviews:"Score Real History V4"};
 table("scoreDbRestoreGrid",["คลัง","Local Storage ปัจจุบัน","สำเนาที่จะเรียกคืน"],[...Object.entries(labels).map(([k,label])=>[label,p.current?p.current[k]:"ตรวจไม่ได้",p.counts[k]]),["เวลาสำเนา UTC","—",p.savedAt],["SHA-256","—",p.sha256]]);
 scoreDbRestorePreview=p;scoreDbStatus("ตรวจสำเนาสำหรับเรียกคืนผ่าน · "+(p.current?"ยังไม่เปลี่ยนข้อมูลที่ใช้งาน":"ข้อมูลปัจจุบันตรวจสอบไม่ได้ กรุณาเก็บสำเนาดิบก่อนแทนที่"));
 }catch(e){scoreDbStatus(e.message);}finally{scoreDbBusy=false;scoreDbButtons();}
}
async function applyScoreDbRestore(){
 if(scoreDbBusy||!scoreDbRestorePreview||!$("scoreDbRestoreConfirm").checked)return;
 if(!window.confirm("แทนที่ข้อมูล Local Storage ทั้ง 5 คลังด้วยสำเนาที่ตรวจแล้ว? ไม่ใช่การรวมข้อมูล ควรมีไฟล์สำรองเดิมก่อน"))return;
 scoreDbBusy=true;scoreDbButtons();
 try{
 const preview=scoreDbRestorePreview,record=await readScoreDb();
 if(!preview||preview!==scoreDbRestorePreview)throw Error("Preview ถูกยกเลิก กรุณาตรวจใหม่");
 await restoreScoreDbRecord(record,window.localStorage,preview);
 scoreDbPreview=null;refreshRestoredScoreStores();
 scoreDbStatus("เรียกคืน Local Storage ทั้ง 5 คลังและอ่านกลับตรวจผ่าน · สำเนา IndexedDB ยังคงอยู่");
 }catch(e){scoreDbStatus(e.message);}finally{scoreDbBusy=false;clearScoreDbRestore();}
}

function initScoreDb(){
 initScoreIndex();
 $("scoreDbRestorePreview").addEventListener("click",previewScoreDbRestore);$("scoreDbRestoreConfirm").addEventListener("change",scoreDbButtons);$("scoreDbRestoreApply").addEventListener("click",applyScoreDbRestore);
 $("scoreDbPreview").addEventListener("click",previewScoreDb);$("scoreDbCopy").addEventListener("click",copyScoreDb);$("scoreDbCheck").addEventListener("click",checkScoreDb);$("scoreDbClear").addEventListener("click",clearScoreDb);
 window.addEventListener("storage",e=>{if(e.key===null||privateStores().some(([key])=>key===e.key)){scoreDbPreview=null;clearScoreDbRestore();}});
 scoreDbButtons();
}

let importGeneration=0;
$("file").addEventListener("change",()=>{importGeneration++;pending=null;$("apply").disabled=true;$("previewBox").replaceChildren();$("auditBox").replaceChildren();$("status").textContent="เลือกไฟล์แล้ว กด Preview";});
$("preview").addEventListener("click",async()=>{const token=++importGeneration;pending=null;$("apply").disabled=true;$("previewBox").replaceChildren();$("auditBox").replaceChildren();try{const f=$("file").files[0];if(!f||!/\.(xlsx|csv)$/i.test(f.name)||f.size>12*1024*1024)throw Error("เลือกไฟล์ .xlsx หรือ CSV snapshot ขนาดไม่เกิน 12 MB");$("status").textContent="กำลังตรวจไฟล์…";const sheets=/\.csv$/i.test(f.name)?decodeSnapshotCsv(await f.text()):await readWorkbook(f);if(token!==importGeneration)return;showPreview(sheets);const mapped=mapWorkbook(sheets);const report=reconcileWorkbook(sheets,mapped);showAudit(report);if(report.tests.some(t=>!t.pass))throw Error("Reference TEST_CASES ไม่ผ่าน — กรุณาตรวจข้อมูลก่อนนำเข้า");pending=mapped;raw=sheets;$("status").textContent="พบครบ 8 Sheet • 8 Bills • 30 Scenarios • 12 Test Cases\nตรวจข้อมูลผ่าน — ตรวจ Import reconciliation ก่อนยืนยันแทนข้อมูลจำลองในหน้านี้";$("apply").disabled=false;}catch(e){if(token===importGeneration)$("status").textContent="นำเข้าไม่ได้: "+e.message;}});
$("apply").addEventListener("click",()=>{if(!pending)return;state=pending;pending=null;clearLibrarySelection();$("apply").disabled=true;$("status").textContent="นำเข้าแล้ว • คำนวณผลใหม่จากข้อมูลที่กรอก ไม่ใช้สูตร Excel ที่ฝังมา";render();});
$("reset").addEventListener("click",()=>{importGeneration++;state=defaults();pending=null;raw=null;clearLibrarySelection();$("file").value="";$("previewBox").replaceChildren();$("auditBox").replaceChildren();$("apply").disabled=true;$("status").textContent="คืนค่าตัวอย่างแล้ว";render();});
$("export").addEventListener("click",()=>{const quote=v=>'"'+String(v??"").replace(/^[\s]*[=+@-]/,m=>"'"+m).replaceAll('"','""')+'"';let rows=[["No.","Score",...state.bets.map(b=>b[0]),"Net P/L"],...last.map(r=>[r.id,r.score,...r.out,r.net])];const csv="\ufeff"+rows.map(r=>r.map(v=>typeof v==="number"?String(v):quote(v)).join(",")).join("\r\n"),url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"})),a=el("a");a.href=url;a.download="score-simulation-results.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});$("snapshotCsv").addEventListener("click",downloadSnapshot);$("snapshotExcel").addEventListener("click",downloadExcelSnapshot);render();initLibrary();initActual();initFixtureBridge();initMulti();initPrivateBackup();initAccounts();initAdvanced();initMultiPeriod();initMpLibrary();initMpFixture();initMpReview();initMpReviewHistory();initScoreDb();