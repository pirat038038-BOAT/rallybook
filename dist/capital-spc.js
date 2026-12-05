"use strict";
// Exploratory attribute SPC. No estimates without an explicit reference period and assumptions.
function spcInput(s,mode,topic,from,to,pText,now=today()){
 if(!["p","u"].includes(mode)||!own(INCIDENT_TOPICS,topic)||!monthOK(from)||!monthOK(to)||from>to||to>=now.slice(0,7)||monthIndex(to)-monthIndex(from)>119)throw Error("เลือกช่วงเดือนปิดไม่เกิน 120 เดือน");
 const periods=Array.from({length:monthIndex(to)-monthIndex(from)+1},(_,i)=>monthAt(from,i));
 if(mode==="u"){const rows=periods.map(period=>{const r=exposureMonth(s,topic,period);return{period,n:r.usable?r.e.exposure:null,k:r.usable?r.count:null,unit:r.e?.unit,scope:r.e?.scope}});const known=rows.filter(r=>r.n!==null);if(known.some(r=>r.unit!==known[0].unit||r.scope!==known[0].scope))throw Error("หน่วยหรือขอบเขต U Chart ไม่ตรงกัน");return rows}
 if(typeof pText!=="string"||pText.length>50000)throw Error("ข้อมูล P Chart เกินขนาด");
 const map=new Map();for(const line of pText.split(/\r?\n/).map(v=>v.trim()).filter(Boolean)){const a=line.split(/[\t,]/).map(v=>v.trim());if(a.join(",")==="month,n,affected")continue;const [period,n,k]=a;if(a.length!==3||!monthOK(period)||period>=now.slice(0,7)||!(/^\d+$/.test(n)&&/^\d+$/.test(k))||!Number.isSafeInteger(+n)||+n<1||+n>1e9||!Number.isSafeInteger(+k)||+k<0||+k>+n||map.has(period))throw Error("P Chart: แถวผิดหรือเดือนซ้ำ: "+line.slice(0,60));map.set(period,{period,n:+n,k:+k})}
 return periods.map(period=>map.get(period)||{period,n:null,k:null})
}
function spcCompute(rows,mode,baseEnd,attested){
 if(!["p","u"].includes(mode)||!monthOK(baseEnd)||!Array.isArray(rows)||!rows.length||rows.length>120||rows.some((r,i)=>!monthOK(r.period)||i&&r.period!==monthAt(rows[i-1].period,1)||!(r.n===null&&r.k===null||Number.isSafeInteger(r.n)&&r.n>0&&Number.isSafeInteger(r.k)&&r.k>=0&&(mode==="u"||r.k<=r.n))))throw Error("ข้อมูล SPC ไม่ถูกต้อง");
 const base=rows.filter(r=>r.period<=baseEnd),monitor=rows.filter(r=>r.period>baseEnd);
 if(!base.length||base.at(-1).period!==baseEnd||!monitor.length)throw Error("กำหนดเดือนสิ้นสุดฐานภายในช่วง และมีเดือนติดตามหลังฐาน");
 const data=rows.map(r=>({...r,phase:r.period<=baseEnd?"baseline":"monitor",rate:r.n===null?null:r.k/r.n,cl:null,lcl:null,ucl:null,signal:"—"}));
 const fail=reason=>({rows:data,ready:false,reason,center:null,dispersion:null,signals:0});
 if(!attested)return fail("ต้องยืนยันสมมติฐานและหลักฐานด้วยตนเอง");
 if(base.length<20||base.some(r=>r.n===null))return fail("เกณฑ์ต้นแบบ: ฐานอย่างน้อย 20 เดือนต่อเนื่องและข้อมูลครบ");
 const center=base.reduce((a,r)=>a+r.k,0)/base.reduce((a,r)=>a+r.n,0);
 if(center<=0||mode==="p"&&center>=1)return fail("ฐานเป็น 0 หรือ P เป็น 1 ไม่ใช้เส้น 3 sigma");
 const variance=mode==="p"?center*(1-center):center;
 const adequate=r=>r.n!==null&&r.n*center>=5&&(mode==="u"||r.n*(1-center)>=5);
 if(base.some(r=>!adequate(r)))return fail("จำนวนคาดหมายในฐานน้อยกว่า 5 ไม่ใช้การประมาณปกติ");
 const lim=r=>{const d=3*Math.sqrt(variance/r.n);return[Math.max(0,center-d),mode==="p"?Math.min(1,center+d):center+d]};
 const dispersion=base.reduce((a,r)=>a+(r.k-r.n*center)**2/(r.n*variance),0)/(base.length-1);
 if(!Number.isFinite(dispersion)||dispersion<.5||dispersion>2)return {...fail("ดัชนีการกระจาย Pearson นอกช่วงคัดกรอง 0.5–2; ทบทวนโมเดล"),dispersion};
 if(base.some(r=>{const [l,u]=lim(r);return r.k/r.n<l||r.k/r.n>u}))return {...fail("พบจุดฐานนอกเส้นทดลอง ต้องทบทวนฐานก่อน"),dispersion};
 let signals=0;for(const r of data){if(!adequate(r)){r.signal=r.n===null?"ขาดข้อมูล":"จำนวนคาดหมายต่ำ";continue}const [l,u]=lim(r);r.cl=center;r.lcl=l;r.ucl=u;r.signal=r.rate>u?"เหนือ UCL":r.rate<l?"ใต้ LCL":"ในเส้น";if(r.phase==="monitor"&&r.signal!=="ในเส้น")signals++}
 return{rows:data,ready:true,reason:"เส้นทดลองตามสมมติฐานที่ผู้ใช้ยืนยัน ไม่ใช่หลักฐานกระบวนการคงที่",center,dispersion,signals};
}
function spcCsv(x,mode,topic){return [["chart_type","risk_id","month","phase","exposure","count","rate_per_100","cl_per_100","lcl_per_100","ucl_per_100","signal","limits_available","reason","baseline_dispersion"],...x.rows.map(r=>[mode,topic,r.period,r.phase,r.n,r.k,...["rate","cl","lcl","ucl"].map(k=>r[k]===null?null:r[k]*100),r.signal,x.ready,x.reason,x.dispersion])]}
let spcState=null;
function spcText(v){return v===null||v===undefined?"—":rateText(v*100)}
function spcGraph(rows){const b=$("spcGraph");b.replaceChildren();const a=rows.slice(-36),w=Math.max(900,a.length*112+110);b.setAttribute("viewBox","0 0 "+w+" 300");b.style.minWidth=w+"px";if(!a.length)return;const max=Math.max(.000001,...a.flatMap(r=>[r.rate??0,r.ucl??0])),x=i=>65+i*(w-130)/Math.max(1,a.length-1),y=v=>235-175*v/max;
 for(const [k,color,offset] of [["ucl","#b84c46",-12],["cl","#708579",14],["lcl","#a65e39",14],["rate","#527a95",-10]])a.forEach((r,i)=>{if(r[k]===null)return;if(i&&a[i-1][k]!==null)b.append(svg("line",{x1:x(i-1),x2:x(i),y1:y(a[i-1][k]),y2:y(r[k]),stroke:color,"stroke-width":k==="rate"?2:1}));const c=k==="rate"&&r.phase==="monitor"&&["เหนือ UCL","ใต้ LCL"].includes(r.signal)?"#b84c46":color;b.append(svg("circle",{cx:x(i),cy:y(r[k]),r:k==="rate"?4:2,fill:c}));if(k==="rate")b.append(svg("text",{x:x(i),y:y(r[k])+offset,"text-anchor":"middle","font-size":11,fill:c},spcText(r[k])))});
 a.forEach((r,i)=>b.append(svg("text",{x:x(i),y:270,"text-anchor":"middle","font-size":10},r.period)));b.append(svg("text",{x:65,y:289,"font-size":11},"น้ำเงิน = อัตรา · เทา = CL · แดง = UCL/จุดนอกเส้น · น้ำตาล = LCL (ต่อ 100 หน่วย)"))}
