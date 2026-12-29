// Athlete and team links share a sport-scoped directory.
;(()=>{
'use strict'
const e=x=>String(x??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
const num=x=>Number.isFinite(x)?x.toLocaleString('en-US',{maximumFractionDigits:2}):'—'
const norm=x=>String(x||'').normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase().trim()
const key=x=>norm(x).replace(/[^\p{L}\p{N}]/gu,'')
const roles={s:'ตัวจริง',p:'ลงเล่น',d:'ไม่ได้ลงเล่น',b:'มีชื่อสำรอง',r:'มีชื่อในทีม'}
const labels={goals:'ประตู',assists:'แอสซิสต์',yellow:'ใบเหลือง',red:'ใบแดง',in:'นาทีเข้า',out:'นาทีออก',points:'แต้ม',sets:'เซตที่ลง',rebounds:'รีบาวด์',minutes:'นาที',passingYards:'ขว้าง (หลา)',rushingYards:'วิ่ง (หลา)',receivingYards:'รับบอล (หลา)',hits:'ฮิต',homeRuns:'โฮมรัน',RBIs:'ตีให้ทำรัน',shots:'ยิง',runs:'รัน',balls:'ลูกที่พบ',fours:'4 รัน',sixes:'6 รัน',wickets:'วิกเก็ต',ballsBowled:'ลูกที่โยน',runsConceded:'เสียรัน',catches:'รับลูก',gamesWon:'เกมชนะของฝ่าย',setsWon:'เซตชนะของคู่',Elo:'Elo ณ นัด'}
const routes=p=>'/sports-center.html?'+new URLSearchParams(Object.entries(p).filter(([,v])=>v!==''&&v!=null))
const url=(code,player,team='',id='')=>routes({hub:'athletes',sport:code,player,team,athlete:id})
const nav=(u,label)=>`<a data-nav href="${e(u)}">${e(label)}</a>`
const ext=(u,label)=>`<a href="${e(u)}" rel="noreferrer" target="_blank">${e(label)}</a>`
const fmt=new Intl.DateTimeFormat('th-TH-u-ca-gregory',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Bangkok'})
const date=d=>d&&Number.isFinite(Date.parse(d))?fmt.format(new Date(d)):'—'
const table=(heads,body)=>`<div class="ap-scroll" tabindex="0"><table><thead><tr>${heads.map(t=>`<th scope="col">${e(t)}</th>`).join('')}</tr></thead><tbody>${body.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`
let cache
async function data(code,force){
 if(!/^[A-Z]{2,3}$/.test(code))throw Error('Invalid sport')
 if(!force&&cache?.code===code)return cache
 const res=await fetch('/api/data/center/data/athletes/'+code+'.json.gz',{cache:'no-cache'})
 if(!res.ok)throw Error('Athlete packet unavailable')
 const bytes=new Uint8Array(await res.arrayBuffer())
 const payload=bytes[0]===31&&bytes[1]===139?await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json():JSON.parse(new TextDecoder().decode(bytes))
 if(payload.code!==code||!Array.isArray(payload.people))throw Error('Invalid athlete packet')
 return cache=payload
}
// Preserve only the filters for this route. Browser Back and a copied
// directory URL should restore the same list without a second fetch.
function remember(host,changes){
 if(!host.isConnected)return
 const u=new URL(location.href)
 if(u.searchParams.get('hub')!=='athletes')return
 for(const [k,v] of Object.entries(changes))v?u.searchParams.set(k,v):u.searchParams.delete(k)
 history.replaceState(history.state,'',u)
}
function directory(host,d,p,ambiguous){
 const {code,people}=d
 const needle=p.get('apq')||p.get('player')||p.get('q')||'',team=p.get('apt')||p.get('team')||''
 host.innerHTML=`<section class="ap-card"><h2>ค้นหานักกีฬา</h2>
 <p class="ap-sub">${num(people.length)} ระเบียน · ${num(d.games.length)} นัดที่มีรายชื่อในคลัง · อัปเดต ${date(d.built)}</p>
 ${ambiguous?'<p class="ap-msg">เลือกชื่อและทีมที่ตรงกับผู้เล่น หากไม่มีข้อมูลยืนยัน ระบบจะไม่รวมประวัติจากชื่อใกล้เคียงกัน</p>':''}
 <div class="ap-filters"><label>ชื่อนักกีฬา<input type="search" value="${e(needle)}" placeholder="พิมพ์ชื่อเต็มหรือบางส่วน" data-ap-name></label>
 ${d.individual?'':`<label>ทีม / สโมสร<input type="search" placeholder="ทุกทีม" value="${e(team)}" data-ap-team></label>`}
 <label>ข้อมูล<select data-ap-filter><option value="">ทั้งหมด</option><option value="played">ลงเล่นแล้ว</option><option value="birth">มีวันเกิดหรือปีเกิด</option></select></label>
 <button type="button" data-ap-clear>ล้าง</button></div>
 <div class="ap-status" aria-live="polite"></div><div class="ap-list"></div><div class="ap-foot"></div></section>
 <p class="ap-sub">กีฬาทีมแยกประวัติตามสังกัด · ชื่อคู่นักกีฬาแสดงเป็นคู่ตามต้นทาง · รายชื่อประจำทีมไม่ยืนยันว่าลงสนาม</p>`
 const find=s=>host.querySelector(s),nameInput=find('[data-ap-name]'),club=find('[data-ap-team]'),filter=find('[data-ap-filter]')
 const search=people.map(r=>[r,key(r.n),key(r.alias),key(r.t),key(r.teamAlias)]).sort((x,y)=>y[0].count-x[0].count||x[0].n.localeCompare(y[0].n,'th'))
 if(['played','birth'].includes(p.get('apfilter')))filter.value=p.get('apfilter')
 const choices=()=>({apq:nameInput.value,apt:club?.value,apfilter:filter.value})
 let shown=0,list=[]
 function fill(count=36){
  const subset=list.slice(shown,shown+count)
  find('.ap-list').insertAdjacentHTML('beforeend',subset.map(r=>`<a data-nav class="ap-player" href="${e(routes({hub:'athletes',sport:code,player:r.n,team:r.t,athlete:r.k,...choices()}))}"><b>${e(r.n)}</b>
    <span>${e([r.t,r.p,r.c||r.fed,...(code==='CH'&&r.k?[r.k.replace('fide-','FIDE ')]:[])].filter(Boolean).join(' · ')||r.k||'ผู้แข่งขัน')}</span>
    <small>${r.count?num(r.count)+' นัด':r.entries?'รายชื่อทัวร์นาเมนต์':'มีชื่อในทีม'}${r.d||r.born?' · เกิด '+e(r.d?date(r.d):r.born):''}</small></a>`).join(''))
  shown+=subset.length
  find('.ap-status').textContent=list.length?'แสดง '+num(shown)+' จาก '+num(list.length)+' ระเบียน':'ยังไม่พบชื่อที่ตรงกัน ลองค้นหาด้วยชื่อบางส่วนหรือล้างตัวกรอง'
  find('.ap-foot').innerHTML=shown<list.length?'<button type="button">แสดงเพิ่ม</button>':''
 }
 function draw(changed){
  const n=key(nameInput.value),t=key(club?.value)
  list=search.filter(([r,a,b,c,h])=>(a.includes(n)||b.includes(n))&&(c.includes(t)||h.includes(t))&&(!filter.value||(filter.value==='played'?r.count:r.d||r.born))).map(a=>a[0])
  shown=0;find('.ap-list').replaceChildren()
  fill(changed?36:Math.min(1800,Math.max(36,Number(p.get('aplimit'))||36)))
  if(changed)remember(host,{...choices(),q:null,team:null,athlete:null,player:null,aplimit:null})
 }
 nameInput.oninput=filter.onchange=draw
 if(club)club.oninput=draw
 find('[data-ap-clear]').onclick=()=>{if(club)club.value='';nameInput.value=filter.value='';draw(true)}
 find('.ap-foot').onclick=e=>{if(e.target.closest('button')){fill();remember(host,{aplimit:shown})}}
 draw()
 return ()=>[['ชื่อ','ทีม','ตำแหน่ง','หมายเลข','วันเกิด','ปีเกิด','สัญชาติ','สังกัด / ประเทศตัวแทน','ประเทศเกิด','ลงเล่น'],...list.map(r=>[r.n,r.t,r.p,r.j,r.d,r.born,r.c,r.fed,r.b,r.count])]
}

function profile(host,d,index,p){
 const {people,code,games,individual,stats,categories}=d,r=people[index]
 const links=[],bio=r.bio
 if(r.wiki&&r.wiki.startsWith('https://en.wikipedia.org/wiki/'))links.push(ext(r.wiki,'Wikipedia · รายชื่อผู้เล่น'),ext('https://creativecommons.org/licenses/by-sa/4.0/','CC BY-SA 4.0'))
 if(bio==='fide'&&/^fide-\d+$/.test(r.k))links.push(ext('https://ratings.fide.com/profile/'+r.k.slice(5),'FIDE'),nav(routes({hub:'world',sport:code,player:r.k}),'อันดับโลกและ Elo'))
 else if(bio==='tennis')links.push(ext('https://www.tennisexplorer.com/','คลังเทนนิส · TennisExplorer'))
 else if(bio&&/^[a-z]+\/[\w.-]+\/teams\/\d+$/.test(bio))links.push(ext('https://site.api.espn.com/apis/site/v2/sports/'+bio+'/roster','ESPN · รายชื่อทีม'))
 if(code==='CR')links.push(ext('https://cricsheet.org/','Cricsheet · ODC-By 1.0'))
 const log=[]
 function add(g,side,role,values){
  const [day,ci,A,B,score,winner,id]=g,[league,season,provider,edition]=categories[ci]
  const a=individual?people[A].n:A,b=individual?people[B].n:B
  const played=role==='s'||role==='p'
  const res=!['a','b','draw'].includes(winner)?'':winner==='draw'?'D':winner===('ab'[side])?'W':'L'
  const href=edition?routes({hub:'seasons',sport:code,edition,day,q:side?a:b}):routes({sport:code,day,game:id})
  const aid=individual?people[side?B:A].k:null,bid=individual?people[side?A:B].k:null
  log.push({edition,id,side,winner,elo:code==='CH'?[g[7],g[8]]:null,day,year:day.slice(0,4),league,season,provider,a,b,team:side?b:a,opp:side?a:b,aid,bid,href,score,res,played,role,values})
 }
 if(individual){
  for(const g of games){
   const side=g[2]===index?0:g[3]===index?1:-1
   if(side!==-1)add(g,side,'p',code==='CH'?[g[7+side]]:[])
  }
 }else for(const [gi,i,role,...values] of r.x)add(games[gi],i,role,values)
 log.sort((a,b)=>b.day.localeCompare(a.day))
 const played=log.filter(g=>g.played)
 const facts=[['วันเกิด',r.d?date(r.d):r.born?'ปี '+r.born:'—'],['สัญชาติ',r.c],['สหพันธ์ / ประเทศตัวแทน',r.fed],['ประเทศเกิด',r.b],['ตำแหน่ง',r.p],['หมายเลข',r.j],['ฤดูกาลรายชื่อทีม',r.roster],['รหัสนักกีฬา',r.k]].filter(([,v],i)=>i<2||v)
 const years=[...new Set(log.map(g=>g.year))]
 const cols=stats.map((k,i)=>[k,i]).filter(([,i])=>played.some(x=>Number.isFinite(x.values[i])))
 const summaryCols=cols.filter(([k])=>k!=='in'&&k!=='out')
 function summary(year){
   const ms=played.filter(g=>g.year===year),count=o=>ms.filter(g=>g.res===o).length
   return [e(year),num(ms.length),num(count('W')),num(count('D')),num(count('L')),...summaryCols.map(([k,i])=>{
    const known=ms.map(g=>g.values[i]).filter(Number.isFinite)
    return k==='Elo'?num(known[0]):known.length?num(known.reduce((a,b)=>a+b,0)):'—'
   })]
 }
 const notes=`<p class="ap-sub">สถิติเฉพาะนัดที่ยืนยันการลงเล่นและมีข้อมูล · คะแนนและผลเป็นของฝ่ายที่ลงแข่งขัน · ขีดหมายถึงไม่มีข้อมูลยืนยัน${code==='CH'?' · Elo ใช้ค่าที่บันทึก ณ นัดแข่งขัน อาจต่างจากอันดับมาตรฐานของ FIDE':''}</p>`
 // Keep clubs separate and show only observed dates. Roster dates are not transfer dates.
 const squads=(r.entries||[]).map(entry=>entry.map(e))
 const peers=!individual&&r.t?people.filter(t=>t.t&&norm(t.n)===norm(r.n)&&(!t.d||!r.d||t.d===r.d)):[]
 const spells=peers.map(t=>{
  const dates=(t.x||[]).filter(x=>['p','s'].includes(x[2])).map(x=>games[x[0]][0]).sort()
  const verified=t===r||t.k&&t.k===r.k&&t.bio&&r.bio&&/^[a-z]+\//.test(t.bio)&&t.bio.split('/')[0]===r.bio.split('/')[0]
  return [t===r?e(t.t):nav(url(code,t.n,t.t,t.k),e(t.t)),e(t.roster||'—'),num(dates.length),date(dates[0]),date(dates.at(-1)),t===r?'กำลังดู':verified?'รหัสต้นทางตรงกัน':'ชื่อเดียวกัน · แยกสถิติ']
 })
 const affiliations=spells.length?`<section class="ap-card"><h3>สังกัดและช่วงที่พบการลงเล่น</h3>${table(['ทีม','ฤดูกาลในรายชื่อ','ลงเล่น','นัดแรกในคลัง','นัดล่าสุดในคลัง','สถานะ'],spells)}<p class="ap-sub">แยกสถิติรายสังกัด ช่วงวันที่นับจากนัดที่ลงเล่นในคลังเท่านั้น ไม่ยืนยันวันย้ายทีม หรือยืนยันตัวบุคคลจากชื่อเพียงอย่างเดียว</p></section>`:''
 host.innerHTML=`<div class="ap-top">${nav(routes({hub:'athletes',sport:code,apq:p.get('apq'),apt:p.get('apt'),apfilter:p.get('apfilter')}),'← รายชื่อนักกีฬา')}<small>ข้อมูล ณ ${date(d.built)}</small></div>
 <section class="ap-card"><div class="ap-title"><div><small>${e(r.t||'ผู้แข่งขัน')}</small><h2>${e(r.n)}</h2></div><div class="ap-count"><strong>${num(played.length)}</strong> นัดที่ลงเล่น</div></div>
 <dl class="ap-facts">${facts.map(([title,v])=>`<div><dt>${title}</dt><dd>${e(v||'—')}</dd></div>`).join('')}</dl>
 <div class="ap-actions">${links.join('')}${played.length?nav(routes({hub:'duel',sport:code,a:played[0].team,aid:played[0].aid,league:played[0].league}),'เปรียบเทียบ H2H'):''}</div></section>
 ${affiliations}${squads.length?`<section class="ap-card"><h3>รายชื่อประจำการแข่งขัน</h3>${table(['ปี','รายการ','แหล่งข้อมูล'],squads)}</section>`:''}
 ${played.length?`<section class="ap-card"><h3>สถิติรายปี</h3>${table(['ปี','ลงเล่น','ชนะ','เสมอ','แพ้',...summaryCols.map(([k])=>k==='Elo'?'Elo ล่าสุด':labels[k])],years.map(summary))}${notes}</section>`:
 '<div class="ap-card">มีข้อมูลรายชื่อ แต่ยังไม่มีหลักฐานยืนยันการลงเล่นรายนัด</div>'}
 ${played.length&&window.rbHistory?.mount?'<div data-profile-history></div>':''}
 ${log.length?`<section class="ap-card"><h3>ประวัติรายนัด</h3>
 <div class="ap-filters"><label>ปีแข่งขัน<select data-ap-year><option value="">ทุกปี</option>${years.map(y=>`<option>${e(y)}</option>`).join('')}</select></label>
 <label>คู่แข่งหรือรายการ<input type="search" data-ap-query placeholder="ค้นหาคู่แข่งหรือรายการ"></label>
 ${individual?'':`<label>สถานะ<select data-ap-role><option value="">ทุกรายชื่อ</option><option value="played" ${played.length?'selected':''}>ลงเล่น</option><option value="other">สำรอง / รอยืนยัน</option></select></label>`}</div>
 <p class="ap-status" aria-live="polite"></p><div class="ap-events"></div><div class="ap-foot"></div></section>`:''}`
 if(!log.length)return squads.length?[['ปี','รายการ','แหล่งข้อมูล'],...squads]:[['ชื่อ','ทีม','วันเกิด','สัญชาติ'],[r.n,r.t,r.d,r.c]]
 const find=s=>host.querySelector(s),year=find('[data-ap-year]'),q=find('[data-ap-query]'),role=find('[data-ap-role]')
 const charts=find('[data-profile-history]')
 if(charts){
  const records=played.filter(g=>g.res).map(g=>({
   ...g,date:g.day,status:'completed',url:g.href,division:g.league,code,
   tournamentUrl:g.edition?routes({hub:'seasons',sport:code,edition:g.edition}):routes({hub:'seasons',sport:code,league:g.league,season:g.season}),
   aKey:g.side?'opponent':'self',bKey:g.side?'self':'opponent'
  }))
  const config={code,teams:[{name:individual?r.n:played[0].team,id:'self'}],limit:10,comparisonName:individual||code==='TT'?'':played[0].team}
  if(!individual&&code!=='TT')config.rankDescription=(code==='BV'?'ผลงานของคู่':'ผลงานของทีม')+'เฉพาะนัดที่ '+r.n+' ลงเล่น'
  if(records.length){
   charts.textContent='กำลังตรวจประวัติรายนัด…'
   const show=()=>{if(charts.isConnected)window.rbHistory.mount(charts,{...config,rows:records})}
   if(window.rbHistoryRanks?.enrich)window.rbHistoryRanks.enrich(code,records,charts).then(show,show)
   else show()
  }
 }
 const headers=cols.map(([k])=>labels[k])
 if(years.includes(p.get('apyear')))year.value=p.get('apyear')
 if(role&&['all','played','other'].includes(p.get('aprole')))role.value=p.get('aprole')==='all'?'':p.get('aprole')
 q.value=p.get('apopp')||''
 let filtered=[],size=Math.min(1250,Math.max(25,Number(p.get('apsize'))||25))
 const preserve=()=>remember(host,{apyear:year.value,apopp:q.value,aprole:role?(role.value||'all'):null,apsize:size>25?size:null})
 function draw(){
  const needle=norm(q.value),scope=role?.value
  filtered=log.filter(g=>(!year.value||g.year===year.value)&&(!scope||g.played===(scope==='played'))&&norm(g.opp+' '+g.league).includes(needle))
  find('.ap-status').textContent='แสดง '+num(Math.min(size,filtered.length))+' จาก '+num(filtered.length)+' นัด · สกอร์เรียงตามฝ่าย A – B'
  const rows=filtered.slice(0,size).map(g=>{
   const duel=routes({hub:'duel',sport:code,a:g.team,b:g.opp,aid:g.aid,bid:g.bid,league:g.league})
   return [nav(g.href,date(g.day))+`<small>${e(g.season)}</small>`,`${e(g.a)} – ${e(g.b)}<small>${e(g.league)} · ${nav(duel,'H2H')}</small>`,`<b class="ap-${g.res}">${e(g.score||'—')} ${g.res}</b>`,roles[g.role],...cols.map(([,i])=>num(g.values[i])),e(g.provider)]
  })
  find('.ap-events').innerHTML=rows.length?table(['วันที่','ฝ่าย A – B','ผล','สถานะ',...headers,'แหล่งข้อมูล'],rows):'<p>ไม่พบนัดตามตัวกรอง</p>'
  find('.ap-foot').innerHTML=size<filtered.length?'<button type="button">แสดงเพิ่ม 25 นัด</button>':''
 }
 year.onchange=q.oninput=()=>{size=25;draw();preserve()}
 if(role)role.onchange=year.onchange
 find('.ap-foot').onclick=event=>{if(event.target.closest('button')){size+=25;draw();preserve()}}
 draw()
 return ()=>[['ชื่อ','วันเกิด','สัญชาติ','วันแข่ง','ฤดูกาล','รายการ','ฝ่าย A','ฝ่าย B','สกอร์','ผลของฝ่าย','สถานะ',...headers,'แหล่งข้อมูล'],...filtered.map(g=>[r.n,r.d,r.c,g.day,g.season,g.league,g.a,g.b,g.score,g.res,roles[g.role],...cols.map(([,i])=>g.values[i]),g.provider])]
}
async function mount(root,code,options={}){
 const p=options.p||new URLSearchParams(location.search)
 if(code==='FB'&&!p.has('fcClassic')&&window.rbFootballCareer){
  try{return await window.rbFootballCareer.mount(root,p,options.force)}
  catch(error){console.warn('Football profile supplement unavailable',error)}
 }
 const d=await data(code,options.force)
 if(!root.isConnected)return []
 root.classList.add('rb-ath')
 const name=p.get('player'),team=p.get('team'),id=p.get('athlete')
 if(name||id){
  const found=[]
  d.people.forEach((r,i)=>{
   if(id&&r.k!==id)return
   if(!id&&name&&norm(r.n)!==norm(name)&&norm(r.alias)!==norm(name))return
   if(team&&r.t&&norm(r.t)!==norm(team)&&norm(r.teamAlias)!==norm(team))return
   found.push(i)
  })
  if(found.length===1)return profile(root,d,found[0],p)
 }
 return directory(root,d,p,!!name)
}
async function beachPair(names){
 const ix=await data('BV')
 const clubs=names.map(name=>new Set(ix.people.filter(p=>p.t&&p.count&&key(p.n)===key(name)).map(p=>p.t)))
 const matches=[...clubs[0]].filter(t=>clubs[1].has(t))
 return matches.length===1?matches[0]:''
}
window.rbAthletes={mount,url,beachPair}
})()
