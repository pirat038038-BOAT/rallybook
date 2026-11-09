(()=>{'use strict';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const norm=s=>String(s??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().match(/[a-z0-9]+/g)?.sort().join(' ')||'';
function roster(gender,year){return gender==='men'?(Number(year)===2025?malePlayers25:malePlayers):(Number(year)===2025?players25:players)}
function resolve(gender,year,id,name,url){const list=roster(gender,year);if(url){const exact=list.filter(p=>[p.explorerUrl,p.profileUrl].includes(url));return exact.length===1?exact[0]:null}const known=id!=null?list.find(p=>p.id===Number(id)):null;if(known)return known;const candidates=list.filter(p=>norm(p.name)===norm(name));return candidates.length===1?candidates[0]:null}
const key=row=>row[13]+':'+row[1];
function stats(gender,year,id,match){const q=new URLSearchParams({tour:gender,year,player:id,view:'ledger'});if(match)q.set('match',match);return 'sets.html?'+q}
function history(gender,year,id,match){const q=new URLSearchParams({section:'history',tour:gender,...(gender==='men'?{myear:year,mmode:'single',ma:id}:{year,mode:'single',a:id})});if(match)q.set('match',match);return 'index.html?'+q}
function athlete(gender,year,id,name){const p=resolve(gender,year,id,name);return p?'<a class="athlete-stats-link" href="'+esc(stats(gender,year,p.id))+'" title="ดูสถิติรายเซตของ '+esc(name)+'">'+esc(name)+'</a><small><a href="'+esc(history(gender,year,p.id))+'">ประวัติการแข่งขัน ↗</a></small>':esc(name)+'<small>ยังไม่มีโปรไฟล์ที่ยืนยันในคลัง</small>'}
let lastFocus='';
function focusHistory(root,gender){const q=new URLSearchParams(location.search),match=q.get('match');if(!match||(q.get('tour')==='men'?'men':'women')!==gender)return;const target=[...root.querySelectorAll('[data-history-match]')].find(r=>r.dataset.historyMatch===match);if(!target)return;target.classList.add('linked-history-match');const token=gender+':'+match;if(lastFocus!==token){lastFocus=token;requestAnimationFrame(()=>target.scrollIntoView({block:'center'}))}}
window.RallybookPlayerLinks=Object.freeze({resolve,key,stats,history,athlete,focusHistory});
})();
