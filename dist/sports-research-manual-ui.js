(()=>{'use strict';
const C=window.RallybookResearchManual,CSV=window.RallybookPricingStudio,D=window.RallybookResearchDiagnostics,M=window.RallybookResearchModels,G=window.RallybookResearchGlicko,$=id=>document.getElementById('manual-'+id),el=(tag,t,p)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(p)p.append(n);return n};
let data=[],audit=[],epoch=0;const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Bangkok'}).format(new Date());
function table(host,heads,rs){host.replaceChildren();const w=el('div',undefined,host);w.className='scroll';const t=el('table',undefined,w),h=el('tr',undefined,el('thead',undefined,t));heads.forEach(v=>el('th',v,h));const b=el('tbody',undefined,t);for(const r of rs){const tr=el('tr',undefined,b);r.forEach(v=>el('td',String(v??'—'),tr))}}
function download(name,content){const u=URL.createObjectURL(new Blob([content],{type:'text/csv;charset=utf-8'})),a=el('a',undefined,document.body);a.href=u;a.download=name;a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function resetAudit(){audit=[];$('audit').replaceChildren();$('export').disabled=true;$('audit-status').textContent='โหลด Performance & H2H แล้วกดเปรียบเทียบ'}
function reset(){epoch++;data=[];resetAudit();$('scope').replaceChildren();$('preview').replaceChildren();$('issues').replaceChildren();$('models').replaceChildren();$('run').disabled=$('compare').disabled=true;$('status').textContent='ยังไม่มีข้อมูล Manual'}
function choose(){const r=data.filter(v=>JSON.stringify([v.sport,C.scope(v)])===$('scope').value),dates=r.map(v=>v.date).sort();$('models').replaceChildren();$('run').disabled=!dates.length||dates[0]===dates.at(-1);if(!$('run').disabled){$('from').value=dates[0];$('to').value=dates.at(-1);const a=Date.parse(dates[0]),b=Date.parse(dates.at(-1));$('split').value=new Date(Math.max(a+86400000,a+Math.floor((b-a)/86400000*.7)*86400000)).toISOString().slice(0,10)}}
function parse(raw){const r=C.preview(CSV.parse(raw),today());data=r.rows;
 $('status').textContent='Manual (ยังไม่ได้ยืนยัน) '+data.length+' แถว · ไม่ผ่าน '+r.issues.length+' แถว · preview 100 แถวแรก';
 table($('preview'),C.fields,data.slice(0,100).map(v=>C.fields.map(k=>v[k])));table($('issues'),['CSV row','Reason'],r.issues.slice(0,100).map(v=>[v.line,v.reason]));
 const groups=new Map();for(const v of data){const k=JSON.stringify([v.sport,C.scope(v)]);groups.set(k,(groups.get(k)||0)+1)}for(const [k,n] of groups){const [sport,scope]=JSON.parse(k),o=el('option',sport+' / '+JSON.parse(scope).join(' / ')+' ('+n+')',$('scope'));o.value=k}
 $('compare').disabled=!data.length;choose();
}
$('template').onclick=()=>download('research-manual-template.csv',D.csv(C.fields,[]));
$('paste-run').onclick=()=>{reset();try{parse($('paste').value)}catch(e){$('status').textContent=e.message}};
$('file').onchange=async()=>{const f=$('file').files[0];reset();const token=epoch;if(!f)return;try{if(f.size>2000000||!/\.(csv|tsv)$/i.test(f.name))throw Error('CSV/TSV ≤2 MB only');const raw=await f.text();if(token===epoch)parse(raw)}catch(e){if(token===epoch)$('status').textContent=e.message}finally{if(token===epoch)$('file').value=''}};
$('paste').oninput=reset;$('scope').onchange=choose;
$('clear').onclick=()=>{reset();$('paste').value='';$('file').value=''};
$('compare').onclick=()=>{resetAudit();try{audit=C.compare(data,window.RallybookResearchPerformanceSample?.());const counts={};for(const v of audit)counts[v.status]=(counts[v.status]||0)+1;$('audit-status').textContent=JSON.stringify(counts)+' · ไม่พบใน sample ไม่ได้แปลว่าไม่มีใน API · แสดง 200 แถวแรก';
 table($('audit'),['Line','Sport','Provider','Match ID','Date','Manual winner','Auto winner (manual orientation when sides match)','Side basis','Status'],audit.slice(0,200).map(v=>[v.line,v.sport,v.provider,v.id,v.date,v.winner,v.autoWinner,v.basis,v.status]));$('export').disabled=!audit.length}catch(e){$('audit-status').textContent=e.message}};
$('export').onclick=()=>{if(audit.length)download('research-manual-audit.csv',D.csv([...C.fields,'line','autoWinner','basis','status'],audit))};
$('run').onclick=()=>{$('models').replaceChildren();try{const [sport,scope]=JSON.parse($('scope').value),q={sport,scope,from:$('from').value,split:$('split').value,to:$('to').value};if(q.to>=today())throw Error('Historical only');const r=C.run(data,q,M,G);el('p','Manual-only, unverified · Train '+r.trainRows+' · Test candidates '+r.testCandidates+' · Eligible '+r.testN+(r.models.length?'':' · N<20'),$('models'));table(el('div',undefined,$('models')),['Model','N','Brier','Log loss','Accuracy %'],M.report(r).map(v=>[v.name,v.n,v.brier.toFixed(4),v.logloss.toFixed(4),(100*v.accuracy).toFixed(2)]))}catch(e){el('p',e.message,$('models'))}};
for(const k of ['from','split','to'])$(k).onchange=()=>$('models').replaceChildren();
window.addEventListener('rallybook:performance-sample-changed',resetAudit);reset();
})();