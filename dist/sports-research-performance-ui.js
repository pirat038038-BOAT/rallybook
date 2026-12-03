(()=>{'use strict';
const P=window.RallybookResearchPerformance,$=id=>document.getElementById('perf-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
let rows=[],epoch=0,controller=null;
window.RallybookResearchPerformanceSample=()=>rows.length&&$('scope').value?{sport:$('sport').value,scope:$('scope').value,rows:rows.slice()}:null;
$('before').value=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
function option(host,value,label){const o=el('option',label,host);o.value=value}
function clearOutput(){$('summary').replaceChildren();$('chart').replaceChildren();$('h2h').replaceChildren()}
function reset(){epoch++;controller?.abort();rows=[];for(const k of ['scope','a','b'])$(k).replaceChildren();$('run').disabled=true;window.dispatchEvent(new Event('rallybook:performance-sample-changed'));clearOutput();$('status').textContent='เลือกกีฬาแล้วกดโหลด'}
function choices(){window.dispatchEvent(new Event('rallybook:performance-sample-changed'));clearOutput();const ps=P.participants(rows,$('scope').value);for(const k of ['a','b']){$(k).replaceChildren();for(const p of ps)option($(k),p.id,p.name+' · '+p.id+' ('+p.n+')')}if(ps.length>1)$('b').selectedIndex=1;$('run').disabled=ps.length<2}
async function load(){reset();const token=epoch,sport=$('sport').value;
 try{let result;if(sport==='tennis'){const sample=window.RallybookResearchTennisSample?.();if(!sample)throw Error('โหลดคลังใน Tennis Elo ให้ครบก่อน');result=P.fromTennis(sample.days)}
 else{controller=new AbortController();const active=controller,timer=setTimeout(()=>active.abort(),60000);$('status').textContent='กำลังอ่านคลังผลเดิม';try{result=P.fromSports(await window.RallybookResearchArchiveReader('sports-detail/'+sport+'/history.json.gz',active.signal),sport)}finally{clearTimeout(timer)}}
 if(token!==epoch)return;rows=result.rows;for(const s of P.scopes(rows))option($('scope'),s.key,s.provider+' / '+s.gender+' / '+s.discipline+' ('+s.n+')');
 $('status').textContent='ผลที่ผ่าน '+rows.length+' · ตัด ID ซ้ำ '+result.duplicates+' · ไม่เข้าเกณฑ์ '+result.excluded+' · ข้อมูลย้อนหลังที่มีเท่านั้น';choices()
 }catch(e){if(token===epoch)$('status').textContent=e.message}}
function table(host,heads,values){host.replaceChildren();const wrap=el('div',undefined,host);wrap.className='scroll';const t=el('table',undefined,wrap),h=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);for(const row of values){const tr=el('tr',undefined,b);row.forEach(v=>el('td',String(v??'—'),tr))}}
function draw(){clearOutput();try{const a=$('a').value,b=$('b').value,r=P.analyze(rows,{scope:$('scope').value,a,b,before:$('before').value,n:Number($('n').value),surface:$('sport').value==='tennis'?$('surface').value:''});
 const values=[['ฟอร์ม A',r.a],['ฟอร์ม B',r.b],['H2H A',r.h2hA],['H2H B',r.h2hB]];
 table($('summary'),['ขอบเขต','Match','ชนะ','เสมอ','แพ้','ชนะ %'],values.map(([k,v])=>[k,v.n,v.w,v.d,v.l,v.winPct===null?'—':v.winPct.toFixed(2)+'%']));
 for(const [k,v] of values){const line=el('div',undefined,$('chart'));line.className='barrow';el('span',k,line);const track=el('div',undefined,line);track.className='track';track.style.display='flex';for(const [n,color] of [[v.w,'#2563eb'],[v.d,'#b69a39'],[v.l,'#dc2626']]){if(!n||!v.n)continue;const bar=el('div',undefined,track);bar.className='bar';bar.style.width=(100*n/v.n)+'%';bar.style.background=color;bar.title=String(n)}el('b',v.winPct===null?'—':v.winPct.toFixed(1)+'%',line)}
 table($('h2h'),['วันที่อ้างอิง','ฝ่าย A ต้นทาง','ฝ่าย B ต้นทาง','ผู้ชนะ','Score','Match ID'],r.h2h.slice(0,100).map(m=>[m.date,m.a,m.b,m.winner==='draw'?'เสมอ':m.winner===1?m.a:m.b,m.score||'—',m.id]));
 el('p','ตาราง H2H แสดงสูงสุด 100 แถว · สรุปใช้ทุกแถวในขอบเขต', $('h2h'));
 }catch(e){el('p',e.message,$('summary'))}}
$('sport').onchange=reset;$('scope').onchange=choices;$('load').onclick=load;$('run').onclick=draw;
for(const k of ['a','b','before','n','surface'])$(k).onchange=clearOutput;
window.addEventListener('rallybook:tennis-sample-changed',()=>{if($('sport').value==='tennis')reset()});reset();
})();