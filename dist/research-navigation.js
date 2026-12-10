(()=>{'use strict';
const root=document.getElementById('research-all'),select=document.getElementById('sport');if(!root||!select)return;
const panels=[...document.querySelectorAll('[data-research-group]')];
const menus=[...root.querySelectorAll('[data-research-menu]')];
const sports=[...root.querySelectorAll('[data-research-sport]')];
const links=[...root.querySelectorAll('[data-research-module]')];
const labels={football:'ฟุตบอล',tennis:'เทนนิส',basketball:'บาสเกตบอล',volleyball:'วอลเลย์บอล',badminton:'แบดมินตัน'};
const details={football:'หน่วยคะแนน: ประตู · รายช่วงตามข้อมูลที่มี',tennis:'หน่วยคะแนน: เซต · มีตัวกรองพื้นสนามและอันดับคู่แข่ง · โหลดได้สูงสุด 60 วันต่อรอบ',basketball:'หน่วยคะแนน: แต้ม · ควอเตอร์ตามข้อมูลที่มี',volleyball:'หน่วยคะแนน: เซต · คะแนนรายเซตตามข้อมูลที่มี',badminton:'หน่วยคะแนน: เกม · คะแนนรายเกมตามข้อมูลที่มี'};
function updateSport(){
 const s=select.value;
 document.getElementById('research-selected-sport').textContent=labels[s]||s;
 document.getElementById('research-sport-detail').textContent=details[s]||'';
 for(const a of sports){if(a.dataset.researchSport===s)a.setAttribute('aria-current','true');else a.removeAttribute('aria-current');}
}
function show(hash,scroll){
 const target=panels.find(p=>'#'+p.id===hash);
 const all=hash==='#research-all'||(hash&&!target);
 const group=all?'all':target&&target.dataset.researchGroup!=='scope'?target.dataset.researchGroup:'performance';
 for(const p of panels)p.hidden=group!=='all'&&p.dataset.researchGroup!=='scope'&&p.dataset.researchGroup!==group;
 for(const m of menus){const active=m.dataset.researchMenu===group;m.classList.toggle('research-active-menu',active);if(active)m.open=true;}
 for(const a of links){if(a.hash===hash)a.setAttribute('aria-current','location');else a.removeAttribute('aria-current');}
 const current=menus.find(m=>m.dataset.researchMenu===group);
 document.getElementById('research-view-label').textContent=group==='all'?'แสดงทุกหัวข้อ (53)':current?current.querySelector('summary').firstChild.textContent.trim():'ฟอร์มและการแข่งขัน';
 if(scroll&&target)target.scrollIntoView({block:'start'});
}
select.addEventListener('change',()=>{updateSport();const url=new URL(location.href);url.searchParams.set('sport',select.value);history.replaceState(null,'',url);});
for(const a of sports)a.addEventListener('click',e=>{
 if(e.defaultPrevented||e.button!==0||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
 e.preventDefault();const s=a.dataset.researchSport;
 if(select.value!==s){select.value=s;select.dispatchEvent(new Event('change',{bubbles:true}));}
 const url=new URL(location.href);url.searchParams.set('sport',s);url.hash='research-module-01';history.replaceState(null,'',url);
 show(url.hash,true);updateSport();
 // The existing load button remains the explicit data-fetch action.
});
for(const a of links)a.addEventListener('click',()=>{show(a.hash,false)});
window.addEventListener('hashchange',()=>show(location.hash,true));
updateSport();show(location.hash,Boolean(location.hash));
})();

/* Module finder: catalog derives from the actual rendered panels. Only favorite IDs are persisted. */
(()=>{
'use strict';
const norm=value=>String(value??'').normalize('NFKC').toLocaleLowerCase('th').trim();
function findModules(catalog,{query='',group='all',favoritesOnly=false,favorites=[]}={}){
 const terms=norm(query).split(/\s+/).filter(Boolean);
 return catalog.filter(m=>(group==='all'||m.group===group)&&(!favoritesOnly||favorites.includes(m.id))&&terms.every(term=>norm([m.id,m.title,m.short,m.groupLabel].join(' ')).includes(term)));
}
function validFavorites(raw,catalog){
 let arr;try{arr=JSON.parse(raw||'[]')}catch{return []}
 const allowed=new Set(catalog.map(m=>m.id));
 return Array.isArray(arr)?[...new Set(arr.filter(x=>typeof x==='string'&&allowed.has(x)))]:[];
}
const query=document.getElementById('research-find-query'),sport=document.getElementById('sport');
if(!query||!sport)return;
const group=document.getElementById('research-find-group'),only=document.getElementById('research-find-favorite'),status=document.getElementById('research-find-status'),results=document.getElementById('research-find-results'),clear=document.getElementById('research-find-clear');
if(!group||!only||!status||!results||!clear)return;
const menu=new Map([...document.querySelectorAll('[data-research-module]')].map(a=>[a.dataset.researchModule,a.textContent.trim()]));
const groups=new Map([...group.options].map(o=>[o.value,o.textContent.trim()]));
const catalog=[...document.querySelectorAll('[data-research-group]')].map(p=>({id:p.id.slice(-2),target:p.id,group:p.dataset.researchGroup,title:p.querySelector('h2').textContent.trim(),short:menu.get(p.id.slice(-2))||'',groupLabel:groups.get(p.dataset.researchGroup)||''}));
const supported=new Set(['football','tennis','basketball','volleyball','badminton']),session=new Map();
let persistenceFailed=false;
function key(){return 'rallybook-research-favorite-modules-v1:'+sport.value;}
function favorites(){
 if(!supported.has(sport.value))return [];
 if(session.has(sport.value))return session.get(sport.value);
 let list=[];try{list=validFavorites(localStorage.getItem(key()),catalog)}catch{persistenceFailed=true}
 session.set(sport.value,list);return list;
}
function toggle(id){
 if(!supported.has(sport.value)||!catalog.some(m=>m.id===id))return;
 const old=favorites(),next=old.includes(id)?old.filter(x=>x!==id):[...old,id];
 session.set(sport.value,next);
 try{localStorage.setItem(key(),JSON.stringify(next))}catch{persistenceFailed=true}
 render(id);
}
function render(focusId){
 const list=favorites(),found=findModules(catalog,{query:query.value,group:group.value,favoritesOnly:only.checked,favorites:list});
 status.textContent='พบ '+found.length+' / '+catalog.length+' หัวข้อ · รายการโปรด '+list.length+' หัวข้อ'+(persistenceFailed?' · เบราว์เซอร์ไม่อนุญาตให้เก็บถาวร':'');
 results.replaceChildren();let focusButton;
 for(const m of found){
  const row=document.createElement('div');row.className='research-find-row';
  const a=document.createElement('a');a.href='#'+m.target;a.textContent=m.title+(m.short&&m.short!==m.title?' — '+m.short:'');
  const small=document.createElement('small');small.textContent=m.groupLabel;
  const body=document.createElement('div');body.append(a,small);
  const button=document.createElement('button');button.type='button';button.className='research-fav-button';
  const saved=list.includes(m.id);button.textContent=saved?'★':'☆';button.setAttribute('aria-pressed',String(saved));button.setAttribute('aria-label',(saved?'นำออกจากรายการโปรด ':'เพิ่มรายการโปรด ')+m.title);
  button.addEventListener('click',()=>toggle(m.id));if(m.id===focusId)focusButton=button;
  row.append(body,button);results.append(row);
 }
 if(!found.length){const p=document.createElement('p');p.textContent='ไม่พบหัวข้อที่ตรงกับตัวกรอง';results.append(p)}
 if(focusId)(focusButton||only).focus();
}
query.addEventListener('input',()=>render());group.addEventListener('change',()=>render());only.addEventListener('change',()=>render());sport.addEventListener('change',()=>render());
clear.addEventListener('click',()=>{query.value='';group.value='all';only.checked=false;render();query.focus()});
render();
})();
