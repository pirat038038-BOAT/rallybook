(()=>{
'use strict';
const $=id=>document.getElementById(id),index=window.ResearchArchiveIndex;
const labels={tennis:'เทนนิส',badminton:'แบดมินตัน',tabletennis:'เทเบิลเทนนิส',snooker:'สนุกเกอร์',chess:'หมากรุก',mma:'MMA',boxing:'มวยสากล',muaythai:'มวยไทย',football:'ฟุตบอล',futsal:'ฟุตซอล',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',beachvolleyball:'วอลเลย์บอลชายหาด',baseball:'เบสบอล',hockey:'ฮอกกี้น้ำแข็ง',americanfootball:'อเมริกันฟุตบอล',handball:'แฮนด์บอล',rugby:'รักบี้',cricket:'คริกเก็ต'};
const markets={'1x2':'1X2',ml:'ML',ah:'A/H',ou:'O/U',dc:'DC'};
const fmt=i=>i.toLocaleString('en-US'),measure=(n,d)=>n?fmt(n)+' · '+(100*n/d).toFixed(1)+'%':'—';
const append=(node,tag,text)=>{const el=document.createElement(tag);el.textContent=text;node.append(el);return el};
const initial=new URLSearchParams(location.search);
for(const [s,name] of Object.entries(labels))$('sportFilter').add(new Option(name,s));
$('asOf').textContent=window.ResearchArchiveDate;
const entries=Object.entries(index).flatMap(([sport,rows])=>rows.map(x=>({...x,sport})));
const count=key=>Object.values(index).filter(rows=>rows.some(x=>x[key])).length;
for(const [title,n] of [['ชนิดกีฬา',Object.keys(index).length],['มีสกอร์รายช่วง',count('periods')],['มีราคาย้อนหลัง',count('priced')],['เทียบราคาเปิด–ปิดได้',count('paired')]]){
 const tile=append($('figuresSummary'),'div','');
 append(tile,'span',title);append(tile,'b',n+' กีฬา');
}
function draw(){
 const sport=$('sportFilter').value,need=$('need').value;
 history.replaceState(null,'','?'+new URLSearchParams({sport,need}));
 const list=entries.filter(x=>(!sport||x.sport===sport)&&(!need||x.markets.includes(need)||['periods','paired','priced'].includes(need)&&x[need]));
 $('totals').textContent=list.length?'พบ '+list.length+' แหล่งใน '+new Set(list.map(x=>x.sport)).size+' กีฬา':'ยังไม่มีข้อมูลที่ยืนยันได้ในเงื่อนไขนี้ ลองเลือกทุกแหล่ง';
 const body=$('sourceGrid').tBodies[0];body.replaceChildren();
 const csv=[['กีฬา','แหล่ง','วันแรก','วันล่าสุด','ผลจบ','รายช่วง','รายช่วง (%)','มีราคา','มีราคา (%)','คู่เปิดปิด','คู่เปิดปิด (%)','ตลาด','ตัวอย่าง','ลิงก์']];
 for(const r of list){
  const row=body.insertRow(),name=labels[r.sport],market=r.markets.map(x=>markets[x]).join(' · ');
  row.insertCell().textContent=name;
  const link=append(row.insertCell(),'a',r.provider);
  const params=new URLSearchParams({sport:r.sport,pack:r.pack,provider:r.provider,team:r.sample});
  if(r.examples[need])for(const [k,v] of Object.entries(r.examples[need]))params.set(k,v);
  link.href='research-player.html?'+params;
  for(const v of [r.start+' – '+r.end,fmt(r.n),measure(r.periods,r.n),measure(r.priced,r.n),measure(r.paired,r.n),market||'—'])row.insertCell().textContent=v;
  csv.push([name,r.provider,r.start,r.end,r.n,...[r.periods,r.priced,r.paired].flatMap(x=>[x,(100*x/r.n).toFixed(2)]),market,r.name,link.href]);
 }
 $('download').disabled=!list.length;
 $('download').onclick=()=>{
  const safe=v=>'"'+String(v).replace(/^\s*[=+@-]/,"'$&").replaceAll('"','""')+'"';
  const text=csv.map(r=>r.map(safe).join(',')).join('\r\n');
  const a=document.createElement('a');a.download='rallybook-sources.csv';
  a.href=URL.createObjectURL(new Blob(['\ufeff',text],{type:'text/csv;charset=utf-8'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
 };
}
for(const [id,key] of [['sportFilter','sport'],['need','need']]){
 if([...$(id).options].some(o=>o.value===initial.get(key)))$(id).value=initial.get(key);
 $(id).onchange=draw;
}
draw();
const links=[
 ['TVEvents / Live2Sport · CC BY 4.0','https://www.kaggle.com/datasets/nazarini/2026-global-multi-sport-results-odds-and-tv-rights','ผลจบและราคาตลาดรวมปี 2026 · คัดแถวและปรับรูปแบบจากชุดสาธารณะ'],
 ['dissfya · ATP','https://www.kaggle.com/datasets/dissfya/atp-tennis-2000-2023daily','เทนนิสชาย · ราคาที่ไม่ระบุช่วงบันทึก'],
 ['nflverse','https://github.com/nflverse/nflverse-data/releases/tag/schedules','ผล NFL เส้นต่อรองและราคาสองฝั่งจากตารางฤดูกาล'],
 ['SportsDataverse','https://github.com/sportsdataverse/sportsdataverse-data/releases','บาสเกตบอล NBA และ WNBA ย้อนหลัง'],
 ['Cricsheet','https://cricsheet.org/downloads/','คริกเก็ต ODI และ T20I · ประวัติการส่งลูก'],
 ['Lichess','https://database.lichess.org/#broadcasts','หมากรุก · ผลแข่งขันแบบ PGN และ Elo ตามรายการ'],
 ['CitoAPI','https://huggingface.co/datasets/aidancoit9203/mma-betting-odds-multi-promotion','ราคามวยจากหลายผู้ให้บริการ มีข้อมูลที่บันทึกหลังแข่ง'],
 ['The Odds API','https://the-odds-api.com/liveapi/guides/v4/','สมัครแพ็กเกจฟรีเพื่อดูราคาปัจจุบันตามโควตา ข้อมูลย้อนหลังต้องใช้แผนชำระเงิน'],
 ['OddsPapi','https://oddspapi.io/us/pricing','สมัครแผนฟรีและตรวจสิทธิ์แต่ละตลาดก่อนเก็บข้อมูล'],
 ['API-SPORTS','https://api-sports.io/','แผนฟรีมีโควตารายวัน ฤดูกาลและรายการขึ้นกับชนิดกีฬา'],
 ['CollegeFootballData','https://collegefootballdata.com/api-tiers','แหล่งเสริมอเมริกันฟุตบอลมหาวิทยาลัย ต้องขอคีย์'],
 ['CollegeBasketballData','https://collegebasketballdata.com/api-tiers','บาสเกตบอลมหาวิทยาลัย สมัครใช้โควตาร่วมกับ CollegeFootballData'],
 ['CricketData','https://cricketdata.org/pricing/','ข้อมูลคริกเก็ต แผนฟรีจำกัดคำขอต่อวัน']
];
for(const [name,url,note] of links){
 const p=append($('freeList'),'p',''),link=append(p,'a',name);
 link.href=url;link.target='_blank';link.rel='noopener noreferrer';p.append(' · '+note);
}
})();