function clearSPC(){spcState=null;$("spcExport").disabled=true;$("spcRows").replaceChildren();spcGraph([]);for(const id of ["spcCenter","spcDispersion","spcSignals"])put(id,"—");put("spcNotice","ยังไม่มีผล / ข้อมูลเปลี่ยน ให้คำนวณใหม่")}
function runSPC(){clearSPC();try{const mode=$("spcMode").value,topic=$("spcTopic").value,rows=spcInput(state,mode,topic,$("spcFrom").value,$("spcTo").value,$("spcPData").value),x=spcCompute(rows,mode,$("spcBaseEnd").value,$("spcAttest").checked);spcState={x,mode,topic};for(const r of x.rows)row($("spcRows"),[r.period,r.phase,r.n??"—",r.k??"—",spcText(r.rate),spcText(r.cl),spcText(r.lcl),spcText(r.ucl),r.signal]);put("spcCenter",spcText(x.center));put("spcDispersion",rateText(x.dispersion));put("spcSignals",x.ready?x.signals:"—");put("spcNotice",x.reason);spcGraph(x.rows);$("spcExport").disabled=false}catch(e){put("spcNotice",e.message)}}
function invalidateSPC(){if(!$("spcAttest"))return;$("spcAttest").checked=false;clearSPC()}
function resetSPC(){if(!$("spcMode"))return;$("spcMode").value="u";$("spcTopic").value="FIN-C01";for(const k of ["spcFrom","spcTo","spcBaseEnd","spcPData"])$(k).value="";$("spcAttest").checked=false;clearSPC()}
function initSPC(){resetSPC();for(const k of ["spcMode","spcTopic","spcFrom","spcTo","spcBaseEnd","spcPData","spcAttest"])$(k).addEventListener("input",k==="spcAttest"?clearSPC:invalidateSPC);$("spcRun").addEventListener("click",runSPC);$("spcExport").addEventListener("click",()=>{if(spcState)download(csvText(spcCsv(spcState.x,spcState.mode,spcState.topic)),"rallybook-spc.csv","text/csv;charset=utf-8")})}
if(typeof document!=="undefined")initSPC();
