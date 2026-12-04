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
if(typeof document!=="undefined")init();
