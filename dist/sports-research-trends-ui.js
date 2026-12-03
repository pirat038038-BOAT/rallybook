(()=>{'use strict';
const T=window.RallybookResearchTrends,D=window.RallybookResearchDiagnostics,$=id=>document.getElementById('trend-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
let report=null,rows=[];
function table(host,heads,rs){host.replaceChildren();const w=el('div',undefined,host);w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);for(const r of rs){const tr=el('tr',undefined,b);r.forEach(v=>el('td',String(v??'—'),tr))}}
const fmt=v=>v==null?'—':v.toFixed(2);
function draw(){rows=[];$('csv').disabled=true;for(const k of ['table','chart','rank'])$(k).replaceChildren();if(!report?.trends){$('status').textContent='ยังไม่มีประวัติ RC7';return}
 try{const h=T.validate(report.trends);rows=T.summarize(h,$('sport').value,$('period').value);
 $('status').textContent=h.hourly.length+' hourly observations · '+h.daily.length+' daily observations · เริ่มบันทึกเมื่อเปิดใช้จริง; ไม่เติมข้อมูลอดีต';
 table($('table'),['Period (hour UTC / day Bangkok)','Observed','Known','Match','Priced','Coverage %','Fresh known','Fresh % at observation','Last Train N','Last Test N','Last observation'],rows.map(v=>[v.period,v.observed,v.known,v.matches,v.priced,fmt(v.coverage),v.freshKnown,fmt(v.freshCoverage),v.trainN,v.testN,v.lastAt]));
 for(const v of rows.slice(-30)){const line=el('div',undefined,$('chart'));line.className='barrow';el('span',v.period.slice(0,16),line);const track=el('div',undefined,line);track.className='track';if(v.coverage!==null){const bar=el('div',undefined,track);bar.className='bar';bar.style.width=v.coverage+'%';bar.style.background=v.coverage>=($('sport').value==='tennis'?90:80)?'#178047':'#d97706'}el('b',fmt(v.coverage),line)}
 table($('rank'),['Sport','Rank','Model','N','Brier','Log loss','Accuracy %'],T.rank(report).map(v=>[v.sport,v.rank,v.name,v.n,v.brier.toFixed(4),v.logloss.toFixed(4),fmt(100*v.accuracy)]));$('csv').disabled=!rows.length;
 }catch(e){$('status').textContent=e.message;rows=[]}}
 window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;draw()});$('sport').onchange=$('period').onchange=draw;
 $('csv').onclick=()=>{if(!rows.length)return;const url=URL.createObjectURL(new Blob([D.csv(['period','observed','known','matches','priced','coverage','freshKnown','freshMatches','freshComplete','freshCoverage','trainN','testN','lastAt'],rows)],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=url;a.download='research-coverage-trends-'+$('sport').value+'-'+$('period').value+'.csv';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)};
})();