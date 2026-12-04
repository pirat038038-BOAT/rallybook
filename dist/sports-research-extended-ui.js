(()=>{'use strict';
const X=window.RallybookResearchExtended,D=window.RallybookResearchDiagnostics,$=id=>document.getElementById('ext-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
let report=null,rows=[],calendar=[];const fields=['sport','days','from','split','to','indexAvailable','indexedDays','missingIndexDays','knownPriceDays','observedMatches','observedPriced','priceDenominator','indexedCoverage','fullCalendarCoverage','archiveBasis','archiveReadDays','archiveUnreadDays','acceptedDays','accepted','provider','gender','discipline','status','trainN','testCandidates','testN','model','brier','logloss','accuracy'];
function table(host,heads,rs){host.replaceChildren();const w=el('div',undefined,host);w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);for(const r of rs){const tr=el('tr',undefined,b);r.forEach(v=>el('td',String(v??'—'),tr))}}
function save(name,fields,rs){if(!rs.length)return;const url=URL.createObjectURL(new Blob([D.csv(fields,rs)],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=url;a.download=name;a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}
function draw(){rows=[];calendar=[];$('csv').disabled=$('days-csv').disabled=true;for(const k of ['table','days','chart'])$(k).replaceChildren();const r=report?.extended;if(!r||r.schema!=='rallybook.research.extended.v1'||r.rows?.length!==15){$('status').textContent='ยังไม่มีรายงาน Extended RC13';return}
 try{const sport=$('sport').value,days=Number($('window').value),chosen=r.rows.filter(v=>v.sport===sport&&(days===0||v.days===days));
 rows=X.flat({rows:chosen});const last=r.rows.find(v=>v.sport===sport&&v.days===365);calendar=(last?.calendar||[]).filter(v=>!days||v.date>=chosen[0]?.from);
 $('status').textContent='Generated '+report.generatedAt+' · ข้อมูลย้อนหลังถึง '+r.today+' (ไม่รวมวันนี้) · '+(r.errors.join(' / ')||'ไม่มีข้อผิดพลาดที่รายงาน');
 for(const v of chosen){const line=el('div',undefined,$('chart'));line.className='barrow';el('span',v.days+' days',line);const track=el('div',undefined,line);track.className='track';if(v.indexedDays!==null){const bar=el('div',undefined,track);bar.className='bar';bar.style.width=100*v.indexedDays/v.days+'%'}el('b',v.indexedDays===null?'—':(100*v.indexedDays/v.days).toFixed(2)+'%',line)}
 table($('table'),fields,rows.map(v=>fields.map(k=>typeof v[k]==='number'&&['indexedCoverage','fullCalendarCoverage','brier','logloss','accuracy'].includes(k)?v[k].toFixed(4):v[k])));
 const fs=['date','indexStatus','matches','priced','archiveStatus','accepted'];table($('days'),fs,calendar.slice().reverse().map(v=>fs.map(k=>v[k])));$('csv').disabled=!rows.length;$('days-csv').disabled=!calendar.length;
 }catch(e){rows=[];calendar=[];$('status').textContent=e.message}}
 window.addEventListener('rallybook:auto-report',e=>{if(report===e.detail)return;report=e.detail||null;draw()});
 $('sport').onchange=$('window').onchange=draw;
 $('csv').onclick=()=>save('research-extended.csv',fields,rows);
 $('days-csv').onclick=()=>save('research-archive-calendar.csv',['sport','date','indexStatus','matches','priced','archiveStatus','accepted'],calendar.map(v=>({...v,sport:$('sport').value})));
})();