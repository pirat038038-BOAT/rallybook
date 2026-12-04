"use strict";
// Coscia (2024), Tables 1, 2, 3(a), and Supporting Information Table 1.
// CC BY 4.0; translated labels and reordered. No invented scores.
// Columns: Thai label, match count, PageRank AUC, Elo AUC, Naive AUC, league count.
const sports=[
["เบสบอล",44065,.5723,.5632,.5744,3],
["ไอซ์ฮอกกี้",65595,.6086,.5998,.6151,6],
["อเมริกันฟุตบอล",5889,.6432,.6579,.6602,1],
["คริกเก็ต",3986,.6628,.6497,.6599,3],
["ฟุตบอล",70802,.7065,.7181,.7260,11],
["บาสเกตบอล",80631,.7078,.7203,.7216,12],
["รักบี้",12405,.7170,.7149,.7268,5],
["วอลเลย์บอล",9918,.7643,.7884,.7878,4],
["แฮนด์บอล",17852,.8013,.8174,.8209,4]
];
const leagues=[
[1,"แฮนด์บอล","สเปน",.8233],[2,"แฮนด์บอล","เยอรมนี",.8211],
[3,"บาสเกตบอล","ลิทัวเนีย",.7998],[4,"วอลเลย์บอล","รัสเซีย",.7869],
[5,"บาสเกตบอล","กรีซ",.7865],[45,"คริกเก็ต","นานาชาติ",.5967],
[46,"ไอซ์ฮอกกี้","สหรัฐอเมริกา",.5859],[47,"เบสบอล","สหรัฐอเมริกา",.5772],
[48,"เบสบอล","เกาหลีใต้",.5713],[49,"เบสบอล","ญี่ปุ่น",.5485]
];
function sortedSports(model,order){if(![2,3,4].includes(model)||!["asc","desc"].includes(order))throw Error("Invalid model/order");return [...sports].sort((a,b)=>(a[model]-b[model])*(order==="asc"?1:-1))}
function leagueRows(sport){return leagues.filter(r=>!sport||r[1]===sport)}
const totalMatches=()=>sports.reduce((sum,r)=>sum+r[1],0);
const $=id=>document.getElementById(id), ns="http://www.w3.org/2000/svg";
function el(tag,txt){const e=document.createElement(tag);if(txt!==undefined)e.textContent=txt;return e}
function svgNode(tag,attrs,txt){const e=document.createElementNS(ns,tag);Object.entries(attrs).forEach(([k,v])=>e.setAttribute(k,String(v)));if(txt!==undefined)e.textContent=txt;return e}
function row(body,values){const tr=el("tr");values.forEach(v=>tr.append(el("td",v)));body.append(tr)}
function renderSports(){const model=Number($("model").value),data=sortedSports(model,$("order").value),body=$("sports"),svg=$("chart");body.replaceChildren();svg.replaceChildren();
svg.append(svgNode("title",{},"AUC ตามแบบจำลองที่เลือก – ไม่ใช่อัตราชนะ"));
for(const t of [0,.25,.5,.75,1]){const x=220+570*t;svg.append(svgNode("line",{x1:x,x2:x,y1:16,y2:378,stroke:t===.5?"#8b6238":"#d9e4dc","stroke-dasharray":t===.5?"5 4":"none"}));svg.append(svgNode("text",{x,y:400,"text-anchor":"middle","font-size":12,fill:"#345446"},t.toFixed(2)))}
data.forEach((r,i)=>{const y=24+i*39;svg.append(svgNode("text",{x:205,y:y+17,"text-anchor":"end",fill:"#183b30","font-size":14},r[0]));svg.append(svgNode("rect",{x:220,y,width:r[model]*570,height:25,rx:4,fill:"#38735b"}));svg.append(svgNode("text",{x:228+r[model]*570,y:y+18,fill:"#183b30","font-size":13},r[model].toFixed(4)));row(body,[r[0],r[1].toLocaleString("en-US"),r[5],...r.slice(2,5).map(v=>v.toFixed(4))])});}
function renderLeagues(){const b=$("leagues");b.replaceChildren();for(const r of leagueRows($("leagueFilter").value))row(b,[r[0],r[1],r[2],r[3].toFixed(4)])}
function init(){ $("matches").textContent=totalMatches().toLocaleString("en-US");for(const sport of new Set(leagues.map(r=>r[1]))){const o=el("option",sport);o.value=sport;$("leagueFilter").append(o)}$("model").addEventListener("change",renderSports);$("order").addEventListener("change",renderSports);$("leagueFilter").addEventListener("change",renderLeagues);renderSports();renderLeagues()}

