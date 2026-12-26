// One country index for all three sports. Never use titles as competition IDs.
;(()=>{
 'use strict'
 const h=esc,enc=encodeURIComponent,ids=Object.keys(sports),num=n=>Number(n||0).toLocaleString('en')
 const kinds={League:'ลีก',Cup:'ถ้วย',Tournament:'ทัวร์นาเมนต์',Friendly:'กระชับมิตร'}
 const gender={Men:'ชาย',Women:'หญิง',Mixed:'ผสม',Unknown:'ไม่ระบุ'}
 const regions={Unknown:'ไม่ระบุ',Americas:'ทวีปอเมริกา',ASEAN:'อาเซียน','Europe / Asia':'ยุโรป / เอเชีย',Europe:'ยุโรป',Asia:'เอเชีย',Africa:'แอฟริกา','North America':'อเมริกาเหนือ','South America':'อเมริกาใต้',Oceania:'โอเชียเนีย',World:'โลก'}
 const metrics=[['total','ทุกนัด','competition'],['played','ผลจบ','league'],['ranked','อันดับทั้งคู่','league'],['rosters','รายชื่อผู้เล่น','players'],['stats','สถิติ','research'],['timelines','เหตุการณ์','league'],['priced','ราคา','odds'],['timed','ราคามีเวลา','odds']]
 const categories=[['all','ทุกรายการ'],['yes','มีข้อมูลแข่ง'],['no','เฉพาะทะเบียน'],['extra','ข้อมูลรายวัน'],['linked','เชื่อมทะเบียนเดิม']]
 const norm=x=>String(x??'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f\s.'’–-]/g,'')
 const choices=(pairs,v)=>pairs.map(([key,title])=>`<option value="${h(key)}" ${v===key?'selected':''}>${h(title)}</option>`).join('')
 const name=c=>country[c]||regions[c]||c
 const sort=(a,b)=>a.localeCompare(b,'en',{numeric:true,sensitivity:'base'})
 const topic=l=>[l.federation,kinds[l.kind]||l.kind,l.gender!=='Unknown'&&gender[l.gender],l.level&&l.level!=='-'?'ระดับ '+l.level:''].filter(Boolean).join(' · ')
 const seasons=l=>Object.entries(l.seasons||{}).sort((a,b)=>b[1].first.localeCompare(a[1].first))
 function choose(l){
  const list=seasons(l)
  return (list.find(([,p])=>p.first<=day&&p.last>=day)||list.find(([,p])=>p.first<=day)||list[0])?.[0]
 }
 const href=(s,path)=>s===sport?'#'+path:'/sports-center.html?'+new URLSearchParams({sport:s,day})+'#'+path
 const url=(r,route='competition',year=choose(r))=>r.code?href(r.sport,route+'/'+enc(r.code)+'/'+enc(year)):'#catalog/'+enc(r.country)+'?ref='+enc(r.sport+'-'+r.id)
 const favKey=s=>'rallybook.favorites.v1.'+s
 const favId=r=>JSON.stringify([r.code||r.id,'league',''])
 function stored(s){
  try{const list=JSON.parse(localStorage.getItem(favKey(s))||'[]');return new Set(list.filter(a=>typeof a==='string'))}catch{return new Set()}
 }
 let model,job,version=0,active='',activeCountry='',scope='all',search='',only=false
 const expanded=new Set()
 const section=document.createElement('section')
 section.id='countryBrowser'
 section.innerHTML=`<div class="ct-switch"><button type="button" data-ct-view="tree" aria-controls="ct-panel">ประเทศ / ลีก</button><button type="button" data-ct-view="topics" aria-controls="destinations">เมนู</button></div>
 <div id="ct-panel"><input type="search" id="ct-search" placeholder="ประเทศ ลีก หรือทีม" aria-label="ค้นหาประเทศ ลีก หรือทีม">
 <select id="ct-scope" aria-label="กรองชนิดกีฬา">${choices([['all','รวมทั้ง 3 กีฬา'],...Object.entries(sports)],scope)}</select>
 <label class="ct-stars"><input id="ct-only" type="checkbox"> เฉพาะลีกโปรด</label>
 <div id="ct-total"></div><nav id="ct-list" aria-label="ประเทศ ลีกและทัวร์นาเมนต์">กำลังโหลดรายการ…</nav></div>`
 $('#navQuery').before(section)
 function show(mode){
  for(const btn of section.querySelectorAll('[data-ct-view]'))btn.setAttribute('aria-pressed',String(btn.dataset.ctView===mode))
  $('#ct-panel').hidden=mode!=='tree'
  $('#navQuery').hidden=$('#destinations').hidden=mode==='tree'
 }
 show('tree')
 function index(cats){
  const list=[],byId=new Map(),aliases=Object.create(null)
  for(const cat of cats){
   Object.assign(aliases,cat.countryAliases)
   Object.assign(country,cat.countryLabels)
  }
  for(const cat of cats)for(const raw of cat.registry){
   const l=cat.leagues[raw.code]
   const r={...raw,...l,code:l?raw.code:null}
   r.country=aliases[r.country]||r.country||'Unknown'
   r.key=r.sport+'-'+(r.code||r.id)
   if(byId.has(r.key))continue
   const members=new Set(seasons(r).flatMap(([,s])=>s.teams||[]))
   const alias=v=>window.rbNameAlias?.(v)||''
   r.search=norm([r.name,alias(r.name),r.sourceName,r.code,r.id,r.country,name(r.country),r.continent,topic(r),sports[r.sport],...members,...[...members].map(alias).filter(Boolean)].join('|'))
   list.push(r);byId.set(r.key,r)
  }
  list.sort((a,b)=>sort(a.country,b.country)||ids.indexOf(a.sport)-ids.indexOf(b.sport)||Number(!!b.code)-Number(!!a.code)||
   (Number(a.level)||999)-(Number(b.level)||999)||sort(a.name,b.name)||sort(a.id,b.id))
  return {list,byId,aliases,partial:cats.length<3}
 }
 async function load(){
  if(model)return model
  if(!job){
   const rev=version
   job=Promise.allSettled(ids.map(s=>rbArchive.catalog(s))).then(results=>{
    if(rev!==version)return load()
    const cats=results.filter(r=>r.status==='fulfilled').map(r=>r.value)
    if(!cats.length){job=null;throw Error('country registry unavailable')}
    model=index(cats);drawTree()
    return model
   })
  }
  return job
 }
 const groups=rows=>{
  const result=new Map()
  for(const r of rows){
   if(!result.has(r.country))result.set(r.country,[])
   result.get(r.country).push(r)
  }
  return result
 }
 const stars=()=>Object.fromEntries(ids.map(s=>[s,stored(s)]))
 function pin(r,isSet){
  return `<button type="button" data-ct-star="${h(r.key)}" aria-pressed="${isSet}" aria-label="${isSet?'นำออกจาก':'เพิ่มใน'}ลีกโปรด ${h(r.name)}">${isSet?'★':'☆'}</button>`
 }
 function branchHTML(c,rows,favs){
  return `<a class="ct-country-link" href="#catalog/${enc(c)}${scope==='all'?'':'?sport='+scope}">ดูรายการใน${h(name(c))} ›</a>`+ids.map(s=>{
   const list=rows.filter(r=>r.sport===s)
   if(!list.length)return ''
   return `<div class="ct-sport">${sports[s]} <small>${list.length}</small></div>`+list.map(r=>`<div class="ct-leaf"><a href="${h(url(r))}" data-ct-code="${h(r.key)}" ${r.key===active?'aria-current="page"':''}>${h(r.name)}
    <small>${h([topic(r),!r.code?'เฉพาะทะเบียน':''].filter(Boolean).join(' · '))}</small></a>${pin(r,favs[s].has(favId(r)))}</div>`).join('')
  }).join('')
 }
 let visible=new Map()
 function drawTree(){
  if(!model)return
  const text=norm(search),favs=stars()
  const list=model.list.filter(r=>(scope==='all'||r.sport===scope)&&(!text||r.search.includes(text))&&(!only||favs[r.sport].has(favId(r))))
  visible=groups(list)
  $('#ct-total').innerHTML=`<span>${num(visible.size)} ประเทศ/เขต · ${num(list.length)} รายการ</span>${model.partial?'<button data-ct-retry>โหลดส่วนที่ขาด</button>':''}`
  const oldScroll=$('#ct-list').scrollTop
  $('#ct-list').innerHTML=[...visible].map(([c,items])=>{
   const open=expanded.has(c)||!!text&&visible.size<=10||only&&visible.size<10
   return `<details data-nation="${h(c)}" ${open?'open':''}><summary ${activeCountry===c?'aria-current="true"':''}><span>${h(name(c))}${name(c)!==c?`<em lang="en">${h(c)}</em>`:''}</span><small>${items.length}</small></summary>
    <div class="ct-sub">${open?branchHTML(c,items,favs):''}</div></details>`
  }).join('')||`<p>${only?'ยังไม่มีลีกโปรดที่ตรงเงื่อนไข':'ไม่พบรายการ'}</p>`
  $('#ct-list').scrollTop=oldScroll
 }
 $('#ct-list').addEventListener('toggle',e=>{
  const el=e.target,c=el.dataset.nation
  if(!visible.has(c)||!el.isConnected)return
  if(!el.open){expanded.delete(c);return}
  if(!search&&!only)expanded.add(c)
  if(!el.querySelector('.ct-sub').childElementCount)el.querySelector('.ct-sub').innerHTML=branchHTML(c,visible.get(c),stars())
 },true)
 $('#ct-search').oninput=e=>{search=e.target.value;$('#ct-list').scrollTop=0;drawTree()}
 $('#ct-only').onchange=e=>{only=e.target.checked;drawTree()}
 $('#ct-scope').onchange=e=>{scope=e.target.value;drawTree()}
 section.addEventListener('click',e=>{
  const b=e.target.closest('button')
  if(b?.dataset.ctView){show(b.dataset.ctView);$(b.dataset.ctView==='tree'?'#ct-search':'#navQuery').focus()}
  if(b?.hasAttribute('data-ct-retry'))reload()
 })
 function remember(record){
  const set=stored(record.sport),id=favId(record)
  if(set.has(id))set.delete(id);else set.add(id)
  try{
   localStorage.setItem(favKey(record.sport),JSON.stringify([...set]))
   window.dispatchEvent(new Event('rb-favorites'))
  }catch{$('#toast').textContent='ไม่สามารถบันทึกรายการโปรดได้'}
 }
 document.addEventListener('click',e=>{
  const key=e.target.closest('[data-ct-star]')?.dataset.ctStar
  if(key&&model?.byId.has(key))remember(model.byId.get(key))
 })
 function reload(){
  version++;job=null;model=null
  load().catch(()=>{$('#ct-list').innerHTML='<button data-ct-retry>ลองโหลดประเทศและลีกอีกครั้ง</button>'})
 }
 function favoritesChanged(){
  drawTree()
  const f=stars()
  for(const node of document.querySelectorAll('#explore [data-ct-star]')){
   const r=model?.byId.get(node.dataset.ctStar)
   if(r)node.outerHTML=pin(r,f[r.sport].has(favId(r)))
  }
 }
 window.addEventListener('rb-favorites',favoritesChanged)
 window.addEventListener('storage',e=>{if(e.key?.startsWith('rallybook.favorites.'))favoritesChanged()})
 window.addEventListener('rb-data-update',reload)
 function current(code='',l=null,year='',c=''){
  const key=code?sport+'-'+code:'',cn=l?.country||c
  const bar=$('#ct-trail')
  if(bar){
   bar.hidden=!cn
   bar.innerHTML=cn?`<a href="#catalog">ประเทศและลีก</a><span>›</span><a href="#catalog/${enc(cn)}${l?'?sport='+sport:''}">${h(name(cn))}</a>`+
    (l?`<span>›</span><a href="#competition/${enc(code)}/${enc(year)}">${h(l.name)}</a><span>${h(l.seasons[year]?.label||year)}</span>`:''):''
  }
  if(active===key&&activeCountry===cn)return
  active=key;activeCountry=cn
  if(cn)expanded.add(cn)
  drawTree()
  reveal()
 }
 function reveal(){
  const node=$('#ct-list [aria-current="page"]')||$('#ct-list summary[aria-current]')
  if(node){
   const rail=$('#ct-list'),top=node.getBoundingClientRect().top-rail.getBoundingClientRect().top
   if(top<0||top>rail.clientHeight-65)rail.scrollTop+=top-rail.clientHeight*.45
  }
 }
 function select(id,label,items,value){
  return `<label>${label}<select id="${id}">${choices(items,value)}</select></label>`
 }
 function directory(root,hero,requested,options,legacy){
  const all=model.list,reference=model.byId.get(options.get('ref'))
  const cn=requested||options.get('nation')||''
  const nation=model.aliases[cn]||cn
  const locations=[...groups(all).keys()]
  const continents=[...new Set(all.map(r=>r.continent).filter(Boolean))].sort(sort)
  const item=(label,key='',values=[])=>[[key,label],...values]
  const selected=options.get('sport')||(legacy?sport:'all')
  root.innerHTML=`<section class="card directory ct-filter"><div class="selectors">
   <input type="search" id="find" placeholder="ค้นหาประเทศ ลีก ทัวร์นาเมนต์ ทีม หรือรหัส" aria-label="ค้นหารายการ" value="${h(options.get('q')||'')}">
   ${select('ct-game','กีฬา',item('ทั้ง 3 กีฬา','all',Object.entries(sports)),selected)}
   ${select('nation','ประเทศ / เขต',item('ทุกประเทศ','',locations.map(c=>[c,name(c)===c?c:name(c)+' · '+c])),nation)}
   ${select('type','ประเภท',item('ทุกประเภท','',Object.entries(kinds)),options.get('kind'))}
   ${select('gender','ทีม',item('ทั้งหมด','',Object.entries(gender)),options.get('gender'))}
   ${select('connected','แหล่งรายการ',categories,options.get('connected')||(legacy?'yes':'all'))}
   ${select('has','หัวข้อที่มีข้อมูล',item('ทุกหัวข้อ','',metrics.slice(1)),options.get('has'))}
   ${select('region','ทวีป',item('ทั้งหมด','',continents.map(k=>[k,regions[k]||k])),options.get('region'))}
  </div></section><div id="found"></div>`
  let page=1,exportRows=[],focus=reference?.key||''
  const val=id=>$('#'+id).value
  function draw(){
   const text=norm(val('find')),s=val('ct-game'),cn=val('nation'),field=val('has'),mode=val('connected')
   const params=new URLSearchParams()
   for(const [id,key,initial] of [['ct-game','sport','all'],['type','kind',''],['gender','gender',''],['connected','connected','all'],['region','region',''],['has','has',''],['find','q','']]){
    if(val(id)!==initial)params.set(key,val(id))
   }
   if(focus)params.set('ref',focus)
   const locationFor=c=>'#catalog'+(c?'/'+enc(c):'')+(params.size?'?'+params:'')
   history.replaceState(history.state,'',locationFor(cn))
   current('',null,'',cn)
   const region=val('region'),type=val('type'),g=val('gender')
   const list=all.filter(r=>
    (!focus||r.key===focus)&&(!cn||cn===r.country)&&(s==='all'||r.sport===s)&&(!text||r.search.includes(text))&&
    (!region||region===r.continent)&&(!type||type===r.kind)&&(!g||g===r.gender)&&
    (mode==='all'||mode==='yes'&&r.code||mode==='no'&&!r.code||mode==='extra'&&r.partial||mode==='linked'&&r.code&&r.code!==r.id)&&
    (!field||seasons(r).some(([,p])=>p[field]>0)))
   if(text){
    const score=r=>[r.code,r.name,r.id].some(v=>norm(v)===text)?0:
     norm(r.name).startsWith(text)?1:norm(r.name).includes(text)?2:3
    list.sort((a,b)=>score(a)-score(b))
   }
   const grouped=groups(list),n=list.filter(r=>r.code).length
   const cards=!cn&&!text&&!field&&!focus&&mode==='all'
   hero(cn?name(cn)+' · ลีกและถ้วย':'ประเทศ ลีกและทัวร์นาเมนต์',[(sports[s]||'ทั้ง 3 กีฬา'),model.partial?'บางกีฬายังโหลดไม่ได้':'เลือกประเทศ แล้วเลือกรายการและฤดูกาล'].join(' · '),[[grouped.size,'ประเทศ/เขต'],[list.length,'รายการ'],[n,'มีนัดแข่ง']])
   exportRows=[['กีฬา','ประเทศ','รหัส','ลีก / ถ้วย','ประเภท','ทีม','ระดับ','ฤดูกาล',...metrics.map(x=>x[1])]]
   for(const r of list){
    const ys=seasons(r)
    for(const [,v] of ys.length?ys:[[null,{}]]){
     if(field&&!v[field])continue
     exportRows.push([sports[r.sport],r.country,r.code||r.id,r.name,kinds[r.kind],gender[r.gender],r.level,v.label,...metrics.map(([k])=>v[k])])
    }
   }
   const total=cards?grouped.size:list.length,limit=page*(cards?60:24),favs=stars()
   const body=cards?[...grouped].slice(0,limit).map(([c,items])=>`<a class="card ct-place" href="${h(locationFor(c))}"><strong>${h(name(c))} <b>${items.length} ›</b></strong>
    <small>${h(ids.filter(i=>items.some(r=>i===r.sport)).map(i=>sports[i]+' '+items.filter(r=>r.sport===i).length).join(' · '))}</small></a>`).join(''):
    list.slice(0,limit).map(r=>card(r,favs,field,text)).join('')
   $('#found').innerHTML=`<div class="meta"><span>${num(list.length)} รายการ · มีข้อมูลแข่ง ${num(n)} · เฉพาะทะเบียน ${num(list.length-n)}</span>
    <div class="exports"><a href="#catalog">ล้างตัวกรอง</a><button data-ct-file="csv">CSV</button><button data-ct-file="xlsx">Excel</button></div></div>
    ${cards?'':'<p class="hint">ตัวเลขตามฤดูกาลที่เลือกในคลัง · — หมายถึงยังไม่มีข้อมูลยืนยัน · ส่งออกทุกฤดูกาลที่ตรงตัวกรอง</p>'}
    <div class="${cards?'ct-grid':'rb-index'}">${body}</div>
    ${total>limit?`<button id="more">แสดงเพิ่ม · เหลือ ${num(total-limit)} รายการ</button>`:total?'':'<div class="empty">ไม่พบรายการที่ตรงกับตัวกรอง</div>'}`
   if($('#more'))$('#more').onclick=()=>{page++;draw()}
  }
  function change(){page=1;focus='';draw()}
  $('#find').oninput=change
  $('.ct-filter').onchange=e=>{if(e.target.tagName==='SELECT')change()}
  $('#found').onchange=e=>{
   if(e.target.dataset.ctYear){
    const r=model.byId.get(e.target.dataset.ctYear)
    const node=e.target.closest('article')
    node.outerHTML=card(r,stars(),val('has'),norm(val('find')),e.target.value)
   }
  }
  $('#found').onclick=e=>{
   const file=e.target.closest('[data-ct-file]')?.dataset.ctFile
   if(file)window.saveRows('Rallybook-leagues',exportRows,file)
  }
  draw()
 }
 function card(r,favs,field,text,chosen){
  const ys=seasons(r).filter(([,p])=>!field||p[field])
  const y=chosen||ys.find(([k])=>k===choose(r))?.[0]||ys[0]?.[0],v=r.seasons?.[y]
  const header=`<div class="ct-cardtitle"><div><small>${h([name(r.country),sports[r.sport],topic(r)].join(' · '))}</small>
   <h3>${v?`<a href="${h(url(r,'competition',y))}">${h(r.name)} ›</a>`:h(r.name)}</h3></div>${pin(r,favs[r.sport].has(favId(r)))}</div>`
  if(!v)return `<article class="card ct-registry">${header}<div><b>เฉพาะทะเบียน · ${h(r.id)}</b><p>ยังไม่มีแมตช์ที่เชื่อมกับรายการนี้</p>
   <a href="#catalog/${enc(r.country)}?sport=${r.sport}&amp;connected=yes">ดูรายการที่มีข้อมูลใน${h(name(r.country))} ›</a></div></article>`
  const team=text&&v.teams.find(t=>norm(t).includes(text)||norm(window.rbNameAlias?.(t)).includes(text))
  return `<article class="card" data-competition="${h(r.key)}"><div>${header}
   <label class="ct-year">ฤดูกาล <select data-ct-year="${h(r.key)}">${choices(ys.map(([k,p])=>[k,p.label]),y)}</select>
   ${r.partial?'<small>ข้อมูลบางส่วน</small>':''}</label>
   <div class="rb-tree"><a href="${h(url(r,'league',y))}">${r.kind==='League'?'ตารางคะแนน':'ผล / รอบแข่ง'}</a>
   <a href="${h(url(r,'team',y))}${team?'/'+enc(team):''}">${team?h(team):v.teams.length+' ทีม'}</a>
   <a href="${h(url(r,'league',y))}?view=next">โปรแกรม</a><a href="${h(url(r,'h2h',y))}">H2H</a><a href="${h(url(r,'quality',y))}">ตรวจข้อมูล</a></div></div>
   <div class="rb-counts">${metrics.map(([key,title,route])=>v[key]?`<a href="${h(url(r,route,y))}${route==='league'?'?view=past':''}"><small>${title}</small><b>${num(v[key])}</b></a>`:`<span><small>${title}</small><b>—</b></span>`).join('')}</div></article>`
 }
 window.rbDirectory={load,directory,current,reveal,show}
 reload()
})()
