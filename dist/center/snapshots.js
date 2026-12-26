// Historic tables are read on demand and never mixed into computed standings.
;(()=>{
 'use strict'
 const states=new Map()
 const files={FB:'football',BB:'basketball',VB:'volleyball'}
 const sports={FB:'ฟุตบอล',BB:'บาสเกตบอล',VB:'วอลเลย์บอล'}
 const h=esc,enc=encodeURIComponent,cache=new Map()
 const norm=s=>String(s??'').trim().toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g,'').replace(/[\s.'’–-]/g,'')
 const stamp=v=>new Intl.DateTimeFormat('th-TH-u-ca-gregory',{timeZone:'Asia/Bangkok',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).format(new Date(v))
 const val=n=>n==null||n===''?'—':Number.isFinite(n)?n.toLocaleString('en',{maximumFractionDigits:2}):String(n)
 const path=(s,...v)=>h('/sports-center.html?'+new URLSearchParams({sport:s,day})+'#'+v.map(enc).join('/'))
 // Stable provider competition keys override title comparisons across nations.
 const espn={
  'arg.1':'G0228','arg.2':'G0230','arg.3':'G0232','aus.1':'G0254','aus.w.1':'G0255',
  'aut.1':'G0025','bra.1':'G0221','bra.2':'G0223','chi.1':'G0237','col.1':'G0234',
  'concacaf.nations.league':'G0517','conmebol.sudamericana':'G0429','conmebol.libertadores':'G0428',
  'crc.1':'G0199','den.1':'G0027','jpn.1':'G0103','mex.1':'G0193','mex.w.1':'G0194','mex.2':'G0195',
  'ned.2':'G0371','ned.w.1':'G0014','esp.w.1':'G0004','nor.1':'G0031','par.1':'G0243','per.1':'G0248',
  'swe.1':'G0029','uefa.nations':'G0509','uru.1':'G0241','usa.1':'G0185','usa.usl.1':'G0187',
  'afc.champions':'G0423','afc.cup':'G0424','bol.1':'G0250','ecu.1':'G0245','gua.1':'G0203','hon.1':'G0201',
  'ksa.1':'G0116','slv.1':'G0205','uefa.champions':'G0416','uefa.wchampions':'G0420','uefa.europa':'G0417',
  'uefa.europa.conf':'G0418','ven.1':'G0252','ind.1':'G0137','rsa.1':'G0297','caf.confed':'G0438',
  'concacaf.central.american.cup':'G0434','caf.champions':'G0437',
  'mens-college-basketball':'XBB0003','womens-college-basketball':'XBB0004','womens-college-volleyball':'XVB0169'
 }
 const scores={
  'england-premier-league':'E0','france-ligue-1-':'F1','germany-bundesliga':'D1','italy-serie-a':'I1',
  'netherlands-eredivisie':'N1','portugal-primeira-liga':'P1','spain-laliga':'SP1','turkey-super-lig':'T1',
  'usa-major-league-soccer':'G0185','uefa-nations-league-136':'G0509','international-clubs-copa-libertadores':'G0428',
  'international-clubs-copa-sudamericana':'G0429','international-clubs-uefa-champions-league-women':'G0420',
  'international-clubs-uefa-champions-league':'G0416','international-clubs-uefa-europa-league':'G0417',
  'uefa-europa-conference-league':'G0418','caf-u17-championship-43':'XFBCE854850B',
  'international-euroleague':'XBB0240','international-united-league':'XBB0049','spain-spagnola-acb':'XBB0037','usa-nba':'NBA',slb:'XBB0066',
  'germany-1st-bundesliga':'XVB0023','greece-a1':'XVB0027','international-champions-league':'XVB0293',
  'international-champions-league-women':'XVB0294','italy-serie-a1-women':'VBW','italy-superlega':'VBM',
  'poland-liga-siatkowki':'XVB0007','poland-liga-siatkowki-women':'XVB0008',
  'russia-superliga':'XVB0015','russia-superliga-women':'XVB0016','turkey-1-lig-women':'XVB0012',
  'international-fivb-club-wc-women':'XVB0292','international-fivb-club-wc':'XVB0291'
 }
 function known(t,s){
  const [provider,scope,key]=t.key.split('|')
  if(provider!==t.provider)return
  if(provider==='ESPN'){
   const slug=scope?.split('/')[1]
   if(scope?.split('/')[0]!==({FB:'soccer',BB:'basketball',VB:'volleyball'})[s])return
   return window.hourly?.competition?.({provider,sourceContexts:[{provider,leagueSlug:slug}]},s)||espn[slug]
  }
  if(scope!==files[s])return
  if(provider==='Scores24')return scores[key]
  if(provider==='AiScore'&&s==='BB'&&key==='rn527rjsei1kevx')return 'NBA'
 }
 function season(label){
  const pair=String(label).match(/\b((?:20)?\d\d)[-/]((?:20)?\d\d)\b/)
  if(pair&&(+pair[1]+1)%100===+pair[2]%100)return 2000+(+pair[1]%100)
  return +String(label).match(/\b20\d\d\b/)?.[0]||null
 }
 function read(key){
  if(!cache.has(key)){
   const job=fetch('/api/data/sports-detail/'+key+'.json.gz',{cache:'no-cache'}).then(async res=>{
    if(!res.ok)throw Error('missing archive')
    const b=new Uint8Array(await res.arrayBuffer())
    if(b[0]===31&&b[1]===139)return new Response(new Response(b).body.pipeThrough(new DecompressionStream('gzip'))).json()
    return JSON.parse(new TextDecoder().decode(b))
   }).catch(e=>{cache.delete(key);throw e})
   cache.set(key,job)
   if(cache.size>8)cache.delete(cache.keys().next().value)
  }
  return cache.get(key)
 }
 window.addEventListener('rb-data-update',()=>cache.clear())
 function collect(raw,s,cat){
  const seen=new Set(),out=[]
  for(const t of raw){
   if(!Array.isArray(t.rows)||!t.key||!t.provider||!Number.isFinite(Date.parse(t.checkedAt)))continue
   const grouped=new Map()
   for(const r of t.rows){
    if(!r?.name)continue
    const label=String(r.season||'')
    if(!grouped.has(label))grouped.set(label,[])
    grouped.get(label).push(r)
   }
   for(const [label,rows] of grouped){
    const id=JSON.stringify([t.key,t.provider,label,t.checkedAt])
    if(seen.has(id))continue
    seen.add(id)
    const start=season(label)
    let code=known(t,s)
    if(!code){
     // Only allow one exact competition title with independent team corroboration.
     const names=new Set(rows.map(r=>norm(r.name)))
     const matches=Object.entries(cat.leagues).filter(([,l])=>
      [l.name,l.sourceName].some(n=>n&&norm(n)===norm(t.leagueName))&&
      Object.values(l.seasons).some(v=>start&&season(v.label)===start&&v.teams.filter(n=>names.has(norm(n))).length>=Math.max(3,names.size*.5)))
     if(matches.length===1)code=matches[0][0]
    }
    const league=cat.leagues[code],years=Object.entries(league?.seasons||{}).filter(([,meta])=>start&&season(meta.label)===start)
    const [year,meta]=years.length===1?years[0]:[]
    const display=[label.includes(t.leagueName)?'':t.leagueName,label,t.provider,stamp(t.checkedAt)].filter(Boolean).join(' · ')
    out.push({...t,id,display,code,year,meta,rows,label,search:norm([display,league?.name,league?.country,code,...rows.map(r=>r.name)].join('|'))})
   }
  }
  return out.sort((a,b)=>Date.parse(b.checkedAt)-Date.parse(a.checkedAt)||a.display.localeCompare(b.display))
 }
 function findTeam(t,name,roster){
  const exact=roster.filter(v=>norm(v)===norm(name))
  if(exact.length===1)return exact[0]
  if(t.code==='VBM'&&name==='Perugia Umbria Volley'&&roster.includes('Sir Perugia'))return 'Sir Perugia'
  const aliases=roster.filter(v=>window.hourly?.equalTeam?.(v,name,t.code))
  if(aliases.length===1)return aliases[0]
 }
 function options(pairs,value){
  return pairs.map(([v,l])=>`<option value="${h(v)}" ${String(value)===String(v)?'selected':''}>${h(l)}</option>`).join('')
 }
 const scopes={overall:'ทั้งหมด',home:'เหย้า',away:'เยือน'}
 const choice=(items,x)=>options(items.map(v=>[v,v||'ทุกแหล่ง']),x)
 function mount(node,{sport,code,year,league,teams=[]}){
  if(!node||!files[sport])return
  const id='rp:'+sport+':'+(code||'')+':'+(year||'')
  const box=document.createElement('details')
  box.className='card rp-archive'
  box.dataset.rp=id
  box.innerHTML=`<summary>ตารางคะแนนย้อนหลังจากแหล่งข้อมูล <span>${code?h(league.seasons[year].label):'คลังทั้ง 3 กีฬา'}</span></summary><div class="rp-body"></div>`
  node.append(box)
  const root=box.querySelector('.rp-body'),q=sel=>root.querySelector(sel)
  let s=sport,loading=false,ticket=0,docs=[],picked='',provider='',search='',scope='overall',week='',weeks=[],group='',exports=[]
  const restored=states.get(id)
  if(restored)({s,picked,provider,search,scope,week,group}=restored)
  function controls(){
   root.innerHTML=`<div class="rp-filters">
   ${code?'':`<label>กีฬา<select data-rp="sport">${options(Object.entries(sports),s)}</select></label>`}
   ${weeks.length?`<label>สัปดาห์ที่บันทึก<select data-rp="week">${options([['','คลังหลัก'],...weeks.map(v=>[v,v])],week)}</select></label>`:''}
   <label>ผู้ให้ข้อมูล<select data-rp="provider">${choice(['',...new Set(docs.map(t=>t.provider))],provider)}</select></label>
   <label class="rp-query">ค้นหา<input type="search" placeholder="ลีก หรือชื่อทีม" data-rp="search" value="${h(search)}"></label>
   <label class="rp-full">รายการ · ฤดูกาล · เวลาเก็บข้อมูล (ไทย)<select data-rp="table"></select></label></div>
   <div class="rp-result" aria-live="polite"></div>`
   draw()
  }
  function draw(){
   const filtered=docs.filter(t=>(!provider||t.provider===provider)&&(!search||t.search.includes(norm(search))))
   const selected=filtered.find(t=>t.id===picked)||filtered[0]
   if(selected)picked=selected.id
   states.set(id,{s,picked,provider,search,scope,week,group})
   if(states.size>30)states.delete(states.keys().next().value)
   const picker=q('[data-rp=table]')
   picker.innerHTML=options(filtered.map(t=>[t.id,t.display]),selected?.id)
   picker.disabled=!selected
   const result=q('.rp-result')
   if(!selected){
    result.innerHTML=`<p class="rp-note">${docs.length?'ไม่พบชุดตารางตามตัวกรอง':'ยังไม่มีชุดตารางจากต้นทางที่ยืนยันตรงกับรายการและฤดูกาลนี้'}</p>`
    return
   }
   const t=selected
   const rowScope=r=>String(r.scope||'')
   const groups=[...new Set(t.rows.map(rowScope).filter(Boolean))]
   if(!groups.includes(group))group=''
   const modes=Object.entries(scopes).filter(([k])=>k==='overall'||t.rows.some(r=>r.views?.[k]?.played!=null))
   if(!modes.some(([k])=>k===scope))scope='overall'
   const view=r=>r.views?.[scope]||(scope==='overall'?r:{})
   const ordered=t.rows.filter(r=>!group||rowScope(r)===group)
    .sort((a,b)=>rowScope(a).localeCompare(rowScope(b))||(view(a).rank??Infinity)-(view(b).rank??Infinity))
   const headers=[['rank','#'],['name','ทีม'],['played','แข่ง'],['wins','ชนะ'],...(s==='FB'?[['draws','เสมอ']]:[]),['losses','แพ้'],
     ['for','ได้'],['against','เสีย'],['difference','ต่าง'],['points','คะแนน'],['forAverage','เฉลี่ยได้'],['againstAverage','เฉลี่ยเสีย'],['record','ผลงาน']]
    .filter(([k])=>k==='name'||k==='rank'||ordered.some(r=>view(r)[k]!=null))
   const body=[],roster=code?teams:t.meta?.teams||[]
   let last=null
   exports=[['กีฬา','รายการ','ฤดูกาล','ผู้ให้ข้อมูล','เวลาที่บันทึก (ไทย)','สนาม','กลุ่ม',...headers.map(([,l])=>l)]]
   for(const r of ordered){
    const club=t.code&&t.year&&findTeam(t,r.name,roster)
    const name=club?`<a href="${path(s,'team',t.code,t.year,club)}">${h(r.name)}</a>`:h(r.name)
    if(last!==rowScope(r)){
     last=rowScope(r)
     if(last||groups.length)body.push(`<tr class="rp-group"><th colspan="${headers.length}">${h(last||'ไม่ระบุกลุ่ม')}</th></tr>`)
    }
    const v=view(r)
    exports.push([sports[s],t.leagueName,t.label,t.provider,stamp(t.checkedAt),scopes[scope],last,...headers.map(([k])=>k==='name'?r.name:v[k])])
    body.push(`<tr>${headers.map(([k])=>`<td>${k==='name'?name:h(val(v[k]))}</td>`).join('')}</tr>`)
   }
   result.innerHTML=`<div class="rp-controls">
    ${groups.length>1?`<label>กลุ่ม<select data-rp="group">${options([['','ทุกกลุ่ม'],...groups.map(v=>[v,v])],group)}</select></label>`:''}
    <label>สนาม<select data-rp="scope">${options(modes,scope)}</select></label>
    <div class="exports"><button type="button" data-rp-export="csv">CSV</button><button type="button" data-rp-export="xlsx">Excel</button></div>
   </div><p class="rp-note">${filtered.length} ชุดตาราง · ${ordered.length} แถว · ${h(t.display)} น.</p>
   <div class="rp-scroll"><table aria-label="ตารางคะแนนย้อนหลังจากผู้ให้ข้อมูล"><thead><tr>${headers.map(([,l])=>`<th>${l}</th>`).join('')}</tr></thead><tbody>${body.join('')}</tbody></table></div>
   <p class="rp-note">อันดับตามที่ต้นทางบันทึกไว้ในแต่ละกลุ่ม · — ไม่มีข้อมูล · เปิดประวัติได้เฉพาะทีมที่เชื่อมกับฤดูกาลนี้แล้ว</p>`
  }
  async function load(){
   const rev=++ticket
   loading=true
   root.innerHTML='<p class="rp-note">กำลังเปิดคลังตารางคะแนน…</p>'
   try{
    const archive=files[s]
    const [raw,cat,index]=await Promise.all([read(archive+'/'+(week?'weekly-standings/'+week:'tables')),window.rbArchive.catalog(s),
     s==='FB'?read('football/weekly-standings/index').catch(()=>null):null])
    if(rev!==ticket||!box.isConnected)return
    if((!week&&raw.sport!==archive)||(week&&raw.week!==week))throw Error('wrong archive')
    weeks=(index?.weeks||[]).map(item=>item.week).filter(v=>/^20\d\d-\d\d-\d\d$/.test(v))
    docs=collect(raw.tables,s,cat).filter(t=>!code||t.code===code&&t.year===year)
    controls()
   }catch{
    if(rev===ticket)root.innerHTML='<p>เปิดคลังตารางไม่ได้ <button data-rp-retry type="button">ลองอีกครั้ง</button></p>'
   }finally{if(rev===ticket)loading=false}
  }
  root.oninput=e=>{if(e.target.dataset.rp==='search'){search=e.target.value;draw()}}
  root.onchange=e=>{
   const {dataset,value}=e.target
   if(dataset.rp==='sport'){s=value;week=provider=group=picked='';return load()}
   if(dataset.rp==='week'){week=value;provider=group=picked='';return load()}
   if(dataset.rp==='provider'){provider=value;group=''}
   if(dataset.rp==='table'){picked=value;group=''}
   if(dataset.rp==='group')group=value
   if(dataset.rp==='scope')scope=value
   if(dataset.rp!=='search')draw()
  }
  root.onclick=e=>{
   if(e.target.hasAttribute('data-rp-retry'))load()
   if(e.target.dataset.rpExport)window.saveRows('Rallybook-'+s+'-standings',exports,e.target.dataset.rpExport)
  }
  box.ontoggle=()=>{if(box.open&&!loading&&!root.childElementCount)load()}
 }
 window.rbSnapshots={mount}
})()
