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
