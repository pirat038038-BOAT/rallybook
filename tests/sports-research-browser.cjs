// Dependency-free actual Chromium integration smoke. Requires Node 22 + Chrome/Chromium.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{spawn,spawnSync}=require('node:child_process'),{pathToFileURL}=require('node:url');
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'rallybook-browser-')),profile=path.join(temp,'profile'),dist=path.resolve('dist');
const names=['sports-research-pricing.js','sports-research-diagnostics.js','sports-research-models.js','sports-research-glicko.js','sports-research-manual.js','sports-research-workbook.js','sports-research-mapping.js','sports-research-review.js','excel-export.js','sports-research-manual-ui.js','sports-research-models-ui.js'];
const page=fs.readFileSync(path.join(dist,'sports-research.html'),'utf8'),section=['manual-research','model-lab'].map(id=>page.match(new RegExp('<section id="'+id+'">[\\s\\S]*?<\\/section>'))[0]).join(''),file=path.join(temp,'test.html');
fs.writeFileSync(file,'<!doctype html><meta charset="utf-8">'+section+names.map(n=>'<script src="'+pathToFileURL(path.join(dist,n)).href+'"></script>').join(''));
const chrome=process.env.CHROME_BIN||['google-chrome','chromium','chromium-browser'].find(n=>spawnSync('which',[n]).status===0);
if(!chrome)throw Error('Chrome / Chromium unavailable');
const proc=spawn(chrome,['--headless','--no-sandbox','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--remote-debugging-port=0','--user-data-dir='+profile,pathToFileURL(file).href],{stdio:'ignore'});
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function until(f){for(let i=0;i<200;i++){const x=await f();if(x)return x;await delay(100)}throw Error('Browser setup timed out')}
let ws;
async function main(){
 const port=await until(()=>{try{return fs.readFileSync(path.join(profile,'DevToolsActivePort'),'utf8').split('\n')[0]}catch{return null}});
 const target=await until(async()=>{try{return (await (await fetch('http://127.0.0.1:'+port+'/json/list')).json()).find(x=>x.type==='page'&&x.url.startsWith('file:'))}catch{return null}});
 ws=new WebSocket(target.webSocketDebuggerUrl);await new Promise((ok,no)=>{ws.addEventListener('open',ok,{once:true});ws.addEventListener('error',no,{once:true})});
 let id=0;const pending=new Map();ws.addEventListener('message',e=>{const r=JSON.parse(e.data);if(pending.has(r.id)){const [ok,no]=pending.get(r.id);pending.delete(r.id);r.error?no(Error(JSON.stringify(r.error))):ok(r.result)}});
 function call(method,params={}){return new Promise((ok,no)=>{const i=++id;pending.set(i,[ok,no]);ws.send(JSON.stringify({id:i,method,params}));setTimeout(()=>{if(pending.delete(i))no(Error('CDP timeout'))},30000).unref()})}
 async function evalJS(expression){const r=await call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
 await until(()=>evalJS('document.readyState==="complete" && !!window.RallybookResearchReview && !!document.getElementById("manual-file").onchange'));
 const result=await evalJS('('+ (async()=>{
  const $=id=>document.getElementById('manual-'+id),assert=(v,msg)=>{if(!v)throw Error(msg)},wait=async f=>{for(let i=0;i<100;i++){if(f())return;await new Promise(r=>setTimeout(r,50))}throw Error('UI timeout: '+$('status').textContent)};
  const F=window.RallybookResearchMapping,head=F.fields,row=['basketball','ESPN','men','teams','0001','2026-12-01','A','B','Alpha','Beta','1'],other=[...row];other[4]='0002';
  const bytes=window.RallybookExcel.workbook([{name:'Research Manual',rows:[head,row,other]},{name:'Second',rows:[head,row]}]);
  const dt=new DataTransfer();dt.items.add(new File([bytes],'sample.xlsx'));$('file').files=dt.files;$('file').dispatchEvent(new Event('change'));await wait(()=>!$('map-run').disabled);
  assert($('sheet').options.length===2,'two sheets');$('map-run').click();assert($('preview').textContent.includes('0001'),'leading zero preserved');assert($('status').textContent.includes('2 แถว'),'two rows imported');
  for(let i=0;i<3;i++){ $('sheet').value='Second';$('sheet').dispatchEvent(new Event('change'));await wait(()=>!$('map-run').disabled);$('sheet').value='Research Manual';$('sheet').dispatchEvent(new Event('change'));await wait(()=>!$('map-run').disabled);}
  $('map-run').click();const sample={sport:'basketball',scope:JSON.stringify(['ESPN','men','teams']),rows:[{provider:'ESPN',gender:'men',discipline:'teams',id:'0001',date:'2026-12-01',aKey:'A',bKey:'B',winner:2}]};
  window.RallybookResearchPerformanceSample=()=>sample;$('compare').click();assert($('audit').textContent.includes('outcome_conflict'),'outcome conflict');assert($('audit').textContent.includes('not_in_loaded_sample'),'unmatched');
  $('review-line').value='2';$('review-action').value='exclude_from_manual_sandbox';$('review-note').value='review test';$('review-save').click();assert($('audit').textContent.includes('review test'),'annotation shown');
  $('review-status').value='outcome_conflict';$('review-status').dispatchEvent(new Event('input'));assert($('review-page').textContent==='1–1 / 1','filter page');
  window.dispatchEvent(new Event('rallybook:performance-sample-changed'));assert($('export').disabled&&!$('audit').textContent,'stale audit cleared');
  $('clear').click();assert($('compare').disabled&&$('map-run').disabled,'clear state');const m=id=>document.getElementById('models-'+id),modelRows=Array.from({length:60},(_,i)=>{const win=i%3!==0;return {id:'test'+i,date:new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10),provider:'Test',gender:'men',discipline:'singles',aKey:win?'A':'B',bKey:win?'B':'A',a:win?'Alpha':'Beta',b:win?'Beta':'Alpha',winner:1}});
  window.RallybookResearchPerformanceSample=()=>({sport:'tennis',scope:JSON.stringify(['Test','men','singles']),rows:modelRows});
  m('load').click();m('split').value='2026-02-10';m('run').click();
  assert(m('summary').textContent.includes('Symmetric logistic regression'),'logistic model rendered');
  assert(m('summary').textContent.includes('fitted'),'fit status rendered');assert(m('calibration').textContent.includes('Mean class ECE'),'calibration rendered');assert(!m('xlsx').disabled,'model export enabled');
  m('logistic').checked=false;m('logistic').dispatchEvent(new Event('change'));assert(m('xlsx').disabled&&!m('calibration').textContent,'model filter resets');
  m('run').click();assert(!m('summary').textContent.includes('Symmetric logistic regression'),'logistic toggle applied');
  window.dispatchEvent(new Event('rallybook:performance-sample-changed'));assert(m('run').disabled&&m('xlsx').disabled&&!m('calibration').textContent,'model sample reset');
  return 'PASS native XLSX, repeat sheet selection, mapping, review, filter and reset; model lab orientation, logistic, calibration and reset';
 }).toString()+')()');console.log(result);
}
main().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{ws?.close();proc.kill();await delay(300);fs.rmSync(temp,{recursive:true,force:true})});