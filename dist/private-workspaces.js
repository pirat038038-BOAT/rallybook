/* Separate same-site private workspace entry points. Never sends finance records. */
(function(root){
'use strict';
const routes=Object.freeze({finance:'/workspace/finance',timeline:'/workspace/timeline',research:'/workspace/research'});
function verifiedHealth(d){return d?.schema==='rallybook.workspace.v1'&&d.authentication==='required'&&d.financeScope==='project-income-expense'&&Object.entries(routes).every(([k,v])=>d.routes?.[k]===v);}
function personalFinanceRoute(d){return verifiedHealth(d)&&d.personalFinance==='/workspace/personal-finance'?d.personalFinance:null;}
async function mount(doc,fetcher){
 if(doc.getElementById('rallybook-private-workspaces'))return;
 const main=doc.querySelector('main');if(!main)return;
 const panel=doc.createElement('section');panel.id='rallybook-private-workspaces';panel.className='box';
 const title=doc.createElement('h2');title.textContent='Private Workspace · ระบบแยกจากหน้ากีฬา';
 const msg=doc.createElement('p');msg.setAttribute('role','status');msg.textContent='ยังไม่ยืนยันการติดตั้งพื้นที่ส่วนตัว';
 const btn=doc.createElement('button');btn.type='button';btn.textContent='ตรวจการเชื่อมต่อ';
 const links=doc.createElement('nav');links.style.cssText='display:flex;gap:12px;flex-wrap:wrap';
 panel.append(title,msg,btn,links);main.prepend(panel);
 btn.onclick=async()=>{btn.disabled=true;links.replaceChildren();msg.textContent='กำลังตรวจเส้นทางเว็บไซต์เดียวกัน';
  try{
   const r=await fetcher('/workspace/health',{cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(5000)});
   if(!r.ok||!(r.headers.get('content-type')||'').startsWith('application/json'))throw Error('not verified');
   const health=await r.json();if(!verifiedHealth(health))throw Error('not verified');
   for(const [key,label] of [['finance','Project Finance · การเงินโครงการ'],['timeline','Project Timeline'],['research','Sports Research RC']]){const a=doc.createElement('a');a.href=routes[key];a.textContent=label;links.append(a)}
   if(personalFinanceRoute(health)){const a=doc.createElement('a');a.href='/workspace/personal-finance';a.textContent='Personal Finance · การเงินส่วนตัว';links.prepend(a)}
   msg.textContent='พบ backend ที่รายงานเส้นทางตามสัญญา · ต้องเข้าสู่ระบบแยกก่อนใช้งาน · ยังไม่ยืนยันข้อมูลหรือความปลอดภัยจริง';
  }catch{msg.textContent='ยังไม่พบ backend ที่ยืนยันเส้นทางได้ · ระบบกีฬาเดิมยังใช้งานตามปกติ'}finally{btn.disabled=false}
 };
}
if(typeof module!=='undefined'&&module.exports){module.exports={verifiedHealth,routes,personalFinanceRoute};return}
if(root?.document)mount(root.document,root.fetch.bind(root)).catch(()=>{});
})(typeof window==='undefined'?null:window);