// Coscia 2024 Tables 1, 2, 5, 6. Label, teams, seasons, home advantage,
// AUC trend, p threshold, reported R², home trend, p threshold, reported R², raw data access.
const detail=[
["เบสบอล",52,37,.5148,"↑","<0.05",.27,"↓","<0.01",.47,"restricted"],
["ไอซ์ฮอกกี้",134,130,.5633,"—","—",.13,"↓","<0.001",.86,"restricted"],
["อเมริกันฟุตบอล",32,22,.5526,"—","—",.08,"↓","<0.001",.42,"restricted"],
["คริกเก็ต",96,61,.5837,"↓","<0.01",.34,"—","—",-.04,"open"],
["ฟุตบอล",483,308,.6418,"↑","<0.001",.43,"↓","<0.001",.77,"open"],
["บาสเกตบอล",390,246,.6405,"—","—",.00,"↓","<0.001",.44,"open"],
["รักบี้",102,113,.6938,"—","—",.01,"—","—",-.02,"open"],
["วอลเลย์บอล",110,54,.5421,"↑","<0.01",.38,"↓","<0.001",.74,"restricted"],
["แฮนด์บอล",148,83,.6146,"↓","<0.01",.31,"↓","<0.001",.73,"restricted"]
];
const homeLeagues=[
[1,"รักบี้","ฝรั่งเศส",.7976],[2,"บาสเกตบอล","กรีซ",.7057],
[3,"รักบี้","URC",.7010],[4,"บาสเกตบอล","Adriatic",.6856],[5,"ฟุตบอล","กรีซ",.6854],
[45,"ไอซ์ฮอกกี้","สหรัฐอเมริกา",.5244],[46,"วอลเลย์บอล","โปแลนด์",.5213],
[47,"เบสบอล","สหรัฐอเมริกา",.5210],[48,"เบสบอล","ญี่ปุ่น",.5097],[49,"เบสบอล","เกาหลีใต้",.5089]
];
const extraSports=[["เทนนิส","separate"],["แบดมินตัน","separate"],["ฟุตซอล","unknown"],["วอลเลย์บอลชายหาด","unknown"],["เทเบิลเทนนิส","unknown"],["สนุกเกอร์","unknown"],["หมากรุก","unknown"]];
const doi="https://doi.org/10.1140/epjds/s13688-024-00448-3";
const scope="1996–2023; male leagues; draws excluded; historical model estimates, not betting outcomes";
function coverageRows(filter){const a=sports.map(r=>({sport:r[0],status:"main",access:detail.find(d=>d[0]===r[0])[10],count:r[5],shown:leagueRows(r[0]).length})).concat(extraSports.map(r=>({sport:r[0],status:r[1],access:null,count:null,shown:null})));return a.filter(r=>!filter||r.status===filter)}
function homeSorted(){return [...detail].sort((a,b)=>b[3]-a[3])}
function percent(x){return (x*100).toFixed(2)+"%"}
function renderHome(){const svg=$("homeChart"),body=$("homeRows"),b=$("homeLeagues");svg.replaceChildren();body.replaceChildren();b.replaceChildren();svg.append(svgNode("title",{},"Home Advantage ของทีมอันดับเท่ากัน ตามงานวิจัย"));
for(const t of [0,.25,.5,.75,1]){const x=220+570*t;svg.append(svgNode("line",{x1:x,x2:x,y1:16,y2:378,stroke:t===.5?"#8b6238":"#d9e4dc","stroke-dasharray":t===.5?"5 4":"none"}));svg.append(svgNode("text",{x,y:400,"text-anchor":"middle","font-size":12,fill:"#345446"},percent(t)))}
homeSorted().forEach((r,i)=>{const y=24+i*39;svg.append(svgNode("text",{x:205,y:y+17,"text-anchor":"end",fill:"#183b30","font-size":14},r[0]));svg.append(svgNode("rect",{x:220,y,width:r[3]*570,height:25,rx:4,fill:"#457b88"}));svg.append(svgNode("text",{x:228+r[3]*570,y:y+18,fill:"#183b30","font-size":13},percent(r[3])));row(body,[r[0],percent(r[3]),r[1],r[2]])});
homeLeagues.forEach(r=>row(b,[r[0],r[1],r[2],percent(r[3])]))}
function renderTrends(){const b=$("trendRows");b.replaceChildren();detail.forEach(r=>row(b,[r[0],r[4],r[5],r[6].toFixed(2),r[7],r[8],r[9].toFixed(2)]))}
function renderCoverage(){const b=$("coverageRows");b.replaceChildren();coverageRows($("coverageFilter").value).forEach(r=>row(b,[r.sport,({main:"งานหลัก",separate:"งานเฉพาะกีฬา",unknown:"ยังไม่ประเมิน"})[r.status],r.access==="open"?"เปิดเผยบางส่วน":r.access==="restricted"?"จำกัดสิทธิ์":"ไม่เกี่ยวข้อง/ไม่ทราบ",r.count??"—",r.shown??"—",r.status==="main"?(r.shown<r.count?"ตรวจหลักฐาน AUC กลุ่มที่เหลือ":"ตรวจขอบเขตและช่วงฤดูกาล"):r.status==="separate"?"คงแยกตัวชี้วัด":"รวบรวมงานที่ตรวจสอบได้"]))}
function csvText(rows){return "\uFEFF"+rows.map(r=>r.map(x=>'"'+String(x??"").replace(/"/g,'""')+'"').join(",")).join("\r\n")}
function sportExportRows(){return [["Sport","Matches","Teams","Seasons","Leagues","PageRank AUC","Elo AUC","Naive AUC","Home advantage fraction","AUC trend","AUC p threshold","AUC reported R2","Home trend","Home p threshold","Home reported R2","Raw access","DOI","Source tables","Scope"],...sports.map(r=>{const d=detail.find(x=>x[0]===r[0]);return [r[0],r[1],d[1],d[2],r[5],...r.slice(2,5),d[3],...d.slice(4),doi,"1,2,5,6; supplement 1",scope]})]}
function leagueExportRows(){return [["Source rank","Sport","Country/group","Metric","Value","DOI","Source table","Scope"],...leagues.map(r=>[...r.slice(0,3),"PageRank AUC",r[3],doi,"3(a)",scope]),...homeLeagues.map(r=>[...r.slice(0,3),"Home advantage fraction",r[3],doi,"3(b)",scope])]}
function downloadEvidence(rows,name){const url=URL.createObjectURL(new Blob([csvText(rows)],{type:"text/csv;charset=utf-8"})),a=el("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);$("exportStatus").textContent="สร้างไฟล์ "+name+" แล้ว"}
function initExtended(){renderHome();renderTrends();renderCoverage();$("coverageFilter").addEventListener("change",renderCoverage);$("exportSport").addEventListener("click",()=>downloadEvidence(sportExportRows(),"rallybook-research-sports.csv"));$("exportLeague").addEventListener("click",()=>downloadEvidence(leagueExportRows(),"rallybook-research-leagues.csv"))}
if(typeof document!=="undefined"){init();initExtended();}
